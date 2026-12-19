"""Code Dev backend: Project DNA, Time Machine snapshots, terminal Autofix, bug recorder and Overnight queue."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from typing import Any
import uuid
import zipfile

import zencode_common
import zencode_files

MAX_CHECKPOINTS = 80
MAX_SNAPSHOT_FILES = 1500
MAX_SNAPSHOT_FILE_BYTES = 8 * 1024 * 1024
MAX_SNAPSHOT_TOTAL_BYTES = 80 * 1024 * 1024
MAX_SNAPSHOT_META_FILES = 200
MAX_BUGS = 25
MAX_OVERNIGHT_TASKS = 40
OVERNIGHT_STATUSES = ("queued", "running", "ready", "approved", "rejected", "failed")
_SKIP_DIRS = frozenset({
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
    ".next", ".cache", ".idea", ".gradle", "target", ".tox",
})
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")


class DevError(ValueError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def dev_root(base_dir: str | Path | None = None) -> Path:
    base = Path(base_dir).expanduser() if base_dir is not None else zencode_common.ZENCODE_DIR
    return base / "dev"


def _atomic_write_json(path: Path, data: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, path)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
    except OSError as exc:
        raise DevError(f"Não foi possível gravar os dados do Code Dev: {exc}") from exc


def _read_json(path: Path, fallback: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return fallback


def resolve_project(directory: str | Path | None) -> Path:
    raw = str(directory or "").strip()
    candidate = Path(raw).expanduser() if raw else zencode_files.workspace_dir()
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise DevError("Pasta do projeto não encontrada.") from exc
    if not resolved.is_dir():
        raise DevError("O caminho do projeto não é uma pasta.")
    if resolved == Path("/"):
        raise DevError("Não use a raiz do sistema como projeto.")
    return resolved


def project_hash(directory: str | Path) -> str:
    try:
        resolved = Path(directory).expanduser().resolve()
    except OSError:
        resolved = Path(directory).expanduser()
    norm = resolved.as_posix().lower()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:14]


# ---------------------------------------------------------------------------
# Project DNA
# ---------------------------------------------------------------------------

def dna_file(directory: str | Path, base_dir: str | Path | None = None) -> Path:
    return dev_root(base_dir) / "dna" / f"{project_hash(directory)}.json"


def load_project_dna(directory: str | Path, base_dir: str | Path | None = None) -> dict[str, Any] | None:
    data = _read_json(dna_file(directory, base_dir), None)
    return data if isinstance(data, dict) else None


def save_project_dna(dna: dict[str, Any], base_dir: str | Path | None = None) -> dict[str, Any]:
    if not isinstance(dna, dict) or not dna.get("directory"):
        raise DevError("DNA de projeto inválido.")
    next_dna = dict(dna)
    next_dna["updatedAt"] = now_iso()
    _atomic_write_json(dna_file(str(dna["directory"]), base_dir), next_dna)
    return next_dna


def detect_project_dna(directory: str | Path, base_dir: str | Path | None = None) -> dict[str, Any]:
    resolved = resolve_project(directory)
    existing = load_project_dna(resolved, base_dir) or {}
    old_arch = existing.get("architecture") if isinstance(existing.get("architecture"), dict) else {}
    languages = list(old_arch.get("languages") or [])
    frameworks = list(old_arch.get("frameworks") or [])
    entrypoints = list(old_arch.get("entrypoints") or [])
    package_manager = str(old_arch.get("packageManager") or "unknown")
    deps: list[dict[str, str]] = []
    scripts: dict[str, str] = {}
    structure: list[str] = []
    names: set[str] = set()
    entries: list[os.DirEntry[str]] = []
    try:
        with os.scandir(resolved) as iterator:
            entries = list(iterator)
        names = {entry.name for entry in entries}
        structure = [
            f"{entry.name}/" if entry.is_dir(follow_symlinks=False) else entry.name
            for entry in sorted(entries, key=lambda e: e.name.casefold())
            if not entry.name.startswith(".") and entry.name not in ("node_modules", "__pycache__", "dist")
        ][:24]
    except OSError:
        pass

    def add_unique(items: list[str], value: str) -> None:
        if value not in items:
            items.append(value)

    if "bun.lock" in names or "bun.lockb" in names:
        package_manager = "bun"
    elif "pnpm-lock.yaml" in names:
        package_manager = "pnpm"
    elif "yarn.lock" in names:
        package_manager = "yarn"
    elif "package-lock.json" in names:
        package_manager = "npm"
    elif "pyproject.toml" in names or "requirements.txt" in names:
        package_manager = "pip/python"
    elif "Cargo.toml" in names:
        package_manager = "cargo"
    elif "go.mod" in names:
        package_manager = "go"

    if "tsconfig.json" in names:
        add_unique(languages, "TypeScript")
    if "Cargo.toml" in names:
        add_unique(languages, "Rust")
    if "go.mod" in names:
        add_unique(languages, "Go")
    if "CMakeLists.txt" in names:
        add_unique(languages, "C/C++")
    if "pyproject.toml" in names or "requirements.txt" in names:
        add_unique(languages, "Python")

    pkg_path = resolved / "package.json"
    if pkg_path.is_file() and not pkg_path.is_symlink():
        try:
            pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            pkg = None
        if isinstance(pkg, dict):
            add_unique(languages, "TypeScript" if (resolved / "tsconfig.json").exists() else "JavaScript")
            if isinstance(pkg.get("main"), str):
                add_unique(entrypoints, pkg["main"])
            if isinstance(pkg.get("module"), str):
                add_unique(entrypoints, pkg["module"])
            if isinstance(pkg.get("scripts"), dict):
                for k, v in pkg["scripts"].items():
                    if isinstance(v, str):
                        scripts[str(k)] = v
            for field, kind in (("dependencies", "runtime"), ("devDependencies", "dev")):
                section = pkg.get(field)
                if isinstance(section, dict):
                    for name, version in section.items():
                        if isinstance(version, str):
                            deps.append({"name": str(name), "version": version, "kind": kind})
            dep_names = {d["name"].lower() for d in deps}
            for pkg_name, label in (
                ("solid-js", "SolidJS"), ("react", "React"), ("next", "Next.js"), ("vue", "Vue"),
                ("svelte", "Svelte"), ("electron", "Electron"), ("vite", "Vite"),
                ("tailwindcss", "Tailwind CSS"), ("express", "Express"), ("fastify", "Fastify"), ("hono", "Hono"),
            ):
                if pkg_name in dep_names:
                    add_unique(frameworks, label)

    req_path = resolved / "requirements.txt"
    if req_path.is_file() and not req_path.is_symlink():
        try:
            raw_req = req_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            raw_req = ""
        add_unique(languages, "Python")
        for line in raw_req.splitlines():
            clean = line.split("#", 1)[0].strip()
            if not clean or clean.startswith("-"):
                continue
            m = re.match(r"^([A-Za-z0-9_.-]+)\s*([=<>!~].*)?$", clean)
            if m:
                deps.append({"name": m.group(1), "version": (m.group(2) or "*").strip(), "kind": "runtime"})

    archived_deps = existing.get("dependencies") if isinstance(existing.get("dependencies"), list) else []
    archived_scripts = existing.get("scripts") if isinstance(existing.get("scripts"), dict) else {}
    dna = {
        "directory": str(resolved),
        "name": str(existing.get("name") or resolved.name or "Projeto"),
        "updatedAt": now_iso(),
        "architecture": {
            "languages": languages,
            "frameworks": frameworks,
            "packageManager": package_manager,
            "entrypoints": entrypoints[:12],
            "structure": structure,
        },
        "conventions": [str(c)[:300] for c in (existing.get("conventions") or [])][:40],
        "decisions": [d for d in (existing.get("decisions") or []) if isinstance(d, dict)][:40],
        "dependencies": deps[:60] if deps else archived_deps[:60],
        "scripts": scripts if scripts else archived_scripts,
        "notes": str(existing.get("notes") or "")[:4000],
    }
    return save_project_dna(dna, base_dir)


def format_project_dna_context(dna: dict[str, Any]) -> str:
    arch = dna.get("architecture") if isinstance(dna.get("architecture"), dict) else {}
    languages = arch.get("languages") if isinstance(arch.get("languages"), list) else []
    frameworks = arch.get("frameworks") if isinstance(arch.get("frameworks"), list) else []
    structure = arch.get("structure") if isinstance(arch.get("structure"), list) else []
    stack = ", ".join([str(x) for x in [*languages, *frameworks]]) or "Não detectada"
    lines = [
        f'<project_dna project="{dna.get("name") or "Projeto"}">',
        f'Diretório: {dna.get("directory") or ""}',
        f'Stack: {stack} (PM: {arch.get("packageManager") or "unknown"})',
    ]
    if structure:
        lines.append("Estrutura raiz: " + ", ".join(str(x) for x in structure[:14]))
    conventions = dna.get("conventions") if isinstance(dna.get("conventions"), list) else []
    if conventions:
        lines.append("Convenções:")
        lines.extend(f"- {c}" for c in conventions)
    decisions = dna.get("decisions") if isinstance(dna.get("decisions"), list) else []
    if decisions:
        lines.append("Decisões arquiteturais:")
        for decision in decisions:
            if isinstance(decision, dict):
                lines.append(f'- {decision.get("title", "")}: {decision.get("rationale", "")}')
    deps = dna.get("dependencies") if isinstance(dna.get("dependencies"), list) else []
    if deps:
        top = ", ".join(
            f"{d.get('name')}@{d.get('version')}" for d in deps[:20] if isinstance(d, dict)
        )
        if top:
            lines.append(f"Dependências principais: {top}")
    notes = str(dna.get("notes") or "").strip()
    if notes:
        lines.append(f"Notas: {notes}")
    lines.append("</project_dna>")
    return "\n".join(lines)


def save_dna_updates(directory: str | Path, updates: dict[str, Any], base_dir: str | Path | None = None) -> dict[str, Any]:
    resolved = resolve_project(directory)
    dna = load_project_dna(resolved, base_dir) or detect_project_dna(resolved, base_dir)
    if "name" in updates:
        dna["name"] = str(updates.get("name") or "").strip()[:120] or resolved.name or "Projeto"
    if "notes" in updates:
        dna["notes"] = str(updates.get("notes") or "")[:4000]
    if "conventions" in updates:
        values = updates.get("conventions")
        if isinstance(values, list):
            dna["conventions"] = [str(v).strip()[:300] for v in values if str(v).strip()][:40]
    if "decisions" in updates:
        values = updates.get("decisions")
        if isinstance(values, list):
            clean: list[dict[str, str]] = []
            for item in values[:40]:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title") or "").strip()[:200]
                if not title:
                    continue
                clean.append({
                    "id": str(item.get("id") or uuid.uuid4().hex[:10]),
                    "title": title,
                    "rationale": str(item.get("rationale") or "").strip()[:1000],
                    "date": str(item.get("date") or now_iso()),
                })
            dna["decisions"] = clean
    return save_project_dna(dna, base_dir)


# ---------------------------------------------------------------------------
# Time Machine
# ---------------------------------------------------------------------------

def tm_file(directory: str | Path, base_dir: str | Path | None = None) -> Path:
    return dev_root(base_dir) / "timemachine" / f"{project_hash(directory)}.json"


def list_checkpoints(directory: str | Path, base_dir: str | Path | None = None) -> list[dict[str, Any]]:
    items = _read_json(tm_file(directory, base_dir), [])
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def save_checkpoints(directory: str | Path, items: list[dict[str, Any]], base_dir: str | Path | None = None) -> list[dict[str, Any]]:
    kept = items[:MAX_CHECKPOINTS]
    _atomic_write_json(tm_file(directory, base_dir), kept)
    return kept


def _valid_checkpoint_id(value: str) -> str:
    clean = str(value or "").strip()
    if not _ID_RE.fullmatch(clean):
        raise DevError("Checkpoint inválido.")
    return clean


def create_checkpoint(
    directory: str | Path,
    label: str = "",
    *,
    base_dir: str | Path | None = None,
    session_id: str = "",
    message_id: str = "",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    resolved = resolve_project(directory)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    checkpoint_id = f"{stamp}-{uuid.uuid4().hex[:8]}"
    root = dev_root(base_dir)
    tm_root = (root / "timemachine").resolve()
    hash_id = project_hash(resolved)
    snap_dir = tm_root / hash_id
    try:
        snap_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=f".{checkpoint_id}.", suffix=".zip.tmp", dir=str(snap_dir))
        os.close(fd)
    except OSError as exc:
        raise DevError(f"Não foi possível preparar o Time Machine: {exc}") from exc
    included: list[str] = []
    total_bytes = 0
    file_count = 0
    try:
        with zipfile.ZipFile(tmp_name, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for current, dirs, files in os.walk(resolved, topdown=True, followlinks=False):
                dirs[:] = sorted(
                    d for d in dirs
                    if d not in _SKIP_DIRS and not (Path(current) / d).is_symlink()
                )
                for name in sorted(files):
                    source = Path(current) / name
                    if source.is_symlink() or not source.is_file():
                        continue
                    rel = source.relative_to(resolved).as_posix()
                    try:
                        size = source.stat().st_size
                    except OSError:
                        continue
                    if size > MAX_SNAPSHOT_FILE_BYTES:
                        continue
                    if file_count >= MAX_SNAPSHOT_FILES or total_bytes + size > MAX_SNAPSHOT_TOTAL_BYTES:
                        raise DevError(
                            f"Projeto grande demais para checkpoint local (limite {MAX_SNAPSHOT_FILES} arquivos / "
                            f"{MAX_SNAPSHOT_TOTAL_BYTES // (1024 * 1024)} MiB)."
                        )
                    try:
                        archive.write(source, arcname=rel)
                    except OSError:
                        continue
                    total_bytes += size
                    file_count += 1
                    if len(included) < MAX_SNAPSHOT_META_FILES:
                        included.append(rel)
        os.replace(tmp_name, snap_dir / f"{checkpoint_id}.zip")
    except DevError:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    except (OSError, zipfile.BadZipFile) as exc:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise DevError(f"Não foi possível criar o checkpoint: {exc}") from exc
    checkpoint = {
        "id": checkpoint_id,
        "directory": str(resolved),
        "sessionId": str(session_id or ""),
        "messageId": str(message_id or ""),
        "label": (str(label or "").strip()[:160] or f"Checkpoint {time.strftime('%d/%m/%Y %H:%M')}"),
        "createdAt": now_iso(),
        "kind": "snapshot",
        "ref": f"{hash_id}/{checkpoint_id}.zip",
        "changedFiles": included,
        "fileCount": file_count,
        "bytes": total_bytes,
    }
    existing = list_checkpoints(resolved, base_dir)
    dropped = existing[MAX_CHECKPOINTS - 1:]
    for old in dropped:
        _delete_snapshot_file(old, tm_root)
    checkpoints = save_checkpoints(resolved, [checkpoint, *existing[: MAX_CHECKPOINTS - 1]], base_dir)
    return checkpoint, checkpoints


def _delete_snapshot_file(checkpoint: dict[str, Any], tm_root: Path) -> None:
    ref = str(checkpoint.get("ref") or "")
    if not ref:
        return
    try:
        target = (tm_root / ref).resolve()
        if tm_root in target.parents and target.is_file() and not target.is_symlink():
            target.unlink()
    except OSError:
        pass


def restore_checkpoint(
    directory: str | Path,
    checkpoint_id: str,
    *,
    base_dir: str | Path | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], int]:
    resolved = resolve_project(directory)
    clean_id = _valid_checkpoint_id(checkpoint_id)
    checkpoints = list_checkpoints(resolved, base_dir)
    checkpoint = next((item for item in checkpoints if item.get("id") == clean_id), None)
    if checkpoint is None:
        raise DevError("Checkpoint não encontrado.")
    tm_root = (dev_root(base_dir) / "timemachine").resolve()
    ref = str(checkpoint.get("ref") or "")
    try:
        zip_path = (tm_root / ref).resolve()
    except OSError as exc:
        raise DevError("Checkpoint inválido.") from exc
    if tm_root not in zip_path.parents or not zip_path.is_file() or zip_path.is_symlink():
        raise DevError("Arquivo do checkpoint não encontrado.")
    restored = 0
    total = 0
    try:
        with zipfile.ZipFile(zip_path) as archive:
            for info in archive.infolist():
                name = info.filename
                if name.endswith("/"):
                    continue
                if "\x00" in name or "\\" in name or name.startswith("/"):
                    raise DevError("Checkpoint contém caminho inválido.")
                parts = name.split("/")
                if any(part in ("", ".", "..") for part in parts):
                    raise DevError("Checkpoint contém caminho inseguro.")
                mode = (info.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    continue
                total += info.file_size
                if total > MAX_SNAPSHOT_TOTAL_BYTES * 2 or info.file_size > MAX_SNAPSHOT_FILE_BYTES * 2:
                    raise DevError("Checkpoint grande demais para restauração.")
                target = resolved.joinpath(*parts)
                if not target.resolve().is_relative_to(resolved):
                    raise DevError("Restauração bloqueada fora do projeto.")
                if any(parent.is_symlink() for parent in [target.parent, *target.parent.parents] if resolved in parent.parents or parent == resolved):
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix=".zencode-restore-", suffix=".tmp", dir=str(target.parent))
                try:
                    with archive.open(info, "r") as source, os.fdopen(fd, "wb") as dest:
                        shutil.copyfileobj(source, dest, 512 * 1024)
                    os.replace(tmp_name, target)
                finally:
                    if os.path.exists(tmp_name):
                        try:
                            os.unlink(tmp_name)
                        except OSError:
                            pass
                restored += 1
    except DevError:
        raise
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise DevError(f"Não foi possível restaurar o checkpoint: {exc}") from exc
    checkpoint = {**checkpoint, "restoredAt": now_iso()}
    next_items = [checkpoint if item.get("id") == clean_id else item for item in checkpoints]
    save_checkpoints(resolved, next_items, base_dir)
    return checkpoint, next_items, restored


def remove_checkpoint(
    directory: str | Path,
    checkpoint_id: str,
    *,
    base_dir: str | Path | None = None,
) -> list[dict[str, Any]]:
    resolved = resolve_project(directory)
    clean_id = _valid_checkpoint_id(checkpoint_id)
    checkpoints = list_checkpoints(resolved, base_dir)
    removed = [item for item in checkpoints if item.get("id") == clean_id]
    if not removed:
        raise DevError("Checkpoint não encontrado.")
    tm_root = (dev_root(base_dir) / "timemachine").resolve()
    for item in removed:
        _delete_snapshot_file(item, tm_root)
    return save_checkpoints(resolved, [item for item in checkpoints if item.get("id") != clean_id], base_dir)


# ---------------------------------------------------------------------------
# Terminal error analyzer / Autofix prompt
# ---------------------------------------------------------------------------

def analyze_terminal_error(output: str) -> dict[str, Any] | None:
    raw = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", str(output or "")).strip()
    if not raw:
        return None
    lines = raw.splitlines()
    excerpt = "\n".join(lines[-24:])[:2400]
    stamp = now_iso()

    def diag(category: str, summary: str, **extra: Any) -> dict[str, Any]:
        value: dict[str, Any] = {
            "id": uuid.uuid4().hex,
            "category": category,
            "summary": summary[:400],
            "confidence": extra.pop("confidence", "high"),
            "excerpt": excerpt,
            "detectedAt": stamp,
        }
        for key, item in extra.items():
            if item is not None and item != "":
                value[key] = item
        return value

    ts_match = re.search(
        r"([^\s:(]+\.tsx?)(?:\((\d+),(\d+)\)|:(\d+):(\d+))[:\s-]+error\s+(TS\d+):\s*(.+)",
        raw, re.IGNORECASE,
    )
    if ts_match:
        line = ts_match.group(2) or ts_match.group(4)
        col = ts_match.group(3) or ts_match.group(5)
        return diag(
            "typescript", f"{ts_match.group(6)}: {ts_match.group(7).strip()}",
            file=ts_match.group(1), line=int(line) if line else None,
            column=int(col) if col else None, code=ts_match.group(6),
        )

    mod_match = re.search(r"Cannot find (?:module|package)\s+['\"]([^'\"]+)['\"]", raw, re.IGNORECASE)
    if mod_match:
        pkg = mod_match.group(1)
        is_local = pkg.startswith(".") or pkg.startswith("/")
        return diag(
            "dependency", f"Módulo não encontrado: {pkg}",
            suggestedCommand=None if is_local else f"bun add {pkg}",
        )

    py_mod = re.search(r"ModuleNotFoundError:\s+No module named ['\"]([^'\"]+)['\"]", raw)
    if py_mod:
        return diag("dependency", f"Pacote Python ausente: {py_mod.group(1)}", suggestedCommand=f"pip install {py_mod.group(1)}")

    py_trace = re.search(r'File "([^"]+)", line (\d+)[\s\S]*?\n([A-Za-z_]\w*Error:\s*.+)', raw)
    if py_trace:
        return diag("python", py_trace.group(3).strip(), file=py_trace.group(1), line=int(py_trace.group(2)))

    port_match = re.search(r"EADDRINUSE[^0-9]*(\d{2,5})?", raw, re.IGNORECASE)
    if port_match:
        summary = f"Porta {port_match.group(1)} já está em uso." if port_match.group(1) else "Porta já está em uso (EADDRINUSE)."
        return diag("port", summary)

    rust_match = re.search(r"error\[(E\d+)\]:\s*(.+)\r?\n\s*-->\s*([^:\r\n]+):(\d+):(\d+)", raw)
    if rust_match:
        return diag(
            "rust", f"{rust_match.group(1)}: {rust_match.group(2).strip()}",
            code=rust_match.group(1), file=rust_match.group(3),
            line=int(rust_match.group(4)), column=int(rust_match.group(5)),
        )

    js_err = re.search(r"\b((?:Type|Reference|Syntax|Range)Error:\s*.+)", raw)
    if js_err:
        loc = re.search(r"at\s+(?:[^\s]+\s+\()?([^\s():]+\.(?:[jt]sx?|mjs|cjs)):(\d+):(\d+)\)?", raw)
        return diag(
            "javascript", js_err.group(1).strip(),
            file=loc.group(1) if loc else None,
            line=int(loc.group(2)) if loc else None,
            column=int(loc.group(3)) if loc else None,
            confidence="high" if loc else "medium",
        )

    err_line = next((line for line in lines if re.search(r"\b(error|failed|fail|exception|panic)\b", line, re.IGNORECASE)), None)
    if err_line:
        category = "test" if re.search(r"\b(test\w*|spec\w*|assert\w*|expect\w*)\b", err_line, re.IGNORECASE) else "unknown"
        return diag(category, err_line.strip()[:220], confidence="low")
    return None


def build_autofix_prompt(diagnostic: dict[str, Any], command: str, exit_code: int | None = None) -> str:
    exit_part = f" (exit code {exit_code})" if exit_code is not None else ""
    lines = [
        f"[{zencode_common.brand_name()} Autofix · Correção automática de erro no terminal]",
        f"Comando executado: `{command}`{exit_part}",
        f"Categoria: {diagnostic.get('category', 'unknown')}",
        f"Causa identificada: {diagnostic.get('summary', '')}",
    ]
    if diagnostic.get("file"):
        location = str(diagnostic["file"])
        if diagnostic.get("line"):
            location += f":{diagnostic['line']}"
            if diagnostic.get("column"):
                location += f":{diagnostic['column']}"
        lines.append(f"Local: {location}")
    if diagnostic.get("suggestedCommand"):
        lines.append(f"Comando sugerido: `{diagnostic['suggestedCommand']}`")
    lines.extend(["", "Saída do terminal:", "```", str(diagnostic.get("excerpt") or ""), "```", ""])
    lines.append("Identifique a causa raiz no código, aplique a correção mínima necessária e valide rodando o comando novamente.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Bug recorder
# ---------------------------------------------------------------------------

def bugs_file(directory: str | Path, base_dir: str | Path | None = None) -> Path:
    return dev_root(base_dir) / "bugs" / f"{project_hash(directory)}.json"


def list_bug_recordings(directory: str | Path, base_dir: str | Path | None = None) -> list[dict[str, Any]]:
    items = _read_json(bugs_file(directory, base_dir), [])
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def save_bug_recording(recording: dict[str, Any], base_dir: str | Path | None = None) -> list[dict[str, Any]]:
    if not isinstance(recording, dict) or not recording.get("directory") or not recording.get("id"):
        raise DevError("Registro de bug inválido.")
    existing = list_bug_recordings(str(recording["directory"]), base_dir)
    next_items = [recording, *[r for r in existing if r.get("id") != recording.get("id")]][:MAX_BUGS]
    _atomic_write_json(bugs_file(str(recording["directory"]), base_dir), next_items)
    return next_items


def save_bug(
    directory: str | Path,
    title: str,
    *,
    notes: str = "",
    url: str = "",
    steps: Any = None,
    logs: Any = None,
    screenshots: Any = None,
    base_dir: str | Path | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    resolved = resolve_project(directory)
    clean_title = str(title or "").strip()[:200]
    if not clean_title:
        raise DevError("Informe um título para o bug.")
    stamp = now_iso()
    clean_steps: list[dict[str, str]] = []
    if isinstance(steps, list):
        for item in steps[:100]:
            if isinstance(item, dict):
                action = str(item.get("action") or item.get("detail") or "").strip()
                if action:
                    clean_steps.append({
                        "at": str(item.get("at") or stamp),
                        "action": action[:300],
                        "target": str(item.get("target") or "")[:200],
                        "detail": str(item.get("detail") or "")[:500],
                    })
            elif str(item).strip():
                clean_steps.append({"at": stamp, "action": str(item).strip()[:300]})
    clean_logs: list[dict[str, str]] = []
    if isinstance(logs, str):
        log_lines = [line for line in logs.replace("\r\n", "\n").splitlines() if line.strip()]
        for line in log_lines[-200:]:
            level = "error" if re.search(r"\b(error|exception|failed|panic)\b", line, re.IGNORECASE) else "log"
            clean_logs.append({"at": stamp, "level": level, "message": line[:1000]})
    elif isinstance(logs, list):
        for item in logs[:200]:
            if isinstance(item, dict) and str(item.get("message") or "").strip():
                level = str(item.get("level") or "log").lower()
                if level not in ("log", "warn", "error", "network", "terminal"):
                    level = "log"
                clean_logs.append({
                    "at": str(item.get("at") or stamp),
                    "level": level,
                    "message": str(item["message"])[:1000],
                })
            elif str(item).strip():
                clean_logs.append({"at": stamp, "level": "log", "message": str(item)[:1000]})
    clean_shots: list[dict[str, str]] = []
    if isinstance(screenshots, list):
        for idx, item in enumerate(screenshots[:10]):
            if isinstance(item, dict):
                clean_shots.append({
                    "at": str(item.get("at") or stamp),
                    "label": str(item.get("label") or f"Captura {idx + 1}")[:200],
                    "dataUrl": "",
                })
    recording = {
        "id": uuid.uuid4().hex[:12],
        "directory": str(resolved),
        "title": clean_title,
        "url": str(url or "").strip()[:500],
        "startedAt": stamp,
        "endedAt": stamp,
        "steps": clean_steps,
        "logs": clean_logs,
        "screenshots": clean_shots,
        "notes": str(notes or "").strip()[:4000],
    }
    recordings = save_bug_recording(recording, base_dir)
    return recording, recordings


def remove_bug_recording(directory: str | Path, bug_id: str, base_dir: str | Path | None = None) -> list[dict[str, Any]]:
    resolved = resolve_project(directory)
    clean = _valid_checkpoint_id(bug_id)
    existing = list_bug_recordings(resolved, base_dir)
    if not any(r.get("id") == clean for r in existing):
        raise DevError("Registro de bug não encontrado.")
    next_items = [r for r in existing if r.get("id") != clean]
    _atomic_write_json(bugs_file(resolved, base_dir), next_items)
    return next_items


def build_bug_report_prompt(recording: dict[str, Any]) -> str:
    lines = [
        f"[{zencode_common.brand_name()} Gravador de Bugs · Pacote de reprodução]",
        f'Título: {recording.get("title") or "Bug gravado"}',
        f'Projeto: {recording.get("directory") or ""}',
    ]
    if recording.get("url"):
        lines.append(f'URL: {recording["url"]}')
    ended = f' → {recording["endedAt"]}' if recording.get("endedAt") else ""
    lines.append(f'Período: {recording.get("startedAt") or ""}{ended}')
    if str(recording.get("notes") or "").strip():
        lines.append(f'Observações: {str(recording["notes"]).strip()}')
    steps = recording.get("steps") if isinstance(recording.get("steps"), list) else []
    if steps:
        lines.extend(["", "## Passos reproduzidos"])
        for idx, step in enumerate(steps, start=1):
            if not isinstance(step, dict):
                continue
            target = f" em `{step.get('target')}`" if step.get("target") else ""
            detail = f" — {step.get('detail')}" if step.get("detail") else ""
            lines.append(f'{idx}. [{step.get("at", "")}] {step.get("action", "")}{target}{detail}')
    logs = recording.get("logs") if isinstance(recording.get("logs"), list) else []
    if logs:
        lines.extend(["", "## Logs relevantes", "```"])
        for entry in logs[-40:]:
            if isinstance(entry, dict):
                lines.append(f'[{str(entry.get("level") or "log").upper()}] {entry.get("at", "")} {entry.get("message", "")}')
        lines.append("```")
    shots = recording.get("screenshots") if isinstance(recording.get("screenshots"), list) else []
    if shots:
        lines.extend(["", f"## Evidências visuais ({len(shots)} captura(s) anexada(s))"])
        for idx, shot in enumerate(shots, start=1):
            if isinstance(shot, dict):
                lines.append(f'- Print {idx}: {shot.get("label", "")} ({shot.get("at", "")})')
    lines.extend(["", "Analise os passos, logs e imagens anexadas para localizar a causa raiz e propor a correção."])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Overnight queue
# ---------------------------------------------------------------------------

def overnight_file(directory: str | Path, base_dir: str | Path | None = None) -> Path:
    return dev_root(base_dir) / "overnight" / f"{project_hash(directory)}.json"


def load_overnight_queue(directory: str | Path, base_dir: str | Path | None = None) -> dict[str, Any]:
    resolved = resolve_project(directory)
    fallback = {"directory": str(resolved), "updatedAt": now_iso(), "running": False, "tasks": []}
    data = _read_json(overnight_file(resolved, base_dir), fallback)
    if not isinstance(data, dict):
        return fallback
    tasks = data.get("tasks") if isinstance(data.get("tasks"), list) else []
    return {
        "directory": str(resolved),
        "updatedAt": str(data.get("updatedAt") or fallback["updatedAt"]),
        "running": bool(data.get("running")),
        "tasks": [task for task in tasks if isinstance(task, dict)],
    }


def save_overnight_queue(queue: dict[str, Any], base_dir: str | Path | None = None) -> dict[str, Any]:
    if not isinstance(queue, dict) or not queue.get("directory"):
        raise DevError("Fila do Modo Madrugada inválida.")
    resolved = resolve_project(str(queue["directory"]))
    next_queue = {
        "directory": str(resolved),
        "updatedAt": now_iso(),
        "running": bool(queue.get("running")),
        "tasks": queue.get("tasks") if isinstance(queue.get("tasks"), list) else [],
    }
    _atomic_write_json(overnight_file(resolved, base_dir), next_queue)
    return next_queue


def format_overnight_report(queue: dict[str, Any]) -> str:
    tasks = queue.get("tasks") if isinstance(queue.get("tasks"), list) else []
    tasks = [t for t in tasks if isinstance(t, dict)]
    done = sum(1 for t in tasks if t.get("status") in ("ready", "approved"))
    failed = sum(1 for t in tasks if t.get("status") == "failed")
    pending = sum(1 for t in tasks if t.get("status") in ("queued", "running"))
    directory = str(queue.get("directory") or "")
    lines = [
        f"# Relatório do Modo Madrugada — {Path(directory).name or 'Projeto'}",
        f'Atualizado em: {queue.get("updatedAt") or ""}',
        f"Resumo: {done} prontas/aprovadas · {failed} com falha · {pending} pendentes",
        "",
    ]
    for task in tasks:
        lines.append(f'## [{str(task.get("status") or "queued").upper()}] {task.get("title") or ""}')
        if task.get("branch"):
            lines.append(f'- Branch/versão: `{task["branch"]}`')
        if task.get("testCommand"):
            outcome = "PASSOU" if task.get("testPassed") is True else ("FALHOU" if task.get("testPassed") is False else "não executado")
            lines.append(f'- Testes (`{task["testCommand"]}`): {outcome}')
        if task.get("diffStat"):
            lines.append(f'- Alterações: {task["diffStat"]}')
        if task.get("summary"):
            lines.append(f'- Resumo: {task["summary"]}')
        if task.get("error"):
            lines.append(f'- Erro: {task["error"]}')
        lines.append("")
    return "\n".join(lines).strip()


def add_overnight_task(
    directory: str | Path,
    title: str,
    prompt: str,
    *,
    test_command: str = "",
    base_dir: str | Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    clean_title = str(title or "").strip()[:200]
    clean_prompt = str(prompt or "").strip()[:20000]
    if not clean_title:
        raise DevError("Informe um título para a tarefa.")
    if not clean_prompt:
        raise DevError("Informe o prompt da tarefa.")
    queue = load_overnight_queue(directory, base_dir)
    if len(queue["tasks"]) >= MAX_OVERNIGHT_TASKS:
        raise DevError(f"A fila já tem {MAX_OVERNIGHT_TASKS} tarefas. Remova alguma antes de adicionar.")
    task = {
        "id": f"task_{time.strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}",
        "title": clean_title,
        "prompt": clean_prompt,
        "testCommand": str(test_command or "").strip()[:500],
        "status": "queued",
        "createdAt": now_iso(),
    }
    queue["tasks"].append(task)
    return task, save_overnight_queue(queue, base_dir)


def update_overnight_task(
    directory: str | Path,
    task_id: str,
    updates: dict[str, Any],
    *,
    base_dir: str | Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    clean_id = _valid_checkpoint_id(task_id)
    queue = load_overnight_queue(directory, base_dir)
    task = next((t for t in queue["tasks"] if t.get("id") == clean_id), None)
    if task is None:
        raise DevError("Tarefa não encontrada.")
    if "status" in updates:
        status = str(updates.get("status") or "").strip().lower()
        if status not in OVERNIGHT_STATUSES:
            raise DevError("Status inválido.")
        task["status"] = status
        if status == "running" and not task.get("startedAt"):
            task["startedAt"] = now_iso()
        if status in ("ready", "approved", "rejected", "failed"):
            task["finishedAt"] = now_iso()
    for field, limit in (
        ("summary", 4000), ("error", 2000), ("diffStat", 1000), ("diff", 20000),
        ("testOutput", 20000), ("branch", 200), ("checkpointId", 100),
    ):
        if field in updates and updates[field] is not None:
            task[field] = str(updates[field])[:limit]
    if "testPassed" in updates:
        value = updates["testPassed"]
        if value is None:
            task.pop("testPassed", None)
        elif isinstance(value, bool):
            task["testPassed"] = value
    queue["running"] = any(t.get("status") == "running" for t in queue["tasks"])
    return task, save_overnight_queue(queue, base_dir)


def remove_overnight_task(directory: str | Path, task_id: str, base_dir: str | Path | None = None) -> dict[str, Any]:
    clean_id = _valid_checkpoint_id(task_id)
    queue = load_overnight_queue(directory, base_dir)
    if not any(t.get("id") == clean_id for t in queue["tasks"]):
        raise DevError("Tarefa não encontrada.")
    queue["tasks"] = [t for t in queue["tasks"] if t.get("id") != clean_id]
    queue["running"] = any(t.get("status") == "running" for t in queue["tasks"])
    return save_overnight_queue(queue, base_dir)


def clear_overnight(directory: str | Path, base_dir: str | Path | None = None) -> dict[str, Any]:
    queue = load_overnight_queue(directory, base_dir)
    queue["tasks"] = []
    queue["running"] = False
    return save_overnight_queue(queue, base_dir)


def project_state(directory: str | Path | None, base_dir: str | Path | None = None) -> dict[str, Any]:
    resolved = resolve_project(directory)
    dna = load_project_dna(resolved, base_dir)
    queue = load_overnight_queue(resolved, base_dir)
    return {
        "ok": True,
        "directory": str(resolved),
        "hash": project_hash(resolved),
        "dna": dna,
        "context": format_project_dna_context(dna) if dna else "",
        "checkpoints": list_checkpoints(resolved, base_dir),
        "bugs": list_bug_recordings(resolved, base_dir),
        "overnight": queue,
        "report": format_overnight_report(queue),
    }
