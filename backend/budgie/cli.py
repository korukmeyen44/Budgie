"""Operator commands. Run from backend: python -m budgie.cli ..."""
import argparse
import getpass
import secrets
import time
from .db import connect, initialize
from .app import hashed, passwords


def main():
    parser=argparse.ArgumentParser(description='Budgie yönetimi')
    parser.add_argument('command',choices=['init','invite','reset-password'])
    parser.add_argument('--email')
    args=parser.parse_args()
    initialize()
    if args.command=='init':
        print('Veritabanı hazır (şema v1).')
    elif args.command=='invite':
        token=secrets.token_urlsafe(32)
        with connect() as db:
            db.execute('INSERT INTO invites(hash,expires) VALUES (?,?)',(hashed(token),int(time.time())+7*86400))
        print('7 gün geçerli, tek kullanımlık davet (özel olarak paylaşın):')
        print(token)
    else:
        if not args.email:
            parser.error('--email gerekli')
        password=getpass.getpass('Yeni parola (en az 12 karakter): ')
        if len(password)<12 or len(password)>128:
            parser.error('Parola 12–128 karakter olmalı.')
        if password!=getpass.getpass('Yeni parola tekrar: '):
            parser.error('Parolalar uyuşmuyor.')
        with connect() as db:
            row=db.execute('SELECT id FROM users WHERE email=?',(args.email.strip().lower(),)).fetchone()
            if not row:
                parser.error('Kullanıcı bulunamadı.')
            db.execute('UPDATE users SET password=? WHERE id=?',(passwords.hash(password),row['id']))
            db.execute('DELETE FROM sessions WHERE user_id=?',(row['id'],))
        print('Parola yenilendi ve tüm oturumlar kapatıldı.')


if __name__=='__main__':
    main()
