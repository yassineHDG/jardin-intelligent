"""Reglages partages, chiffres en base et relus a chaud par les services."""
import json
import os
import re
import threading
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from cryptography.fernet import Fernet
from sqlalchemy import select
from common.db import Session, State, put, value, audit, engine

# Le schema sert egalement a construire les formulaires Vue.
def f(key, label, group, default='', kind='text', **more):
    return dict(key=key, label=label, group=group, default=default, type=kind, **more)

FIELDS = [
 f('LLM_PROVIDER','Fournisseur du modele','environment','gemini','select',options=['gemini','ollama']),
 f('GEMINI_API_KEY','Cle API Gemini','environment','','secret'),
 f('GEMINI_MODEL','Modele Gemini (photo et transcription)','environment','gemini-3.6-flash'),
 f('GEMINI_TEXT_MODEL','Modele Gemini texte principal','environment','gemini-3.1-flash-lite'),
 f('TEXT_PRIMARY_TIMEOUT_SECONDS','Budget Gemini texte (secondes)','environment',15,'number',min=5,max=30),
 f('TEXT_FIRST_TOKEN_SECONDS','Delai premier fragment Gemini (secondes)','environment',12,'number',min=2,max=25),
 f('TEXT_TOTAL_TIMEOUT_SECONDS','Budget total generation texte (secondes)','environment',30,'number',min=10,max=60),
 f('OLLAMA_FALLBACK_ENABLED','Secours local Ollama pour le texte','environment',True,'toggle'),
 f('GEMINI_TTS_MODEL','Modele vocal Gemini','environment','gemini-3.8-flash-tts'),
 f('LLM_TIMEOUT_SECONDS','Délai total par appel IA (secondes)','environment',75,'number',min=5,max=180),
 f('LLM_RETRIES','Reprises après erreur temporaire','environment',1,'number',min=0,max=2),
 f('THINKING_LEVEL','Raisonnement Gemini 3 (selon modèle)','environment','low','select',options=['auto','low','medium','high']),
 f('STREAM_RESPONSES','Réponse progressive dans Telegram','environment',True,'toggle'),
 f('MUSE_STANDING_APPROVAL','Déléguer les opérations sensibles à Muse sans confirmation par opération','connections',False,'toggle'),
 f('RETENTION_DAYS','Conservation des conversations et journaux (jours)','connections',30,'number',min=1,max=365),
 f('APP_PUBLIC_URL','Adresse privée du jardin (liens des emails)','connections','http://localhost:8088','url'),
 f('REPORTS_AUTOMATIC','Recevoir le rapport automatique','connections',True,'toggle'),
 f('GEMINI_VOICE','Voix Gemini','environment','Kore'),
 f('OLLAMA_URL','Adresse Ollama','environment','http://host.docker.internal:11434','url'),
 f('OLLAMA_MODEL','Modele Ollama','environment','llama3.2:3b'),
 f('RESPONSE_LANGUAGE','Langue de reponse','environment','francais','select',options=['francais','darija marocaine','arabe','english']),
 f('TZ','Fuseau horaire','environment','Africa/Casablanca'),
 f('LATITUDE','Latitude','environment',33.5731,'number',min=-90,max=90,step=0.0001),
 f('LONGITUDE','Longitude','environment',-7.5898,'number',min=-180,max=180,step=0.0001),
 f('SIM_SPEED','Vitesse de simulation','environment',48,'number',min=1,max=288),
 f('SIM_TICK_SECONDS','Intervalle de simulation (s)','environment',5,'number',min=1,max=30),
 f('RAIN_THRESHOLD_MM','Pluie bloquante sur 24 h (mm)','environment',5,'number',min=0.1,max=100,step=0.1),
 f('OBSERVATION_DAYS','Observation minimale (jours simules)','environment',7,'number',min=7,max=365),
 f('ALLOW_IRRIGATION','Autoriser les validations d arrosage simule','environment',False,'toggle'),
 f('QDRANT_URL','Adresse Qdrant','vector','http://qdrant:6333','url'),
 f('QDRANT_API_KEY','Cle API Qdrant (si necessaire)','vector','','secret'),
 f('TEXT_MODEL','Modele embeddings texte','vector','sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'),
 f('IMAGE_MODEL','Modele embeddings image','vector','clip-ViT-B-32'),
 f('CHUNK_SIZE','Taille des passages (caracteres)','vector',1200,'number',min=200,max=6000),
 f('CHUNK_OVERLAP','Chevauchement (caracteres)','vector',200,'number',min=0,max=2000),
 f('EMBED_BATCH_SIZE','Taille des lots embeddings','vector',32,'number',min=1,max=128),
 f('INDEX_IMAGES','Indexer les images verifiees','vector',True,'toggle'),
 f('SEARCH_MODE','Mode de recherche','search','lexical','select',options=['lexical','hybrid','semantic']),
 f('TOP_K','Passages retenus','search',5,'number',min=1,max=20),
 f('SEARCH_CANDIDATES','Candidats avant reranking','search',15,'number',min=5,max=100),
 f('RERANK_CANDIDATES','Candidats initialement reclasses (extension si moins de 2 passages pertinents)','search',10,'number',min=5,max=100),
 f('RRF_K','Constante de fusion RRF','search',60,'number',min=1,max=200),
 f('LEXICAL_WEIGHT','Poids recherche lexicale','search',1.0,'number',min=0,max=5,step=0.1),
 f('VECTOR_WEIGHT','Poids recherche vectorielle','search',1.0,'number',min=0,max=5,step=0.1),
 f('MIN_VECTOR_SCORE','Similarite minimale','search',0.15,'number',min=-1,max=1,step=0.01),
 f('RERANK_ENABLED','Activer le reranker multilingue','search',False,'toggle'),
 f('RERANK_MODEL','Modele du reranker','search','cross-encoder/mmarco-mMiniLMv2-L12-H384-v1'),
 f('MIN_RERANK_SCORE','Score minimal après reranking (non probabiliste)','search',0,'number',min=-20,max=20,step=0.1),
 f('AGENT_STYLE','Style de reponse','agent','pedagogique','select',options=['concis','pedagogique','detaille']),
 f('AGENT_INSTRUCTIONS','Consignes complementaires','agent','','textarea'),
 f('TEMPERATURE','Temperature du modele','agent',0.1,'number',min=0,max=1,step=0.05),
 f('MAX_OUTPUT_TOKENS','Limite de generation (tokens)','agent',1024,'number',min=256,max=8192),
 f('MAX_CONTEXT_CHARS','Budget du contexte (caracteres)','agent',8000,'number',min=1200,max=60000),
 f('HISTORY_TURNS','Tours precedents conserves dans le contexte','agent',3,'number',min=0,max=20),
 f('AGENT_RECURSION_LIMIT','Limite de parcours LangGraph','agent',10,'number',min=4,max=30),
 f('MCP_GARDEN_ENABLED','Activer les outils jardin','connections',True,'toggle'),
 f('MCP_URL','Adresse MCP jardin','connections','http://mcp:8000/mcp','url'),
 f('MCP_GOOGLE_URL','Adresse MCP Google','connections','http://mcp-google:8000/mcp','url'),
 f('MCP_AUTH_TOKEN','Jeton MCP personnalise (facultatif)','connections','','secret'),
 f('MCP_TIMEOUT','Delai MCP (secondes)','connections',40,'number',min=5,max=120),
 f('TELEGRAM_ENABLED','Activer le bot Telegram','connections',True,'toggle'),
 f('TELEGRAM_BOT_TOKEN','Token du bot Telegram','connections','','secret'),
 f('TELEGRAM_OWNER_ID','Votre identifiant Telegram personnel (pas celui du bot)','connections','0'),
 f('ENABLE_TTS','Autoriser les reponses vocales','connections',True,'toggle'),
 f('GOOGLE_ENABLED','Activer Google Agenda et Gmail','connections',False,'toggle'),
 f('GOOGLE_SENDER','Adresse Gmail autorisee','connections','elhodiguyyassine@gmail.com'),
 f('REPORT_RECIPIENT','Destinataire du rapport','connections','elhodiguyyassine@gmail.com'),
 f('GOOGLE_CALENDAR_ID','Identifiant de l agenda','connections','primary'),
 f('REPORT_WEEKDAY','Jour du rapport (0=lundi, 6=dimanche)','connections',6,'number',min=0,max=6),
 f('REPORT_HOUR','Heure locale du rapport','connections',20,'number',min=0,max=23),
 f('ALERT_INTERVAL_HOURS','Intervalle des propositions (heures)','connections',24,'number',min=1,max=168),
]
SPEC = {x['key']: x for x in FIELDS}
SECRETS = {x['key'] for x in FIELDS if x['type']=='secret'}
_cache = {'until': 0, 'data': {}}
_lock = threading.RLock()


