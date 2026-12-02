import io
import json
import os
import secrets
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from budgie.app import app, hashed
from budgie.db import connect
from budgie.importer import money, parse_statement


@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('BUDGIE_DATA_DIR',str(tmp_path))
    monkeypatch.setenv('APP_ENV','development')
    monkeypatch.delenv('SUPABASE_URL',raising=False)
    monkeypatch.delenv('SUPABASE_SECRET_KEY',raising=False)
    if os.environ.get('TEST_DATABASE_URL'):
        monkeypatch.setenv('DATABASE_URL',os.environ['TEST_DATABASE_URL'])
    else:
        monkeypatch.delenv('DATABASE_URL',raising=False)
    with TestClient(app) as c:
        with connect() as db:
            db.execute('DELETE FROM users')
            db.execute('DELETE FROM invites')
            db.execute('DELETE FROM login_attempts')
        yield c


def signup(client,email='first@example.test'):
    invite=secrets.token_urlsafe(32)
    with connect() as db:
        db.execute('INSERT INTO invites(hash,expires) VALUES (?,?)',(hashed(invite),int(time.time())+1000))
    response=client.post('/auth/register',json={'email':email,'password':'correct-horse-123','invite':invite})
    assert response.status_code==201,response.text
    result=client.post('/auth/login',json={'email':email,'password':'correct-horse-123'})
    assert result.status_code==200,result.text
    return {'Authorization':'Bearer '+result.json()['access_token']}


def account(client,headers,name='Test banka'):
    return client.post('/accounts',headers=headers,json={'name':name}).json()['id']


def upload(client,headers,account_id,data=None):
    data=data or 'Tarih;Tutar;Açıklama\n2026-10-01;5000,00;Para girişi\n2026-10-02;-250,50;Market\n'
    return client.post(f'/imports/{account_id}/preview',headers=headers,files={'file':('statement.csv',data.encode('utf-8'),'text/csv')})


def test_import_dedupe_undo_and_financial_semantics(client):
    headers=signup(client);aid=account(client,headers)
    first=upload(client,headers,aid)
    assert first.status_code==200,first.text
    assert client.get('/transactions',headers=headers).json()['total']==0
    preview=first.json()
    result=client.post('/imports/'+preview['id']+'/confirm',headers=headers,json={})
    assert result.json()['added']==2,result.text
    report=client.get('/reports',headers=headers).json()
    assert report['inflow_cents']==500000
    assert report['outflow_cents']==25050
    assert report['classified_income_cents']==0
    assert report['classified_expense_cents']==0
    assert report['unclassified_count']==2
    repeated=upload(client,headers,aid).json()
    assert repeated['duplicate_count']==2
    assert client.post('/imports/'+repeated['id']+'/confirm',headers=headers,json={}).json()['added']==0
    tx=client.get('/transactions',headers=headers).json()['items'][0]
    assert client.patch('/transactions/'+tx['id'],headers=headers,json={'kind':'expense','category':'Market'}).status_code==200
    assert client.get('/reports',headers=headers).json()['classified_expense_cents']==25050
    assert client.get('/accounts',headers=headers).json()[0]['balance_cents']==474950
    assert client.delete('/imports/'+result.json()['batch_id'],headers=headers).status_code==200
    assert client.get('/transactions',headers=headers).json()['total']==0


def test_ownership_on_every_data_path(client):
    first=signup(client);second=signup(client,'second@example.test')
    aid=account(client,first)
    p=upload(client,first,aid).json()
    assert upload(client,second,aid).status_code==404
    assert client.post('/imports/'+p['id']+'/confirm',headers=second,json={}).status_code==404
    batch=client.post('/imports/'+p['id']+'/confirm',headers=first,json={}).json()['batch_id']
    tx=client.get('/transactions',headers=first).json()['items'][0]['id']
    assert client.get('/accounts',headers=second).json()==[]
    assert client.get('/transactions',headers=second).json()['total']==0
    assert client.get('/reports?account_id='+aid,headers=second).json()['count']==0
    assert client.patch('/transactions/'+tx,headers=second,json={'kind':'expense'}).status_code==404
    assert client.get('/transactions/'+tx+'/receipts',headers=second).status_code==404
    assert client.delete('/imports/'+batch,headers=second).status_code==404
    assert client.get('/accounts').status_code==401


