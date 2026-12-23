"""Bounded provider routing for interactive text only."""
import asyncio
import json
import re
import time
import uuid

import httpx
from google.genai import types
from app import llm


async def collect(iterator, first_deadline, model, *, preview=True):
    """Enforce time to first visible text even if the provider emits empty events."""
    start=time.monotonic()
    parts=[]
    sink=llm.stream_sink.get() if preview and llm.setting('STREAM_RESPONSES','true')=='true' else None
    async def first():
        async for part in iterator:
            if part:
                return part
        raise llm.ModelUnavailable('texte','response','empty-stream')
    async with asyncio.timeout(first_deadline):
        part=await first()
    llm.record_metric('llm_first_token','stream',start,'ok',1,model)
    parts.append(part)
    if sink:
        await sink(part)
    async for part in iterator:
        if part:
            parts.append(part)
            if sink:
                await sink(''.join(parts))
    result=''.join(parts).strip()
    if not result:
        raise llm.ModelUnavailable('texte','response','empty-stream')
    return result


async def gemini_text(prompt, model, budget, first):
    async def chunks():
        # Called inside the first-token deadline, including connection setup.
        c=llm.client()
        try:
            stream=await c.aio.models.generate_content_stream(
                model=model,contents=prompt,config=types.GenerateContentConfig(
                    **llm.generation_options(model),
                    max_output_tokens=min(768,int(llm.setting('MAX_OUTPUT_TOKENS',1024))),
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
            async for chunk in stream:
                if chunk.text:
                    yield chunk.text
        finally:
            await c.aio.aclose()
    async def request():
        iterator=chunks()
        try:
            return await collect(iterator,min(first,budget),model)
        finally:
            await iterator.aclose()
    return await llm.bounded('texte',model,request,budget_override=budget,retries_override=0)


async def ollama_text(prompt, model, budget):
    async def chunks():
        async with httpx.AsyncClient(timeout=httpx.Timeout(budget,connect=2),trust_env=False) as c:
            async with c.stream('POST',llm.setting('OLLAMA_URL','http://host.docker.internal:11434').rstrip('/')+'/api/generate',
                json={'model':model,'prompt':prompt,'stream':True,'keep_alive':'10m',
                      'options':{'num_predict':min(384,int(llm.setting('MAX_OUTPUT_TOKENS',1024))),
                                 'temperature':0.1}}) as r:
                r.raise_for_status()
                done=False
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    event=json.loads(line)
                    if event.get('error'):
                        raise RuntimeError('Ollama generation failed')
                    if event.get('response'):
                        yield event['response']
                    if event.get('done'):
                        done=True
                        break
                if not done:
                    raise RuntimeError('Ollama stream incomplete')
    async def request():
        iterator=chunks()
        try:
            return await collect(iterator,min(12,budget),model,preview=False)
        finally:
            await iterator.aclose()
    return await llm.bounded('texte',model,request,budget_override=budget,retries_override=0)


def valid_local_citations(prompt, result):
    # A citation index is necessary but not proof of factual entailment.
    if '\nSOURCES :\n' not in prompt:
        return True
    sources=prompt.rsplit('\nSOURCES :\n',1)[1].split('\nQUESTION : ',1)[0]
    available=set(re.findall(r'^\[(\d+)\]',sources,re.M))
    used=set(re.findall(r'\[(\d+)\]',result))
    return bool(available and used and used<=available)


async def route_text(prompt, provider='gemini'):
    start=time.monotonic()
    ref=uuid.uuid4().hex[:10]
    total=max(10,min(60,float(llm.setting('TEXT_TOTAL_TIMEOUT_SECONDS',30))))
    primary=max(5,min(total,float(llm.setting('TEXT_PRIMARY_TIMEOUT_SECONDS',15))))
    first=max(2,min(primary,float(llm.setting('TEXT_FIRST_TOKEN_SECONDS',12))))
    gemini=llm.setting('GEMINI_TEXT_MODEL','gemini-3.1-flash-lite')
    local=llm.setting('OLLAMA_MODEL','llama3.2:3b')
    last=None
    attempts=0
    try:
        async with asyncio.timeout(total):
            if provider=='gemini':
                attempts+=1
                try:
                    result=await gemini_text(prompt,gemini,primary,first)
                    llm.record_metric('llm_route',ref,start,'primary_ok',attempts,gemini)
                    return result
                except llm.ModelUnavailable as error:
                    last=error
            if provider=='ollama' or llm.setting('OLLAMA_FALLBACK_ENABLED','true')=='true':
                remaining=total-(time.monotonic()-start)
                if remaining>=2:
                    attempts+=1
                    try:
                        result=await ollama_text(prompt,local,remaining)
                        if not valid_local_citations(prompt,result):
                            raise llm.ModelUnavailable('texte','response','local-citations-invalid')
                        llm.record_metric('llm_route',ref,start,'local_fallback' if provider=='gemini' else 'primary_ok',attempts,local)
                        return result
                    except llm.ModelUnavailable as error:
                        last=error
    except TimeoutError:
        last=llm.ModelUnavailable('texte','timeout',ref)
    llm.record_metric('llm_route',ref,start,'document_fallback',attempts,gemini if provider=='gemini' else local)
    raise last or llm.ModelUnavailable('texte','temporary',ref)
