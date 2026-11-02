"""Check deployment environment, without printing any secret values."""
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from budgie.config import production_errors

errors=production_errors()
if os.environ.get('APP_ENV')!='production':errors.append('APP_ENV=production gerekli')
if errors:
    print('\n'.join(errors))
    raise SystemExit(1)
print('Dağıtım ortamı biçim kontrolleri geçti. Bağlantı ve bucket erişimi açılışta ayrıca kontrol edilir.')
