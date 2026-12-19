"""ZenCode Mobile: supervision, reverse proxy and PWA shell for Android (APK and Termux).

The supervisor runs a local reverse proxy (default 127.0.0.1:41991) in front of
OpenCode's ``serve`` (127.0.0.1:41989) and the ZenCode daemon (127.0.0.1:41990).
The proxy injects OpenCode's Basic auth, rewrites the SPA HTML/CSP for the ZenCode
loader and exposes the PWA manifest, service worker and icons.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
from dataclasses import dataclass
import hmac
import http.client
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import select
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

_SRC = Path(__file__).resolve().parent
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import zencode_files
import zencode_platform
from zencode_common import (
    DAEMON_HOST,
    DAEMON_PORT,
    ZENCODE_DIR,
    LOGS_DIR,
    RUN_DIR,
    VERSION,
    append_log,
    atomic_write_json,
    atomic_write_text,
    daemon_launch_argv,
    daemon_token,
    ensure_dirs,
    is_port_open,
    load_settings,
    set_autostart,
    spawn_detached,
)

MOBILE_HOST = "127.0.0.1"
DEFAULT_MOBILE_PORT = 41991
DEFAULT_OPENCODE_PORT = 41989
COOKIE_NAME = "zencode_mobile"
OWNER_ENV = "ZENCODE_MOBILE_OWNER"
_MOBILE_SCRIPT_MARKER = "__zencode/mobile.js"
_HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "proxy-connection",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}
_STRIP_PROXY_REQUEST = _HOP_BY_HOP | {
    "host",
    "authorization",
    "x-zencode-mobile-token",
    "accept-encoding",
    "content-length",
    "origin",
}
_STRIP_UPGRADE_REQUEST = {
    "host",
    "authorization",
    "x-zencode-mobile-token",
    "origin",
    "accept-encoding",
}
_CSP_DAEMON_DIRECTIVES = ("script-src", "img-src", "media-src", "connect-src", "font-src", "style-src")
_CSP_FRAME_SOURCES = ("'self'", "blob:")
_PROXY_TIMEOUT = 300.0
_NAVIGATION_WAIT_S = 8.0

_SERVICE_WORKER_JS = r"""// ZenCode Mobile service worker: network-only with an offline navigation fallback.
self.addEventListener('install', function () {
  self.skipWaiting();
});
self.addEventListener('activate', function (event) {
  event.waitUntil(self.clients.claim());
});
self.addEventListener('fetch', function (event) {
  var request = event.request;
  if (request.method !== 'GET') return;
  var url;
  try {
    url = new URL(request.url);
  } catch (e) {
    return;
  }
  if (url.origin !== self.location.origin) return;
  // Streaming endpoints, WebSockets and local APIs must never be buffered by a SW.
  if (url.pathname.indexOf('/api/') === 0 || url.pathname.indexOf('/__zencode/') === 0) return;
  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(function () {
      return new Response(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
        '<title>ZenCode indisponivel</title><body style="margin:0;background:#080808;color:#e8edf5;font:16px system-ui;display:grid;place-items:center;min-height:100vh">' +
        '<div style="text-align:center;padding:24px"><h1 style="font-size:20px">ZenCode sem conexao</h1>' +
        '<p>Inicie o ZenCode e tente novamente.</p></div></body>',
        { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } }
      );
    }));
  }
});
"""


@dataclass(frozen=True)
class MobileConfig:
    mobile_port: int = DEFAULT_MOBILE_PORT
    opencode_port: int = DEFAULT_OPENCODE_PORT
    daemon_port: int = DAEMON_PORT
    host: str = MOBILE_HOST
    opencode_cli: str | None = None
    manage_daemon: bool = True

    @classmethod
    def from_env(
        cls,
        *,
        mobile_port: int | None = None,
        opencode_port: int | None = None,
        daemon_port: int | None = None,
        manage_daemon: bool | None = None,
    ) -> "MobileConfig":
        def _port(value: int | None, env_name: str, fallback: int) -> int:
            raw = value if value is not None else (os.environ.get(env_name) or fallback)
            return int(raw)

        default_daemon = int(os.environ.get("ZENCODE_DAEMON_PORT") or DAEMON_PORT)
        if manage_daemon is None:
            manage_daemon = (os.environ.get("ZENCODE_MOBILE_NO_DAEMON") or "").strip().lower() not in (
                "1",
                "true",
                "yes",
                "on",
            )
        cli = os.environ.get("ZENCODE_OPENCODE_CLI", "").strip() or zencode_platform.opencode_cli_path()
        return cls(
            mobile_port=_port(mobile_port, "ZENCODE_MOBILE_PORT", DEFAULT_MOBILE_PORT),
            opencode_port=_port(opencode_port, "ZENCODE_MOBILE_OPENCODE_PORT", DEFAULT_OPENCODE_PORT),
            daemon_port=_port(daemon_port, "ZENCODE_DAEMON_PORT", default_daemon),
            host=MOBILE_HOST,
            opencode_cli=cli,
            manage_daemon=bool(manage_daemon),
        )

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.mobile_port}/"

    @property
    def daemon_origin(self) -> str:
        return f"http://{self.host}:{self.daemon_port}"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _assets_mobile_dir() -> Path:
    return _project_root() / "assets" / "mobile"


def _loader_template_path() -> Path:
    return Path(__file__).resolve().parent / "zencode_loader.js"


def mobile_dir() -> Path:
    return ZENCODE_DIR / "mobile"


def _mobile_dir_created() -> Path:
    folder = mobile_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        folder.chmod(0o700)
    return folder


def opencode_password_file() -> Path:
    return mobile_dir() / "opencode_password"


def access_token_file() -> Path:
    return mobile_dir() / "access.token"


def state_file() -> Path:
    return mobile_dir() / "state.json"


def mobile_log_file() -> Path:
    return mobile_dir() / "mobile.log"


def opencode_log_file() -> Path:
    return mobile_dir() / "opencode.log"


def daemon_log_file() -> Path:
    return mobile_dir() / "daemon.log"


def _read_secret(path: Path) -> str:
    try:
        if path.is_file():
            value = path.read_text(encoding="utf-8").strip()
            if len(value) >= 24:
                return value
    except OSError:
        pass
    return ""


def _ensure_secret(path: Path, env_name: str, *, create: bool = True) -> str:
    override = os.environ.get(env_name, "").strip()
    if override:
        return override
    existing = _read_secret(path)
    if existing or not create:
        return existing
    _mobile_dir_created()
    value = secrets.token_urlsafe(32)
    atomic_write_text(path, value + "\n")
    with contextlib.suppress(OSError):
        path.chmod(0o600)
    return value


def opencode_password(*, create: bool = True) -> str:
    return _ensure_secret(opencode_password_file(), "ZENCODE_MOBILE_OPENCODE_PASSWORD", create=create)


def access_token(*, create: bool = True) -> str:
    return _ensure_secret(access_token_file(), "ZENCODE_MOBILE_ACCESS_TOKEN", create=create)


def login_url(config: MobileConfig, token: str | None = None) -> str:
    value = token or access_token(create=False)
    return f"http://{config.host}:{config.mobile_port}/__zencode/login?t={urllib.parse.quote(value)}"


def _basic_auth(password: str) -> str:
    raw = base64.b64encode(f"opencode:{password}".encode("utf-8")).decode("ascii")
    return "Basic " + raw


def _http_json(url: str, headers: dict[str, str] | None = None, timeout: float = 1.5) -> tuple[int, Any]:
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(512 * 1024)
            try:
                data = json.loads(raw.decode("utf-8"))
            except Exception:
                data = None
            return int(resp.status), data
    except urllib.error.HTTPError as exc:
        return int(exc.code), None
    except Exception:
        return 0, None


def check_proxy_health(config: MobileConfig, timeout: float = 1.2) -> bool:
    status, data = _http_json(
        f"http://{config.host}:{config.mobile_port}/__zencode/health",
        {"Accept": "application/json"},
        timeout=timeout,
    )
    return status == 200 and isinstance(data, dict) and bool(data.get("ok"))


def check_opencode(config: MobileConfig, password: str | None = None, timeout: float = 1.5) -> dict[str, Any]:
    pw = password if password is not None else opencode_password(create=False)
    if not pw:
        return {"ok": False, "port": config.opencode_port, "error": "missing_password"}
    status, data = _http_json(
        f"http://{config.host}:{config.opencode_port}/api/info",
        {"Authorization": _basic_auth(pw), "Accept": "application/json"},
        timeout=timeout,
    )
    if status == 200 and isinstance(data, dict):
        return {
            "ok": True,
            "port": config.opencode_port,
            "pid": data.get("pid"),
            "version": data.get("version"),
            "url": f"http://{config.host}:{config.opencode_port}",
        }
    return {
        "ok": False,
        "port": config.opencode_port,
        "error": "unauthorized" if status == 401 else ("unreachable" if status == 0 else f"http_{status}"),
    }


def check_daemon(config: MobileConfig, token: str | None = None, timeout: float = 1.5) -> dict[str, Any]:
    tok = token if token is not None else daemon_token(create=False)
    if tok:
        status, data = _http_json(
            f"{config.daemon_origin}/health?t={urllib.parse.quote(tok)}",
            {"Accept": "application/json"},
            timeout=timeout,
        )
        if status == 200 and isinstance(data, dict) and data.get("ok"):
            return {
                "ok": True,
                "port": config.daemon_port,
                "version": data.get("version") or VERSION,
                "url": config.daemon_origin,
            }
    status, data = _http_json(f"{config.daemon_origin}/api/status", {"Accept": "application/json"}, timeout=timeout)
    if status == 200 and isinstance(data, dict) and data.get("ok"):
        return {
            "ok": True,
            "port": config.daemon_port,
            "version": data.get("version") or VERSION,
            "url": config.daemon_origin,
        }
    return {
        "ok": False,
        "port": config.daemon_port,
        "error": "unauthorized" if status == 403 else ("unreachable" if status == 0 else f"http_{status}"),
    }


APK_UPDATE_REPO = "Blackfml/AnimeCode"
APK_UPDATE_URL_DEFAULT = f"https://api.github.com/repos/{APK_UPDATE_REPO}/releases?per_page=30"


def _version_tuple(value: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in re.split(r"[^0-9]+", str(value or "").strip()):
        if piece:
            parts.append(int(piece))
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _release_version(value: Any) -> str:
    clean = str(value or "").strip().lstrip("vV").strip()
    return clean if re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", clean) else ""


def _release_apk_asset(release: dict[str, Any]) -> dict[str, Any] | None:
    apk_assets = [
        a for a in release.get("assets") or []
        if isinstance(a, dict) and str(a.get("name") or "").lower().endswith(".apk")
    ]
    if not apk_assets:
        return None
    apk_assets.sort(
        key=lambda a: (
            0 if "zencode" in str(a.get("name") or "").lower() else 1,
            0 if "universal" in str(a.get("name") or "").lower() else 1,
            -int(a.get("size") or 0),
            str(a.get("name") or "").lower(),
        )
    )
    return apk_assets[0]


def _asset_sha256(asset: dict[str, Any]) -> str:
    digest = str(asset.get("digest") or "").strip()
    if digest.lower().startswith("sha256:"):
        return digest.split(":", 1)[1].strip().lower()
    return str(asset.get("sha256") or "").strip().lower()


def _read_checksum_asset(
    release: dict[str, Any],
    asset_name: str,
    source: str,
    timeout: float,
) -> str:
    candidates = {
        asset_name + ".sha256",
        asset_name[:-4] + ".sha256",
    }
    for item in release.get("assets") or []:
        if not isinstance(item, dict):
            continue
        if str(item.get("name") or "") not in candidates:
            continue
        url = str(item.get("browser_download_url") or item.get("url") or "").strip()
        if not url:
            continue
        if not url.startswith(("https://", "http://")):
            url = urllib.parse.urljoin(source, url)
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "ZenCode/" + VERSION},
            )
            with urllib.request.urlopen(req, timeout=min(timeout, 4.0)) as resp:
                raw = resp.read(4096).decode("utf-8", "replace")
        except Exception:
            return ""
        match = re.search(r"\b([0-9a-fA-F]{64})\b", raw)
        return match.group(1).lower() if match else ""
    return ""


def check_apk_update(
    current: str | None = None,
    source_url: str | None = None,
    timeout: float = 6.0,
) -> dict[str, Any]:
    """Check the configured GitHub releases or manifest for a newer Android APK."""
    cur = str(current or VERSION).strip()
    source = (
        source_url
        or os.environ.get("ZENCODE_APK_UPDATE_URL", "").strip()
        or APK_UPDATE_URL_DEFAULT
    )
    base: dict[str, Any] = {
        "ok": True,
        "current": cur,
        "available": False,
        "latest": cur,
        "url": "",
        "sha256": "",
        "size": 0,
        "notes": "",
        "filename": "",
    }
    req = urllib.request.Request(
        source,
        headers={
            "Accept": "application/vnd.github+json, application/json",
            "User-Agent": "ZenCode/" + VERSION,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(1024 * 1024)
        data = json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {**base, "error": f"HTTP {exc.code} ao verificar atualização."}
    except Exception as exc:
        return {**base, "error": f"Falha ao verificar atualização: {exc}"}

    cur_key = _version_tuple(cur)
    releases: list[dict[str, Any]] = []
    manifest: dict[str, Any] | None = None
    if isinstance(data, list):
        releases = [item for item in data if isinstance(item, dict)]
    elif isinstance(data, dict) and isinstance(data.get("assets"), list):
        releases = [data]
    elif isinstance(data, dict):
        manifest = data
    else:
        return {**base, "error": "Resposta de atualização inválida."}

    if releases:
        best: tuple[tuple[int, ...], str, dict[str, Any], dict[str, Any]] | None = None
        seen: tuple[tuple[int, ...], str, dict[str, Any]] | None = None
        for release in releases:
            if release.get("draft") or release.get("prerelease"):
                continue
            latest_clean = _release_version(release.get("tag_name") or release.get("name"))
            if not latest_clean:
                continue
            latest_key = _version_tuple(latest_clean)
            if not latest_key:
                continue
            asset = _release_apk_asset(release)
            if asset is None:
                continue
            if latest_key <= cur_key:
                if seen is None or latest_key > seen[0]:
                    seen = (latest_key, latest_clean, release)
                continue
            if best is None or latest_key > best[0]:
                best = (latest_key, latest_clean, release, asset)
        if best is None:
            if seen is None:
                return {**base, "error": "Nenhuma release com APK encontrada."}
            _key, latest_clean, release = seen
            notes = str(release.get("body") or release.get("notes") or "")
            return {**base, "latest": latest_clean, "notes": notes[:4000]}
        _key, latest_clean, release, asset = best
        notes = str(release.get("body") or release.get("notes") or "")
        url = str(asset.get("browser_download_url") or asset.get("url") or "").strip()
        if not url or not url.startswith(("https://", "http://")):
            return {
                **base,
                "latest": latest_clean,
                "notes": notes[:4000],
                "error": f"Versão {latest_clean} encontrada, mas sem APK publicado.",
            }
        sha256 = _asset_sha256(asset)
        asset_name = str(asset.get("name") or "")
        if not sha256 and asset_name:
            sha256 = _read_checksum_asset(release, asset_name, source, timeout)
        size = asset.get("size")
        try:
            size_value = int(size or 0)
        except (TypeError, ValueError):
            size_value = 0
        filename = re.sub(r"[^A-Za-z0-9._-]+", "-", f"ZenCode-{latest_clean}.apk")
        return {
            **base,
            "available": True,
            "latest": latest_clean,
            "url": url,
            "sha256": sha256,
            "size": size_value,
            "notes": notes[:4000],
            "filename": filename,
        }

    if manifest is None:
        return {**base, "error": "Resposta de atualização inválida."}
    latest = str(
        manifest.get("version") or manifest.get("latest") or manifest.get("tag_name") or ""
    ).strip()
    latest_clean = _release_version(latest)
    if not latest_clean:
        if manifest.get("message"):
            return {**base, "error": f"GitHub: {manifest['message']}"}
        return {**base, "error": "Manifesto de atualização sem versão."}
    latest_key = _version_tuple(latest_clean)
    notes = str(manifest.get("notes") or manifest.get("body") or "")
    out = {
        **base,
        "latest": latest_clean,
        "notes": notes[:4000],
    }
    if latest_key <= cur_key:
        return out
    url = str(
        manifest.get("url")
        or manifest.get("apk_url")
        or manifest.get("download_url")
        or ""
    ).strip()
    if url and not url.startswith(("https://", "http://")):
        url = urllib.parse.urljoin(source, url)
    if not url or not url.startswith(("https://", "http://")):
        return {
            **out,
            "error": f"Versão {latest_clean} encontrada, mas sem APK publicado.",
        }
    filename = re.sub(r"[^A-Za-z0-9._-]+", "-", f"ZenCode-{latest_clean}.apk")
    return {
        **out,
        "available": True,
        "url": url,
        "sha256": str(manifest.get("sha256") or "").strip().lower(),
        "size": 0,
        "filename": filename,
    }


def _pid_alive(pid: int | None) -> bool:
    try:
        value = int(pid or 0)
    except (TypeError, ValueError):
        return False
    if value <= 0:
        return False
    try:
        os.kill(value, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _pid_cmdline(pid: int) -> str:
    try:
        raw = Path(f"/proc/{int(pid)}/cmdline").read_bytes()
        return raw.replace(b"\x00", b" ").decode("utf-8", "replace").strip()
    except OSError:
        return ""


def _pid_is_supervisor(pid: int | None) -> bool:
    if not _pid_alive(pid):
        return False
    cmd = _pid_cmdline(int(pid or 0))
    if not cmd:
        return True
    return "zencode_mobile" in cmd and " run" in f" {cmd}"


def read_state() -> dict[str, Any]:
    try:
        raw = state_file().read_text(encoding="utf-8")
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(data: dict[str, Any]) -> None:
    _mobile_dir_created()
    atomic_write_json(state_file(), data)


def build_manifest() -> dict[str, Any]:
    return {
        "name": "ZenCode",
        "short_name": "ZenCode",
        "description": "ZenCode — cliente de programação com IA no Android.",
        "lang": "pt-BR",
        "id": "/",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "theme_color": "#080808",
        "background_color": "#080808",
        "categories": ["developer", "productivity"],
        "icons": [
            {
                "src": "/__zencode/icon-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "/__zencode/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "/__zencode/maskable-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }


def build_service_worker() -> str:
    return _SERVICE_WORKER_JS



def android_rules_path() -> Path:
    return _project_root() / "assets" / "android" / "zencode-rules.md"


_ANDROID_SHELL_ASK_RULE = {"action": "shell", "resource": "*", "effect": "ask"}
_ANDROID_FULL_ACCESS_RULES = (
    {"action": "*", "resource": "*", "effect": "allow"},
    {"action": "artifact_publish", "resource": "*", "effect": "allow"},
)


def ensure_android_policy() -> tuple[bool, str]:
    """Apply the Android permission policy (ask by default, allow-all in full access) and rules."""
    if (os.environ.get("ZENCODE_APP") or "").strip() != "1":
        return False, "fora do APK"
    folder = zencode_platform.opencode_config_dir()
    json_path = folder / "opencode.json"
    jsonc_path = folder / "opencode.jsonc"
    if jsonc_path.is_file() and not json_path.is_file():
        return False, "opencode.jsonc presente; política não aplicada"
    data: dict[str, Any] = {}
    if json_path.is_file():
        try:
            loaded = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return False, f"config inválida: {exc}"
        if not isinstance(loaded, dict):
            return False, "config inválida"
        data = loaded
    rules = data.get("permissions")
    if not isinstance(rules, list):
        rules = []
        data["permissions"] = rules
    full_access = bool(load_settings().get("full_access"))
    managed_rules = (_ANDROID_SHELL_ASK_RULE, *_ANDROID_FULL_ACCESS_RULES)
    while rules and isinstance(rules[-1], dict) and any(rules[-1] == rule for rule in managed_rules):
        rules.pop()
    if full_access:
        rules.extend(dict(rule) for rule in _ANDROID_FULL_ACCESS_RULES)
    else:
        rules.append(dict(_ANDROID_SHELL_ASK_RULE))
    instructions = data.get("instructions")
    if not isinstance(instructions, list):
        instructions = []
        data["instructions"] = instructions
    rules_file = android_rules_path()
    if rules_file.is_file():
        target = str(rules_file.resolve())
        if target not in instructions:
            instructions.append(target)
    try:
        new_text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        old_text = json_path.read_text(encoding="utf-8") if json_path.is_file() else ""
    except OSError:
        old_text = ""
    if new_text == old_text:
        return False, "ok"
    atomic_write_text(json_path, new_text)
    return True, "ok"

def restore_original_limit_behavior() -> tuple[bool, str]:
    """One-time migration to the original ZenCode limit flow: rotate IP then handoff with context.

    Earlier mobile builds could persist "new_chat_on_limit": false (including the removed
    ZenCode Infinity helper). The v1 marker could survive with that stale false value, so v2
    restores it once more; after that the normal Settings toggle controls it again.
    """
    path = ZENCODE_DIR / "app_settings.json"
    data: dict[str, Any] = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False, "app_settings inválido"
        if not isinstance(loaded, dict):
            return False, "app_settings inválido"
        data = loaded
    marker = "zencode_original_limit_v2"
    if data.get(marker) is True:
        return False, "ok"
    data["new_chat_on_limit"] = True
    data[marker] = True
    try:
        ZENCODE_DIR.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, data)
    except OSError as exc:
        return False, f"não foi possível salvar app_settings: {exc}"
    return True, "ok"


def build_loader_js(config: MobileConfig, token: str | None = None) -> str:
    template = _loader_template_path().read_text(encoding="utf-8")
    tok = token if token is not None else daemon_token(create=True)
    if "__ZENCODE_BASE__" not in template or "__ZENCODE_TOKEN__" not in template:
        raise RuntimeError("zencode_loader.js placeholders ausentes")
    out = template.replace("__ZENCODE_BASE__", json.dumps(config.daemon_origin), 1)
    out = out.replace("__ZENCODE_TOKEN__", json.dumps(tok), 1)
    return out + "\ntry{window.__zencodeApkPermissionUi=true;window.__zencodeMobile=true;}catch(e){}\n"


def augment_csp(csp: str, daemon_origin: str) -> str:
    """Allow the daemon origin in the SPA CSP without dropping OpenCode's hashes."""
    if not (csp or "").strip():
        return csp
    directives: list[list[str]] = []
    for part in csp.split(";"):
        part = part.strip()
        if part:
            directives.append(part.split())
    seen: set[str] = set()
    seen_ancestors = False
    out: list[list[str]] = []
    for tokens in directives:
        name = tokens[0].lower()
        if name in _CSP_DAEMON_DIRECTIVES:
            seen.add(name)
            if name == "script-src" and "'unsafe-eval'" not in tokens[1:]:
                tokens.append("'unsafe-eval'")
            if daemon_origin not in tokens[1:]:
                tokens.append(daemon_origin)
        elif name == "frame-src":
            seen.add(name)
            tokens = [token for token in tokens if token != "'none'"]
            for source in _CSP_FRAME_SOURCES:
                if source not in tokens[1:]:
                    tokens.append(source)
        elif name == "frame-ancestors":
            seen_ancestors = True
            tokens = [tokens[0], "'self'"]
        out.append(tokens)
    for name in _CSP_DAEMON_DIRECTIVES:
        if name not in seen:
            extra = ["'unsafe-eval'"] if name == "script-src" else []
            out.append([name, "'self'", *extra, daemon_origin])
    if "frame-src" not in seen:
        out.append(["frame-src", *_CSP_FRAME_SOURCES])
    if not seen_ancestors:
        out.append(["frame-ancestors", "'self'"])
    return "; ".join(" ".join(tokens) for tokens in out)


