from __future__ import annotations

import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import zencode_common
import zencode_mobile


def test_ensure_android_policy_forces_shell_ask_and_rules(tmp_path: Path, monkeypatch) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg = cfg_dir / "opencode.json"
    cfg.write_text(json.dumps({
        "model": "opencode/deepseek-v4.1-flash-free",
        "permission": {"shell": "allow"},
        "permissions": [{"action": "edit", "resource": "*", "effect": "allow"}],
    }), encoding="utf-8")
    monkeypatch.setattr(zencode_common, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setenv("ZENCODE_APP", "1")
    monkeypatch.setenv("ZENCODE_OPENCODE_CONFIG_DIR", str(cfg_dir))

    changed, detail = zencode_mobile.ensure_android_policy()
    assert changed is True
    assert detail == "ok"
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert data["model"] == "opencode/deepseek-v4.1-flash-free"
    assert data["permissions"][-1] == {"action": "shell", "resource": "*", "effect": "ask"}
    rules = str(zencode_mobile.android_rules_path().resolve())
    assert data["instructions"][-1] == rules
    assert Path(rules).is_file()
    assert "pkg install" in Path(rules).read_text(encoding="utf-8")

    text = cfg.read_text(encoding="utf-8")
    changed, detail = zencode_mobile.ensure_android_policy()
    assert changed is False
    assert detail == "ok"
    assert cfg.read_text(encoding="utf-8") == text


def test_ensure_android_policy_full_access_toggles_allow_all(tmp_path: Path, monkeypatch) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg = cfg_dir / "opencode.json"
    cfg.write_text(json.dumps({
        "permissions": [{"action": "edit", "resource": "*", "effect": "ask"}],
    }), encoding="utf-8")
    settings = tmp_path / "settings.json"
    monkeypatch.setattr(zencode_common, "SETTINGS_FILE", settings)
    monkeypatch.setenv("ZENCODE_APP", "1")
    monkeypatch.setenv("ZENCODE_OPENCODE_CONFIG_DIR", str(cfg_dir))

    assert zencode_mobile.ensure_android_policy()[0] is True
    assert json.loads(cfg.read_text(encoding="utf-8"))["permissions"][-1] == {
        "action": "shell", "resource": "*", "effect": "ask"
    }

    zencode_common.save_settings({"full_access": True})
    changed, detail = zencode_mobile.ensure_android_policy()
    assert changed is True and detail == "ok"
    rules = json.loads(cfg.read_text(encoding="utf-8"))["permissions"]
    assert rules[-2:] == [
        {"action": "*", "resource": "*", "effect": "allow"},
        {"action": "artifact_publish", "resource": "*", "effect": "allow"},
    ]
    assert {"action": "shell", "resource": "*", "effect": "ask"} not in rules
    assert zencode_mobile.ensure_android_policy() == (False, "ok")

    zencode_common.save_settings({"full_access": False})
    changed, detail = zencode_mobile.ensure_android_policy()
    assert changed is True and detail == "ok"
    rules = json.loads(cfg.read_text(encoding="utf-8"))["permissions"]
    assert rules[-1] == {"action": "shell", "resource": "*", "effect": "ask"}
    assert all(rule.get("effect") != "allow" or rule.get("action") == "edit" for rule in rules)


def test_ensure_android_policy_skips_jsonc_and_invalid(tmp_path: Path, monkeypatch) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    (cfg_dir / "opencode.jsonc").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(zencode_common, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setenv("ZENCODE_APP", "1")
    monkeypatch.setenv("ZENCODE_OPENCODE_CONFIG_DIR", str(cfg_dir))
    changed, detail = zencode_mobile.ensure_android_policy()
    assert changed is False
    assert "jsonc" in detail
    assert not (cfg_dir / "opencode.json").exists()

    (cfg_dir / "opencode.jsonc").unlink()
    (cfg_dir / "opencode.json").write_text("{invalid", encoding="utf-8")
    changed, detail = zencode_mobile.ensure_android_policy()
    assert changed is False
    assert "inválida" in detail


def test_ensure_android_policy_requires_app_env(tmp_path: Path, monkeypatch) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    monkeypatch.setattr(zencode_common, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.delenv("ZENCODE_APP", raising=False)
    monkeypatch.setenv("ZENCODE_OPENCODE_CONFIG_DIR", str(cfg_dir))
    changed, _detail = zencode_mobile.ensure_android_policy()
    assert changed is False
    assert not (cfg_dir / "opencode.json").exists()


def test_mobile_loader_sets_apk_permission_ui_flag() -> None:
    config = zencode_mobile.MobileConfig()
    script = zencode_mobile.build_loader_js(config, token="tok")
    assert "window.__zencodeApkPermissionUi=true" in script
    assert script.rstrip().splitlines()[-1].find("__zencodeApkPermissionUi") >= 0


def test_permission_localizer_is_only_active_in_mobile_loader() -> None:
    root = Path(__file__).resolve().parents[2]
    ui = (root / "src/zencode_ui_js.py").read_text(encoding="utf-8")
    assert "if (!window.__zencodeApkPermissionUi) return null;" in ui
    assert "Permissão necessária" in ui
    assert "Sim, sempre" in ui
    assert "data-slot=\"permission-footer-actions\"" in ui


def test_apk_manifest_and_build_config_have_storage_permissions() -> None:
    root = Path(__file__).resolve().parents[2]
    manifest = (root / "packaging/android/AndroidManifest.xml").read_text(encoding="utf-8")
    assert 'android:versionCode="52"' in manifest
    assert 'android:versionName="1.0.51"' in manifest
    assert "android.permission.MANAGE_EXTERNAL_STORAGE" in manifest
    assert "android.permission.REQUEST_INSTALL_PACKAGES" in manifest
    assert 'android:maxSdkVersion="32"' in manifest
    assert 'android:maxSdkVersion="29"' in manifest
    assert 'android:requestLegacyExternalStorage="true"' in manifest

    build = (root / "packaging/android/build_apk.py").read_text(encoding="utf-8")
    assert "VERSION_CODE = 52" in build
    assert "VERSION_NAME = \"1.0.51\"" in build
    assert "OPENCODE_EXCLUDE_FILES" in build
    for name in (
        "libopentui-2m1sz0ec.so",
        "libopentui-9hb4mmc1.dylib",
        "libopentui-af5h9eeb.dylib",
        "libopentui-cztwkj81.so",
        "libopentui-zz801m1w.so",
        "opentui-171fh4fc.dll",
        "opentui-k1063mjr.dll",
    ):
        assert name in build
    assert '("mobile", "pt", "branding", "android", "marketplace")' in build
    assert '"zencode-pkg": "ZenCode/src/zencode_pkg.py"' in build
    assert '"pkg": "ZenCode/src/zencode_pkg.py"' in build
    assert '"action": "shell"' in build

    jars = (root / "packaging/android/src/com/kore/mobile/RuntimeManager.java").read_text(encoding="utf-8")
    assert 'RUNTIME_VERSION = "46"' in jars
    assert 'env.put("PREFIX"' in jars
    assert 'env.put("EXTERNAL_STORAGE", "/storage/emulated/0")' in jars
    assert "ensureStorageLinks" in jars
    assert 'env.put("ZENCODE_AETHER_MODE", "mim")' not in jars
    assert 'env.put("OPENNEXUS_NEWCHAT", "1")' in jars
    assert 'migrateLegacyData' in jars and '".local/share/Kore"' in jars
    assert 'animecode-infinity' in jars

    activity = (root / "packaging/android/src/com/kore/mobile/MainActivity.java").read_text(encoding="utf-8")
    assert "isExternalStorageManager" in activity
    assert "ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION" in activity
    assert "Agora não" in activity
    assert "ZenCodeNative" in activity
    assert "DownloadManager" in activity and "downloadUpdate" in activity
    assert "canRequestPackageInstalls" in activity
    assert "ACTION_MANAGE_UNKNOWN_APP_SOURCES" in activity
    assert "pendingInstallAsked" in activity
    assert "existing.delete()" in activity
    assert "sha256OfUri" in activity
    assert "evaluateJavascript" in activity and "window.ZenCode.isOpen" in activity
    assert "removeJavascriptInterface" in activity

def test_apk_uses_zencode_notification_and_launcher_icons() -> None:
    root = Path(__file__).resolve().parents[2]
    service = (root / "packaging/android/src/com/kore/mobile/ZenCodeService.java").read_text(encoding="utf-8")
    assert "R.drawable.ic_stat_zencode" in service
    assert "R.drawable.ic_launcher_zencode" in service
    assert "android.R.drawable.ic_dialog_info" not in service

    build = (root / "packaging/android/build_apk.py").read_text(encoding="utf-8")
    assert 'assets/mobile/ic_stat_zencode.png' in build
    assert 'assets/mobile/icon-192.png' in build
    assert 'drawable_dir / "ic_stat_zencode.png"' in build
    assert 'drawable_dir / "ic_launcher_zencode.png"' in build

    for rel in (
        "assets/branding/zencode-icon.jpg",
        "assets/branding/app.ico",
        "assets/branding/zencode-logo.png",
        "assets/mobile/icon-192.png",
        "assets/mobile/icon-512.png",
        "assets/mobile/ic_stat_zencode.png",
    ):
        path = root / rel
        assert path.is_file(), rel
        assert path.stat().st_size > 0, rel


def test_restore_original_limit_behavior_resets_old_false_setting(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(zencode_mobile, "ZENCODE_DIR", tmp_path)
    path = tmp_path / "app_settings.json"
    path.write_text('{"new_chat_on_limit": false, "auto_tor": false}', encoding="utf-8")
    changed, detail = zencode_mobile.restore_original_limit_behavior()
    assert changed is True and detail == "ok"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["new_chat_on_limit"] is True
    assert data["auto_tor"] is False
    assert data["zencode_original_limit_v2"] is True
    assert zencode_mobile.restore_original_limit_behavior() == (False, "ok")


def test_restore_original_limit_behavior_repairs_stale_v1_false(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(zencode_mobile, "ZENCODE_DIR", tmp_path)
    path = tmp_path / "app_settings.json"
    path.write_text(
        '{"new_chat_on_limit": false, "zencode_original_limit_v1": true, "auto_tor": true}',
        encoding="utf-8",
    )
    changed, detail = zencode_mobile.restore_original_limit_behavior()
    assert changed is True and detail == "ok"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["new_chat_on_limit"] is True
    assert data["zencode_original_limit_v2"] is True
    assert data["auto_tor"] is True

def test_android_animated_splash_replaces_startup_text() -> None:
    root = Path(__file__).resolve().parents[2]
    splash = (root / "packaging/android/src/com/kore/mobile/SplashView.java").read_text(encoding="utf-8")
    for needle in ("ValueAnimator", "RadialGradient", "LinearGradient", "ic_launcher_fg", "ZenCode", "drawArc"):
        assert needle in splash, needle
    activity = (root / "packaging/android/src/com/kore/mobile/MainActivity.java").read_text(encoding="utf-8")
    assert "new SplashView(this)" in activity
    assert "overlay.animate().alpha(0f)" in activity
    assert "webView.animate().alpha(1f)" in activity
    assert "Iniciando o OpenCode..." not in activity
    assert "Conectando ao ZenCode..." not in activity
    assert "Iniciando ZenCode..." not in activity
    manifest = (root / "packaging/android/AndroidManifest.xml").read_text(encoding="utf-8")
    assert 'android:theme="@style/ZenCodeTheme"' in manifest
    styles = (root / "packaging/android/res/values/styles.xml").read_text(encoding="utf-8")
    assert "zencode_bg" in styles
    styles31 = (root / "packaging/android/res/values-v31/styles.xml").read_text(encoding="utf-8")
    assert "windowSplashScreenBackground" in styles31


def test_settings_ui_exposes_full_access_toggle_with_confirmation() -> None:
    root = Path(__file__).resolve().parents[2]
    ui = (root / "src/zencode_ui_js.py").read_text(encoding="utf-8")
    assert 'data-cfg="full_access"' in ui
    assert "Modo controle total" in ui
    assert "O agente poderá executar comandos" in ui
    rules = (root / "assets/android/zencode-rules.md").read_text(encoding="utf-8")
    assert "Modo controle total" in rules