def test_recurring_income_is_private_and_separate_from_booked_income(client):
    path = '/recurring-income'
    owner = signup(client)
    other = signup(client, 'other@example.test')
    salary = {'source': 'salary', 'monthly_amount_cents': 3_500_050}
    rent = {'source': 'rental', 'monthly_amount_cents': 1_200_000}
    assert client.get(path).status_code == 401
    assert client.post(path, headers=owner, json={**salary, 'source': 'unknown'}).status_code == 422
    for amount in (0, -1, 1.5, True, 10**12 + 1):
        assert client.post(path, headers=owner, json={**salary, 'monthly_amount_cents': amount}).status_code == 422

    created = client.post(path, headers=owner, json=salary)
    assert created.status_code == 201, created.text
    salary_id = created.json()['id']
    rent_id = client.post(path, headers=owner, json=rent).json()['id']
    salary_path = f'{path}/{salary_id}'
    assert client.get(path, headers=other).json()['items'] == []
    assert client.put(salary_path, headers=other, json=salary).status_code == 404
    assert client.delete(salary_path, headers=other).status_code == 404

    revised = {**salary, 'monthly_amount_cents': 3_700_075}
    assert client.put(salary_path, headers=owner, json=revised).status_code == 200
    assert client.delete(f'{path}/{rent_id}', headers=owner).status_code == 200
    income = client.get(path, headers=owner).json()
    assert income['currency'] == 'TRY'
    assert {'id': 'salary', 'label': 'Maaş'} in income['sources']
    assert income['items'] == [{'id': salary_id, **revised}]
    assert income['total_monthly_cents'] == revised['monthly_amount_cents']

    aid = account(client, owner)
    booked = {'account_id': aid, 'booked_at': '2026-10-03', 'amount_cents': 10000, 'kind': 'income'}
    assert client.post('/transactions', headers=owner, json=booked).status_code == 201
    assert client.get('/transactions', headers=owner).json()['total'] == 1
    assert client.get('/accounts', headers=owner).json()[0]['balance_cents'] == 10000
    assert client.get('/reports', headers=owner).json()['classified_income_cents'] == 10000

    for headers, expected in ((owner, income['items']), (other, [])):
        exported = client.get('/export', headers=headers)
        with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
            assert json.loads(archive.read('budgie.json'))['recurring_income'] == expected

    assert client.request('DELETE', '/me', headers=owner, json={'password': 'correct-horse-123'}).status_code == 200
    with connect() as db:
        assert db.execute('SELECT COUNT(*) AS n FROM recurring_income').fetchone()['n'] == 0


