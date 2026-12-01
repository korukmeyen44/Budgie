import io
import json
import uuid

from PIL import Image
from test_app import client, signup, account, upload


def add(client, headers, aid, amount, kind='expense', date='2026-10-15', category='', description='Örnek işlem'):
    response = client.post('/transactions', headers=headers, json={
        'account_id': aid, 'booked_at': date, 'amount_cents': amount,
        'kind': kind, 'category': category, 'description': description,
    })
    assert response.status_code == 201, response.text
    return response.json()['id']


def test_gross_refund_and_net_reconcile_without_distorting_shares(client):
    h=signup(client);aid=account(client,h)
    add(client,h,aid,-10000,category='Market')
    add(client,h,aid,15000,'refund',category='Market')
    add(client,h,aid,-20000,category='Yeme içme')
    add(client,h,aid,-40000,'transfer')
    add(client,h,aid,-50000,'card_payment')
    add(client,h,aid,-60000,'investment')
    r=client.get('/reports',headers=h).json();a=r['assistant']
    assert r['classified_expense_cents']==15000
    assert a['kpis']['gross_expense_cents']==30000
    assert a['kpis']['refund_cents']==15000
    assert sum(c['gross_cents'] for c in a['category_details'])==30000
    assert sum(c['amount_cents'] for c in a['category_details'])==15000
    assert abs(sum(c['share_pct'] for c in a['category_details'])-100)<.2
    assert sum(g['amount_cents'] for g in a['budget_groups'])==30000
    assert sum(d['amount_cents'] for d in a['daily'])==30000
    assert sum(w['amount_cents'] for w in a['weekdays'])==30000


def test_refund_only_and_empty_reports_do_not_invent_financial_health(client):
    h=signup(client);aid=account(client,h)
    empty=client.get('/reports',headers=h).json()['assistant']
    assert empty['coverage']['classification_pct'] is None
    assert 'health_score' not in empty['profile']
    add(client,h,aid,10000,'refund',category='Market')
    a=client.get('/reports',headers=h).json()['assistant']
    assert a['kpis']['net_expense_cents']==-10000
    assert a['kpis']['gross_expense_cents']==0
    assert a['coverage']['receipt_share_pct'] is None
    assert not a['scenarios']
    assert all(c['share_pct']==0 for c in a['category_details'])
    assert a['kpis']['savings_rate_pct'] is None


def test_daily_average_uses_all_record_dates_and_scenarios_are_period_scoped(client):
    h=signup(client);aid=account(client,h)
    add(client,h,aid,900000,'income','2026-10-01')
    add(client,h,aid,-31000,category='Yeme içme')
    add(client,h,aid,-10000,'transfer','2026-10-31')
    a=client.get('/reports?month=2026-10',headers=h).json()['assistant']
    assert a['kpis']['span_days']==31
    assert a['kpis']['daily_burn_cents']==1000
    assert a['kpis']['projected_monthly_cents'] is None
    assert a['coverage']['period_start']=='2026-10-01'
    assert a['coverage']['period_end']=='2026-10-31'
    assert a['category_caps']==[]
    assert a['scenarios']
    for scenario in a['scenarios']:
        assert 'period_saving_cents' in scenario
        assert 'monthly_saving_cents' not in scenario and 'yearly_saving_cents' not in scenario


def test_micro_fee_scenario_counts_each_expense_once_and_excludes_taxes(client):
    h=signup(client);aid=account(client,h)
    add(client,h,aid,-10000,'fee')
    add(client,h,aid,-20000,category='Yeme içme')
    add(client,h,aid,-30000,'fee')
    add(client,h,aid,-5000,'tax')
    a=client.get('/reports',headers=h).json()['assistant']
    scenario=next(s for s in a['scenarios'] if s['id']=='micro_fee_25')
    assert scenario['period_saving_cents']==15000


def test_unknown_categories_and_repeated_shopping_are_not_fixed_obligations(client):
    h=signup(client);aid=account(client,h)
    add(client,h,aid,-10000,date='2026-09-15',category='Market',description='MİGROS')
    add(client,h,aid,-20000,category='Market',description='MİGROS')
    add(client,h,aid,-30000,category='Aile desteği')
    a=client.get('/reports',headers=h).json()['assistant']
    custom=next(c for c in a['category_details'] if c['category']=='Aile desteği')
    assert custom['budget_group']=='unassigned'
    assert next(c for c in a['continuity_groups'] if c['key']=='fixed_recurring')['count']==0


def test_receipt_coverage_is_a_subset_and_merchant_enriches_existing_bank_entry(client):
    h=signup(client);aid=account(client,h)
    preview=upload(client,h,aid,'Tarih;Tutar;Açıklama\n2026-10-15;-250,50;POS REFERANS 123\n').json()
    assert client.post('/imports/'+preview['id']+'/confirm',headers=h,json={}).status_code==200
    tx=client.get('/transactions',headers=h).json()['items'][0]
    assert client.patch('/transactions/'+tx['id'],headers=h,json={'kind':'expense','category':'Özel market'}).status_code==200
    output=io.BytesIO();Image.new('RGB',(50,80),'white').save(output,'PNG');photo=output.getvalue()
    body=dict(request_key=str(uuid.uuid4()),account_id=aid,booked_at='2026-10-15',total_cents=25050,
              merchant='ÖRNEK MARKET',category='',ocr_text='TOPLAM 250,50',existing_transaction_id=tx['id'])
    saved=client.post('/receipt-expenses',headers=h,data={'details':json.dumps(body)},files={'file':('receipt.png',photo,'image/png')})
    assert saved.status_code==200,saved.text
    assert client.post('/transactions/'+tx['id']+'/receipts',headers=h,files={'file':('second.png',photo,'image/png')}).status_code==201
    a=client.get('/reports',headers=h).json()['assistant']
    assert a['coverage']['receipt_tx_count']==1
    assert a['coverage']['receipt_expense_cents']==25050
    assert a['coverage']['receipt_share_pct']==100
    assert a['coverage']['statement_tx_count']==1
    assert a['coverage']['manual_tx_count']==0
    assert a['kpis']['gross_expense_cents']==25050
    assert a['merchants'][0]['name']=='ÖRNEK MARKET'
    assert a['category_details'][0]['category']=='Özel market'
    other=signup(client,'other@example.test')
    assert client.get('/reports',headers=other).json()['assistant']['coverage']['receipt_tx_count']==0
    assert client.get('/reports?month=2026-09',headers=h).json()['count']==0


def test_auto_classification_is_conservative_sign_valid_and_idempotent(client):
    h=signup(client);aid=account(client,h)
    transfer=add(client,h,aid,-10000,'unclassified',description='FAST MİGROS ödeme')
    positive=add(client,h,aid,20000,'unclassified',description='Banka komisyon düzeltmesi')
    purchase=add(client,h,aid,-30000,'unclassified',description='MİGROS alışveriş')
    other=signup(client,'other@example.test')
    assert client.post('/transactions/auto-classify',headers=other,json={}).json()['updated_count']==0
    response=client.post('/transactions/auto-classify',headers=h,json={})
    assert response.status_code==200,response.text
    items={i['id']:i for i in client.get('/transactions',headers=h).json()['items']}
    assert items[transfer]['kind']=='unclassified'
    assert items[positive]['kind']=='unclassified'
    assert items[purchase]['kind']=='expense'
    assert response.json()['updated_count']<=3  # Unique rows, not fields.
    assert client.post('/transactions/auto-classify',headers=h,json={}).json()['updated_count']==0
    assert client.get('/reports',headers=h).json()['assistant']['profile']['code']=='incomplete'
