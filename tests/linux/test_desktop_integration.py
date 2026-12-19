"""Linux desktop shim and worker launch contracts."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import zencode_asar
import opennexus_themes
import win_job


def test_preexec_fn_matches_platform():
    assert callable(win_job.preexec_fn())


def test_catalog_ready_in_shim_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(opennexus_themes, "STATE_FILE", tmp_path / "desktop_theme.json")
    monkeypatch.setattr(zencode_asar, "PATCH_STATE_FILE", tmp_path / "asar_patch.json")
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))
    monkeypatch.setattr(zencode_asar.shutil, "which", lambda name: None)
    for name in ("ZENCODE_DESKTOP_RUNTIME", "ZENCODE_DESKTOP_SHIM", "ZENCODE_REAL_APP"):
        monkeypatch.delenv(name, raising=False)
    shim = tmp_path / "opencode-desktop-zencode"
    shim.write_text("#!/bin/sh\n", encoding="utf-8")
    shim.chmod(0o755)
    monkeypatch.setenv("ZENCODE_DESKTOP_ENTRY", str(shim))
    assert zencode_asar.integration_mode() == "shim"
    catalog = opennexus_themes.catalog_state()
    assert catalog["ready"] is True
    assert "até 2 segundos" in catalog["message"]
    monkeypatch.delenv("ZENCODE_DESKTOP_ENTRY", raising=False)
    monkeypatch.setattr(zencode_asar, "_shim_launcher", lambda: None)
    assert opennexus_themes.catalog_state()["ready"] is False
