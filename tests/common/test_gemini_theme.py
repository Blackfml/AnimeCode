from __future__ import annotations

from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import opennexus_themes
from opennexus_gemini_theme import GEMINI_ID, GEMINI_THEME, gemini_css
from zencode_ui_js import build_zencode_bundle_js


def _isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(opennexus_themes, "STATE_FILE", tmp_path / "desktop_theme.json")
    monkeypatch.setattr(opennexus_themes, "WALLPAPER_DIR", tmp_path / "wallpaper")


def test_gemini_theme_is_selectable_and_reversible(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _isolate(tmp_path, monkeypatch)
    assert GEMINI_ID == "gemini"
    assert GEMINI_THEME in opennexus_themes.THEMES
    assert opennexus_themes.BY_ID["gemini"]["name"] == "Gemini"
    assert opennexus_themes._is_valid_key("gemini") is True

    result = opennexus_themes.select("gemini")
    assert result["ok"] is True and result["selected"] == "gemini"
    data = opennexus_themes.appearance()
    css = data["css"]
    assert data["id"] == "gemini" and data["scheme"] == "dark"
    assert 'html[data-tc-theme="gemini"] [data-component="new-session"]' in css
    assert '[data-component="new-session-wordmark"]::before' in css
    assert '[data-component="new-session-wordmark"]::after' in css
    assert '[data-component="composer"]:focus-within' in css
    assert '[data-action="composer-submit"]' in css
    assert '[data-slot="user-message-text"]' in css
    assert '.ksb-item.active' in css
    assert '@media (max-width: 767px)' in css
    assert '[data-slot="mobile-drawer-content"]' in css
    assert 'width: min(86vw, 340px) !important' in css
    assert 'transform: none !important' in css
    assert '[data-slot="mobile-tabs-drawer"]::before' in css
    assert 'content: "Sessões"' in css
    assert '[data-action="mobile-tabs-settings"]' in css
    assert '[data-action="mobile-tabs-new-session"]' in css
    assert '[data-kr-mount="1"][data-kr-dock="1"]' in css
    assert '[data-action="composer-attach-file"]' in css
    assert '[data-slot="composer-touch-bar"] > [data-action="composer-submit"]' in css
    assert '--zencode-accent:#a8c7fa' in css
    assert 'linear-gradient(90deg, #3186ff 0%, #fc413d 34%, #fbbc04 67%, #00b95c 100%)' in css
    assert 'linear-gradient(135deg, #0b57d0 0%, #3186ff 100%)' in css
    for old in ('#8ab4f8', '#c58af9', '#8b6bd9', '#4285f4', 'rgba(66, 133, 244, 0)'):
        assert old not in css
    assert opennexus_themes._read_state()["id"] == "gemini"

    restored = opennexus_themes.select("default")
    assert restored["ok"] is True and restored["selected"] == "default"
    assert opennexus_themes.appearance()["css"] == ""
    assert opennexus_themes._read_state()["id"] == "default"


def test_gemini_theme_covers_open_code_semantic_colors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _isolate(tmp_path, monkeypatch)
    assert opennexus_themes.select("gemini")["ok"] is True
    css = opennexus_themes.appearance()["css"]
    assert 'html[data-tc-theme="gemini"]{color-scheme:dark;background-color:#131314!important;color:#e3e3e3!important;' in css
    assert 'html[data-tc-theme="gemini"] body{background:#131314!important;color:#e3e3e3!important}' in css
    for token in (
        "v2-state-bg-success", "v2-state-fg-success", "v2-state-border-success",
        "v2-state-bg-warning", "v2-state-fg-warning", "v2-state-border-warning",
        "v2-state-bg-danger", "v2-state-fg-danger", "v2-state-border-danger",
        "v2-state-bg-info", "v2-state-fg-info", "v2-state-border-info",
        "v2-state-text-success", "v2-state-text-warning", "v2-state-text-danger", "v2-state-text-info",
        "v2-overlay-simple-overlay-hover", "v2-overlay-simple-overlay-pressed",
        "v2-overlay-simple-overlay-contrast-hover", "v2-overlay-simple-overlay-contrast-pressed",
        "v2-overlay-simple-overlay-scrim", "v2-overlay-simple-tab-active-scrim",
        "v2-agent-plan-solid", "v2-agent-build-solid", "v2-agent-explore-solid",
        "v2-agent-review-solid", "v2-agent-writer-solid", "v2-agent-plan-background",
        "v2-illustration-illustration-layer-01", "v2-illustration-illustration-layer-02",
        "v2-illustration-illustration-layer-03", "v2-border-border-inverse",
        "v2-text-text-code-path", "v2-text-text-critical",
    ):
        assert (f"--{token}:" in css), token
        assert (f"--color-{token}:" in css), token
    assert "--v2-state-fg-success:#00b95c" in css
    assert "--v2-state-fg-warning:#fbbc04" in css
    assert "--v2-state-fg-danger:#fc413d" in css
    assert "--v2-state-fg-info:#3186ff" in css
    assert "--v2-overlay-simple-overlay-hover:rgba(255,255,255,0.06)" in css
    assert "--v2-border-border-inverse:#e3e3e3" in css
    assert "--v2-text-text-code-path:#3186ff" in css


def test_gemini_css_is_structural_and_lightweight() -> None:
    css = gemini_css()
    assert "__G__" not in css
    assert css.count('html[data-tc-theme="gemini"]') > 25
    for forbidden in ("backdrop-filter", "will-change", "translateZ", "translate3d", "animation:"):
        assert forbidden not in css
    assert ".nxp-home-card" in css and ".zencode-composer-pets" in css
    assert "[data-component=\"composer-suggestions\"]" in css


def test_gemini_palette_is_complete_and_readable() -> None:
    expected = {
        "bg", "deep", "panel", "raised", "hover", "line", "strong", "text",
        "muted", "faint", "accent", "secondary", "on_accent", "green", "red",
        "yellow", "blue",
    }
    palette = GEMINI_THEME["palette"]
    assert set(palette) == expected
    for value in palette.values():
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", value), value

    def luminance(hex_color: str) -> float:
        channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    low, high = sorted((luminance(palette["accent"]), luminance(palette["on_accent"])))
    assert (high + 0.05) / (low + 0.05) >= 4.5


def test_gemini_toggle_ui_activates_and_restores_default() -> None:
    ui = (ROOT / "src" / "zencode_ui_js.py").read_text(encoding="utf-8")
    js = build_zencode_bundle_js()
    assert ui.index("const gemCard = `") < ui.index("<div class=\"kr-seg\" id=\"krThemeSub\">")
    assert 'id="krGeminiToggle"' in ui
    assert 'id="krGeminiLabel"' in ui and 'id="krGeminiState"' in ui
    assert "on ? 'gemini' : 'default'" in ui
    assert "Interface Gemini ativada!" in ui
    assert "Interface Gemini desativada" in ui
    assert "if (gemToggle) gemToggle.checked = gemOn;" in ui
    assert "function syncGemDock()" in ui
    assert "gemDockObserver" in ui and "promoteGemSpare()" in ui
    assert "createComment('kr-gem-dock')" in ui
    assert "data-slot=\"composer-touch-bar-mount\"" in ui
    assert "dataset.krDock" in ui and "dataset.krMount" in ui
    assert "window.addEventListener('zencode-theme-applied', queueGemDock);" in ui
    start = ui.index("function syncGemDock()")
    end = ui.index("window.addEventListener('zencode-theme-applied'", start)
    assert "getBoundingClientRect" not in ui[start:end]
    assert "krGeminiToggle" in js and "krGeminiState" in js
    for old in ("#131314", "#1e1f20", "gradient(135deg,#c2d7ff", "kr-composer",
                "kr-chat-mode", "kr-home-title", "krHomeInput", "krSessions", "krSessionSearch"):
        assert old not in ui
    assert 'id="krGeminiWallpaper"' in ui
    assert 'id="krWpFit"' in ui and 'id="krWpEnabled"' in ui
    assert 'id="krWpFit"' in js and 'id="krWpEnabled"' in js
    assert "wp.preview" in ui
    assert "path.indexOf('/api/themes/wallpaper') === 0" in ui
    assert "pushWp({ fit: e.target.value })" in ui
    assert "pushWp({ enabled: e.target.checked })" in ui


def test_wallpaper_is_visible_in_gemini_and_controllable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _isolate(tmp_path, monkeypatch)
    data_url = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nGQAAAAASUVORK5CYII="
    )
    assert opennexus_themes.select("gemini")["ok"] is True
    saved = opennexus_themes.save_wallpaper_data_url(data_url, "fundo.png")
    assert saved["ok"] is True
    assert saved["wallpaper"]["has_image"] is True
    assert saved["wallpaper"]["enabled"] is True
    assert saved["wallpaper"]["preview"].startswith("data:image/png;base64,")
    assert saved["wallpaper"]["fit"] == "cover"

    opts = opennexus_themes.save_wallpaper_opts({"fit": "contain", "opacity": 70, "blur": 4, "dim": 0})
    assert opts["ok"] is True
    appearance = opennexus_themes.appearance()
    payload = appearance["wallpaper"]
    assert payload["enabled"] is True
    assert payload["fit"] == "contain" and payload["opacity"] == 70 and payload["blur"] == 4 and payload["dim"] == 0
    css = appearance["css"]
    for needle in (
        'html[data-tc-wp="1"] [data-component="new-session"]',
        'html[data-tc-wp="1"] [data-slot="home-panel"]',
        'html[data-tc-wp="1"] [data-slot="session-chat-panel"] > div.bg-v2-background-bg-base',
        'html[data-tc-wp="1"] .ksb-rail',
        'html[data-tc-wp="1"] [data-slot="mobile-drawer-content"]',
        "--background-weak:rgba(30,31,32,0.72)!important",
    ):
        assert needle in css
    for needle in (
        "background:rgba(40,42,44,0.52)!important;border-color:#444746!important;box-shadow:none!important",
        'html[data-tc-wp="1"] .ksb-rail{background:rgba(30,31,32,0.72)!important}',
    ):
        assert needle in css

    disabled = opennexus_themes.save_wallpaper_opts({"enabled": False})
    assert disabled["ok"] is True and disabled["wallpaper"]["has_image"] is True
    assert opennexus_themes.appearance()["wallpaper"] is None
    assert 'data-tc-wp="1"] [data-component="new-session"]' not in opennexus_themes.appearance()["css"]

    assert opennexus_themes.clear_wallpaper()["ok"] is True
    cleared = opennexus_themes.catalog_state()["wallpaper"]
    assert cleared["has_image"] is False and cleared["preview"] == ""
    assert not (tmp_path / "wallpaper" / "custom.png").exists()
