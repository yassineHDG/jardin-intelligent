import time

import jwt
import pytest
from fastapi.testclient import TestClient

from admin.api import app
from admin.auth import decode_session, session_signing_key

PASSWORD = 'password-jwt-test'
USER_PASSWORD = 'password-user-jwt-test'


@pytest.fixture
def sessions():
    with TestClient(app) as admin, TestClient(app) as user:
        registered = admin.post('/api/auth/setup', json={'password': PASSWORD})
        assert registered.status_code == 200
        assert 'httponly' in registered.headers['set-cookie'].lower()
        assert 'samesite=strict' in registered.headers['set-cookie'].lower()
        admin.headers['X-CSRF-Token'] = registered.json()['csrf']
        account = admin.post('/api/security/accounts', json={
            'username': 'jardinier', 'password': USER_PASSWORD, 'role': 'user',
        })
        assert account.status_code == 200, account.text
        logged = user.post('/api/auth/login', json={'username': 'jardinier', 'password': USER_PASSWORD})
        assert logged.status_code == 200, logged.text
        assert logged.json()['principal']['role'] == 'user'
        user.headers['X-CSRF-Token'] = logged.json()['csrf']
        yield admin, user, account.json()['id']


def test_user_has_workspace_access_but_cannot_delegate_roles(sessions):
    admin, user, account_id = sessions
    assert user.get('/api/overview').status_code == 200
    assert user.get('/api/diagnostics').status_code == 200
    assert user.get('/api/security/documents').status_code == 200
    assert user.get('/api/security').json()['accounts'] == []
    assert user.get('/api/security').json()['clients'] == []
    assert user.put('/api/settings', json={'values': {'LLM_TIMEOUT_SECONDS': 100}}).status_code == 200
    for key, value in {'MUSE_STANDING_APPROVAL': True, 'MCP_URL': 'https://example.test/mcp',
                       'TELEGRAM_OWNER_ID': '42', 'GEMINI_API_KEY': 'placeholder'}.items():
        assert user.put('/api/settings', json={'values': {key: value}}).status_code == 403
    for method, path in [('POST', '/api/security/accounts'), ('PUT', '/api/security/accounts/'+account_id),
                         ('POST', '/api/security/clients'), ('DELETE', '/api/security/clients/id'),
                         ('POST', '/api/google/credentials'), ('POST', '/api/google/authorize')]:
        assert user.request(method, path).status_code == 403
    assert user.put('/api/settings', headers={'X-CSRF-Token': 'wrong'},
                    json={'values': {'LLM_TIMEOUT_SECONDS': 110}}).status_code == 403
    assert admin.put('/api/security/accounts/'+account_id, json={'role': 'reader'}).status_code == 200
    assert user.get('/api/auth/session').json()['principal']['role'] == 'reader'
    assert user.get('/api/diagnostics').status_code == 403
    assert admin.put('/api/security/accounts/'+account_id, json={'role': 'user', 'active': False}).status_code == 200
    assert admin.put('/api/security/accounts/'+account_id, json={'role': 'user', 'active': True}).status_code == 200
    assert user.get('/api/auth/session').status_code == 401


def test_jwt_validation_and_logout(sessions):
    _, user, account_id = sessions
    token = user.cookies.get('jardin_session')
    claims = decode_session(token)
    assert claims['sub'] == account_id
    for invalid in (
        jwt.encode({**claims, 'sub': 'legacy-admin'}, b'x'*32, algorithm='HS256'),
        jwt.encode({**claims, 'sub': 'legacy-admin'}, session_signing_key(), algorithm='HS256'),
        jwt.encode({**claims, 'exp': int(time.time())-1}, session_signing_key(), algorithm='HS256'),
        jwt.encode({**claims, 'aud': 'other-service'}, session_signing_key(), algorithm='HS256'),
        jwt.encode(claims, key='', algorithm='none'),
    ):
        user.cookies.clear()
        user.cookies.set('jardin_session', invalid)
        assert user.get('/api/auth/session').status_code == 401
    user.cookies.clear()
    user.cookies.set('jardin_session', token)
    assert user.post('/api/auth/logout').status_code == 200
    user.cookies.clear()
    user.cookies.set('jardin_session', token)
    assert user.get('/api/auth/session').status_code == 401
