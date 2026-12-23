"""Recherche hybride configurable avec traces et filtrage des ressources actives."""
import io
import json
import math
import re
import time
import unicodedata
import threading
_search_gate=threading.BoundedSemaphore(1)
from collections import Counter
from sqlalchemy import select
from common.db import Session, Document, value
from common.admin_models import Asset, ChunkAsset
from common.assets import fingerprint
from common.settings import get
from common.vector import client, embedding_model, rerank_model

STOP=set('le la les de du des un une et en est pour sur avec dans au aux ma mon mes je il elle que comment quoi a'.split())

def tokens(text):
    text=''.join(c for c in unicodedata.normalize('NFKD',text.lower()) if not unicodedata.combining(c))
    return [t for t in re.findall(r'\w+',text) if t not in STOP and len(t)>1]

def rerank_shortlist(question, candidates, limit, scorer, initial, threshold):
    """Score the strongest RRF candidates first; extend only if evidence is thin.
    Never reuse scores across requests or alter access restrictions or thresholds.
    """
    initial=min(len(candidates),max(limit,initial))
    def score(batch):
        values=list(scorer.predict([(question,d['text']) for d in batch]))
        if len(values)!=len(batch) or any(not math.isfinite(float(v)) for v in values):
            raise ValueError('Invalid reranker scores')
        return [{**d,'rerank_score':float(v)} for d,v in zip(batch,values)]
    scored=score(candidates[:initial])
    expanded=initial<len(candidates) and sum(d['rerank_score']>=threshold for d in scored)<min(2,limit)
    if expanded:
        scored.extend(score(candidates[initial:]))
    ranked=sorted((d for d in scored if d['rerank_score']>=threshold),key=lambda d:d['rerank_score'],reverse=True)
    return ranked,len(scored),expanded


