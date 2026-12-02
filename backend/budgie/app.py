import hashlib
import io
import json
import os
import secrets
import time
import tempfile
import uuid
import warnings
import zipfile
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

from .db import connect, initialize
from .income_matching import link_payment, month_bounds, payment_state, require_income
from .importer import KINDS, date_value, parse_statement
from .assistant import UNCATEGORIZED, categorize, suggest_kind_and_category, build_assistant_report
from . import storage, ocr
from .config import production_errors

passwords = PasswordHasher()
dummy_password = passwords.hash(secrets.token_hex(16))
bearer = HTTPBearer(auto_error=False)
MAX_UPLOAD = 8 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 20_000_000


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return str(uuid.uuid4())


def hashed(value):
    return hashlib.sha256(value.encode()).hexdigest()


def origins():
    return [x.strip().rstrip('/') for x in os.environ.get('ALLOWED_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',') if x.strip()]


@asynccontextmanager
async def lifespan(app):
    if os.environ.get('APP_ENV') == 'production':
        errors=production_errors()
        if errors:
            raise RuntimeError('Production yapılandırması: '+'; '.join(errors))
    initialize()
    with connect() as db:
        db.execute('DELETE FROM previews WHERE expires<?',(int(time.time()),))
        db.execute('DELETE FROM sessions WHERE expires<?',(int(time.time()),))
    storage.check_bucket()
    yield


class BodyLimit:
    """Bound request bodies before multipart parsing/spooling."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] not in ('POST', 'PUT', 'PATCH', 'DELETE'):
            return await self.app(scope, receive, send)
        limit = MAX_UPLOAD + 65536 if scope['path'].endswith(('/preview', '/receipts')) or scope['path'] in ('/receipt-expenses', '/ocr/recognize') else 65536
        chunks, total = [], 0
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            body = message.get('body', b'')
            total += len(body)
            if total > limit:
                return await JSONResponse({'detail': 'Dosya/istek boyutu sınırı aşıldı.'}, status_code=413)(scope, receive, send)
            chunks.append(body)
            if not message.get('more_body'):
                break
        delivered = False

        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {'type': 'http.request', 'body': b''.join(chunks), 'more_body': False}
            return await receive()
        await self.app(scope, replay, send)


app = FastAPI(title='Budgie API', version='0.1.0', lifespan=lifespan,
              docs_url=None if os.environ.get('APP_ENV') == 'production' else '/docs', redoc_url=None)
app.add_middleware(BodyLimit)
app.add_middleware(CORSMiddleware, allow_origins=origins(), allow_methods=['GET','POST','PATCH','DELETE'],
                   allow_headers=['Authorization','Content-Type'], expose_headers=['Content-Disposition'])


@app.middleware('http')
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Frame-Options'] = 'DENY'
    if os.environ.get('APP_ENV') == 'production':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    return response


def user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials:
        raise HTTPException(401, 'Giriş yapın.')
    with connect() as db:
        row = db.execute('SELECT u.id,u.email FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.hash=? AND s.expires>?',
                         (hashed(credentials.credentials), int(time.time()))).fetchone()
    if not row:
        raise HTTPException(401, 'Oturum sona erdi. Yeniden giriş yapın.')
    return dict(row)


def own_account(db, account_id, user_id):
    account = db.execute('SELECT * FROM accounts WHERE id=? AND user_id=?', (account_id,user_id)).fetchone()
    if not account:
        raise HTTPException(404, 'Hesap bulunamadı.')
    return account


def own_transaction(db, transaction_id, user_id):
    row = db.execute('SELECT t.* FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE t.id=? AND a.user_id=?', (transaction_id,user_id)).fetchone()
    if not row:
        raise HTTPException(404, 'İşlem bulunamadı.')
    return row


def check_password(value, encoded):
    try:
        return passwords.verify(encoded, value)
    except (VerifyMismatchError, InvalidHashError):
        return False


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class Registration(Credentials):
    invite: str = Field(min_length=20, max_length=150)


def rate_limit(request, email):
    keys = ['ip:' + hashed(request.client.host if request.client else 'unknown'), 'email:' + hashed(email.lower().strip())]
    current = int(time.time())
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM login_attempts WHERE at<?', (current-900,))
        for key in keys:
            count = db.execute('SELECT COUNT(*) AS n FROM login_attempts WHERE key=?', (key,)).fetchone()['n']
            if count >= 15:
                raise HTTPException(429, 'Çok fazla deneme. 15 dakika sonra tekrar deneyin.')
        for key in keys:
            db.execute('INSERT INTO login_attempts(key,at) VALUES (?,?)', (key,current))


@app.get('/health')
def health():
    with connect() as db:
        db.execute('SELECT 1').fetchone()
    return {'status':'ok', 'version':'0.1.0'}


@app.post('/auth/register', status_code=201)
def register(body: Registration, request: Request):
    email = body.email.lower().strip()
    rate_limit(request, email)
    if '@' not in email or len(body.password) < 12:
        raise HTTPException(422, 'Geçerli e-posta ve en az 12 karakterli parola kullanın.')
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        invite = db.execute('SELECT * FROM invites WHERE hash=? AND used=0 AND expires>?', (hashed(body.invite),int(time.time()))).fetchone()
        if not invite or db.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone():
            raise HTTPException(400, 'Kayıt tamamlanamadı. Daveti ve e-posta adresini kontrol edin.')
        db.execute('INSERT INTO users(id,email,password,created_at) VALUES (?,?,?,?)', (uid(),email,passwords.hash(body.password),now()))
        db.execute('UPDATE invites SET used=1 WHERE hash=?', (hashed(body.invite),))
    return {'message':'Hesap oluşturuldu. Giriş yapabilirsiniz.'}


@app.post('/auth/login')
def login(body: Credentials, request: Request):
    email = body.email.lower().strip()
    rate_limit(request, email)
    with connect() as db:
        row = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
        valid = check_password(body.password, row['password'] if row else dummy_password)
        if not row or not valid:
            raise HTTPException(401, 'E-posta veya parola hatalı.')
        token = secrets.token_urlsafe(40)
        db.execute('DELETE FROM sessions WHERE expires<?', (int(time.time()),))
        db.execute('INSERT INTO sessions(hash,user_id,expires) VALUES (?,?,?)', (hashed(token),row['id'],int(time.time())+8*3600))
    return {'access_token':token, 'token_type':'bearer', 'expires_in':28800, 'email':email}


@app.post('/auth/logout')
def logout(credentials: HTTPAuthorizationCredentials = Depends(bearer), current=Depends(user)):
    with connect() as db:
        db.execute('DELETE FROM sessions WHERE hash=?', (hashed(credentials.credentials),))
    return {'ok':True}


@app.get('/me')
def me(current=Depends(user)):
    return current


@app.post('/ocr/recognize')
def recognize_receipt(file: UploadFile, current=Depends(user)):
    timestamp = int(time.time())
    key = 'ocr:' + current['id']
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM login_attempts WHERE key=? AND at<?', (key, timestamp-60))
        count = db.execute('SELECT COUNT(*) AS n FROM login_attempts WHERE key=?', (key,)).fetchone()['n']
        if count >= 12:
            raise HTTPException(429, 'Bir dakikada en fazla 12 fiş okuma yapılabilir. Biraz bekleyin.')
        db.execute('INSERT INTO login_attempts(key,at) VALUES (?,?)', (key, timestamp))
    return ocr.recognize(file.file.read(MAX_UPLOAD + 1))


class AccountInput(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    opening_cents: int = Field(default=0,ge=-10**12,le=10**12)


@app.get('/accounts')
def accounts(current=Depends(user)):
    with connect() as db:
        rows = db.execute('''SELECT a.id,a.name,a.opening_cents,a.currency,
          a.opening_cents+COALESCE(SUM(t.amount_cents),0) AS balance_cents,COUNT(t.id) AS count
          FROM accounts a LEFT JOIN transactions t ON t.account_id=a.id
          WHERE a.user_id=? GROUP BY a.id,a.name,a.opening_cents,a.currency ORDER BY a.name''', (current['id'],)).fetchall()
    return [dict(r) for r in rows]


@app.post('/accounts',status_code=201)
def create_account(body:AccountInput,current=Depends(user)):
    if not body.name.strip():
        raise HTTPException(422,'Hesap adı boş olamaz.')
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT COUNT(*) AS n FROM accounts WHERE user_id=?',(current['id'],)).fetchone()['n']>=30:
            raise HTTPException(400,'En fazla 30 hesap oluşturulabilir.')
        account_id=uid()
        db.execute('INSERT INTO accounts(id,user_id,name,opening_cents) VALUES (?,?,?,?)',(account_id,current['id'],body.name.strip(),body.opening_cents))
    return {'id':account_id}


INCOME_SOURCES = {
    'salary': 'Maaş',
    'rental': 'Kira geliri',
    'pension': 'Emekli maaşı',
    'freelance': 'Serbest çalışma / ek iş',
    'business': 'Ticari gelir',
    'interest': 'Faiz / kâr payı',
    'dividend': 'Temettü',
    'scholarship': 'Burs',
    'alimony': 'Nafaka',
    'support': 'Düzenli destek',
    'other': 'Diğer düzenli gelir',
}


class RecurringIncomeInput(BaseModel):
    source: str
    monthly_amount_cents: int = Field(strict=True, gt=0, le=10**12)


def recurring_income_items(db, user_id):
    rows = db.execute('''SELECT id,source,monthly_amount_cents FROM recurring_income
                         WHERE user_id=? ORDER BY source,id''', (user_id,)).fetchall()
    return [dict(row) for row in rows]


@app.get('/recurring-income')
def recurring_income(month: str | None = None, current=Depends(user)):
    with connect() as db:
        items = recurring_income_items(db, current['id'])
        result = {
            'currency': 'TRY',
            'sources': [{'id': key, 'label': label} for key, label in INCOME_SOURCES.items()],
            'items': items,
            'total_monthly_cents': sum(item['monthly_amount_cents'] for item in items),
        }
        if month is not None:
            result['payments'] = payment_state(db, current['id'], month, items)
    return result


@app.post('/recurring-income', status_code=201)
def add_recurring_income(body: RecurringIncomeInput, current=Depends(user)):
    if body.source not in INCOME_SOURCES:
        raise HTTPException(422, 'Listeden bir gelir kaynağı seçin.')
    income_id = uid()
    with connect() as db:
        db.execute('''INSERT INTO recurring_income(id,user_id,source,monthly_amount_cents)
                      VALUES (?,?,?,?)''', (income_id, current['id'], body.source, body.monthly_amount_cents))
    return {'id': income_id}


@app.put('/recurring-income/{income_id}')
def update_recurring_income(income_id: str, body: RecurringIncomeInput, current=Depends(user)):
    if body.source not in INCOME_SOURCES:
        raise HTTPException(422, 'Listeden bir gelir kaynağı seçin.')
    with connect() as db:
        result = db.execute('''UPDATE recurring_income SET source=?,monthly_amount_cents=?
                               WHERE id=? AND user_id=?''', (body.source, body.monthly_amount_cents, income_id, current['id']))
        if not result.rowcount:
            raise HTTPException(404, 'Gelir kaydı bulunamadı.')
    return {'ok': True}


@app.delete('/recurring-income/{income_id}')
def delete_recurring_income(income_id: str, current=Depends(user)):
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        result = db.execute('DELETE FROM recurring_income WHERE id=? AND user_id=?', (income_id, current['id']))
        if not result.rowcount:
            raise HTTPException(404, 'Gelir kaydı bulunamadı.')
    return {'ok': True}


class IncomePaymentInput(BaseModel):
    transaction_id: str = Field(min_length=1, max_length=80)


@app.put('/recurring-income/{income_id}/payments/{month}')
def match_income_payment(income_id: str, month: str, body: IncomePaymentInput, current=Depends(user)):
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        link_payment(db, current['id'], income_id, month, body.transaction_id)
    return {'ok': True}


@app.delete('/recurring-income/{income_id}/payments/{month}')
def remove_income_payment(income_id: str, month: str, current=Depends(user)):
    month_bounds(month)
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        require_income(db, current['id'], income_id)
        db.execute('DELETE FROM recurring_income_payments WHERE income_id=? AND month=?', (income_id, month))
    return {'ok': True}


@app.get('/transactions')
def transactions(account_id:str|None=None,month:str|None=None,kind:str|None=None,limit:int=200,offset:int=0,current=Depends(user)):
    clauses,params=['a.user_id=?'],[current['id']]
    for column,value in [('t.account_id',account_id),('t.kind',kind)]:
        if value:
            clauses.append(column+'=?');params.append(value)
    if month:
        clauses.append('t.booked_at LIKE ?');params.append(month+'%')
    where=' AND '.join(clauses)
    with connect() as db:
        total=db.execute('SELECT COUNT(*) AS n FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE '+where,params).fetchone()['n']
        rows=db.execute('''SELECT t.*,a.name AS account_name,(SELECT COUNT(*) FROM receipts r WHERE r.transaction_id=t.id) AS receipt_count
             FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE '''+where+' ORDER BY t.booked_at DESC,t.id LIMIT ? OFFSET ?',[*params,max(1,min(limit,200)),max(0,offset)]).fetchall()
    items=[]
    for r in rows:
        item=dict(r)
        suggestion=suggest_kind_and_category(item['description'],item['bank_type'],item['amount_cents'],item['kind'],item['category'])
        item['suggested_kind']=suggestion['suggested_kind']
        item['suggested_category']=suggestion['suggested_category']
        item['effective_category']=item['category'] or suggestion['suggested_category'] or ''
        items.append(item)
    return {'total':total,'items':items}


class TransactionInput(BaseModel):
    account_id:str
    booked_at:str
    amount_cents:int=Field(ge=-10**12,le=10**12)
    kind:str
    category:str=Field(default='',max_length=80)
    description:str=Field(default='',max_length=2000)


def validate_kind(kind,amount):
    if kind not in KINDS or amount==0:
        raise HTTPException(422,'Geçerli işlem türü ve sıfırdan farklı tutar seçin.')
    if (kind in ('income','refund') and amount<0) or (kind in ('expense','fee','tax','card_payment') and amount>0):
        raise HTTPException(422,'Gelir ve iade pozitif; gider, vergi, masraf ve kart ödemesi negatif olmalı.')


@app.post('/transactions',status_code=201)
def add_transaction(body:TransactionInput,current=Depends(user)):
    validate_kind(body.kind,body.amount_cents)
    try:
        date=date_value(body.booked_at)
    except ValueError as exc:
        raise HTTPException(422,str(exc))
    with connect() as db:
        own_account(db,body.account_id,current['id'])
        transaction_id=uid()
        cat=body.category.strip() or categorize(body.description,'',body.kind,body.amount_cents)
        db.execute('''INSERT INTO transactions(id,account_id,booked_at,amount_cents,kind,category,description)
                     VALUES (?,?,?,?,?,?,?)''',(transaction_id,body.account_id,date,body.amount_cents,body.kind,cat,body.description))
    return {'id':transaction_id}


class AutoClassifyInput(BaseModel):
    account_id:str|None=None
    month:str|None=None
    classify_unclassified:bool=True
    fill_empty_categories:bool=True
    only_unclassified:bool=False


@app.post('/transactions/auto-classify')
def auto_classify(body:AutoClassifyInput,current=Depends(user)):
    clauses,params=['a.user_id=?'],[current['id']]
    if body.account_id:
        clauses.append('t.account_id=?');params.append(body.account_id)
    if body.month:
        clauses.append('t.booked_at LIKE ?');params.append(body.month+'%')
    if body.only_unclassified:
        clauses.append("t.kind='unclassified'")
    where=' AND '.join(clauses)
    classified_count=categorized_count=updated_count=0
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        rows=db.execute('SELECT t.* FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE '+where,params).fetchall()
        for r in rows:
            suggestion=suggest_kind_and_category(r['description'],r['bank_type'],r['amount_cents'],r['kind'],r['category'])
            new_kind=r['kind']
            new_cat=(r['category'] or '').strip()
            if body.classify_unclassified and r['kind']=='unclassified' and suggestion['suggested_kind']!='unclassified':
                new_kind=suggestion['suggested_kind']
                classified_count+=1
            if body.fill_empty_categories and not new_cat:
                inferred=categorize(r['description'],r['bank_type'],new_kind,r['amount_cents'])
                if inferred and (inferred != UNCATEGORIZED or new_kind != 'unclassified'):
                    new_cat=inferred
                    categorized_count+=1
            if new_kind!=r['kind'] or new_cat!=(r['category'] or '').strip():
                validate_kind(new_kind,r['amount_cents'])
                db.execute('UPDATE transactions SET kind=?,category=? WHERE id=?',(new_kind,new_cat,r['id']))
                updated_count+=1
    return {'classified_count':classified_count,'categorized_count':categorized_count,'updated_count':updated_count}


class Classification(BaseModel):
    kind:str
    category:str=Field(default='',max_length=80)


@app.patch('/transactions/{transaction_id}')
def update_transaction(transaction_id:str,body:Classification,current=Depends(user)):
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        tx=own_transaction(db,transaction_id,current['id'])
        validate_kind(body.kind,tx['amount_cents'])
        cat=body.category.strip() or categorize(tx['description'],tx['bank_type'],body.kind,tx['amount_cents'])
        db.execute('UPDATE transactions SET kind=?,category=? WHERE id=?',(body.kind,cat,transaction_id))
        if body.kind != 'income':
            db.execute('DELETE FROM recurring_income_payments WHERE transaction_id=?', (transaction_id,))
    return {'ok':True}


@app.delete('/transactions/{transaction_id}')
def delete_transaction(transaction_id:str,current=Depends(user)):
    with connect() as db:
        own_transaction(db,transaction_id,current['id'])
        tx=db.execute('SELECT batch_id FROM transactions WHERE id=?',(transaction_id,)).fetchone()
        if tx['batch_id']:
            raise HTTPException(409,'Banka kaydı tek tek silinmez; aktarımı geri alabilirsiniz.')
        if db.execute('SELECT id FROM receipts WHERE transaction_id=?',(transaction_id,)).fetchone():
            raise HTTPException(409,'Önce bağlı fişleri kaldırın.')
        db.execute('DELETE FROM transactions WHERE id=?',(transaction_id,))
    return {'ok':True}


FIRST_IMPORT_ACCOUNT_NAME = 'Kayıt 1'


@app.post('/imports/{account_id}/preview')
async def preview(account_id:str,file:UploadFile,current=Depends(user)):
    content=await file.read(MAX_UPLOAD+1)
    if len(content)>MAX_UPLOAD:
        raise HTTPException(413,'Dosya en fazla 8 MB olabilir.')
    try:
        parsed=parse_statement(content,file.filename or '')
    except Exception as exc:
        message=str(exc) if isinstance(exc,ValueError) else 'Dosya okunamadı. Geçerli CSV veya XLSX yükleyin.'
        raise HTTPException(422,message)
    first_import = account_id == 'first'
    if first_import and (parsed['errors'] or parsed['warnings']):
        return {**parsed,'id':None,'account_id':None,'duplicate_count':0,'new_count':len(parsed['records'])}
    with connect() as db:
        if first_import:
            db.execute('BEGIN IMMEDIATE')
            accounts = db.execute('SELECT id,name FROM accounts WHERE user_id=? LIMIT 2',(current['id'],)).fetchall()
            if not accounts:
                account_id = uid()
                db.execute('INSERT INTO accounts(id,user_id,name,opening_cents) VALUES (?,?,?,0)',
                           (account_id,current['id'],FIRST_IMPORT_ACCOUNT_NAME))
            elif len(accounts)==1 and accounts[0]['name']==FIRST_IMPORT_ACCOUNT_NAME:
                account_id = accounts[0]['id']
            else:
                raise HTTPException(409,'Hesapların değişti. Sayfayı yenileyip hedef hesabı seçin.')
        account=own_account(db,account_id,current['id'])
        if account['source_hash'] and parsed['source_hash'] and account['source_hash']!=parsed['source_hash']:
            raise HTTPException(409,'Dosya başka bir banka hesabına ait. Doğru hesabı seçin.')
        existing={r['fingerprint'] for r in db.execute('SELECT fingerprint FROM transactions WHERE account_id=?',(account_id,)).fetchall()}
        duplicates=sum(r['fingerprint'] in existing for r in parsed['records'])
        db.execute('DELETE FROM previews WHERE expires<? OR user_id=?',(int(time.time()),current['id']))
        preview_id=uid()
        db.execute('INSERT INTO previews(id,user_id,account_id,payload,expires) VALUES (?,?,?,?,?)',
                   (preview_id,current['id'],account_id,json.dumps(parsed,ensure_ascii=False),int(time.time())+1800))
    return {**parsed,'id':preview_id,'account_id':account_id,'duplicate_count':duplicates,'new_count':len(parsed['records'])-duplicates}


class ImportConfirmation(BaseModel):
    use_statement_opening:bool=False


@app.post('/imports/{preview_id}/confirm')
def confirm_import(preview_id:str,body:ImportConfirmation,current=Depends(user)):
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        preview=db.execute('SELECT * FROM previews WHERE id=? AND user_id=? AND expires>?',(preview_id,current['id'],int(time.time()))).fetchone()
        if not preview:
            raise HTTPException(404,'Önizleme bulunamadı veya süresi doldu. Dosyayı tekrar seçin.')
        parsed=json.loads(preview['payload'])
        if parsed['errors'] or parsed['warnings']:
            raise HTTPException(422,'Dosyada hata veya bakiye tutarsızlığı var; aktarım yapılmadı.')
        account_id=preview['account_id']
        account=own_account(db,account_id,current['id'])
        if account['source_hash'] and parsed['source_hash'] and account['source_hash']!=parsed['source_hash']:
            raise HTTPException(409,'Dosya başka banka hesabına ait.')
        existing=db.execute('SELECT booked_at,fingerprint FROM transactions WHERE account_id=? ORDER BY booked_at',(account_id,)).fetchall()
        fingerprints={r['fingerprint'] for r in existing}
        new=[r for r in parsed['records'] if r['fingerprint'] not in fingerprints]
        if existing and any(r['booked_at']<existing[0]['booked_at'] for r in new):
            raise HTTPException(409,'Mevcut başlangıçtan eski hareket var. En eski dökümü önce yeni bir hesaba aktarın.')
        if body.use_statement_opening and existing:
            raise HTTPException(409,'Başlangıç bakiyesi yalnızca boş hesapta dökümden alınabilir.')
        if body.use_statement_opening and parsed['opening_cents'] is None:
            raise HTTPException(422,'Dosyada başlangıç bakiyesini hesaplayacak bakiye alanı yok.')
        batch_id=None
        if new:
            if body.use_statement_opening:
                db.execute('UPDATE accounts SET opening_cents=? WHERE id=?',(parsed['opening_cents'],account_id))
            batch_id=uid()
            db.execute('INSERT INTO batches(id,account_id,created_at,added) VALUES (?,?,?,?)',(batch_id,account_id,now(),len(new)))
            for row in new:
                db.execute('''INSERT INTO transactions(id,account_id,booked_at,amount_cents,kind,category,description,bank_type,bank_id,source_balance_cents,fingerprint,batch_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',(uid(),account_id,row['booked_at'],row['amount_cents'],row['kind'],row.get('category',''),row['description'],row['bank_type'],row['bank_id'],row['source_balance_cents'],row['fingerprint'],batch_id))
            if parsed['source_hash']:
                db.execute('UPDATE accounts SET source_hash=? WHERE id=?',(parsed['source_hash'],account_id))
        db.execute('DELETE FROM previews WHERE id=?',(preview_id,))
    fast_review_count = sum(row['kind'] == 'unclassified' and row.get('category') == UNCATEGORIZED for row in new)
    return {'added':len(new),'skipped':len(parsed['records'])-len(new),'batch_id':batch_id,'fast_review_count':fast_review_count}


@app.get('/imports')
def batches(current=Depends(user)):
    with connect() as db:
        rows=db.execute('SELECT b.*,a.name AS account_name FROM batches b JOIN accounts a ON a.id=b.account_id WHERE a.user_id=? ORDER BY b.created_at DESC',(current['id'],)).fetchall()
    return [dict(r) for r in rows]


@app.delete('/imports/{batch_id}')
def undo_import(batch_id:str,current=Depends(user)):
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT b.id FROM batches b JOIN accounts a ON a.id=b.account_id WHERE b.id=? AND a.user_id=?',(batch_id,current['id'])).fetchone()
        if not row:
            raise HTTPException(404,'Aktarım bulunamadı.')
        attached=db.execute('SELECT r.id FROM receipts r JOIN transactions t ON t.id=r.transaction_id WHERE t.batch_id=?',(batch_id,)).fetchone()
        if attached:
            raise HTTPException(409,'Aktarımda fiş bağlı işlemler var. Önce fişleri kaldırın.')
        db.execute('DELETE FROM batches WHERE id=?',(batch_id,))
    return {'ok':True}


@app.get('/reports')
def reports(account_id:str|None=None,month:str|None=None,current=Depends(user)):
    clause='a.user_id=?';params=[current['id']]
    if account_id:
        clause+=' AND a.id=?';params.append(account_id)
    if month:
        clause+=' AND t.booked_at LIKE ?';params.append(month+'%')
    with connect() as db:
        rows=db.execute('''SELECT t.*,
            (SELECT COUNT(*) FROM receipts r WHERE r.transaction_id=t.id) AS receipt_count,
            (SELECT c.merchant FROM receipt_captures c JOIN receipts r ON r.id=c.receipt_id
             WHERE r.transaction_id=t.id ORDER BY r.created_at DESC,r.id LIMIT 1) AS receipt_merchant
            FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE '''+clause+' ORDER BY t.booked_at,t.id',params).fetchall()
    monthly=defaultdict(lambda:{'inflow_cents':0,'outflow_cents':0,'net_cents':0})
    by_kind=defaultdict(lambda:{'count':0,'inflow_cents':0,'outflow_cents':0})
    categories=defaultdict(int)
    total_in=total_out=income=expense=unclassified=0
    for r in rows:
        amount=r['amount_cents'];key=r['booked_at'][:7]
        monthly[key]['net_cents']+=amount
        by_kind[r['kind']]['count']+=1
        if amount>0:
            total_in+=amount;monthly[key]['inflow_cents']+=amount;by_kind[r['kind']]['inflow_cents']+=amount
        else:
            total_out-=amount;monthly[key]['outflow_cents']-=amount;by_kind[r['kind']]['outflow_cents']-=amount
        if r['kind']=='income': income+=amount
        if r['kind'] in ('expense','fee','tax','refund'):
            eff_cat=(r['category'] or '').strip() or categorize(r['description'],r['bank_type'],r['kind'],amount) or 'Kategorisiz'
            expense-=amount;categories[eff_cat]-=amount
        if r['kind']=='unclassified':unclassified+=1
    assistant=build_assistant_report(rows,monthly,by_kind,categories,total_in,total_out,income,expense,unclassified)
    return {'count':len(rows),'inflow_cents':total_in,'outflow_cents':total_out,'net_cents':total_in-total_out,
            'classified_income_cents':income,'classified_expense_cents':expense,'unclassified_count':unclassified,
            'monthly':[{'month':k,**v} for k,v in sorted(monthly.items())],
            'kinds':[{'kind':k,**v} for k,v in by_kind.items()],
            'categories':[{'category':k,'amount_cents':v} for k,v in sorted(categories.items(),key=lambda x:-x[1])],
            'assistant':assistant}


def prepare_receipt(content):
    if len(content)>MAX_UPLOAD:
        raise HTTPException(413,'Fiş en fazla 8 MB olabilir.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            image=Image.open(io.BytesIO(content))
            if image.format not in ('JPEG','PNG','WEBP'):
                raise ValueError()
            image=ImageOps.exif_transpose(image).convert('RGB')
            image.thumbnail((2400,2400))
            output=io.BytesIO();image.save(output,'JPEG',quality=85)
            content=output.getvalue()
    except (UnidentifiedImageError,ValueError,OSError,Image.DecompressionBombError,Image.DecompressionBombWarning):
        raise HTTPException(422,'Geçerli JPEG, PNG veya WebP görseli yükleyin.')
    return content


@app.post('/transactions/{transaction_id}/receipts',status_code=201)
async def upload_receipt(transaction_id:str,file:UploadFile,current=Depends(user)):
    content=prepare_receipt(await file.read(MAX_UPLOAD+1))
    receipt_id=uid();name=current['id']+'/'+receipt_id+'.jpg'
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        own_transaction(db,transaction_id,current['id'])
        count=db.execute('SELECT COUNT(*) AS n FROM receipts r JOIN transactions t ON t.id=r.transaction_id JOIN accounts a ON a.id=t.account_id WHERE a.user_id=?',(current['id'],)).fetchone()['n']
        if count>=100:
            raise HTTPException(400,'Pilot sınırı: kullanıcı başına 100 fiş.')
        if db.execute('SELECT COUNT(*) AS n FROM receipts WHERE transaction_id=?',(transaction_id,)).fetchone()['n']>=5:
            raise HTTPException(400,'İşlem başına en fazla 5 fiş eklenebilir.')
        try:
            storage.put(name,content)
            db.execute('INSERT INTO receipts(id,transaction_id,filename,created_at) VALUES (?,?,?,?)',(receipt_id,transaction_id,name,now()))
        except Exception:
            raise HTTPException(503,'Fiş saklanamadı; tekrar deneyin.')
    return {'id':receipt_id}


class ReceiptExpense(BaseModel):
    request_key:uuid.UUID
    account_id:str
    booked_at:str
    total_cents:int=Field(gt=0,le=10**12)
    merchant:str=Field(min_length=1,max_length=200)
    category:str=Field(default='',max_length=80)
    ocr_text:str=Field(default='',max_length=20000)
    existing_transaction_id:str|None=None


@app.get('/receipt-matches')
def receipt_matches(account_id:str,booked_at:str,total_cents:int,current=Depends(user)):
    try:
        date=datetime.fromisoformat(date_value(booked_at))
    except ValueError:
        raise HTTPException(422,'Tarih geçersiz.')
    with connect() as db:
        own_account(db,account_id,current['id'])
        rows=db.execute('''SELECT id,booked_at,description,kind FROM transactions WHERE account_id=?
          AND amount_cents=? AND booked_at>=? AND booked_at<? AND kind IN ('expense','unclassified')
          ORDER BY booked_at LIMIT 20''',(account_id,-abs(total_cents),(date-timedelta(days=3)).strftime('%Y-%m-%d'),(date+timedelta(days=4)).strftime('%Y-%m-%d'))).fetchall()
    return [dict(row) for row in rows]


@app.post('/receipt-expenses')
async def receipt_expense(file:UploadFile,details:str=Form(...),current=Depends(user)):
    try:
        body=ReceiptExpense.model_validate_json(details)
        date=date_value(body.booked_at)
    except ValueError:
        raise HTTPException(422,'Fiş alanlarını ve tarihi kontrol edin.')
    if not body.merchant.strip():
        raise HTTPException(422,'İşletme adı gerekli.')
    raw=await file.read(MAX_UPLOAD+1)
    if len(raw)>MAX_UPLOAD:
        raise HTTPException(413,'Fiş en fazla 8 MB olabilir.')
    image_hash=hashlib.sha256(raw).hexdigest()
    digest=hashed(body.model_dump_json()+image_hash)
    content=prepare_receipt(raw)
    name=current['id']+'/'+uid()+'.jpg'
    stored=False
    try:
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            own_account(db,body.account_id,current['id'])
            previous=db.execute('SELECT * FROM receipt_captures WHERE user_id=? AND request_key=?',(current['id'],str(body.request_key))).fetchone()
            if previous:
                if previous['digest']!=digest:
                    raise HTTPException(409,'Bu kayıt isteği farklı alanlarla zaten tamamlandı.')
                return {'transaction_id':previous['transaction_id'],'receipt_id':previous['receipt_id'],'replayed':True}
            if db.execute('SELECT id FROM receipt_captures WHERE user_id=? AND image_hash=?',(current['id'],image_hash)).fetchone():
                raise HTTPException(409,'Bu fiş fotoğrafı zaten kaydedildi. Mevcut gideri kontrol edin.')
            count=db.execute('SELECT COUNT(*) AS n FROM receipts r JOIN transactions t ON t.id=r.transaction_id JOIN accounts a ON a.id=t.account_id WHERE a.user_id=?',(current['id'],)).fetchone()['n']
            if count>=100:
                raise HTTPException(400,'Pilot sınırı: kullanıcı başına 100 fiş.')
            transaction_id=body.existing_transaction_id
            resolved_cat=body.category.strip() or categorize(body.merchant,'','expense',-body.total_cents,body.ocr_text)
            if transaction_id:
                tx=own_transaction(db,transaction_id,current['id'])
                gap=abs((datetime.fromisoformat(tx['booked_at']).date()-datetime.fromisoformat(date).date()).days)
                if tx['account_id']!=body.account_id or tx['amount_cents']!=-body.total_cents or tx['kind'] not in ('expense','unclassified') or gap>3:
                    raise HTTPException(409,'Seçilen işlem hesap, tutar, tür veya tarih bakımından fişle uyuşmuyor.')
                if db.execute('SELECT COUNT(*) AS n FROM receipts WHERE transaction_id=?',(transaction_id,)).fetchone()['n']>=5:
                    raise HTTPException(400,'İşlem başına en fazla 5 fiş eklenebilir.')
                # An optional blank category must not overwrite an already reviewed one.
                resolved_cat=body.category.strip() or tx['category'] or resolved_cat
                db.execute('UPDATE transactions SET kind=?,category=? WHERE id=?',('expense',resolved_cat,transaction_id))
            else:
                transaction_id=uid()
                db.execute('''INSERT INTO transactions(id,account_id,booked_at,amount_cents,kind,category,description)
                  VALUES (?,?,?,?,?,?,?)''',(transaction_id,body.account_id,date,-body.total_cents,'expense',resolved_cat,body.merchant.strip()))
            receipt_id=uid()
            storage.put(name,content);stored=True
            db.execute('INSERT INTO receipts(id,transaction_id,filename,created_at) VALUES (?,?,?,?)',(receipt_id,transaction_id,name,now()))
            db.execute('''INSERT INTO receipt_captures(id,user_id,request_key,digest,image_hash,transaction_id,receipt_id,merchant,ocr_text)
                VALUES (?,?,?,?,?,?,?,?,?)''',(uid(),current['id'],str(body.request_key),digest,image_hash,transaction_id,receipt_id,body.merchant.strip(),body.ocr_text))
    except Exception as exc:
        if stored:
            try:storage.remove(name)
            except Exception:pass
        if isinstance(exc,HTTPException):raise
        raise HTTPException(503,'Fiş kaydedilemedi; aynı formdan tekrar deneyebilirsiniz.')
    return {'transaction_id':transaction_id,'receipt_id':receipt_id,'replayed':False}


@app.get('/transactions/{transaction_id}/receipts')
def receipt_list(transaction_id:str,current=Depends(user)):
    with connect() as db:
        own_transaction(db,transaction_id,current['id'])
        rows=db.execute('''SELECT r.id,r.created_at,c.merchant,c.ocr_text FROM receipts r
          LEFT JOIN receipt_captures c ON c.receipt_id=r.id WHERE r.transaction_id=?''',(transaction_id,)).fetchall()
    return [dict(r) for r in rows]


def own_receipt(db,receipt_id,user_id):
    row=db.execute('SELECT r.* FROM receipts r JOIN transactions t ON t.id=r.transaction_id JOIN accounts a ON a.id=t.account_id WHERE r.id=? AND a.user_id=?',(receipt_id,user_id)).fetchone()
    if not row:
        raise HTTPException(404,'Fiş bulunamadı.')
    return row


@app.get('/receipts/{receipt_id}')
def receipt_image(receipt_id:str,current=Depends(user)):
    with connect() as db:
        row=own_receipt(db,receipt_id,current['id'])
    try:
        return Response(storage.get(row['filename']),media_type='image/jpeg')
    except Exception:
        raise HTTPException(503,'Fiş şu anda okunamıyor.')


@app.delete('/receipts/{receipt_id}')
def delete_receipt(receipt_id:str,current=Depends(user)):
    with connect() as db:
        row=own_receipt(db,receipt_id,current['id'])
        try:
            storage.remove(row['filename'])
        except Exception:
            raise HTTPException(503,'Fiş silinemedi; tekrar deneyin.')
        db.execute('DELETE FROM receipts WHERE id=?',(receipt_id,))
    return {'ok':True}


@app.get('/export')
def export(current=Depends(user)):
    with connect() as db:
        data={'version':1,'exported_at':now(),'email':current['email']}
        data['accounts']=[dict(r) for r in db.execute('SELECT id,name,opening_cents,currency FROM accounts WHERE user_id=?',(current['id'],)).fetchall()]
        data['recurring_income']=recurring_income_items(db, current['id'])
        data['recurring_income_payments']=[dict(row) for row in db.execute('''SELECT p.income_id,p.month,p.transaction_id
            FROM recurring_income_payments p JOIN recurring_income i ON i.id=p.income_id WHERE i.user_id=?''',
            (current['id'],)).fetchall()]
        data['transactions']=[dict(r) for r in db.execute('SELECT t.* FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE a.user_id=?',(current['id'],)).fetchall()]
        receipts=db.execute('SELECT r.* FROM receipts r JOIN transactions t ON t.id=r.transaction_id JOIN accounts a ON a.id=t.account_id WHERE a.user_id=?',(current['id'],)).fetchall()
        data['receipts']=[dict(r) for r in receipts]
        data['receipt_captures']=[dict(r) for r in db.execute('SELECT transaction_id,receipt_id,merchant,ocr_text FROM receipt_captures WHERE user_id=?',(current['id'],)).fetchall()]
    output=tempfile.SpooledTemporaryFile(max_size=8*1024*1024,mode='w+b')
    try:
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('budgie.json',json.dumps(data,ensure_ascii=False,indent=2))
            for receipt in receipts:
                archive.writestr('receipts/'+receipt['id']+'.jpg',storage.get(receipt['filename']))
    except Exception:
        output.close()
        raise HTTPException(503,'Yedek tamamlanamadı; fişlere erişimi kontrol edin.')
    output.seek(0)
    def chunks():
        try:
            while data:=output.read(65536):
                yield data
        finally:
            output.close()
    return StreamingResponse(chunks(),media_type='application/zip',headers={'Content-Disposition':'attachment; filename="budgie-export.zip"'})


class PasswordConfirmation(BaseModel):
    password:str=Field(max_length=128)


@app.delete('/me')
def delete_me(body:PasswordConfirmation,current=Depends(user)):
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT password FROM users WHERE id=?',(current['id'],)).fetchone()
        if not check_password(body.password,row['password']):
            raise HTTPException(403,'Parola hatalı.')
        receipts=db.execute('SELECT r.filename FROM receipts r JOIN transactions t ON t.id=r.transaction_id JOIN accounts a ON a.id=t.account_id WHERE a.user_id=?',(current['id'],)).fetchall()
        try:
            for receipt in receipts:
                storage.remove(receipt['filename'])
        except Exception:
            raise HTTPException(503,'Dosya silme tamamlanamadı. Hesap korunuyor; yeniden deneyin.')
        db.execute('DELETE FROM users WHERE id=?',(current['id'],))
    return {'ok':True}