def test_match_income_uses_one_bank_transaction_and_follows_import_undo(client):
    owner = signup(client)
    other = signup(client, 'other@example.test')
    aid = account(client, owner)
    income = {'source': 'salary', 'monthly_amount_cents': 3_500_000}
    iid = client.post('/recurring-income', headers=owner, json=income).json()['id']
    other_iid = client.post('/recurring-income', headers=other, json=income).json()['id']
    month = '2026-10'
    path = f'/recurring-income/{iid}/payments/{month}'
    csv = ('Tarih;Tutar;Açıklama\n2026-10-03;35000,00;Örnek AŞ Maaş ödemesi\n'
           '2026-10-04;35000,00;Gelen EFT\n2026-10-05;35000,00;Maaş iadesi\n'
           '2026-10-06;35000,00;Emekli maaşı\n2026-11-03;34900,00;Örnek AŞ Maaş ödemesi\n')
    preview = upload(client, owner, aid, csv).json()
    batch = client.post(f'/imports/{preview["id"]}/confirm', headers=owner, json={}).json()
    assert batch['added'] == 5
    records = client.get(f'/transactions?month={month}', headers=owner).json()['items']
    salary, eft = [next(tx for tx in records if text in tx['description']) for text in ('Örnek AŞ', 'Gelen EFT')]
    salary_body = {'transaction_id': salary['id']}
    eft_body = {'transaction_id': eft['id']}
    assert client.get('/recurring-income?month=2026-13', headers=owner).status_code == 422
    before = client.get(f'/recurring-income?month={month}', headers=owner).json()['payments']
    assert before['suggestions'][iid] == [salary['id']]
    assert before['linked'] == {}
    assert client.get(f'/recurring-income?month={month}', headers=other).json()['payments']['available'] == []
    assert client.put(path, headers=other, json=salary_body).status_code == 404
    assert client.put(f'/recurring-income/{other_iid}/payments/{month}', headers=other, json=salary_body).status_code == 404
    assert client.put(f'/recurring-income/{iid}/payments/2026-11', headers=owner, json=salary_body).status_code == 422

    for _ in range(2):
        assert client.put(path, headers=owner, json=salary_body).status_code == 200
    assert client.put(path, headers=owner, json=eft_body).status_code == 409
    second_iid = client.post('/recurring-income', headers=owner, json=income).json()['id']
    assert client.put(f'/recurring-income/{second_iid}/payments/{month}', headers=owner, json=salary_body).status_code == 409
    paid = client.get(f'/recurring-income?month={month}', headers=owner).json()['payments']
    assert paid['linked'][iid]['id'] == salary['id']
    assert salary['id'] not in [tx['id'] for tx in paid['available']]
    report = client.get(f'/reports?month={month}', headers=owner).json()
    assert (report['count'], report['inflow_cents'], report['classified_income_cents']) == (4, 14_000_000, 3_500_000)
    with zipfile.ZipFile(io.BytesIO(client.get('/export', headers=owner).content)) as archive:
        assert json.loads(archive.read('budgie.json'))['recurring_income_payments'] == [
            {'income_id': iid, 'month': month, **salary_body}]

    november_path = f'/recurring-income/{iid}/payments/2026-11'
    november = client.get('/recurring-income?month=2026-11', headers=owner).json()['payments']
    assert november['linked'] == {} and not november['suggestions'][iid]
    assert client.put(november_path, headers=owner, json={'transaction_id': november['available'][0]['id']}).status_code == 200
    assert client.delete(path, headers=owner).status_code == 200
    assert client.get(f'/reports?month={month}', headers=owner).json()['classified_income_cents'] == 3_500_000
    again = client.get(f'/recurring-income?month={month}', headers=owner).json()['payments']
    assert again['ambiguous'] == [salary['id']]
    assert client.put(path, headers=owner, json=salary_body).status_code == 200
    assert client.patch(f'/transactions/{salary["id"]}', headers=owner, json={'kind': 'transfer'}).status_code == 200
    response = client.get(f'/recurring-income?month={month}', headers=owner).json()['payments']
    assert response['linked'] == {} and salary['id'] not in [tx['id'] for tx in response['available']]
    assert client.put(path, headers=owner, json=salary_body).status_code == 422
    assert client.delete(f'/imports/{batch["batch_id"]}', headers=owner).status_code == 200
    assert client.get('/recurring-income?month=2026-11', headers=owner).json()['payments']['linked'] == {}


