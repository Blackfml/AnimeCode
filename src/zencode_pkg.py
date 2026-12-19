"""Gerenciador de pacotes Termux (aarch64) para o runtime do ZenCode no Android.

Instala arquivos .deb oficiais do Termux no prefixo do APK, resolve
dependências, reescreve caminhos de texto do prefixo Termux e mantém estado
fora de ``usr`` para restaurar pacotes após atualizações do runtime.
"""
from __future__ import annotations

import argparse
import bz2
import contextlib
import gzip
import hashlib
import io
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import ssl
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterable

from zencode_common import brand_name

TERMUX_FILES_ROOT = "/data/data/com.termux/files"
TERMUX_USR = TERMUX_FILES_ROOT + "/usr"
DEFAULT_REPO_URL = "https://packages.termux.dev/apt/termux-main"
INDEX_TTL_SECONDS = 6 * 60 * 60
MAX_INDEX_BYTES = 32 * 1024 * 1024
MAX_DEB_BYTES = 512 * 1024 * 1024
MAX_REWRITE_BYTES = 8 * 1024 * 1024
PKG_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9+._-]*$")

BASE_PACKAGES = frozenset(
    {
        "bash",
        "dash",
        "git",
        "ripgrep",
        "curl",
        "openssh",
        "grep",
        "sed",
        "findutils",
        "diffutils",
        "tar",
        "gzip",
        "xz-utils",
        "bzip2",
        "less",
        "gawk",
        "python",
        "libandroid-support",
        "libandroid-posix-semaphore",
        "openssl",
        "libcurl",
        "zlib",
        "libexpat",
        "libffi",
        "gdbm",
        "liblzma",
        "ncurses",
        "readline",
        "zstd",
        "libc++",
        "libicu",
        "sqlite",
    }
)


class PkgError(RuntimeError):
    pass


def package_prefix() -> Path:
    override = os.environ.get("ZENCODE_PKG_ROOT", "").strip()
    if override:
        return Path(override)
    return Path(sys.prefix)


def state_dir() -> Path:
    override = os.environ.get("ZENCODE_PKG_STATE_DIR", "").strip()
    if override:
        return Path(override)
    return package_prefix().parent / "var" / "lib" / "zencode-pkg"


def cache_dir() -> Path:
    override = os.environ.get("ZENCODE_PKG_CACHE_DIR", "").strip()
    if override:
        return Path(override)
    return package_prefix().parent / "var" / "cache" / "zencode-pkg"


def archives_dir() -> Path:
    return cache_dir() / "archives"


def state_path() -> Path:
    return state_dir() / "state.json"


def index_path() -> Path:
    return state_dir() / "Packages"


def repo_url() -> str:
    return (os.environ.get("ZENCODE_PKG_REPO_URL", "").strip() or DEFAULT_REPO_URL).rstrip("/")


def detect_arch() -> str:
    override = os.environ.get("ZENCODE_PKG_ARCH", "").strip().lower()
    if override:
        return override
    machine = os.uname().machine.lower()
    aliases = {
        "aarch64": "aarch64",
        "arm64": "aarch64",
        "armv7l": "arm",
        "armv8l": "arm",
        "arm": "arm",
        "x86_64": "x86_64",
        "amd64": "x86_64",
        "i686": "i686",
        "i386": "i686",
        "x86": "i686",
    }
    return aliases.get(machine, machine or "aarch64")


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(OSError):
            Path(tmp).unlink(missing_ok=True)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(OSError):
            Path(tmp).unlink(missing_ok=True)


def _ssl_context() -> ssl.SSLContext | None:
    cafile = os.environ.get("SSL_CERT_FILE") or os.environ.get("CURL_CA_BUNDLE")
    if cafile and Path(cafile).is_file():
        return ssl.create_default_context(cafile=cafile)
    return None


def _open_url(url: str, timeout: float = 30.0):
    request = urllib.request.Request(url, headers={"User-Agent": "ZenCode-pkg/1.0"})
    kwargs: dict[str, Any] = {"timeout": timeout}
    context = _ssl_context()
    if url.lower().startswith("https://") and context is not None:
        kwargs["context"] = context
    return urllib.request.urlopen(request, **kwargs)


