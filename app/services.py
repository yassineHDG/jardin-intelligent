"""Internal, authenticated RAG, LLM and agent processes."""
import asyncio, base64, hmac, json, logging, os, time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import StreamingResponse
from common.db import bootstrap
from common.settings import get
from app.llm import ModelUnavailable, record_metric, stream_sink
log=logging.getLogger(__name__)
ROLE=os.environ.get('SERVICE_ROLE','')
ready=False

def authorize(request:Request):
    secret=os.environ.get('INTERNAL_TOKEN','')
    if not secret or not hmac.compare_digest(request.headers.get('X-Internal-Token',''),secret):
        raise HTTPException(403,'Forbidden')

def decode(value):
    return base64.b64decode(value,validate=True) if value else None

def warm():
    import torch
    torch.set_num_interop_threads(1)
    from common.vector import embedding_model, rerank_model
    if get('SEARCH_MODE','lexical')!='lexical':
        embedding_model(get('TEXT_MODEL')).encode('warmup',normalize_embeddings=True)
    if get('RERANK_ENABLED','false')=='true':
        rerank_model(get('RERANK_MODEL')).predict([('warmup','warmup')])

@asynccontextmanager
async def lifespan(app):
    global ready
    bootstrap()
    if ROLE=='rag':
        t=time.perf_counter()
        try:
            await asyncio.to_thread(warm)
            record_metric('rag_warmup','startup',t,'ok',1,'local')
        except Exception:
            log.exception('RAG warmup failed')
            record_metric('rag_warmup','startup',t,'error',1,'local')
    ready=True
    yield

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
from common.metrics import install_metrics
install_metrics(app)
@app.get('/health')
def health():
    return {'ok':ready,'service':ROLE}

def streamed(run,preview):
    async def events():
        queue=asyncio.Queue(maxsize=1)
        async def sink(text):
            if queue.full():queue.get_nowait()
            queue.put_nowait({'preview':text})
        async def execute():
            token=stream_sink.set(sink if preview else None)
            try:result={'result':await run()}
            except ModelUnavailable as e:
                result={'error':dict(operation=e.operation,reason=e.reason,reference=e.reference)}
            except Exception as e:
                log.error('internal service=%s error=%s',ROLE,type(e).__name__)
                result={'error':dict(operation=ROLE,reason='temporary',reference='internal-error')}
            finally:stream_sink.reset(token)
            await queue.put(result)
        task=asyncio.create_task(execute())
        try:
            while True:
                item=await queue.get()
                yield json.dumps(item,ensure_ascii=False)+'\n'
                if 'result' in item or 'error' in item:break
        finally:
            if not task.done():task.cancel()
            await asyncio.gather(task,return_exceptions=True)
    return StreamingResponse(events(),media_type='application/x-ndjson')

if ROLE=='rag':
    @app.post('/search',dependencies=[Depends(authorize)])
    def search(body:dict):
        from common.retrieval import search_trace
        t=time.perf_counter()
        data=dict(body);data['image']=decode(data.get('image'))
        r=search_trace(**data)
        for k,v in r.get('timings',{}).items():
            record_metric('rag_'+k,'stage',time.perf_counter()-v/1000,'ok',1,'local')
        if r.get('reranked_candidates'):
            record_metric('rag_rerank_policy','search',time.perf_counter()-r['timings']['rerank_ms']/1000,
                          'expanded' if r.get('rerank_expanded') else 'shortlist',1,str(r['reranked_candidates']))
        record_metric('rag_total','search',t,'busy' if r.get('busy') else 'ok',1,'local')
        return r

if ROLE=='llm':
    @app.post('/generate',dependencies=[Depends(authorize)])
    async def generate(body:dict):
        from app.llm import generate
        async def run():return await generate(body['prompt'],decode(body.get('image')))
        return streamed(run,True)
    @app.post('/audio/{operation}',dependencies=[Depends(authorize)])
    async def audio(operation:str,body:dict):
        from app.llm import transcribe,synthesize
        async def run():
            if operation=='transcribe':return await transcribe(decode(body['audio']))
            if operation=='synthesize':return base64.b64encode(await synthesize(body['text'])).decode()
            raise HTTPException(404)
        return streamed(run,False)

if ROLE=='agent':
    @app.post('/agent',dependencies=[Depends(authorize)])
    async def agent(body:dict):
        from app.agent import graph
        async def run():
            state=dict(body['state']);state['image']=decode(state.get('image'))
            t=time.perf_counter();trace=[];result={}
            async for update in graph.astream(state,config=body.get('config') or {}):
                for name,data in (update or {}).items():
                    trace.append({'node':name,'elapsed_ms':round((time.perf_counter()-t)*1000,1)})
                    if isinstance(data,dict):result.update(data)
            record_metric('agent_total','graph',t,result.get('generation_outcome','ok'),1,'langgraph')
            return {'answer':result.get('answer',''),'timings':result.get('timings',{}),'docs':result.get('docs',[]),'trace':trace,'generation_outcome':result.get('generation_outcome','not_needed')}
        return streamed(run,body.get('preview',False))
