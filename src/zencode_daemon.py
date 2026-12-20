"""ZenCode background daemon: local HTTP bridge (127.0.0.1:41990) for UI, Network, Themes, Usage, Media & Plugins."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ctypes
import hashlib
import hmac
import json
import mimetypes
import os
import re
from pathlib import Path
import sys
import threading
import time
import urllib.parse
from typing import Any

import chat_handoff
import zencode_agents
import zencode_backup
import zencode_asar
import zencode_dev
import zencode_files
import zencode_skills
import zencode_studio
import zencode_platform
from zencode_common import (
    DAEMON_HOST,
    DAEMON_PORT,
    ZENCODE_DIR,
    VERSION,
    append_log,
    brand_name,
    daemon_launch_command,
    daemon_token,
    ensure_dirs,
    zencode_launch_argv,
    load_settings,
    save_settings,
    set_windows_autostart,
    spawn_detached,
)
from zencode_network import ZenCodeNetworkEngine, ensure_workers_running
import zencode_plugins
import zencode_providers
from zencode_ui_js import build_zencode_bundle_js
import opennexus_gateway
import opennexus_impersonate
import opennexus_memory
import opennexus_spotify
import opennexus_themes
import opennexus_usage
import ouc_migrate
import warp_aether
import warp_embedded
import win_job

_DAEMON_MUTEX_NAME = "Local\\ZenCode-Daemon"
_ERROR_ALREADY_EXISTS = 183
_ALLOWED_ORIGIN_SCHEMES = ("file://", "app://", "oc://", "opencode://", "tauri://")


def _origin_allowed(origin: str) -> bool:
    """Accept the desktop WebViews plus loopback HTTP origins (mobile PWA/proxy)."""
    low = (origin or "").strip().lower()
    if not low:
        return True
    if low == "null" or low.startswith(_ALLOWED_ORIGIN_SCHEMES):
        return True
    try:
        parsed = urllib.parse.urlsplit(low)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and parsed.hostname in ("127.0.0.1", "localhost")

_NET = ZenCodeNetworkEngine()
_bundle_lock = threading.Lock()
_bundle_cache: tuple[bytes, str] | None = None


def _bundle_with_etag() -> tuple[bytes, str]:
    """Build the 250 KB UI bundle once; reloads are answered with an ETag/304."""
    global _bundle_cache
    if _bundle_cache is None:
        with _bundle_lock:
            if _bundle_cache is None:
                raw = build_zencode_bundle_js().encode("utf-8")
                _bundle_cache = (raw, hashlib.sha256(raw).hexdigest())
    return _bundle_cache


_HANDOFF_ERRORS = {
    "that chat isn't in OpenCode's database": "Essa conversa ainda não está salva no banco do OpenCode.",
    "that chat is archived": "Essa conversa está arquivada e não pode ser continuada.",
    "OpenCode CLI not found": "CLI do OpenCode não encontrada neste aparelho.",
    "couldn't read that chat": "Não foi possível ler o histórico dessa conversa.",
    "that chat's folder doesn't exist any more": "A pasta original dessa conversa não existe mais.",
    "can't write the log file": "Não foi possível gravar o arquivo de log do handoff.",
}


def _handoff_error(note: str) -> str:
    raw = str(note or "").strip()
    if raw in _HANDOFF_ERRORS:
        return _HANDOFF_ERRORS[raw]
    if raw.startswith("OpenCode didn't open the new chat"):
        suffix = raw[len("OpenCode didn't open the new chat"):].strip()
        return "O OpenCode não abriu a nova conversa a tempo." + (f" {suffix}" if suffix else "")
    if raw.startswith("couldn't start OpenCode:"):
        detail = raw.split(":", 1)[1].strip()
        return f"Não foi possível iniciar o OpenCode: {detail}"
    return "Não foi possível continuar a conversa em um novo chat."


def _dispatch_dev(body: dict[str, Any]) -> dict[str, Any]:
    action = str(body.get("action") or "").strip().lower()
    directory = str(body.get("directory") or body.get("dir") or body.get("path") or "").strip()
    if action == "dna.detect":
        dna = zencode_dev.detect_project_dna(directory)
        return {"ok": True, "dna": dna, "context": zencode_dev.format_project_dna_context(dna), "directory": dna["directory"]}
    if action == "dna.save":
        dna = zencode_dev.save_dna_updates(directory, body)
        return {"ok": True, "dna": dna, "context": zencode_dev.format_project_dna_context(dna), "directory": dna["directory"]}
    if action == "tm.create":
        checkpoint, checkpoints = zencode_dev.create_checkpoint(
            directory,
            str(body.get("label") or ""),
            session_id=str(body.get("session_id") or ""),
            message_id=str(body.get("message_id") or ""),
        )
        return {"ok": True, "checkpoint": checkpoint, "checkpoints": checkpoints, "directory": checkpoint["directory"]}
    if action == "tm.restore":
        checkpoint, checkpoints, restored = zencode_dev.restore_checkpoint(directory, str(body.get("id") or ""))
        return {"ok": True, "checkpoint": checkpoint, "checkpoints": checkpoints, "restored": restored}
    if action == "tm.delete":
        checkpoints = zencode_dev.remove_checkpoint(directory, str(body.get("id") or ""))
        return {"ok": True, "checkpoints": checkpoints}
    if action == "term.analyze":
        output = str(body.get("output") or body.get("text") or "")
        command = str(body.get("command") or body.get("cmd") or "").strip()[:500]
        exit_code = body.get("exit_code", body.get("exitCode"))
        try:
            code_value = int(exit_code) if exit_code is not None and str(exit_code).strip() != "" else None
        except (TypeError, ValueError):
            code_value = None
        diagnostic = zencode_dev.analyze_terminal_error(output)
        prompt = zencode_dev.build_autofix_prompt(diagnostic, command, code_value) if diagnostic else ""
        return {"ok": True, "diagnostic": diagnostic, "prompt": prompt, "command": command, "exit_code": code_value}
    if action == "bug.save":
        recording, bugs = zencode_dev.save_bug(
            directory,
            str(body.get("title") or ""),
            notes=str(body.get("notes") or ""),
            url=str(body.get("url") or ""),
            steps=body.get("steps"),
            logs=body.get("logs"),
            screenshots=body.get("screenshots"),
        )
        return {"ok": True, "bug": recording, "bugs": bugs, "prompt": zencode_dev.build_bug_report_prompt(recording)}
    if action == "bug.report":
        resolved = zencode_dev.resolve_project(directory)
        bug_id = str(body.get("id") or "").strip()
        recording = next((r for r in zencode_dev.list_bug_recordings(resolved) if r.get("id") == bug_id), None)
        if recording is None:
            raise zencode_dev.DevError("Registro de bug não encontrado.")
        return {"ok": True, "bug": recording, "prompt": zencode_dev.build_bug_report_prompt(recording)}
    if action == "bug.delete":
        bugs = zencode_dev.remove_bug_recording(directory, str(body.get("id") or ""))
        return {"ok": True, "bugs": bugs}
    if action == "overnight.list":
        queue = zencode_dev.load_overnight_queue(directory)
        return {"ok": True, "overnight": queue, "report": zencode_dev.format_overnight_report(queue)}
    if action == "overnight.add":
        task, queue = zencode_dev.add_overnight_task(
            directory, str(body.get("title") or ""), str(body.get("prompt") or ""),
            test_command=str(body.get("test_command") or body.get("testCommand") or ""),
        )
        return {"ok": True, "task": task, "overnight": queue, "report": zencode_dev.format_overnight_report(queue)}
    if action == "overnight.update":
        task, queue = zencode_dev.update_overnight_task(directory, str(body.get("id") or ""), body)
        return {"ok": True, "task": task, "overnight": queue, "report": zencode_dev.format_overnight_report(queue)}
    if action == "overnight.remove":
        queue = zencode_dev.remove_overnight_task(directory, str(body.get("id") or ""))
        return {"ok": True, "overnight": queue, "report": zencode_dev.format_overnight_report(queue)}
    if action == "overnight.clear":
        queue = zencode_dev.clear_overnight(directory)
        return {"ok": True, "overnight": queue, "report": zencode_dev.format_overnight_report(queue)}
    if action == "overnight.report":
        queue = zencode_dev.load_overnight_queue(directory)
        return {"ok": True, "overnight": queue, "report": zencode_dev.format_overnight_report(queue)}
    raise zencode_dev.DevError(f"Ação desconhecida do Code Dev: {action or 'vazia'}")


class _ZenCodeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    _cached_token: str | None = None

    @classmethod
    def _token(cls) -> str:
        if not cls._cached_token:
            cls._cached_token = daemon_token(create=True)
        return cls._cached_token

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def _origin_ok(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if host:
            host_only = host.split(":", 1)[0]
            if host_only not in ("127.0.0.1", "localhost"):
                return False
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True
        return _origin_allowed(origin)

    def _authorized(self, qs: dict[str, list[str]] | None = None) -> bool:
        expected = self._token()
        hdr = (self.headers.get("X-ZenCode-Token") or "").strip()
        if hdr and hmac.compare_digest(hdr, expected):
            return True
        if qs:
            qt = ((qs.get("t") or [""])[0] or "").strip()
            if qt and hmac.compare_digest(qt, expected):
                return True
        return False

    def _cors_headers(self, cache: str = "no-store") -> None:
        origin = (self.headers.get("Origin") or "").strip()
        if origin and _origin_allowed(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-OpenNexus, X-ZenCode, X-ZenCode-Token")
        self.send_header("Cache-Control", cache)

    def _send_bytes(self, code: int, ctype: str, payload: bytes, headers: dict[str, str] | None = None) -> None:
        self.send_response(code)
        self._cors_headers()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, code: int, obj: Any) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(code, "application/json; charset=utf-8", raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 36 * 1024 * 1024:
            return {}
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}

    def do_OPTIONS(self) -> None:
        if not self._origin_ok():
            return self._send_json(403, {"ok": False, "error": "Origem ou Host não autorizado."})
        self.send_response(204)
        self._cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        if not self._origin_ok():
            return self._send_json(403, {"ok": False, "error": "Origem ou Host não autorizado."})
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/health":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            return self._send_json(200, {"ok": True, "product": "ZenCode", "version": VERSION})
        if path == "/zencode.js":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            js, digest = _bundle_with_etag()
            etag = '"' + digest + '"'
            if hmac.compare_digest((self.headers.get("If-None-Match") or "").strip(), etag):
                self.send_response(304)
                self._cors_headers("no-cache")
                self.send_header("ETag", etag)
                self.end_headers()
                return
            self.send_response(200)
            self._cors_headers("no-cache")
            self.send_header("ETag", etag)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(js)))
            self.end_headers()
            self.wfile.write(js)
        if path == "/appearance":
            rev = (qs.get("rev") or [""])[0]
            return self._send_json(200, opennexus_themes.appearance(rev))
        if path in ("/wallpaper/image", "/themes/wallpaper"):
            result = opennexus_themes.wallpaper_bytes()
            raw, mime = result if result else (None, None)
            if not raw:
                return self._send_json(404, {"ok": False})
            return self._send_bytes(200, mime or "application/octet-stream", raw)
        if path == "/themes/state":
            rev = (qs.get("revision") or qs.get("rev") or [""])[0]
            return self._send_json(200, opennexus_themes.appearance(rev))
        if path == "/themes/ascii_scenes.js":
            # Compatibilidade com bundles em cache: o engine atual vem em /zencode.js.
            return self._send_bytes(
                200, "application/javascript; charset=utf-8", opennexus_themes.ascii_scenes_bytes()
            )
        if path == "/usage/stats":
            force = (qs.get("force") or [""])[0] == "1"
            return self._send_json(200, opennexus_usage.stats(force=force))
        if path == "/spotify/state":
            return self._send_json(200, opennexus_spotify.dispatch("state", {
                "refresh": (qs.get("refresh") or [""])[0] == "1",
                "source": (qs.get("source") or ["auto"])[0],
            }))
        if path == "/api/themes":
            return self._send_json(200, opennexus_themes.catalog_state())
        if path == "/api/status":
            force = (qs.get("refresh") or [""])[0] == "1"
            gw = opennexus_gateway.status()
            gw["impersonate_available"] = bool(opennexus_impersonate.is_available())
            return self._send_json(200, {
                "ok": True,
                "version": VERSION,
                "network": _NET.status(refresh_ip=force),
                "gateway": gw,
                "settings": load_settings(),
                "asar": zencode_asar.status(),
                "warp_embedded": warp_embedded.status(),
                "warp_aether": warp_aether.status(),
            })
        if path == "/api/warp-embedded":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            return self._send_json(200, warp_embedded.status())
        if path == "/api/warp-aether":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            return self._send_json(200, warp_aether.status())
        if path == "/api/memory":
            req_key = ((qs.get("key") or [""])[0] or "").strip() or None
            return self._send_json(200, opennexus_memory.listing(active_key=req_key))
        if path == "/api/gateway":
            gw = opennexus_gateway.status()
            gw["impersonate_available"] = bool(opennexus_impersonate.is_available())
            return self._send_json(200, gw)
        if path == "/api/logs":
            return self._send_json(200, _NET.recent_logs())
        if path == "/api/doctor":
            return self._send_json(200, _NET.run_doctor())
        if path == "/api/selftest":
            return self._send_json(200, zencode_asar.run_selftest())
        if path == "/api/plugins":
            force = (qs.get("force") or [""])[0] == "1"
            return self._send_json(200, zencode_plugins.catalog(force=force))
        if path == "/api/plugins/server":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            pid = ((qs.get("id") or [""])[0] or "").strip()
            res = zencode_plugins.server_status(pid)
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/plugins/bundle":
            force = (qs.get("force") or [""])[0] == "1"
            known = "" if force else (qs.get("known") or qs.get("revision") or [""])[0]
            return self._send_json(200, zencode_plugins.active_bundle(known_revision=known, force=force))
        if path == "/api/plugins/asset":
            plugin_id = ((qs.get("id") or [""])[0] or "").strip()
            rel = ((qs.get("path") or [""])[0] or "").strip()
            try:
                raw, ctype = zencode_plugins.read_asset(plugin_id, rel)
            except FileNotFoundError as exc:
                return self._send_json(404, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            except OverflowError as exc:
                return self._send_json(413, {"ok": False, "error": str(exc)})
            return self._send_bytes(200, ctype, raw, {"X-Content-Type-Options": "nosniff"})
        if path == "/api/providers":
            return self._send_json(200, zencode_providers.status())
        if path == "/api/agents":
            return self._send_json(200, {
                "ok": True,
                "agents": zencode_agents.list_agents(),
                "dir": str(zencode_agents.agents_dir()),
            })
        if path == "/api/agents/detail":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            agent_id = ((qs.get("id") or [""])[0] or "").strip()
            try:
                agent = zencode_agents.get_agent(agent_id)
            except FileNotFoundError as exc:
                return self._send_json(404, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            return self._send_json(200, {"ok": True, "agent": agent})
        if path == "/api/files":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            return self._send_json(200, zencode_files.state())
        if path == "/api/files/download":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            name = ((qs.get("name") or [""])[0] or "").strip()
            try:
                raw, info = zencode_files.read_bytes(name)
            except FileNotFoundError:
                return self._send_json(404, {"ok": False, "error": "Arquivo não encontrado."})
            except OverflowError as exc:
                return self._send_json(413, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            ctype = mimetypes.guess_type(info["name"])[0] or "application/octet-stream"
            quoted = urllib.parse.quote(info["name"], safe="")
            headers = {
                "Content-Disposition": f"attachment; filename=\"download\"; filename*=UTF-8''{quoted}",
                "X-Content-Type-Options": "nosniff",
            }
            return self._send_bytes(200, ctype, raw, headers)
        if path == "/api/backup/export":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            try:
                raw = zencode_backup.build_backup_bytes()
            except Exception as exc:
                append_log(f"falha ao gerar backup: {exc}", level="warn")
                return self._send_json(500, {"ok": False, "error": f"Não foi possível gerar o backup: {exc}"})
            name = re.sub(r"[^A-Za-z0-9._-]+", "-", ((qs.get("name") or ["zencode-backup.zip"])[0] or "")).strip("-")
            if not name.lower().endswith(".zip"):
                name = (name or "zencode-backup") + ".zip"
            quoted = urllib.parse.quote(name, safe="")
            headers = {
                "Content-Disposition": f"attachment; filename=\"backup.zip\"; filename*=UTF-8''{quoted}",
                "X-Content-Type-Options": "nosniff",
            }
            return self._send_bytes(200, "application/zip", raw, headers)
        if path == "/api/diagnostics":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            data = zencode_backup.build_diagnostics()
            try:
                data["network_logs"] = _NET.recent_logs(120)
            except Exception as exc:
                data["network_logs"] = {"error": str(exc)}
            return self._send_json(200, data)
        if path == "/api/diagnostics/export":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            data = zencode_backup.build_diagnostics()
            try:
                data["network_logs"] = _NET.recent_logs(120)
            except Exception as exc:
                data["network_logs"] = {"error": str(exc)}
            raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            name = re.sub(r"[^A-Za-z0-9._-]+", "-", ((qs.get("name") or ["zencode-diagnostico.json"])[0] or "")).strip("-")
            if not name.lower().endswith(".json"):
                name = (name or "zencode-diagnostico") + ".json"
            quoted = urllib.parse.quote(name, safe="")
            headers = {
                "Content-Disposition": f"attachment; filename=\"diagnostico.json\"; filename*=UTF-8''{quoted}",
                "X-Content-Type-Options": "nosniff",
            }
            return self._send_bytes(200, "application/json; charset=utf-8", raw, headers)
        if path == "/api/skills":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            return self._send_json(200, zencode_skills.state())
        if path == "/api/skills/detail":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            name = ((qs.get("name") or [""])[0] or "").strip()
            try:
                return self._send_json(200, zencode_skills.detail(name))
            except zencode_skills.SkillError as exc:
                return self._send_json(404, {"ok": False, "error": str(exc)})
        if path == "/api/studio":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            return self._send_json(200, zencode_studio.state())
        if path == "/api/dev":
            if not self._authorized(qs):
                return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
            directory = ((qs.get("dir") or [""])[0] or "").strip()
            try:
                return self._send_json(200, zencode_dev.project_state(directory))
            except zencode_dev.DevError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
        return self._send_json(404, {"ok": False, "error": "Rota não encontrada."})

    def do_POST(self) -> None:
        if not self._origin_ok():
            return self._send_json(403, {"ok": False, "error": "Origem ou Host não autorizado."})
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        if not self._authorized(qs):
            return self._send_json(403, {"ok": False, "error": "Token ausente ou inválido."})
        if path == "/api/files/upload":
            name = ((qs.get("name") or [""])[0] or "").strip()
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except (TypeError, ValueError):
                length = -1
            if length < 0:
                return self._send_json(400, {"ok": False, "error": "Tamanho do arquivo inválido."})
            if length > zencode_files.MAX_UPLOAD_BYTES:
                self.close_connection = True
                return self._send_json(
                    413,
                    {
                        "ok": False,
                        "error": f"Arquivo maior que {zencode_files.MAX_UPLOAD_BYTES // (1024 * 1024)} MiB.",
                    },
                )
            try:
                saved = zencode_files.save_stream(self.rfile, name, length)
            except OverflowError as exc:
                self.close_connection = True
                return self._send_json(413, {"ok": False, "error": str(exc)})
            except IsADirectoryError as exc:
                return self._send_json(409, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            except OSError as exc:
                append_log(f"falha ao salvar upload: {exc}", level="error")
                return self._send_json(500, {"ok": False, "error": "Não foi possível salvar o arquivo."})
            append_log(f"arquivo enviado pelo ZenCode: {saved.get('name')}")
            return self._send_json(200, {"ok": True, "file": saved, "files": zencode_files.list_files()})
        if path == "/api/backup/restore":
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except (TypeError, ValueError):
                length = -1
            if length <= 0:
                return self._send_json(400, {"ok": False, "error": "Arquivo de backup vazio."})
            if length > zencode_backup.MAX_BACKUP_BYTES:
                self.close_connection = True
                return self._send_json(413, {"ok": False, "error": "Backup maior que 64 MiB."})
            raw = self.rfile.read(length)
            try:
                res = zencode_backup.restore_backup_bytes(raw)
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            except Exception as exc:
                append_log(f"falha ao restaurar backup: {exc}", level="warn")
                return self._send_json(500, {"ok": False, "error": f"Não foi possível restaurar o backup: {exc}"})
            append_log(
                f"backup restaurado: agentes={res.get('agents', 0)} skills={res.get('skills', 0)} plugins={res.get('plugins', 0)}"
            )
            return self._send_json(200, res)
        try:
            body = self._read_json()
        except Exception:
            return self._send_json(400, {"ok": False, "error": "JSON inválido."})

        if path == "/api/files/delete":
            try:
                deleted = zencode_files.delete_file(str(body.get("name") or ""))
            except IsADirectoryError as exc:
                return self._send_json(409, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            except OSError:
                return self._send_json(500, {"ok": False, "error": "Não foi possível remover o arquivo."})
            return self._send_json(200, {"ok": True, "deleted": deleted, "files": zencode_files.list_files()})
        if path == "/spotify/action":
            res = opennexus_spotify.dispatch(str(body.get("action") or "state"), body.get("payload"))
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/rotate":
            res = _NET.rotate_now(
                reason=str(body.get("reason") or ""),
                session_id=str(body.get("session_id") or body.get("sessionId") or ""),
            )
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/shutdown":
            srv = getattr(self, "server", None)
            if srv is not None:
                threading.Thread(target=srv.shutdown, name="zencode-shutdown", daemon=True).start()
            return self._send_json(200, {"ok": True, "message": "Encerrando daemon ZenCode para atualização."})
        if path == "/api/heal-warp":
            res = _NET.heal_warp()
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/warp-embedded":
            act = str(body.get("action") or "status").strip().lower()
            if act == "start":
                res = warp_embedded.start()
                return self._send_json(200 if res.get("ok") else 400, {**res, "status": warp_embedded.status()})
            if act == "stop":
                res = warp_embedded.stop()
                return self._send_json(200 if res.get("ok") else 400, {**res, "status": warp_embedded.status()})
            if act == "rotate":
                res = warp_embedded.rotate()
                return self._send_json(200 if res.get("ok") else 400, {**res, "status": warp_embedded.status()})
            if act == "status":
                return self._send_json(200, {"ok": True, **warp_embedded.status()})
            return self._send_json(400, {"ok": False, "error": f"Ação desconhecida: {act}"})
        if path == "/api/warp-aether":
            act = str(body.get("action") or "status").strip().lower()
            if act == "start":
                res = warp_aether.start(tier=body.get("tier"), slot=body.get("slot"))
                return self._send_json(200 if res.get("ok") else 400, {**res, "status": warp_aether.status()})
            if act == "stop":
                res = warp_aether.stop()
                return self._send_json(200 if res.get("ok") else 400, {**res, "status": warp_aether.status()})
            if act == "rotate":
                res = warp_aether.rotate(reprovision=bool(body.get("reprovision", False)))
                return self._send_json(200 if res.get("ok") else 400, {**res, "status": warp_aether.status()})
            if act == "status":
                return self._send_json(200, {"ok": True, **warp_aether.status()})
            return self._send_json(400, {"ok": False, "error": f"Ação desconhecida: {act}"})
        if path == "/api/memory":
            act = str(body.get("action") or "").strip().lower()
            key = str(body.get("key") or "global").strip() or "global"
            if act == "add":
                name = str(body.get("name") or key).strip() or key
                mpath = str(body.get("path") or "").strip()
                res = opennexus_memory.add(key, name, mpath, str(body.get("text") or ""), source="ui")
                return self._send_json(200 if res.get("ok") else 400, res)
            if act == "delete":
                try:
                    idx = int(body.get("index"))
                except (TypeError, ValueError):
                    return self._send_json(400, {"ok": False, "error": "Índice inválido."})
                res = opennexus_memory.delete(key, idx)
                return self._send_json(200 if res.get("ok") else 400, res)
            if act == "clear_project":
                res = opennexus_memory.clear(key)
                return self._send_json(200 if res.get("ok") else 400, res)
            if act == "clear_all":
                res = opennexus_memory.clear(None)
                return self._send_json(200 if res.get("ok") else 400, res)
            return self._send_json(400, {"ok": False, "error": f"Ação de memória desconhecida: {act}"})
        if path == "/api/network":
            st = _NET.update_options(body)
            return self._send_json(200, {"ok": True, "network": st})
        if path == "/api/gateway":
            act = str(body.get("action") or "status")
            if act == "start":
                save_settings({"gateway_enabled": True})
                res = opennexus_gateway.start_for_mode()
                res["impersonate_available"] = bool(opennexus_impersonate.is_available())
                return self._send_json(200 if res.get("ok") else 400, res)
            if act == "stop":
                save_settings({"gateway_enabled": False})
                res = opennexus_gateway.stop_for_mode()
                return self._send_json(200, res)
            if act == "clear_cooldowns":
                opennexus_gateway.clear_cooldowns()
                return self._send_json(200, opennexus_gateway.status())
            if act == "reset_session":
                sid = str(body.get("session_id") or "").strip()
                ident = opennexus_gateway.reset_session(sid)
                return self._send_json(200, {"ok": True, "identity": ident, "gateway": opennexus_gateway.status()})
            if act == "probe_quota":
                model = str(body.get("model") or "").strip() or None
                force = bool(body.get("force", False))
                res = opennexus_gateway.probe_quota(model=model, force=force)
                return self._send_json(200, res)
            return self._send_json(200, opennexus_gateway.status())
        if path == "/api/agents":
            try:
                agent = zencode_agents.create_agent(
                    str(body.get("name") or ""),
                    body.get("prompt") if isinstance(body.get("prompt"), str) else "",
                    mode=str(body.get("mode") or "primary"),
                )
            except FileExistsError as exc:
                return self._send_json(409, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            append_log(f"agente criado pelo {brand_name()}: {agent['id']}")
            return self._send_json(200, {"ok": True, "agent": agent})
        if path == "/api/agents/update":
            try:
                agent = zencode_agents.update_agent(
                    str(body.get("id") or ""),
                    body.get("prompt") if isinstance(body.get("prompt"), str) else "",
                    mode=body.get("mode") if "mode" in body else None,
                    description=body.get("description") if "description" in body else None,
                )
            except FileNotFoundError as exc:
                return self._send_json(404, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            append_log(f"agente atualizado pelo {brand_name()}: {agent['id']}")
            return self._send_json(200, {"ok": True, "agent": agent})
        if path == "/api/agents/delete":
            try:
                res = zencode_agents.delete_agent(str(body.get("id") or ""))
            except FileNotFoundError as exc:
                return self._send_json(404, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            append_log(f"agente excluído pelo {brand_name()}: {res['id']}")
            return self._send_json(200, {"ok": True, "deleted": res})
        if path == "/api/providers":
            act = str(body.get("action") or "status").strip().lower()
            provider_id = str(body.get("id") or "").strip()
            if act == "clear_key":
                res = zencode_providers.clear_key(provider_id)
            elif act == "set_key":
                res = zencode_providers.set_key(provider_id, str(body.get("key") or ""))
            elif act == "test":
                res = zencode_providers.test_provider(provider_id)
            elif act == "ensure":
                res = zencode_providers.ensure_all()
            else:
                res = zencode_providers.status()
            return self._send_json(200 if res.get("ok", True) else 400, res)
        if path == "/api/settings":
            updated = save_settings(body)
            if "start_with_windows" in body:
                set_windows_autostart(bool(updated["start_with_windows"]), daemon_launch_command())
            if "gateway_enabled" in body:
                try:
                    if updated.get("gateway_enabled"):
                        opennexus_gateway.start_for_mode()
                    else:
                        opennexus_gateway.stop_for_mode()
                except Exception as exc:
                    append_log(f"gateway toggle via settings error: {exc}", level="warn")
            _NET.update_options(body)
            android_policy = None
            if "full_access" in body:
                try:
                    import zencode_mobile

                    _changed, android_policy = zencode_mobile.ensure_android_policy()
                    append_log(
                        f"modo controle total {'ativado' if updated.get('full_access') else 'desativado'}: {android_policy}",
                        level="info" if android_policy == "ok" else "warn",
                    )
                except Exception as exc:
                    android_policy = f"erro: {exc}"
                    append_log(f"falha ao aplicar modo controle total: {exc}", level="warn")
            payload = {"ok": True, "settings": updated}
            if android_policy is not None:
                payload["android_policy"] = android_policy
            return self._send_json(200, payload)
        if path == "/api/themes/select":
            res = opennexus_themes.select(str(body.get("id") or "ascii:galaxy"))
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/themes/custom":
            res = opennexus_themes.set_custom(body)
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/themes/ascii":
            res = opennexus_themes.set_ascii_opts(body)
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/themes/prism":
            res = opennexus_themes.save_prism(body)
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/themes/wallpaper":
            if body.get("data_url"):
                res = opennexus_themes.save_wallpaper_data_url(str(body.get("data_url")), str(body.get("name") or "wallpaper.png"))
            else:
                res = opennexus_themes.set_wallpaper(body)
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/themes/wallpaper-clear":
            res = opennexus_themes.clear_wallpaper()
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/plugins/server":
            pid = str(body.get("id") or "").strip()
            act = str(body.get("action") or "status").strip().lower()
            if act == "start":
                res = zencode_plugins.start_server(pid)
            elif act == "stop":
                res = zencode_plugins.stop_server(pid)
            elif act == "restart":
                res = zencode_plugins.restart_server(pid)
            else:
                res = zencode_plugins.server_status(pid)
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/plugins/install":
            try:
                res = zencode_plugins.install_from_repo(
                    repo=str(body.get("repo") or ""),
                    branch=str(body.get("branch") or "main"),
                    meta=body.get("meta") if isinstance(body.get("meta"), dict) else None,
                )
                return self._send_json(200, res)
            except Exception as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
        if path == "/api/plugins/toggle":
            res = zencode_plugins.set_enabled(str(body.get("id") or ""), bool(body.get("enabled", True)))
            return self._send_json(200 if res.get("ok") else 400, res)
        if path == "/api/plugins/uninstall":
            res = zencode_plugins.uninstall(str(body.get("id") or ""))
            return self._send_json(200, res)
        if path == "/api/plugins/audit":
            pid = str(body.get("plugin_id") or body.get("id") or "unknown")[:80]
            perm = str(body.get("permission") or "")[:40]
            detail = str(body.get("detail") or "")[:240]
            append_log(
                f"plugin permission blocked: plugin={pid} perm={perm} detail={detail}",
                level="warn",
            )
            return self._send_json(200, {"ok": True})
        if path == "/api/open-url":
            url = str(body.get("url") or "").strip()
            if url.startswith(("https://", "http://")):
                if zencode_platform.open_external_url(url):
                    return self._send_json(200, {"ok": True})
                return self._send_json(500, {"ok": False, "error": "Não foi possível abrir a URL no dispositivo."})
            return self._send_json(400, {"ok": False, "error": "URL inválida."})
        if path == "/api/uninstall":
            if zencode_platform.IS_APK:
                return self._send_json(400, {"ok": False, "error": "Indisponível no APK."})
            spawn_detached(zencode_launch_argv("--uninstall", "--wait"))
            return self._send_json(200, {"ok": True, "message": "Desinstalação agendada: o OpenCode será fechado e restaurado ao original."})
        if path == "/api/skills/install":
            try:
                res = zencode_skills.install(str(body.get("name") or ""))
            except zencode_skills.SkillError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            append_log(f"skill instalada: {res.get('name')}")
            return self._send_json(200, {**res, **zencode_skills.state()})
        if path == "/api/skills/uninstall":
            try:
                res = zencode_skills.uninstall(str(body.get("name") or ""))
            except zencode_skills.SkillError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            append_log(f"skill removida: {res.get('name')}")
            return self._send_json(200, {**res, **zencode_skills.state()})
        if path in ("/api/handoff/continue", "/api/continuar"):
            sid = str(body.get("session_id") or body.get("sessionId") or body.get("session") or "").strip()
            if not re.fullmatch(r"ses_[A-Za-z0-9]+", sid):
                return self._send_json(400, {"ok": False, "error": "Conversa inválida para continuar."})
            if not chat_handoff.AVAILABLE:
                return self._send_json(503, {"ok": False, "error": "Continuar em novo chat está desativado nas configurações."})
            try:
                new_sid, note = chat_handoff.move_to_new_chat(sid)
            except Exception as exc:
                append_log(f"falha no handoff manual: {exc}", level="warn")
                return self._send_json(500, {"ok": False, "error": "Falha ao continuar a conversa em um novo chat."})
            if not new_sid:
                friendly = _handoff_error(note)
                append_log(f"handoff manual recusado: {note}")
                return self._send_json(400, {"ok": False, "error": friendly, "code": note})
            message = (
                "Esta conversa já foi continuada em outro chat."
                if note == "already moved"
                else "Nova conversa criada com todo o contexto desta."
            )
            append_log(f"handoff manual: {sid} -> {new_sid}")
            return self._send_json(200, {
                "ok": True,
                "old_session_id": sid,
                "new_session_id": new_sid,
                "note": note,
                "message": message,
            })
        if path == "/api/studio/export":
            try:
                res = zencode_studio.export_document(
                    str(body.get("format") or ""),
                    str(body.get("title") or ""),
                    str(body.get("content") or ""),
                    filename=str(body.get("filename") or ""),
                    sheet=str(body.get("sheet") or "Dados"),
                    theme=str(body.get("theme") or "dark"),
                    rows=body.get("rows"),
                    deck=body.get("deck"),
                )
            except ValueError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            except OverflowError as exc:
                return self._send_json(413, {"ok": False, "error": str(exc)})
            except OSError:
                append_log("falha ao gerar arquivo no Code Studio", level="error")
                return self._send_json(500, {"ok": False, "error": "Não foi possível salvar o arquivo no workspace."})
            append_log(f"studio exportou: {res.get('name')} ({res.get('format')})")
            return self._send_json(200, res)
        if path == "/api/studio/extract":
            try:
                res = zencode_studio.extract_document(str(body.get("name") or ""))
            except FileNotFoundError:
                return self._send_json(404, {"ok": False, "error": "Arquivo não encontrado no workspace."})
            except (ValueError, UnicodeDecodeError) as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            except OSError:
                return self._send_json(500, {"ok": False, "error": "Não foi possível ler o arquivo."})
            return self._send_json(200, res)
        if path == "/api/dev":
            try:
                res = _dispatch_dev(body)
            except zencode_dev.DevError as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            except (ValueError, TypeError) as exc:
                return self._send_json(400, {"ok": False, "error": str(exc) or "Dados inválidos."})
            return self._send_json(200, res)
        return self._send_json(404, {"ok": False, "error": "Rota não encontrada."})


def _acquire_daemon_mutex() -> int | None:
    """Single-instance guard: Win32 mutex on Windows, exclusive flock on Linux.

    Returns a handle (Windows handle int or lock file fd) if newly owned, else None.
    """
    if os.name != "nt":
        import fcntl
        lock_path = ZENCODE_DIR / "run" / "daemon.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return None
        os.ftruncate(fd, 0)
        os.write(fd, str(os.getpid()).encode())
        return fd
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_bool
    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, False, _DAEMON_MUTEX_NAME)
    err = ctypes.get_last_error()
    if not handle:
        return None
    if err == _ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return None
    return int(handle)


def _release_daemon_mutex(handle: int | None) -> None:
    if handle is None:
        return
    if os.name != "nt":
        try:
            os.close(handle)
        except OSError:
            pass
        return
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_bool
        kernel32.CloseHandle(ctypes.c_void_p(handle))
    except Exception:
        pass


def run_daemon() -> int:
    ensure_dirs()
    try:
        zencode_providers.ensure_all()
    except Exception as exc:
        append_log(f"providers init error: {exc}", level="warn")
    mutex = _acquire_daemon_mutex()
    if mutex is None:
        append_log("daemon already running (mutex Local\\ZenCode-Daemon held); exiting", level="info")
        return 0
    server: ThreadingHTTPServer | None = None
    try:
        try:
            ouc_migrate.migrate_legacy_egress_from_settings()
        except Exception as exc:
            append_log(f"legacy egress migration error: {exc}", level="warn")
        _NET.start()

        # Watchdog: o keeper (:41987) pode morrer (ex.: túnel WARP isolado cai).
        # Sem isso, o lane fica fora para sempre — só o boot do daemon recriaria
        # os workers. Reavalia a cada 15s; ensure_workers_running é idempotente.
        def _workers_watchdog() -> None:
            while True:
                time.sleep(15)
                try:
                    ensure_workers_running()
                except Exception as exc:  # noqa: BLE001
                    append_log(f"workers watchdog error: {exc}", level="warn")

        threading.Thread(target=_workers_watchdog, daemon=True, name="zencode-workers-watchdog").start()
        try:
            if load_settings().get("gateway_enabled"):
                opennexus_gateway.start_for_mode()
            else:
                opennexus_gateway.unregister_provider()
        except Exception as exc:
            append_log(f"gateway startup sync error: {exc}", level="warn")
        try:
            server = ThreadingHTTPServer((DAEMON_HOST, DAEMON_PORT), _ZenCodeHandler)
        except OSError as exc:
            append_log(f"daemon already running or port {DAEMON_PORT} busy: {exc}", level="warn")
            return 0
            append_log(f"{brand_name()} daemon v{VERSION} listening on http://{DAEMON_HOST}:{DAEMON_PORT}")
        try:
            server.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            pass
    finally:
        try:
            win_job.terminate_all()
        except Exception:
            pass
        try:
            opennexus_gateway.stop()
        except Exception:
            pass
        try:
            import zencode_bridge
            zencode_bridge.stop()
        except Exception:
            pass
        try:
            warp_aether.stop()
        except Exception:
            pass
        try:
            warp_embedded.stop()
        except Exception:
            pass
        try:
            _NET.stop()
        except Exception:
            pass
        if server is not None:
            try:
                server.server_close()
            except Exception:
                pass
        _release_daemon_mutex(mutex)
    return 0


if __name__ == "__main__":
    raise SystemExit(run_daemon())
