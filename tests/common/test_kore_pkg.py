from __future__ import annotations

import gzip
import hashlib
import io
import json
import lzma
import os
from pathlib import Path
import sys
import tarfile
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import kore_common
import kore_pkg


def _ar_member(name: str, data: bytes) -> bytes:
    header = (
        f"{name:<16}{int(time.time()):<12}{0:<6}{0:<6}{0o100644:<8o}{len(data):<10}`\n"
    ).encode("ascii")
    return header + data + (b"\n" if len(data) % 2 else b"")


def _make_deb(
    path: Path,
    *,
    files: dict[str, bytes] | None = None,
    symlinks: dict[str, str] | None = None,
    mode: int = 0o755,
) -> None:
    root = "data/data/com.termux/files/usr"
    tar_buffer = io.BytesIO()
    with tarfile.open(fileobj=tar_buffer, mode="w:xz") as tf:
        for rel, content in (files or {}).items():
            info = tarfile.TarInfo(f"{root}/{rel}")
            info.size = len(content)
            info.mode = mode if rel.startswith("bin/") else 0o644
            tf.addfile(info, io.BytesIO(content))
        for rel, target in (symlinks or {}).items():
            info = tarfile.TarInfo(f"{root}/{rel}")
            info.type = tarfile.SYMTYPE
            info.linkname = target
            info.mode = 0o777
            tf.addfile(info)
    control = b"Package: demo\nVersion: 1.0\nArchitecture: aarch64\n"
    control_buffer = io.BytesIO()
    with tarfile.open(fileobj=control_buffer, mode="w:xz") as tf:
        info = tarfile.TarInfo("./control")
        info.size = len(control)
        tf.addfile(info, io.BytesIO(control))
    data = b"!<arch>\n"
    data += _ar_member("debian-binary", b"2.0\n")
    data += _ar_member("control.tar.xz", control_buffer.getvalue())
    data += _ar_member("data.tar.xz", tar_buffer.getvalue())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _make_repo(root: Path, packages: dict[str, dict[str, object]]) -> Path:
    repo = root / "termux-main"
    stanza_lines: list[str] = []
    for name, spec in packages.items():
        files = spec.get("files") or {}
        symlinks = spec.get("symlinks") or {}
        version = str(spec.get("version") or "1.0")
        arch = str(spec.get("arch") or "aarch64")
        filename = f"pool/main/{name}/{name}_{version}_{arch}.deb"
        deb_path = repo / filename
        _make_deb(deb_path, files=files, symlinks=symlinks)
        payload = deb_path.read_bytes()
        lines = [
            f"Package: {name}",
            f"Version: {version}",
            f"Architecture: {arch}",
            f"Filename: {filename}",
            f"Size: {len(payload)}",
            f"SHA256: {hashlib.sha256(payload).hexdigest()}",
            f"Description: {spec.get('description') or name}",
        ]
        if spec.get("depends"):
            lines.append(f"Depends: {spec['depends']}")
        if spec.get("provides"):
            lines.append(f"Provides: {spec['provides']}")
        stanza_lines.append("\n".join(lines))
    index_bytes = ("\n\n".join(stanza_lines) + "\n").encode("utf-8")
    index_path = repo / "dists/stable/main/binary-aarch64/Packages.gz"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_bytes(gzip.compress(index_bytes))
    return repo


@pytest.fixture()
def pkg_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    prefix = tmp_path / "files" / "usr"
    prefix.mkdir(parents=True)
    monkeypatch.setenv("KORE_PKG_ROOT", str(prefix))
    monkeypatch.setenv("KORE_PKG_ARCH", "aarch64")
    monkeypatch.setenv("KORE_PKG_INDEX_TTL", "0")
    monkeypatch.delenv("KORE_PKG_STATE_DIR", raising=False)
    monkeypatch.delenv("KORE_PKG_CACHE_DIR", raising=False)
    repo = _make_repo(
        tmp_path / "repo",
        {
            "libdemo": {
                "version": "1.0",
                "provides": "demo-api",
                "files": {"lib/libdemo.txt": b"lib /data/data/com.termux/files/usr/etc/demo\n"},
            },
            "demo": {
                "version": "2.0",
                "depends": "libdemo (>= 1.0)",
                "description": "Ferramenta de demonstração",
                "files": {
                    "bin/demo": (
                        b"#!/data/data/com.termux/files/usr/bin/bash\n"
                        b"echo /data/data/com.termux/files/usr/share/demo\n"
                    ),
                    "share/demo/data.txt": b"dados em /data/data/com.termux/files/home\n",
                    "lib/libfake.so": b"\x7fELF\x00/data/data/com.termux/files/usr/lib\n",
                },
                "symlinks": {
                    "bin/demo-link": "demo",
                    "bin/demo-abs": "/data/data/com.termux/files/usr/bin/demo",
                },
            },
            "other": {
                "version": "1.0",
                "files": {"bin/other": b"#!/bin/sh\necho other\n"},
            },
        },
    )
    monkeypatch.setenv("KORE_PKG_REPO_URL", repo.as_uri())
    return {"prefix": prefix, "repo": repo, "root": tmp_path}