def _comment_spans(html: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    pos = 0
    while True:
        start = html.find("<!--", pos)
        if start < 0:
            break
        end = html.find("-->", start + 4)
        if end < 0:
            spans.append((start, len(html)))
            break
        spans.append((start, end + 3))
        pos = end + 3
    return spans


def _mask_html_comments(html: str) -> str:
    spans = _comment_spans(html)
    if not spans:
        return html
    chars = list(html)
    for start, end in spans:
        for idx in range(start, min(end, len(chars))):
            chars[idx] = " "
    return "".join(chars)


def _replace_first_outside_comments(
    html: str, pattern: str, replacement: str, *, flags: int = 0
) -> tuple[str, bool]:
    match = re.search(pattern, _mask_html_comments(html), flags)
    if match is None:
        return html, False
    return html[: match.start()] + replacement + html[match.end() :], True


def inject_mobile_html(html: str, config: MobileConfig) -> str:
    """Rewrite OpenCode's HTML shell for the ZenCode mobile PWA."""
    if not isinstance(html, str) or not html:
        return html
    injection: list[str] = []
    html, found_title = _replace_first_outside_comments(
        html,
        r"<title\b[^>]*>.*?</title>",
        "<title data-sm>ZenCode</title>",
        flags=re.I | re.S,
    )
    if not found_title:
        injection.append("<title data-sm>ZenCode</title>")

    manifest_tag = '<link rel="manifest" href="/__zencode/manifest.webmanifest" crossorigin="use-credentials" />'
    html, found_manifest = _replace_first_outside_comments(
        html,
        r"<link\b[^>]*\brel=[\"']manifest[\"'][^>]*>",
        manifest_tag,
        flags=re.I,
    )
    if not found_manifest:
        injection.append(manifest_tag)

    icon_tag = '<link rel="icon" type="image/x-icon" href="/__zencode/favicon.ico" />'
    html, found_icon = _replace_first_outside_comments(
        html,
        r"<link\b[^>]*\brel=[\"']icon[\"'][^>]*>",
        icon_tag,
        flags=re.I,
    )
    if not found_icon:
        injection.append(icon_tag)

    apple_tag = '<link rel="apple-touch-icon" sizes="180x180" href="/__zencode/apple-touch-icon.png" />'
    html, found_apple = _replace_first_outside_comments(
        html,
        r"<link\b[^>]*\brel=[\"']apple-touch-icon[\"'][^>]*>",
        apple_tag,
        flags=re.I,
    )
    if not found_apple:
        injection.append(apple_tag)

    if _MOBILE_SCRIPT_MARKER not in _mask_html_comments(html):
        injection.append('<script src="/__zencode/mobile.js" defer></script>')

    if injection:
        block = "\n    ".join(injection) + "\n  "
        html, found_head = _replace_first_outside_comments(
            html, r"</head>", block + "</head>", flags=re.I
        )
        if not found_head:
            html = block + html
    return html


def _strip_proxy_cookie(value: str) -> str:
    parts: list[str] = []
    for part in (value or "").split(";"):
        item = part.strip()
        if not item:
            continue
        name = item.split("=", 1)[0].strip()
        if name == COOKIE_NAME:
            continue
        parts.append(item)
    return "; ".join(parts)


def _write_log(message: str, *, level: str = "info") -> None:
    try:
        _mobile_dir_created()
        append_log(message, path=mobile_log_file(), level=level)
    except Exception:
        pass


def _proc_state(pid: int) -> str:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        return stat.rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return ""


def _terminate_env_marked_processes(key: str, value: str, *, grace: float = 1.5) -> list[int]:
    """Best-effort cleanup for daemon/OpenCode descendants that outlived their parent.

    Linux/Android workers can call setsid(), so killing the parent process group is
    not enough. Every owned child inherits a private env marker; cleanup only
    touches processes carrying this supervisor's marker.
    """
    if not value or os.name == "nt" or not Path("/proc").is_dir():
        return []
    needle = f"{key}={value}".encode("utf-8", "surrogateescape")
    self_pid = os.getpid()
    pids: list[int] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == self_pid:
            continue
        try:
            environ = (entry / "environ").read_bytes()
        except OSError:
            continue
        if needle not in environ.split(b"\0"):
            continue
        if _proc_state(pid) in ("", "Z"):
            continue
        pids.append(pid)
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGTERM)
    if not pids:
        return []
    deadline = time.monotonic() + grace
    remaining = list(pids)
    while remaining and time.monotonic() < deadline:
        remaining = [pid for pid in remaining if _proc_state(pid) not in ("", "Z")]
        if remaining:
            time.sleep(0.08)
    for pid in remaining:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)
    return pids


