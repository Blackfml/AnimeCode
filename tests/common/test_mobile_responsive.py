from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from zencode_ui_js import build_zencode_bundle_js


def test_zencode_modal_has_adaptive_mobile_css() -> None:
    ui = (ROOT / "src" / "zencode_ui_js.py").read_text(encoding="utf-8")
    start = ui.index("style.textContent = `")
    css = ui[start + len("style.textContent = `"):]
    css = css[:css.index("\n  `;")]
    assert css.count("{") == css.count("}")

    assert "width:min(940px,calc(100vw - 24px))" in css
    assert "height:min(680px,calc(100dvh - 24px))" in css
    assert "grid-template-columns:clamp(170px,22vw,214px) minmax(0,1fr)" in css
    assert "@media(max-width:760px)" in css
    assert "height:100dvh" in css
    assert "grid-template-rows:auto minmax(0,1fr)" in css
    assert ".kr-side-btn{display:flex;align-items:center;gap:9px;width:100%" in css
    assert "@media(max-height:560px) and (min-width:761px)" in css
    assert "flex-wrap:wrap" in css
    assert "overflow-wrap:anywhere" in css
    assert "@media(max-width:720px)" not in css
    assert "krAgentPrompt" in build_zencode_bundle_js()

    # Celulares: abas horizontais roláveis, alvos de toque maiores, safe areas,
    # campos de formulário sem overflow e listas de temas em 2 colunas.
    assert ".kr-side{flex-direction:row;align-items:center;gap:6px;padding:max(8px,env(safe-area-inset-top))" in css
    assert ".kr-side-foot,.kr-brand{display:none}" in css
    assert "min-height:40px;padding:9px 12px" in css
    assert "overflow-x:auto;overflow-y:hidden" in css
    assert ".kr-theme-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}" in css
    assert ".kr-scroll .kr-card .kr-select,.kr-scroll .kr-card .kr-input{width:100%!important;max-width:100%!important}" in css
    assert ".kr-file-actions{margin-left:40px;flex:1 1 calc(100% - 40px);justify-content:flex-end;flex-wrap:wrap}" in css
    assert ".kr-toast{left:12px;right:12px;bottom:max(12px,env(safe-area-inset-bottom))" in css
    assert "kr-grid-3 kr-theme-grid" in ui
    assert ".kr-fab{position:fixed;right:14px;top:14px;" in css
    assert ".kr-fab{top:max(10px,env(safe-area-inset-top));right:max(10px,env(safe-area-inset-right))}" in css
    assert "kr-composer" not in ui and "kr-drawer-open" not in ui


def test_apk_webview_disables_system_font_inflation_and_keeps_viewport() -> None:
    activity = (ROOT / "packaging/android/src/com/kore/mobile/MainActivity.java").read_text(encoding="utf-8")
    assert "settings.setUseWideViewPort(true);" in activity
    assert "settings.setLoadWithOverviewMode(true);" in activity
    assert "settings.setTextZoom(100);" in activity
    assert "webView.setOverScrollMode(View.OVER_SCROLL_NEVER);" in activity
    manifest = (ROOT / "packaging/android/AndroidManifest.xml").read_text(encoding="utf-8")
    assert 'android:windowSoftInputMode="adjustResize"' in manifest


def test_mobile_tabbar_and_split_runtime_contract() -> None:
    ui = (ROOT / "src" / "zencode_ui_js.py").read_text(encoding="utf-8")
    js = build_zencode_bundle_js()
    assert "kr-mt-tab" in ui and "kr-split-pane" in ui
    assert "html[data-kr-tabbar=\"1\"] [data-slot=\"titlebar-v2\"]" in js
    assert "html[data-kr-embed=\"1\"] [data-slot=\"titlebar-v2\"]" in js
    assert "data-slot=\"mobile-drawer-content\"" in js
    for marker in (
        "data-slot=\"mobile-tabs-trigger\"",
        "data-slot=\"mobile-tabs-drawer-list\"",
        "data-action=\"mobile-tabs-new-session\"",
        "data-titlebar-tab-slot",
        "data-slot=\"tab-link\"][data-titlebar-tab-link]",
        "data-kr-split-pane",
        "data-kr-embed",
        "data-kr-tabbar",
        "data-kr-split",
        "syncMobileTabs",
        "toggleSplit",
        "setSplitFrame",
        "MutationObserver(queueMobileTabs)",
        "hasAttribute('data-kr-split-pane')",
        "function minimizeTab(key)",
        "function restoreMinTab(key)",
        "zencode.mobile.minimized.v1",
        "minTray.id = 'zencodeMinTray'",
        "Escolha uma sessão…",
    ):
        assert marker in ui, marker
    assert "[data-slot=\"tab-close\"] button" not in ui
    assert "setAttribute('data-kr-embed', '1')" in ui
    assert "setAttribute('data-kr-split', '1')" in ui
    assert "window.__zencodeMobile" in ui
