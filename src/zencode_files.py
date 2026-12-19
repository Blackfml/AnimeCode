"""Persistent workspace for files uploaded through the ZenCode interface."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import threading
import time
import unicodedata
from typing import Any, BinaryIO

import zencode_common

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_LISTED_FILES = 500
MAX_NAME_CHARS = 180
_TEMP_PREFIX = ".__zencode_upload_"
_LOCK = threading.RLock()


def workspace_dir() -> Path:
    """Persistent project workspace shared with OpenCode; never inside the replaceable runtime."""
    override = os.environ.get("ZENCODE_WORKSPACE_DIR", "").strip()
    root = Path(override).expanduser() if override else (zencode_common.ZENCODE_DIR / "workspace")
    root.mkdir(parents=True, exist_ok=True)
    return root


def _clean_name(name: str) -> str:
    raw = unicodedata.normalize("NFC", str(name or "")).strip()
    if not raw or raw in (".", ".."):
        raise ValueError("Nome de arquivo inválido.")
    if "/" in raw or "\\" in raw or "\x00" in raw:
        raise ValueError("O nome do arquivo não pode conter caminhos.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError("O nome do arquivo contém caracteres de controle.")
    if len(raw) > MAX_NAME_CHARS:
        stem, ext = os.path.splitext(raw)
        room = MAX_NAME_CHARS - len(ext)
        if room <= 0:
            raise ValueError("Extensão do arquivo muito longa.")
        raw = stem[:room] + ext
    return raw


def _entry(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "name": path.name,
        "size": stat.st_size,
        "modified": int(stat.st_mtime * 1000),
    }


def list_files() -> list[dict[str, Any]]:
    root = workspace_dir()
    with _LOCK:
        entries: list[dict[str, Any]] = []
        for item in root.iterdir():
            if item.name.startswith(_TEMP_PREFIX) or item.is_symlink() or not item.is_file():
                continue
            try:
                entries.append(_entry(item))
            except OSError:
                continue
        entries.sort(key=lambda e: (-int(e["modified"]), str(e["name"]).lower()))
        return entries[:MAX_LISTED_FILES]


def state() -> dict[str, Any]:
    root = workspace_dir()
    files = list_files()
    return {
        "ok": True,
        "dir": str(root),
        "files": files,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
    }


def save_stream(stream: BinaryIO, name: str, length: int) -> dict[str, Any]:
    clean = _clean_name(name)
    if length < 0:
        raise ValueError("Tamanho do arquivo inválido.")
    if length > MAX_UPLOAD_BYTES:
        raise OverflowError(f"Arquivo maior que {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB.")
    root = workspace_dir().resolve()
    target = root / clean
    if target.exists() and target.is_dir():
        raise IsADirectoryError("Já existe uma pasta com esse nome.")
    with _LOCK:
        fd, tmp_name = tempfile.mkstemp(prefix=_TEMP_PREFIX, suffix=".part", dir=str(root))
        tmp = Path(tmp_name)
        try:
            remaining = length
            with os.fdopen(fd, "wb") as fh:
                while remaining > 0:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError("Upload incompleto.")
                    fh.write(chunk)
                    remaining -= len(chunk)
                fh.flush()
                os.fsync(fh.fileno())
            overwritten = target.exists()
            os.replace(tmp, target)
            info = _entry(target)
            info["overwritten"] = bool(overwritten)
            return info
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024


def file_info(name: str) -> tuple[Path, dict[str, Any]]:
    clean = _clean_name(name)
    root = workspace_dir().resolve()
    target = root / clean
    if target.parent != root:
        raise ValueError("Caminho inválido.")
    if target.is_symlink() or not target.is_file():
        raise FileNotFoundError("Arquivo não encontrado.")
    resolved = target.resolve()
    if resolved.parent != root:
        raise ValueError("Caminho inválido.")
    info = _entry(target)
    info["path"] = str(target)
    return target, info


def read_bytes(name: str, max_bytes: int | None = None) -> tuple[bytes, dict[str, Any]]:
    target, info = file_info(name)
    limit = MAX_DOWNLOAD_BYTES if max_bytes is None else max_bytes
    if info["size"] > limit:
        label = f"{limit // (1024 * 1024)} MiB" if limit >= 1024 * 1024 else f"{limit} bytes"
        raise OverflowError(f"Arquivo grande demais (limite de {label}).")
    with _LOCK:
        raw = target.read_bytes()
    return raw, info


def delete_file(name: str) -> bool:
    clean = _clean_name(name)
    root = workspace_dir().resolve()
    target = root / clean
    if target.parent != root:
        raise ValueError("Caminho inválido.")
    with _LOCK:
        if target.is_dir() and not target.is_symlink():
            raise IsADirectoryError("Não é possível remover uma pasta.")
        if not target.exists() and not target.is_symlink():
            return False
        target.unlink()
        return True
