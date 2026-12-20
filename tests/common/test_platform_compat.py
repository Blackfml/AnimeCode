"""Contracts that must work with the native backend on both Linux and Windows."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import warp_embedded


def test_locate_binary_selects_platform_pair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows usa usque.exe/usque.sha256; Linux usa usque/usque-linux.sha256."""
    binary_name, checksum_name = warp_embedded._binary_names()
    payload = b"fake-usque-binary"
    (tmp_path / binary_name).write_bytes(payload)
    (tmp_path / checksum_name).write_text(
        hashlib.sha256(payload).hexdigest() + "  " + binary_name + "\n", encoding="utf-8"
    )
    monkeypatch.setattr(warp_embedded, "_assets_dir", lambda: tmp_path)

    path, err = warp_embedded.locate_binary()

    assert err == "", err
    assert Path(path).name == binary_name


def test_locate_binary_caches_checksum_until_binary_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary_name, checksum_name = warp_embedded._binary_names()
    binary = tmp_path / binary_name
    sha_file = tmp_path / checksum_name
    payload = b"fake-usque-binary-v1"
    binary.write_bytes(payload)
    sha_file.write_text(hashlib.sha256(payload).hexdigest() + "  " + binary_name + "\n", encoding="utf-8")
    monkeypatch.setattr(warp_embedded, "_assets_dir", lambda: tmp_path)
    calls: list[Path] = []
    orig = warp_embedded._sha256_file

    def counting(path: Path) -> str:
        calls.append(path)
        return orig(path)

    monkeypatch.setattr(warp_embedded, "_sha256_file", counting)
    path, err = warp_embedded.locate_binary()
    assert err == "" and Path(path).name == binary_name
    assert len(calls) == 1
    path2, err2 = warp_embedded.locate_binary()
    assert err2 == "" and path2 == path
    assert len(calls) == 1

    payload2 = b"fake-usque-binary-v2-changed"
    binary.write_bytes(payload2)
    sha_file.write_text(hashlib.sha256(payload2).hexdigest() + "  " + binary_name + "\n", encoding="utf-8")
    path3, err3 = warp_embedded.locate_binary()
    assert err3 == "" and path3 == path
    assert len(calls) == 2


def test_locate_binary_rejects_checksum_mismatch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary_name, checksum_name = warp_embedded._binary_names()
    (tmp_path / binary_name).write_bytes(b"modified")
    (tmp_path / checksum_name).write_text("0" * 64 + "  " + binary_name + "\n", encoding="utf-8")
    monkeypatch.setattr(warp_embedded, "_assets_dir", lambda: tmp_path)

    path, err = warp_embedded.locate_binary()

    assert path == ""
    assert err.startswith("sha256_mismatch")


def test_inspect_tracked_usque_accepts_platform_process_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """O nome do processo é 'usque.exe' no Windows, 'usque' no Linux e o binário Android no Termux."""
    expected_name = warp_embedded._binary_names()[0]

    class _Proc:
        def name(self) -> str:
            return expected_name

        def is_running(self) -> bool:
            return True

        def status(self) -> str:
            return "running"

        def create_time(self) -> float:
            return 1000.0

    class _FakePsutil:
        STATUS_ZOMBIE = "zombie"

        @staticmethod
        def pid_exists(pid: int) -> bool:
            return True

        @staticmethod
        def Process(pid: int) -> _Proc:
            return _Proc()

    monkeypatch.setitem(sys.modules, "psutil", _FakePsutil)
    kind, proc = warp_embedded._inspect_tracked_usque({"pid": 4242, "create_time": 1000.0})

    assert kind == "alive"
    assert isinstance(proc, _Proc)


def test_android_apk_open_url_writes_native_bridge_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import zencode_platform

    target = tmp_path / "run" / "android-open-url"
    monkeypatch.setattr(zencode_platform, "IS_ANDROID", True)
    monkeypatch.setattr(zencode_platform, "IS_APK", True)
    monkeypatch.setenv("ZENCODE_ANDROID_OPEN_URL_FILE", str(target))

    assert zencode_platform.open_external_url("https://example.com/a?b=1") is True
    assert target.read_text(encoding="utf-8") == "https://example.com/a?b=1\n"
    assert zencode_platform.open_external_url("javascript:alert(1)") is False


def test_android_autostart_is_noop_in_apk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import zencode_common

    monkeypatch.setattr(zencode_common, "IS_APK", True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))

    ok, message = zencode_common.set_autostart(True, "zencode-mobile start")
    assert ok is False
    assert "APK" in message
    assert not (tmp_path / ".termux").exists()

    ok, _ = zencode_common.set_autostart(False, "")
    assert ok is True
    assert not (tmp_path / ".termux").exists()