def _terminate_process(proc: subprocess.Popen[Any] | None, *, sig: int = signal.SIGTERM, timeout: float = 5.0) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name != "nt":
            os.killpg(os.getpgid(proc.pid), sig)
        elif sig == signal.SIGINT:
            proc.send_signal(signal.CTRL_C_EVENT)  # type: ignore[attr-defined]
        else:
            proc.terminate()
    except Exception:
        with contextlib.suppress(Exception):
            proc.terminate()
    try:
        proc.wait(timeout=timeout)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        if os.name != "nt":
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        else:
            proc.kill()
    except Exception:
        with contextlib.suppress(Exception):
            proc.kill()
    with contextlib.suppress(Exception):
        proc.wait(timeout=2.0)


def _spawn_logged(
    argv: list[str],
    env: dict[str, str],
    log_path: Path,
    cwd: Path | None = None,
) -> subprocess.Popen[Any]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": None,
        "stderr": subprocess.STDOUT,
        "env": env,
        "close_fds": True,
    }
    if cwd is not None:
        kwargs["cwd"] = str(cwd)
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if flags:
            kwargs["creationflags"] = flags
    else:
        kwargs["start_new_session"] = True
    with open(log_path, "ab", buffering=0) as log_fh:
        kwargs["stdout"] = log_fh
        return subprocess.Popen(argv, **kwargs)


