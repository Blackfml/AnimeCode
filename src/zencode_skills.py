"""Offline skills catalog: list, install bundled skills.zip entries, and uninstall safely."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import threading
import time
from typing import Any
import zipfile

import zencode_common
import zencode_platform

SAFE_SKILL_NAME = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,96}$")
MAX_EXTRACT_BYTES = 32 * 1024 * 1024
MAX_EXTRACT_ENTRIES = 500
MAX_SKILL_MD_BYTES = 256 * 1024
_LOCK = threading.RLock()
_CATALOG_CACHE: tuple[tuple[str, int, int], list[dict[str, Any]]] | None = None


class SkillError(ValueError):
    pass


def skills_dir() -> Path:
    return zencode_platform.opencode_config_dir() / "skills"


def search_dirs() -> list[Path]:
    home = Path.home()
    return [
        skills_dir(),
        home / ".agents" / "skills",
        home / ".opencode" / "skills",
    ]


def marketplace_dir() -> Path:
    override = os.environ.get("ZENCODE_MARKETPLACE_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    return Path(__file__).resolve().parents[1] / "assets" / "marketplace"


def catalog_path() -> Path:
    return marketplace_dir() / "catalog.json"


def skills_zip_path() -> Path:
    return marketplace_dir() / "skills.zip"


def _valid_name(name: str) -> bool:
    return bool(isinstance(name, str) and SAFE_SKILL_NAME.fullmatch(name.strip()))


def validate_name(name: str) -> str:
    clean = str(name or "").strip()
    if not _valid_name(clean):
        raise SkillError("Nome de skill inválido.")
    return clean


def installed_path(name: str) -> Path | None:
    if not _valid_name(name):
        return None
    for base in search_dirs():
        candidate = base / name
        try:
            if candidate.is_symlink() or not candidate.is_dir():
                continue
            skill_md = candidate / "SKILL.md"
            if skill_md.is_file() and not skill_md.is_symlink():
                return candidate
        except OSError:
            continue
    return None


def _installed_names() -> dict[str, Path]:
    found: dict[str, Path] = {}
    for base in search_dirs():
        try:
            entries = list(base.iterdir())
        except OSError:
            continue
        for entry in entries:
            name = entry.name
            if name in found or not _valid_name(name):
                continue
            if entry.is_symlink() or not entry.is_dir():
                continue
            skill_md = entry / "SKILL.md"
            try:
                if skill_md.is_file() and not skill_md.is_symlink():
                    found[name] = entry
            except OSError:
                continue
    return found


def _catalog_entries() -> list[dict[str, Any]]:
    global _CATALOG_CACHE
    path = catalog_path()
    try:
        st = path.stat()
    except OSError:
        return []
    signature = (str(path), st.st_mtime_ns, st.st_size)
    if _CATALOG_CACHE and _CATALOG_CACHE[0] == signature:
        return _CATALOG_CACHE[1]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return []
    entries = raw.get("entries") if isinstance(raw, dict) else None
    skills: list[dict[str, Any]] = []
    if isinstance(entries, list):
        seen: set[str] = set()
        for e in entries:
            if not isinstance(e, dict) or e.get("kind") != "skill":
                continue
            name = str(e.get("name") or "").strip()
            if not _valid_name(name) or name in seen:
                continue
            seen.add(name)
            skills.append({
                "id": str(e.get("id") or f"skill:{name}"),
                "name": name,
                "title": str(e.get("title") or name),
                "description": str(e.get("description") or ""),
                "repo": str(e.get("repo") or ""),
                "category": str(e.get("category") or "Skill"),
            })
    _CATALOG_CACHE = (signature, skills)
    return skills


def _local_description(directory: Path) -> str:
    try:
        skill_md = directory / "SKILL.md"
        if skill_md.is_symlink() or not skill_md.is_file():
            return "Skill instalada localmente."
        text = skill_md.read_text(encoding="utf-8", errors="replace")[:8192]
    except OSError:
        return "Skill instalada localmente."
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for line in lines[1:]:
            if line.strip() == "---":
                break
            if ":" in line:
                key, value = line.split(":", 1)
                if key.strip().lower() == "description":
                    val = value.strip().strip("'\"").strip()
                    if val:
                        return val[:600]
    for line in lines:
        clean = " ".join(line.strip().lstrip("#").split())
        if clean and clean != "---" and not clean.startswith("name:"):
            return clean[:300]
    return "Skill instalada localmente."


def state() -> dict[str, Any]:
    installed = _installed_names()
    by_name: dict[str, dict[str, Any]] = {}
    for item in _catalog_entries():
        name = item["name"]
        path = installed.get(name)
        by_name[name] = {
            **item,
            "installed": bool(path),
            "installedPath": str(path) if path else "",
            "bundled": True,
        }
    for name, path in installed.items():
        if name in by_name:
            continue
        by_name[name] = {
            "id": f"skill:{name}",
            "name": name,
            "title": name,
            "description": _local_description(path),
            "repo": "local",
            "category": "Local",
            "installed": True,
            "installedPath": str(path),
            "bundled": False,
        }
    skills = sorted(by_name.values(), key=lambda s: (not s["installed"], s["name"].casefold()))
    zip_ready = skills_zip_path().is_file()
    target = skills_dir()
    return {
        "ok": True,
        "skills": skills,
        "total": len(skills),
        "installedCount": sum(1 for s in skills if s["installed"]),
        "targetDir": str(target),
        "dir": str(target),
        "marketplace": str(marketplace_dir()),
        "zipAvailable": zip_ready,
        "error": "" if skills else "Catálogo offline não encontrado nesta instalação.",
    }


def _safe_member_rel(member: str, prefix: str) -> str:
    if not member.startswith(prefix):
        raise SkillError("Arquivo fora da skill no skills.zip.")
    rel = member[len(prefix):]
    if "\x00" in rel or "\\" in rel:
        raise SkillError("Caminho inválido dentro do skills.zip.")
    if not rel or rel.endswith("/"):
        return ""
    if rel.startswith("/") or rel.startswith("~"):
        raise SkillError("Caminho absoluto bloqueado no skills.zip.")
    parts = rel.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise SkillError("Zip slip bloqueado no skills.zip.")
    return "/".join(parts)


def install(name: str) -> dict[str, Any]:
    clean = validate_name(name)
    zip_path = skills_zip_path()
    if not zip_path.is_file():
        raise SkillError("Pacote skills.zip não encontrado nesta instalação.")
    prefix = clean + "/"
    base = skills_dir()
    temp_dir: Path | None = None
    backup: Path | None = None
    with _LOCK:
        try:
            try:
                archive = zipfile.ZipFile(zip_path)
            except (OSError, zipfile.BadZipFile) as exc:
                raise SkillError("skills.zip inválido ou corrompido.") from exc
            with archive:
                members: list[tuple[zipfile.ZipInfo, str]] = []
                total = 0
                has_skill_md = False
                for info in archive.infolist():
                    if not info.filename.startswith(prefix):
                        continue
                    rel = _safe_member_rel(info.filename, prefix)
                    if not rel:
                        continue
                    if len(members) >= MAX_EXTRACT_ENTRIES:
                        raise SkillError("Skill com arquivos demais para instalar.")
                    mode = (info.external_attr >> 16) & 0o170000
                    if mode == stat.S_IFLNK:
                        raise SkillError("Links simbólicos não são permitidos no skills.zip.")
                    if info.flag_bits & 0x1:
                        raise SkillError("Arquivos criptografados não são permitidos.")
                    if info.file_size > MAX_EXTRACT_BYTES:
                        raise SkillError("Arquivo grande demais dentro da skill.")
                    total += info.file_size
                    if total > MAX_EXTRACT_BYTES:
                        raise SkillError("Skill grande demais para instalar (limite 32 MiB).")
                    if rel == "SKILL.md":
                        has_skill_md = True
                    members.append((info, rel))
                if not members or not has_skill_md:
                    raise SkillError("Skill não encontrada dentro de skills.zip.")
                try:
                    base.mkdir(parents=True, exist_ok=True)
                    temp_dir = Path(tempfile.mkdtemp(prefix=f".{clean}.", suffix=".tmp", dir=str(base)))
                except OSError as exc:
                    raise SkillError("Não foi possível preparar a pasta de skills.") from exc
                root = temp_dir.resolve()
                written = 0
                for info, rel in members:
                    target = root.joinpath(*rel.split("/"))
                    try:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if not target.resolve().is_relative_to(root):
                            raise SkillError("Zip slip bloqueado no skills.zip.")
                        with archive.open(info, "r") as source, open(target, "wb") as dest:
                            while True:
                                chunk = source.read(256 * 1024)
                                if not chunk:
                                    break
                                written += len(chunk)
                                if written > MAX_EXTRACT_BYTES:
                                    raise SkillError("Skill grande demais para instalar (limite 32 MiB).")
                                dest.write(chunk)
                    except SkillError:
                        raise
                    except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                        raise SkillError(f"Falha ao extrair a skill: {exc}") from exc
                dest_dir = base / clean
                if os.path.lexists(dest_dir):
                    backup = base / f".{clean}.{int(time.time() * 1000)}.bak"
                    try:
                        os.replace(dest_dir, backup)
                    except OSError as exc:
                        raise SkillError(f"Não foi possível substituir a skill instalada: {exc}") from exc
                try:
                    os.replace(temp_dir, dest_dir)
                except OSError as exc:
                    if backup is not None and backup.exists() and not dest_dir.exists():
                        try:
                            os.replace(backup, dest_dir)
                            backup = None
                        except OSError:
                            pass
                    raise SkillError(f"Não foi possível instalar a skill: {exc}") from exc
                temp_dir = None
                if backup is not None:
                    shutil.rmtree(backup, ignore_errors=True)
                    backup = None
                return {"ok": True, "name": clean, "path": str(dest_dir), "files": len(members)}
        finally:
            if temp_dir is not None:
                shutil.rmtree(temp_dir, ignore_errors=True)
            if backup is not None and backup.exists():
                if not (base / clean).exists():
                    try:
                        os.replace(backup, base / clean)
                    except OSError:
                        pass


def uninstall(name: str) -> dict[str, Any]:
    clean = validate_name(name)
    removed: list[str] = []
    with _LOCK:
        for base in search_dirs():
            target = base / clean
            try:
                if target.is_symlink() or not target.is_dir():
                    continue
                if not (target / "SKILL.md").is_file():
                    continue
                if target.resolve().parent != base.resolve():
                    continue
                shutil.rmtree(target)
                removed.append(str(target))
            except OSError:
                continue
    if not removed:
        raise SkillError("Skill não encontrada para remoção.")
    return {"ok": True, "name": clean, "removed": removed}


def detail(name: str) -> dict[str, Any]:
    clean = validate_name(name)
    path = installed_path(clean)
    if path is None:
        raise SkillError("Skill não instalada.")
    skill_md = path / "SKILL.md"
    try:
        raw = skill_md.read_bytes()
    except OSError as exc:
        raise SkillError("Não foi possível ler a skill.") from exc
    if len(raw) > MAX_SKILL_MD_BYTES:
        raw = raw[:MAX_SKILL_MD_BYTES]
    text = raw.decode("utf-8", errors="replace")
    return {"ok": True, "name": clean, "path": str(path), "text": text[:40000]}
