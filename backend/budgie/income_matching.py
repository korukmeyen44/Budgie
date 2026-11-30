import re
from collections import Counter, defaultdict

from fastapi import HTTPException

from .importer import normalize


SOURCE_PATTERNS = {
    'salary': r'\b(maas|maasi|bordro|salary)\b',
    'rental': r'\b(kira|kirasi)\b',
    'pension': r'\bemekli\s+maas[i]?\b',
    'freelance': r'\b(serbest calisma|freelance)\b',
    'interest': r'\b(faiz|kar payi)\b',
    'dividend': r'\b(temettu|dividend)\b',
    'scholarship': r'\b(burs|bursu)\b',
    'alimony': r'\b(nafaka|nafakasi)\b',
}
NON_PAYMENT = r'\b(iade|iadesi|iptal|depozito|virman|duzeltme|kira yardimi)\b'


def month_bounds(month):
    if re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', month) and month[:4] != '0000':
        year, number = map(int, month.split('-'))
        end = f'{year + 1:04d}-01' if number == 12 and year < 9999 else f'{year:04d}-{number + 1:02d}'
        return month, end
    raise HTTPException(422, 'Ayı YYYY-AA biçiminde seçin.')


def payment_state(db, user_id, month, items):
    start, end = month_bounds(month)
    rows = db.execute('''SELECT t.id,t.booked_at,t.amount_cents,t.description,t.bank_type,t.account_id,
                                a.name AS account_name,p.income_id
                         FROM accounts a JOIN transactions t ON t.account_id=a.id
                         LEFT JOIN recurring_income_payments p ON p.transaction_id=t.id
                         WHERE a.user_id=? AND t.batch_id IS NOT NULL AND t.amount_cents>0
                           AND t.kind IN ('income','unclassified') AND t.booked_at>=? AND t.booked_at<?
                         ORDER BY t.booked_at DESC,t.id''', (user_id, start, end)).fetchall() if items else []
    last_accounts = {}
    if items:
        history = db.execute('''SELECT p.income_id,t.account_id FROM recurring_income_payments p
            JOIN recurring_income i ON i.id=p.income_id JOIN transactions t ON t.id=p.transaction_id
            WHERE i.user_id=? AND p.month<? ORDER BY p.month DESC''', (user_id, month)).fetchall()
        for row in history:
            last_accounts.setdefault(row['income_id'], row['account_id'])

    linked, available, by_amount = {}, [], defaultdict(list)
    for row in rows:
        tx = dict(row)
        income_id = tx.pop('income_id')
        bank_type = tx.pop('bank_type')
        account_id = tx.pop('account_id')
        if income_id:
            linked[income_id] = tx
        else:
            available.append(tx)
            signal = normalize(f'{bank_type} {tx["description"]}')
            if not re.search(NON_PAYMENT, signal):
                by_amount[tx['amount_cents']].append((tx['id'], account_id, signal))

    suggestions = {}
    for item in items:
        pattern = SOURCE_PATTERNS.get(item['source'])
        if not pattern or item['id'] in linked:
            continue
        last_account = last_accounts.get(item['id'])
        suggestions[item['id']] = [tx_id for tx_id, account_id, signal in by_amount[item['monthly_amount_cents']]
            if (not last_account or account_id == last_account) and re.search(pattern, signal)
            and (item['source'] != 'salary' or not re.search(SOURCE_PATTERNS['pension'], signal))]
    competition = Counter(tx_id for ids in suggestions.values() for tx_id in ids)
    return {
        'month': month, 'linked': linked, 'available': available, 'suggestions': suggestions,
        'ambiguous': [tx_id for tx_id, count in competition.items() if count > 1],
    }


def require_income(db, user_id, income_id):
    if not db.execute('SELECT id FROM recurring_income WHERE id=? AND user_id=?', (income_id, user_id)).fetchone():
        raise HTTPException(404, 'Gelir kaydı bulunamadı.')


def link_payment(db, user_id, income_id, month, transaction_id):
    month_bounds(month)
    require_income(db, user_id, income_id)
    tx = db.execute('''SELECT t.booked_at,t.amount_cents,t.kind,t.batch_id
                       FROM transactions t JOIN accounts a ON a.id=t.account_id
                       WHERE t.id=? AND a.user_id=?''', (transaction_id, user_id)).fetchone()
    if not tx:
        raise HTTPException(404, 'Banka hareketi bulunamadı.')
    if (tx['booked_at'][:7] != month or not tx['batch_id'] or tx['amount_cents'] <= 0
            or tx['kind'] not in ('income', 'unclassified')):
        raise HTTPException(422, 'Seçilen aya ait uygun bir banka girişi seçin.')

    inserted = db.execute('''INSERT INTO recurring_income_payments(income_id,month,transaction_id)
                             VALUES (?,?,?) ON CONFLICT DO NOTHING''', (income_id, month, transaction_id))
    if not inserted.rowcount and not db.execute('''SELECT 1 FROM recurring_income_payments
        WHERE income_id=? AND month=? AND transaction_id=?''', (income_id, month, transaction_id)).fetchone():
        raise HTTPException(409, 'Gelir veya banka hareketi zaten eşleştirilmiş.')
    if tx['kind'] == 'unclassified':
        db.execute("UPDATE transactions SET kind='income' WHERE id=?", (transaction_id,))
