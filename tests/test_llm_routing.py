import asyncio
import pytest
from app import llm, llm_routing as routing

@pytest.fixture
def config(monkeypatch):
    vals={'GEMINI_TEXT_MODEL':'gemini-test','OLLAMA_MODEL':'ollama-test',
          'OLLAMA_FALLBACK_ENABLED':'true'}
    metrics=[]
    monkeypatch.setattr(llm,'setting',lambda k,d=None:vals.get(k,d))
    monkeypatch.setattr(llm,'record_metric',lambda *a:metrics.append(a))
    return vals,metrics

def test_primary_success(monkeypatch,config):
    async def primary(*args):return 'source [1]'
    async def local(*args):pytest.fail('unexpected fallback')
    monkeypatch.setattr(routing,'gemini_text',primary)
    monkeypatch.setattr(routing,'ollama_text',local)
    assert asyncio.run(routing.route_text('question'))=='source [1]'
    assert config[1][-1][3]=='primary_ok'

@pytest.mark.parametrize('reason',['timeout','quota','temporary','response','credentials'])
def test_local_fallback(monkeypatch,config,reason):
    async def primary(*args):raise llm.ModelUnavailable('texte',reason,'test')
    async def local(*args):return 'local [1]'
    monkeypatch.setattr(routing,'gemini_text',primary)
    monkeypatch.setattr(routing,'ollama_text',local)
    assert asyncio.run(routing.route_text('question'))=='local [1]'
    assert config[1][-1][3]=='local_fallback'

def test_both_fail(monkeypatch,config):
    async def fail(*args):raise llm.ModelUnavailable('texte','timeout','test')
    monkeypatch.setattr(routing,'gemini_text',fail)
    monkeypatch.setattr(routing,'ollama_text',fail)
    with pytest.raises(llm.ModelUnavailable):asyncio.run(routing.route_text('question'))
    assert config[1][-1][3]=='document_fallback'

def test_disabled_fallback(monkeypatch,config):
    config[0]['OLLAMA_FALLBACK_ENABLED']='false'
    async def fail(*args):raise llm.ModelUnavailable('texte','quota','test')
    async def local(*args):pytest.fail('disabled fallback')
    monkeypatch.setattr(routing,'gemini_text',fail)
    monkeypatch.setattr(routing,'ollama_text',local)
    with pytest.raises(llm.ModelUnavailable):asyncio.run(routing.route_text('question'))

def test_stream_collect(config):
    async def parts():
        yield ''
        yield 'a'
        yield 'b'
    assert asyncio.run(routing.collect(parts(),1,'test'))=='ab'

def test_first_token_deadline(config):
    async def parts():
        await asyncio.sleep(1)
        yield 'late'
    with pytest.raises(TimeoutError):asyncio.run(routing.collect(parts(),0.02,'test'))

def test_empty_stream(config):
    async def parts():
        yield ''
    with pytest.raises(llm.ModelUnavailable):asyncio.run(routing.collect(parts(),1,'test'))

def test_circuit_breaker(config,monkeypatch):
    monkeypatch.setattr(llm,'_breaker',{})
    called=[]
    async def fail():
        called.append(1)
        raise TimeoutError()
    for i in range(3):
        with pytest.raises(llm.ModelUnavailable):
            asyncio.run(llm.bounded('test','test',fail,budget_override=0.1,retries_override=0))
    assert len(called)==2
    assert config[1][-1][3]=='circuit_open'

@pytest.mark.parametrize('answer', ['No citation','Wrong [9]','Mixed [1] [9]'])
def test_bad_local_citations(monkeypatch,config,answer):
    async def primary(*args):raise llm.ModelUnavailable('texte','quota','test')
    async def local(*args):return answer
    monkeypatch.setattr(routing,'gemini_text',primary)
    monkeypatch.setattr(routing,'ollama_text',local)
    with pytest.raises(llm.ModelUnavailable):
        asyncio.run(routing.route_text('\\nSOURCES :\\n[1] valid\\nQUESTION : question'.replace('\\n','\n')))
    assert config[1][-1][3]=='document_fallback'