class MobileSupervisor:
    """Keeps OpenCode, the ZenCode daemon and the mobile proxy alive together."""

    def __init__(self, config: MobileConfig):
        self.config = config
        self.stop_event = threading.Event()
        self.server: _MobileProxyServer | None = None
        self._server_thread: threading.Thread | None = None
        self.opencode_proc: subprocess.Popen[Any] | None = None
        self.daemon_proc: subprocess.Popen[Any] | None = None
        self.opencode_owned = False
        self.daemon_owned = False
        self.opencode_password = ""
        self.access_token = ""
        self.daemon_token_value = ""
        self.started_at = time.time()
        self.owner_marker = f"{os.getpid()}-{int(self.started_at)}"
        self._backoff: dict[str, float] = {}
        self._log_at: dict[str, float] = {}
        self._stop_requested = False
        self._actual_port = config.mobile_port
        self._wake = threading.Event()
        self._restart_requested = False
        self._restarting = False

    def _log(self, message: str, level: str = "info") -> None:
        _write_log(message, level=level)
        try:
            print(f"[zencode-mobile] {message}", file=sys.stderr, flush=True)
        except Exception:
            pass

    def _log_throttled(self, key: str, message: str, interval: float = 20.0, level: str = "info") -> None:
        now = time.monotonic()
        if now - self._log_at.get(key, 0.0) < interval:
            return
        self._log_at[key] = now
        self._log(message, level=level)

    def request_stop(self, *_args: Any) -> None:
        self._stop_requested = True
        self.stop_event.set()
        self._wake.set()

    @property
    def restarting(self) -> bool:
        return bool(self._restarting)

    def request_restart(self) -> bool:
        if self._stop_requested or self._restarting or self._restart_requested:
            return False
        self._restarting = True
        self._restart_requested = True
        self._wake.set()
        self._log("reinício dos componentes solicitado pela interface")
        return True

    def _restart_children(self) -> None:
        if self.daemon_owned and self.daemon_proc is not None and self.daemon_proc.poll() is None:
            _terminate_process(self.daemon_proc, sig=signal.SIGINT, timeout=6.0)
        self.daemon_proc = None
        self.daemon_owned = False
        if self.opencode_owned and self.opencode_proc is not None and self.opencode_proc.poll() is None:
            _terminate_process(self.opencode_proc, sig=signal.SIGTERM, timeout=4.0)
        self.opencode_proc = None
        self.opencode_owned = False
        self._backoff.clear()

    def _components_ready(self) -> bool:
        oc_ok = bool(check_opencode(self.config, self.opencode_password, timeout=0.5).get("ok"))
        dm_ok = bool(check_daemon(self.config, self.daemon_token_value, timeout=0.5).get("ok"))
        return oc_ok and dm_ok

    def _install_signals(self) -> None:
        if threading.current_thread() is not threading.main_thread():
            return
        for sig in (signal.SIGTERM, signal.SIGINT):
            with contextlib.suppress(Exception):
                signal.signal(sig, self.request_stop)

    def _opencode_env(self) -> dict[str, str]:
        env = zencode_platform.opencode_spawn_env()
        env[OWNER_ENV] = self.owner_marker
        env["OPENCODE_PASSWORD"] = self.opencode_password
        env["OPENCODE_DISABLE_AUTOUPDATE"] = "1"
        tmp = env.get("TMPDIR") or str(Path(sys.prefix) / "tmp")
        env.setdefault("TMPDIR", tmp)
        env.setdefault("OPENCODE_PTY_SOCKET_DIR", tmp)
        pty = Path(sys.prefix) / "lib" / "opencode1" / "pty" / "librust_pty_arm64_bionic.so"
        if pty.is_file():
            env.setdefault("BUN_PTY_LIB", str(pty))
        if zencode_platform.IS_APK:
            env["ZENCODE_WORKSPACE_DIR"] = str(zencode_files.workspace_dir())
        return env

    def _daemon_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env[OWNER_ENV] = self.owner_marker
        env["ZENCODE_DAEMON_PORT"] = str(self.config.daemon_port)
        return env

    def _spawn_opencode(self) -> None:
        if not self.config.opencode_cli:
            self._log_throttled("oc_missing", "OpenCode CLI não encontrado no PATH.", 30.0, "error")
            self._backoff["opencode"] = time.monotonic() + 10.0
            return
        argv = [
            self.config.opencode_cli,
            "serve",
            "--hostname",
            self.config.host,
            "--port",
            str(self.config.opencode_port),
        ]
        cwd = zencode_files.workspace_dir() if zencode_platform.IS_APK else None
        try:
            proc = _spawn_logged(argv, self._opencode_env(), opencode_log_file(), cwd=cwd)
        except OSError as exc:
            self._log(f"falha ao iniciar OpenCode: {exc}", "error")
            self._backoff["opencode"] = time.monotonic() + 5.0
            return
        self.opencode_proc = proc
        self.opencode_owned = True
        self._log(f"OpenCode iniciado (pid {proc.pid}, porta {self.config.opencode_port})")

    def _ensure_opencode(self) -> None:
        health = check_opencode(self.config, self.opencode_password, timeout=0.75)
        if health.get("ok"):
            return
        proc = self.opencode_proc
        if proc is not None:
            code = proc.poll()
            if code is None:
                return
            self._log(f"OpenCode encerrou (código {code}); será reiniciado", "warn")
            self.opencode_proc = None
            self.opencode_owned = False
            self._backoff["opencode"] = time.monotonic() + 1.0
        if time.monotonic() < self._backoff.get("opencode", 0.0):
            return
        if is_port_open(self.config.host, self.config.opencode_port):
            self._log_throttled(
                "oc_busy",
                f"porta {self.config.opencode_port} ocupada por outro processo; OpenCode não será iniciado.",
                30.0,
                "warn",
            )
            return
        self._spawn_opencode()

    def _spawn_daemon(self) -> None:
        argv = daemon_launch_argv()
        env = self._daemon_env()
        try:
            proc = _spawn_logged(argv, env, daemon_log_file())
        except OSError as exc:
            self._log(f"falha ao iniciar daemon ZenCode: {exc}", "error")
            self._backoff["daemon"] = time.monotonic() + 5.0
            return
        self.daemon_proc = proc
        self.daemon_owned = True
        self._log(f"daemon ZenCode iniciado (pid {proc.pid}, porta {self.config.daemon_port})")

    def _ensure_daemon(self) -> None:
        if not self.config.manage_daemon:
            return
        health = check_daemon(self.config, self.daemon_token_value, timeout=0.75)
        if health.get("ok"):
            return
        proc = self.daemon_proc
        if proc is not None:
            code = proc.poll()
            if code is None:
                return
            self._log(f"daemon ZenCode encerrou (código {code}); será reiniciado", "warn")
            self.daemon_proc = None
            self.daemon_owned = False
            self._backoff["daemon"] = time.monotonic() + 1.0
        if time.monotonic() < self._backoff.get("daemon", 0.0):
            return
        if is_port_open(self.config.host, self.config.daemon_port):
            self._log_throttled(
                "daemon_busy",
                f"porta {self.config.daemon_port} ocupada pelo daemon ZenCode sem autenticação válida.",
                30.0,
                "warn",
            )
            return
        self._spawn_daemon()

    def _state_payload(self, *, running: bool) -> dict[str, Any]:
        oc_pid = None
        if self.opencode_owned and self.opencode_proc is not None and self.opencode_proc.poll() is None:
            oc_pid = self.opencode_proc.pid
        elif self.opencode_owned and self.opencode_proc is not None:
            oc_pid = self.opencode_proc.pid
        else:
            health = check_opencode(self.config, self.opencode_password, timeout=0.45)
            if health.get("ok"):
                oc_pid = health.get("pid")
        daemon_pid = None
        if self.daemon_owned and self.daemon_proc is not None:
            daemon_pid = self.daemon_proc.pid
        return {
            "running": bool(running),
            "supervisor_pid": os.getpid(),
            "mobile_port": self._actual_port,
            "opencode_port": self.config.opencode_port,
            "daemon_port": self.config.daemon_port,
            "manage_daemon": self.config.manage_daemon,
            "opencode_pid": oc_pid,
            "opencode_owned": bool(self.opencode_owned),
            "daemon_pid": daemon_pid,
            "daemon_owned": bool(self.daemon_owned),
            "started_at": self.started_at,
            "updated_at": time.time(),
            "url": f"http://{self.config.host}:{self._actual_port}/",
            "log": str(mobile_log_file()),
        }

    def _write_state(self, *, running: bool) -> None:
        with contextlib.suppress(OSError):
            write_state(self._state_payload(running=running))

    def _shutdown(self) -> None:
        self._log("encerrando ZenCode Mobile")
        if self.server is not None:
            with contextlib.suppress(Exception):
                self.server.shutdown()
            with contextlib.suppress(Exception):
                self.server.server_close()
            if self._server_thread is not None:
                self._server_thread.join(timeout=2.0)
            self.server = None
        had_owned = bool(self.daemon_owned or self.opencode_owned)
        if self.daemon_owned and self.daemon_proc is not None and self.daemon_proc.poll() is None:
            _terminate_process(self.daemon_proc, sig=signal.SIGINT, timeout=8.0)
        self.daemon_proc = None
        self.daemon_owned = False
        if self.opencode_owned and self.opencode_proc is not None and self.opencode_proc.poll() is None:
            _terminate_process(self.opencode_proc, sig=signal.SIGTERM, timeout=5.0)
        self.opencode_proc = None
        self.opencode_owned = False
        if had_owned:
            leftover = _terminate_env_marked_processes(OWNER_ENV, self.owner_marker, grace=1.5)
            if leftover:
                self._log(
                    f"limpeza de processos filhos remanescentes: {', '.join(str(p) for p in leftover)}"
                )
        with contextlib.suppress(OSError):
            state_file().unlink(missing_ok=True)

    def _prepare_android_runtime(self) -> None:
        try:
            import zencode_pkg

            restored, errors = zencode_pkg.restore_installed(log=self._log)
            if restored:
                self._log(f"pacotes restaurados: {', '.join(restored)}")
            for error in errors:
                self._log(f"falha ao restaurar pacote: {error}", "warn")
        except Exception as exc:
            self._log(f"falha ao restaurar pacotes instalados: {exc}", "warn")
        try:
            changed, detail = ensure_android_policy()
            if changed:
                self._log("política do agente e instruções Android atualizadas")
            elif detail != "ok":
                self._log(f"config Android não alterada: {detail}", "warn")
        except Exception as exc:
            self._log(f"falha ao preparar política Android: {exc}", "warn")
        try:
            changed, detail = restore_original_limit_behavior()
            if changed:
                self._log("handoff automático do limite restaurado (novo chat com contexto)")
            elif detail != "ok":
                self._log(f"configuração de limite não alterada: {detail}", "warn")
        except Exception as exc:
            self._log(f"falha ao restaurar limite original: {exc}", "warn")

    def run(self) -> int:
        ensure_dirs()
        _mobile_dir_created()
        if (os.environ.get("ZENCODE_APP") or "").strip() == "1":
            self._prepare_android_runtime()
        self.opencode_password = opencode_password(create=True)
        self.access_token = access_token(create=True)
        if self.config.manage_daemon:
            self.daemon_token_value = daemon_token(create=True)
        else:
            self.daemon_token_value = daemon_token(create=False)
        try:
            self.server = create_proxy_server(
                self.config,
                supervisor=self,
                opencode_password=self.opencode_password,
                access=self.access_token,
                daemon_tok=self.daemon_token_value,
            )
            self._actual_port = int(self.server.server_address[1])
        except OSError as exc:
            self._log(f"não foi possível abrir a porta {self.config.mobile_port}: {exc}", "error")
            with contextlib.suppress(OSError):
                state_file().unlink(missing_ok=True)
            return 1
        self._install_signals()
        self._server_thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.25},
            name="zencode-mobile-proxy",
            daemon=True,
        )
        self._server_thread.start()
        self._write_state(running=True)
        self._log(
            f"ZenCode Mobile v{VERSION} ativo em http://{self.config.host}:{self._actual_port}/ "
            f"(OpenCode :{self.config.opencode_port}, daemon :{self.config.daemon_port})"
        )
        try:
            while not self.stop_event.is_set() and not self._stop_requested:
                if self._restart_requested:
                    self._restart_requested = False
                    self._restart_children()
                self._ensure_opencode()
                self._ensure_daemon()
                if self._restarting:
                    self._ensure_opencode()
                    self._ensure_daemon()
                    if self._components_ready():
                        self._restarting = False
                        self._log("componentes do ZenCode reiniciados")
                self._write_state(running=True)
                self._wake.wait(1.5)
                self._wake.clear()
        finally:
            self._shutdown()
        return 0