def _download_bytes(url: str, max_bytes: int = MAX_INDEX_BYTES, timeout: float = 30.0) -> bytes:
    try:
        with _open_url(url, timeout=timeout) as response:
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise PkgError(f"Arquivo grande demais: {url}")
                chunks.append(chunk)
            return b"".join(chunks)
    except urllib.error.HTTPError as exc:
        raise PkgError(f"HTTP {exc.code} ao baixar {url}") from exc
    except urllib.error.URLError as exc:
        raise PkgError(f"Falha de rede ao baixar {url}: {exc.reason}") from exc
    except OSError as exc:
        raise PkgError(f"Falha ao baixar {url}: {exc}") from exc


def download_to_file(url: str, destination: Path, expected_sha256: str = "", max_bytes: int = MAX_DEB_BYTES) -> str:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".pkg-", suffix=".deb", dir=str(destination.parent))
    tmp = Path(tmp_name)
    digest = hashlib.sha256()
    total = 0
    try:
        with os.fdopen(fd, "wb") as out, _open_url(url, timeout=60.0) as response:
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise PkgError(f"Pacote grande demais: {url}")
                out.write(chunk)
                digest.update(chunk)
            out.flush()
            os.fsync(out.fileno())
        actual = digest.hexdigest()
        if expected_sha256 and actual.lower() != expected_sha256.lower():
            raise PkgError(f"SHA256 inválido para {url}")
        os.replace(tmp, destination)
        return actual
    except urllib.error.HTTPError as exc:
        raise PkgError(f"HTTP {exc.code} ao baixar {url}") from exc
    except urllib.error.URLError as exc:
        raise PkgError(f"Falha de rede ao baixar {url}: {exc.reason}") from exc
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)


def parse_packages(text: str) -> list[dict[str, str]]:
    stanzas: list[dict[str, str]] = []
    current: dict[str, str] = {}
    last_key = ""
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if not line.strip():
            if current:
                stanzas.append(current)
                current = {}
                last_key = ""
            continue
        if line[0] in " \t":
            if current and last_key:
                current[last_key] = current[last_key] + "\n" + line.strip()
            continue
        key, sep, value = line.partition(":")
        if not sep:
            continue
        last_key = key.strip()
        current[last_key] = value.strip()
    if current:
        stanzas.append(current)
    return stanzas


def load_index(refresh: bool = False) -> dict[str, dict[str, str]]:
    path = index_path()
    fresh = False
    if path.is_file():
        try:
            age = time.time() - path.stat().st_mtime
            fresh = age < float(os.environ.get("ZENCODE_PKG_INDEX_TTL") or INDEX_TTL_SECONDS)
        except OSError:
            fresh = False
    if refresh or not fresh or not path.is_file():
        arch = detect_arch()
        base = repo_url()
        urls = [
            f"{base}/dists/stable/main/binary-{arch}/Packages.gz",
            f"{base}/dists/stable/main/binary-{arch}/Packages",
        ]
        text = ""
        errors: list[str] = []
        for url in urls:
            try:
                data = _download_bytes(url)
                if url.endswith(".gz"):
                    data = gzip.decompress(data)
                candidate = data.decode("utf-8", errors="replace")
                if "Package:" not in candidate:
                    raise PkgError("índice sem pacotes")
                text = candidate
                break
            except Exception as exc:
                errors.append(str(exc))
        if not text:
            cached = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
            if cached and "Package:" in cached:
                return index_by_name(parse_packages(cached), arch)
            raise PkgError("Não foi possível obter o índice do Termux: " + "; ".join(errors[-2:]))
        _atomic_write_text(path, text)
    raw = path.read_text(encoding="utf-8", errors="replace")
    return index_by_name(parse_packages(raw), detect_arch())


def index_by_name(stanzas: Iterable[dict[str, str]], arch: str) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for stanza in stanzas:
        name = stanza.get("Package", "").strip()
        pkg_arch = stanza.get("Architecture", "").strip()
        if not name or pkg_arch not in (arch, "all"):
            continue
        previous = result.get(name)
        if previous is None or (pkg_arch == arch and previous.get("Architecture") == "all"):
            result[name] = stanza
    return result


def _parse_dep_groups(raw: str) -> list[list[str]]:
    groups: list[list[str]] = []
    for part in (raw or "").split(","):
        alternatives: list[str] = []
        for alt in part.split("|"):
            token = alt.strip()
            if not token:
                continue
            name = re.split(r"[\s(:]", token, maxsplit=1)[0].strip()
            if name and PKG_NAME_RE.match(name):
                alternatives.append(name)
        if alternatives:
            groups.append(alternatives)
    return groups


def package_dep_groups(info: dict[str, str]) -> list[list[str]]:
    return _parse_dep_groups(info.get("Pre-Depends", "")) + _parse_dep_groups(info.get("Depends", ""))


