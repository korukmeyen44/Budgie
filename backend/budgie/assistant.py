"""Deterministic transaction categorization and personal finance assistant analytics."""
from collections import defaultdict
from datetime import datetime
import re
import unicodedata


UNCATEGORIZED = 'Kategorisiz'
PERSONAL_DEBT_CATEGORY = 'Bireysel Borç Ödemesi'
FAST_MARKER = re.compile(r'\bfast\b(?!\s+food\b)')
FAST_FEE = re.compile(
    r'\bfast(?:\s+anlik odeme)?[\s/-]+(?:islem\s+)?(?:ucreti?|komisyonu?|masrafi?)\b(?!\s+pay\w*)'
)
PERSONAL_DEBT = re.compile(
    r'\b(?:borc(?:u|um|umu)?\s+(?:odeme\w*|iade\w*|kapatma\w*)|(?:bireysel|kisisel|sahsi)\s+borc\w*)\b'
)


def lira(cents):
    return f'{cents / 100:,.2f}'.translate(str.maketrans({",": ".", ".": ","}))


def normalize_text(value: str) -> str:
    value = str(value or '').replace('ı', 'i').replace('İ', 'I').replace('ş', 's').replace('Ş', 'S')
    value = value.replace('ğ', 'g').replace('Ğ', 'G').replace('ü', 'u').replace('Ü', 'U')
    value = value.replace('ö', 'o').replace('Ö', 'O').replace('ç', 'c').replace('Ç', 'C')
    decomposed = ''.join(c for c in unicodedata.normalize('NFKD', value) if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', decomposed).lower().strip()


CATEGORY_META = {
    'Market': {
        'budget_group': 'essential',
        'budget_group_label': 'Zorunlu İhtiyaç',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#254e43',
    },
    'Faturalar': {
        'budget_group': 'essential',
        'budget_group_label': 'Zorunlu İhtiyaç',
        'continuity': 'fixed_recurring',
        'continuity_label': 'Düzenli gider adayı',
        'color': '#3a6b5c',
    },
    'Konut & Kira': {
        'budget_group': 'essential',
        'budget_group_label': 'Zorunlu İhtiyaç',
        'continuity': 'fixed_recurring',
        'continuity_label': 'Düzenli gider adayı',
        'color': '#4d7c6f',
    },
    'Ulaşım': {
        'budget_group': 'essential',
        'budget_group_label': 'Zorunlu İhtiyaç',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#588157',
    },
    'Sağlık & Bakım': {
        'budget_group': 'essential',
        'budget_group_label': 'Zorunlu İhtiyaç',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#6b9080',
    },
    'Eğitim & Kültür': {
        'budget_group': 'essential',
        'budget_group_label': 'Zorunlu İhtiyaç',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#457b9d',
    },
    'Yeme içme': {
        'budget_group': 'discretionary',
        'budget_group_label': 'İsteğe Bağlı',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#c87d55',
    },
    'Alışveriş & Giyim': {
        'budget_group': 'discretionary',
        'budget_group_label': 'İsteğe Bağlı',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#b56576',
    },
    'Online Alışveriş': {
        'budget_group': 'discretionary',
        'budget_group_label': 'İsteğe Bağlı',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#d48c46',
    },
    'Teknoloji & Ev': {
        'budget_group': 'discretionary',
        'budget_group_label': 'İsteğe Bağlı',
        'continuity': 'one_off_major',
        'continuity_label': 'Tekil / Planlı',
        'color': '#6d597a',
    },
    'Abonelikler': {
        'budget_group': 'discretionary',
        'budget_group_label': 'İsteğe Bağlı',
        'continuity': 'fixed_recurring',
        'continuity_label': 'Düzenli gider adayı',
        'color': '#8c6d46',
    },
    'Tatil & Konaklama': {
        'budget_group': 'discretionary',
        'budget_group_label': 'İsteğe Bağlı',
        'continuity': 'one_off_major',
        'continuity_label': 'Tekil / Planlı',
        'color': '#e07a5f',
    },
    'Vergi & Harç': {
        'budget_group': 'financial',
        'budget_group_label': 'Finansal & Yasal',
        'continuity': 'fixed_recurring',
        'continuity_label': 'Düzenli gider adayı',
        'color': '#7f5539',
    },
    'Banka & Masraf': {
        'budget_group': 'financial',
        'budget_group_label': 'Finansal & Yasal',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#9c6644',
    },
    PERSONAL_DEBT_CATEGORY: {
        'budget_group': 'financial',
        'budget_group_label': 'Finansal & Yasal',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#775c70',
    },
    UNCATEGORIZED: {
        'budget_group': 'unassigned',
        'budget_group_label': 'Diğer / Belirsiz',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': '#8d99ae',
    },
}

FALLBACK_COLORS = ['#254e43', '#c87d55', '#457b9d', '#b56576', '#588157', '#6d597a', '#d48c46', '#3a6b5c', '#7f5539', '#8d99ae']

# Ordered priority rules for deterministic expense/refund categorization.
# Specific compound patterns (e.g. "trendyol yemek", "yemeksepeti market") come first.
EXPENSE_CATEGORY_RULES = [
    ('Market', (
        r'yemeksepeti\s*market', r'banabi', r'getir\s*(buyuk|carsi|su)', r'migros\s*sanal',
        r'istegelsin', r'tarim\s*kredi', r'macro\s*center', r'file\s*market', r'metro\s*gross',
        r'\bmigros\b', r'\bbim\b', r'\ba\s*101\b', r'\bsok\s*market\b', r'\bsok\b', r'carrefour',
        r'supermarket', r'hipermarket', r'\bmarket\b', r'bakkal', r'manav', r'kasap', r'sarkuteri',
        r'kuruyemis', r'ekmek\s*firin', r'\bfirin\b', r'su\s*siparis', r'damacana',
    )),
    ('Yeme içme', (
        r'trendyol\s*yemek', r'migros\s*yemek', r'getir\s*yemek', r'yemek\s*sepeti', r'yemeksepeti',
        r'starbucks', r'kahve\s*dunyasi', r'espresso\s*lab', r'espressolab', r'caffe\s*nero', r'tchibo',
        r'mcdonald', r'burger\s*king', r'\bkfc\b', r'popeyes', r'domino', r'little\s*caesars',
        r'papa\s*johns', r'sbarro', r'arbys', r'subway', r'hd\s*iskender', r'baydoner', r'tavuk\s*dunyasi',
        r'restoran', r'restaurant', r'lokanta', r'\bkafe\b', r'\bcafe\b', r'kahve', r'kebap', r'pide',
        r'lahmacun', r'burger', r'pizza', r'doner', r'kofte', r'sushi', r'meyhane', r'bistro', r'bufe',
        r'pastane', r'baklava', r'tatli', r'dondurma', r'simit', r'kantin', r'yemekhane', r'adisyon',
        r'yeme\s*icme', r'\byemek(?:ler|leri|te|ten|lik)?\b', r'\byemegi(?:n|nin)?\b',
    )),
    ('Konut & Kira', (
        r'ev\s*kira', r'konut\s*kira', r'isyeri\s*kira', r'\bkira(?:si|nin|yi|ya|m|mi|miz|mizi)?\b', r'depozito', r'\bdask\b',
        r'konut\s*sigorta', r'emlak', r'tapu', r'tadilat', r'tamirat', r'tesisat', r'cilingir',
        r'nakliyat', r'boya\s*badana',
    )),
    ('Faturalar', (
        r'dogalgaz', r'elektrik', r'su\s*fatura', r'internet\s*fatura', r'telefon\s*fatura',
        r'igdas', r'\biski\b', r'\baski\b', r'\bizsu\b', r'\bbuski\b', r'enerjisa', r'ck\s*bogazici',
        r'gediz', r'aydem', r'sepas', r'baskentgaz', r'turk\s*telekom', r'turkcell', r'vodafone',
        r'superonline', r'kablonet', r'turknet', r'millenicom', r'digiturk', r'd-smart', r'fatura',
        r'apartman\s*aidat', r'site\s*aidat', r'site\s*yonetim', r'\baidat\b',
    )),
    ('Abonelikler', (
        r'netflix', r'spotify', r'youtube\s*premium', r'youtube', r'icloud', r'apple\.com/bill',
        r'app\s*store', r'google\s*play', r'google\s*one', r'amazon\s*prime', r'disney\s*plus',
        r'disney\+', r'blutv', r'exxen', r'\btod\b', r'\bgain\b', r'\bmubi\b', r'chatgpt', r'openai',
        r'claude', r'anthropic', r'github', r'adobe', r'microsoft\s*365', r'office\s*365',
        r'playstation', r'xbox', r'steam', r'epic\s*games', r'discord', r'canva', r'notion',
        r'dropbox', r'abonelik', r'uyelik\s*ucreti',
    )),
    ('Ulaşım', (
        r'akaryakit', r'petrol\s*ofisi', r'turkiye\s*petrolleri', r'\bopet\b', r'\bshell\b',
        r'\bbp\b', r'aytemiz', r'total\s*energies', r'lukoil', r'petrol', r'benzin', r'motorin',
        r'kursunsuz', r'otogaz', r'\blpg\b', r'istanbulkart', r'kentkart', r'baskentkart', r'izmirim',
        r'\biett\b', r'marmaray', r'metrobus', r'tramvay', r'avrasya\s*tunel', r'\bhgs\b', r'\bogs\b',
        r'otoyol', r'kopru\s*gecis', r'otopark', r'ispark', r'bitaksi', r'\btaksi\b', r'\buber\b',
        r'\bmarti\b', r'binbin', r'kamil\s*koc', r'pamukkale', r'metro\s*turizm', r'obilet', r'enuygun',
        r'turk\s*hava\s*yollari', r'\bthy\b', r'pegasus', r'\bajet\b', r'anadolujet', r'sunexpress',
        r'havayolu', r'ucak\s*bilet', r'\btcdd\b', r'\byht\b', r'tren\s*bilet', r'otobus\s*bilet',
        r'\bido\b', r'\bbudo\b', r'vapur', r'arac\s*kiralama', r'tiktak', r'moov', r'ulasim',
        r'oto\s*yikama', r'lastik', r'oto\s*servis', r'oto\s*bakim',
    )),
    ('Sağlık & Bakım', (
        r'eczane', r'eczaci', r'\bilac\b', r'recete', r'hastane', r'klinik', r'poliklinik',
        r'muayene', r'doktor', r'dis\s*hekim', r'dental', r'optik', r'gozluk', r'\blens\b',
        r'laboratuvar', r'tahlil', r'rontgen', r'medikal', r'saglik', r'psikolog', r'terapi',
        r'diyetisyen', r'veteriner', r'gratis', r'watsons', r'rossmann', r'eve\s*shop', r'sephora',
        r'flormar', r'kozmetik', r'parfum', r'kuafor', r'berber', r'guzellik', r'epilasyon',
        r'macfit', r'spor\s*salon', r'fitness', r'pilates', r'kisisel\s*bakim',
    )),
    ('Eğitim & Kültür', (
        r'universite', r'okul', r'kolej', r'kres', r'anaokulu', r'dershane', r'\bkurs\b',
        r'egitim', r'akademi', r'osym', r'sinav', r'kitapyurdu', r'bkm\s*kitap', r'idefix',
        r'd&r', r'kitabevi', r'\bkitap\b', r'kirtasiye', r'fotokopi', r'cineverse', r'sinema',
        r'biletix', r'passo', r'biletinial', r'bubilet', r'tiyatro', r'konser', r'festival',
        r'muze', r'sergi',
    )),
    ('Teknoloji & Ev', (
        r'teknosa', r'mediamarkt', r'media\s*markt', r'vatan\s*bilgisayar', r'itopya', r'sinerji',
        r'apple\s*store', r'dyson', r'arcelik', r'\bbeko\b', r'vestel', r'bosch', r'siemens',
        r'philips', r'\bikea\b', r'koctas', r'bauhaus', r'tekzen', r'vivense', r'dogtas', r'yatas',
        r'istikbal', r'bellona', r'english\s*home', r'madame\s*coco', r'karaca', r'bernardo',
        r'tefal', r'pasabahce', r'zuccaciye', r'mobilya', r'beyaz\s*esya', r'elektronik',
        r'bilgisayar', r'hirdavat',
    )),
    ('Alışveriş & Giyim', (
        r'lc\s*waikiki', r'\blcw\b', r'defacto', r'koton', r'\bmavi\b', r'\bzara\b', r'bershka',
        r'pull\s*&\s*bear', r'stradivarius', r'massimo\s*dutti', r'h&m', r'mango', r'boyner',
        r'beymen', r'network', r'vakko', r'ipekyol', r'us\s*polo', r'pierre\s*cardin', r'kigili',
        r'altinyildiz', r'colins', r'decathlon', r'\bnike\b', r'adidas', r'\bpuma\b', r'skechers',
        r'\bflo\b', r'deichmann', r'kemal\s*tanca', r'atasay', r'altinbas', r'pandora', r'kuyum',
        r'ebebek', r'toyzz', r'oyuncak', r'petshop', r'giyim', r'tekstil', r'ayakkabi', r'canta',
        r'terzi', r'kuru\s*temizleme', r'magaza', r'butik',
    )),
    ('Tatil & Konaklama', (
        r'booking\.com', r'booking', r'airbnb', r'etstur', r'ets\s*tur', r'jolly\s*tur', r'setur',
        r'tatilbudur', r'tatilsepeti', r'gezinomi', r'konaklama', r'pansiyon', r'resort',
        r'\botel\b', r'\bhotel\b', r'\btatil\b', r'seyahat', r'vize\s*ucret',
    )),
    ('Online Alışveriş', (
        r'trendyol', r'hepsiburada', r'amazon', r'\bn11\b', r'ciceksepeti', r'pazarama',
        r'pttavm', r'dolap', r'gardrops', r'sahibinden', r'aliexpress', r'\btemu\b',
        r'e-ticaret', r'iyzico', r'paytr', r'param\s*pos',
    )),
    ('Vergi & Harç', (
        r'kambiyo', r'bsmv', r'kkdf', r'damga\s*vergisi', r'stopaj', r'\bmtv\b', r'motorlu\s*tasit',
        r'trafik\s*ceza', r'vergi', r'noter', r'\bharc\b', r'\bsgk\b', r'bagkur',
    )),
    ('Banka & Masraf', (
        r'eft\s*ucret', r'fast\s*ucret', r'havale\s*ucret', r'isletim\s*ucret', r'kart\s*aidat',
        r'yillik\s*uyelik', r'komisyon', r'masraf', r'gecikme\s*faiz', r'akdi\s*faiz',
    )),
]

INCOME_CATEGORY_RULES = [
    ('Maaş & Ücret', (r'maas', r'ucret\s*odeme', r'bordro', r'ikramiye', r'prim\s*odeme', r'huzur\s*hakki', r'emekli\s*aylik')),
    ('Kira Geliri', (r'kira\s*gelir', r'kira\s*odeme', r'kira\s*bedel', r'\bkira\b')),
    ('Yatırım & Faiz Geliri', (r'temettu', r'kar\s*payi', r'faiz\s*gelir', r'mevduat\s*faiz', r'kupon\s*odeme', r'fon\s*getiri')),
    ('Serbest & Ek Gelir', (r'freelance', r'danismanlik', r'hizmet\s*bedel', r'proje\s*odeme', r'telif', r'satis\s*gelir')),
    ('Burs & Destek', (r'\bburs\b', r'\bkyk\b', r'harclik', r'aile\s*destek', r'yardim')),
]

CUSTOM_CATEGORY_SYNONYMS = [
    ('Market', (r'market', r'gida', r'mutfak', r'erzak', r'supermarket', r'bakkal', r'manav', r'kasap')),
    ('Yeme içme', (r'yeme', r'restoran', r'kafe', r'cafe', r'kahve', r'lokanta', r'disarida\s*yemek')),
    ('Ulaşım', (r'ulasim', r'akaryakit', r'benzin', r'taksi', r'otobus', r'ucak', r'arac', r'otopark', r'bilet')),
    ('Faturalar', (r'fatura', r'elektrik', r'su\b', r'dogalgaz', r'internet', r'telefon', r'aidat', r'iletisim')),
    ('Konut & Kira', (r'kira', r'konut', r'ev\b', r'tadilat', r'tamirat', r'emlak', r'sigorta')),
    ('Sağlık & Bakım', (r'saglik', r'eczane', r'ilac', r'doktor', r'hastane', r'dis', r'bakim', r'kozmetik', r'kuafor', r'spor')),
    ('Eğitim & Kültür', (r'egitim', r'okul', r'kurs', r'kitap', r'kirtasiye', r'kultur', r'sinema', r'konser', r'tiyatro')),
    ('Alışveriş & Giyim', (r'giyim', r'kiyafet', r'ayakkabi', r'alisveris', r'moda', r'canta', r'aksesuar', r'oyuncak', r'evcil')),
    ('Teknoloji & Ev', (r'teknoloji', r'elektronik', r'bilgisayar', r'mobilya', r'ev\s*esya', r'beyaz\s*esya', r'dekorasyon')),
    ('Online Alışveriş', (r'online', r'e-ticaret', r'internet\s*alisveris')),
    ('Abonelikler', (r'abonelik', r'dijital', r'uyelik', r'platform', r'oyun')),
    ('Tatil & Konaklama', (r'tatil', r'otel', r'konaklama', r'seyahat', r'gezi', r'turizm')),
    ('Vergi & Harç', (r'vergi', r'harc', r'ceza', r'resmi', r'devlet', r'mtv', r'noter')),
    ('Banka & Masraf', (r'masraf', r'komisyon', r'banka', r'faiz', r'kesinti')),
]

WEEKDAY_NAMES = [
    ('Pzt', 'Pazartesi'),
    ('Sal', 'Salı'),
    ('Çar', 'Çarşamba'),
    ('Per', 'Perşembe'),
    ('Cum', 'Cuma'),
    ('Cmt', 'Cumartesi'),
    ('Paz', 'Pazar'),
]


def expense_category(text: str) -> str:
    for category, patterns in EXPENSE_CATEGORY_RULES:
        if any(re.search(pattern, text) for pattern in patterns):
            return category
    return 'Market' if re.search(r'\bgida\b', text) else ''


def outgoing_fast_classification(description: str, bank_type: str) -> tuple[str, str] | None:
    memo = normalize_text(description)
    bank = normalize_text(bank_type)
    text = f'{bank} {memo}'
    if not FAST_MARKER.search(text):
        return None
    if FAST_FEE.search(bank) or FAST_FEE.search(memo):
        return 'fee', 'Banka & Masraf'
    if re.search(r'\b(?:virman|kendi hesab\w*|hesaplar arasi)\b', text):
        return 'transfer', ''
    if re.search(r'\b(?:kart borc\w*|kredi karti odeme\w*|ekstre odeme\w*)\b', text):
        return 'card_payment', ''

    category = expense_category(memo)
    if category and category != 'Banka & Masraf':
        return 'expense', category
    if PERSONAL_DEBT.search(memo) or re.fullmatch(r'borc(?:um)?', memo):
        return 'expense', PERSONAL_DEBT_CATEGORY
    return 'expense', UNCATEGORIZED


def categorize(description: str = '', bank_type: str = '', kind: str = 'unclassified',
               amount_cents: int = 0, ocr_text: str = '') -> str:
    """Deterministically infer a category from transaction signals."""
    if amount_cents < 0 and kind in ('expense', 'unclassified'):
        fast = outgoing_fast_classification(description, bank_type)
        if fast is not None:
            return fast[1] if kind == 'unclassified' or fast[0] == 'expense' else ''

    combined = normalize_text(f'{description} {bank_type} {ocr_text}')
    if kind == 'income' or (kind == 'unclassified' and amount_cents > 0 and not any(k in combined for k in ('iade', 'iptal', 'geri odeme'))):
        for category, patterns in INCOME_CATEGORY_RULES:
            if any(re.search(p, combined) for p in patterns):
                return category
        if kind == 'income':
            return 'Diğer Gelir'
    if kind in ('expense', 'refund', 'fee', 'tax', 'unclassified'):
        category = expense_category(combined)
        if category:
            return category
        if kind == 'tax':
            return 'Vergi & Harç'
        if kind == 'fee':
            return 'Banka & Masraf'
    if kind == 'unclassified' and FAST_MARKER.search(combined):
        return UNCATEGORIZED
    return ''


def suggest_kind_and_category(description: str = '', bank_type: str = '',
                              amount_cents: int = 0, current_kind: str = 'unclassified',
                              current_category: str = '') -> dict:
    """Deterministically suggest kind and category for a transaction."""
    text = normalize_text(f'{bank_type} {description}')
    kind = current_kind
    reason = 'Mevcut sınıflandırma korundu.'
    fast = outgoing_fast_classification(description, bank_type) if kind == 'unclassified' and amount_cents < 0 else None

    if fast is not None:
        kind, inferred_category = fast
        reason = 'Giden FAST açıklamasına göre sınıflandırıldı.'
        if inferred_category == UNCATEGORIZED:
            reason = 'Giden FAST açıklaması kategori belirlemek için yetersiz.'
    elif kind == 'unclassified':
        if any(x in text for x in ('virman', 'kendi hesab', 'hesaplar arasi')):
            kind = 'transfer'
            reason = 'Hesaplar arası transfer kalıbı tespit edildi.'
        elif FAST_MARKER.search(text) or (any(x in text for x in ('eft', 'havale')) and not any(x in text for x in ('masraf', 'komisyon', 'ucret'))):
            # A recipient or payment memo alone cannot establish transfer purpose.
            reason = 'Transferin amacı kullanıcı tarafından doğrulanmalı.'
        elif amount_cents < 0 and any(x in text for x in ('kart borc', 'ekstre odeme', 'kredi karti odeme', 'kredi kart borc')):
            kind = 'card_payment'
            reason = 'Kart borcu / ekstre ödemesi kalıbı tespit edildi.'
        elif amount_cents < 0 and any(x in text for x in ('masraf', 'komisyon', 'eft ucret', 'fast ucret', 'havale ucret', 'isletim ucret')):
            kind = 'fee'
            reason = 'Banka işlem masrafı / komisyon kalıbı tespit edildi.'
        elif amount_cents < 0 and any(x in text for x in ('vergi', 'bsmv', 'kkdf', 'kambiyo', 'stopaj', 'damga', 'mtv', 'trafik ceza')):
            kind = 'tax'
            reason = 'Vergi / yasal kesinti kalıbı tespit edildi.'
        elif any(x in text for x in ('yatirim', 'altin', 'gumus', 'tahvil', 'halka arz', 'doviz', 'fon alis', 'fon satis', 'hisse', 'bes ')):
            kind = 'investment'
            reason = 'Yatırım / varlık işlemi kalıbı tespit edildi.'
        elif any(x in text for x in ('virman', 'kendi hesab', 'hesaplar arasi')):
            kind = 'transfer'
            reason = 'Hesaplar arası transfer (virman) kalıbı tespit edildi.'
        elif any(x in text for x in ('atm', 'para cekme', 'para yatirma', 'vezne')):
            kind = 'cash'
            reason = 'ATM / nakit hareketi kalıbı tespit edildi.'
        elif amount_cents > 0 and any(x in text for x in ('iade', 'iptal', 'geri odeme', 'cashback')):
            kind = 'refund'
            reason = 'Pozitif tutarlı harcama iadesi kalıbı tespit edildi.'
        elif amount_cents > 0 and any(re.search(p, text) for _, patterns in INCOME_CATEGORY_RULES for p in patterns):
            kind = 'income'
            reason = 'Gelir açıklaması (maaş/ücret/kira vb.) kalıbı tespit edildi.'
        elif amount_cents < 0:
            matched_cat = categorize(description, bank_type, 'expense', amount_cents)
            if matched_cat:
                kind = 'expense'
                reason = f'Açıklamadan "{matched_cat}" gider kalıbı tespit edildi.'
            elif any(x in text for x in ('pos', 'alisveris', 'harcama', 'odeme', 'fatura', 'market', 'gider')):
                kind = 'expense'
                reason = 'Negatif tutarlı harcama/ödeme kalıbı tespit edildi.'
        elif amount_cents > 0 and any(x in text for x in ('gelir', 'odeme alindi', 'tahsilat')):
            kind = 'income'
            reason = 'Pozitif tutarlı gelir/tahsilat kalıbı tespit edildi.'

    category = (current_category or '').strip()
    if not category:
        category = fast[1] if fast is not None else categorize(description, bank_type, kind, amount_cents)

    return {
        'suggested_kind': kind,
        'suggested_category': category,
        'reason': reason,
        'is_actionable': (current_kind == 'unclassified' and kind != 'unclassified') or (not current_category and category not in ('', UNCATEGORIZED)),
        'fast_without_category': fast == ('expense', UNCATEGORIZED) and category == UNCATEGORIZED,
    }


def resolve_category_meta(category_name: str, index: int = 0) -> dict:
    """Return budget group, continuity, and visual metadata for standard or custom categories."""
    clean = (category_name or 'Kategorisiz').strip() or 'Kategorisiz'
    if clean in CATEGORY_META:
        return {'category': clean, **CATEGORY_META[clean]}
    norm = normalize_text(clean)
    for canonical, patterns in CUSTOM_CATEGORY_SYNONYMS:
        if any(re.search(p, norm) for p in patterns):
            meta = CATEGORY_META[canonical]
            return {'category': clean, **meta}
    return {
        'category': clean,
        'budget_group': 'unassigned',
        'budget_group_label': 'Diğer / Belirsiz',
        'continuity': 'variable_routine',
        'continuity_label': 'Değişken Günlük',
        'color': FALLBACK_COLORS[index % len(FALLBACK_COLORS)],
    }


def clean_merchant_name(description: str, bank_type: str = '', category: str = '') -> str:
    raw = (description or bank_type or category or 'Belirsiz İşyeri').strip()
    first_line = raw.splitlines()[0].strip()
    cleaned = re.sub(r'\b(POS|ISLEM|NO|REF|SAAT|TARIH|KART|TERMINAL)[:.\s#-]*[\w/-]+', '', first_line, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' -·•,.;:')
    return (cleaned[:48] + '…') if len(cleaned) > 48 else (cleaned or 'Belirsiz İşyeri')


def build_assistant_report(rows: list, monthly: dict, by_kind: dict, categories: dict,
                           total_in: int, total_out: int, income: int, expense: int, unclassified: int) -> dict:
    """Compute deterministic visual analytics, categorization dimensions, and assistant insights."""
    rows = [dict(r) for r in rows]
    expense_rows = []
    gross_expense = 0
    refund_total = 0
    cat_stats = defaultdict(lambda: {'net_cents': 0, 'gross_cents': 0, 'refund_cents': 0, 'count': 0, 'dates': set()})
    merchant_stats = defaultdict(lambda: {'amount_cents': 0, 'count': 0, 'category': '', 'months': set(), 'dates': set()})
    weekday_stats = [{'day_index': i, 'label': WEEKDAY_NAMES[i][0], 'full_label': WEEKDAY_NAMES[i][1],
                      'amount_cents': 0, 'count': 0, 'is_weekend': i >= 5} for i in range(7)]
    daily_stats = defaultdict(lambda: {'amount_cents': 0, 'count': 0, 'categories': defaultdict(int)})
    unclassified_candidates = {'expense_cents': 0, 'income_cents': 0, 'other_cents': 0,
                               'actionable_count': 0, 'fast_without_category_count': 0, 'categories': defaultdict(int)}

    for r in rows:
        amount = r['amount_cents']
        kind = r['kind']
        desc = r['description'] or ''
        btype = r['bank_type'] or ''
        date_str = str(r['booked_at'])[:10]
        month_str = date_str[:7]

        if kind == 'unclassified':
            suggestion = suggest_kind_and_category(desc, btype, amount, kind, r['category'])
            if suggestion['is_actionable']:
                unclassified_candidates['actionable_count'] += 1
            if suggestion['fast_without_category']:
                unclassified_candidates['fast_without_category_count'] += 1
            skind = suggestion['suggested_kind']
            scat = suggestion['suggested_category'] or 'Belirsiz'
            if skind in ('expense', 'fee', 'tax') and amount < 0:
                unclassified_candidates['expense_cents'] += -amount
                unclassified_candidates['categories'][scat] += -amount
            elif skind == 'income' and amount > 0:
                unclassified_candidates['income_cents'] += amount
            else:
                unclassified_candidates['other_cents'] += abs(amount)

        if kind in ('expense', 'fee', 'tax', 'refund'):
            eff_cat = (r['category'] or '').strip() or categorize(desc, btype, kind, amount) or 'Kategorisiz'
            delta = -amount  # positive for expense/fee/tax, negative for refund
            cat_stats[eff_cat]['net_cents'] += delta
            if delta > 0:
                gross_expense += delta
                cat_stats[eff_cat]['gross_cents'] += delta
                cat_stats[eff_cat]['count'] += 1
                cat_stats[eff_cat]['dates'].add(date_str)
                expense_rows.append({**dict(r), 'effective_category': eff_cat, 'spend_cents': delta, 'date': date_str, 'month': month_str})

                m_name = clean_merchant_name(r.get('receipt_merchant') or desc, btype, eff_cat)
                merchant_stats[m_name]['amount_cents'] += delta
                merchant_stats[m_name]['count'] += 1
                merchant_stats[m_name]['category'] = eff_cat
                merchant_stats[m_name]['months'].add(month_str)
                merchant_stats[m_name]['dates'].add(date_str)

                daily_stats[date_str]['amount_cents'] += delta
                daily_stats[date_str]['count'] += 1
                daily_stats[date_str]['categories'][eff_cat] += delta

                try:
                    dt = datetime.strptime(date_str, '%Y-%m-%d')
                    w_idx = dt.weekday()
                    weekday_stats[w_idx]['amount_cents'] += delta
                    weekday_stats[w_idx]['count'] += 1
                except ValueError:
                    pass
            else:
                refund_total += -delta
                cat_stats[eff_cat]['refund_cents'] += -delta

    # Category shares use gross spending; refunds remain a separate amount.
    sorted_cats = sorted(cat_stats.items(), key=lambda x: (-x[1]['gross_cents'], x[0]))
    positive_cat_total = gross_expense

    category_details = []
    budget_buckets = {
        'essential': {'key': 'essential', 'label': 'Zorunlu İhtiyaçlar', 'amount_cents': 0, 'count': 0, 'color': '#254e43'},
        'discretionary': {'key': 'discretionary', 'label': 'İsteğe Bağlı / Esnek', 'amount_cents': 0, 'count': 0, 'color': '#c87d55'},
        'financial': {'key': 'financial', 'label': 'Finansal & Yasal', 'amount_cents': 0, 'count': 0, 'color': '#7f5539'},
        'unassigned': {'key': 'unassigned', 'label': 'Kategorisiz / Diğer', 'amount_cents': 0, 'count': 0, 'color': '#8d99ae'},
    }

    for idx, (cat_name, st) in enumerate(sorted_cats):
        meta = resolve_category_meta(cat_name, idx)
        net_val = st['net_cents']
        pos_val = st['gross_cents']
        share_pct = round((pos_val * 100.0 / positive_cat_total), 1) if positive_cat_total > 0 else 0.0
        avg_cents = round(st['gross_cents'] / st['count']) if st['count'] > 0 else 0
        category_details.append({
            'category': cat_name,
            'amount_cents': net_val,
            'gross_cents': st['gross_cents'],
            'refund_cents': st['refund_cents'],
            'count': st['count'],
            'share_pct': share_pct,
            'avg_cents': avg_cents,
            'budget_group': meta['budget_group'],
            'budget_group_label': meta['budget_group_label'],
            'continuity': meta['continuity'],
            'continuity_label': meta['continuity_label'],
            'color': meta['color'],
        })
        bgroup = meta['budget_group'] if meta['budget_group'] in budget_buckets else 'unassigned'
        budget_buckets[bgroup]['amount_cents'] += pos_val
        budget_buckets[bgroup]['count'] += st['count']

    for b in budget_buckets.values():
        b['share_of_expense_pct'] = round((b['amount_cents'] * 100.0 / positive_cat_total), 1) if positive_cat_total > 0 else 0.0
        b['share_of_income_pct'] = round((b['amount_cents'] * 100.0 / income), 1) if income > 0 else None

    # Continuity & behavior groups (Sabit & Düzenli vs Değişken Günlük vs Tekil Büyük)
    spend_values = sorted(r['spend_cents'] for r in expense_rows)
    tx_count = len(spend_values)
    avg_expense = round(gross_expense / tx_count) if tx_count > 0 else 0
    if tx_count == 0:
        median_expense = 0
    elif tx_count % 2 == 1:
        median_expense = spend_values[tx_count // 2]
    else:
        median_expense = round((spend_values[tx_count // 2 - 1] + spend_values[tx_count // 2]) / 2)

    major_threshold = max(250_000, round(avg_expense * 2.2)) if avg_expense > 0 else 250_000
    continuity_buckets = {
        'fixed_recurring': {'key': 'fixed_recurring', 'label': 'Düzenli gider adayları', 'amount_cents': 0, 'count': 0, 'color': '#3a6b5c'},
        'variable_routine': {'key': 'variable_routine', 'label': 'Değişken Günlük Harcamalar', 'amount_cents': 0, 'count': 0, 'color': '#c87d55'},
        'one_off_major': {'key': 'one_off_major', 'label': 'Tekil & Büyük Harcamalar', 'amount_cents': 0, 'count': 0, 'color': '#6d597a'},
    }
    size_tiers = {
        'micro': {'key': 'micro', 'label': 'Küçük / Mikro (≤ 250 TL)', 'amount_cents': 0, 'count': 0, 'color': '#6b9080'},
        'standard': {'key': 'standard', 'label': 'Standart (250 – 2.500 TL)', 'amount_cents': 0, 'count': 0, 'color': '#457b9d'},
        'high': {'key': 'high', 'label': 'Yüksek (> 2.500 TL)', 'amount_cents': 0, 'count': 0, 'color': '#b56576'},
    }

    for r in expense_rows:
        val = r['spend_cents']
        meta = resolve_category_meta(r['effective_category'])
        m_name = clean_merchant_name(r['description'], r['bank_type'], r['effective_category'])
        if meta['continuity'] == 'fixed_recurring':
            c_key = 'fixed_recurring'
        elif meta['continuity'] == 'one_off_major' or val >= major_threshold:
            c_key = 'one_off_major'
        else:
            c_key = 'variable_routine'
        continuity_buckets[c_key]['amount_cents'] += val
        continuity_buckets[c_key]['count'] += 1

        if val <= 25_000:
            t_key = 'micro'
        elif val <= 250_000:
            t_key = 'standard'
        else:
            t_key = 'high'
        size_tiers[t_key]['amount_cents'] += val
        size_tiers[t_key]['count'] += 1

    for c in continuity_buckets.values():
        c['share_pct'] = round((c['amount_cents'] * 100.0 / gross_expense), 1) if gross_expense > 0 else 0.0
    for s in size_tiers.values():
        s['share_pct'] = round((s['amount_cents'] * 100.0 / gross_expense), 1) if gross_expense > 0 else 0.0

    # Weekday stats
    for w in weekday_stats:
        w['share_pct'] = round((w['amount_cents'] * 100.0 / gross_expense), 1) if gross_expense > 0 else 0.0
    weekend_cents = sum(w['amount_cents'] for w in weekday_stats if w['is_weekend'])
    weekend_share_pct = round((weekend_cents * 100.0 / gross_expense), 1) if gross_expense > 0 else 0.0

    # Daily series & active span
    daily_series = []
    for d_key in sorted(daily_stats.keys()):
        d_val = daily_stats[d_key]
        top_cat = max(d_val['categories'].items(), key=lambda x: x[1])[0] if d_val['categories'] else 'Kategorisiz'
        daily_series.append({
            'date': d_key,
            'amount_cents': d_val['amount_cents'],
            'count': d_val['count'],
            'top_category': top_cat,
        })

    period_dates = sorted(str(r['booked_at'])[:10] for r in rows)
    period_start = period_dates[0] if period_dates else None
    period_end = period_dates[-1] if period_dates else None
    if period_dates:
        try:
            d_first = datetime.strptime(period_start, '%Y-%m-%d').date()
            d_last = datetime.strptime(period_end, '%Y-%m-%d').date()
            span_days = max(1, (d_last - d_first).days + 1)
        except ValueError:
            span_days = max(1, len(daily_series))
        active_spend_days = len(daily_series)
        daily_burn_cents = round(gross_expense / span_days)
        projected_monthly_cents = None
        peak_day = max(daily_series, key=lambda x: x['amount_cents']) if daily_series else None
    else:
        span_days = 0
        active_spend_days = 0
        daily_burn_cents = 0
        projected_monthly_cents = None
        peak_day = None

    # Top merchants
    top_merchants = []
    for m_name, m_st in sorted(merchant_stats.items(), key=lambda x: (-x[1]['amount_cents'], x[0]))[:8]:
        top_merchants.append({
            'name': m_name,
            'category': m_st['category'],
            'amount_cents': m_st['amount_cents'],
            'count': m_st['count'],
            'share_pct': round((m_st['amount_cents'] * 100.0 / gross_expense), 1) if gross_expense > 0 else 0.0,
            'avg_cents': round(m_st['amount_cents'] / m_st['count']) if m_st['count'] > 0 else 0,
            'is_recurring': m_st['count'] >= 2,
        })

    # Largest single expense
    max_expense_row = max(expense_rows, key=lambda x: x['spend_cents']) if expense_rows else None
    max_expense = {
        'description': clean_merchant_name(max_expense_row['description'], max_expense_row['bank_type'], max_expense_row['effective_category']),
        'category': max_expense_row['effective_category'],
        'amount_cents': max_expense_row['spend_cents'],
        'booked_at': max_expense_row['date'],
    } if max_expense_row else None

    # Investment & savings metrics
    investment_outflow = by_kind.get('investment', {}).get('outflow_cents', 0)
    investment_inflow = by_kind.get('investment', {}).get('inflow_cents', 0)
    net_investment_cents = max(0, investment_outflow - investment_inflow)
    savings_cents = income - expense if income > 0 else None
    savings_rate_pct = round(((income - expense) * 100.0 / income), 1) if income > 0 else None

    # Deterministic Financial Situation Profile
    discretionary_cents = budget_buckets['discretionary']['amount_cents']
    essential_cents = budget_buckets['essential']['amount_cents']
    discretionary_share_pct = budget_buckets['discretionary']['share_of_expense_pct']
    essential_share_pct = budget_buckets['essential']['share_of_expense_pct']

    profile = {'code': 'recorded_balance'}

    # Describe recorded data, without inventing a financial-health score.
    coverage_pct = round((len(rows)-unclassified)*100/len(rows), 1) if rows else None
    if not rows:
        profile.update(code='empty', title='Veri Bekleniyor', summary='Banka dökümü, manuel işlem veya onaylı fiş ekleyin.', severity='neutral')
    elif unclassified:
        profile.update(code='incomplete', title='Eksik Sınıflandırmayla Dönem Özeti', summary=f'{unclassified} hareket gelir/gider hesabına henüz dahil değil. Aşağıdaki sonuçlar sınıflandırılmış kayıtlarla sınırlıdır.', severity='warning')
    elif income == 0 and gross_expense == 0 and refund_total == 0:
        profile.update(code='no_income_expense', title='Gelir / Gider Verisi Yok', summary='Kayıtlar yalnızca transfer, yatırım veya nakit hareketlerinden oluşuyor.', severity='neutral')
    elif income == 0:
        profile.update(code='expense_only', title='Gelir Kaydı Olmadan Harcama Özeti', summary='Gelir kaydı yok; tasarruf oranı ve finansal yeterlilik hesaplanamaz. Giderler ve iadeler ayrı gösterilir.', severity='neutral')
    else:
        profile.update(title='Kayıtlı Gelir / Gider Farkı', summary=f'Sınıflandırılmış gelir ile net gider arasındaki fark {lira(income-expense)} TL. Bu fark, hesap bakiyesi veya doğrulanmış birikim değildir.', severity='neutral')
    profile['classification_pct'] = coverage_pct

    # What-if scenarios concern the selected records, never an assumed month/year.
    scenarios = []
    if discretionary_cents > 0:
        save_20 = round(discretionary_cents * 0.20)
        scenarios.append({
            'id': 'discretionary_20',
            'title': 'İsteğe Bağlı Harcamalarda %20 Tasarruf',
            'description': 'Yeme içme, alışveriş ve eğlence gibi esnek kalemlerde %20 kontrol sağlandığında:',
            'period_saving_cents': save_20,
            'target_group': 'İsteğe Bağlı',
        })
    if category_details and category_details[0]['gross_cents'] > 0:
        lead = category_details[0]
        save_top = round(lead['gross_cents'] * 0.15)
        scenarios.append({
            'id': 'top_category_15',
            'title': f'{lead["category"]} Kaleminde %15 Optimizasyon',
            'description': f'En büyük gider kalemin olan {lead["category"]} (%{lead["share_pct"]} pay) harcamasını %15 azalttığında:',
            'period_saving_cents': save_top,
            'target_group': lead['category'],
        })
    micro_and_fee = sum(r['spend_cents'] for r in expense_rows
                        if r['kind'] != 'tax' and (r['spend_cents'] <= 25_000 or r['kind'] == 'fee'))
    if micro_and_fee > 0:
        save_micro = round(micro_and_fee * 0.25)
        scenarios.append({
            'id': 'micro_fee_25',
            'title': 'Küçük Harcamalar ve Banka Masraflarında %25 Senaryosu',
            'description': 'Vergiler hariç 250 TL ve altındaki giderler ile banka masrafları bir kez sayılır. Azaltılabilir oldukları varsayılır; bu bir öneri değildir.',
            'period_saving_cents': save_micro,
            'target_group': 'Mikro & Finansal',
        })

    category_caps = []  # No user budget exists yet; arbitrary caps are misleading.

    # Deterministic Finance Assistant Insights
    insights = []
    if category_details and category_details[0]['gross_cents'] > 0:
        top = category_details[0]
        insights.append({
            'type': 'warning' if top['share_pct'] >= 45 else 'info',
            'topic': 'categories',
            'title': f'Brüt Harcamada En Yüksek Pay: {top["category"]} (%{top["share_pct"]})',
            'detail': f'Toplam {top["count"]} işlemde brüt {lira(top["gross_cents"])} TL harcandı. İşlem başına ortalama {lira(top["avg_cents"])} TL.',
        })

    if positive_cat_total > 0:
        insights.append({
            'type': 'info',
            'topic': 'budget',
            'title': f'İhtiyaç / İstek Dengesi: %{essential_share_pct} Zorunlu · %{discretionary_share_pct} Esnek',
            'detail': (
                'Kategori eşlemesine göre esnek giderlerin brüt harcama içindeki payı gösterilir. Kullanıcının ihtiyaçlarına göre gruplar değişebilir.'
                if discretionary_share_pct <= 35 else
                f'İsteğe bağlı harcamalar toplam giderin %{discretionary_share_pct} kadarını oluşturuyor. %20 kesinti ile dönemde {lira(round(discretionary_cents * 0.2))} TL kazanılabilir.'
            ),
        })

    if gross_expense > 0 and weekend_share_pct >= 38:
        insights.append({
            'type': 'warning',
            'topic': 'rhythm',
            'title': f'Hafta Sonu Harcama Yoğunluğu (%{weekend_share_pct})',
            'detail': 'Harcamaların önemli bir kısmı Cumartesi ve Pazar günlerinde yoğunlaşıyor. Hafta sonu planlı limit belirlemek etkili olabilir.',
        })
    elif peak_day and gross_expense > 0:
        insights.append({
            'type': 'info',
            'topic': 'rhythm',
            'title': f'Günlük Harcama Temposu: {lira(daily_burn_cents)} TL / gün',
            'detail': f'En yüksek çıkış {peak_day["date"]} tarihinde ({lira(peak_day["amount_cents"])} TL · {peak_day["top_category"]}) gerçekleşti.',
        })

    if size_tiers['micro']['count'] >= 3:
        insights.append({
            'type': 'info',
            'topic': 'merchants',
            'title': f'Küçük Harcama Birikimi ({size_tiers["micro"]["count"]} işlem)',
            'detail': f'250 TL altındaki küçük harcamalar toplam {lira(size_tiers["micro"]["amount_cents"])} TL (%{size_tiers["micro"]["share_pct"]}) tutuyor.',
        })

    if len(monthly) >= 2:
        m_keys = sorted(monthly.keys())
        curr_m, prev_m = monthly[m_keys[-1]], monthly[m_keys[-2]]
        if prev_m['outflow_cents'] > 0:
            diff_pct = round(((curr_m['outflow_cents'] - prev_m['outflow_cents']) * 100.0 / prev_m['outflow_cents']), 1)
            insights.append({
                'type': 'warning' if diff_pct > 10 else ('positive' if diff_pct < -5 else 'info'),
                'topic': 'rhythm',
                'title': f'Aylık Çıkış Değişimi: {"+" if diff_pct > 0 else ""}%{diff_pct}',
                'detail': f'Son dönem ({m_keys[-1]}) çıkışı önceki kayıtlı aya ({m_keys[-2]}) göre {"artış" if diff_pct > 0 else "azalış"} gösterdi.',
            })

    if unclassified > 0:
        insights.append({
            'type': 'action',
            'topic': 'categories',
            'title': f'{unclassified} Sınıflandırılmamış İşlem Mevcut',
            'detail': (
                f'Deterministik motor bu kayıtların {unclassified_candidates["actionable_count"]} tanesi için otomatik tür ve kategori önerisi hazırladı.'
                if unclassified_candidates['actionable_count'] else
                'Gelir/gider grafiklerinin tam doğruluğu için belirsiz kayıtları sınıflandırın.'
            ),
        })

    if refund_total > 0:
        insights.append({
            'type': 'positive',
            'topic': 'budget',
            'title': f'İade Mahsubu: {lira(refund_total)} TL Giderden Düşüldü',
            'detail': 'İadeler net giderden düşülür; brüt harcama grafiklerinde ayrı açıklanır. Kategorisiz iadeler belirli bir alışverişle otomatik eşleştirilmez.',
        })

    unclassified_preview = {
        'count': unclassified,
        'actionable_count': unclassified_candidates['actionable_count'],
        'fast_without_category_count': unclassified_candidates['fast_without_category_count'],
        'likely_expense_cents': unclassified_candidates['expense_cents'],
        'likely_income_cents': unclassified_candidates['income_cents'],
        'other_cents': unclassified_candidates['other_cents'],
        'categories': [
            {'category': k, 'amount_cents': v}
            for k, v in sorted(unclassified_candidates['categories'].items(), key=lambda x: (-x[1], x[0]))
        ],
    }

    # Restrict monthly comparisons to observed records; no claim of full coverage.
    for insight in insights:
        if insight['title'].startswith('Aylık Çıkış Değişimi'):
            insight['detail'] += ' Aylar kısmi olabilir; nakit çıkışına transfer ve yatırım hareketleri dahildir.'
    receipt_expenses = [r for r in expense_rows if r.get('receipt_count', 0) > 0]
    receipt_gross = sum(r['spend_cents'] for r in receipt_expenses)
    return {
        'profile': profile,
        'coverage': {
            'period_start': period_start, 'period_end': period_end,
            'classification_pct': coverage_pct, 'receipt_tx_count': len(receipt_expenses),
            'receipt_expense_cents': receipt_gross,
            'receipt_share_pct': round(receipt_gross*100/gross_expense, 1) if gross_expense else None,
            'statement_tx_count': sum(bool(r.get('batch_id')) for r in rows),
            'manual_tx_count': sum(not r.get('batch_id') for r in rows),
        },
        'kpis': {
            'net_expense_cents': expense,
            'gross_expense_cents': gross_expense,
            'refund_cents': refund_total,
            'expense_tx_count': tx_count,
            'avg_expense_cents': avg_expense,
            'median_expense_cents': median_expense,
            'max_expense': max_expense,
            'daily_burn_cents': daily_burn_cents,
            'projected_monthly_cents': projected_monthly_cents,
            'active_spend_days': active_spend_days,
            'span_days': span_days,
            'savings_cents': savings_cents,
            'savings_rate_pct': savings_rate_pct,
            'net_investment_cents': net_investment_cents,
            'discretionary_share_pct': discretionary_share_pct,
            'essential_share_pct': essential_share_pct,
            'weekend_share_pct': weekend_share_pct,
            'top_category': category_details[0] if category_details else None,
        },
        'category_details': category_details,
        'budget_groups': [
            budget_buckets['essential'],
            budget_buckets['discretionary'],
            budget_buckets['financial'],
            *([budget_buckets['unassigned']] if budget_buckets['unassigned']['amount_cents'] > 0 else []),
        ],
        'continuity_groups': [
            continuity_buckets['fixed_recurring'],
            continuity_buckets['variable_routine'],
            continuity_buckets['one_off_major'],
        ],
        'size_tiers': [
            size_tiers['micro'],
            size_tiers['standard'],
            size_tiers['high'],
        ],
        'weekdays': weekday_stats,
        'daily': daily_series,
        'peak_day': peak_day,
        'merchants': top_merchants,
        'scenarios': scenarios,
        'category_caps': category_caps,
        'insights': insights,
        'unclassified_preview': unclassified_preview,
    }