def test_receipt_attachment_privacy_export_and_deletion(client):
    headers=signup(client);aid=account(client,headers)
    tx=client.post('/transactions',headers=headers,json={'account_id':aid,'booked_at':'2026-10-03','amount_cents':-20000,'kind':'expense'}).json()['id']
    image=io.BytesIO();Image.new('RGB',(20,30),'white').save(image,'PNG')
    result=client.post(f'/transactions/{tx}/receipts',headers=headers,files={'file':('receipt.png',image.getvalue(),'image/png')})
    assert result.status_code==201,result.text
    rid=result.json()['id']
    assert client.get('/receipts/'+rid).status_code==401
    second=signup(client,'other@example.test')
    assert client.get('/receipts/'+rid,headers=second).status_code==404
    assert client.get('/receipts/'+rid,headers=headers).headers['content-type']=='image/jpeg'
    assert client.get('/transactions',headers=headers).json()['total']==1
    assert client.get('/reports',headers=headers).json()['outflow_cents']==20000
    archive=client.get('/export',headers=headers)
    assert archive.status_code==200,archive.text
    with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
        assert len(json.loads(z.read('budgie.json'))['transactions'])==1
        assert 'receipts/'+rid+'.jpg' in z.namelist()
    assert client.delete('/transactions/'+tx,headers=headers).status_code==409
    assert client.delete('/receipts/'+rid,headers=headers).status_code==200
    assert client.delete('/transactions/'+tx,headers=headers).status_code==200
    assert client.post(f'/transactions/{tx}/receipts',headers=headers,files={'file':('evil.html',b'<script>alert(1)</script>','image/png')}).status_code==422
    assert client.request('DELETE','/me',headers=headers,json={'password':'correct-horse-123'}).status_code==200
    assert client.get('/accounts',headers=headers).status_code==401


def test_invite_and_session_revocation(client):
    assert client.post('/auth/register',json={'email':'x@example.test','password':'correct-horse-123','invite':'invalid-invite-token-long'}).status_code==400
    headers=signup(client)
    assert client.post('/auth/login',json={'email':'first@example.test','password':'wrong'}).status_code==401
    assert client.post('/auth/logout',headers=headers).status_code==200
    assert client.get('/accounts',headers=headers).status_code==401


def test_invalid_file_is_atomic_and_upload_is_bounded(client):
    headers=signup(client);aid=account(client,headers)
    data='Tarih;Tutar;Açıklama\n2026-10-01;100;Valid\ninvalid;xx;Invalid\n'
    parsed=upload(client,headers,aid,data).json()
    assert len(parsed['errors'])==1
    assert client.post('/imports/'+parsed['id']+'/confirm',headers=headers,json={}).status_code==422
    assert client.get('/transactions',headers=headers).json()['total']==0
    assert client.post(f'/imports/{aid}/preview',headers=headers,files={'file':('x.xlsx',b'not an excel')}).status_code==422
    assert client.post(f'/imports/{aid}/preview',headers=headers,files={'file':('x.csv',b'x'*(8*1024*1024+1))}).status_code==413


def test_xlsx_shared_id_tax_balance_and_source_account(client):
    import openpyxl
    book=openpyxl.Workbook();sheet=book.active
    sheet.append(['Hesap sahibi','Synthetic fixture'])
    sheet.append(['HESAP NO','HAREKET TARIH','İŞLEM','TUTAR','BAKİYE','İŞLEM NO','B/A','AÇIKLAMA'])
    sheet.append(['test-account','01.10.2026 10:00','Gelen FAST Anlık Ödeme',1000,1100,'shared','A','Example'])
    sheet.append(['test-account','01.10.2026 10:01','Kambiyo Muameleleri Vergisi Tahsilatı',-1,1099,'same','B','Tax'])
    sheet.append(['test-account','01.10.2026 10:01','Altın Alış',-500,599,'same','B','Asset'])
    output=io.BytesIO();book.save(output)
    parsed=parse_statement(output.getvalue(),'file.xlsx')
    assert len(parsed['records'])==3
    assert len({r['fingerprint'] for r in parsed['records']})==3
    assert parsed['opening_cents']==10000
    assert parsed['warnings']==[]
    headers=signup(client);aid=account(client,headers)
    p=client.post(f'/imports/{aid}/preview',headers=headers,files={'file':('file.xlsx',output.getvalue())}).json()
    assert client.post('/imports/'+p['id']+'/confirm',headers=headers,json={'use_statement_opening':True}).status_code==200
    assert client.get('/accounts',headers=headers).json()[0]['balance_cents']==59900
    sheet['A3']='other';sheet['A4']='other';sheet['A5']='other'
    output=io.BytesIO();book.save(output)
    assert client.post(f'/imports/{aid}/preview',headers=headers,files={'file':('file.xlsx',output.getvalue())}).status_code==409


