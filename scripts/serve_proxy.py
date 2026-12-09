"""Synthetic development reverse proxy. No UI, CORS, redirects or retries.

Preserve browser Host/Origin/Cookie; upstream must configure that external origin.
The target is a literal loopback port chosen by the local operator, never by HTTP.
"""
import argparse
import asyncio
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import Response

from student_agent.web import BASE, failure

HOP = {b'connection', b'keep-alive', b'proxy-authenticate', b'proxy-authorization',
       b'te', b'trailer', b'transfer-encoding', b'upgrade'}


def forwarded(headers):
    connection = {part.strip().lower() for key, value in headers
        if key.lower() == b'connection' for part in value.split(b',')}
    return [(key, value) for key, value in headers if key.lower() not in HOP | connection]


def create_proxy(*, port, upstream_port, host='127.0.0.1'):
    if (host not in {'127.0.0.1', '::1'} or not 1 <= port <= 65535
            or not 1 <= upstream_port <= 65535 or port == upstream_port):
        raise ValueError('distinct literal loopback ports required')
    authority = f'[{host}]:{port}' if host == '::1' else f'{host}:{port}'
    client = httpx.AsyncClient(base_url=f'http://127.0.0.1:{upstream_port}',
        trust_env=False, follow_redirects=False, timeout=55)

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            await client.aclose()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.api_route('/{path:path}', methods=['GET', 'POST', 'DELETE', 'OPTIONS', 'PUT', 'PATCH'])
    async def proxy(request: Request, path: str):
        if (request.client.host not in {'127.0.0.1', '::1'}
                or request.headers.getlist('host') != [authority]):
            return failure('HOST_DENIED')
        if not request.url.path.startswith(BASE + '/'):
            return failure('NOT_FOUND')
        if len(request.scope['query_string']) > 4096:
            return failure('PAYLOAD_TOO_LARGE')
        body = bytearray()
        try:
            async with asyncio.timeout(5):
                async for chunk in request.stream():
                    body.extend(chunk)
                    if len(body) > 16384:
                        return failure('PAYLOAD_TOO_LARGE')
        except TimeoutError:
            return failure('TIMEOUT')
        # Fixed upstream authority; preserve only path/query from the incoming URL.
        target = httpx.URL(f'http://127.0.0.1:{upstream_port}').copy_with(
            raw_path=request.scope['raw_path'] + (b'?' + request.scope['query_string']
                if request.scope['query_string'] else b''))
        try:
            # Request, rather than client.build_request/request, prevents merging
            # the connection pool's cookie jar across distinct browser sessions.
            upstream = await client.send(httpx.Request(request.method, target,
                headers=forwarded(request.headers.raw), content=bytes(body)))
        except httpx.TimeoutException:
            return failure('TIMEOUT')
        except httpx.HTTPError:
            return failure('UPSTREAM_FAILURE')
        response = Response(upstream.content, status_code=upstream.status_code)
        response.raw_headers = forwarded(upstream.headers.raw)
        return response
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--development', action='store_true', required=True)
    parser.add_argument('--host', choices=['127.0.0.1', '::1'], default='127.0.0.1')
    parser.add_argument('--port', type=int, default=5173)
    parser.add_argument('--upstream-port', type=int, default=8765)
    args = parser.parse_args()
    try:
        app = create_proxy(port=args.port, upstream_port=args.upstream_port, host=args.host)
    except ValueError as error:
        parser.error(str(error))
    uvicorn.run(app, host=args.host, port=args.port, workers=1, access_log=False,
        proxy_headers=False, log_level='warning', timeout_keep_alive=5)


if __name__ == '__main__':
    main()
