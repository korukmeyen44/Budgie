import os
import sqlite3
from functools import lru_cache
from contextlib import contextmanager
from pathlib import Path
from sqlalchemy import create_engine, text


@lru_cache(maxsize=4)
def engine_for(url):
    return create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2)


class Result:
    def __init__(self, result):
        self.result = result
        self.rowcount = result.rowcount

    def fetchone(self):
        return self.result.mappings().fetchone()

    def fetchall(self):
        return self.result.mappings().fetchall()


class Postgres:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        if sql.startswith('BEGIN IMMEDIATE'):
            # Serialize write workflows, including import/undo, across instances.
            return self.connection.execute(text('SELECT pg_advisory_xact_lock(48160327)'))
        parts = sql.split('?')
        query = ''.join(part + (f':p{i}' if i < len(parts)-1 else '') for i, part in enumerate(parts))
        return Result(self.connection.execute(text(query), {f'p{i}': value for i, value in enumerate(params)}))

    def executescript(self, script):
        for statement in script.split(';'):
            if statement.strip() and not statement.strip().startswith('PRAGMA'):
                self.connection.execute(text(statement))


def data_dir():
    path = Path(os.environ.get('BUDGIE_DATA_DIR', './data')).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connect():
    url = os.environ.get('DATABASE_URL', '')
    if url:
        if url.startswith('postgresql://'):
            url = url.replace('postgresql://', 'postgresql+psycopg://', 1)
        with engine_for(url).begin() as connection:
            connection.execute(text('SET search_path TO budgie_private'))
            yield Postgres(connection)
        return
    db = sqlite3.connect(data_dir() / 'budgie.db', timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def initialize():
    url = os.environ.get('DATABASE_URL', '')
    if url:
        if url.startswith('postgresql://'):
            url = url.replace('postgresql://', 'postgresql+psycopg://', 1)
        with engine_for(url).begin() as connection:
            connection.execute(text('CREATE SCHEMA IF NOT EXISTS budgie_private'))
            connection.execute(text('REVOKE ALL ON SCHEMA budgie_private FROM PUBLIC'))
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
          id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password TEXT NOT NULL,
          created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS recurring_income (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          source TEXT NOT NULL, monthly_amount_cents BIGINT NOT NULL CHECK (monthly_amount_cents > 0));
        CREATE INDEX IF NOT EXISTS recurring_income_owner ON recurring_income(user_id);
        CREATE TABLE IF NOT EXISTS invites (
          hash TEXT PRIMARY KEY, expires INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS sessions (
          hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS accounts (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          name TEXT NOT NULL, opening_cents BIGINT NOT NULL, currency TEXT NOT NULL DEFAULT 'TRY',
          source_hash TEXT);
        CREATE TABLE IF NOT EXISTS batches (
          id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
          created_at TEXT NOT NULL, added INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS previews (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
          payload TEXT NOT NULL, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS transactions (
          id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
          booked_at TEXT NOT NULL, amount_cents BIGINT NOT NULL,
          kind TEXT NOT NULL, category TEXT NOT NULL DEFAULT '', description TEXT NOT NULL,
          bank_type TEXT NOT NULL DEFAULT '', bank_id TEXT NOT NULL DEFAULT '',
          source_balance_cents BIGINT, fingerprint TEXT,
          batch_id TEXT REFERENCES batches(id) ON DELETE CASCADE,
          UNIQUE(account_id, fingerprint));
        CREATE INDEX IF NOT EXISTS tx_date ON transactions(account_id, booked_at);
        CREATE TABLE IF NOT EXISTS recurring_income_payments (
          income_id TEXT NOT NULL REFERENCES recurring_income(id) ON DELETE CASCADE,
          month TEXT NOT NULL,
          transaction_id TEXT NOT NULL UNIQUE REFERENCES transactions(id) ON DELETE CASCADE,
          PRIMARY KEY (income_id, month));
        CREATE INDEX IF NOT EXISTS accounts_owner ON accounts(user_id);
        CREATE INDEX IF NOT EXISTS previews_owner ON previews(user_id);
        CREATE TABLE IF NOT EXISTS receipts (
          id TEXT PRIMARY KEY, transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
          filename TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS login_attempts (
          key TEXT NOT NULL, at INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS login_rate ON login_attempts(key, at);
        CREATE INDEX IF NOT EXISTS receipt_tx ON receipts(transaction_id);
        CREATE TABLE IF NOT EXISTS receipt_captures (
          id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          request_key TEXT NOT NULL, digest TEXT NOT NULL, image_hash TEXT NOT NULL,
          transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
          receipt_id TEXT NOT NULL REFERENCES receipts(id) ON DELETE CASCADE,
          merchant TEXT NOT NULL, ocr_text TEXT NOT NULL,
          UNIQUE(user_id,request_key), UNIQUE(user_id,image_hash));
        CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY);
        INSERT INTO schema_migrations(version) VALUES (2) ON CONFLICT DO NOTHING;
        INSERT INTO schema_migrations(version) VALUES (3) ON CONFLICT DO NOTHING;
        INSERT INTO schema_migrations(version) VALUES (4) ON CONFLICT DO NOTHING;
        PRAGMA user_version=4;
        ''')
        if url:
            tables = ['users','invites','sessions','accounts','batches','previews','transactions','receipts','login_attempts','receipt_captures','recurring_income','recurring_income_payments','schema_migrations']
            for table in tables:
                db.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
            for role in ('anon','authenticated'):
                if db.execute('SELECT 1 FROM pg_roles WHERE rolname=?',(role,)).fetchone():
                    db.execute(f'REVOKE ALL ON ALL TABLES IN SCHEMA budgie_private FROM {role}')
