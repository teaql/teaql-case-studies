"""Owned loopback registry fixture; real HTTP I/O, synthetic public data only."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from school_app import require


@contextmanager
def registry_server(fixture, state):
    calls = []; lock = threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def handle_request(self):
            size = int(self.headers.get('Content-Length', '0'))
            require(0 <= size <= 4096, 'Bound the owned registry fixture input')
            body = self.rfile.read(size) if size else b''
            with lock: calls.append({'method': self.command, 'path': self.path,
                'body': json.loads(body) if body else None})
            if self.path == '/failure':
                status, payload = 503, {'status':'synthetic-unavailable'}
            elif self.command == 'GET' and self.path == '/school':
                status, payload = 200, {'name':fixture['name'],
                    'student_capacity':fixture['student_capacity'], 'status':'registered'}
            elif self.command == 'POST' and self.path == '/registration-checks':
                status, payload = 201, {'status':'accepted'}
            else: status, payload = 404, {'status':'not-found'}
            encoded = json.dumps(payload, separators=(',',':')).encode()
            self.send_response(status); self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(encoded))); self.end_headers(); self.wfile.write(encoded)

        do_GET = handle_request
        do_POST = handle_request
    server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread = threading.Thread(target=lambda:server.serve_forever(poll_interval=.05),
        name='case002-owned-registry')
    state.update(calls=calls, owned_server_closed=False)
    try:
        thread.start()
        yield 'http://127.0.0.1:'+str(server.server_address[1]), calls
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=5)
        require(not thread.is_alive(), 'Join the exact owned loopback fixture thread')
        state['owned_server_closed'] = True