def package_provides(info: dict[str, str]) -> list[str]:
    names: list[str] = []
    for group in _parse_dep_groups(info.get("Provides", "")):
        names.extend(group)
    return names


def resolve_packages(
    index: dict[str, dict[str, str]],
    requested: Iterable[str],
    *,
    installed: Iterable[str] = (),
    base: Iterable[str] = BASE_PACKAGES,
) -> list[str]:
    satisfied = set(installed) | set(base)
    selected: list[str] = []
    visited: set[str] = set()
    visiting: list[str] = []

    def visit(name: str) -> None:
        if name in visited or name in satisfied:
            return
        if name in visiting:
            cycle = " -> ".join(visiting + [name])
            raise PkgError(f"Dependência circular: {cycle}")
        info = index.get(name)
        if info is None:
            raise PkgError(f"Pacote não encontrado no repositório: {name}")
        visiting.append(name)
        for group in package_dep_groups(info):
            for alt in group:
                if alt in visited or alt in satisfied:
                    break
                if alt in index:
                    visit(alt)
                    break
            else:
                raise PkgError(f"{name} depende de pacote ausente: {' | '.join(group)}")
        visiting.pop()
        visited.add(name)
        selected.append(name)

    for name in requested:
        if not PKG_NAME_RE.match(name):
            raise PkgError(f"Nome de pacote inválido: {name}")
        visit(name)
    return selected


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _ar_members(data: bytes) -> dict[str, bytes]:
    if not data.startswith(b"!<arch>\n"):
        raise PkgError("Arquivo .deb inválido (não é ar)")
    members: dict[str, bytes] = {}
    pos = 8
    total = len(data)
    while pos + 60 <= total:
        header = data[pos : pos + 60]
        pos += 60
        name = header[:16].decode("ascii", errors="replace").strip()
        size_raw = header[48:58].decode("ascii", errors="replace").strip()
        try:
            size = int(size_raw)
        except ValueError as exc:
            raise PkgError("Cabeçalho ar inválido") from exc
        payload = data[pos : pos + size]
        if len(payload) != size:
            raise PkgError("Arquivo .deb truncado")
        pos += size + (size % 2)
        if name.startswith("#1/"):
            try:
                name_len = int(name[3:])
            except ValueError:
                continue
            leaf = payload[:name_len].decode("utf-8", errors="replace")
            payload = payload[name_len:]
            name = leaf
        name = name.rstrip("/")
        if name:
            members[name] = payload
    return members


def _payload_rel(name: str) -> PurePosixPath | None:
    normalized = name
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.rstrip("/")
    if normalized in ("", "."):
        return None
    marker = "data/data/com.termux/files/usr"
    if normalized == marker:
        return None
    prefix = marker + "/"
    if not normalized.startswith(prefix):
        if normalized.startswith(("data", "data/data", "data/data/com.termux", "data/data/com.termux/files")):
            return None
        raise PkgError(f"Caminho inesperado no pacote: {name}")
    rel = normalized[len(prefix):]
    pure = PurePosixPath(rel)
    if not rel or pure.is_absolute() or ".." in pure.parts:
        raise PkgError(f"Caminho inválido no pacote: {name}")
    return pure


def _rewrite_link_target(target: str, stage: Path, rel: PurePosixPath, new_root: str) -> str:
    if target.startswith("/"):
        if target == TERMUX_FILES_ROOT or target.startswith(TERMUX_FILES_ROOT + "/"):
            return new_root + target[len(TERMUX_FILES_ROOT):]
        return target
    base = (stage / rel).parent
    resolved = os.path.normpath(str(base / target))
    stage_norm = os.path.normpath(str(stage))
    if resolved != stage_norm and not resolved.startswith(stage_norm + os.sep):
        raise PkgError(f"Link simbólico escapa do prefixo: {rel} -> {target}")
    return target


def _open_data_tar(member_name: str, payload: bytes) -> tarfile.TarFile:
    if member_name.endswith(".tar.xz") or member_name.endswith(".txz"):
        stream: Any = lzma.LZMAFile(io.BytesIO(payload))
    elif member_name.endswith(".tar.gz") or member_name.endswith(".tgz"):
        stream = gzip.GzipFile(fileobj=io.BytesIO(payload))
    elif member_name.endswith(".tar.bz2") or member_name.endswith(".tbz2"):
        stream = bz2.BZ2File(io.BytesIO(payload))
    elif member_name.endswith(".tar"):
        stream = io.BytesIO(payload)
    else:
        raise PkgError(f"Compressão de pacote não suportada: {member_name}")
    return tarfile.open(fileobj=stream, mode="r:")