class _MobileProxyServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        *,
        config: MobileConfig,
        supervisor: MobileSupervisor | None = None,
        opencode_password: str,
        access: str,
        daemon_tok: str,
    ) -> None:
        super().__init__(address, handler)
        self.config = config
        self.supervisor = supervisor
        self.opencode_password = opencode_password
        self.access_token = access
        self.daemon_token_value = daemon_tok

    @property
    def mobile_port(self) -> int:
        return int(self.server_address[1])


def create_proxy_server(
    config: MobileConfig,
    *,
    supervisor: MobileSupervisor | None = None,
    opencode_password: str,
    access: str,
    daemon_tok: str,
) -> _MobileProxyServer:
    return _MobileProxyServer(
        (config.host, config.mobile_port),
        _MobileProxyHandler,
        config=config,
        supervisor=supervisor,
        opencode_password=opencode_password,
        access=access,
        daemon_tok=daemon_tok,
    )


class _MobileProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: _MobileProxyServer

    def log_message(self, fmt: str, *args: object) -> None:
        return

    @property
    def config(self) -> MobileConfig:
        return self.server.config

    def _upstream_origin(self) -> str:
        return f"http://{self.config.host}:{self.config.opencode_port}"

    def _public_origin(self) -> str:
        return f"http://{self.config.host}:{self.server.mobile_port}"

    def _cookie_token(self) -> str:
        raw = self.headers.get("Cookie") or ""
        if not raw:
            return ""
        try:
            jar = SimpleCookie()
            jar.load(raw)
            morsel = jar.get(COOKIE_NAME)
            return morsel.value if morsel is not None else ""
        except Exception:
            return ""

    def _request_authorized(self) -> bool:
        header = (self.headers.get("X-ZenCode-Mobile-Token") or "").strip()
        if header and hmac.compare_digest(header, self.server.access_token):
            return True
        cookie = self._cookie_token()
        if cookie and hmac.compare_digest(cookie, self.server.access_token):
            return True
        auth = (self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("basic "):
            try:
                decoded = base64.b64decode(auth.split(None, 1)[1]).decode("utf-8", "replace")
            except Exception:
                decoded = ""
            expected = f"opencode:{self.server.opencode_password}"
            if decoded and hmac.compare_digest(decoded, expected):
                return True
        return False

    def _send_bytes(
        self,
        code: int,
        ctype: str,
        payload: bytes,
        *,
        cache: str = "no-store",
        extra: list[tuple[str, str]] | None = None,
        head_only: bool = False,
    ) -> None:
        self.send_response(code)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra:
            for key, value in extra:
                self.send_header(key, value)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if not head_only:
            self.wfile.write(payload)
            with contextlib.suppress(Exception):
                self.wfile.flush()

    def _send_json(self, code: int, obj: Any, *, cache: str = "no-store", head_only: bool = False) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(
            code,
            "application/json; charset=utf-8",
            raw,
            cache=cache,
            head_only=head_only,
        )

    def _send_login_error(self, *, head_only: bool = False) -> None:
        html = (
            "<!doctype html><html lang='pt-BR'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>ZenCode Mobile</title>"
            "<body style='margin:0;background:#080808;color:#e8edf5;font:16px system-ui;"
            "display:grid;place-items:center;min-height:100vh'>"
            "<div style='max-width:420px;padding:24px;text-align:center'>"
            "<h1 style='font-size:20px'>Sessão não autenticada</h1>"
            "<p>Abra o ZenCode novamente para autenticar este navegador.</p>"
            "</div></body></html>"
        ).encode("utf-8")
        self._send_bytes(403, "text/html; charset=utf-8", html, head_only=head_only)

    def _unauthorized(self, *, head_only: bool = False) -> None:
        accept = (self.headers.get("Accept") or "").lower()
        if "text/html" in accept:
            html = (
                "<!doctype html><html lang='pt-BR'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>ZenCode Mobile</title>"
                "<body style='margin:0;background:#080808;color:#e8edf5;font:16px system-ui;"
                "display:grid;place-items:center;min-height:100vh'>"
                "<div style='max-width:420px;padding:24px;text-align:center'>"
                "<h1 style='font-size:20px'>ZenCode Mobile protegido</h1>"
                "<p>Abra o ZenCode novamente para autenticar este navegador.</p>"
                "</div></body></html>"
            ).encode("utf-8")
            self._send_bytes(401, "text/html; charset=utf-8", html, head_only=head_only)
        else:
            self._send_json(401, {"ok": False, "error": "unauthorized"}, head_only=head_only)

    def _send_bad_gateway(self, detail: str, *, head_only: bool = False) -> None:
        _write_log(f"proxy: upstream indisponível: {detail}", level="warn")
        self._send_json(502, {"ok": False, "error": "upstream_unavailable"}, head_only=head_only)

    def _is_navigation_request(self) -> bool:
        accept = (self.headers.get("Accept") or "").lower()
        if "text/html" in accept:
            return True
        parsed = urllib.parse.urlsplit(self.path)
        return parsed.path in ("/", "/index.html")

    def _send_starting_page(self, *, head_only: bool = False) -> None:
        html = (
            "<!doctype html><html lang='pt-BR'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta http-equiv='refresh' content='2'>"
            "<title>ZenCode</title>"
            "<body style='margin:0;background:#080808;color:#e8edf5;font:16px system-ui;"
            "display:grid;place-items:center;min-height:100vh'>"
            "<div style='max-width:420px;padding:24px;text-align:center'>"
            "<h1 style='font-size:20px'>Iniciando o OpenCode…</h1>"
            "<p>O ZenCode está subindo o OpenCode. Esta página recarrega sozinha.</p>"
            "</div></body></html>"
        ).encode("utf-8")
        self._send_bytes(
            503,
            "text/html; charset=utf-8",
            html,
            extra=[("Retry-After", "2")],
            head_only=head_only,
        )

    def _send_proxy_failure(self, exc: object, method: str, *, head_only: bool = False) -> None:
        if method in ("GET", "HEAD") and self._is_navigation_request():
            self._send_starting_page(head_only=head_only)
            return
        self._send_bad_gateway(str(exc), head_only=head_only)

    def _login_redirect(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        next_path = (qs.get("next") or ["/"])[0] or "/"
        if not next_path.startswith("/") or next_path.startswith("//"):
            next_path = "/"
        cookie = (
            f"{COOKIE_NAME}={self.server.access_token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000"
        )
        self.send_response(303)
        self.send_header("Set-Cookie", cookie)
        self.send_header("Location", next_path)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _icon_map(self) -> dict[str, tuple[str, str]]:
        return {
            "/__zencode/icon-192.png": ("icon-192.png", "image/png"),
            "/__zencode/icon-512.png": ("icon-512.png", "image/png"),
            "/__zencode/maskable-512.png": ("maskable-512.png", "image/png"),
            "/__zencode/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
            "/__zencode/favicon.ico": ("favicon.ico", "image/x-icon"),
            "/favicon.ico": ("favicon.ico", "image/x-icon"),
        }

    def _handle_local(self, method: str, *, head_only: bool = False) -> bool:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        if path == "/__zencode/login":
            qs = urllib.parse.parse_qs(parsed.query)
            tok = (qs.get("t") or [""])[0]
            if tok and hmac.compare_digest(tok, self.server.access_token):
                self._login_redirect()
            elif self._request_authorized():
                self._login_redirect()
            else:
                self._send_login_error(head_only=head_only)
            return True

        if path == "/__zencode/health":
            oc = check_opencode(self.config, self.server.opencode_password, timeout=0.4)
            self._send_json(
                200,
                {
                    "ok": True,
                    "service": "zencode-mobile",
                    "version": VERSION,
                    "mobile_port": self.server.mobile_port,
                    "opencode_port": self.config.opencode_port,
                    "daemon_port": self.config.daemon_port,
                    "opencode_ready": bool(oc.get("ok")),
                    "opencode_error": str(oc.get("error") or ""),
                },
                cache="no-store",
                head_only=head_only,
            )
            return True

        if path == "/__zencode/runtime/status":
            if not self._request_authorized():
                self._unauthorized(head_only=head_only)
                return True
            sup = self.server.supervisor
            oc = check_opencode(self.config, self.server.opencode_password, timeout=0.8)
            dm = check_daemon(self.config, self.server.daemon_token_value, timeout=0.8)
            owned = bool(
                sup is not None
                and (sup.opencode_owned or sup.daemon_owned or sup.config.manage_daemon)
            )
            payload = {
                "ok": True,
                "version": VERSION,
                "ready": bool(oc.get("ok") and dm.get("ok")),
                "restarting": bool(sup is not None and sup.restarting),
                "restart_supported": owned,
                "proxy": {
                    "ok": True,
                    "port": self.server.mobile_port,
                    "version": VERSION,
                },
                "opencode": oc,
                "daemon": dm,
            }
            self._send_json(200, payload, cache="no-store", head_only=head_only)
            return True

        if path == "/__zencode/runtime/restart":
            if not self._request_authorized():
                self._unauthorized(head_only=head_only)
                return True
            if method != "POST":
                self._send_json(405, {"ok": False, "error": "Use POST para reiniciar."}, head_only=head_only)
                return True
            sup = self.server.supervisor
            if sup is None:
                self._send_json(503, {"ok": False, "error": "Supervisor do runtime indisponível."}, head_only=head_only)
                return True
            started = sup.request_restart()
            self._send_json(
                200,
                {
                    "ok": True,
                    "started": started,
                    "message": "Reiniciando OpenCode e daemon do ZenCode…" if started else "Runtime já está reiniciando.",
                },
                head_only=head_only,
            )
            return True

        if path == "/__zencode/update/check":
            if not self._request_authorized():
                self._unauthorized(head_only=head_only)
                return True
            if method not in ("GET", "HEAD"):
                self._send_json(405, {"ok": False, "error": "Use GET para verificar atualização."}, head_only=head_only)
                return True
            result = check_apk_update()
            self._send_json(200, result, cache="no-store", head_only=head_only)
            return True

        if path in ("/site.webmanifest", "/__zencode/manifest.webmanifest"):
            raw = json.dumps(build_manifest(), ensure_ascii=False, indent=2).encode("utf-8")
            self._send_bytes(
                200,
                "application/manifest+json; charset=utf-8",
                raw,
                cache="no-cache",
                head_only=head_only,
            )
            return True

        if path == "/sw.js":
            raw = build_service_worker().encode("utf-8")
            self._send_bytes(
                200,
                "application/javascript; charset=utf-8",
                raw,
                cache="no-store",
                extra=[("Service-Worker-Allowed", "/")],
                head_only=head_only,
            )
            return True

        if path == "/__zencode/mobile.js":
            if not self._request_authorized():
                self._unauthorized(head_only=head_only)
                return True
            raw = build_loader_js(self.config, self.server.daemon_token_value).encode("utf-8")
            self._send_bytes(
                200,
                "application/javascript; charset=utf-8",
                raw,
                cache="no-store",
                head_only=head_only,
            )
            return True

        icon = self._icon_map().get(path)
        if icon is not None:
            filename, ctype = icon
            asset = _assets_mobile_dir() / filename
            try:
                raw = asset.read_bytes()
            except OSError:
                self._send_json(404, {"ok": False, "error": "asset_not_found"}, head_only=head_only)
                return True
            self._send_bytes(
                200,
                ctype,
                raw,
                cache="public, max-age=3600",
                head_only=head_only,
            )
            return True

        return False

    def _read_body(self) -> tuple[bytes, bool]:
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        if "chunked" in te:
            parts: list[bytes] = []
            while True:
                line = self.rfile.readline(65536)
                if not line:
                    break
                size_text = line.split(b";", 1)[0].strip()
                try:
                    size = int(size_text, 16)
                except ValueError:
                    break
                if size == 0:
                    while True:
                        trailer = self.rfile.readline(65536)
                        if not trailer or trailer in (b"\r\n", b"\n"):
                            break
                    break
                chunk = self.rfile.read(size)
                if not chunk:
                    break
                parts.append(chunk)
                self.rfile.read(2)
            return b"".join(parts), True
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            return b"", False
        try:
            length = int(raw_len)
        except ValueError:
            return b"", False
        if length <= 0:
            return b"", True
        return self.rfile.read(length), True

    def _upstream_headers(self) -> list[tuple[str, str]]:
        upstream_origin = self._upstream_origin()
        headers: list[tuple[str, str]] = []
        origin_present = False
        for key, value in self.headers.items():
            low = key.lower()
            if low in _STRIP_PROXY_REQUEST:
                if low == "origin":
                    origin_present = True
                continue
            if low == "cookie":
                cleaned = _strip_proxy_cookie(value)
                if cleaned:
                    headers.append(("Cookie", cleaned))
                continue
            headers.append((key, value))
        headers.append(("Host", f"{self.config.host}:{self.config.opencode_port}"))
        if origin_present:
            headers.append(("Origin", upstream_origin))
        headers.append(("Authorization", _basic_auth(self.server.opencode_password)))
        headers.append(("Accept-Encoding", "identity"))
        return headers

    def _rewrite_location(self, value: str) -> str:
        upstream_origin = self._upstream_origin()
        if value.startswith(upstream_origin):
            return self._public_origin() + value[len(upstream_origin):]
        return value

    def _send_upstream_headers(
        self,
        resp: http.client.HTTPResponse,
        *,
        skip: set[str],
        extra: list[tuple[str, str]] | None = None,
    ) -> None:
        for key, value in resp.getheaders():
            low = key.lower()
            if low in _HOP_BY_HOP or low in skip:
                continue
            if low in ("location", "content-location"):
                value = self._rewrite_location(value)
            self.send_header(key, value)
        if extra:
            for key, value in extra:
                self.send_header(key, value)

    def _proxy_request(self, method: str, *, head_only: bool = False) -> None:
        target = self.path
        if not target.startswith("/"):
            parsed = urllib.parse.urlsplit(target)
            target = parsed.path + (("?" + parsed.query) if parsed.query else "")
            if not target.startswith("/"):
                target = "/" + target
        body, has_body = self._read_body()
        upstream_headers = self._upstream_headers()
        headers_sent = False
        if method in ("GET", "HEAD") and self._is_navigation_request():
            deadline = time.monotonic() + _NAVIGATION_WAIT_S
            while time.monotonic() < deadline:
                if check_opencode(self.config, self.server.opencode_password, timeout=0.35).get("ok"):
                    break
                time.sleep(0.25)
        conn = http.client.HTTPConnection(
            self.config.host,
            self.config.opencode_port,
            timeout=_PROXY_TIMEOUT,
        )
        try:
            conn.putrequest(method, target, skip_host=True, skip_accept_encoding=True)
            for key, value in upstream_headers:
                conn.putheader(key, value)
            if has_body or method in ("POST", "PUT", "PATCH"):
                conn.putheader("Content-Length", str(len(body)))
            conn.endheaders(body if body else None)
            resp = conn.getresponse()
        except Exception as exc:
            with contextlib.suppress(Exception):
                conn.close()
            self._send_proxy_failure(exc, method, head_only=head_only)
            return

        try:
            ctype = (resp.getheader("Content-Type") or "").lower()
            is_html = ctype.startswith("text/html")
            if is_html and not head_only and resp.status not in (204, 304) and not (100 <= resp.status < 200):
                raw = resp.read()
                charset = "utf-8"
                match = re.search(r"charset=([^\s;]+)", ctype)
                if match:
                    charset = match.group(1).strip("\"'")
                try:
                    html = raw.decode(charset, "replace")
                except LookupError:
                    html = raw.decode("utf-8", "replace")
                out = inject_mobile_html(html, self.config).encode("utf-8")
                csp = augment_csp(resp.getheader("Content-Security-Policy") or "", self.config.daemon_origin)
                extra_headers: list[tuple[str, str]] = []
                if csp:
                    extra_headers.append(("Content-Security-Policy", csp))
                extra_headers.append(("Cache-Control", "no-store"))
                extra_headers.append(("Content-Length", str(len(out))))
                self.send_response(resp.status, resp.reason)
                self._send_upstream_headers(
                    resp,
                    skip={
                        "content-length",
                        "content-security-policy",
                        "content-encoding",
                        "etag",
                        "cache-control",
                        "x-frame-options",
                    },
                    extra=extra_headers,
                )
                headers_sent = True
                self.end_headers()
                self.wfile.write(out)
                with contextlib.suppress(Exception):
                    self.wfile.flush()
                return

            no_body = head_only or method == "HEAD" or resp.status in (204, 304) or (100 <= resp.status < 200)
            length_header = resp.getheader("Content-Length")
            if no_body:
                skip = {"content-length", "transfer-encoding"}
                extra: list[tuple[str, str]] = []
                if length_header is not None and resp.status not in (204, 304):
                    skip.discard("content-length")
                self.send_response(resp.status, resp.reason)
                self._send_upstream_headers(resp, skip=skip)
                headers_sent = True
                self.end_headers()
                return

            if length_header is not None:
                self.send_response(resp.status, resp.reason)
                self._send_upstream_headers(
                    resp,
                    skip={"content-length", "transfer-encoding"},
                    extra=[("Content-Length", length_header)],
                )
                headers_sent = True
                self.end_headers()
                while True:
                    chunk = resp.read1(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
                return

            self.send_response(resp.status, resp.reason)
            self._send_upstream_headers(
                resp,
                skip={"transfer-encoding"},
                extra=[("Transfer-Encoding", "chunked")],
            )
            headers_sent = True
            self.end_headers()
            while True:
                chunk = resp.read1(65536)
                if not chunk:
                    break
                self.wfile.write(f"{len(chunk):X}\r\n".encode("ascii") + chunk + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, http.client.IncompleteRead):
            self.close_connection = True
            if not headers_sent:
                _write_log(f"proxy: upstream encerrou antes dos headers ({method} {target})", level="warn")
        except Exception as exc:
            _write_log(f"proxy: erro ao encaminhar {method} {target}: {exc}", level="warn")
            self.close_connection = True
            if not headers_sent:
                with contextlib.suppress(Exception):
                    self._send_proxy_failure(exc, method, head_only=head_only)
        finally:
            with contextlib.suppress(Exception):
                conn.close()

    def _handle_upgrade(self) -> None:
        if not self._request_authorized():
            self._unauthorized()
            return
        upstream_origin = self._upstream_origin()
        lines = [f"{self.command} {self.path} HTTP/1.1"]
        for key, value in self.headers.items():
            low = key.lower()
            if low in _STRIP_UPGRADE_REQUEST:
                continue
            if low == "cookie":
                cleaned = _strip_proxy_cookie(value)
                if cleaned:
                    lines.append(f"Cookie: {cleaned}")
                continue
            lines.append(f"{key}: {value}")
        lines.append(f"Host: {self.config.host}:{self.config.opencode_port}")
        if self.headers.get("Origin"):
            lines.append(f"Origin: {upstream_origin}")
        lines.append(f"Authorization: {_basic_auth(self.server.opencode_password)}")
        lines.append("Accept-Encoding: identity")
        request_bytes = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1", "replace")
        try:
            upstream = socket.create_connection(
                (self.config.host, self.config.opencode_port),
                timeout=10.0,
            )
        except OSError as exc:
            self._send_bad_gateway(str(exc))
            return
        self.close_connection = True
        try:
            upstream.sendall(request_bytes)
            buf = b""
            while b"\r\n\r\n" not in buf:
                chunk = upstream.recv(4096)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > 131072:
                    break
            head, sep, rest = buf.partition(b"\r\n\r\n")
            if not sep:
                self._send_bad_gateway("upstream closed during upgrade")
                return
            self.connection.sendall(head + b"\r\n\r\n")
            if rest:
                self.connection.sendall(rest)
            sockets = [self.connection, upstream]
            while True:
                readable, _, _ = select.select(sockets, [], [], 30.0)
                if not readable:
                    continue
                for sock in readable:
                    data = sock.recv(65536)
                    if not data:
                        return
                    (upstream if sock is self.connection else self.connection).sendall(data)
        except Exception:
            pass
        finally:
            with contextlib.suppress(Exception):
                upstream.close()

    def _is_upgrade_request(self) -> bool:
        return bool((self.headers.get("Upgrade") or "").strip())

    def _dispatch_http(self, method: str, *, head_only: bool = False) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        if self._handle_local(method, head_only=head_only):
            return
        if not self._request_authorized():
            self._unauthorized(head_only=head_only)
            return
        if path.startswith("/__zencode/"):
            self._send_json(404, {"ok": False, "error": "not_found"}, head_only=head_only)
            return
        if method == "GET" and self._is_upgrade_request():
            self._handle_upgrade()
            return
        self._proxy_request(method, head_only=head_only)

    def do_GET(self) -> None:
        self._dispatch_http("GET")

    def do_HEAD(self) -> None:
        self._dispatch_http("HEAD", head_only=True)

    def do_POST(self) -> None:
        self._dispatch_http("POST")

    def do_PUT(self) -> None:
        self._dispatch_http("PUT")

    def do_PATCH(self) -> None:
        self._dispatch_http("PATCH")

    def do_DELETE(self) -> None:
        self._dispatch_http("DELETE")

    def do_OPTIONS(self) -> None:
        self._dispatch_http("OPTIONS")


def wait_ready(
    config: MobileConfig,
    *,
    timeout: float = 35.0,
    proc: subprocess.Popen[Any] | None = None,
) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        proxy_ok = check_proxy_health(config, timeout=0.6)
        if proxy_ok:
            # The supervisor creates these files as it starts, so re-read them
            # on every pass instead of caching an empty token from before spawn.
            pw = opencode_password(create=False)
            dt = daemon_token(create=False) if config.manage_daemon else ""
            oc_ok = check_opencode(config, pw, timeout=0.8).get("ok", False)
            daemon_ok = (not config.manage_daemon) or check_daemon(config, dt, timeout=0.8).get("ok", False)
            if oc_ok and daemon_ok:
                return True
        elif proc is not None and proc.poll() is not None:
            return False
        time.sleep(0.45)
    return False


def _tail(path: Path, limit: int = 1200) -> str:
    try:
        raw = path.read_bytes()
        return raw[-limit:].decode("utf-8", "replace").strip()
    except OSError:
        return ""


def _build_run_env(config: MobileConfig) -> dict[str, str]:
    env = os.environ.copy()
    env["ZENCODE_MOBILE_PORT"] = str(config.mobile_port)
    env["ZENCODE_MOBILE_OPENCODE_PORT"] = str(config.opencode_port)
    env["ZENCODE_DAEMON_PORT"] = str(config.daemon_port)
    if not config.manage_daemon:
        env["ZENCODE_MOBILE_NO_DAEMON"] = "1"
    else:
        env.pop("ZENCODE_MOBILE_NO_DAEMON", None)
    return env


def start_mobile(config: MobileConfig, *, wait_timeout: float = 60.0) -> tuple[bool, str]:
    if not config.opencode_cli:
        if zencode_platform.IS_APK:
            return False, "Runtime do ZenCode incompleto: OpenCode não encontrado. Reinstale o APK."
        return False, "OpenCode CLI não encontrado no PATH. Instale com: pkg install opencode"
    state = read_state()
    pid = state.get("supervisor_pid")
    already = _pid_is_supervisor(pid)
    if already and state:
        config = MobileConfig(
            mobile_port=int(state.get("mobile_port") or config.mobile_port),
            opencode_port=int(state.get("opencode_port") or config.opencode_port),
            daemon_port=int(state.get("daemon_port") or config.daemon_port),
            host=config.host,
            opencode_cli=config.opencode_cli,
            manage_daemon=bool(state.get("manage_daemon", config.manage_daemon)),
        )
    if not already:
        _mobile_dir_created()
        argv = [sys.executable, str(Path(__file__).resolve()), "run"]
        env = _build_run_env(config)
        try:
            proc = spawn_detached(argv, env=env)
        except OSError as exc:
            return False, f"falha ao iniciar supervisor: {exc}"
        ok = wait_ready(config, timeout=wait_timeout, proc=proc)
    else:
        proc = None
        ok = wait_ready(config, timeout=wait_timeout, proc=None)
    if ok:
        return True, "ZenCode Mobile ativo."
    detail = "ZenCode Mobile não ficou pronto no tempo esperado."
    log_tail = _tail(mobile_log_file())
    if log_tail:
        detail += "\nÚltimas linhas de " + str(mobile_log_file()) + ":\n" + log_tail
    return False, detail


def stop_mobile(*, timeout: float = 25.0) -> tuple[bool, str]:
    state = read_state()
    pid = state.get("supervisor_pid")
    if not _pid_is_supervisor(pid):
        with contextlib.suppress(OSError):
            state_file().unlink(missing_ok=True)
        return True, "ZenCode Mobile não está em execução."
    target = int(pid)
    try:
        os.kill(target, signal.SIGTERM)
    except ProcessLookupError:
        with contextlib.suppress(OSError):
            state_file().unlink(missing_ok=True)
        return True, "ZenCode Mobile não está em execução."
    except OSError as exc:
        return False, f"falha ao encerrar supervisor: {exc}"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(target):
            with contextlib.suppress(OSError):
                state_file().unlink(missing_ok=True)
            return True, "ZenCode Mobile encerrado."
        time.sleep(0.25)
    with contextlib.suppress(OSError):
        os.kill(target, signal.SIGKILL)
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and _pid_alive(target):
        time.sleep(0.1)
    with contextlib.suppress(OSError):
        state_file().unlink(missing_ok=True)
    return False, "Supervisor não encerrou em tempo; processos filhos podem precisar de limpeza manual."


def status_report(config: MobileConfig | None = None) -> dict[str, Any]:
    state = read_state()
    if config is None:
        config = MobileConfig.from_env(
            mobile_port=int(state["mobile_port"]) if state.get("mobile_port") else None,
            opencode_port=int(state["opencode_port"]) if state.get("opencode_port") else None,
            daemon_port=int(state["daemon_port"]) if state.get("daemon_port") else None,
            manage_daemon=bool(state.get("manage_daemon", True)) if state else None,
        )
    else:
        if state:
            config = MobileConfig(
                mobile_port=int(state.get("mobile_port") or config.mobile_port),
                opencode_port=int(state.get("opencode_port") or config.opencode_port),
                daemon_port=int(state.get("daemon_port") or config.daemon_port),
                host=config.host,
                opencode_cli=config.opencode_cli,
                manage_daemon=bool(state.get("manage_daemon", config.manage_daemon)),
            )
    spid = state.get("supervisor_pid")
    sup_alive = _pid_is_supervisor(spid)
    proxy_ok = check_proxy_health(config, timeout=0.8)
    oc = check_opencode(config, opencode_password(create=False), timeout=0.8)
    daemon = (
        check_daemon(config, daemon_token(create=False), timeout=0.8)
        if config.manage_daemon
        else {"ok": True, "disabled": True, "port": config.daemon_port}
    )
    ok = bool(sup_alive and proxy_ok and oc.get("ok") and daemon.get("ok"))
    return {
        "ok": ok,
        "supervisor": {"running": bool(sup_alive), "pid": spid if sup_alive else None},
        "proxy": {
            "running": bool(proxy_ok),
            "port": config.mobile_port,
            "url": f"http://{config.host}:{config.mobile_port}/",
        },
        "opencode": oc,
        "daemon": daemon,
        "state_file": str(state_file()),
        "log_file": str(mobile_log_file()),
        "config": config,
    }


def _report_human(report: dict[str, Any]) -> str:
    sup = report["supervisor"]
    proxy = report["proxy"]
    oc = report["opencode"]
    daemon = report["daemon"]
    lines = [f"ZenCode Mobile: {'ATIVO' if report['ok'] else 'PARADO/INCOMPLETO'}"]
    lines.append(
        f"  Supervisor: {'rodando' if sup['running'] else 'parado'}"
        + (f" (pid {sup['pid']})" if sup.get("pid") else "")
    )
    lines.append(
        f"  Proxy: http://127.0.0.1:{proxy['port']}/ ({'ok' if proxy['running'] else 'indisponível'})"
    )
    if oc.get("ok"):
        ver = f", v{oc['version']}" if oc.get("version") else ""
        lines.append(f"  OpenCode: porta {oc['port']} (ok{ver})")
    else:
        lines.append(f"  OpenCode: porta {oc['port']} ({oc.get('error', 'indisponível')})")
    if daemon.get("disabled"):
        lines.append("  Daemon ZenCode: desativado")
    elif daemon.get("ok"):
        lines.append(f"  Daemon ZenCode: porta {daemon['port']} (ok, v{daemon.get('version') or VERSION})")
    else:
        lines.append(f"  Daemon ZenCode: porta {daemon['port']} ({daemon.get('error', 'indisponível')})")
    lines.append(f"  Log: {report['log_file']}")
    return "\n".join(lines)


def open_mobile(config: MobileConfig | None = None) -> tuple[bool, str]:
    state = read_state()
    if config is None:
        config = MobileConfig.from_env(
            mobile_port=int(state["mobile_port"]) if state.get("mobile_port") else None,
            opencode_port=int(state["opencode_port"]) if state.get("opencode_port") else None,
            daemon_port=int(state["daemon_port"]) if state.get("daemon_port") else None,
            manage_daemon=bool(state.get("manage_daemon", True)) if state else None,
        )
    elif state:
        config = MobileConfig(
            mobile_port=int(state.get("mobile_port") or config.mobile_port),
            opencode_port=int(state.get("opencode_port") or config.opencode_port),
            daemon_port=int(state.get("daemon_port") or config.daemon_port),
            host=config.host,
            opencode_cli=config.opencode_cli,
            manage_daemon=bool(state.get("manage_daemon", config.manage_daemon)),
        )
    sup_pid = state.get("supervisor_pid")
    if not _pid_is_supervisor(sup_pid):
        ok, message = start_mobile(config)
        if not ok:
            return False, message
        state = read_state()
        if state:
            config = MobileConfig(
                mobile_port=int(state.get("mobile_port") or config.mobile_port),
                opencode_port=int(state.get("opencode_port") or config.opencode_port),
                daemon_port=int(state.get("daemon_port") or config.daemon_port),
                host=config.host,
                opencode_cli=config.opencode_cli,
                manage_daemon=bool(state.get("manage_daemon", config.manage_daemon)),
            )
    token = access_token(create=True)
    url = login_url(config, token)
    if zencode_platform.open_external_url(url):
        return True, f"Abrindo ZenCode Mobile em http://{config.host}:{config.mobile_port}/"
    return False, f"Abra no navegador: {url}"


def _cmd_start(args: argparse.Namespace) -> int:
    config = MobileConfig.from_env(
        mobile_port=args.port,
        opencode_port=args.opencode_port,
        daemon_port=args.daemon_port,
        manage_daemon=False if getattr(args, "no_daemon", False) else None,
    )
    ok, message = start_mobile(config, wait_timeout=args.timeout)
    print(message)
    if not ok:
        return 1
    print(f"URL: http://{config.host}:{config.mobile_port}/")
    print("Use: zencode-mobile open   (autentica o navegador e abre a PWA)")
    if getattr(args, "open", False):
        opened, open_message = open_mobile(config)
        print(open_message)
        if not opened and not zencode_platform.IS_APK:
            print("Dica: instale o termux-api para abrir o navegador automaticamente.")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    config = MobileConfig.from_env(
        mobile_port=args.port,
        opencode_port=args.opencode_port,
        daemon_port=args.daemon_port,
        manage_daemon=False if getattr(args, "no_daemon", False) else None,
    )
    supervisor = MobileSupervisor(config)
    return supervisor.run()


def _cmd_stop(args: argparse.Namespace) -> int:
    ok, message = stop_mobile()
    print(message)
    return 0 if ok else 1


def _cmd_status(args: argparse.Namespace) -> int:
    report = status_report()
    config = report.pop("config")
    if args.json:
        data = dict(report)
        data["config"] = {
            "mobile_port": config.mobile_port,
            "opencode_port": config.opencode_port,
            "daemon_port": config.daemon_port,
            "manage_daemon": config.manage_daemon,
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(_report_human(report))
    return 0 if report["ok"] else 1


def _cmd_open(args: argparse.Namespace) -> int:
    state = read_state()
    config = MobileConfig.from_env(
        mobile_port=int(state["mobile_port"]) if state.get("mobile_port") else None,
        opencode_port=int(state["opencode_port"]) if state.get("opencode_port") else None,
        daemon_port=int(state["daemon_port"]) if state.get("daemon_port") else None,
        manage_daemon=bool(state.get("manage_daemon", True)) if state else None,
    )
    ok, message = open_mobile(config)
    print(message)
    return 0 if ok else 1


def _cmd_url(args: argparse.Namespace) -> int:
    state = read_state()
    config = MobileConfig.from_env(
        mobile_port=int(state["mobile_port"]) if state.get("mobile_port") else None,
        opencode_port=int(state["opencode_port"]) if state.get("opencode_port") else None,
        daemon_port=int(state["daemon_port"]) if state.get("daemon_port") else None,
        manage_daemon=bool(state.get("manage_daemon", True)) if state else None,
    )
    if args.login:
        print(login_url(config, access_token(create=False) or access_token(create=True)))
    else:
        print(config.base_url)
    return 0


def _cmd_autostart(args: argparse.Namespace) -> int:
    action = args.action
    if zencode_platform.IS_APK:
        if action == "status":
            print("No APK, o início automático é controlado pelo Android.")
            return 0
        ok, message = set_autostart(action == "on", "")
        print(message)
        return 0 if ok else 1
    script = Path.home() / ".termux" / "boot" / "zencode-mobile"
    if action == "status":
        print("Autostart Termux ativo." if script.is_file() else "Autostart Termux desativado.")
        return 0
    if action == "off":
        ok, message = set_autostart(False, "")
        print(message)
        return 0 if ok else 1
    launcher = shutil.which("zencode-mobile")
    if launcher:
        target_cmd = f"{shlex.quote(launcher)} start"
    else:
        target_cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(Path(__file__).resolve()))} start"
    ok, message = set_autostart(True, target_cmd)
    print(message)
    if ok and not script.is_file():
        print("Aviso: não foi possível criar ~/.termux/boot/zencode-mobile; instale o Termux:Boot.")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="zencode-mobile", description="ZenCode Mobile para Android/Termux")
    sub = parser.add_subparsers(dest="command")

    def add_ports(p: argparse.ArgumentParser) -> None:
        p.add_argument("--port", type=int, default=None, help="porta do proxy mobile (padrão 41991)")
        p.add_argument("--opencode-port", type=int, default=None, help="porta interna do OpenCode (padrão 41989)")
        p.add_argument("--daemon-port", type=int, default=None, help="porta do daemon ZenCode (padrão 41990)")

    p_run = sub.add_parser("run", help="executa o supervisor em primeiro plano")
    add_ports(p_run)
    p_run.add_argument("--no-daemon", action="store_true", help="não inicia o daemon ZenCode")
    p_run.set_defaults(func=_cmd_run)

    p_start = sub.add_parser("start", help="inicia o supervisor em segundo plano")
    add_ports(p_start)
    p_start.add_argument("--open", action="store_true", help="abre o navegador após iniciar")
    p_start.add_argument("--no-daemon", action="store_true", help="não inicia o daemon ZenCode")
    p_start.add_argument("--timeout", type=float, default=60.0, help="tempo máximo de espera em segundos (padrão 60)")
    p_start.set_defaults(func=_cmd_start)

    p_stop = sub.add_parser("stop", help="encerra o ZenCode Mobile e os processos filhos gerenciados")
    p_stop.set_defaults(func=_cmd_stop)

    p_status = sub.add_parser("status", help="mostra o estado do ZenCode Mobile")
    p_status.add_argument("--json", action="store_true", help="saída em JSON")
    p_status.set_defaults(func=_cmd_status)

    p_open = sub.add_parser("open", help="autentica e abre a PWA no navegador")
    p_open.set_defaults(func=_cmd_open)

    p_url = sub.add_parser("url", help="mostra a URL local (ou o link de login)")
    p_url.add_argument("--login", action="store_true", help="inclui token de login (sensível)")
    p_url.set_defaults(func=_cmd_url)

    p_auto = sub.add_parser("autostart", help="configura o início automático")
    p_auto.add_argument("action", choices=("on", "off", "status"))
    p_auto.set_defaults(func=_cmd_autostart)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 2
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
