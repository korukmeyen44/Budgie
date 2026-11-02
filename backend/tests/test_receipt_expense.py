import io
import json
import uuid
from PIL import Image
from test_app import client, signup, account


def image_bytes():
    output=io.BytesIO();Image.new('RGB',(40,60),'white').save(output,'PNG');return output.getvalue()


def save(client,headers,details,content=None):
    return client.post('/receipt-expenses',headers=headers,data={'details':json.dumps(details)},files={'file':('receipt.png',content or image_bytes(),'image/png')})


def details(aid):
    return dict(request_key=str(uuid.uuid4()),account_id=aid,booked_at='2026-11-02',total_cents=125050,merchant='Örnek Market',category='Market',ocr_text='ÖRNEK MARKET\nTOPLAM 1.250,50')


def test_ocr_expense_and_retries_are_single_ledger_entry(client):
    h=signup(client);aid=account(client,h);body=details(aid)
    result=save(client,h,body);assert result.status_code==200,result.text
    assert save(client,h,body).json()['replayed'] is True
    other={**body,'request_key':str(uuid.uuid4())}
    assert save(client,h,other).status_code==409
    report=client.get('/reports',headers=h).json()
    assert report['count']==1 and report['classified_expense_cents']==125050
    receipts=client.get('/transactions/'+result.json()['transaction_id']+'/receipts',headers=h).json()
    assert receipts[0]['ocr_text']==body['ocr_text']


def test_link_bank_record_does_not_create_expense_twice(client):
    h=signup(client);aid=account(client,h);body=details(aid)
    tx=client.post('/transactions',headers=h,json={'account_id':aid,'booked_at':'2026-11-01','amount_cents':-125050,'kind':'unclassified','description':'Bank statement'}).json()['id']
    matches=client.get('/receipt-matches',headers=h,params={'account_id':aid,'booked_at':'2026-11-02','total_cents':125050}).json()
    assert [x['id'] for x in matches]==[tx]
    body['existing_transaction_id']=tx
    result=save(client,h,body);assert result.status_code==200,result.text
    report=client.get('/reports',headers=h).json()
    assert report['count']==1 and report['classified_expense_cents']==125050
    assert client.get('/transactions',headers=h).json()['items'][0]['description']=='Bank statement'


def test_other_users_card_payments_and_storage_failure_cannot_write(client,monkeypatch):
    h=signup(client);other=signup(client,'second@example.test');aid=account(client,h)
    assert save(client,other,details(aid)).status_code==404
    tx=client.post('/transactions',headers=h,json={'account_id':aid,'booked_at':'2026-11-02','amount_cents':-125050,'kind':'card_payment'}).json()['id']
    body=details(aid);body['existing_transaction_id']=tx
    assert save(client,h,body).status_code==409
    body.pop('existing_transaction_id')
    from budgie import storage
    def fail(*args):raise OSError('unavailable')
    monkeypatch.setattr(storage,'put',fail)
    assert save(client,h,body).status_code==503
    assert client.get('/reports',headers=h).json()['count']==1


def test_invalid_ocr_data_does_not_become_zero_expense(client):
    h=signup(client);aid=account(client,h);body=details(aid)
    body['total_cents']=0
    assert save(client,h,body).status_code==422
    assert client.get('/reports',headers=h).json()['count']==0
