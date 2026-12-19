from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import auto_resume
import chat_handoff
import zencode_network
import zen_guard


def _inline_threads(monkeypatch) -> None:
    class InlineThread:
        def __init__(self, *args, **kwargs) -> None:
            self._target = kwargs.get("target")

        def start(self) -> None:
            if self._target:
                self._target()

    monkeypatch.setattr(zencode_network.threading, "Thread", InlineThread)
    monkeypatch.setattr(zencode_network.time, "sleep", lambda _seconds: None)


def test_ip_rotation_uses_handoff_with_context_by_default(tmp_path: Path, monkeypatch) -> None:
    sid = "ses_abc123"
    moved: list[str] = []
    resumed: list[list[str] | None] = []

    monkeypatch.setattr(zencode_network, "_load_app_settings", lambda: {"new_chat_on_limit": True})
    monkeypatch.setattr(chat_handoff, "AVAILABLE", True)
    monkeypatch.setattr(
        chat_handoff,
        "move_to_new_chat",
        lambda sid, model_override="": moved.append(sid) or ("ses_novo999", "ok"),
    )
    monkeypatch.setattr(auto_resume, "is_auto_resume_enabled", lambda: True)
    monkeypatch.setattr(auto_resume, "clear_opencode_free_limit", lambda *args, **kwargs: 0)
    monkeypatch.setattr(
        auto_resume,
        "resume_active_session",
        lambda sids=None, model="": resumed.append(sids) or (True, "ok"),
    )
    monkeypatch.setattr(zencode_network, "GUARD_STATE_FILE", tmp_path / "guard_state.json")
    monkeypatch.setattr(zencode_network, "GUARD_DIR", tmp_path / "guard")
    _inline_threads(monkeypatch)

    engine = zencode_network.ZenCodeNetworkEngine()
    engine._read_guard_state = lambda: {}
    engine._trigger_limit_resume(sid, "free limit reached")

    assert moved == [sid]
    assert resumed == []


def test_handoff_failure_falls_back_to_same_session(tmp_path: Path, monkeypatch) -> None:
    sid = "ses_abc123"
    resumed: list[list[str] | None] = []

    monkeypatch.setattr(zencode_network, "_load_app_settings", lambda: {"new_chat_on_limit": True})
    monkeypatch.setattr(chat_handoff, "AVAILABLE", True)
    monkeypatch.setattr(chat_handoff, "move_to_new_chat", lambda sid, model_override="": ("", "timeout"))
    monkeypatch.setattr(auto_resume, "is_auto_resume_enabled", lambda: True)
    monkeypatch.setattr(auto_resume, "clear_opencode_free_limit", lambda *args, **kwargs: 0)
    monkeypatch.setattr(
        auto_resume,
        "resume_active_session",
        lambda sids=None, model="": resumed.append(sids) or (True, "ok"),
    )
    monkeypatch.setattr(zencode_network, "GUARD_STATE_FILE", tmp_path / "guard_state.json")
    monkeypatch.setattr(zencode_network, "GUARD_DIR", tmp_path / "guard")
    _inline_threads(monkeypatch)

    engine = zencode_network.ZenCodeNetworkEngine()
    engine._read_guard_state = lambda: {}
    engine._trigger_limit_resume(sid, "free limit reached")

    assert resumed == [[sid]]


def test_zen_guard_chat_move_uses_original_setting(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(zen_guard, "DEST_DIR", tmp_path)
    monkeypatch.setattr(chat_handoff, "AVAILABLE", True)
    settings = tmp_path / "app_settings.json"
    assert zen_guard._chat_move_enabled() is True
    settings.write_text('{"new_chat_on_limit": false}', encoding="utf-8")
    assert zen_guard._chat_move_enabled() is False
    settings.write_text('{"new_chat_on_limit": true}', encoding="utf-8")
    assert zen_guard._chat_move_enabled() is True


def test_post_rotate_handoff_moves_old_limited_chat(tmp_path: Path, monkeypatch) -> None:
    moved: list[tuple[str, str]] = []
    monkeypatch.setattr(zen_guard, "DEST_DIR", tmp_path)
    monkeypatch.setattr(zen_guard, "GUARD_LOG_FILE", tmp_path / "guard.log")
    (tmp_path / "app_settings.json").write_text('{"new_chat_on_limit": true}', encoding="utf-8")
    monkeypatch.setattr(chat_handoff, "AVAILABLE", True)
    monkeypatch.setattr(chat_handoff, "root_chat", lambda sid: sid)
    monkeypatch.setattr(chat_handoff, "already_moved", lambda sid: "")
    monkeypatch.setattr(
        chat_handoff,
        "move_to_new_chat",
        lambda sid, model_override="": moved.append((sid, model_override)) or ("ses_new999", "ok"),
    )
    monkeypatch.setattr(auto_resume, "is_auto_resume_enabled", lambda: True)

    left, handled = zen_guard._move_limited_chats({}, ["ses_abc123"], 1_800_000_000, post_rotate=True)

    assert left == [] and handled == 1
    assert moved == [("ses_abc123", "")]


def test_aether_relay_reuses_android_peer_when_owner_is_hidden(monkeypatch) -> None:
    import socket
    import warp_aether

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    try:
        monkeypatch.setattr(warp_aether, "IS_ANDROID", True)
        monkeypatch.setattr(warp_aether, "_find_port_owner", lambda _port: None)
        ok, msg = warp_aether._start_relay_server(port, port + 1000)
        assert ok is True and msg == "relay_reused_peer_unknown"
    finally:
        listener.close()
