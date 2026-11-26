import json
import logging
import threading
from sqlalchemy import select
from common.db import Session, now, audit
from common.admin_models import Task
from common.assets import CorpusBusy, corpus_lock
from ingestion.pipeline import rebuild, clear_index
from common.vector import client

log=logging.getLogger(__name__)
stop_event=threading.Event()
thread=None

def update(task_id,progress,message):
    with Session.begin() as s:
        row=s.get(Task,task_id)
        row.progress=progress;row.message=message

def enqueue(kind):
    if kind not in ('index_vector','index_lexical','clear_index','snapshot'):
        raise ValueError('Type de tache inconnu')
    with Session.begin() as s:
        existing=s.scalar(select(Task).where(Task.status.in_(['queued','running'])))
        if existing:raise CorpusBusy('Une tache est deja en attente ou en cours')
        task=Task(kind=kind)
        s.add(task);s.flush()
        audit(s,'tache_admin_creee',{'id':task.id,'kind':kind},'admin')
        return task.id

def run(task_id):
    with Session.begin() as s:
        row=s.get(Task,task_id)
        if not row or row.status!='queued':return
        row.status='running';row.started=now();kind=row.kind;payload=json.loads(row.result or '{}')
    try:
        if kind.startswith('index_'):
            result=rebuild(lambda p,m:update(task_id,p,m),vector_override=kind=='index_vector')
        elif kind=='purge_asset':
            from qdrant_client import models
            with corpus_lock():
                q=client()
                for collection in q.get_collections().collections:
                    if collection.name.startswith(('jardin_text_','jardin_images_')):
                        q.delete(collection.name,points_selector=models.FilterSelector(filter=models.Filter(must=[
                            models.FieldCondition(key='asset_id',match=models.MatchValue(value=payload['asset_id']))])),wait=True)
                result={'asset_id':payload['asset_id'],'purged':True}
        elif kind=='clear_index':
            result=clear_index()
        else:
            from common.db import value
            with corpus_lock(),Session() as s:
                manifest=value(s,'index_manifest',{})
                q=client();result={}
                for name in (manifest.get('text_collection'),manifest.get('image_collection')):
                    if name:result[name]=q.create_snapshot(name).name
        with Session.begin() as s:
            row=s.get(Task,task_id)
            row.status='done';row.progress=100;row.message='Termine';row.ended=now();row.result=json.dumps(result)
    except Exception as error:
        with Session.begin() as s:
            row=s.get(Task,task_id)
            if isinstance(error,CorpusBusy):
                row.status='queued';row.message='En attente de liberation du corpus'
            else:
                row.status='failed';row.ended=now()
                row.error=str(error)[:600] if isinstance(error,ValueError) else type(error).__name__+' : verifiez la connexion et les modeles configures'
                row.message='Echec : l index actif precedent est conserve' if kind.startswith('index_') else 'Tache echouee'
                audit(s,'tache_admin_echouee',{'id':task_id,'error':type(error).__name__},'admin')
        log.warning('Tache %s : %s',task_id,type(error).__name__)

def worker():
    while not stop_event.wait(1):
        with Session() as s:
            item=s.scalar(select(Task).where(Task.status=='queued').order_by(Task.created))
            task_id=item.id if item else None
        if task_id:run(task_id)

def start():
    global thread
    stop_event.clear()
    with Session.begin() as s:
        for row in s.scalars(select(Task).where(Task.status=='running')):
            row.status='interrupted';row.ended=now();row.error='Service redemarre : relancer cette tache';row.message='Interrompue'
    thread=threading.Thread(target=worker,name='jardin-indexer',daemon=True);thread.start()

def stop():
    stop_event.set()
    if thread:thread.join(timeout=2)
