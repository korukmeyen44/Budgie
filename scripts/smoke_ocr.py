"""Real CPU inference and receipt field extraction; run with requirements-ocr installed."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from budgie.ocr import recognize

data = recognize((ROOT / 'tests/fixtures/receipt.png').read_bytes())
script = "const p=require('./frontend/receipt-parser.js');let s='';process.stdin.on('data',d=>s+=d);process.stdin.on('end',()=>{process.stdout.write(JSON.stringify(p.parse(JSON.parse(s))));});"
parsed = subprocess.run(['node', '-e', script], cwd=ROOT, input=json.dumps(data),
                        text=True, capture_output=True, check=True)
fields = json.loads(parsed.stdout)
assert fields['total_cents'] == 25050, fields
assert fields['date'] == '2026-11-02', fields
assert 'MARKET' in fields['merchant'], fields
print(json.dumps({'engine': data['engine'], 'fields': fields}, ensure_ascii=False))
