import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from planning.planner import Planner
from settings import SERVER_PORT


class Handler(BaseHTTPRequestHandler):
    planner = None

    def do_POST(self):
        if self.path != "/plan":
            self.send_json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers["Content-Length"])
            student = json.loads(self.rfile.read(length))
            plan = self.planner.plan(student)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as error:
            self.send_json(400, {"error": f"bad student: {repr(error)}"})
            return
        self.send_json(200, plan)

    def send_json(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    Handler.planner = Planner()
    print(f"POST http://0.0.0.0:{SERVER_PORT}/plan", flush=True)
    try:
        server = ThreadingHTTPServer(("0.0.0.0", SERVER_PORT), Handler)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        Handler.planner.close()