def extract_deb_to_stage(deb_path: Path, stage: Path, new_root: str | None = None) -> None:
    members = _ar_members(deb_path.read_bytes())
    data_name = next((name for name in members if name.startswith("data.tar")), "")
    if not data_name:
        raise PkgError("Pacote sem data.tar")
    with _open_data_tar(data_name, members[data_name]) as tf:
        hardlinks: list[tuple[PurePosixPath, PurePosixPath]] = []
        for member in tf.getmembers():
            rel = _payload_rel(member.name)
            if rel is None:
                continue
            destination = stage / rel
            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            if member.issym():
                target = _rewrite_link_target(member.linkname, stage, rel, new_root or str(package_prefix().parent))
                destination = stage / rel
                if destination.exists() or destination.is_symlink():
                    destination.unlink()
                os.symlink(target, destination)
                continue
            if member.islnk():
                target_rel = _payload_rel(member.linkname)
                if target_rel is None:
                    raise PkgError(f"Hardlink inválido no pacote: {member.linkname}")
                hardlinks.append((rel, target_rel))
                continue
            if not member.isfile():
                continue
            source = tf.extractfile(member)
            if source is None:
                continue
            data = source.read()
            destination.write_bytes(data)
            mode = (member.mode & 0o777) or 0o644
            os.chmod(destination, mode)
        for rel, target_rel in hardlinks:
            source = stage / target_rel
            destination = stage / rel
            if not source.is_file():
                raise PkgError(f"Hardlink sem destino no pacote: {rel} -> {target_rel}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists() or destination.is_symlink():
                destination.unlink()
            os.link(source, destination)


def _is_binary(data: bytes) -> bool:
    if data.startswith(b"\x7fELF"):
        return True
    return b"\x00" in data[:8192]


def rewrite_stage_prefix(stage: Path, old_root: str, new_root: str) -> None:
    if old_root == new_root:
        return
    old_bytes = old_root.encode("utf-8")
    new_bytes = new_root.encode("utf-8")
    for current, dirs, files in os.walk(stage, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(current) / d).is_symlink()]
        for name in files:
            path = Path(current) / name
            if path.is_symlink():
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > MAX_REWRITE_BYTES:
                continue
            data = path.read_bytes()
            if old_bytes not in data or _is_binary(data):
                continue
            mode = path.stat().st_mode & 0o777
            _atomic_write_bytes(path, data.replace(old_bytes, new_bytes))
            os.chmod(path, mode)


def _collect_state(root: Path) -> list[dict[str, str]]:
    files: list[dict[str, str]] = []
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(current) / d).is_symlink()]
        for name in sorted(names):
            path = Path(current) / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                files.append({"path": rel, "type": "symlink", "target": os.readlink(path)})
            elif path.is_file():
                files.append({"path": rel, "type": "file", "sha256": _sha256_file(path)})
    return files


def _install_stage(stage: Path, prefix: Path) -> list[dict[str, str]]:
    prefix.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, str]] = []
    for current, dirs, files in os.walk(stage, followlinks=False):
        current_path = Path(current)
        rel_dir = current_path.relative_to(stage)
        if str(rel_dir) != ".":
            (prefix / rel_dir).mkdir(parents=True, exist_ok=True)
        for dirname in list(dirs):
            source = current_path / dirname
            if not source.is_symlink():
                continue
            dirs.remove(dirname)
            rel = source.relative_to(stage).as_posix()
            destination = prefix / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists() or destination.is_symlink():
                if destination.is_dir() and not destination.is_symlink():
                    continue
                destination.unlink()
            target = os.readlink(source)
            os.symlink(target, destination)
            manifest.append({"path": rel, "type": "symlink", "target": target})
        for name in sorted(files):
            source = current_path / name
            rel = source.relative_to(stage).as_posix()
            destination = prefix / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            if source.is_symlink():
                target = os.readlink(source)
                if destination.is_dir() and not destination.is_symlink():
                    raise PkgError(f"Destino é diretório: {rel}")
                if destination.exists() or destination.is_symlink():
                    destination.unlink()
                os.symlink(target, destination)
                manifest.append({"path": rel, "type": "symlink", "target": target})
                continue
            data = source.read_bytes()
            mode = source.stat().st_mode & 0o777
            fd, tmp_name = tempfile.mkstemp(prefix=".zencode-pkg-", suffix=".tmp", dir=str(destination.parent))
            tmp = Path(tmp_name)
            try:
                with os.fdopen(fd, "wb") as out:
                    out.write(data)
                os.chmod(tmp, mode)
                if destination.is_dir() and not destination.is_symlink():
                    raise PkgError(f"Destino é diretório: {rel}")
                os.replace(tmp, destination)
            finally:
                with contextlib.suppress(OSError):
                    tmp.unlink(missing_ok=True)
            manifest.append({"path": rel, "type": "file", "sha256": hashlib.sha256(data).hexdigest()})
    return manifest


