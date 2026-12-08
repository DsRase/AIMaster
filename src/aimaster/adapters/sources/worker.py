"""Optional network-isolated reference worker. Route all HTTP requests to DnD.su."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from aimaster.adapters.sources.dndsu import fetch
from aimaster.domain.errors import AIMasterError


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            url = urlsplit(self.path)
            args = parse_qs(url.query, strict_parsing=True)
            if url.path != '/resolve' or set(args) not in ({'version', 'query', 'kind'}, {'version', 'query', 'kind', 'accept_older'}) or any(len(v) != 1 for v in args.values()):
                raise AIMasterError('invalid_input', 'Invalid reference request')
            result = fetch(args['version'][0], args['query'][0], args['kind'][0], args.get('accept_older') == ['1'])
            status = 200
        except (AIMasterError, ValueError) as exc:
            status = 400
            result = {'error': getattr(exc, 'code', 'invalid_input'), 'message': str(exc)}
        data = json.dumps(result, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    HTTPServer(('0.0.0.0', 8765), Handler).serve_forever()