def test_parse_packages_handles_multiline_fields() -> None:
    stanzas = kore_pkg.parse_packages(
        "Package: demo\nVersion: 1.0\nDescription: short\n continuation\nDepends: a, b | c\n\n"
    )
    assert len(stanzas) == 1
    assert stanzas[0]["Package"] == "demo"
    assert stanzas[0]["Description"] == "short\ncontinuation"
    assert kore_pkg._parse_dep_groups(stanzas[0]["Depends"]) == [["a"], ["b", "c"]]


def test_resolve_packages_orders_dependencies_and_uses_alternatives() -> None:
    index = {
        "app": {"Package": "app", "Depends": "libx | liby, bash"},
        "liby": {"Package": "liby"},
    }
    assert kore_pkg.resolve_packages(index, ["app"]) == ["liby", "app"]
    with pytest.raises(kore_pkg.PkgError):
        kore_pkg.resolve_packages({"a": {"Depends": "missing"}}, ["a"])
    with pytest.raises(kore_pkg.PkgError):
        kore_pkg.resolve_packages({"a": {"Depends": "b"}, "b": {"Depends": "a"}}, ["a"])


def test_install_rewrites_prefix_extracts_links_and_persists_state(pkg_env: dict[str, Path]) -> None:
    prefix = pkg_env["prefix"]
    logs: list[str] = []
    results = kore_pkg.install_packages(["demo"], log=logs.append)
    assert [name for name, _version, _status in results] == ["libdemo", "demo"]
    assert logs

    new_root = str(prefix.parent)
    script = prefix / "bin/demo"
    assert script.read_text(encoding="utf-8") == (
        f"#!{new_root}/usr/bin/bash\necho {new_root}/usr/share/demo\n"
    )
    assert os.access(script, os.X_OK)
    assert (prefix / "bin/demo-link").is_symlink()
    assert os.readlink(prefix / "bin/demo-link") == "demo"
    assert os.readlink(prefix / "bin/demo-abs") == f"{new_root}/usr/bin/demo"
    assert (prefix / "share/demo/data.txt").read_text(encoding="utf-8") == f"dados em {new_root}/home\n"
    fake_elf = (prefix / "lib/libfake.so").read_bytes()
    assert fake_elf == b"\x7fELF\x00/data/data/com.termux/files/usr/lib\n"

    state = json.loads(kore_pkg.state_path().read_text(encoding="utf-8"))
    assert state["order"] == ["libdemo", "demo"]
    assert state["installed"]["demo"]["version"] == "2.0"
    assert state["installed"]["libdemo"]["provides"] == ["demo-api"]

    search = kore_pkg._search(kore_pkg.load_index(), "demonstração")
    assert [name for name, _info in search] == ["demo"]
    assert kore_pkg.uninstall_packages(["demo"], log=logs.append) == [("demo", "removido")]
    assert not (prefix / "bin/demo").exists()
    assert not (prefix / "bin/demo-link").is_symlink()
    assert not (prefix / "share/demo/data.txt").exists()
    assert (prefix / "lib/libdemo.txt").exists()
    assert kore_pkg.uninstall_packages(["libdemo"]) == [("libdemo", "removido")]
    assert not (prefix / "lib/libdemo.txt").exists()


def test_upgrade_and_restore_after_runtime_update(pkg_env: dict[str, Path]) -> None:
    prefix = pkg_env["prefix"]
    kore_pkg.install_packages(["demo"])
    marker = prefix / ".kore-runtime-version"
    marker.write_text("13", encoding="utf-8")
    state = kore_pkg.load_state()
    state["runtime"] = "12"
    kore_pkg.save_state(state)

    (prefix / "bin/demo").unlink()
    restored, errors = kore_pkg.restore_installed()
    assert errors == []
    assert "demo" in restored
    assert (prefix / "bin/demo").is_file()
    assert kore_pkg.load_state()["runtime"] == "13"

    import shutil

    shutil.rmtree(prefix)
    prefix.mkdir(parents=True)
    marker.write_text("14", encoding="utf-8")
    restored, errors = kore_pkg.restore_installed()
    assert errors == []
    assert set(restored) == {"libdemo", "demo"}
    assert (prefix / "bin/demo").is_file()
    assert (prefix / "share/demo/data.txt").is_file()
    assert kore_pkg.load_state()["runtime"] == "14"


def test_uninstall_keeps_modified_files(pkg_env: dict[str, Path]) -> None:
    prefix = pkg_env["prefix"]
    kore_pkg.install_packages(["other"])
    target = prefix / "bin/other"
    target.write_text("modificado", encoding="utf-8")
    kore_pkg.uninstall_packages(["other"])
    assert target.read_text(encoding="utf-8") == "modificado"
    assert "other" not in kore_pkg.load_state()["installed"]


def test_base_package_is_reported_without_download(pkg_env: dict[str, Path]) -> None:
    results = kore_pkg.install_packages(["bash"])
    assert results == [("bash", "", f"já incluído no {kore_common.brand_name()}")]
