"""Backup and diagnostics helpers for ZenCode settings, agents, skills and plugins."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import platform as _platform
import shutil
import sys
import time
from typing import Any
import zipfile

import zencode_agents
import zencode_common
import zencode_platform
import zencode_plugins
import zencode_skills

SCHEMA = 1
MAX_BACKUP_BYTES = 64 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 128 * 1024 * 1024
MAX_ENTRIES = 3000
MAX_FILE_BYTES = 16 * 1024 * 1024
_SKIP_NAMES = frozenset({"_server.pid", "server.log", "_server.log"})
_SKIP_DIRS = frozenset({"__pycache__", ".git", "node_modules"})


def _safe_rel(name: str) -> str | None:
    raw = str(name or "").replace("\\", "/").strip()
    if not raw or raw.startswith("/") or "\x00" in raw:
        return None
    parts = [p for p in raw.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        return None
    return "/".join(parts)


def _add_file(zf: zipfile.ZipFile, path: Path, arcname: str, budget: dict[str, int]) -> bool:
    try:
        if path.is_symlink() or not path.is_file():
            return False
        size = path.stat().st_size
    except OSError:
        return False
    if size > MAX_FILE_BYTES or budget["remaining"] < size:
        return False
    try:
        zf.write(path, arcname)
    except OSError:
        return False
    budget["remaining"] -= size
    return True


def _add_tree(zf: zipfile.ZipFile, root: Path, prefix: str, budget: dict[str, int]) -> int:
    if not root.is_dir():
        return 0
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for filename in sorted(filenames):
            if filename in _SKIP_NAMES:
                continue
            source = Path(dirpath) / filename
            rel = source.relative_to(root).as_posix()
            if _safe_rel(rel) is None:
                continue
            if _add_file(zf, source, f"{prefix}/{rel}", budget):
                count += 1
    return count


def build_backup_bytes() -> bytes:
    settings = zencode_common.load_settings()
    installed = zencode_plugins._load_installed()
    manifest = {
        "schema": SCHEMA,
        "app": "ZenCode",
        "version": zencode_common.VERSION,
        "created_at": int(time.time()),
        "settings": True,
        "plugins_meta": installed,
    }
    budget = {"remaining": MAX_BACKUP_BYTES - 2 * 1024 * 1024}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        zf.writestr("settings.json", json.dumps(settings, ensure_ascii=False, indent=2))
        manifest["agents"] = _add_tree(zf, zencode_agents.agents_dir(), "agents", budget)
        manifest["skills"] = _add_tree(zf, zencode_skills.skills_dir(), "skills", budget)
        plugin_files = 0
        native_dirs = 0
        for pid, info in installed.items():
            if not isinstance(info, dict):
                continue
            plugin_files += _add_tree(zf, zencode_plugins.PLUGINS_DIR / pid, f"plugins/{pid}", budget)
            if zencode_plugins._is_native_install(info):
                if info.get("enabled", True):
                    native_dirs += _add_tree(
                        zf, zencode_plugins._native_plugins_dir() / pid, f"native_plugins/{pid}", budget
                    )
                else:
                    native_dirs += _add_tree(
                        zf, zencode_plugins._native_disabled_path(pid), f"native_disabled/{pid}", budget
                    )
        manifest["plugin_dirs"] = len(installed)
        manifest["plugin_files"] = plugin_files
        manifest["native_plugin_files"] = native_dirs
        manifest["files"] = sum(1 for _ in zf.infolist()) + 2
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return buf.getvalue()


def _write_relative(root: Path, rel: str, data: bytes) -> None:
    dest = (root / rel).resolve()
    base = root.resolve()
    if base != dest and base not in dest.parents:
        raise ValueError("Caminho inválido dentro do backup.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)


def restore_backup_bytes(raw: bytes) -> dict[str, Any]:
    if not raw or len(raw) > MAX_BACKUP_BYTES:
        raise ValueError("Backup vazio ou maior que 64 MiB.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise ValueError("Arquivo de backup inválido (esperado .zip do ZenCode).") from exc
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > MAX_ENTRIES:
            raise ValueError("Backup com arquivos demais.")
        if sum(max(0, i.file_size) for i in infos) > MAX_UNCOMPRESSED_BYTES:
            raise ValueError("Backup descompactado excede o limite de 128 MiB.")
        names = {}
        for info in infos:
            rel = _safe_rel(info.filename)
            if rel is None:
                raise ValueError("Backup contém caminho inválido.")
            names[rel] = info
        manifest: dict[str, Any] = {}
        if "manifest.json" in names:
            try:
                loaded = json.loads(zf.read(names["manifest.json"]).decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                raise ValueError("Manifesto do backup inválido.") from exc
            if not isinstance(loaded, dict) or loaded.get("schema") != SCHEMA:
                raise ValueError("Versão de backup não suportada.")
            manifest = loaded
        plugins_meta = manifest.get("plugins_meta")
        if not isinstance(plugins_meta, dict):
            plugins_meta = {}
        for pid, info in plugins_meta.items():
            if not isinstance(pid, str) or not zencode_plugins._ID_RE.match(pid) or not isinstance(info, dict):
                raise ValueError("Metadados de plugin inválidos no backup.")
            if zencode_plugins._plugin_server_script(pid) is not None:
                zencode_plugins.stop_server(pid)

        settings_data: dict[str, Any] | None = None
        agents_count = 0
        skills_count = 0
        plugin_files = 0
        native_dirs_restored: set[str] = set()
        skipped = 0
        for rel, info in names.items():
            if rel == "manifest.json":
                continue
            if rel == "settings.json":
                try:
                    loaded = json.loads(zf.read(info).decode("utf-8"))
                except (ValueError, UnicodeDecodeError) as exc:
                    raise ValueError("settings.json inválido no backup.") from exc
                if not isinstance(loaded, dict):
                    raise ValueError("settings.json inválido no backup.")
                settings_data = loaded
                continue
            data = zf.read(info)
            if rel.startswith("agents/"):
                sub = rel[len("agents/") :]
                if _safe_rel(sub) is None:
                    raise ValueError("Caminho de agente inválido no backup.")
                _write_relative(zencode_agents.agents_dir(), sub, data)
                agents_count += 1
            elif rel.startswith("skills/"):
                sub = rel[len("skills/") :]
                if _safe_rel(sub) is None:
                    raise ValueError("Caminho de skill inválido no backup.")
                _write_relative(zencode_skills.skills_dir(), sub, data)
                skills_count += 1
            elif rel.startswith("plugins/"):
                parts = rel.split("/")
                if len(parts) < 3:
                    skipped += 1
                    continue
                pid = parts[1]
                if not zencode_plugins._ID_RE.match(pid):
                    raise ValueError("Plugin inválido no backup.")
                _write_relative(zencode_plugins.PLUGINS_DIR / pid, "/".join(parts[2:]), data)
                plugin_files += 1
            elif rel.startswith("native_plugins/") or rel.startswith("native_disabled/"):
                disabled = rel.startswith("native_disabled/")
                prefix = "native_disabled/" if disabled else "native_plugins/"
                parts = rel[len(prefix) :].split("/")
                if len(parts) < 2:
                    skipped += 1
                    continue
                pid = parts[0]
                if not zencode_plugins._ID_RE.match(pid):
                    raise ValueError("Plugin nativo inválido no backup.")
                root = zencode_plugins._native_disabled_path(pid) if disabled else zencode_plugins._native_plugins_dir() / pid
                _write_relative(root, "/".join(parts[1:]), data)
                native_dirs_restored.add(pid)
            else:
                skipped += 1

        if settings_data is not None:
            zencode_common.save_settings(settings_data)
        if plugins_meta:
            installed = zencode_plugins._load_installed()
            installed.update(plugins_meta)
            zencode_plugins._save_installed(installed)
            for pid, info in plugins_meta.items():
                if not isinstance(info, dict) or not zencode_plugins._is_native_install(info):
                    continue
                native_root = zencode_plugins._native_plugins_dir() / pid
                disabled_root = zencode_plugins._native_disabled_path(pid)
                if info.get("enabled", True) and pid in native_dirs_restored and native_root.is_dir() and disabled_root.is_dir():
                    shutil.rmtree(disabled_root, ignore_errors=True)
                elif not info.get("enabled", True) and pid in native_dirs_restored and disabled_root.is_dir() and native_root.is_dir():
                    shutil.rmtree(native_root, ignore_errors=True)

        policy_detail = ""
        if settings_data is not None and "full_access" in settings_data:
            try:
                import zencode_mobile

                _changed, policy_detail = zencode_mobile.ensure_android_policy()
            except Exception as exc:
                policy_detail = f"erro: {exc}"

    return {
        "ok": True,
        "settings": settings_data is not None,
        "agents": agents_count,
        "skills": skills_count,
        "plugins": len(plugins_meta),
        "plugin_files": plugin_files,
        "skipped": skipped,
        "android_policy": policy_detail,
        "message": "Backup restaurado. Reinicie o runtime se os plugins ou agentes não aparecerem.",
    }


def build_diagnostics() -> dict[str, Any]:
    settings = dict(zencode_common.load_settings())
    installed = zencode_plugins._load_installed()
    plugins: list[dict[str, Any]] = []
    for pid, info in sorted(installed.items()):
        if not isinstance(info, dict):
            continue
        has_server = zencode_plugins._plugin_server_script(pid) is not None
        server: dict[str, Any] | None = None
        if has_server:
            try:
                status = zencode_plugins.server_status(pid)
                server = {"running": bool(status.get("running")), "pid": int(status.get("pid") or 0), "log": status.get("log") or []}
            except Exception as exc:
                server = {"running": False, "pid": 0, "log": [f"erro: {exc}"]}
        plugins.append(
            {
                "id": pid,
                "name": str(info.get("name") or pid),
                "version": str(info.get("version") or ""),
                "enabled": bool(info.get("enabled", True)),
                "native": zencode_plugins._is_native_install(info),
                "server": server,
            }
        )
    opencode_policy: dict[str, Any] = {}
    try:
        cfg_path = zencode_platform.opencode_config_path()
        if cfg_path.is_file():
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                rules = raw.get("permissions")
                opencode_policy = {
                    "path": str(cfg_path),
                    "full_access": isinstance(rules, list) and any(
                        isinstance(r, dict) and r.get("action") == "*" and r.get("resource") == "*" and r.get("effect") == "allow"
                        for r in rules[-2:]
                    ),
                    "rules": rules if isinstance(rules, list) else [],
                }
    except Exception as exc:
        opencode_policy = {"error": str(exc)}
    log_path = zencode_common.DAEMON_LOG
    try:
        daemon_log = (
            log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-200:] if log_path.is_file() else []
        )
    except OSError:
        daemon_log = []
    return {
        "ok": True,
        "app": "ZenCode",
        "version": zencode_common.VERSION,
        "generated_at": int(time.time()),
        "platform": {
            "system": _platform.system(),
            "release": _platform.release(),
            "machine": _platform.machine(),
            "python": sys.version.split()[0],
            "is_android": bool(zencode_platform.IS_ANDROID),
            "is_apk": bool(zencode_platform.IS_APK),
            "is_termux": bool(zencode_platform.IS_TERMUX),
            "prefix": os.environ.get("PREFIX", ""),
            "home": str(Path.home()),
        },
        "paths": {
            "zencode_dir": str(zencode_common.ZENCODE_DIR),
            "plugins_dir": str(zencode_plugins.PLUGINS_DIR),
            "opencode_config": str(zencode_platform.opencode_config_path()),
        },
        "settings": settings,
        "opencode_policy": opencode_policy,
        "agents": len(zencode_agents.list_agents()),
        "skills": int(zencode_skills.state().get("installedCount") or 0),
        "plugins": plugins,
        "logs": {"daemon": daemon_log},
    }


def build_diagnostics_bytes() -> bytes:
    return (json.dumps(build_diagnostics(), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
