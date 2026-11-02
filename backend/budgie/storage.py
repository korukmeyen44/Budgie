import os
from pathlib import Path
from urllib.parse import quote
import httpx
from .db import data_dir


def remote():
    return bool(os.environ.get('SUPABASE_URL'))


def request(method, path, **kwargs):
    key = os.environ['SUPABASE_SECRET_KEY']
    headers = {'apikey': key}
    if not key.startswith('sb_secret_'):
        headers['Authorization'] = f'Bearer {key}'
    headers.update(kwargs.pop('headers', {}))
    with httpx.Client(timeout=30) as client:
        response = client.request(method, os.environ['SUPABASE_URL'].rstrip('/') + '/storage/v1/' + path, headers=headers, **kwargs)
        response.raise_for_status()
        return response


def object_path(name):
    return 'object/' + quote(os.environ.get('SUPABASE_BUCKET', 'receipts'), safe='') + '/' + quote(name, safe='/')


def put(name, content):
    if remote():
        request('POST', object_path(name), content=content, headers={'Content-Type': 'image/jpeg', 'x-upsert': 'false'})
    else:
        path = data_dir() / 'receipts' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def get(name):
    if remote():
        return request('GET', object_path(name)).content
    return (data_dir() / 'receipts' / name).read_bytes()


def remove(name):
    if remote():
        response = request('DELETE', 'object/' + quote(os.environ.get('SUPABASE_BUCKET', 'receipts'), safe=''), json={'prefixes': [name]})
        return response
    (data_dir() / 'receipts' / name).unlink(missing_ok=True)


def check_bucket():
    if remote():
        bucket = request('GET', 'bucket/' + quote(os.environ.get('SUPABASE_BUCKET', 'receipts'), safe='')).json()
        if bucket.get('public') is not False:
            raise RuntimeError('Fiş bucket gizli (private) olmalı.')
