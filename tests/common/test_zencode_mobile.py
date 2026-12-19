"""Contratos do ZenCode Mobile: proxy, autenticação, PWA e injeção do loader."""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import zencode_mobile as km


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _request(port: int, method: str, path: str, *, headers: dict[str, str] | None = None, body: bytes | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request(method, path, body=body, headers=headers or {})
    resp = conn.getresponse()
    raw = resp.read()
    hdrs = resp.getheaders()
    conn.close()
    return resp.status, hdrs, raw


def _header(headers: list[tuple[str, str]], name: str) -> str:
    for key, value in headers:
        if key.lower() == name.lower():
            return value
    return ""


class _FakeUpstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    expected_password = "upstream-pass"

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def _authorized(self) -> bool:
        expected = "Basic " + base64.b64encode(f"opencode:{self.expected_password}".encode()).decode()
        return (self.headers.get("Authorization") or "") == expected

    def _json(self, code: int, obj: object) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/ws":
            if not self._authorized():
                self._json(401, {"error": "unauthorized"})
                return
            self.connection.sendall(
                b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n"
            )
            self.close_connection = True
            try:
                while True:
                    data = self.connection.recv(4096)
                    if not data:
                        return
                    self.connection.sendall(data)
            except OSError:
                return
        if path == "/":
            if not self._authorized():
                self._json(401, {"error": "unauthorized"})
                return
            html = (
                "<!doctype html><html><head>"
                "<title data-sm>OpenCode</title>"
                "<link rel=\"icon\" type=\"image/x-icon\" href=\"/icons/prod/favicon.ico\" />"
                "<link rel=\"manifest\" href=\"/site.webmanifest\" crossorigin=\"use-credentials\" />"
                "<link rel=\"apple-touch-icon\" sizes=\"180x180\" href=\"/icons/prod/apple-touch-icon.png\" />"
                "</head><body><div id=\"root\"></div></body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'wasm-unsafe-eval' 'sha256-abc'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data: https: blob:; "
                "connect-src * data: blob:; worker-src 'self' blob:; "
                "frame-src 'none'; frame-ancestors 'none'",
            )
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if path == "/api/info":
            if not self._authorized():
                self._json(401, {"error": "unauthorized"})
                return
            self._json(200, {"version": "2.5.1", "pid": 4321, "hostname": "localhost"})
            return
        if path == "/api/echo":
            if not self._authorized():
                self._json(401, {"error": "unauthorized"})
                return
            self._json(
                200,
                {
                    "method": self.command,
                    "path": self.path,
                    "host": self.headers.get("Host"),
                    "origin": self.headers.get("Origin"),
                    "authorization": self.headers.get("Authorization"),
                    "accept_encoding": self.headers.get("Accept-Encoding"),
                    "cookie": self.headers.get("Cookie"),
                    "proxytoken": self.headers.get("X-ZenCode-Mobile-Token"),
                },
            )
            return
        if path == "/api/event":
            if not self._authorized():
                self._json(401, {"error": "unauthorized"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(b"data: one\n\n")
            self.wfile.flush()
            time.sleep(0.15)
            self.wfile.write(b"data: two\n\n")
            self.wfile.flush()
            self.close_connection = True
            return
        if path == "/redirect":
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_address[1]}/after")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/asset.bin":
            raw = b"\x00\x01binary-payload"
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if self.path.split("?", 1)[0] != "/api/echo":
            self._json(404, {"error": "not_found"})
            return
        if not self._authorized():
            self._json(401, {"error": "unauthorized"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8", "replace")
        self._json(
            200,
            {
                "method": self.command,
                "body": body,
                "origin": self.headers.get("Origin"),
                "host": self.headers.get("Host"),
                "authorization": self.headers.get("Authorization"),
            },
        )


@pytest.fixture()
def stack(monkeypatch: pytest.MonkeyPatch):
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), _FakeUpstream)
    upstream.daemon_threads = True
    upstream_port = int(upstream.server_address[1])
    cfg = km.MobileConfig(
        mobile_port=0,
        opencode_port=upstream_port,
        daemon_port=42990,
        opencode_cli="/bin/true",
    )
    proxy = km.create_proxy_server(
        cfg,
        opencode_password=_FakeUpstream.expected_password,
        access="mobile-access-token-1234567890",
        daemon_tok="daemon-token-1234567890",
    )
    up_thread = threading.Thread(target=upstream.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    pr_thread = threading.Thread(target=proxy.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    up_thread.start()
    pr_thread.start()
    try:
        yield {
            "cfg": cfg,
            "upstream_port": upstream_port,
            "proxy_port": int(proxy.server_address[1]),
            "proxy": proxy,
            "access": "mobile-access-token-1234567890",
            "daemon_tok": "daemon-token-1234567890",
        }
    finally:
        proxy.shutdown()
        proxy.server_close()
        upstream.shutdown()
        upstream.server_close()


def test_augment_csp_keeps_hash_and_adds_daemon_origin() -> None:
    csp = "default-src 'self'; script-src 'self' 'sha256-abc'; img-src 'self' data:; connect-src *"
    out = km.augment_csp(csp, "http://127.0.0.1:41990")
    assert "'sha256-abc'" in out
    assert "default-src 'self'" in out
    script = next(d for d in out.split("; ") if d.startswith("script-src"))
    assert "http://127.0.0.1:41990" in script
    assert out.count("http://127.0.0.1:41990") >= 3


def test_augment_csp_allows_same_origin_frames() -> None:
    csp = (
        "default-src 'self'; script-src 'self' 'sha256-abc'; "
        "frame-src 'none'; frame-ancestors 'none'"
    )
    out = km.augment_csp(csp, "http://127.0.0.1:41990")
    parts = {part.split()[0]: part.split()[1:] for part in out.split("; ")}
    assert parts["frame-src"] == ["'self'", "blob:"]
    assert parts["frame-ancestors"] == ["'self'"]
    assert parts["script-src"] == [
        "'self'",
        "'sha256-abc'",
        "'unsafe-eval'",
        "http://127.0.0.1:41990",
    ]


def test_augment_csp_adds_unsafe_eval_when_script_src_is_missing() -> None:
    out = km.augment_csp("default-src 'self'", "http://127.0.0.1:41990")
    parts = {part.split()[0]: part.split()[1:] for part in out.split("; ")}
    assert parts["script-src"] == ["'self'", "'unsafe-eval'", "http://127.0.0.1:41990"]


def test_augment_csp_does_not_duplicate_unsafe_eval() -> None:
    csp = "default-src 'self'; script-src 'self' 'unsafe-eval'"
    out = km.augment_csp(csp, "http://127.0.0.1:41990")
    script = next(d for d in out.split("; ") if d.startswith("script-src"))
    assert script.count("'unsafe-eval'") == 1


def test_inject_mobile_html_rewrites_title_manifest_and_loader() -> None:
    cfg = km.MobileConfig(mobile_port=41991, opencode_port=41989, daemon_port=41990)
    html = (
        "<html><head><title data-sm>OpenCode</title>"
        "<link rel='icon' href='/icons/prod/favicon.ico'>"
        "<link rel=\"manifest\" href=\"/site.webmanifest\">"
        "<link rel='apple-touch-icon' href='/icons/prod/apple-touch-icon.png'>"
        "</head><body></body></html>"
    )
    out = km.inject_mobile_html(html, cfg)
    assert "<title data-sm>ZenCode</title>" in out
    assert "<title data-sm>OpenCode</title>" not in out
    assert "/__zencode/manifest.webmanifest" in out
    assert "/__zencode/favicon.ico" in out
    assert "/__zencode/apple-touch-icon.png" in out
    assert out.count("/__zencode/mobile.js") == 1
    assert out.index("/__zencode/mobile.js") < out.index("</head>")
    again = km.inject_mobile_html(out, cfg)
    assert again.count("/__zencode/mobile.js") == 1


def test_loader_js_substitutes_daemon_origin_and_token() -> None:
    cfg = km.MobileConfig(mobile_port=41991, opencode_port=41989, daemon_port=42190)
    out = km.build_loader_js(cfg, "tok-abc")
    assert "base=__ZENCODE_BASE__" not in out
    assert "tok=__ZENCODE_TOKEN__" not in out
    assert 'var base="http://127.0.0.1:42190",tok="tok-abc";' in out
    assert "window.__ZENCODE_TOKEN__=tok;" in out


def test_secrets_are_persisted_with_restricted_permissions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(km, "ZENCODE_DIR", tmp_path)
    monkeypatch.delenv("ZENCODE_MOBILE_OPENCODE_PASSWORD", raising=False)
    monkeypatch.delenv("ZENCODE_MOBILE_ACCESS_TOKEN", raising=False)
    pw = km.opencode_password()
    tok = km.access_token()
    assert len(pw) >= 24 and len(tok) >= 24 and pw != tok
    assert km.opencode_password() == pw
    assert km.access_token() == tok
    assert (km.opencode_password_file().stat().st_mode & 0o777) == 0o600
    assert (km.access_token_file().stat().st_mode & 0o777) == 0o600
    cfg = km.MobileConfig(mobile_port=41991, opencode_port=41989, daemon_port=41990)
    assert tok in km.login_url(cfg)


def test_proxy_requires_mobile_auth_and_login_sets_cookie(stack: dict) -> None:
    port = stack["proxy_port"]
    status, headers, body = _request(port, "GET", "/")
    assert status == 401
    status, _, body = _request(port, "GET", "/__zencode/mobile.js")
    assert status == 401
    status, _, _ = _request(port, "GET", "/__zencode/login?t=wrong")
    assert status == 403
    status, headers, body = _request(port, "GET", f"/__zencode/login?t={stack['access']}")
    assert status == 303
    assert _header(headers, "Location") == "/"
    assert "zencode_mobile=" in _header(headers, "Set-Cookie")
    assert "HttpOnly" in _header(headers, "Set-Cookie")
    assert _header(headers, "Cache-Control") == "no-store"
    assert _header(headers, "Referrer-Policy") == "no-referrer"
    assert body == b""


def test_proxy_injects_html_loader_and_csp(stack: dict) -> None:
    port = stack["proxy_port"]
    cookie = f"zencode_mobile={stack['access']}"
    status, headers, body = _request(port, "GET", "/", headers={"Cookie": cookie, "Accept": "text/html"})
    assert status == 200
    html = body.decode("utf-8")
    assert "<title data-sm>ZenCode</title>" in html
    assert "/__zencode/mobile.js" in html
    csp = _header(headers, "Content-Security-Policy")
    assert "script-src" in csp and "http://127.0.0.1:42990" in csp
    assert "'sha256-abc'" in csp
    assert "frame-src 'self' blob:" in csp
    assert "frame-ancestors 'self'" in csp
    assert "frame-ancestors 'none'" not in csp
    assert _header(headers, "X-Frame-Options") == ""
    assert _header(headers, "Content-Length") == str(len(body))
    assert _header(headers, "Cache-Control") == "no-store"


def test_proxy_loader_uses_daemon_token_and_requires_auth(stack: dict) -> None:
    port = stack["proxy_port"]
    cookie = f"zencode_mobile={stack['access']}"
    status, headers, body = _request(port, "GET", "/__zencode/mobile.js", headers={"Cookie": cookie})
    assert status == 200
    text = body.decode("utf-8")
    assert 'var base="http://127.0.0.1:42990",tok="daemon-token-1234567890";' in text
    assert _header(headers, "Content-Type").startswith("application/javascript")
    assert "no-store" in _header(headers, "Cache-Control")


def test_proxy_injects_basic_auth_and_rewrites_origin_and_host(stack: dict) -> None:
    port = stack["proxy_port"]
    cookie = f"zencode_mobile={stack['access']}; other=1"
    status, _, body = _request(
        port,
        "GET",
        "/api/echo",
        headers={
            "Cookie": cookie,
            "Origin": f"http://127.0.0.1:{port}",
            "X-ZenCode-Mobile-Token": stack["access"],
            "Accept-Encoding": "gzip",
        },
    )
    assert status == 200
    data = json.loads(body)
    assert data["host"] == f"127.0.0.1:{stack['upstream_port']}"
    assert data["origin"] == f"http://127.0.0.1:{stack['upstream_port']}"
    assert data["authorization"].startswith("Basic ")
    decoded = base64.b64decode(data["authorization"].split()[1]).decode()
    assert decoded == f"opencode:{_FakeUpstream.expected_password}"
    assert data["accept_encoding"] == "identity"
    assert data["cookie"] == "other=1"
    assert data["proxytoken"] is None


def test_proxy_accepts_basic_auth_and_mobile_header(stack: dict) -> None:
    port = stack["proxy_port"]
    basic = "Basic " + base64.b64encode(
        f"opencode:{_FakeUpstream.expected_password}".encode()
    ).decode()
    status, _, body = _request(port, "GET", "/api/info", headers={"Authorization": basic})
    assert status == 200
    assert json.loads(body)["version"] == "2.5.1"
    status, _, body = _request(
        port, "GET", "/api/info", headers={"X-ZenCode-Mobile-Token": stack["access"]}
    )
    assert status == 200
    assert json.loads(body)["pid"] == 4321


def test_proxy_forwards_post_body_and_rewrites_origin(stack: dict) -> None:
    port = stack["proxy_port"]
    payload = b'{"hello":"mundo"}'
    status, _, body = _request(
        port,
        "POST",
        "/api/echo",
        headers={
            "X-ZenCode-Mobile-Token": stack["access"],
            "Content-Type": "application/json",
            "Origin": f"http://127.0.0.1:{port}",
        },
        body=payload,
    )
    assert status == 200
    data = json.loads(body)
    assert data["method"] == "POST"
    assert data["body"] == payload.decode()
    assert data["origin"] == f"http://127.0.0.1:{stack['upstream_port']}"


def test_proxy_streams_sse_with_chunked_encoding(stack: dict) -> None:
    port = stack["proxy_port"]
    status, headers, body = _request(
        port,
        "GET",
        "/api/event",
        headers={"X-ZenCode-Mobile-Token": stack["access"], "Accept": "text/event-stream"},
    )
    assert status == 200
    assert _header(headers, "Content-Type") == "text/event-stream"
    assert _header(headers, "Transfer-Encoding").lower() == "chunked"
    assert body == b"data: one\n\ndata: two\n\n"


def test_proxy_rewrites_redirect_location_and_streams_asset(stack: dict) -> None:
    port = stack["proxy_port"]
    status, headers, body = _request(port, "GET", "/redirect", headers={"X-ZenCode-Mobile-Token": stack["access"]})
    assert status == 302
    assert _header(headers, "Location") == f"http://127.0.0.1:{port}/after"
    status, headers, body = _request(port, "GET", "/asset.bin", headers={"X-ZenCode-Mobile-Token": stack["access"]})
    assert status == 200
    assert body == b"\x00\x01binary-payload"
    assert _header(headers, "Content-Length") == str(len(body))


def test_proxy_serves_pwa_assets_and_local_health(stack: dict) -> None:
    port = stack["proxy_port"]
    status, _, body = _request(port, "GET", "/__zencode/health")
    assert status == 200
    data = json.loads(body)
    assert data["ok"] is True and data["service"] == "zencode-mobile"
    assert data["opencode_port"] == stack["upstream_port"]
    assert data["daemon_port"] == 42990

    status, headers, body = _request(port, "GET", "/__zencode/manifest.webmanifest")
    assert status == 200
    manifest = json.loads(body)
    assert manifest["name"] == "ZenCode" and manifest["short_name"] == "ZenCode"
    assert manifest["start_url"] == "/" and manifest["display"] == "standalone"
    assert {i["src"] for i in manifest["icons"]} == {
        "/__zencode/icon-192.png",
        "/__zencode/icon-512.png",
        "/__zencode/maskable-512.png",
    }
    assert "manifest+json" in _header(headers, "Content-Type")

    status, headers, body = _request(port, "GET", "/site.webmanifest")
    assert status == 200 and json.loads(body)["name"] == "ZenCode"

    status, headers, body = _request(port, "GET", "/sw.js")
    assert status == 200
    assert "Service-Worker-Allowed" in {k for k, _ in headers}
    assert b"addEventListener('fetch'" in body

    for path, mime in (
        ("/__zencode/icon-192.png", "image/png"),
        ("/__zencode/icon-512.png", "image/png"),
        ("/__zencode/maskable-512.png", "image/png"),
        ("/__zencode/apple-touch-icon.png", "image/png"),
        ("/__zencode/favicon.ico", "image/x-icon"),
    ):
        status, headers, body = _request(port, "GET", path)
        assert status == 200, path
        assert _header(headers, "Content-Type").startswith(mime)
        assert len(body) > 100


def test_proxy_tunnels_websocket_upgrade(stack: dict) -> None:
    port = stack["proxy_port"]
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    try:
        req = (
            "GET /ws HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            "Sec-WebSocket-Key: dGVzdA==\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            f"X-ZenCode-Mobile-Token: {stack['access']}\r\n\r\n"
        )
        sock.sendall(req.encode())
        buf = b""
        deadline = time.time() + 5
        while b"\r\n\r\n" not in buf and time.time() < deadline:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk
        assert b"101 Switching Protocols" in buf
        sock.sendall(b"ping-ws")
        echo = b""
        while len(echo) < 7 and time.time() < deadline:
            chunk = sock.recv(4096)
            if not chunk:
                break
            echo += chunk
        assert echo == b"ping-ws"
    finally:
        sock.close()


def test_proxy_upgrade_requires_auth(stack: dict) -> None:
    port = stack["proxy_port"]
    status, _, _ = _request(
        port,
        "GET",
        "/ws",
        headers={"Upgrade": "websocket", "Connection": "Upgrade"},
    )
    assert status == 401

def test_wait_ready_rereads_secrets_created_after_spawn(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = km.MobileConfig(mobile_port=41991, opencode_port=41989, daemon_port=41990, manage_daemon=True)
    reads = {"password": 0}
    seen: dict[str, str] = {}

    def fake_password(create: bool = True) -> str:
        assert create is False
        reads["password"] += 1
        return "" if reads["password"] == 1 else "super-secret-password"

    def fake_opencode(config: km.MobileConfig, password: str, timeout: float = 0.8) -> dict:
        seen["password"] = password
        return {"ok": password == "super-secret-password"}

    def fake_daemon(config: km.MobileConfig, token: str, timeout: float = 0.8) -> dict:
        seen["token"] = token
        return {"ok": token == "daemon-token-late"}

    monkeypatch.setattr(km, "check_proxy_health", lambda *a, **k: True)
    monkeypatch.setattr(km, "opencode_password", fake_password)
    monkeypatch.setattr(km, "daemon_token", lambda create=False: "daemon-token-late")
    monkeypatch.setattr(km, "check_opencode", fake_opencode)
    monkeypatch.setattr(km, "check_daemon", fake_daemon)
    monkeypatch.setattr(km.time, "sleep", lambda _seconds: None)

    assert km.wait_ready(cfg, timeout=1.0) is True
    assert reads["password"] == 2
    assert seen == {"password": "super-secret-password", "token": "daemon-token-late"}

def test_supervisor_envs_carry_private_owner_marker() -> None:
    sup = km.MobileSupervisor(km.MobileConfig(mobile_port=41991, opencode_port=41989, daemon_port=41990))
    assert sup.owner_marker
    assert sup._opencode_env()[km.OWNER_ENV] == sup.owner_marker
    assert sup._daemon_env()[km.OWNER_ENV] == sup.owner_marker


@pytest.mark.skipif(os.name == "nt" or not Path("/proc").is_dir(), reason="usa /proc do Linux/Android")
def test_cleanup_terminates_only_processes_with_owner_marker() -> None:
    marker = f"test-{os.getpid()}-{time.time_ns()}"
    env = os.environ.copy()
    env[km.OWNER_ENV] = marker
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], env=env)
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        time.sleep(0.2)
        killed = km._terminate_env_marked_processes(km.OWNER_ENV, marker, grace=1.0)
        assert child.pid in killed
        assert child.wait(timeout=3) is not None
        assert other.poll() is None
    finally:
        for proc in (child, other):
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=3)

def test_inject_mobile_html_ignores_title_tags_inside_comments() -> None:
    cfg = km.MobileConfig(mobile_port=41991, opencode_port=41989, daemon_port=41990)
    html = (
        "<html><head>"
        "<!-- data-sm lets the MetaProvider replace this pre-load title with the app's <Title> tags. -->"
        "<title data-sm>OpenCode</title>"
        "<link rel=\"icon\" href=\"/icons/prod/favicon.ico\">"
        "<link rel=\"manifest\" href=\"/site.webmanifest\">"
        "</head><body><div id=\"root\"></div></body></html>"
    )
    out = km.inject_mobile_html(html, cfg)
    comment = "<!-- data-sm lets the MetaProvider replace this pre-load title with the app's <Title> tags. -->"
    assert comment in out
    assert "<title data-sm>OpenCode</title>" not in out
    assert out.count("<title data-sm>ZenCode</title>") == 1
    assert out.index(comment) < out.index("<title data-sm>ZenCode</title>")
    assert out.count("</head>") == 1
    assert out.index("/__zencode/mobile.js") < out.index("</head>")
    assert "<div id=\"root\"></div>" in out


def test_start_mobile_apk_reports_missing_opencode_as_runtime_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(km.zencode_platform, "IS_APK", True)
    cfg = km.MobileConfig(opencode_cli=None)
    ok, message = km.start_mobile(cfg)
    assert ok is False
    assert "APK" in message
    assert "pkg install" not in message



def test_apk_update_checker_parses_github_release_and_manifest(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def __init__(self, payload: object) -> None:
            self._raw = json.dumps(payload).encode("utf-8")

        def __enter__(self) -> "FakeResponse":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, *_args: object) -> bytes:
            return self._raw

    release = {
        "tag_name": "v9.9.9",
        "body": "Novidades",
        "assets": [
            {"name": "notes.txt", "browser_download_url": "https://example.com/notes.txt"},
            {
                "name": "ZenCode-9.9.9.apk",
                "browser_download_url": "https://example.com/ZenCode-9.9.9.apk",
                "digest": "sha256:ABCDEF",
            },
        ],
    }
    monkeypatch.setattr(km.urllib.request, "urlopen", lambda *a, **k: FakeResponse(release))
    out = km.check_apk_update(current="1.0.27", source_url="https://example.com/latest")
    assert out["ok"] is True and out["available"] is True
    assert out["latest"] == "9.9.9" and out["current"] == "1.0.27"
    assert out["url"] == "https://example.com/ZenCode-9.9.9.apk"
    assert out["sha256"] == "abcdef"
    assert out["filename"] == "ZenCode-9.9.9.apk"
    assert out["notes"] == "Novidades"

    manifest = {
        "version": "1.0.28",
        "url": "/downloads/ZenCode.apk",
        "sha256": "AA" * 32,
        "notes": "Correções",
    }
    monkeypatch.setattr(km.urllib.request, "urlopen", lambda *a, **k: FakeResponse(manifest))
    out = km.check_apk_update(current="1.0.27", source_url="https://example.com/update.json")
    assert out["available"] is True
    assert out["url"] == "https://example.com/downloads/ZenCode.apk"
    assert out["sha256"] == "aa" * 32

    same = km.check_apk_update(current="1.0.28", source_url="https://example.com/update.json")
    assert same["available"] is False and same["latest"] == "1.0.28"
    assert km._version_tuple("v1.0.28") == (1, 0, 28)
    assert km._version_tuple("1.0.28") > km._version_tuple("1.0.27")


def test_apk_update_checker_selects_latest_release_with_apk(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def __init__(self, payload: object) -> None:
            self._raw = json.dumps(payload).encode("utf-8")

        def __enter__(self) -> "FakeResponse":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, *_args: object) -> bytes:
            return self._raw

    digest = "a" * 64
    releases = [
        {
            "tag_name": "v1.0.44",
            "draft": True,
            "prerelease": False,
            "body": "rascunho",
            "assets": [
                {"name": "ZenCode-1.0.44.apk", "browser_download_url": "https://example.com/draft.apk"},
            ],
        },
        {
            "tag_name": "v1.0.43",
            "draft": False,
            "prerelease": True,
            "body": "beta",
            "assets": [
                {"name": "ZenCode-1.0.43.apk", "browser_download_url": "https://example.com/beta.apk"},
            ],
        },
        {
            "tag_name": "v1.0.43",
            "draft": False,
            "prerelease": False,
            "body": "sem apk",
            "assets": [{"name": "notes.txt", "browser_download_url": "https://example.com/notes.txt"}],
        },
        {
            "tag_name": "v1.0.42",
            "draft": False,
            "prerelease": False,
            "body": "## Novidades\n- Atualização in-app",
            "assets": [
                {"name": "notes.txt", "browser_download_url": "https://example.com/notes-1.0.42.txt"},
                {
                    "name": "ZenCode-1.0.42.apk",
                    "browser_download_url": "https://example.com/ZenCode-1.0.42.apk",
                    "size": 12345,
                    "digest": "sha256:" + digest.upper(),
                },
            ],
        },
        {
            "tag_name": "v1.0.41",
            "draft": False,
            "prerelease": False,
            "assets": [
                {"name": "ZenCode-1.0.41.apk", "browser_download_url": "https://example.com/ZenCode-1.0.41.apk"},
            ],
        },
    ]
    monkeypatch.setattr(km.urllib.request, "urlopen", lambda *a, **k: FakeResponse(releases))
    out = km.check_apk_update(current="1.0.41", source_url="https://api.github.com/repos/Blackfml/AnimeCode/releases")
    assert out["available"] is True
    assert out["latest"] == "1.0.42"
    assert out["url"] == "https://example.com/ZenCode-1.0.42.apk"
    assert out["sha256"] == digest
    assert out["size"] == 12345
    assert out["filename"] == "ZenCode-1.0.42.apk"
    assert "Atualização in-app" in out["notes"]

    same = km.check_apk_update(current="1.0.42", source_url="https://api.github.com/repos/Blackfml/AnimeCode/releases")
    assert same["available"] is False and same["latest"] == "1.0.42"

    older = km.check_apk_update(current="1.0.40", source_url="https://api.github.com/repos/Blackfml/AnimeCode/releases")
    assert older["available"] is True and older["latest"] == "1.0.42"

    assert km.APK_UPDATE_REPO == "Blackfml/AnimeCode"
    assert km.APK_UPDATE_URL_DEFAULT == "https://api.github.com/repos/Blackfml/AnimeCode/releases?per_page=30"


def test_local_runtime_update_routes_and_restart_request(stack: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    port = stack["proxy_port"]
    proxy = stack["proxy"]
    auth = {"X-ZenCode-Mobile-Token": stack["access"]}

    status, _, _ = _request(port, "GET", "/__zencode/runtime/status")
    assert status == 401

    monkeypatch.setattr(
        km, "check_opencode", lambda *a, **k: {"ok": True, "version": "2.5.1", "pid": 4321}
    )
    monkeypatch.setattr(
        km, "check_daemon", lambda *a, **k: {"ok": True, "version": "1.0.28"}
    )
    status, _, body = _request(port, "GET", "/__zencode/runtime/status", headers=auth)
    assert status == 200
    data = json.loads(body)
    assert data["ok"] is True and data["ready"] is True
    assert data["proxy"]["ok"] is True
    assert data["opencode"]["version"] == "2.5.1"
    assert data["daemon"]["ok"] is True
    assert data["restart_supported"] is False

    class FakeSupervisor:
        restarting = False

        def __init__(self) -> None:
            self.calls = 0

        def request_restart(self) -> bool:
            self.calls += 1
            return True

    fake = FakeSupervisor()
    proxy.supervisor = fake
    status, _, body = _request(port, "POST", "/__zencode/runtime/restart", headers=auth, body=b"")
    assert status == 200 and json.loads(body)["started"] is True
    assert fake.calls == 1
    status, _, _ = _request(port, "GET", "/__zencode/runtime/restart", headers=auth)
    assert status == 405

    proxy.supervisor = None
    status, _, _ = _request(port, "POST", "/__zencode/runtime/restart", headers=auth, body=b"")
    assert status == 503

    monkeypatch.setattr(
        km,
        "check_apk_update",
        lambda: {"ok": True, "available": True, "current": km.VERSION, "latest": "9.9.9", "url": "https://example.com/a.apk"},
    )
    status, _, body = _request(port, "GET", "/__zencode/update/check", headers=auth)
    assert status == 200
    payload = json.loads(body)
    assert payload["available"] is True and payload["latest"] == "9.9.9"
    assert _request(port, "GET", "/__zencode/update/check")[0] == 401



def test_supervisor_request_restart_sets_flags() -> None:
    sup = km.MobileSupervisor(km.MobileConfig(mobile_port=41991, opencode_port=41989, daemon_port=41990))
    assert sup.request_restart() is True
    assert sup.restarting is True
    assert sup._restart_requested is True
    assert sup._wake.is_set() is True
    assert sup.request_restart() is False


def test_mobile_loader_marks_mobile_flag() -> None:
    cfg = km.MobileConfig(mobile_port=41991, opencode_port=41989, daemon_port=42190)
    out = km.build_loader_js(cfg, "tok-abc")
    assert "window.__zencodeMobile=true" in out
    assert out.rstrip().splitlines()[-1].find("__zencodeApkPermissionUi") >= 0
