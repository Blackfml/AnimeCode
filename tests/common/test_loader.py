"""The Electron loader template is shared across platforms."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import zencode_asar


def test_loader_template_is_shared_and_substituted(monkeypatch):
    js = zencode_asar.loader_js("http://127.0.0.1:41990", 'tok"en')
    assert "__ZENCODE_BASE__" not in js
    assert "__ZENCODE_TOKEN__" not in js
    assert '"http://127.0.0.1:41990"' in js
    assert 'tok\\"en' in js
    assert (ROOT / "src/zencode_loader.js").is_file()
    assert "loader.js" in (ROOT / "zencode_shim/main.js").read_text(encoding="utf-8")

    monkeypatch.setattr(zencode_asar, "daemon_token", lambda create=True: "test-token")
    tag = zencode_asar._loader_tag()
    assert 'id="zencode-loader"' in tag
    assert "test-token" in tag
