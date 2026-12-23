"""Private service transport. Never forwards browser credentials or logs payloads."""
import os, json, base64, time, logging
import httpx

log=logging.getLogger(__name__)
def headers():
    token=os.environ.get('INTERNAL_TOKEN','')
    if not token:raise RuntimeError('Internal service token missing')
    return {'X-Internal-Token':token}

def encode(data):
    return {k:base64.b64encode(v).decode('ascii') if isinstance(v,bytes) else v for k,v in data.items()}

def rag_search(question,image=None,limit=None,plant='',asset_id='',principal=None):
    url=os.getenv('RAG_SERVICE_URL')
    if not url:
        from common.retrieval import search_trace
        return search_trace(question,image=image,limit=limit,plant=plant,asset_id=asset_id,principal=principal)
    start=time.perf_counter()
    try:
        with httpx.Client(timeout=httpx.Timeout(88,connect=3),trust_env=False) as c:
            r=c.post(url+'/search',headers=headers(),json=encode(dict(question=question,image=image,limit=limit,plant=plant,asset_id=asset_id,principal=principal)))
            r.raise_for_status()
            return r.json()
    except (httpx.HTTPError,ValueError) as e:
        log.warning('rag_rpc error=%s',type(e).__name__)
        return {'results':[],'busy':True,'warnings':['Service de recherche indisponible.'],'timings':{},'elapsed_ms':round((time.perf_counter()-start)*1000),'candidates':0,'mode':'unavailable','query':question}

async def stream_rpc(url,path,data,preview=None,on_event=None,timeout=175):
    from app.llm import ModelUnavailable
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout,connect=3),trust_env=False) as c:
            async with c.stream('POST',url+path,headers=headers(),json=encode(data)) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    event=json.loads(line)
                    if 'preview' in event and preview:await preview(event['preview'])
                    if on_event:await on_event(event)
                    if 'error' in event:
                        e=event['error'];raise ModelUnavailable(e['operation'],e['reason'],e['reference'])
                    if 'result' in event:return event['result']
    except (httpx.HTTPError,ValueError) as e:
        log.warning('service_rpc path=%s error=%s',path,type(e).__name__)
        raise ModelUnavailable('service','temporary','rpc-unavailable') from None
    raise ModelUnavailable('service','response','rpc-incomplete')

async def agent_run(state,config=None,preview=None):
    url=os.getenv('AGENT_SERVICE_URL')
    if not url:
        from app.agent import graph
        t=time.perf_counter(); trace=[]; result={}
        async for update in graph.astream(state,config=config):
            for name,data in (update or {}).items():
                trace.append({'node':name,'elapsed_ms':round((time.perf_counter()-t)*1000,1)})
                if isinstance(data,dict):result.update(data)
        result['trace']=trace
        return result
    from app.llm import ModelUnavailable
    try:
        return await stream_rpc(url,'/agent',dict(state=encode(state),config=config or {},preview=bool(preview)),preview)
    except ModelUnavailable as error:
        return {'answer':'Service agent indisponible. '+error.user_message,'timings':{},'docs':[],'trace':[]}
