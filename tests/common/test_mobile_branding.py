from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import zencode_common
import zencode_dev
import zencode_pkg
import zencode_ui_js
import zen_proxy


def test_brand_name_depends_on_platform(monkeypatch) -> None:
    monkeypatch.setattr(zencode_common, "IS_ANDROID", True)
    assert zencode_common.brand_name() == "ZenCode"
    monkeypatch.setattr(zencode_common, "IS_ANDROID", False)
    assert zencode_common.brand_name() == "ZenCode"


def test_mobile_backend_messages_use_zencode(monkeypatch) -> None:
    monkeypatch.setattr(zencode_common, "IS_ANDROID", True)
    assert zen_proxy.no_real_ip_reason().startswith("ZenCode:")
    assert zencode_dev.build_autofix_prompt({"category": "unknown", "summary": "x"}, "false").startswith(
        "[ZenCode Autofix"
    )
    assert "ZenCode" in zencode_pkg.build_parser().description


def test_desktop_backend_messages_keep_zencode(monkeypatch) -> None:
    monkeypatch.setattr(zencode_common, "IS_ANDROID", False)
    assert zen_proxy.no_real_ip_reason().startswith("ZenCode:")
    assert zencode_dev.build_autofix_prompt({"category": "unknown", "summary": "x"}, "false").startswith(
        "[ZenCode Autofix"
    )
    assert "ZenCode" in zencode_pkg.build_parser().description


def test_mobile_ui_uses_platform_brand() -> None:
    ui = zencode_ui_js._ZENCODE_NATIVE_UI_JS
    assert "const BRAND = window.__zencodeMobile ? 'ZenCode' : 'ZenCode';" in ui
    assert "O ${BRAND} extrai arquivo/linha" in ui
    assert "Configure um provider no ZenCode." in ui
    assert "Edite <span class=\"kr-mono\">~/.local/share/ZenCode/providers.json</span>." in ui


def test_android_visible_labels_are_zencode() -> None:
    strings = (ROOT / "packaging/android/res/values/strings.xml").read_text(encoding="utf-8")
    assert '<string name="app_name">ZenCode</string>' in strings
    service = (ROOT / "packaging/android/src/com/kore/mobile/ZenCodeService.java").read_text(encoding="utf-8")
    assert 'setContentTitle("ZenCode")' in service
    assert 'new NotificationChannel(\n                        CHANNEL_ID, "ZenCode"' in service
