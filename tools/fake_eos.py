"""A fake EOS for trying "Send the plan to: EOS directly" in dev: one car device, GET it, PUT one key.

    py tools/fake_eos.py [port]          (default 8599; dev Home Assistant reaches it at http://host.docker.internal:8599)

Every request is printed. Only the endpoints the planner uses exist. Nothing is stored.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys
import time

CAR_ID = "my_car"
CAR = {
    "device_id": CAR_ID,
    "min_soc_percentage": 50,
    "max_soc_percentage": 80,
    "min_soc_deadline_datetime": None,
    "charge_start_datetime": None,
}
BASE = "/v1/config/devices/electric_vehicles"
STARTED = time.strftime("%Y-%m-%dT%H:%M:%S%z")


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == BASE:
            self._send(200, {CAR_ID: CAR})
        elif self.path == f"{BASE}/{CAR_ID}":
            self._send(200, CAR)
        elif self.path == "/v1/health":
            self._send(200, {"status": "alive", "started_at": STARTED})
        else:
            self._send(404, {"detail": "not found"})

    def do_PUT(self) -> None:  # noqa: N802
        prefix = f"{BASE}/{CAR_ID}/"
        key = self.path[len(prefix):] if self.path.startswith(prefix) else ""
        if key not in CAR or key == "device_id":
            self._send(404, {"detail": "not found"})
            return
        value = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"null")
        new = {**CAR, key: value}
        if new["min_soc_percentage"] > new["max_soc_percentage"]:  # as EOS 0.4.0 to 0.5.2
            self._send(400, {"detail": "min_soc_percentage must be <= max_soc_percentage"})
            return
        CAR[key] = value
        print(f"{time.strftime('%H:%M:%S')} SET {key} = {value!r}", flush=True)
        self._send(200, {"devices": {"electric_vehicles": {CAR_ID: CAR}}})

    def log_message(self, format: str, *args: object) -> None:  # only the changes, see do_PUT
        if self.command != "PUT":
            print(f"{time.strftime('%H:%M:%S')} {self.command} {self.path}", flush=True)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8599
    print(f"fake EOS on port {port}, car {CAR_ID!r}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
