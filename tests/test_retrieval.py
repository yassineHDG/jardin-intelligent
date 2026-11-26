from common.db import Session, Document
from common.retrieval import search
from ingestion.index import chunks

def test_unverified_sources_excluded():
    with Session.begin() as s:
        s.add(Document(id='a', title='Tomate', source='demo', text='tomate eau', verified=False))
        s.add(Document(id='b', title='Tomate', source='demo', text='tomate eau', verified=True))
    assert [d['id'] for d in search('tomate')] == ['b']

def test_no_source_no_result():
    assert search('maladie inconnue') == []

def test_chunk_overlap():
    text = '0123456789'*300
    result = chunks(text)
    assert result[0][-200:] == result[1][:200]
