from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from hotset_engine import BudgetExceededError, build_engine, execute_application_request, load_prepared_dataset


def _json_bytes(payload: dict[str, object]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def build_server(*, host: str, port: int, mode: str, tier: str, internal_budget_bytes: int | None) -> ThreadingHTTPServer:
    prepared = load_prepared_dataset(tier)
    engine = build_engine(mode, prepared, internal_budget_bytes)
    request_lock = threading.Lock()

    class HotsetRequestHandler(BaseHTTPRequestHandler):
        server_version = "RAMLabHotsetService/1.0"

        def log_message(self, _format: str, *_args) -> None:
            return

        def _send_json(self, status: int, payload: dict[str, object]) -> None:
            encoded = _json_bytes(payload)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            with request_lock:
                try:
                    status, payload, _payload_hash = execute_application_request(
                        engine,
                        method="GET",
                        path=parsed.path,
                        body=None,
                    )
                except BudgetExceededError as error:
                    self._send_json(
                        503,
                        {"error": "BUDGET_EXCEEDED", "request_index": error.request_index},
                    )
                    return
            self._send_json(status, payload)

        def do_POST(self) -> None:
            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length) if content_length else b"{}"
            try:
                body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except json.JSONDecodeError:
                self._send_json(400, {"error": "INVALID_JSON"})
                return
            parsed = urlparse(self.path)
            with request_lock:
                try:
                    status, payload, _payload_hash = execute_application_request(
                        engine,
                        method="POST",
                        path=parsed.path,
                        body=body,
                    )
                except BudgetExceededError as error:
                    self._send_json(
                        503,
                        {"error": "BUDGET_EXCEEDED", "request_index": error.request_index},
                    )
                    return
            self._send_json(status, payload)

    server = ThreadingHTTPServer((host, port), HotsetRequestHandler)
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the RAMLab hotset service.")
    parser.add_argument("--mode", choices=("truth", "raw", "ramlab"), required=True)
    parser.add_argument("--tier", choices=("mini", "benchmark"), required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8775)
    parser.add_argument("--internal-budget-bytes", type=int, default=0)
    args = parser.parse_args()

    budget = None if args.mode == "truth" else int(args.internal_budget_bytes)
    server = build_server(
        host=args.host,
        port=args.port,
        mode=args.mode,
        tier=args.tier,
        internal_budget_bytes=budget,
    )
    print(
        json.dumps(
            {
                "mode": args.mode,
                "tier": args.tier,
                "host": args.host,
                "port": args.port,
                "internal_budget_bytes": budget,
            }
        ),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
