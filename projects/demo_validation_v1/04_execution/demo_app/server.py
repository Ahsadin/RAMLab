from __future__ import annotations

import json
import mimetypes
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse


CURRENT_DIR = Path(__file__).resolve().parent
STATIC_DIR = CURRENT_DIR / "static"


def _find_repo_root(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if (candidate / "AGENTS.md").exists() and (candidate / "Makefile").exists():
            return candidate
    raise RuntimeError("Could not locate RAMLab repo root from demo server path")


ROOT_DIR = _find_repo_root(CURRENT_DIR)

if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from data_reader import READER
from replay_engine import write_frozen_artifacts
from run_manager import RUN_MANAGER


if not (ROOT_DIR / "results/demo_validation_v1/frozen/manifest.json").exists():
    write_frozen_artifacts()


class DemoRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path in {"", "/"}:
            self._serve_static("index.html")
            return
        if parsed.path == "/favicon.ico":
            self._send_bytes(b"", "image/x-icon", status=HTTPStatus.NO_CONTENT)
            return
        if parsed.path.startswith("/static/"):
            self._serve_static(parsed.path.removeprefix("/static/"))
            return
        if parsed.path == "/api/config":
            self._send_json(READER.get_demo_config())
            return
        if parsed.path == "/api/workload":
            workload_id = parse_qs(parsed.query).get("workload_id", [""])[0]
            if not workload_id:
                self._send_error_json(HTTPStatus.BAD_REQUEST, "workload_id is required")
                return
            self._send_json(READER.get_frozen_artifact(workload_id))
            return
        if parsed.path == "/api/runtime/latest":
            workload_id = parse_qs(parsed.query).get("workload_id", [""])[0]
            if not workload_id:
                self._send_error_json(HTTPStatus.BAD_REQUEST, "workload_id is required")
                return
            artifact = RUN_MANAGER.latest_runtime_artifact(workload_id)
            if artifact is None:
                self._send_json({"exists": False, "artifact": None})
                return
            self._send_json({"exists": True, "artifact": artifact})
            return
        if parsed.path == "/api/run-status":
            workload_id = parse_qs(parsed.query).get("workload_id", [""])[0] or None
            self._send_json(RUN_MANAGER.get_status(workload_id))
            return
        if parsed.path == "/api/file":
            self._serve_allowlisted_file(parse_qs(parsed.query))
            return
        self._send_error_json(HTTPStatus.NOT_FOUND, "Route not found")

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/rerun":
            workload_id = parse_qs(parsed.query).get("workload_id", [""])[0]
            if not workload_id:
                self._send_error_json(HTTPStatus.BAD_REQUEST, "workload_id is required")
                return
            result = RUN_MANAGER.start_rerun(workload_id)
            status = HTTPStatus.ACCEPTED if result["accepted"] else HTTPStatus.CONFLICT
            self._send_json(result, status=status)
            return
        self._send_error_json(HTTPStatus.NOT_FOUND, "Route not found")

    def _serve_static(self, relative_path: str) -> None:
        target = (STATIC_DIR / relative_path).resolve()
        if STATIC_DIR.resolve() not in target.parents and target != STATIC_DIR.resolve():
            self._send_error_json(HTTPStatus.FORBIDDEN, "Static path is not allowed")
            return
        if not target.exists() or not target.is_file():
            self._send_error_json(HTTPStatus.NOT_FOUND, "Static file not found")
            return
        content_type, _ = mimetypes.guess_type(str(target))
        self._send_bytes(target.read_bytes(), content_type or "text/plain; charset=utf-8")

    def _serve_allowlisted_file(self, query: dict[str, list[str]]) -> None:
        rel_path = unquote(query.get("path", [""])[0])
        try:
            resolved, data = READER.read_allowed_file(rel_path)
        except PermissionError as exc:
            self._send_error_json(HTTPStatus.FORBIDDEN, str(exc))
            return
        except FileNotFoundError:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Proof file not found")
            return
        content_type, _ = mimetypes.guess_type(str(resolved))
        if resolved.suffix == ".json":
            content_type = "application/json; charset=utf-8"
        elif resolved.suffix in {".md", ".txt", ".csv", ".log", ".py"}:
            content_type = "text/plain; charset=utf-8"
        self._send_bytes(data, content_type or "application/octet-stream")

    def _send_json(self, payload: object, status: int = HTTPStatus.OK) -> None:
        data = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        self._send_bytes(data, "application/json; charset=utf-8", status)

    def _send_bytes(self, data: bytes, content_type: str, status: int = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json({"error": message}, status=status)


def main() -> None:
    host = "127.0.0.1"
    port = 8765
    server = ThreadingHTTPServer((host, port), DemoRequestHandler)
    print(f"RAMLab honest demo running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping demo server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