def test_money_and_direction_rejection():
    assert money('1.234,56 TL')==123456
    assert money(-1.25)==-125
    assert money('(10,50)')==-1050
    with pytest.raises(ValueError):money('NaN')
    parsed=parse_statement('Tarih;Tutar;B/A\n2026-10-01;100;B'.encode(),'test.csv')
    assert len(parsed['errors'])==1
    foreign=parse_statement('Tarih;Tutar;Para Birimi\n2026-10-01;100;USD'.encode(),'test.csv')
    assert len(foreign['errors'])==1


def test_body_size_limit_for_chunked_requests(client):
    result=client.post('/auth/login',content=iter([b'x'*40000,b'y'*40000]),headers={'Content-Type':'application/json'})
    assert result.status_code==413


def test_login_rate_limit(client):
    for _ in range(15):
        assert client.post('/auth/login',json={'email':'none@example.test','password':'wrong'}).status_code==401
    assert client.post('/auth/login',json={'email':'none@example.test','password':'wrong'}).status_code==429


def test_cash_and_card_are_not_consumption(client):
    headers=signup(client);aid=account(client,headers)
    for kind in ['card_payment','investment','transfer','cash']:
        result=client.post('/transactions',headers=headers,json={'account_id':aid,'booked_at':'2026-10-03','amount_cents':-10000,'kind':kind})
        assert result.status_code==201,result.text
    report=client.get('/reports',headers=headers).json()
    assert report['outflow_cents']==40000
    assert report['classified_expense_cents']==0
    assert report['classified_income_cents']==0


def test_cors_and_no_store(client):
    allowed=client.get('/health',headers={'Origin':'http://localhost:5173'})
    assert allowed.headers['access-control-allow-origin']=='http://localhost:5173'
    assert allowed.headers['cache-control']=='no-store'
    foreign=client.get('/health',headers={'Origin':'https://untrusted.example'})
    assert 'access-control-allow-origin' not in foreign.headers


def test_refund_reduces_expense_without_inflating_income(client):
    headers=signup(client);aid=account(client,headers)
    for kind,amount in [('expense',-10000),('refund',3000)]:
        assert client.post('/transactions',headers=headers,json={'account_id':aid,'booked_at':'2026-10-03','amount_cents':amount,'kind':kind,'category':'Market'}).status_code==201
    report=client.get('/reports',headers=headers).json()
    assert report['classified_income_cents']==0
    assert report['classified_expense_cents']==7000
    assert report['categories']==[{'category':'Market','amount_cents':7000}]


def test_production_rejects_ephemeral_or_insecure_configuration(monkeypatch):
    monkeypatch.setenv('APP_ENV','production')
    monkeypatch.delenv('DATABASE_URL',raising=False)
    monkeypatch.delenv('SUPABASE_URL',raising=False)
    with pytest.raises(RuntimeError,match='Production'):
        with TestClient(app):pass
    from budgie.config import production_errors
    monkeypatch.setenv('DATABASE_URL','postgresql://user:password@example.test:5432/db?sslmode=disable')
    monkeypatch.setenv('SUPABASE_URL','https://example.supabase.co')
    monkeypatch.setenv('SUPABASE_SECRET_KEY','test-server-only-key')
    monkeypatch.setenv('ALLOWED_ORIGINS','https://example.test/path')
    errors=production_errors()
    assert any('sslmode' in e for e in errors)
    assert any('ORIGINS' in e for e in errors)