def cipher():
    key = os.getenv('SETTINGS_KEY', '')
    if not key:
        raise ValueError('SETTINGS_KEY absente : executer scripts/configure.py')
    return Fernet(key.encode())

def encrypt(data):
    return cipher().encrypt(json.dumps(data, ensure_ascii=False).encode()).decode()

def decrypt(data):
    return json.loads(cipher().decrypt(data.encode()))

def invalidate():
    with _lock:
        _cache['until'] = 0

def overrides():
    with _lock:
        if time.monotonic() < _cache['until']:
            return dict(_cache['data'])
        with Session() as s:
            blob = value(s, 'runtime_settings')
        data = decrypt(blob) if blob else {}
        _cache.update(until=time.monotonic()+2, data=data)
        return dict(data)

def get(key, default=None):
    data = overrides()
    if key == 'ENABLE_VECTOR' and 'SEARCH_MODE' in data:
        return 'true' if data['SEARCH_MODE'] != 'lexical' else 'false'
    if key == 'SEARCH_MODE' and key not in data:
        return os.getenv(key, 'hybrid' if os.getenv('ENABLE_VECTOR','false').lower()=='true' else 'lexical')
    val = data.get(key, os.getenv(key, default if default is not None else SPEC.get(key,{}).get('default','')))
    if isinstance(val, bool):
        return 'true' if val else 'false'
    return str(val) if val is not None else ''

