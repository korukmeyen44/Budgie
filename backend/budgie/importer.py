"""Read-only statement parsing. Original statements are never persisted."""
import csv
import hashlib
import io
import json
import re
import unicodedata
import zipfile
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .assistant import UNCATEGORIZED, categorize, outgoing_fast_classification

MAX_ROWS = 10000
KINDS = {'income', 'expense', 'refund', 'transfer', 'investment', 'card_payment', 'cash', 'fee', 'tax', 'unclassified'}


def normalize(value):
    value = str(value or '').replace('ı', 'i').replace('İ', 'I')
    return ''.join(c for c in unicodedata.normalize('NFKD', value) if not unicodedata.combining(c)).lower().strip()


def money(value):
    if isinstance(value, bool) or value is None or value == '':
        raise ValueError('Tutar boş veya geçersiz.')
    if isinstance(value, (float, int, Decimal)):
        raw = str(value)
    else:
        raw = str(value).replace('TL', '').replace('TRY', '').replace('₺', '').replace(' ', '').strip()
        if raw.startswith('(') and raw.endswith(')'):
            raw = '-' + raw[1:-1]
        if ',' in raw:
            raw = raw.replace('.', '').replace(',', '.')
    try:
        amount = Decimal(raw)
        if not amount.is_finite() or abs(amount) > 10**10:
            raise ValueError('Tutar sınır dışında.')
        return int((amount * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    except (InvalidOperation, TypeError):
        raise ValueError('Tutar okunamadı.') from None


def date_value(value):
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%dT%H:%M:%S')
    for fmt in ('%d.%m.%Y %H:%M:%S', '%d.%m.%Y %H:%M', '%d.%m.%Y', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(str(value).strip(), fmt).strftime('%Y-%m-%dT%H:%M:%S')
        except ValueError:
            pass
    raise ValueError('Tarih okunamadı. Örnek: 02.11.2026 veya 2026-11-02.')


def classify(bank_type):
    text = normalize(bank_type)
    if 'kart borc' in text or ('kredi kart' in text and 'odem' in text):
        return 'card_payment'
    if any(x in text for x in ('masraf', 'komisyon', 'isletim ucret', 'eft ucret', 'fast ucret', 'havale ucret')):
        return 'fee'
    if any(x in text for x in ('vergi', 'bsmv', 'kkdf', 'kambiyo', 'stopaj', 'damga')):
        return 'tax'
    if any(x in text for x in ('yatirim', 'altin', 'gumus', 'tahvil', 'halka arz', 'doviz', 'fon ', 'hisse', 'bes ')):
        return 'investment'
    if 'virman' in text or 'hesaplar arasi' in text:
        return 'transfer'
    if 'atm' in text or 'para cekme' in text or 'para yatirma' in text:
        return 'cash'
    return 'unclassified'


def parse_statement(content: bytes, filename: str):
    if filename.lower().endswith('.xlsx'):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if sum(x.file_size for x in archive.infolist()) > 40 * 1024 * 1024 or len(archive.infolist()) > 200:
                    raise ValueError('Excel açılmış dosya boyutu sınırı aşıyor.')
            import openpyxl
            book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
            sheet = book.active
            if sheet.max_row and sheet.max_row > MAX_ROWS + 100:
                book.close()
                raise ValueError('En fazla 10.000 işlem yüklenebilir.')
            grid = list(sheet.iter_rows(max_row=min(sheet.max_row or MAX_ROWS + 101, MAX_ROWS + 101), max_col=30, values_only=True))
            book.close()
        except (zipfile.BadZipFile, KeyError, OSError):
            raise ValueError('Geçerli bir .xlsx dosyası yükleyin.') from None
    elif filename.lower().endswith('.csv'):
        text = None
        for encoding in ('utf-8-sig', 'cp1254'):
            try:
                text = content.decode(encoding)
                break
            except UnicodeDecodeError:
                pass
        if text is None:
            raise ValueError('CSV karakter kodlaması okunamadı.')
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=';,\t')
        except csv.Error:
            raise ValueError('CSV sütun ayracı bulunamadı.') from None
        grid = list(csv.reader(io.StringIO(text), dialect))
    else:
        raise ValueError('Yalnızca .xlsx ve .csv destekleniyor. Eski .xls dosyasını .xlsx olarak kaydedin.')
    if len(grid) > MAX_ROWS + 100:
        raise ValueError('En fazla 10.000 işlem yüklenebilir.')
    for metadata in grid[:6]:
        for index, value in enumerate(metadata[:-1]):
            if normalize(value) == 'hesap turu' and 'tl' not in normalize(metadata[index+1]):
                raise ValueError('Bu sürüm yalnızca TL hesap hareketlerini destekler.')
    header_index = None
    for i, row in enumerate(grid[:30]):
        headers = [normalize(x) for x in row]
        if 'tutar' in headers and any(x in headers for x in ('hareket tarih', 'islem tarihi', 'tarih')):
            header_index = i
            break
    if header_index is None:
        raise ValueError('Başlıklar bulunamadı. Gerekli: Tarih, Tutar, Açıklama. VakıfBank hesap hareketleri de desteklenir.')
    mapping = {normalize(x): i for i, x in enumerate(grid[header_index]) if x}

    def field(row, *names):
        for name in names:
            if name in mapping:
                index = mapping[name]
                return row[index] if index < len(row) else None
        return None

    records, errors, warnings = [], [], []
    seen = Counter()
    for rownum, row in enumerate(grid[header_index + 1:], header_index + 2):
        raw_amount = field(row, 'tutar')
        raw_date = field(row, 'hareket tarih', 'islem tarihi', 'tarih')
        if raw_amount in (None, '') and raw_date in (None, ''):
            # Bank export footer contains prose in column A, not transactions.
            if any(v not in (None, '') for v in row[1:]):
                errors.append({'row': rownum, 'message': 'Tarih ve tutar eksik.'})
            continue
        try:
            currency=normalize(field(row,'para birimi','doviz cinsi'))
            if currency and currency not in ('try','tl'):
                raise ValueError('Bu sürüm yalnızca TL hesap hareketlerini destekler.')
            amount = money(raw_amount)
            booked_at = date_value(raw_date)
            direction = normalize(field(row, 'b/a'))
            if (direction == 'b' and amount > 0) or (direction == 'a' and amount < 0):
                raise ValueError('Borç/alacak yönü tutarın işaretiyle uyuşmuyor.')
            raw_balance = field(row, 'bakiye')
            balance = money(raw_balance) if raw_balance not in (None, '') else None
            bank_type = str(field(row, 'islem') or '')[:300]
            description = str(field(row, 'aciklama') or bank_type)[:4000]
            bank_id = str(field(row, 'islem no') or '')[:100]
            # Shared bank IDs (purchase + tax) MUST NOT collapse distinct ledger rows.
            key = json.dumps([booked_at, amount, balance, bank_id, bank_type, description], ensure_ascii=False)
            seen[key] += 1
            fingerprint = hashlib.sha256(f'{key}|{seen[key]}'.encode()).hexdigest()
            kind = classify(bank_type)
            if amount > 0 and kind in ('fee','tax','card_payment'):
                kind = 'unclassified'
            fast = outgoing_fast_classification(description, bank_type) if amount < 0 and kind == 'unclassified' else None
            if fast is None:
                category = categorize(description, bank_type, kind, amount)
            else:
                fast_kind, category = fast
                if category != UNCATEGORIZED:
                    kind = fast_kind
            records.append(dict(row=rownum, booked_at=booked_at, amount_cents=amount,
                                source_balance_cents=balance, bank_type=bank_type,
                                bank_id=bank_id, description=description, kind=kind,
                                category=category, fingerprint=fingerprint))
        except ValueError as exc:
            errors.append({'row': rownum, 'message': str(exc)})
    records.sort(key=lambda r: (r['booked_at'], r['row']))
    # Some export formats are descending. Only check an established ascending source.
    if records and [r['row'] for r in records] == sorted(r['row'] for r in records):
        for previous, current in zip(records, records[1:]):
            if previous['source_balance_cents'] is not None and current['source_balance_cents'] is not None:
                if current['source_balance_cents'] - previous['source_balance_cents'] != current['amount_cents']:
                    warnings.append(f"Satır {current['row']}: önceki bakiye ile hareket tutarı uyuşmuyor.")
    if not records and not errors:
        raise ValueError('Dosyada işlem bulunamadı.')
    first = records[0] if records else None
    opening = first['source_balance_cents'] - first['amount_cents'] if first and first['source_balance_cents'] is not None else None
    source_accounts = {str(field(row, 'hesap no')) for row in grid[header_index + 1:] if field(row, 'tutar') not in (None, '') and field(row, 'hesap no')}
    if len(source_accounts) > 1:
        raise ValueError('Dosya birden fazla hesap içeriyor; hesapları ayrı yükleyin.')
    source_hash = hashlib.sha256(next(iter(source_accounts)).encode()).hexdigest() if source_accounts else None
    return {'records': records, 'errors': errors, 'warnings': warnings, 'source_hash': source_hash,
            'opening_cents': opening, 'timezone': 'Europe/Istanbul'}
