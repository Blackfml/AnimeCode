from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import zencode_backup
import zencode_common
import zencode_platform
import zencode_plugins


def _isolate(tmp_path: Path, monkeypatch) -> Path:
    config = tmp_path / "config"
    config.mkdir()
    zencode = tmp_path / "zencode"
    plugins = zencode / "plugins"
    plugins.mkdir(parents=True)
    logs = zencode / "logs"
    logs.mkdir(parents=True)
    monkeypatch.setenv("ZENCODE_OPENCODE_CONFIG_DIR", str(config))
    monkeypatch.setattr(zencode_common, "ZENCODE_DIR", zencode)
    monkeypatch.setattr(zencode_common, "PLUGINS_DIR", plugins)
    monkeypatch.setattr(zencode_common, "LOGS_DIR", logs)
    monkeypatch.setattr(zencode_common, "DAEMON_LOG", logs / "zencode.log")
    monkeypatch.setattr(zencode_common, "SETTINGS_FILE", zencode / "settings.json")
    monkeypatch.setattr(zencode_plugins, "PLUGINS_DIR", plugins)
    monkeypatch.setattr(zencode_plugins, "LOGS_DIR", logs)
    return config


def test_plugin_server_starts_and_stops(tmp_path: Path, monkeypatch) -> None:
    _isolate(tmp_path, monkeypatch)
    plugin_dir = zencode_plugins.PLUGINS_DIR / "demo"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "server.py").write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    zencode_plugins._save_installed({"demo": {"id": "demo", "name": "Demo", "enabled": True, "native": False}})
    try:
        started = zencode_plugins.start_server("demo")
        assert started["ok"] is True
        assert started["running"] is True
        assert started["pid"] > 1
        status = zencode_plugins.server_status("demo")
        assert status["running"] is True and status["available"] is True
        stopped = zencode_plugins.stop_server("demo")
        assert stopped["ok"] is True
        assert stopped["running"] is False
        assert not (plugin_dir / "_server.pid").exists()
        assert zencode_plugins.server_status("demo")["running"] is False
    finally:
        zencode_plugins.stop_server("demo")

    (plugin_dir / "server.py").unlink()
    missing = zencode_plugins.server_status("demo")
    assert missing["ok"] is False and missing["available"] is False


def test_backup_restore_roundtrip_and_diagnostics(tmp_path: Path, monkeypatch) -> None:
    config = _isolate(tmp_path, monkeypatch)
    monkeypatch.delenv("ZENCODE_APP", raising=False)
    zencode_common.save_settings({"full_access": True, "registry_url": "https://example.test/registry.json"})

    agents = zencode_platform.opencode_config_dir() / "agents"
    agents.mkdir(parents=True)
    (agents / "analista.md").write_text("---\nname: analista\n---\nAnalise o projeto.\n", encoding="utf-8")
    skills = zencode_platform.opencode_config_dir() / "skills"
    (skills / "minha-skill").mkdir(parents=True)
    (skills / "minha-skill" / "SKILL.md").write_text("# Minha skill\n", encoding="utf-8")

    zencode_plugins.PLUGINS_DIR.joinpath("demo").mkdir()
    (zencode_plugins.PLUGINS_DIR / "demo" / "index.js").write_text("console.log('demo');\n", encoding="utf-8")
    native_dir = config / "plugin" / "dark-moon"
    native_dir.mkdir(parents=True)
    (native_dir / "index.js").write_text("export default {};\n", encoding="utf-8")
    zencode_plugins._save_installed({
        "demo": {"id": "demo", "name": "Demo", "enabled": True, "native": False, "version": "1.0.0"},
        "dark-moon": {"id": "dark-moon", "name": "Dark Moon", "enabled": True, "native": True, "version": "1.0.0"},
    })

    raw = zencode_backup.build_backup_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = set(zf.namelist())
        assert {"manifest.json", "settings.json", "agents/analista.md", "skills/minha-skill/SKILL.md"} <= names
        assert "plugins/demo/index.js" in names
        assert "native_plugins/dark-moon/index.js" in names
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert manifest["schema"] == 1
        assert manifest["agents"] == 1 and manifest["skills"] == 1

    zencode_common.save_settings({"full_access": False, "registry_url": "https://changed.test"})
    (agents / "analista.md").write_text("alterado", encoding="utf-8")
    (skills / "minha-skill" / "SKILL.md").unlink()
    (zencode_plugins.PLUGINS_DIR / "demo" / "index.js").write_text("changed", encoding="utf-8")
    (native_dir / "index.js").write_text("changed", encoding="utf-8")
    zencode_plugins._save_installed({})

    res = zencode_backup.restore_backup_bytes(raw)
    assert res["ok"] is True
    assert res["settings"] is True
    assert res["agents"] == 1 and res["skills"] == 1 and res["plugins"] == 2
    assert zencode_common.load_settings()["registry_url"] == "https://example.test/registry.json"
    assert (agents / "analista.md").read_text(encoding="utf-8").startswith("---")
    assert (skills / "minha-skill" / "SKILL.md").read_text(encoding="utf-8") == "# Minha skill\n"
    assert (zencode_plugins.PLUGINS_DIR / "demo" / "index.js").read_text(encoding="utf-8") == "console.log('demo');\n"
    assert (native_dir / "index.js").read_text(encoding="utf-8") == "export default {};\n"
    assert "dark-moon" in zencode_plugins._load_installed()

    log = zencode_common.DAEMON_LOG
    log.write_text("linha 1\nlinha 2\n", encoding="utf-8")
    diag = zencode_backup.build_diagnostics()
    assert diag["ok"] is True
    assert diag["version"] == zencode_common.VERSION
    assert diag["settings"]["full_access"] is True
    assert diag["agents"] == 1
    assert diag["skills"] == 1
    assert any(p["id"] == "dark-moon" and p["native"] for p in diag["plugins"])
    assert "linha 2" in diag["logs"]["daemon"]

    with pytest.raises(ValueError):
        zencode_backup.restore_backup_bytes(b"not a zip")


def test_backup_rejects_invalid_manifest(tmp_path: Path, monkeypatch) -> None:
    _isolate(tmp_path, monkeypatch)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"schema": 999}))
    with pytest.raises(ValueError):
        zencode_backup.restore_backup_bytes(buf.getvalue())


def test_ui_exposes_plugin_server_and_backup_controls_without_full_access_banner() -> None:
    root = Path(__file__).resolve().parents[2]
    ui = (root / "src/zencode_ui_js.py").read_text(encoding="utf-8")
    for needle in (
        "Servidor do plugin",
        "/api/plugins/server",
        "krBackupDownload",
        "krBackupRestore",
        "krDiagDownload",
        "/api/backup/export",
        "/api/diagnostics/export",
    ):
        assert needle in ui, needle
    for removed in ("krFullAccessBanner", "kr-full-access", "Controle total ativo", "krFullAccessStop"):
        assert removed not in ui, removed
    daemon = (root / "src/zencode_daemon.py").read_text(encoding="utf-8")
    for needle in ("/api/plugins/server", "/api/backup/export", "/api/backup/restore", "/api/diagnostics/export"):
        assert needle in daemon, needle
