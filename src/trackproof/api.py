"""Threaded HTTP server over the same durable workcell commands."""

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .commands import PATHS, routes
from .ledger.service import open_ledger
from .wire import InputError, decode, missing, render

PAYLOAD_LIMIT = 2_097_152


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        return

    def _send(self, status, body):
        output = (render(body) + "\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(output)))
        self.end_headers()
        self.wfile.write(output)

    def _error(self, error):
        self._send(error.status, {"error": error.code, "message": str(error)})

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/healthz":
            self._send(HTTPStatus.OK, {"status": "ok", "service": "trackproof"})
        elif path == "/routes":
            self._send(HTTPStatus.OK, {"routes": routes()})
        else:
            self._error(missing("route"))

    def _body(self):
        if self.headers.get_content_type() != "application/json":
            raise InputError("request needs content type application/json", "unsupported_media", 415)
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError as exc:
            raise InputError("Content-Length is required", "length_required", 411) from exc
        if length <= 0 or length > PAYLOAD_LIMIT:
            raise InputError("request body size is outside the accepted range", "body_size", 413)
        return decode(self.rfile.read(length))

    def do_POST(self):
        command = PATHS.get(urlsplit(self.path).path)
        if command is None:
            self._error(missing("route"))
            return
        try:
            body = self._body()
            with open_ledger(self.server.database) as store:
                response = command.call(store, body)
        except InputError as error:
            self._error(error)
        else:
            self._send(HTTPStatus.OK, response)


class WorkcellServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, database):
        self.database = database
        with open_ledger(database):
            pass
        super().__init__(address, Handler)


def serve(host, port, database):
    with WorkcellServer((host, port), database) as server:
        server.serve_forever()
