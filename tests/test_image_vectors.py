import io
import json
from pathlib import Path
import numpy as np
import pytest
from PIL import Image
from qdrant_client import QdrantClient
from common.db import Session
from common.admin_models import Asset, Task
from common.assets import digest, root
from common.settings import save
import common.retrieval as retrieval
import ingestion.pipeline as pipeline
import admin.jobs as jobs

class Model:
    def get_sentence_embedding_dimension(self):return 3
    def encode(self,items,**kwargs):
        def one(item):return [1.,2.,3.]
        if isinstance(items,str) or isinstance(items,Image.Image):return np.array(one(items))
        return np.array([one(item) for item in items])

@pytest.fixture
def indexed(monkeypatch):
    q=QdrantClient(':memory:');model=Model()
    monkeypatch.setattr(pipeline,'client',lambda:q);monkeypatch.setattr(pipeline,'embedding_model',lambda n:model)
    monkeypatch.setattr(retrieval,'client',lambda:q);monkeypatch.setattr(retrieval,'embedding_model',lambda n:model)
    monkeypatch.setattr(jobs,'client',lambda:q)
    p=root()/'images'/'reference.png';Image.new('RGB',(8,8),(50,120,40)).save(p)
    with Session.begin() as s:
        asset=Asset(path='images/reference.png',name='reference.png',kind='image',sha256=digest(p),size=p.stat().st_size,
                    meta=json.dumps({'title':'Feuille de reference','source':'Photo personnelle','plant':'tomate','description':'Feuille verte saine','verified':True}),verified=True)
        s.add(asset);s.flush();aid=asset.id
    manifest=pipeline.rebuild(vector_override=True)
    save({'SEARCH_MODE':'hybrid'})
    yield q,aid,p,manifest
    q.close()

def test_image_vectors_are_retrieved_and_unverified_images_excluded(indexed):
    q,aid,path,manifest=indexed
    result=retrieval.search_trace('feuille tomate',image=path.read_bytes())
    assert not result['warnings']
    assert any(r.get('image') and r['asset_id']==aid for r in result['results'])
    with Session.begin() as s:s.get(Asset,aid).verified=False
    result=retrieval.search_trace('feuille tomate',image=path.read_bytes())
    assert not any(r.get('image') for r in result['results'])

def test_purge_task_removes_deleted_asset_points(indexed):
    q,aid,path,manifest=indexed
    assert q.get_collection(manifest['image_collection']).points_count==1
    with Session.begin() as s:
        s.get(Asset,aid).active=False
        job=Task(kind='purge_asset',result=json.dumps({'asset_id':aid}));s.add(job);s.flush();jid=job.id
    jobs.run(jid)
    with Session() as s:assert s.get(Task,jid).status=='done'
    assert q.get_collection(manifest['image_collection']).points_count==0
