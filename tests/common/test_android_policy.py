from __future__ import annotations

import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import kore_mobile


def test_ensure_android_policy_forces_shell_ask_and_rules(tmp_path: Path, monkeypatch) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg = cfg_dir / "opencode.json"
    cfg.write_text(json.dumps({
        "model": "opencode/deepseek-v4.1-flash-free",
        "permission": {"shell": "allow"},
        "permissions": [{"action": "edit", "resource": "*", "effect": "allow"}],
    }), encoding="utf-8")
    monkeypatch.setenv("KORE_APP", "1")
    monkeypatch.setenv("KORE_OPENCODE_CONFIG_DIR", str(cfg_dir))

    changed, detail = kore_mobile.ensure_android_policy()
    assert changed is True
    assert detail == "ok"
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert data["model"] == "opencode/deepseek-v4.1-flash-free"
    assert data["permissions"][-1] == {"action": "shell", "resource": "*", "effect": "ask"}
    rules = str(kore_mobile.android_rules_path().resolve())
    assert data["instructions"][-1] == rules
    assert Path(rules).is_file()
    assert "pkg install" in Path(rules).read_text(encoding="utf-8")

    text = cfg.read_text(encoding="utf-8")
    changed, detail = kore_mobile.ensure_android_policy()
    assert changed is False
    assert detail == "ok"
    assert cfg.read_text(encoding="utf-8") == text


def test_ensure_android_policy_skips_jsonc_and_invalid(tmp_path: Path, monkeypatch) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    (cfg_dir / "opencode.jsonc").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("KORE_APP", "1")
    monkeypatch.setenv("KORE_OPENCODE_CONFIG_DIR", str(cfg_dir))
    changed, detail = kore_mobile.ensure_android_policy()
    assert changed is False
    assert "jsonc" in detail
    assert not (cfg_dir / "opencode.json").exists()

    (cfg_dir / "opencode.jsonc").unlink()
    (cfg_dir / "opencode.json").write_text("{invalid", encoding="utf-8")
    changed, detail = kore_mobile.ensure_android_policy()
    assert changed is False
    assert "inválida" in detail


def test_ensure_android_policy_requires_app_env(tmp_path: Path, monkeypatch) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    monkeypatch.delenv("KORE_APP", raising=False)
    monkeypatch.setenv("KORE_OPENCODE_CONFIG_DIR", str(cfg_dir))
    changed, _detail = kore_mobile.ensure_android_policy()
    assert changed is False
    assert not (cfg_dir / "opencode.json").exists()


def test_mobile_loader_sets_apk_permission_ui_flag() -> None:
    config = kore_mobile.MobileConfig()
    script = kore_mobile.build_loader_js(config, token="tok")
    assert "window.__koreApkPermissionUi=true" in script
    assert script.rstrip().splitlines()[-1].find("__koreApkPermissionUi") >= 0


def test_permission_localizer_is_only_active_in_mobile_loader() -> None:
    root = Path(__file__).resolve().parents[2]
    ui = (root / "src/kore_ui_js.py").read_text(encoding="utf-8")
    assert "if (!window.__koreApkPermissionUi) return null;" in ui
    assert "Permissão necessária" in ui
    assert "Sim, sempre" in ui
    assert "data-slot=\"permission-footer-actions\"" in ui


def test_apk_manifest_and_build_config_have_storage_permissions() -> None:
    root = Path(__file__).resolve().parents[2]
    manifest = (root / "packaging/android/AndroidManifest.xml").read_text(encoding="utf-8")
    assert 'android:versionCode="43"' in manifest
    assert 'android:versionName="1.0.42"' in manifest
    assert "android.permission.MANAGE_EXTERNAL_STORAGE" in manifest
    assert "android.permission.REQUEST_INSTALL_PACKAGES" in manifest
    assert 'android:maxSdkVersion="32"' in manifest
    assert 'android:maxSdkVersion="29"' in manifest
    assert 'android:requestLegacyExternalStorage="true"' in manifest

    build = (root / "packaging/android/build_apk.py").read_text(encoding="utf-8")
    assert "VERSION_CODE = 43" in build
    assert "VERSION_NAME = \"1.0.42\"" in build
    assert '("mobile", "pt", "branding", "android", "marketplace")' in build
    assert '"kore-pkg": "Kore/src/kore_pkg.py"' in build
    assert '"pkg": "Kore/src/kore_pkg.py"' in build
    assert '"action": "shell"' in build

    jars = (root / "packaging/android/src/com/kore/mobile/RuntimeManager.java").read_text(encoding="utf-8")
    assert 'RUNTIME_VERSION = "37"' in jars
    assert 'env.put("PREFIX"' in jars
    assert 'env.put("EXTERNAL_STORAGE", "/storage/emulated/0")' in jars
    assert "ensureStorageLinks" in jars
    assert 'env.put("KORE_AETHER_MODE", "mim")' not in jars
    assert 'new File(config, "skills"), "animecode-infinity"' in jars

    activity = (root / "packaging/android/src/com/kore/mobile/MainActivity.java").read_text(encoding="utf-8")
    assert "isExternalStorageManager" in activity
    assert "ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION" in activity
    assert "Agora não" in activity
    assert "AnimeCodeNative" in activity
    assert "DownloadManager" in activity and "downloadUpdate" in activity
    assert "canRequestPackageInstalls" in activity
    assert "ACTION_MANAGE_UNKNOWN_APP_SOURCES" in activity
    assert "pendingInstallAsked" in activity
    assert "existing.delete()" in activity
    assert "sha256OfUri" in activity
    assert "evaluateJavascript" in activity and "window.AnimeCode.isOpen" in activity
    assert "removeJavascriptInterface" in activity

def test_apk_uses_animecode_notification_and_launcher_icons() -> None:
    root = Path(__file__).resolve().parents[2]
    service = (root / "packaging/android/src/com/kore/mobile/KoreService.java").read_text(encoding="utf-8")
    assert "R.drawable.ic_stat_animecode" in service
    assert "R.drawable.ic_launcher_animecode" in service
    assert "android.R.drawable.ic_dialog_info" not in service

    build = (root / "packaging/android/build_apk.py").read_text(encoding="utf-8")
    assert 'assets/mobile/ic_stat_animecode.png' in build
    assert 'assets/mobile/icon-192.png' in build
    assert 'drawable_dir / "ic_stat_animecode.png"' in build
    assert 'drawable_dir / "ic_launcher_animecode.png"' in build

    for rel in (
        "assets/branding/animecode-icon.jpg",
        "assets/branding/app.ico",
        "assets/branding/kore-logo.png",
        "assets/mobile/icon-192.png",
        "assets/mobile/icon-512.png",
        "assets/mobile/ic_stat_animecode.png",
    ):
        path = root / rel
        assert path.is_file(), rel
        assert path.stat().st_size > 0, rel


def test_restore_original_limit_behavior_resets_old_false_setting(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(kore_mobile, "KORE_DIR", tmp_path)
    path = tmp_path / "app_settings.json"
    path.write_text('{"new_chat_on_limit": false, "auto_tor": false}', encoding="utf-8")
    changed, detail = kore_mobile.restore_original_limit_behavior()
    assert changed is True and detail == "ok"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["new_chat_on_limit"] is True
    assert data["auto_tor"] is False
    assert kore_mobile.restore_original_limit_behavior() == (False, "ok")
