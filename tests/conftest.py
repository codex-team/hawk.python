import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hawk_python_sdk import Hawk

TOKEN = "eyJpbnRlZ3JhdGlvbklkIjoiZGRjZmY4OTItODMzMy00YjVlLWIyYWQtZWM1MDQ5MDVjMjFlIiwic2VjcmV0IjoiZmJjYzIwMTEtMTY5My00NDIyLThiNDItZDRlMzdlYmI4NWIwIn0="


class Collector:
    def __init__(self, url):
        self.settings = {'token': TOKEN, 'collector_endpoint': url}
        self.delay = 0
        self.bodies = []

    @property
    def payloads(self):
        assert Hawk.flush()
        return [json.loads(body)['payload'] for body in self.bodies]


@pytest.fixture
def collector():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers['Content-Length']))
            time.sleep(server.collector.delay)
            server.collector.bodies.append(body)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.collector = Collector(f'http://127.0.0.1:{server.server_port}')
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()

    yield server.collector

    Hawk.flush()
    server.shutdown()
    server.server_close()
