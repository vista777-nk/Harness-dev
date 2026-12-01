#!/usr/bin/env bash
# Headless acceptance for a built Linux executable.
#
#     bash packaging/linux/verify.sh [path-to-Harness]
#
# Uses a temporary home and port, never prints the bootstrap token, and stops
# the backend with --stop. A visible browser/desktop check is still required
# on the native Ubuntu desktop.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BIN="${1:-$ROOT/dist/Harness}"
HOME_DIR="$(mktemp -d "${TMPDIR:-/tmp}/harness-verify.XXXXXX")"
LAUNCH_LOG="$HOME_DIR/launcher.log"

cleanup() {
    "$BIN" --stop --home "$HOME_DIR" >/dev/null 2>&1 || true
    rm -rf "$HOME_DIR"
}
trap cleanup EXIT

if [ ! -x "$BIN" ]; then
    echo "executable not found: $BIN" >&2
    exit 1
fi

if ! "$BIN" --no-browser --home "$HOME_DIR" --port 0 >"$LAUNCH_LOG" 2>&1; then
    echo "launcher failed; output follows:" >&2
    cat "$LAUNCH_LOG" >&2
    exit 1
fi

python3 - "$HOME_DIR" <<'PY'
import http.client
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

home = Path(sys.argv[1])
runtime_path = home / "runtime.json"
deadline = time.monotonic() + 20
while not runtime_path.is_file():
    if time.monotonic() >= deadline:
        raise SystemExit(f"runtime.json did not appear: {runtime_path}")
    time.sleep(0.1)

runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
port = runtime["port"]
token = runtime["token"]


def request(method: str, path: str) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path)
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        conn.close()


def header(headers: dict[str, str], name: str) -> str:
    for key, value in headers.items():
        if key.lower() == name.lower():
            return value
    return ""


status, _, body = request("GET", "/api/health")
health = json.loads(body)
assert status == 200, status
assert health["status"] == "ok"
assert health["pid"] == runtime["pid"]
assert health["port"] == port

status, _, body = request("GET", "/")
assert status == 200, status
html = body.decode("utf-8")
script = re.search(r'<script[^>]*\bsrc="(/assets/[^"]+\.js)"', html)
styles = re.search(r'<link[^>]*\bhref="(/assets/[^"]+\.css)"', html)
assert script is not None, "index.html references no hashed JS bundle"
assert styles is not None, "index.html references no hashed stylesheet"

js_status, js_headers, _ = request("GET", script.group(1))
css_status, css_headers, _ = request("GET", styles.group(1))
assert js_status == 200, js_status
assert css_status == 200, css_status
assert header(js_headers, "Content-Type").split(";")[0] == "text/javascript"
assert header(css_headers, "Content-Type").split(";")[0] == "text/css"

status, _, _ = request("GET", "/api/runs")
assert status == 401, status

status, headers, _ = request("GET", f"/bootstrap?token={quote(token)}")
assert status == 303, status
assert "harness_session=" in header(headers, "Set-Cookie")

(home / "port.txt").write_text(str(port), encoding="utf-8")
print(f"health=200 root=200 js=200 css=200 runs=401 bootstrap=303 port={port}")
PY

PORT="$(cat "$HOME_DIR/port.txt")"

if ! "$BIN" --stop --home "$HOME_DIR"; then
    echo "--stop failed" >&2
    exit 1
fi
if [ -e "$HOME_DIR/runtime.json" ]; then
    echo "runtime.json still exists after --stop" >&2
    exit 1
fi

python3 - "$PORT" <<'PY'
import socket
import sys
import time

port = int(sys.argv[1])
deadline = time.monotonic() + 10
while True:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass
    except OSError:
        print(f"port={port} released")
        break
    if time.monotonic() >= deadline:
        raise SystemExit(f"port {port} still accepts connections after --stop")
    time.sleep(0.1)
PY

if grep -Eiq "traceback|unhandled error| 500 " "$HOME_DIR/logs/backend.log" 2>/dev/null; then
    echo "backend.log contains an error; inspect $HOME_DIR before cleanup" >&2
    exit 1
fi

echo "Linux executable acceptance passed."
