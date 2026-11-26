from sqlalchemy import delete
from common.db import Session,Conversation,Audit,value,put,now
from common.admin_models import Metric,LoginSession
from common.settings import get

def prune_private_history():
    with Session.begin() as s:
        if now()-value(s,'last_retention',0)<86400:return
        cutoff=now()-int(get('RETENTION_DAYS',30))*86400
        s.execute(delete(Conversation).where(Conversation.at<cutoff))
        s.execute(delete(Audit).where(Audit.at<cutoff))
        s.execute(delete(Metric).where(Metric.at<cutoff))
        s.execute(delete(LoginSession).where(LoginSession.expires<now()))
        put(s,'last_retention',now())