def _search_trace(question,image=None,limit=None,plant='',asset_id='',principal=None):
    from common.security import can_read
    start=time.perf_counter();timings={}
    limit=int(limit or get('TOP_K',5))
    candidates=max(limit,int(get('SEARCH_CANDIDATES',30)))
    with Session() as s:
        manifest=value(s,'index_manifest',{})
        assets={a.id:a for a in s.scalars(select(Asset).where(Asset.active.is_(True),Asset.verified.is_(True))) if can_read(a,principal)}
        links={m.chunk_id:m.asset_id for m in s.scalars(select(ChunkAsset))}
        docs=[]
        for d in s.scalars(select(Document).where(Document.verified.is_(True))):
            aid=links.get(d.id)
            if (manifest or principal is not None) and (not aid or aid not in assets):
                continue
            a=assets.get(aid)
            meta=json.loads(a.meta) if a else {}
            if plant and meta.get('plant','').lower()!=plant.lower():continue
            if asset_id and aid!=asset_id:continue
            docs.append({'id':d.id,'title':d.title,'source':d.source,'page':d.page,'text':d.text,
                         'asset_id':aid,'file':a.name if a else d.title,'plant':meta.get('plant','')})
    query=tokens(question)
    terms=[Counter(tokens(d['text']+' '+d['title'])) for d in docs]
    lengths=[sum(t.values()) for t in terms]
    avg=sum(lengths)/max(1,len(lengths)) or 1
    df=Counter(t for tf in terms for t in tf)
    lexical=[]
    for d,tf,length in zip(docs,terms,lengths):
        score=sum(math.log(1+(len(docs)-df[t]+0.5)/(df[t]+0.5))*(tf[t]*2.2)/
                  (tf[t]+1.2*(0.25+0.75*length/avg)) for t in query)
        if score>0:
            lexical.append({**d,'lexical_score':score})
    lexical=sorted(lexical,key=lambda d:d['lexical_score'],reverse=True)[:candidates]
    timings['lexical_ms']=round((time.perf_counter()-start)*1000,1)
    mode=get('SEARCH_MODE','lexical')
    ranks=[] if mode=='semantic' else [(lexical,float(get('LEXICAL_WEIGHT',1)),'lexical')]
    warnings=[]
    if mode!='lexical':
        try:
            from qdrant_client import models
            if not manifest.get('vector'):
                raise ValueError('Lancez une indexation vectorielle avant de choisir ce mode')
            if manifest.get('text_model')!=get('TEXT_MODEL') or manifest.get('endpoint')!=get('QDRANT_URL'):
                raise ValueError('Le modele ou serveur a change : reconstruisez l index')
            stage=time.perf_counter()
            q=client()
            text_vector=embedding_model(manifest['text_model']).encode(question,normalize_embeddings=True).tolist()
            timings['embedding_ms']=round((time.perf_counter()-stage)*1000,1)
            conditions=[]
            if principal is not None:
                conditions.append(models.FieldCondition(key='asset_id',match=models.MatchAny(any=list(assets))))
            if asset_id:conditions.append(models.FieldCondition(key='asset_id',match=models.MatchValue(value=asset_id)))
            if plant:conditions.append(models.FieldCondition(key='plant',match=models.MatchValue(value=plant)))
            vector_filter=models.Filter(must=conditions) if conditions else None
            stage=time.perf_counter()
            hits=q.query_points(manifest['text_collection'],query=text_vector,query_filter=vector_filter,limit=candidates,
                                score_threshold=float(get('MIN_VECTOR_SCORE',0.15))).points
            timings['vector_ms']=round((time.perf_counter()-stage)*1000,1)
            allowed={d['id']:d for d in docs}
            vectors=[]
            for h in hits:
                key=str(h.id).replace('-','')
                if key in allowed:
                    vectors.append({**allowed[key],'vector_score':h.score})
            ranks.append((vectors,float(get('VECTOR_WEIGHT',1)),'vector'))
            if image and manifest.get('image_collection'):
                from PIL import Image
                vec=embedding_model(manifest['image_model']).encode(Image.open(io.BytesIO(image)).convert('RGB'),normalize_embeddings=True).tolist()
                hits=q.query_points(manifest['image_collection'],query=vec,query_filter=vector_filter,limit=candidates,
                                    score_threshold=float(get('MIN_VECTOR_SCORE',0.15))).points
                photos=[]
                for h in hits:
                    a=assets.get(h.payload.get('asset_id'))
                    if not a or a.indexed_hash!=fingerprint(a) or (asset_id and a.id!=asset_id):continue
                    meta=json.loads(a.meta)
                    if plant and meta.get('plant','').lower()!=plant.lower():continue
                    photos.append({**h.payload,'id':str(h.id).replace('-',''),'vector_score':h.score,
                                   'text':h.payload.get('text',''),'file':a.name,'image':True})
                ranks.append((photos,float(get('VECTOR_WEIGHT',1)),'image'))
        except Exception as e:
            warnings.append(str(e) if isinstance(e,ValueError) else 'Qdrant ou modele indisponible : repli sur recherche lexicale')
            if mode=='semantic':ranks=[(lexical,1,'lexical')]
    fusion_started=time.perf_counter()
    fused,items={},{}
    k=int(get('RRF_K',60))
    for ranked,weight,channel in ranks:
        for position,d in enumerate(ranked,1):
            key=d['id'];fused[key]=fused.get(key,0)+weight/(k+position)
            items[key]={**items.get(key,{}),**d}
    result=[{**items[key],'fusion_score':fused[key]} for key in sorted(fused,key=fused.get,reverse=True)[:candidates]]
    timings["fusion_ms"]=round((time.perf_counter()-fusion_started)*1000,1)
    candidate_count=len(result)
    reranked_count=0;rerank_expanded=False;filtered=0
    if get('RERANK_ENABLED','false')=='true' and result:
        try:
            stage=time.perf_counter()
            threshold=float(get('MIN_RERANK_SCORE',0))
            result,reranked_count,rerank_expanded=rerank_shortlist(
                question,result,limit,rerank_model(get('RERANK_MODEL')),
                int(get('RERANK_CANDIDATES',10)),threshold)
            timings['rerank_ms']=round((time.perf_counter()-stage)*1000,1)
            filtered=reranked_count-len(result)
        except Exception:
            warnings.append('Reranker indisponible : ordre de fusion conserve')
    if candidate_count and not result:warnings.append('Aucune source suffisamment pertinente après filtrage. Les scores ne sont pas des probabilités de vérité.')
    return {'results':result[:limit], 'timings':timings, 'filtered':filtered,'reranked_candidates':reranked_count,'rerank_expanded':rerank_expanded,'warnings':warnings,'mode':mode,
            'elapsed_ms':round((time.perf_counter()-start)*1000,1),'candidates':candidate_count,
            'generation':manifest.get('generation'),'query':question}

def search_trace(question,image=None,limit=None,plant='',asset_id='',principal=None):
    started=time.perf_counter()
    if not _search_gate.acquire(timeout=5):
        return {'results':[],'busy':True,'warnings':['Recherche occupée : réessayez dans quelques instants.'],
                'elapsed_ms':round((time.perf_counter()-started)*1000),'candidates':0,'timings':{},'mode':get('SEARCH_MODE','lexical'),'query':question}
    try:return _search_trace(question,image,limit,plant,asset_id,principal)
    finally:_search_gate.release()


def search(question,image=None,limit=None):
    return search_trace(question,image,limit)['results']
