from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import zencode_daemon
import zencode_plugins
from zencode_ui_js import build_zencode_bundle_js


class _FakeResp:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n: int = -1) -> bytes:
        return self._payload


def _make_zip(manifest_name: str, manifest: dict, files: dict[str, bytes | str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        if manifest is not None:
            zf.writestr(f"repo-main/{manifest_name}", json.dumps(manifest))
        for name, content in files.items():
            zf.writestr(f"repo-main/{name}", content)
    return buf.getvalue()


def _install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, zip_payload: bytes, repo: str = "https://github.com/test/pl") -> dict:
    monkeypatch.setattr(zencode_plugins, "PLUGINS_DIR", tmp_path)
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=25: _FakeResp(zip_payload))
    return zencode_plugins.install_from_repo(repo, "main")


def test_kore_json_manifest_keeps_permissions_and_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _make_zip(
        "kore.json",
        {
            "id": "kore-media-downloader",
            "name": "Media",
            "version": "1.0.0",
            "entry_js": "index.js",
            "entry_css": "style.css",
            "permissions": ["ui.inject", "ui.network", "storage.read"],
        },
        {"index.js": "console.log('media');", "style.css": ".x{color:red}", "assets/pic.png": b"\x89PNG\r\n\x1a\nDATA"},
    )
    res = _install(tmp_path, monkeypatch, payload, "https://github.com/test/kore-media-downloader")
    assert res["ok"] is True
    assert res["plugin"]["permissions"] == ["ui.inject", "ui.network", "storage.read"]
    assert res["plugin"]["entry_js"] == "index.js"
    bundle = zencode_plugins.active_bundle()
    assert bundle["revision"]
    assert bundle["scripts"][0]["permissions"] == ["ui.inject", "ui.network", "storage.read"]
    assert "console.log('media')" in bundle["scripts"][0]["js"]
    assert bundle["plugins"][0]["id"] == "kore-media-downloader"
    raw, ctype = zencode_plugins.read_asset("kore-media-downloader", "assets/pic.png")
    assert ctype == "image/png" and raw.endswith(b"DATA")


def test_read_asset_blocks_traversal_and_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _make_zip("kore.json", {"id": "pl", "name": "P", "entry_js": "index.js"}, {"index.js": "x", "assets/a.json": "[]"})
    _install(tmp_path, monkeypatch, payload)
    with pytest.raises(ValueError):
        zencode_plugins.read_asset("pl", "../secret")
    with pytest.raises(FileNotFoundError):
        zencode_plugins.read_asset("pl", "assets/nope.png")
    with pytest.raises(FileNotFoundError):
        zencode_plugins.read_asset("other", "assets/a.json")


def test_install_rejects_native_opencode_plugin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _make_zip(
        None,
        {},
        {
            "package.json": json.dumps({"name": "dns-fast"}),
            "index.ts": "export default {}",
            "plugin/tool.ts": "export const x = 1",
        },
    )
    with pytest.raises(ValueError, match="interface"):
        _install(tmp_path, monkeypatch, payload, "https://github.com/test/dns-fast")
    assert not (tmp_path / "dns-fast").exists()
    assert "dns-fast" not in zencode_plugins._load_installed()


def test_plugin_asset_route(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _make_zip("kore.json", {"id": "pl", "name": "P", "entry_js": "index.js"}, {"index.js": "x", "assets/a.json": '{"ok":1}'})
    orig_urlopen = urllib.request.urlopen
    _install(tmp_path, monkeypatch, payload)
    monkeypatch.setattr(urllib.request, "urlopen", orig_urlopen)
    monkeypatch.setattr(zencode_daemon, "zencode_plugins", zencode_plugins)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), zencode_daemon._ZenCodeHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_port}"
        with urllib.request.urlopen(base + "/api/plugins/asset?id=pl&path=assets/a.json", timeout=3) as resp:
            assert resp.status == 200
            assert json.loads(resp.read()) == {"ok": 1}
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(base + "/api/plugins/asset?id=pl&path=../x", timeout=3)
        assert exc.value.code in (400, 404)
    finally:
        srv.shutdown()
        srv.server_close()


def test_android_plugin_host_api_and_aliases() -> None:
    src = (ROOT / "src" / "zencode_ui_js.py").read_text(encoding="utf-8")
    js = build_zencode_bundle_js()
    for needle in (
        "registerPanel(panel) { registerPluginPanel(panel); }",
        "unregisterPanel(id) { unregisterPluginPanel(id); }",
        "window.Kore = window.ZenCode;",
        "window.kore = window.ZenCode;",
        "new Function('zencode', 'kore', 'Kore', 'fetch', 'XMLHttpRequest', 'localStorage', item.js)",
        "krPluginMountSlot",
        "mountPluginPanel()",
        "pluginPanels",
    ):
        assert needle in src, needle
    assert "registerPanel" in js and "krPluginMountSlot" in js
    assert "Plugins instalados" in src


def test_old_install_refreshes_kore_manifest_permissions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(zencode_plugins, "PLUGINS_DIR", tmp_path)
    pdir = tmp_path / "downloader-mp43"
    pdir.mkdir()
    (pdir / "kore.json").write_text(json.dumps({
        "id": "kore-media-downloader",
        "name": "Media",
        "entry_js": "index.js",
        "permissions": ["ui.inject", "ui.network", "storage.read"],
    }), encoding="utf-8")
    (pdir / "index.js").write_text("console.log('ok');", encoding="utf-8")
    zencode_plugins._save_installed({
        "downloader-mp43": {
            "id": "downloader-mp43", "name": "Baixe Musicas", "version": "1.0.13",
            "entry_js": "", "entry_css": "", "permissions": ["ui.inject"],
            "enabled": True, "repo": "https://github.com/RyanNXZ9/kore-media-downloader", "branch": "main",
        }
    })
    bundle = zencode_plugins.active_bundle()
    assert len(bundle["scripts"]) == 1
    assert bundle["scripts"][0]["id"] == "downloader-mp43"
    assert bundle["scripts"][0]["permissions"] == ["ui.inject", "ui.network", "storage.read"]
    assert bundle["plugins"][0]["entry_js"] == "index.js"
    assert bundle["plugins"][0]["compatible"] is True


def test_android_blob_download_bridge_contract() -> None:
    java = (ROOT / "packaging" / "android" / "src" / "com" / "kore" / "mobile" / "MainActivity.java").read_text(encoding="utf-8")
    js = (ROOT / "src" / "zencode_ui_js.py").read_text(encoding="utf-8")
    for needle in ("beginBlobDownload", "appendBlobChunk", "finishBlobDownload", "cancelBlobDownload"):
        assert needle in java, needle
        assert needle in js, needle
    assert "MediaStore.Downloads.EXTERNAL_CONTENT_URI" in java
    assert "href.startsWith('blob:')" in js
