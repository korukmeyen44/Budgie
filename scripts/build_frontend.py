"""Build only the public allowlisted frontend. Never copy the repository root."""
import argparse
import json
import os
from pathlib import Path
import shutil
import hashlib
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[1]
FILES=['index.html','app.js','receipt-parser.js','receipt-image.js','receipt-ui.js','ocr.js','style.css','icon.svg','icon-192.png','icon-512.png','manifest.webmanifest','sw.js','sample.csv']


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--api-url',default=os.environ.get('API_URL',''))
    args=parser.parse_args()
    parsed=urlparse(args.api_url)
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise SystemExit('API_URL geçerli, kimlik bilgisi içermeyen bir HTTPS adresi olmalı.')
    output=ROOT/'dist'
    if output.is_symlink():
        raise SystemExit('dist sembolik bağlantı olamaz.')
    output.mkdir(exist_ok=True)
    manifest=ROOT/'frontend/vendor/ocr/assets.json'
    if not manifest.is_file():
        raise SystemExit('OCR dosyaları eksik. Önce npm ci --ignore-scripts ve npm run prepare:ocr çalıştırın.')
    vendor=json.loads(manifest.read_text(encoding='utf-8'))['files']
    for item in vendor:
        source=(ROOT/'frontend'/item['path']).resolve()
        if not source.is_relative_to((ROOT/'frontend/vendor/ocr').resolve()) or hashlib.sha256(source.read_bytes()).hexdigest()!=item['sha256']:
            raise SystemExit('OCR dosya bütünlüğü kontrolü başarısız.')
    paths=FILES+[item['path'] for item in vendor]+['vendor/ocr/assets.json']
    allowed=set(paths+['config.js','.nojekyll'])
    if any(path.is_symlink() or (path.is_file() and path.relative_to(output).as_posix() not in allowed) or (path.is_dir() and not any(name.startswith(path.relative_to(output).as_posix()+'/') for name in allowed)) for path in output.rglob('*')):
        raise SystemExit('dist içinde beklenmeyen dosya var. Temiz bir çıktı dizini kullanın; paketleme durduruldu.')
    for file in paths:
        (output/file).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/'frontend'/file,output/file)
    (output/'config.js').write_text('window.BUDGIE_CONFIG = '+json.dumps({'apiUrl':args.api_url.rstrip('/')})+';\n',encoding='utf-8')
    (output/'.nojekyll').touch()
    print('Statik ön yüz dist/ dizininde hazır.')


if __name__=='__main__':main()
