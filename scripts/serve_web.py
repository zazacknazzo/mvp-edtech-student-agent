"""Guarded synthetic-only loopback startup. No external backend/provider options."""
import argparse
import uvicorn
from student_agent.web import create_app


def main():
    parser = argparse.ArgumentParser(description='Synthetic local Student Agent HTTP')
    parser.add_argument('--host', choices=['127.0.0.1', '::1'], default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--origin', help='Exact external literal loopback HTTP origin (local proxy); defaults to bind address')
    parser.add_argument('--development', action='store_true', required=True)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('port must be 1..65535')
    host = f'[{args.host}]' if args.host == '::1' else args.host
    try:
        app = create_app(origin=args.origin or f'http://{host}:{args.port}', development=args.development)
    except ValueError:
        parser.error('origin must be an exact literal loopback HTTP origin')
    uvicorn.run(app, host=args.host, port=args.port, workers=1, access_log=False,
        proxy_headers=False, log_level='warning', timeout_keep_alive=5,
        limit_max_requests=10000)


if __name__ == '__main__':
    main()
