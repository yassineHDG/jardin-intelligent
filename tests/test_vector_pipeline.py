import json
from types import SimpleNamespace
import numpy as np
import pytest
from qdrant_client import QdrantClient
from common.db import Session, Document, value
from common.settings import save
from ingestion.pipeline import rebuild
import ingestion.pipeline as pipeline
from sqlalchemy import select

class TinyModel:
    calls=0
    def get_sentence_embedding_dimension(self):return 3
    def encode(self,texts,**kwargs):
        self.calls+=len(texts)
        return np.array([[float(len(t)%13+1),2.,3.] for t in texts])

@pytest.fixture
def vector(monkeypatch):
    q=QdrantClient(':memory:');model=TinyModel()
    monkeypatch.setattr(pipeline,'client',lambda:q)
    monkeypatch.setattr(pipeline,'embedding_model',lambda name:model)
    yield q,model
    q.close()

def test_versioned_publish_and_embedding_reuse(vector):
    q,model=vector
    first=rebuild(vector_override=True)
    initial=model.calls
    assert first['text_collection'].startswith('jardin_text_')
    assert q.get_collection(first['text_collection']).points_count==first['chunks']
    second=rebuild(vector_override=True)
    assert second['generation']!=first['generation']
    assert second['reused_vectors']==second['chunks']
    assert model.calls==initial
    assert q.collection_exists(first['text_collection'])
    third=rebuild(vector_override=True)
    assert q.collection_exists(second['text_collection'])
    assert not q.collection_exists(first['text_collection'])

def test_vector_failure_keeps_published_collection_and_sql(vector,monkeypatch):
    q,model=vector
    first=rebuild(vector_override=True)
    def fail(*args,**kwargs):raise RuntimeError('serveur indisponible')
    monkeypatch.setattr(pipeline,'build_vectors',fail)
    with pytest.raises(RuntimeError):rebuild(vector_override=True)
    with Session() as s:
        assert value(s,'index_manifest')['generation']==first['generation']
        assert s.scalars(select(Document)).first()
    assert q.collection_exists(first['text_collection'])

def test_changed_embedding_model_disables_reuse(vector):
    q,model=vector
    rebuild(vector_override=True);before=model.calls
    save({'TEXT_MODEL':'sentence-transformers/another-test-model'})
    result=rebuild(vector_override=True)
    assert result['reused_vectors']==0
    assert model.calls>before

def test_clear_removes_all_project_collections_and_preserves_sources(vector,monkeypatch):
    from ingestion.pipeline import clear_index
    from common.assets import root
    q,model=vector
    rebuild(vector_override=True);rebuild(vector_override=True)
    result=clear_index()
    assert result['files_kept'] is True
    assert q.get_collections().collections==[]
    assert (root()/'docs/simulation.md').exists()
    with Session() as s:assert s.scalars(select(Document)).first() is None
