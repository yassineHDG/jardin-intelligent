import functools
import os
from common.settings import get

@functools.lru_cache(maxsize=3)
def embedding_model(name):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(name, trust_remote_code=False, device='cpu')

@functools.lru_cache(maxsize=2)
def rerank_model(name):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(name, trust_remote_code=False, device='cpu')

def client():
    from qdrant_client import QdrantClient
    return QdrantClient(url=get('QDRANT_URL','http://qdrant:6333'),
                        api_key=get('QDRANT_API_KEY') or None, timeout=60)