def test_deterministic_categorization_and_assistant_analytics(client):
    from budgie.assistant import categorize
    assert categorize('MİGROS TİCARET A.Ş.', '', 'expense', -45000) == 'Market'
    assert categorize('TRENDYOL YEMEK SİPARİŞİ', '', 'expense', -32000) == 'Yeme içme'
    assert categorize('TRENDYOL.COM ALIŞVERİŞ', '', 'expense', -89000) == 'Online Alışveriş'
    assert categorize('İGDAŞ DOĞALGAZ FATURASI', '', 'expense', -110000) == 'Faturalar'
    assert categorize('SHELL PETROL KURŞUNSUZ', '', 'expense', -180000) == 'Ulaşım'
    assert categorize('NETFLIX.COM ABONELİK', '', 'expense', -22999) == 'Abonelikler'
    assert categorize('ŞİFA ECZANESİ', '', 'expense', -34000) == 'Sağlık & Bakım'
    assert categorize('EV KİRASI EKİM', '', 'expense', -1800000) == 'Konut & Kira'
    assert categorize('', 'Kambiyo Vergisi', 'tax', -1500) == 'Vergi & Harç'
    assert categorize('', 'FAST Komisyonu', 'fee', -450) == 'Banka & Masraf'

    headers = signup(client)
    aid = account(client, headers)
    entries = [
        ('2026-10-02', 6000000, 'income', '', 'EKİM MAAŞ ÖDEMESİ'),
        ('2026-10-03', -1800000, 'expense', '', 'EV KİRA ÖDEMESİ'),
        ('2026-10-05', -250000, 'expense', '', 'MİGROS MARKET ALIŞVERİŞİ'),
        ('2026-10-06', -120000, 'expense', '', 'İSKİ SU VE İGDAŞ FATURA'),
        ('2026-10-10', -95000, 'expense', '', 'STARBUCKS KAHVE VE RESTORAN'),
        ('2026-10-11', -350000, 'expense', '', 'LC WAIKIKI GİYİM MAĞAZASI'),
        ('2026-10-12', -22000, 'fee', '', 'FAST ÜCRETİ'),
    ]
    for dt, amt, kind, cat, desc in entries:
        res = client.post('/transactions', headers=headers, json={
            'account_id': aid, 'booked_at': dt, 'amount_cents': amt, 'kind': kind, 'category': cat, 'description': desc
        })
        assert res.status_code == 201, res.text

    report = client.get('/reports', headers=headers).json()
    assistant = report['assistant']
    assert assistant['profile']['code'] == 'recorded_balance'
    assert assistant['kpis']['expense_tx_count'] == 6
    assert assistant['kpis']['top_category']['category'] == 'Konut & Kira'
    assert assistant['kpis']['essential_share_pct'] > assistant['kpis']['discretionary_share_pct']
    assert len(assistant['category_details']) == 6
    assert len(assistant['budget_groups']) >= 3
    assert len(assistant['continuity_groups']) == 3
    assert len(assistant['size_tiers']) == 3
    assert len(assistant['weekdays']) == 7
    assert len(assistant['daily']) == 6
    assert len(assistant['merchants']) >= 5
    assert len(assistant['scenarios']) >= 2
    assert len(assistant['insights']) >= 2


def test_auto_classify_endpoint_updates_unclassified_records(client):
    headers = signup(client)
    aid = account(client, headers)
    csv_data = (
        'Tarih;Tutar;Açıklama\n'
        '2026-10-01;45000,00;Maaş ödemesi\n'
        '2026-10-02;-650,00;Migros market alışverişi\n'
        '2026-10-03;-420,00;Turkcell fatura ödemesi\n'
    )
    prev = upload(client, headers, aid, csv_data).json()
    client.post('/imports/' + prev['id'] + '/confirm', headers=headers, json={})
    before = client.get('/reports', headers=headers).json()
    assert before['unclassified_count'] == 3
    assert before['assistant']['unclassified_preview']['actionable_count'] == 3

    auto_res = client.post('/transactions/auto-classify', headers=headers, json={'account_id': aid}).json()
    assert auto_res['classified_count'] == 3
    after = client.get('/reports', headers=headers).json()
    assert after['unclassified_count'] == 0
    assert after['classified_income_cents'] == 4500000
    assert after['classified_expense_cents'] == 107000
    cats = {c['category']: c['amount_cents'] for c in after['categories']}
    assert cats == {'Market': 65000, 'Faturalar': 42000}


