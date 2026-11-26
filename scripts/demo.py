"""Demo hors ligne isolee : ni Telegram, ni Google, ni meteo en ligne."""
import os
from pathlib import Path
import tempfile
import sys
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
os.environ['DATABASE_URL'] = 'sqlite:///'+str(Path(tempfile.mkdtemp(prefix='jardin-demo-'))/'demo.db')
os.environ['DATA_DIR'] = str(root/'data')
os.environ['TELEGRAM_OWNER_ID'] = '123456'
os.environ['ALLOW_IRRIGATION'] = 'true'
from common.db import Session, Zone, Run, bootstrap, value, put, now
from common.policy import propose, confirm
from simulateur.main import tick, recover
from common.status import status

bootstrap()
tick(7*86400)  # horloge et sechage, pour la demo de validation seulement
weather = {'rain_24h_mm': 0, 'temperature_c': 22, 'fetched_at': now(), 'source': 'METEO FACTICE DE TEST'}
p = propose('123456', 'zone1', weather)
print('PROPOSITION :', p)
print('VALIDATION HUMAINE SIMULEE PAR LE SCRIPT :', confirm('123456', p['id'], True, weather))
print('DOUBLE VALIDATION :', confirm('123456', p['id'], True, weather))
tick(300, weather)
print('A MI PARCOURS :', status())
tick(300, weather)
with Session() as s:
    r = s.get(Run, p['id'])
    print('TERMINE :', r.status, '| eau consommee :', r.litres, 'L | humidite :', r.before, '->', r.after)
# Demonstration du blocage pluie avant toute ouverture.
weather['rain_24h_mm'] = 10
print('PLUIE :', propose('123456', 'zone2', weather))
recover()
print('Demo terminee. Aucune donnee de votre installation n a ete modifiee.')
