"""Reconstruction versionnee ; publication seulement apres succes complet."""
import hashlib
import json
import logging
from pathlib import Path
from sqlalchemy import select, delete
from common.db import Session, Document, audit, value, put, now, uid
from common.admin_models import Asset, ChunkAsset
from common.assets import corpus_lock, sync_disk, safe_path, digest, fingerprint
from common.settings import get, typed
from common.vector import client, embedding_model

log = logging.getLogger(__name__)

def chunks(text,size=1200,overlap=200):
    if size<=0 or not 0<=overlap<size:
        raise ValueError('Decoupage invalide')
    # Paragraphes/phrases privilegies, avec chevauchement borne.
    start = 0
    while start<len(text):
        end=min(len(text),start+size)
        if end<len(text):
            cut=max(text.rfind('\n\n',start+size//2,end),text.rfind('. ',start+size//2,end))
            if cut>start:
                end=cut+1
        part=text[start:end].strip()
        if part:
            yield part
        if end==len(text):
            break
        start=max(start+1,end-overlap)

def extract(asset,size,overlap):
    path=safe_path(asset.path)
    meta=json.loads(asset.meta)
    if path.suffix.lower()=='.pdf':
        from pypdf import PdfReader
        reader=PdfReader(path)
        if reader.is_encrypted:
            raise ValueError(f'{asset.name} : PDF chiffre non pris en charge')
        pages=[page.extract_text() or '' for page in reader.pages]
        if not any(p.strip() for p in pages):
            raise ValueError(f'{asset.name} : PDF scanne, OCR requis avant indexation')
    else:
        pages=[path.read_text(encoding='utf-8')]
    for page,content in enumerate(pages,1):
        for i,chunk in enumerate(chunks(content,size,overlap)):
            key=hashlib.md5(f'{asset.id}:{page}:{i}:{chunk}'.encode()).hexdigest()
            yield {'id':key,'asset_id':asset.id,'title':meta.get('title',asset.name),
                   'source':meta.get('source',asset.path),'page':page,'text':chunk,'verified':asset.verified,
                   'plant':meta.get('plant',''),'file':asset.name}

def build_vectors(q,name,items,model_name,old_collection,old_model,progress):
    from qdrant_client import models
    if items:
        model=embedding_model(model_name)
        dimensions=model.get_sentence_embedding_dimension()
    else:
        # Une collection texte vide reste valide, dimension connue apres chargement.
        model=embedding_model(model_name)
        dimensions=model.get_sentence_embedding_dimension()
    q.create_collection(name,vectors_config=models.VectorParams(size=dimensions,distance=models.Distance.COSINE))
    q.create_payload_index(name,'asset_id',field_schema=models.PayloadSchemaType.KEYWORD)
    q.create_payload_index(name,'plant',field_schema=models.PayloadSchemaType.KEYWORD)
    batch=int(get('EMBED_BATCH_SIZE',32))
    reused=0
    for offset in range(0,len(items),batch):
        group=items[offset:offset+batch]
        cached={}
        if old_collection and old_model==model_name:
            try:
                cached={str(p.id).replace('-',''):p.vector for p in q.retrieve(old_collection,
                        ids=[r['id'] for r in group],with_vectors=True,with_payload=False)}
            except Exception:
                cached={}
        missing=[r for r in group if r['id'] not in cached]
        if missing:
            texts=[r['text'] for r in missing]
            if items[0].get('image'):
                from PIL import Image
                texts=[Image.open(safe_path(r['path'])).convert('RGB') for r in missing]
            vectors=model.encode(texts,normalize_embeddings=True,batch_size=batch)
            cached.update({r['id']:v.tolist() for r,v in zip(missing,vectors)})
        reused+=len(group)-len(missing)
        points=[models.PointStruct(id=r['id'],vector=cached[r['id']],payload={k:v for k,v in r.items() if k not in ('image','path')}) for r in group]
        q.upsert(name,points=points,wait=True)
        progress(min(85,20+int(60*(offset+len(group))/max(1,len(items)))),f'Embeddings : {offset+len(group)}/{len(items)}')
    return reused

def rebuild(progress=lambda p,m:None,vector_override=None):
    with corpus_lock():
        sync_disk()
        size,overlap=int(get('CHUNK_SIZE',1200)),int(get('CHUNK_OVERLAP',200))
        with Session() as s:
            assets=list(s.scalars(select(Asset).where(Asset.active.is_(True)).order_by(Asset.path)))
            previous=value(s,'index_manifest',{})
        docs,images=[],[]
        for i,a in enumerate(assets):
            path=safe_path(a.path)
            if not path.is_file() or digest(path)!=a.sha256:
                raise ValueError(f'{a.name} a change sur disque. Reimportez le fichier avant indexation.')
            if a.verified and a.kind=='document':
                docs.extend(extract(a,size,overlap))
            elif a.verified and a.kind=='image' and get('INDEX_IMAGES','true')=='true':
                meta=json.loads(a.meta)
                images.append({'id':hashlib.md5((a.id+fingerprint(a)).encode()).hexdigest(),
                    'asset_id':a.id,'path':a.path,'image':True,'title':meta.get('title',a.name),
                    'source':meta.get('source',a.path),'text':meta.get('description',''),
                    'page':1,'plant':meta.get('plant',''),'verified':True,'file':a.name})
            progress(int(18*(i+1)/max(1,len(assets))),f'Lecture : {a.name}')
        vector=(get('ENABLE_VECTOR','false')=='true') if vector_override is None else vector_override
        generation=uid()
        manifest={'generation':generation,'created':now(),'text_collection':None,'image_collection':None,
                  'text_model':get('TEXT_MODEL'),'image_model':get('IMAGE_MODEL'),
                  'chunks':len(docs),'images':len(images),'chunk_size':size,'overlap':overlap,
                  'endpoint':get('QDRANT_URL'),'vector':vector}
        q=None
        created=[]
        reused=0
        published=False
        try:
            if vector:
                q=client()
                text_name='jardin_text_'+generation
                created.append(text_name)
                reused+=build_vectors(q,text_name,docs,manifest['text_model'],
                    previous.get('text_collection'),previous.get('text_model'),progress)
                manifest['text_collection']=text_name
                if images:
                    image_name='jardin_images_'+generation
                    created.append(image_name)
                    reused+=build_vectors(q,image_name,images,manifest['image_model'],
                        previous.get('image_collection'),previous.get('image_model'),progress)
                    manifest['image_collection']=image_name
            progress(90,'Publication du corpus valide')
            # Les reponses consultent le nom versionne du manifeste, jamais un index en construction.
            with Session.begin() as s:
                s.execute(delete(ChunkAsset))
                s.execute(delete(Document))
                for row in docs:
                    s.add(Document(**{k:row[k] for k in ('id','title','source','page','text','verified')}))
                    s.add(ChunkAsset(chunk_id=row['id'],asset_id=row['asset_id']))
                for a in assets:
                    live=s.get(Asset,a.id)
                    live.indexed_hash=fingerprint(a) if a.verified and (a.kind=='document' or (vector and get('INDEX_IMAGES','true')=='true')) else None
                put(s,'index_previous',previous)
                put(s,'index_manifest',manifest)
                audit(s,'index_publie',{'generation':generation,'chunks':len(docs),'images':len(images),'reused':reused},'admin')
            published=True
            # Nettoyage apres publication : garder l'index actif et le precedent.
            if q:
                keep={manifest.get('text_collection'),manifest.get('image_collection'),
                      previous.get('text_collection'),previous.get('image_collection')}
                for col in q.get_collections().collections:
                    if col.name.startswith(('jardin_text_','jardin_images_')) and col.name not in keep:
                        try: q.delete_collection(col.name)
                        except Exception: log.warning('Ancienne collection conservee : %s',col.name)
            progress(100,'Indexation terminee')
            return {**manifest,'reused_vectors':reused}
        except Exception:
            if q and not published:
                for name in created:
                    try:q.delete_collection(name)
                    except Exception:pass
            raise

def clear_index():
    with corpus_lock():
        with Session.begin() as s:
            manifest=value(s,'index_manifest',{})
            s.execute(delete(ChunkAsset));s.execute(delete(Document))
            for a in s.scalars(select(Asset)):
                a.indexed_hash=None
            put(s,'index_manifest',{'generation':uid(),'created':now(),'chunks':0,'images':0,'vector':False,
                                    'text_collection':None,'image_collection':None})
            audit(s,'index_vide',{'fichiers_conserves':True},'admin')
        # La recherche ne reference plus l'ancien index, meme si Qdrant est indisponible.
        q=client()
        for col in q.get_collections().collections:
            if col.name.startswith(('jardin_text_','jardin_images_')) or col.name in ('jardin_text','jardin_images'):
                q.delete_collection(col.name)
        return {'cleared':True,'files_kept':True}
