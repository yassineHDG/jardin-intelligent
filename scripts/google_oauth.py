"""Executer sur le PC avec navigateur, puis garder secrets/ uniquement sur ce PC."""
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

root = Path(__file__).resolve().parents[1]
SCOPES = ['https://www.googleapis.com/auth/calendar.events.owned',
          'https://www.googleapis.com/auth/gmail.send']
source = root/'secrets/credentials.json'
if not source.exists():
    raise SystemExit('Placer le client OAuth Bureau Google dans secrets/credentials.json. Voir docs/GOOGLE.md.')
flow = InstalledAppFlow.from_client_secrets_file(str(source), SCOPES)
creds = flow.run_local_server(port=0, access_type='offline', prompt='consent')
path = root/'secrets/token.json'
path.write_text(creds.to_json(), encoding='utf-8')
path.chmod(0o600)
print('Autorisation terminee. Verifiez le compte autorise et activez GOOGLE_ENABLED=true dans .env.')
