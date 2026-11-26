from common.settings import get as setting
"""MCP Google : uniquement les evenements et rapports deja inscrits au journal."""
import base64
import json
import os
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo
from sqlalchemy import select
from fastmcp import FastMCP
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from common.db import Session, Outbox, Run, Zone, Proposal, bootstrap, audit, now
from common.policy import authenticate
from common.report import build_report_message

def google_service(name,version,creds):
    import httplib2
    from google_auth_httplib2 import AuthorizedHttp
    http=httplib2.Http(timeout=45,ca_certs=os.getenv('SSL_CERT_FILE') or None)
    return build(name,version,http=AuthorizedHttp(creds,http=http),cache_discovery=False)

mcp = FastMCP('Agenda et rapports du jardin')
SCOPES = ['https://www.googleapis.com/auth/calendar.events.owned',
          'https://www.googleapis.com/auth/gmail.send']

def credentials():
    path = Path('/tokens/token.json')
    creds = Credentials.from_authorized_user_file(str(path), SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        path.write_text(creds.to_json())
        path.chmod(0o600)
    if not creds.valid:
        raise ValueError('Jeton Google invalide : refaire OAuth')
    return creds

@mcp.tool
async def dispatch(token: str, job_id: str) -> dict:
    authenticate(token)
    if setting('GOOGLE_ENABLED', 'false').lower() != 'true':
        return {'status': 'disabled', 'reason': 'GOOGLE_ENABLED=false'}
    # Valider OAuth AVANT de marquer un mail comme en cours d'envoi.
    creds = credentials()
    with Session.begin() as s:
        job = s.scalar(select(Outbox).where(Outbox.id == job_id).with_for_update())
        if not job:
            raise ValueError('Tache introuvable')
        if job.status != 'pending':
            return {'status': job.status}
        if job.retry_at > now():
            return {'status': 'waiting'}
        kind, payload = job.kind, json.loads(job.payload)
        if kind not in ('calendar', 'report'):
            raise ValueError('Type de tache interdit')
        job.status, job.attempts = 'inflight', job.attempts+1
    try:
        if kind == 'calendar':
            with Session() as s:
                r = s.get(Run, payload['run_id'])
                p = s.get(Proposal, payload['run_id'])
                if not r or not r.started or not p or p.status != 'approved':
                    raise ValueError('Aucun arrosage valide demarre')
                z = s.get(Zone, r.zone)
                tz = ZoneInfo(setting('TZ', 'Africa/Casablanca'))
                start = datetime.fromtimestamp(r.started, tz)
                speed = max(1, min(288, float(setting('SIM_SPEED', '48'))))
                end = start+timedelta(minutes=r.duration/speed)
                event = {'id': 'a'+r.id, 'summary': f'[SIMULATION] Arrosage {z.name} — {r.duration} min simulees',
                         'start': {'dateTime': start.isoformat()}, 'end': {'dateTime': end.isoformat()},
                         'description': f'{p.reason}\nID {r.id}\nVitesse x{speed}; heures reelles.\nHumidite avant {r.before}%'}
            calendar = google_service('calendar','v3',creds)
            try:
                calendar.events().insert(calendarId=setting('GOOGLE_CALENDAR_ID', 'primary'), body=event).execute()
            except HttpError as e:
                if e.resp.status != 409:  # ID deterministe : un seul evenement meme apres reprise
                    raise
        else:
            mail = build_report_message(setting('REPORT_RECIPIENT'),setting('GOOGLE_SENDER'),job_id)
            raw = base64.urlsafe_b64encode(mail.as_bytes()).decode()
            gmail = google_service('gmail','v1',creds)
            gmail.users().messages().send(userId='me', body={'raw': raw}).execute()
        with Session.begin() as s:
            job = s.get(Outbox, job_id)
            job.status, job.error = 'done', None
            audit(s, 'google_'+kind+'_ok', {'job': job_id})
        return {'status': 'done'}
    except Exception as e:
        # Pas de renvoi aveugle de mail si le resultat reseau est incertain.
        with Session.begin() as s:
            job = s.get(Outbox, job_id)
            job.status = 'needs_review' if kind == 'report' else 'pending'
            job.error = type(e).__name__
            job.retry_at = now()+min(3600, 60*(2**min(job.attempts, 5)))
            audit(s, 'google_echec', {'job': job_id, 'type': kind, 'error': type(e).__name__})
        return {'status': 'needs_review' if kind == 'report' else 'retry', 'error': type(e).__name__}

if __name__ == '__main__':
    bootstrap()
    # Un crash durant un envoi Gmail impose une verification manuelle.
    with Session.begin() as s:
        for job in s.scalars(select(Outbox).where(Outbox.status == 'inflight')):
            job.status = 'needs_review' if job.kind == 'report' else 'pending'
            job.error = 'Interruption pendant appel Google'
    mcp.run(transport='http', host='0.0.0.0', port=8000)
