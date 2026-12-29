"""Prometheus HTTP metrics; no request data or dynamic URL labels."""
import time
from prometheus_client import Counter, Histogram, make_asgi_app

REQUESTS = Counter('jardin_http_requests_total', 'HTTP requests completed',
                   ['method', 'route', 'status'])
DURATION = Histogram('jardin_http_request_duration_seconds', 'Full HTTP request duration',
                     ['method', 'route'], buckets=(.01,.05,.1,.25,.5,1,2.5,5,10,30,60,120,300))

class MetricsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['path'].rstrip('/') == '/metrics':
            return await self.app(scope, receive, send)
        start = time.monotonic()
        status = 500

        async def instrumented_send(message):
            nonlocal status
            if message['type'] == 'http.response.start':
                status = message['status']
            await send(message)
        try:
            return await self.app(scope, receive, instrumented_send)
        finally:
            route = getattr(scope.get('route'), 'path', 'unmatched')
            method = scope['method']
            if method not in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'):
                method = 'OTHER'
            REQUESTS.labels(method, route, str(status)).inc()
            DURATION.labels(method, route).observe(time.monotonic() - start)

def install_metrics(app):
    app.add_middleware(MetricsMiddleware)
    app.mount('/metrics', make_asgi_app())
