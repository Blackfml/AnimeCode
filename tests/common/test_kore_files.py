from __future__ import annotations

from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import kore_common
import kore_daemon
import kore_files
import kore_mobile


@pytest.fixture()
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(kore_common, "KORE_DIR", tmp_path / "Kore")
    monkeypatch.delenv("KORE_WORKSPACE_DIR", raising=False)
    return tmp_path / "Kore" / "workspace"


def test_workspace_is_persistent_and_lists_uploaded_files(workspace: Path) -> None:
    data = b"print('ola')\n"
    saved = kore_files.save_stream(__import__("io").BytesIO(data), "main.py", len(data))
    assert saved["name"] == "main.py"
    assert saved["overwritten"] is False
    assert (workspace / "main.py").read_bytes() == data

    state = kore_files.state()
    assert state["ok"] is True
    assert state["dir"] == str(workspace.resolve())
    assert [f["name"] for f in state["files"]] == ["main.py"]
    assert state["max_upload_bytes"] == kore_files.MAX_UPLOAD_BYTES


def test_upload_overwrites_atomically_and_rejects_paths(workspace: Path) -> None:
    kore_files.save_stream(__import__("io").BytesIO(b"v1"), "nota.txt", 2)
    saved = kore_files.save_stream(__import__("io").BytesIO(b"v2"), "nota.txt", 2)
    assert saved["overwritten"] is True
    assert (workspace / "nota.txt").read_bytes() == b"v2"

    for bad in ("../fora.txt", "pasta/arquivo.txt", "..", "", "ruim\x00.txt"):
        with pytest.raises(ValueError):
            kore_files.save_stream(__import__("io").BytesIO(b"x"), bad, 1)
    assert not (workspace.parent / "fora.txt").exists()


def test_incomplete_upload_cleans_temp_file(workspace: Path) -> None:
    import io
    import pytest as _pytest

    with _pytest.raises(ValueError):
        kore_files.save_stream(io.BytesIO(b"abc"), "parcial.bin", 10)
    assert not list(workspace.glob(".__animecode_upload_*"))
    assert not (workspace / "parcial.bin").exists()


def test_delete_file_never_leaves_workspace(workspace: Path) -> None:
    kore_files.save_stream(__import__("io").BytesIO(b"x"), "apagar.txt", 1)
    assert kore_files.delete_file("apagar.txt") is True
    assert kore_files.delete_file("apagar.txt") is False
    with pytest.raises(ValueError):
        kore_files.delete_file("../settings.json")


def test_daemon_upload_list_and_delete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(kore_common, "KORE_DIR", tmp_path / "Kore")
    monkeypatch.setattr(kore_common, "DAEMON_TOKEN_FILE", tmp_path / "daemon.token")
    monkeypatch.setattr(kore_daemon._KoreHandler, "_cached_token", None)
    monkeypatch.setattr(kore_daemon, "append_log", lambda *args, **kwargs: None)
    monkeypatch.delenv("KORE_WORKSPACE_DIR", raising=False)
    tok = kore_common.daemon_token(create=True)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), kore_daemon._KoreHandler)
    port = srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{port}"
        raw = b"#!/bin/sh\necho animecode\n"
        name = "script.sh"
        req = urllib.request.Request(
            base + "/api/files/upload?name=" + urllib.parse.quote(name),
            data=raw,
            headers={"Content-Type": "application/octet-stream", "X-Kore-Token": tok},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            uploaded = json.loads(resp.read().decode("utf-8"))
        assert uploaded["ok"] is True
        assert uploaded["file"]["name"] == name
        assert (tmp_path / "Kore" / "workspace" / name).read_bytes() == raw

        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + "/api/files", timeout=3)
        assert exc.value.code == 403

        req = urllib.request.Request(base + "/api/files", headers={"X-Kore-Token": tok})
        with urllib.request.urlopen(req, timeout=3) as resp:
            state = json.loads(resp.read().decode("utf-8"))
        assert state["ok"] is True
        assert [f["name"] for f in state["files"]] == [name]

        req = urllib.request.Request(
            base + "/api/files/delete",
            data=json.dumps({"name": name}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Kore-Token": tok},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            deleted = json.loads(resp.read().decode("utf-8"))
        assert deleted["ok"] is True and deleted["deleted"] is True
        assert not (tmp_path / "Kore" / "workspace" / name).exists()
    finally:
        srv.shutdown()
        srv.server_close()


def test_apk_opencode_runs_in_persistent_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log = tmp_path / "spawn.log"
    proc = kore_mobile._spawn_logged(
        [sys.executable, "-c", "import os; print(os.getcwd())"],
        os.environ.copy(),
        log,
        cwd=tmp_path,
    )
    proc.wait(timeout=5)
    assert log.read_text(encoding="utf-8").strip() == str(tmp_path)
