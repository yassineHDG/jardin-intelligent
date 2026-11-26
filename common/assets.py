import hashlib
import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path
from sqlalchemy import select, delete, text
from common.db import Session, Document, audit, now, engine
from common.admin_models import Asset, ChunkAsset

_guard = threading.Lock()
class CorpusBusy(Exception):
    pass

@contextmanager
def corpus_lock():
    if not _guard.acquire(blocking=False):
        raise CorpusBusy('Une indexation ou modification du corpus est deja en cours')
    connection = None
    try:
        if engine.dialect.name=='postgresql':
            connection = engine.connect()
            if not connection.scalar(text('SELECT pg_try_advisory_lock(727116)')):
                raise CorpusBusy('Le corpus est utilise par un autre processus')
        yield
    finally:
        if connection:
            connection.execute(text('SELECT pg_advisory_unlock(727116)'))
            connection.close()
        _guard.release()

def root():
    return Path(os.getenv('DATA_DIR','data')).resolve()

def safe_path(relative):
    target = (root()/relative).resolve()
    if not target.is_relative_to(root()) or target==root() or any(p.startswith('.') for p in Path(relative).parts):
        raise ValueError('Chemin de fichier non autorise')
    return target

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()

def fingerprint(asset):
    return hashlib.sha256((asset.sha256+asset.meta+str(asset.verified)).encode()).hexdigest()

def sync_disk():
    """Importe les documents existants sans modifier ceux geres depuis l'interface."""
    with Session.begin() as s:
        known = {a.path for a in s.scalars(select(Asset))}
        for folder in ('docs','plantes','images'):
            directory = root()/folder
            if not directory.exists():
                continue
            for p in sorted(directory.rglob('*')):
                if p.suffix.lower() not in ('.pdf','.md','.txt','.jpg','.jpeg','.png','.webp') or p.is_symlink():
                    continue
                relative = p.relative_to(root()).as_posix()
                if relative in known or p.name=='README.md':
                    continue
                meta_path = p.with_suffix(p.suffix+'.json')
                if not meta_path.exists():
                    continue
                meta = json.loads(meta_path.read_text(encoding='utf-8'))
                kind = 'image' if p.suffix.lower() in ('.jpg','.jpeg','.png','.webp') else 'document'
                s.add(Asset(path=relative,name=p.name,kind=kind,sha256=digest(p),size=p.stat().st_size,
                            meta=json.dumps(meta,ensure_ascii=False),verified=meta.get('verified') is True))

def invalidate_asset(s, asset_id):
    ids = list(s.scalars(select(ChunkAsset.chunk_id).where(ChunkAsset.asset_id==asset_id)))
    if ids:
        s.execute(delete(Document).where(Document.id.in_(ids)))
    s.execute(delete(ChunkAsset).where(ChunkAsset.asset_id==asset_id))

def serialize(asset):
    meta = json.loads(asset.meta)
    return {'collection':asset.collection,'access_roles':json.loads(asset.access_roles),'id':asset.id,'name':asset.name,'path':asset.path,'kind':asset.kind,'size':asset.size,
            'sha256':asset.sha256,'verified':asset.verified,'meta':meta,'created':asset.created,
            'updated':asset.updated,'indexed':asset.indexed_hash==fingerprint(asset)}
