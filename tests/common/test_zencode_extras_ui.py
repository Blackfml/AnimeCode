from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from zencode_ui_js import build_zencode_bundle_js  # noqa: E402


def test_ui_has_skills_studio_dev_tabs_and_endpoints() -> None:
    ui = (ROOT / "src" / "zencode_ui_js.py").read_text(encoding="utf-8")
    bundle = build_zencode_bundle_js()

    for tab in ("skills", "studio", "dev"):
        assert f'id="krTab-{tab}" data-tab="{tab}"' in ui
        assert f"activeTab === '{tab}'" in ui
    assert "skills: ['Skills'" in ui
    assert "studio: ['Code Studio'" in ui
    assert "dev: ['Code Dev'" in ui
    assert "async function loadSkills(" in ui
    assert "async function loadStudio(" in ui
    assert "async function loadDev(" in ui
    assert "async function copyClip(" in ui
    assert "if (activeTab === 'skills' && !skillsState.loaded) loadSkills(false);" in ui
    assert "if (activeTab === 'studio') { loadStudio(); loadFiles(); }" in ui
    assert "if (activeTab === 'dev' && !devState.loaded) loadDev();" in ui

    for endpoint in (
        "/api/skills", "/api/skills/install", "/api/skills/uninstall",
        "/api/studio", "/api/studio/export", "/api/studio/extract",
        "/api/dev", "/api/handoff/continue", "/api/files/download",
    ):
        assert endpoint in ui
        assert endpoint in bundle

    for element_id in (
        "krSkSearch", "krSkReload", "krSkMore", "krSkFilter",
        "krStFormat", "krStTheme", "krStTitle", "krStContent", "krStFilename",
        "krStExport", "krStExtract", "krStRead", "krStFile", "krStToFiles",
        "krDevDir", "krDevOpen", "krDevReload", "krDevDnaName", "krDevDnaNotes",
        "krDevDnaDetect", "krDevDnaSave", "krDevTmLabel", "krDevTmCreate",
        "krDevErrText", "krDevErrCmd", "krDevErrCode", "krDevErrAnalyze", "krDevCopyPrompt",
        "krDevBugTitle", "krDevBugNotes", "krDevBugLogs", "krDevBugSave", "krDevBugCopy",
        "krDevOvTitle", "krDevOvPrompt", "krDevOvTest", "krDevOvAdd", "krDevOvClear", "krDevOvCopyReport",
        "krOvContinue",
    ):
        assert f'id="{element_id}"' in ui, f"controle ausente: {element_id}"
        assert element_id in bundle


def test_ui_continue_button_and_robust_session_detection() -> None:
    ui = (ROOT / "src" / "zencode_ui_js.py").read_text(encoding="utf-8")
    assert "function activeSessionId()" in ui
    assert "window.location.pathname || '') + (window.location.search || '') + (window.location.hash || '')" in ui
    assert "const key = oldSid + '->' + newSid;" in ui
    assert "followedHandoffs.add(key);" in ui
    assert "id=\"krOvContinue\" ${activeSessionId() ? '' : 'disabled'}" in ui
    assert "Continuar em novo chat" in ui
    assert "Criando novo chat com o contexto desta conversa…" in ui
    assert "if (newSid && newSid !== oldSid)" in ui
    assert "window.location.hash = hash.replace('/session/' + oldSid, '/session/' + newSid);" in ui


def test_ui_download_link_and_developer_confidence_rendering() -> None:
    ui = (ROOT / "src" / "zencode_ui_js.py").read_text(encoding="utf-8")
    assert "href=\"${BASE}/api/files/download?name=${encodeURIComponent(f.name)}&t=${encodeURIComponent(window.__ZENCODE_TOKEN__ || '')}\" download=\"${esc(f.name)}\">Baixar</a>" in ui
    assert "download=\"${esc(st.file.name)}\">Baixar arquivo</a>" in ui
    assert "confiança ${esc(an.confidence || 'baixa')}" in ui
    assert "confiança ${esc(an.confidence" in ui
    assert "esc(s.title || s.name)" in ui
    assert "an.confidence || 0) * 100" not in ui
    assert "kr-composer" not in ui
    assert "kr-drawer-open" not in ui


def test_android_download_listener_saves_workspace_files() -> None:
    activity = (ROOT / "packaging/android/src/com/kore/mobile/MainActivity.java").read_text(encoding="utf-8")
    assert "setDownloadListener(new android.webkit.DownloadListener()" in activity
    assert 'getQueryParameter("name")' in activity
    assert "DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));" in activity
    assert "setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, filename)" in activity
    assert "VISIBILITY_VISIBLE_NOTIFY_COMPLETED" in activity
    assert "Baixando " in activity
    assert "contentType" not in activity


def test_marketplace_assets_and_apk_packaging_contract() -> None:
    market = ROOT / "assets" / "marketplace"
    catalog = json.loads((market / "catalog.json").read_text(encoding="utf-8"))
    skills = [e for e in catalog["entries"] if e.get("kind") == "skill"]
    assert len(skills) > 300
    with zipfile.ZipFile(market / "skills.zip") as archive:
        names = set(archive.namelist())
    assert any(f"{s['name']}/SKILL.md" in names for s in skills)
    build = (ROOT / "packaging/android/build_apk.py").read_text(encoding="utf-8")
    assert 'for name in ("mobile", "pt", "branding", "android", "marketplace"):' in build
    pending = [
        p for p in ROOT.glob("assets/marketplace/*")
        if p.stat().st_mode & 0o044 == 0
    ]
    assert pending == []


@pytest.mark.skipif(shutil.which("bun") is None and shutil.which("node") is None, reason="runtime JS indisponivel")
def test_bundle_parses_as_javascript(tmp_path: Path) -> None:
    runtime = shutil.which("bun") or shutil.which("node")
    target = tmp_path / "zencode_bundle.js"
    target.write_text(build_zencode_bundle_js(), encoding="utf-8")
    wrapper = tmp_path / "check.js"
    wrapper.write_text(
        "const fs = require('fs');\n"
        "new Function(fs.readFileSync(process.argv[2], 'utf8'));\n"
        "console.log('ok');\n",
        encoding="utf-8",
    )
    out = subprocess.run(
        [runtime, str(wrapper), str(target)], capture_output=True, text=True, timeout=60
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"
