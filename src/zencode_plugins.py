"""ZenCode Plugin Manager: Vercel registry client, GitHub repo installer, and live JS/CSS bundle."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from typing import Any

from zencode_common import (
    LOGS_DIR,
    PLUGINS_DIR,
    REGISTRY_URLS,
    append_log,
    atomic_write_json,
    load_settings,
)
import zencode_platform

MAX_ZIP_BYTES = 15 * 1024 * 1024
MAX_ASSET_BYTES = 512 * 1024
MAX_PLUGIN_ASSET_BYTES = 8 * 1024 * 1024
ALLOWED_PERMISSIONS = frozenset({"ui.inject", "ui.network", "storage.read"})
_NATIVE_MARKERS = ("@opencode/plugin", "Plugin.define")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_LOCK = threading.RLock()
_STATE_FILE = PLUGINS_DIR / "_installed.json"


def _state_file() -> Path:
    return PLUGINS_DIR / "_installed.json"
_REGISTRY_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}


def _slugify(value: str) -> str:
    s = re.sub(r"[^a-z0-9_-]+", "-", str(value or "").strip().lower()).strip("-_")
    return s[:64] or "plugin"


def _load_installed() -> dict[str, dict[str, Any]]:
    try:
        state = _state_file()
        if state.is_file():
            raw = json.loads(state.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
    except (OSError, ValueError):
        pass
    return {}


_BUNDLE_LOCK = threading.Lock()
_BUNDLE_CACHE: dict[str, Any] = {"root": "", "stamp": None, "data": None}


def _bundle_stamp() -> tuple[int, int]:
    try:
        stat = _state_file().stat()
        return (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return (0, 0)


def _save_installed(data: dict[str, dict[str, Any]]) -> None:
    PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write_json(_state_file(), data)
    _BUNDLE_CACHE["data"] = None


def _http_get(url: str, timeout: float = 10.0, max_bytes: int = MAX_ZIP_BYTES) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "ZenCode/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("Arquivo excede o limite máximo de 15 MB.")
        return data


def fetch_registry(force: bool = False) -> dict[str, Any]:
    now = time.monotonic()
    if not force and _REGISTRY_CACHE["data"] is not None and (now - _REGISTRY_CACHE["ts"]) < 45.0:
        return dict(_REGISTRY_CACHE["data"])

    cfg_url = str(load_settings().get("registry_url") or "").strip()
    urls = [cfg_url] if cfg_url else []
    for u in REGISTRY_URLS:
        if u not in urls:
            urls.append(u)

    last_err = ""
    for url in urls:
        try:
            raw = _http_get(url, timeout=8.0, max_bytes=2 * 1024 * 1024)
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, dict) or parsed.get("schema") != 1 or not isinstance(parsed.get("plugins"), list):
                raise ValueError("Formato de registry inválido (esperado schema: 1).")
            out = {"ok": True, "source": url, "schema": 1, "plugins": parsed["plugins"]}
            _REGISTRY_CACHE["data"] = out
            _REGISTRY_CACHE["ts"] = now
            return dict(out)
        except Exception as exc:
            last_err = str(exc)
            continue
    return {"ok": False, "source": urls[0] if urls else "", "schema": 1, "plugins": [], "error": last_err or "Registry indisponível."}


def _repo_to_zip_url(repo_url: str, branch: str = "main") -> str:
    url = str(repo_url or "").strip().rstrip("/")
    if not url:
        raise ValueError("URL de repositório vazia.")
    if url.lower().endswith(".zip"):
        return url
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("https", "http"):
        raise ValueError("Apenas links HTTP/HTTPS são permitidos.")
    host = (parsed.hostname or "").lower()
    path = parsed.path.rstrip("/")
    if path.endswith(".git"):
        path = path[:-4]
    br = re.sub(r"[^A-Za-z0-9._/-]", "", str(branch or "main").strip()) or "main"
    if host in ("github.com", "www.github.com"):
        parts = [p for p in path.split("/") if p]
        if len(parts) < 2:
            raise ValueError("Link do GitHub inválido (esperado github.com/autor/repo).")
        return f"https://github.com/{parts[0]}/{parts[1]}/archive/refs/heads/{br}.zip"
    if host in ("gitlab.com", "www.gitlab.com"):
        parts = [p for p in path.split("/") if p]
        if len(parts) < 2:
            raise ValueError("Link do GitLab inválido.")
        repo_name = parts[-1]
        return f"https://gitlab.com/{'/'.join(parts)}/-/archive/{br}/{repo_name}-{br}.zip"
    raise ValueError("Informe um repositório GitHub/GitLab ou link direto .zip.")


def _safe_extract_zip(zip_bytes: bytes, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest.resolve()

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        infos = zf.infolist()
        if not infos:
            raise ValueError("Arquivo ZIP vazio.")
        # Detect single top-level wrapper folder (standard GitHub archive layout)
        top_dirs = {i.filename.split("/", 1)[0] for i in infos if "/" in i.filename}
        strip_prefix = (next(iter(top_dirs)) + "/") if len(top_dirs) == 1 else ""

        total = 0
        for info in infos:
            rel = info.filename
            if strip_prefix and rel.startswith(strip_prefix):
                rel = rel[len(strip_prefix):]
            if not rel or rel.endswith("/"):
                continue
            target = (dest / rel).resolve()
            if dest_resolved not in target.parents:
                raise ValueError("ZIP contém caminho inválido (path traversal bloqueado).")
            total += info.file_size
            if total > MAX_ZIP_BYTES * 2:
                raise ValueError("Conteúdo extraído excede o limite de segurança.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as out:
                shutil.copyfileobj(src, out)
    return dest


def _read_manifest(plugin_dir: Path, fallback: dict[str, Any]) -> dict[str, Any]:
    manifest: dict[str, Any] = {}
    for name in ("zencode.json", "kore.json", "manifest.json"):
        p = plugin_dir / name
        if p.is_file() and p.stat().st_size <= 65536:
            try:
                raw = json.loads(p.read_text(encoding="utf-8-sig"))
                if isinstance(raw, dict):
                    manifest = raw
                    break
            except (OSError, ValueError):
                pass
    pid = _slugify(manifest.get("id") or fallback.get("id") or plugin_dir.name)
    entry_js = str(manifest.get("entry_js") or ("index.js" if (plugin_dir / "index.js").is_file() else "")).strip()
    entry_css = str(manifest.get("entry_css") or ("style.css" if (plugin_dir / "style.css").is_file() else "")).strip()
    raw_perms = manifest.get("permissions")
    if raw_perms is None:
        perms = ["ui.inject"]
    elif isinstance(raw_perms, list):
        perms = [str(p).strip() for p in raw_perms if str(p).strip()]
        unknown = [p for p in perms if p not in ALLOWED_PERMISSIONS]
        if unknown:
            raise ValueError(
                f"Permissão desconhecida declarada no manifesto do plugin (zencode.json/kore.json): {', '.join(unknown)}. "
                f"Permitidas: {', '.join(sorted(ALLOWED_PERMISSIONS))}."
            )
    else:
        raise ValueError("Campo 'permissions' no manifesto do plugin deve ser uma lista.")
    return {
        "id": pid,
        "name": str(manifest.get("name") or fallback.get("name") or pid),
        "version": str(manifest.get("version") or fallback.get("version") or "1.0.0"),
        "author": str(manifest.get("author") or fallback.get("author") or "comunidade"),
        "description": str(manifest.get("description") or fallback.get("description") or ""),
        "category": str(manifest.get("category") or fallback.get("category") or "appearance"),
        "entry_js": entry_js,
        "entry_css": entry_css,
        "permissions": perms,
        "repo": str(fallback.get("repo") or manifest.get("repo") or ""),
        "branch": str(fallback.get("branch") or manifest.get("branch") or "main"),
    }


def _native_entry_file(directory: Path) -> Path | None:
    for name in ("index.js", "index.ts", "server.js", "server.ts"):
        candidate = directory / name
        try:
            if not candidate.is_file() or candidate.stat().st_size > MAX_ASSET_BYTES:
                continue
            text = candidate.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if any(marker in text for marker in _NATIVE_MARKERS):
            return candidate
    return None


def _find_native_plugin_dir(root: Path, pid: str) -> Path | None:
    candidates: list[Path] = [root / "plugin" / pid, root / "plugins" / pid]
    for base_name in ("plugin", "plugins"):
        base = root / base_name
        try:
            for child in sorted(base.iterdir()):
                if child.is_dir() and child not in candidates:
                    candidates.append(child)
        except OSError:
            pass
        if base.is_dir() and base not in candidates:
            candidates.append(base)
    if root.is_dir():
        candidates.append(root)
    for candidate in candidates:
        if _native_entry_file(candidate):
            return candidate
    return None


def _native_plugins_dir() -> Path:
    return zencode_platform.opencode_config_dir() / "plugin"


def _native_disabled_path(pid: str) -> Path:
    return PLUGINS_DIR / "_native_disabled" / pid


def _native_skills_dir() -> Path:
    return zencode_platform.opencode_config_dir() / "skills"


def _install_native_skills(root: Path, pid: str) -> list[str]:
    installed: list[str] = []
    skills_root = root / "skills"
    if not skills_root.is_dir():
        return installed
    dest_root = _native_skills_dir()
    try:
        children = sorted(skills_root.iterdir())
    except OSError:
        return installed
    for child in children:
        name = child.name
        if not _ID_RE.match(name) or not child.is_dir():
            continue
        if not (child / "SKILL.md").is_file():
            continue
        dest = dest_root / name
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        dest_root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(child, dest)
        installed.append(name)
    return installed


def _is_native_install(info: dict[str, Any]) -> bool:
    return bool(info.get("native"))

def _plugin_server_script(plugin_id: str) -> Path | None:
    pid = _slugify(plugin_id)
    if not _ID_RE.match(pid):
        return None
    plugin_dir = PLUGINS_DIR / pid
    try:
        root = plugin_dir.resolve()
        target = (plugin_dir / "server.py").resolve()
    except OSError:
        return None
    if root not in target.parents or not target.is_file():
        return None
    return target


def _server_pid_file(plugin_id: str) -> Path:
    return PLUGINS_DIR / plugin_id / "_server.pid"


def _server_log_file(plugin_id: str) -> Path:
    return LOGS_DIR / f"plugin-{plugin_id}-server.log"


def _read_pid(path: Path) -> int:
    try:
        value = int(path.read_text(encoding="utf-8").strip())
        return value if value > 1 else 0
    except (OSError, ValueError):
        return 0


def _pid_alive(pid: int) -> bool:
    if pid <= 1:
        return False
    if os.name == "nt":
        try:
            import ctypes

            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if handle:
                ctypes.windll.kernel32.CloseHandle(handle)
                return True
            return False
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _server_log_tail(plugin_id: str, lines: int = 8) -> list[str]:
    try:
        path = _server_log_file(plugin_id)
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
    except OSError:
        pass
    return []


def server_status(plugin_id: str) -> dict[str, Any]:
    pid = _slugify(plugin_id)
    with _LOCK:
        script = _plugin_server_script(pid)
        if script is None:
            return {
                "ok": False,
                "error": "Este plugin não possui um servidor server.py.",
                "id": pid,
                "available": False,
                "running": False,
                "pid": 0,
                "log": [],
            }
        proc_pid = _read_pid(_server_pid_file(pid))
        running = _pid_alive(proc_pid)
        if not running and proc_pid:
            _server_pid_file(pid).unlink(missing_ok=True)
            proc_pid = 0
        return {
            "ok": True,
            "id": pid,
            "available": True,
            "running": running,
            "pid": proc_pid if running else 0,
            "log": _server_log_tail(pid),
        }


def start_server(plugin_id: str) -> dict[str, Any]:
    pid = _slugify(plugin_id)
    with _LOCK:
        script = _plugin_server_script(pid)
        if script is None:
            return {"ok": False, "error": "Este plugin não possui um servidor server.py."}
        installed = _load_installed()
        info = installed.get(pid)
        if not info:
            return {"ok": False, "error": "Plugin não está instalado."}
        if not info.get("enabled", True):
            return {"ok": False, "error": "Ative o plugin antes de iniciar o servidor."}
        old_pid = _read_pid(_server_pid_file(pid))
        if _pid_alive(old_pid):
            status = server_status(pid)
            status["message"] = "Servidor já está em execução."
            return status
        log_path = _server_log_file(pid)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        kwargs: dict[str, Any] = dict(
            cwd=str(script.parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            close_fds=True,
            env=env,
        )
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            kwargs["start_new_session"] = True
        try:
            with open(log_path, "ab") as log_fp:
                log_fp.write(
                    f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} iniciando servidor do plugin {pid} ---\n".encode("utf-8")
                )
                log_fp.flush()
                kwargs["stdout"] = log_fp
                proc = subprocess.Popen([sys.executable, "-u", str(script)], **kwargs)
        except OSError as exc:
            return {"ok": False, "error": f"Não foi possível iniciar o servidor: {exc}"}
        _server_pid_file(pid).write_text(str(proc.pid), encoding="utf-8")
        time.sleep(0.5)
        if proc.poll() is not None:
            _server_pid_file(pid).unlink(missing_ok=True)
            return {
                "ok": False,
                "error": f"O servidor encerrou ao iniciar (código {proc.returncode}).",
                "id": pid,
                "available": True,
                "running": False,
                "pid": 0,
                "log": _server_log_tail(pid),
            }
        append_log(f"plugin server started: {pid} pid={proc.pid}")
        return {
            "ok": True,
            "id": pid,
            "available": True,
            "running": True,
            "pid": proc.pid,
            "log": _server_log_tail(pid),
            "message": "Servidor iniciado.",
        }


def stop_server(plugin_id: str) -> dict[str, Any]:
    pid = _slugify(plugin_id)
    with _LOCK:
        pid_file = _server_pid_file(pid)
        proc_pid = _read_pid(pid_file)
        if not _pid_alive(proc_pid):
            pid_file.unlink(missing_ok=True)
            status = server_status(pid)
            status["message"] = "Servidor já estava parado."
            return status
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc_pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
            else:
                os.kill(proc_pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except Exception as exc:
            return {"ok": False, "error": f"Falha ao parar o servidor: {exc}"}
        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline and _pid_alive(proc_pid):
            time.sleep(0.1)
        if _pid_alive(proc_pid) and os.name != "nt":
            try:
                os.kill(proc_pid, signal.SIGKILL)
            except OSError:
                pass
            time.sleep(0.2)
        pid_file.unlink(missing_ok=True)
        append_log(f"plugin server stopped: {pid} pid={proc_pid}")
        status = server_status(pid)
        status["ok"] = not status.get("running", False)
        status["message"] = "Servidor parado."
        return status


def restart_server(plugin_id: str) -> dict[str, Any]:
    stop_server(plugin_id)
    time.sleep(0.15)
    return start_server(plugin_id)




def _compatible(info: dict[str, Any], pid: str) -> bool:
    if _is_native_install(info):
        return True
    return bool(info.get("entry_js") or info.get("entry_css") or (PLUGINS_DIR / pid / "index.js").is_file())


def install_from_repo(repo: str, branch: str = "main", meta: dict[str, Any] | None = None) -> dict[str, Any]:
    meta = dict(meta or {})
    zip_url = _repo_to_zip_url(repo, branch)
    zip_bytes = _http_get(zip_url, timeout=20.0)
    pid = _slugify(meta.get("id") or Path(urllib.parse.urlparse(repo).path).stem)
    if not _ID_RE.match(pid):
        raise ValueError("ID de plugin inválido.")

    with _LOCK:
        stop_server(pid)
        target = PLUGINS_DIR / pid
        _safe_extract_zip(zip_bytes, target)
        try:
            info = _read_manifest(target, {**meta, "id": pid, "repo": repo, "branch": branch})
        except Exception:
            shutil.rmtree(target, ignore_errors=True)
            raise
        ui_entry = str(info.get("entry_js") or "")
        root_native = _native_entry_file(target) is not None
        native_dir = None if (ui_entry and not root_native) else _find_native_plugin_dir(target, pid)
        if native_dir is None and (not info.get("entry_js") and not info.get("entry_css")):
            shutil.rmtree(target, ignore_errors=True)
            raise ValueError(
                "Este repositório não contém um plugin compatível com o ZenCode "
                "(index.js/style.css ou manifesto zencode.json/kore.json) nem um plugin nativo "
                "do OpenCode no formato atual (@opencode/plugin/Plugin.define)."
            )
        info["id"] = pid
        info["enabled"] = True
        info["installed_at"] = int(time.time())
        installed_skills: list[str] = []
        if native_dir is not None:
            dest = _native_plugins_dir() / pid
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            _native_plugins_dir().mkdir(parents=True, exist_ok=True)
            shutil.copytree(native_dir, dest)
            disabled = _native_disabled_path(pid)
            if disabled.exists():
                shutil.rmtree(disabled, ignore_errors=True)
            installed_skills = _install_native_skills(target, pid)
            info["native"] = True
            info["entry_js"] = ""
            info["entry_css"] = ""
            info["installed_skills"] = installed_skills
        installed = _load_installed()
        installed[pid] = info
        _save_installed(installed)
        if native_dir is not None:
            append_log(f"installed native OpenCode plugin {pid} v{info['version']} from {repo}@{branch}")
        else:
            append_log(f"installed plugin {pid} v{info['version']} from {repo}@{branch}")
        return {"ok": True, "plugin": info, "native": native_dir is not None}


def set_enabled(plugin_id: str, enabled: bool) -> dict[str, Any]:
    pid = _slugify(plugin_id)
    with _LOCK:
        installed = _load_installed()
        if pid not in installed:
            return {"ok": False, "error": "Plugin não está instalado."}
        info = installed[pid]
        if not enabled:
            stop_server(pid)
        if _is_native_install(info):
            dest = _native_plugins_dir() / pid
            disabled = _native_disabled_path(pid)
            if enabled:
                if not dest.is_dir():
                    if not disabled.is_dir():
                        return {"ok": False, "error": "Arquivos do plugin nativo não encontrados. Reinstale o plugin."}
                    _native_plugins_dir().mkdir(parents=True, exist_ok=True)
                    shutil.move(str(disabled), str(dest))
            elif dest.is_dir():
                disabled.parent.mkdir(parents=True, exist_ok=True)
                if disabled.exists():
                    shutil.rmtree(disabled, ignore_errors=True)
                shutil.move(str(dest), str(disabled))
        info["enabled"] = bool(enabled)
        _save_installed(installed)
        append_log(f"plugin {pid} enabled={bool(enabled)}")
        return {"ok": True, "plugin": info}


def uninstall(plugin_id: str) -> dict[str, Any]:
    pid = _slugify(plugin_id)
    with _LOCK:
        installed = _load_installed()
        info = installed.pop(pid, None) or {}
        stop_server(pid)
        _save_installed(installed)
        target = PLUGINS_DIR / pid
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        if _is_native_install(info):
            dest = _native_plugins_dir() / pid
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            disabled = _native_disabled_path(pid)
            if disabled.exists():
                shutil.rmtree(disabled, ignore_errors=True)
            skills_root = _native_skills_dir()
            for name in info.get("installed_skills") or []:
                if isinstance(name, str) and _ID_RE.match(name):
                    skill_dir = skills_root / name
                    if skill_dir.is_dir():
                        shutil.rmtree(skill_dir, ignore_errors=True)
        append_log(f"uninstalled plugin {pid}")
        return {"ok": True, "id": pid}


def catalog(force: bool = False) -> dict[str, Any]:
    reg = fetch_registry(force=force)
    with _LOCK:
        installed = _load_installed()

    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p in reg.get("plugins", []):
        if not isinstance(p, dict):
            continue
        pid = _slugify(p.get("id") or p.get("name") or "")
        if not pid:
            continue
        seen.add(pid)
        inst = installed.get(pid)
        item = {
            "id": pid,
            "name": str(p.get("name") or pid),
            "author": str(p.get("author") or "comunidade"),
            "description": str(p.get("description") or ""),
            "category": str(p.get("category") or "appearance"),
            "repo": str(p.get("repo") or ""),
            "branch": str(p.get("branch") or "main"),
            "version": str(p.get("version") or "1.0.0"),
            "installed": bool(inst),
            "enabled": bool(inst and inst.get("enabled", True)),
            "installed_version": str(inst.get("version") or "") if inst else "",
        }
        if inst:
            item["compatible"] = _compatible(inst, pid)
            item["native"] = _is_native_install(inst)
            item["server"] = _plugin_server_script(pid) is not None
        items.append(item)

    # Include locally/custom-installed plugins not currently in remote registry
    for pid, inst in installed.items():
        if pid in seen:
            continue
        items.append({
            "id": pid,
            "name": str(inst.get("name") or pid),
            "author": str(inst.get("author") or "local"),
            "description": str(inst.get("description") or ""),
            "category": str(inst.get("category") or "appearance"),
            "repo": str(inst.get("repo") or ""),
            "branch": str(inst.get("branch") or "main"),
            "version": str(inst.get("version") or "1.0.0"),
            "installed": True,
            "enabled": bool(inst.get("enabled", True)),
            "installed_version": str(inst.get("version") or "1.0.0"),
            "compatible": _compatible(inst, pid),
            "native": _is_native_install(inst),
            "server": _plugin_server_script(pid) is not None,
        })

    return {
        "ok": True,
        "registry_ok": bool(reg.get("ok")),
        "registry_error": str(reg.get("error") or ""),
        "source": str(reg.get("source") or ""),
        "plugins": items,
    }


def _read_plugin_file(plugin_dir: Path, rel: str) -> str:
    if not rel:
        return ""
    p = (plugin_dir / rel).resolve()
    root = plugin_dir.resolve()
    if root not in p.parents or not p.is_file() or p.stat().st_size > MAX_ASSET_BYTES:
        return ""
    try:
        return p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


_PLUGIN_ASSET_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".mp3": "audio/mpeg",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}


def read_asset(plugin_id: str, rel: str) -> tuple[bytes, str]:
    """Read a static asset from an installed plugin (used by runtime plugins such as kore-imgui)."""
    pid = _slugify(plugin_id)
    if not _ID_RE.match(pid):
        raise ValueError("ID de plugin inválido.")
    with _LOCK:
        installed = _load_installed()
    if pid not in installed:
        raise FileNotFoundError("Plugin não instalado.")
    pdir = PLUGINS_DIR / pid
    if not pdir.is_dir():
        raise FileNotFoundError("Diretório do plugin não encontrado.")
    rel = str(rel or "").strip().replace("\\", "/")
    if not rel or rel.startswith("/") or "\x00" in rel:
        raise ValueError("Caminho de asset inválido.")
    root = pdir.resolve()
    target = (pdir / rel).resolve()
    if root not in target.parents:
        raise ValueError("Caminho de asset inválido.")
    if not target.is_file():
        raise FileNotFoundError("Asset não encontrado.")
    size = target.stat().st_size
    if size > MAX_PLUGIN_ASSET_BYTES:
        raise OverflowError("Asset excede o limite de 8 MB.")
    ctype = _PLUGIN_ASSET_TYPES.get(target.suffix.lower(), "application/octet-stream")
    return target.read_bytes(), ctype


def _refresh_plugin_info(pid: str, info: dict[str, Any]) -> dict[str, Any]:
    """Re-read the on-disk manifest so older installs regain kore.json metadata/permissions."""
    pdir = PLUGINS_DIR / pid
    if not pdir.is_dir():
        return info
    try:
        fresh = _read_manifest(pdir, {**info, "id": pid})
    except Exception:
        return info
    merged = dict(info)
    for key in ("name", "version", "author", "description", "category", "entry_js", "entry_css", "permissions", "repo", "branch"):
        value = fresh.get(key)
        if key in ("entry_js", "entry_css", "permissions"):
            if value:
                merged[key] = value
        elif value and not merged.get(key):
            merged[key] = value
    if _is_native_install(merged):
        merged["entry_js"] = ""
        merged["entry_css"] = ""
    return merged


def active_bundle(known_revision: str = "", force: bool = False) -> dict[str, Any]:
    """Return CSS and JS payloads for all enabled plugins plus a revision hash."""
    global _BUNDLE_CACHE
    root = str(PLUGINS_DIR)
    stamp = _bundle_stamp()
    known = str(known_revision or "").strip()
    if not force:
        cached = _BUNDLE_CACHE.get("data")
        if _BUNDLE_CACHE.get("root") == root and _BUNDLE_CACHE.get("stamp") == stamp and isinstance(cached, dict):
            if known and cached.get("revision") == known:
                return {"ok": True, "revision": known, "changed": False}
            return cached
    with _BUNDLE_LOCK:
        cached = _BUNDLE_CACHE.get("data")
        if not force and _BUNDLE_CACHE.get("root") == root and _BUNDLE_CACHE.get("stamp") == stamp and isinstance(cached, dict):
            if known and cached.get("revision") == known:
                return {"ok": True, "revision": known, "changed": False}
            return cached
        with _LOCK:
            installed = _load_installed()
        css_parts: list[str] = []
        scripts: list[dict[str, str]] = []
        plugins: list[dict[str, Any]] = []
        for pid, raw_info in sorted(installed.items()):
            pdir = PLUGINS_DIR / pid
            if not pdir.is_dir():
                continue
            info = _refresh_plugin_info(pid, raw_info)
            enabled = bool(info.get("enabled", True))
            perms = info.get("permissions") if isinstance(info.get("permissions"), list) else ["ui.inject"]
            entry_js = str(info.get("entry_js") or "")
            entry_css = str(info.get("entry_css") or "")
            plugins.append({
                "id": pid,
                "name": str(info.get("name") or pid),
                "version": str(info.get("version") or "1.0.0"),
                "author": str(info.get("author") or "comunidade"),
                "description": str(info.get("description") or ""),
                "category": str(info.get("category") or "appearance"),
                "entry_js": entry_js,
                "entry_css": entry_css,
                "permissions": perms,
                "enabled": enabled,
                "installed": True,
                "compatible": _compatible(info, pid),
                "native": _is_native_install(info),
                "server": _plugin_server_script(pid) is not None,
                "repo": str(info.get("repo") or ""),
            })
            if not enabled:
                continue
            css = _read_plugin_file(pdir, entry_css)
            js = _read_plugin_file(pdir, entry_js)
            if css:
                css_parts.append(f"/* plugin:{pid} */\n{css}")
            if js:
                scripts.append({"id": pid, "name": str(info.get("name") or pid), "js": js, "permissions": perms})
        combined_css = "\n\n".join(css_parts)
        rev_src = combined_css + json.dumps(scripts, sort_keys=True)
        revision = hashlib.sha256(rev_src.encode("utf-8")).hexdigest()[:16]
        result = {"ok": True, "revision": revision, "css": combined_css, "scripts": scripts, "plugins": plugins}
        _BUNDLE_CACHE = {"root": root, "stamp": _bundle_stamp(), "data": result}
        if not force and known and known == revision:
            return {"ok": True, "revision": revision, "changed": False}
        return result