def test_fast_import_classification_and_review(client):
    headers = signup(client)
    aid = account(client, headers)
    bank_type = 'Giden FAST Anlık Ödeme'
    csv_data = (
        'Tarih;Tutar;İşlem;Açıklama\n'
        f'2026-10-01;-5000;{bank_type};Ekim kirası payım\n'
        f'2026-10-02;-250;{bank_type};Yemeğin ücreti\n'
        '2026-10-03;-300;;FAST - Kişisel borç ödemesi\n'
        f'2026-10-04;-100;{bank_type};Masraf payı\n'
        f'2026-10-05;-200;{bank_type};\n'
        f'2026-10-06;-50;{bank_type};Kendi hesabıma\n'
        '2026-10-07;-5;FAST işlem ücreti;\n'
        '2026-10-08;700;Gelen FAST Anlık Ödeme;\n'
    )
    preview = upload(client, headers, aid, csv_data).json()
    assert [(r['kind'], r['category']) for r in preview['records']] == [
        ('expense', 'Konut & Kira'), ('expense', 'Yeme içme'), ('expense', 'Bireysel Borç Ödemesi'),
        ('unclassified', 'Kategorisiz'), ('unclassified', 'Kategorisiz'), ('transfer', ''),
        ('fee', 'Banka & Masraf'), ('unclassified', 'Kategorisiz'),
    ]
    result = client.post(f'/imports/{preview["id"]}/confirm', headers=headers, json={}).json()
    assert (result['added'], result['fast_review_count']) == (8, 3)
    pending = client.get('/transactions?kind=unclassified', headers=headers).json()['items']
    manual = next(tx for tx in pending if tx['description'] == 'Masraf payı')
    saved = client.patch(f'/transactions/{manual["id"]}', headers=headers,
                         json={'kind': 'expense', 'category': 'Market'})
    assert saved.status_code == 200
    report = client.get('/reports', headers=headers).json()
    assert report['classified_expense_cents'] == 565500
    assert report['assistant']['unclassified_preview']['fast_without_category_count'] == 1

    bulk = {'account_id': aid, 'month': '2026-10', 'only_unclassified': True}
    applied = client.post('/transactions/auto-classify', headers=headers, json=bulk).json()
    assert applied == {'classified_count': 1, 'categorized_count': 0, 'updated_count': 1}
    assert client.post('/transactions/auto-classify', headers=headers, json=bulk).json()['updated_count'] == 0
    items = {tx['booked_at'][:10]: tx for tx in client.get('/transactions', headers=headers).json()['items']}
    assert (items['2026-10-05']['kind'], items['2026-10-05']['category']) == ('expense', 'Kategorisiz')
    assert (items['2026-10-08']['kind'], items['2026-10-08']['category']) == ('unclassified', 'Kategorisiz')
    assert items['2026-10-04']['category'] == 'Market'
    after = client.get('/reports', headers=headers).json()
    assert (after['classified_expense_cents'], after['classified_income_cents']) == (585500, 0)


def test_fast_auto_fill_applies_to_existing_unclassified_rows(client):
    headers = signup(client)
    aid = account(client, headers)
    with connect() as db:
        for tx_id, memo in [('old-rent', 'Kira payı'), ('old-unknown', 'Ödeme')]:
            db.execute('''INSERT INTO transactions(id,account_id,booked_at,amount_cents,kind,description,bank_type)
                VALUES (?,?,'2026-10-01T00:00:00',-50000,'unclassified',?,'Giden FAST Anlık Ödeme')''', (tx_id, aid, memo))

    applied = client.post('/transactions/auto-classify', headers=headers, json={}).json()
    assert applied == {'classified_count': 2, 'categorized_count': 2, 'updated_count': 2}
    items = {tx['id']: (tx['kind'], tx['category']) for tx in client.get('/transactions', headers=headers).json()['items']}
    assert items == {'old-rent': ('expense', 'Konut & Kira'), 'old-unknown': ('expense', 'Kategorisiz')}
