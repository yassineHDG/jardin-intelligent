import hashlib
import hmac
import os
from urllib.parse import urlencode
from common.db import now
from common.settings import get

def sign_unsubscribe(expires):
    key=os.getenv('INTERNAL_TOKEN','')
    if len(key)<32:raise ValueError('Clé de signature absente')
    return hmac.new(key.encode(),('unsubscribe:'+str(expires)).encode(),hashlib.sha256).hexdigest()

def unsubscribe_url():
    base=get('APP_PUBLIC_URL','http://localhost:8088').rstrip('/')
    expires=int(now()+7*86400)
    try:return base+'/api/reports/unsubscribe?'+urlencode({'expires':expires,'signature':sign_unsubscribe(expires)})
    except ValueError:return base+'/#privacy'

def valid_unsubscribe(expires,signature):
    try:return now()<int(expires)<=now()+8*86400 and hmac.compare_digest(sign_unsubscribe(int(expires)),signature)
    except (ValueError,TypeError):return False

def stop_automatic_reports(s):
    from sqlalchemy import select
    from common.db import Outbox,put
    put(s,'reports_unsubscribed',True)
    for job in s.scalars(select(Outbox).where(Outbox.id.like('weekly-%'),Outbox.status=='pending').with_for_update()):
        job.status='cancelled';job.error='Rapports automatiques désactivés'
