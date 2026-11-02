import os
from urllib.parse import urlparse, parse_qs


def production_errors():
    errors=[]
    for name in ('DATABASE_URL','SUPABASE_URL','SUPABASE_SECRET_KEY','ALLOWED_ORIGINS'):
        if not os.environ.get(name):errors.append(name+' eksik')
    database=os.environ.get('DATABASE_URL','')
    parsed=urlparse(database)
    if database and parsed.scheme not in ('postgresql','postgresql+psycopg'):
        errors.append('PostgreSQL bağlantısı gerekli')
    if database and parse_qs(parsed.query).get('sslmode',[''])[0] not in ('require','verify-ca','verify-full'):
        errors.append('DATABASE_URL TLS gerektiren sslmode içermeli')
    for origin in os.environ.get('ALLOWED_ORIGINS','').split(','):
        parsed=urlparse(origin.strip())
        if parsed.scheme!='https' or not parsed.hostname or parsed.path not in ('','/') or parsed.query or parsed.fragment or parsed.username or '*' in origin:
            errors.append('ALLOWED_ORIGINS tam HTTPS origin olmalı (yol içermez)')
    parsed=urlparse(os.environ.get('SUPABASE_URL',''))
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
        errors.append('SUPABASE_URL geçerli bir HTTPS adresi olmalı')
    return errors
