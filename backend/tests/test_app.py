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
