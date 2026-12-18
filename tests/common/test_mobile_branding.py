from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import kore_common
import kore_dev
import kore_pkg
import kore_ui_js
import zen_proxy


def test_brand_name_depends_on_platform(monkeypatch) -> None:
    monkeypatch.setattr(kore_common, "IS_ANDROID", True)
    assert kore_common.brand_name() == "AnimeCode"
    monkeypatch.setattr(kore_common, "IS_ANDROID", False)
    assert kore_common.brand_name() == "Kore"


def test_mobile_backend_messages_use_animecode(monkeypatch) -> None:
    monkeypatch.setattr(kore_common, "IS_ANDROID", True)
    assert zen_proxy.no_real_ip_reason().startswith("AnimeCode:")
    assert kore_dev.build_autofix_prompt({"category": "unknown", "summary": "x"}, "false").startswith(
        "[AnimeCode Autofix"
    )
    assert "AnimeCode" in kore_pkg.build_parser().description
    assert "Kore" not in kore_pkg.build_parser().description


def test_desktop_backend_messages_keep_kore(monkeypatch) -> None:
    monkeypatch.setattr(kore_common, "IS_ANDROID", False)
    assert zen_proxy.no_real_ip_reason().startswith("Kore:")
    assert kore_dev.build_autofix_prompt({"category": "unknown", "summary": "x"}, "false").startswith(
        "[Kore Autofix"
    )
    assert "Kore" in kore_pkg.build_parser().description


def test_mobile_ui_uses_platform_brand() -> None:
    ui = kore_ui_js._KORE_NATIVE_UI_JS
    assert "const BRAND = window.__koreMobile ? 'AnimeCode' : 'Kore';" in ui
    assert "O ${BRAND} extrai arquivo/linha" in ui
    assert "Configure um provider no AnimeCode." in ui
    assert "Edite <span class=\"kr-mono\">~/.local/share/Kore/providers.json</span>." in ui


def test_android_visible_labels_are_animecode() -> None:
    strings = (ROOT / "packaging/android/res/values/strings.xml").read_text(encoding="utf-8")
    assert '<string name="app_name">AnimeCode</string>' in strings
    service = (ROOT / "packaging/android/src/com/kore/mobile/KoreService.java").read_text(encoding="utf-8")
    assert 'setContentTitle("AnimeCode")' in service
    assert 'new NotificationChannel(\n                        CHANNEL_ID, "AnimeCode"' in service
