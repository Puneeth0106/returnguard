"""Exercise installed distributions with controlled configuration, never source imports.

Run with `python -I /absolute/path/to/installed_runtime.py` outside the checkout.
No services, real credentials, provider calls or ML downloads are required.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path


def verify_packages(*, backend_only: bool = False) -> None:
    import app

    packages = [app]
    if not backend_only:
        import pipeline
        packages.append(pipeline)
    for package in packages:
        location = Path(package.__file__).resolve()
        assert 'site-packages' in location.parts, f'Source import masks broken wheel: {location}'
        assert location.is_relative_to(Path(sys.prefix).resolve()), location

    # Control only configuration reads. Keep actual routers, middleware, image
    # handling, worker nodes, queue settings and prompt loader intact.
    from app import vault
    secret = {
        'db': {'url_async': 'postgresql+psycopg://probe:probe@127.0.0.1:1/probe',
               'url_sync': 'postgresql+psycopg://probe:probe@127.0.0.1:1/probe'},
        'redis': {'url': 'redis://127.0.0.1:1/0'},
        'qdrant': {'url': 'http://127.0.0.1:1'},
        'minio': {'endpoint': 'http://127.0.0.1:1', 'access_key': 'probe',
                  'secret_key': 'probe', 'bucket': 'probe'},
        'llm': {'bifrost_url': 'http://127.0.0.1:1'},
        'keycloak': {'issuer': 'http://127.0.0.1:1/realms/probe',
                     'jwks_url': 'http://127.0.0.1:1/keys',
                     'internal_url': 'http://127.0.0.1:1'},
        'langfuse': {'host': 'http://127.0.0.1:1', 'public_key': 'probe', 'secret_key': 'probe'},
        'mcp': {'gateway_url': 'http://127.0.0.1:1'},
    }
    vault.read = lambda name: secret[name]
    if not backend_only:
        from pipeline import settings
        settings._read = lambda name: secret[name]

    importlib.import_module('app.main')
    if not backend_only:
        for name in ['pipeline.nodes.agents', 'pipeline.governance', 'pipeline.graph',
                     'pipeline.worker']:
            importlib.import_module(name)
        from pipeline.prompts.registry import read_file
        for name in ('planner', 'intake', 'policy', 'behavior', 'decision', 'critic', 'explanation'):
            body, version = read_file(name)
            assert body and version, f'Missing packaged prompt: {name}'
        from pipeline.worker import WorkerSettings
        assert WorkerSettings.max_tries == 3
        assert any(f.__name__ == 'review_return' for f in WorkerSettings.functions)

    # Real FastAPI lifespan, full router registration and middleware.
    from fastapi.testclient import TestClient

    from app.main import app as api
    with TestClient(api) as client:
        response = client.get('/health')
        assert response.status_code == 200 and response.json() == {'status': 'ok'}
        assert response.headers['x-content-type-options'] == 'nosniff'
        assert response.headers['x-frame-options'] == 'DENY'
        assert response.headers['x-correlation-id']
        assert client.get('/metrics').status_code == 200
        schema = client.get('/openapi.json').json()
        assert '/returns' in schema['paths'] and '/orders' in schema['paths']
        assert client.get('/returns').status_code == 401
    print('Installed backend HTTP/lifespan verified' if backend_only else
          'Installed backend HTTP/lifespan, worker imports and seven prompt files verified')


def serve() -> None:
    verify_packages(backend_only=True)
    import uvicorn
    # Container probe only, using the same explicit controlled configuration.
    uvicorn.run('app.main:app', host='0.0.0.0', port=8000, log_level='warning')


if __name__ == '__main__':
    if sys.argv[1:] == ['serve-backend']:
        serve()
    else:
        verify_packages()