def _remove_old_files(prefix: Path, old_files: list[dict[str, str]], new_paths: set[str]) -> None:
    for entry in old_files:
        rel = entry.get("path", "")
        if not rel or rel in new_paths:
            continue
        path = prefix / rel
        entry_type = entry.get("type")
        if entry_type == "symlink":
            if path.is_symlink() and os.readlink(path) == entry.get("target"):
                with contextlib.suppress(OSError):
                    path.unlink()
        elif entry_type == "file":
            if path.is_file() and not path.is_symlink():
                with contextlib.suppress(OSError):
                    if _sha256_file(path) == entry.get("sha256"):
                        path.unlink()
        _prune_empty_parents(prefix, path.parent)


def _prune_empty_parents(prefix: Path, directory: Path) -> None:
    current = directory
    prefix_norm = prefix.resolve(strict=False)
    while True:
        try:
            if current.resolve(strict=False) == prefix_norm or prefix_norm not in current.resolve(strict=False).parents:
                break
            current.rmdir()
        except OSError:
            break
        current = current.parent


def _runtime_marker(prefix: Path) -> str:
    marker = prefix / ".zencode-runtime-version"
    try:
        return marker.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def load_state() -> dict[str, Any]:
    path = state_path()
    if not path.is_file():
        return {"runtime": "", "installed": {}, "order": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"runtime": "", "installed": {}, "order": []}
    if not isinstance(data, dict):
        return {"runtime": "", "installed": {}, "order": []}
    data.setdefault("runtime", "")
    installed = data.get("installed")
    if not isinstance(installed, dict):
        data["installed"] = {}
    order = data.get("order")
    if not isinstance(order, list):
        data["order"] = list(data["installed"].keys())
    return data