def typed(key):
    spec = SPEC[key]
    val = get(key, spec['default'])
    if spec['type']=='toggle':
        return val.lower()=='true'
    if spec['type']=='number':
        n = float(val)
        return int(n) if n.is_integer() else n
    return val

# Changing connection identities or endpoints can delegate rights or forward
# existing credentials to another service.
IDENTITY_SETTINGS = SECRETS | {f['key'] for f in FIELDS if f['type'] == 'url'} | {
    'MUSE_STANDING_APPROVAL', 'TELEGRAM_OWNER_ID',
}


def public_settings(*, include_identity=True):
    fields = FIELDS if include_identity else [f for f in FIELDS if f['key'] not in IDENTITY_SETTINGS]
    return {'fields': fields, 'values': {f['key']: typed(f['key']) for f in fields if f['key'] not in SECRETS},
            'secrets': {k: bool(get(k)) for k in SECRETS} if include_identity else {}}

def validate(updates):
    from math import isfinite
    clean = {}
    for key, val in updates.items():
        if key not in SPEC:
            raise ValueError('Reglage inconnu : '+key)
        spec = SPEC[key]
        if spec['type']=='toggle':
            if not isinstance(val,bool):
                raise ValueError(spec['label']+' : valeur booleenne requise')
        elif spec['type']=='number':
            if isinstance(val,bool) or not isinstance(val,(float,int)) or not isfinite(val):
                raise ValueError(spec['label']+' : nombre requis')
            if not spec['min']<=val<=spec['max']:
                raise ValueError(spec['label']+' : valeur hors limites')
            if 'step' not in spec and val != int(val):
                raise ValueError(spec['label']+' : entier requis')
        else:
            if not isinstance(val,str) or len(val)>12000:
                raise ValueError(spec['label']+' : texte invalide')
            val = val.strip()
            if spec['type']=='select' and val not in spec['options']:
                raise ValueError(spec['label']+' : option invalide')
            if spec['type']=='url':
                u = urlsplit(val)
                if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.query or u.fragment:
                    raise ValueError(spec['label']+' : URL HTTP(S) sans identifiants requise')
            if key.endswith('_MODEL') and (not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,180}', val) or '..' in val or val.startswith('/')):
                raise ValueError(spec['label']+' : nom de modele invalide')
        if key=='TZ':
            try: ZoneInfo(val)
            except Exception: raise ValueError('Fuseau horaire inconnu')
        if key=='MCP_AUTH_TOKEN' and val and len(val)<32:
            raise ValueError('Le jeton MCP doit contenir au moins 32 caracteres')
        if key=='TELEGRAM_OWNER_ID' and not re.fullmatch(r'[0-9]{1,20}',val):
            raise ValueError('Identifiant Telegram numerique requis')
        if key in ('GOOGLE_SENDER','REPORT_RECIPIENT') and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',val):
            raise ValueError('Adresse email invalide')
        clean[key] = val
    combined = {k:typed(k) for k in ('CHUNK_SIZE','CHUNK_OVERLAP','TOP_K','SEARCH_CANDIDATES','LEXICAL_WEIGHT','VECTOR_WEIGHT')}
    combined.update(clean)
    if combined['CHUNK_OVERLAP']>=combined['CHUNK_SIZE']:
        raise ValueError('Le chevauchement doit etre inferieur a la taille des passages')
    if combined['TOP_K']>combined['SEARCH_CANDIDATES']:
        raise ValueError('Le nombre de candidats doit etre au moins egal a Top K')
    if combined['LEXICAL_WEIGHT']==combined['VECTOR_WEIGHT']==0:
        raise ValueError('Au moins un poids de recherche doit etre positif')
    return clean

def save(updates):
    clean = validate(updates)
    from sqlalchemy import text
    with Session.begin() as s:
        if engine.dialect.name=='postgresql':
            s.execute(text('SELECT pg_advisory_xact_lock(727115)'))
        blob = value(s, 'runtime_settings', lock=True)
        current = decrypt(blob) if blob else {}
        current.update(clean)
        put(s, 'runtime_settings', encrypt(current))
        if clean.get('REPORTS_AUTOMATIC') is True:put(s,'reports_unsubscribed',False)
        if clean.get('REPORTS_AUTOMATIC') is False:
            from common.unsubscribe import stop_automatic_reports
            stop_automatic_reports(s)
        audit(s, 'reglages_admin', {'champs': list(clean)}, 'admin')
    invalidate()
    return public_settings()