def save_state(state: dict[str, Any]) -> None:
    _atomic_write_text(state_path(), json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def _archive_name(info: dict[str, str]) -> str:
    leaf = PurePosixPath(info.get("Filename", "")).name
    if not leaf:
        raise PkgError(f"Pacote sem Filename: {info.get('Package', '?')}")
    return leaf


def ensure_archive(info: dict[str, str], log: Callable[[str], None] | None = None) -> Path:
    name = _archive_name(info)
    target = archives_dir() / name
    expected = info.get("SHA256", "").strip().lower()
    if target.is_file():
        if not expected or _sha256_file(target) == expected:
            return target
        with contextlib.suppress(OSError):
            target.unlink()
    filename = info.get("Filename", "").strip()
    if not filename:
        raise PkgError(f"Pacote sem Filename: {info.get('Package', '?')}")
    url = urllib.parse.urljoin(repo_url() + "/", filename)
    if log:
        log(f"Baixando {name}...")
    download_to_file(url, target, expected_sha256=expected)
    return target


def install_deb(info: dict[str, str], deb_path: Path, prefix: Path, old_record: dict[str, Any] | None = None) -> dict[str, Any]:
    tmp_root = prefix.parent / "tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="zencode-pkg-", dir=str(tmp_root)))
    try:
        extract_deb_to_stage(deb_path, stage, str(prefix.parent))
        rewrite_stage_prefix(stage, TERMUX_FILES_ROOT, str(prefix.parent))
        new_files = _install_stage(stage, prefix)
        new_paths = {item["path"] for item in new_files}
        if old_record:
            old_files = old_record.get("files") if isinstance(old_record.get("files"), list) else []
            _remove_old_files(prefix, old_files, new_paths)
        return {
            "version": info.get("Version", ""),
            "arch": info.get("Architecture", ""),
            "archive": _archive_name(info),
            "files": new_files,
            "provides": package_provides(info),
        }
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def _select_install_candidates(
    index: dict[str, dict[str, str]],
    names: Iterable[str],
    state: dict[str, Any],
    *,
    allow_reinstall: bool = False,
) -> tuple[list[str], list[tuple[str, str]]]:
    installed = state.get("installed", {})
    installed_names = set(installed)
    base_only = set(BASE_PACKAGES) - installed_names
    requested = [name for name in names if name]
    actions: list[tuple[str, str]] = []
    resolution_roots: list[str] = []
    for name in requested:
        if not PKG_NAME_RE.match(name):
            raise PkgError(f"Nome de pacote inválido: {name}")
        if name in base_only:
            actions.append((name, "base"))
            continue
        if name in installed:
            old_version = str(installed[name].get("version") or "")
            new_info = index.get(name)
            new_version = str(new_info.get("Version") or "") if new_info else old_version
            if new_info and (new_version != old_version or allow_reinstall):
                resolution_roots.append(name)
            else:
                actions.append((name, "installed"))
            continue
        resolution_roots.append(name)
    skip_for_resolve = set(installed_names) - set(resolution_roots)
    selected = resolve_packages(index, resolution_roots, installed=skip_for_resolve)
    for name in selected:
        old = installed.get(name)
        if old and not allow_reinstall and str(old.get("version") or "") == str(index[name].get("Version") or ""):
            continue
        actions.append((name, "install"))
    return selected, actions


def install_packages(
    names: Iterable[str],
    *,
    refresh: bool = False,
    log: Callable[[str], None] | None = None,
) -> list[tuple[str, str, str]]:
    log = log or (lambda _message: None)
    index = load_index(refresh=refresh)
    prefix = package_prefix()
    state = load_state()
    selected, actions = _select_install_candidates(index, list(names), state)
    results: list[tuple[str, str, str]] = []
    for name, action in actions:
        if action == "base":
            brand = brand_name()
            results.append((name, "", f"já incluído no {brand}"))
            log(f"{name}: já incluído no runtime do {brand}.")
        elif action == "installed":
            version = str(state["installed"].get(name, {}).get("version") or "")
            results.append((name, version, "já instalado"))
            log(f"{name} {version} já está instalado.")
    for name in selected:
        info = index[name]
        old_record = state["installed"].get(name)
        if old_record and str(old_record.get("version") or "") == str(info.get("Version") or ""):
            results.append((name, str(info.get("Version") or ""), "já instalado"))
            continue
        archive = ensure_archive(info, log)
        log(f"Extraindo {name} {info.get('Version', '')}...")
        record = install_deb(info, archive, prefix, old_record=old_record)
        state["installed"][name] = record
        order = state.setdefault("order", [])
        if name in order:
            order.remove(name)
        order.append(name)
        state["runtime"] = _runtime_marker(prefix)
        save_state(state)
        results.append((name, record["version"], "instalado"))
        log(f"Instalado: {name} {record['version']}")
    return results


def uninstall_packages(names: Iterable[str], *, log: Callable[[str], None] | None = None) -> list[tuple[str, str]]:
    log = log or (lambda _message: None)
    prefix = package_prefix()
    state = load_state()
    installed = state.get("installed", {})
    results: list[tuple[str, str]] = []
    for name in names:
        record = installed.get(name)
        if not record:
            results.append((name, "não instalado"))
            log(f"{name}: não está instalado.")
            continue
        files = record.get("files") if isinstance(record.get("files"), list) else []
        for entry in reversed(files):
            rel = entry.get("path", "")
            if not rel:
                continue
            path = prefix / rel
            if entry.get("type") == "symlink":
                if path.is_symlink() and os.readlink(path) == entry.get("target"):
                    with contextlib.suppress(OSError):
                        path.unlink()
                    _prune_empty_parents(prefix, path.parent)
            elif entry.get("type") == "file":
                if path.is_file() and not path.is_symlink():
                    try:
                        if _sha256_file(path) == entry.get("sha256"):
                            path.unlink()
                            _prune_empty_parents(prefix, path.parent)
                    except OSError:
                        pass
        del installed[name]
        state["order"] = [item for item in state.get("order", []) if item != name]
        save_state(state)
        results.append((name, "removido"))
        log(f"Removido: {name}")
    return results


def restore_installed(
    *,
    log: Callable[[str], None] | None = None,
    force: bool = False,
) -> tuple[list[str], list[str]]:
    log = log or (lambda _message: None)
    prefix = package_prefix()
    state = load_state()
    installed = state.get("installed", {})
    if not installed:
        return [], []
    marker = _runtime_marker(prefix)
    runtime_changed = force or str(state.get("runtime") or "") != marker
    restored: list[str] = []
    errors: list[str] = []
    index: dict[str, dict[str, str]] | None = None
    for name in list(state.get("order", [])) + [n for n in installed if n not in state.get("order", [])]:
        record = installed.get(name)
        if not record:
            continue
        files = record.get("files") if isinstance(record.get("files"), list) else []
        missing = False
        for entry in files:
            path = prefix / str(entry.get("path") or "")
            if entry.get("type") == "symlink":
                if not path.is_symlink():
                    missing = True
                    break
            elif not path.is_file():
                missing = True
                break
        if not runtime_changed and not missing:
            continue
        archive = archives_dir() / str(record.get("archive") or "")
        if not archive.is_file():
            archive = Path(str(record.get("archive_path") or ""))
        if not archive.is_file():
            errors.append(f"{name}: arquivo .deb ausente no cache")
            continue
        info = {
            "Package": name,
            "Version": str(record.get("version") or ""),
            "Architecture": str(record.get("arch") or detect_arch()),
            "Filename": str(record.get("archive") or archive.name),
            "Provides": ", ".join(record.get("provides") or []),
        }
        if index is not None and name in index:
            info = index[name]
        try:
            log(f"Restaurando {name} {record.get('version', '')}...")
            new_record = install_deb(info, archive, prefix, old_record=None if runtime_changed else record)
            new_record["archive"] = str(record.get("archive") or archive.name)
            new_record["provides"] = record.get("provides") or new_record.get("provides") or []
            installed[name] = new_record
            restored.append(name)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    if runtime_changed or restored:
        state["runtime"] = marker
        save_state(state)
    return restored, errors


def _print_installed(state: dict[str, Any]) -> None:
    installed = state.get("installed", {})
    if not installed:
        print("Nenhum pacote instalado via pkg.")
        return
    for name in state.get("order", []) + [n for n in installed if n not in state.get("order", [])]:
        record = installed.get(name)
        if record:
            print(f"{name} {record.get('version', '')}")


def _search(index: dict[str, dict[str, str]], query: str) -> list[tuple[str, dict[str, str]]]:
    needle = query.casefold()
    matches = []
    for name in sorted(index):
        info = index[name]
        haystack = f"{name} {info.get('Description', '')}".casefold()
        if needle in haystack:
            matches.append((name, info))
    return matches


def _cmd_search(args: argparse.Namespace) -> int:
    index = load_index(refresh=args.refresh)
    query = " ".join(args.query).strip()
    if not query:
        print(f"{len(index)} pacotes disponíveis. Use: pkg search <termo>")
        return 0
    matches = _search(index, query)
    if not matches:
        print(f"Nenhum pacote encontrado para: {query}")
        return 1
    limit = 80
    for name, info in matches[:limit]:
        desc = (info.get("Description") or "").splitlines()[0]
        print(f"{name} - {desc} ({info.get('Version', '')})")
    if len(matches) > limit:
        print(f"... e mais {len(matches) - limit} resultados; refine a busca.")
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    index = load_index(refresh=args.refresh)
    name = args.package.strip()
    info = index.get(name)
    if info is None:
        installed = load_state().get("installed", {}).get(name)
        if installed:
            print(f"{name} {installed.get('version', '')} (instalado, fora do índice atual)")
            return 0
        print(f"Pacote não encontrado: {name}", file=sys.stderr)
        return 1
    installed = name in load_state().get("installed", {})
    print(f"Pacote: {name}")
    print(f"Versão: {info.get('Version', '')}")
    print(f"Arquitetura: {info.get('Architecture', '')}")
    if installed:
        print("Instalado: sim")
    if info.get("Depends"):
        print(f"Dependências: {info.get('Depends')}")
    if info.get("Description"):
        print("Descrição: " + info.get("Description", "").replace("\n", " "))
    if info.get("Homepage"):
        print(f"Site: {info.get('Homepage')}")
    if info.get("Installed-Size"):
        print(f"Tamanho instalado: {info.get('Installed-Size')} KB")
    return 0


def _cmd_list_installed(_args: argparse.Namespace) -> int:
    _print_installed(load_state())
    return 0


def _cmd_list_all(args: argparse.Namespace) -> int:
    index = load_index(refresh=args.refresh)
    for name in sorted(index):
        desc = (index[name].get("Description") or "").splitlines()[0]
        print(f"{name} {index[name].get('Version', '')} - {desc}")
    return 0


def _cmd_install(args: argparse.Namespace) -> int:
    print("Obtendo índice do Termux...")
    load_index(refresh=True)
    names = list(args.packages)
    results = install_packages(names, refresh=False, log=print)
    if not results:
        print("Nada a fazer.")
        return 0
    installed_now = [item for item in results if item[2] == "instalado"]
    if installed_now:
        names_text = ", ".join(f"{name} {version}" for name, version, _status in installed_now)
        print(f"Concluído: {names_text}")
    return 0


def _cmd_upgrade(args: argparse.Namespace) -> int:
    state = load_state()
    installed = state.get("installed", {})
    names = list(args.packages) if args.packages else list(installed)
    for name in names:
        if name not in installed:
            print(f"{name}: não está instalado.")
    names = [name for name in names if name in installed]
    if not names:
        return 0
    print("Obtendo índice do Termux...")
    index = load_index(refresh=True)
    pending: list[str] = []
    for name in names:
        current = str(installed[name].get("version") or "")
        available = str(index.get(name, {}).get("Version") or "")
        if available and available != current:
            pending.append(name)
        else:
            print(f"{name} {current} já está atualizado.")
    if not pending:
        return 0
    results = install_packages(pending, refresh=False, log=print)
    if results:
        print("Atualização concluída.")
    return 0


def _cmd_uninstall(args: argparse.Namespace) -> int:
    results = uninstall_packages(args.packages, log=print)
    return 0 if any(status == "removido" for _name, status in results) else 1


def _cmd_update(_args: argparse.Namespace) -> int:
    index = load_index(refresh=True)
    print(f"Índice atualizado: {len(index)} pacotes disponíveis para {detect_arch()}.")
    return 0


def _cmd_files(args: argparse.Namespace) -> int:
    record = load_state().get("installed", {}).get(args.package)
    if not record:
        print(f"{args.package}: não está instalado.", file=sys.stderr)
        return 1
    for entry in record.get("files", []):
        print(entry.get("path", ""))
    return 0


def _cmd_restore(_args: argparse.Namespace) -> int:
    restored, errors = restore_installed(log=print)
    if restored:
        print("Pacotes restaurados: " + ", ".join(restored))
    else:
        print("Nenhum pacote precisou de restauração.")
    for error in errors:
        print(f"Erro ao restaurar: {error}", file=sys.stderr)
    return 1 if errors else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pkg",
        description=f"Instala pacotes oficiais do Termux no runtime do {brand_name()} (aarch64).",
    )
    sub = parser.add_subparsers(dest="command")

    p_install = sub.add_parser("install", aliases=["add"], help="instala pacotes e dependências")
    p_install.add_argument("-y", "--yes", action="store_true", help="aceito por compatibilidade")
    p_install.add_argument("packages", nargs="+")
    p_install.set_defaults(func=_cmd_install)

    p_uninstall = sub.add_parser("uninstall", aliases=["remove", "del"], help="remove pacotes instalados")
    p_uninstall.add_argument("packages", nargs="+")
    p_uninstall.set_defaults(func=_cmd_uninstall)

    p_search = sub.add_parser("search", help="busca pacotes no repositório")
    p_search.add_argument("--refresh", action="store_true")
    p_search.add_argument("query", nargs="*")
    p_search.set_defaults(func=_cmd_search)

    p_list_installed = sub.add_parser("list-installed", help="lista pacotes instalados")
    p_list_installed.set_defaults(func=_cmd_list_installed)

    p_list_all = sub.add_parser("list-all", help="lista todos os pacotes do índice")
    p_list_all.add_argument("--refresh", action="store_true")
    p_list_all.set_defaults(func=_cmd_list_all)

    p_show = sub.add_parser("show", help="mostra detalhes de um pacote")
    p_show.add_argument("--refresh", action="store_true")
    p_show.add_argument("package")
    p_show.set_defaults(func=_cmd_show)

    p_update = sub.add_parser("update", help="atualiza o índice de pacotes")
    p_update.set_defaults(func=_cmd_update)

    p_upgrade = sub.add_parser("upgrade", help="atualiza pacotes instalados")
    p_upgrade.add_argument("packages", nargs="*")
    p_upgrade.set_defaults(func=_cmd_upgrade)

    p_files = sub.add_parser("files", help="lista arquivos de um pacote instalado")
    p_files.add_argument("package")
    p_files.set_defaults(func=_cmd_files)

    p_restore = sub.add_parser("restore", help="restaura pacotes após atualização do runtime")
    p_restore.set_defaults(func=_cmd_restore)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return int(args.func(args) or 0)
    except PkgError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Cancelado.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
