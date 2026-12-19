from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import chat_handoff


def test_local_opencode_api_needs_mobile_port_and_password(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(chat_handoff, "DEST_DIR", tmp_path)
    monkeypatch.setenv("ZENCODE_MOBILE_OPENCODE_PORT", "42989")
    assert chat_handoff._local_opencode_api() is None
    pw = tmp_path / "mobile" / "opencode_password"
    pw.parent.mkdir(parents=True)
    pw.write_text("secret-pw\n", encoding="utf-8")
    assert chat_handoff._local_opencode_api() == ("http://127.0.0.1:42989", "secret-pw")
    monkeypatch.delenv("ZENCODE_MOBILE_OPENCODE_PORT", raising=False)
    assert chat_handoff._local_opencode_api() is None


def test_api_model_parses_provider_model_and_variant() -> None:
    assert chat_handoff._api_model("opencode/deepseek-v4.1-flash-free") == {
        "providerID": "opencode",
        "modelID": "deepseek-v4.1-flash-free",
    }
    assert chat_handoff._api_model("openrouter/x/y#high") == {
        "providerID": "openrouter",
        "modelID": "x/y",
        "variant": "high",
    }
    assert chat_handoff._api_model("") is None
    assert chat_handoff._api_model("no-slash") is None


def test_api_move_creates_session_and_sends_context_async(tmp_path: Path, monkeypatch) -> None:
    calls: list[tuple] = []
    responses = [(200, b'{"id":"ses_new123"}'), (204, b"")]

    def fake_call(base, password, method, path, payload=None, timeout=10.0):
        calls.append((base, password, method, path, payload, timeout))
        return responses.pop(0)

    monkeypatch.setattr(chat_handoff, "_api_call", fake_call)
    info = {
        "title": "Minha conversa",
        "directory": str(tmp_path),
        "agent": "build",
        "model": "opencode/deepseek-v4.1-flash-free",
    }
    new_sid, note = chat_handoff._api_move_to_new_chat(("http://127.0.0.1:42989", "pw"), "ses_old", info, "# contexto")
    assert (new_sid, note) == ("ses_new123", "ok")
    assert len(calls) == 2
    create = calls[0]
    assert create[:4] == ("http://127.0.0.1:42989", "pw", "POST", "/session?" + chat_handoff.urllib.parse.urlencode({"directory": str(tmp_path)}))
    assert create[4]["title"] == "Minha conversa (continued)"
    prompt = calls[1]
    assert prompt[:4] == ("http://127.0.0.1:42989", "pw", "POST", "/session/ses_new123/prompt_async")
    assert prompt[4]["agent"] == "build"
    assert prompt[4]["model"] == {"providerID": "opencode", "modelID": "deepseek-v4.1-flash-free"}
    text = prompt[4]["parts"][0]["text"]
    assert chat_handoff.CONTINUE_MSG in text and "# contexto" in text


def test_move_to_new_chat_uses_api_before_cli(tmp_path: Path, monkeypatch) -> None:
    recorded: list[tuple] = []
    pointed: list[tuple] = []
    monkeypatch.setattr(chat_handoff, "root_chat", lambda sid: sid)
    monkeypatch.setattr(chat_handoff, "already_moved", lambda sid: "")
    monkeypatch.setattr(chat_handoff, "chat_info", lambda sid: {
        "title": "Antiga", "directory": str(tmp_path), "agent": "build", "model": "", "archived": False,
    })
    monkeypatch.setattr(chat_handoff, "moved_from", lambda sid: {})
    monkeypatch.setattr(chat_handoff, "build_handoff", lambda sid, original_request="": "contexto completo")
    monkeypatch.setattr(chat_handoff, "_local_opencode_api", lambda: ("http://127.0.0.1:42989", "pw"))
    monkeypatch.setattr(chat_handoff, "_api_move_to_new_chat", lambda target, sid, info, text, model_override="": ("ses_novo", "ok"))
    monkeypatch.setattr(chat_handoff, "_record_move", lambda old, new, prev: recorded.append((old, new)))
    monkeypatch.setattr(chat_handoff, "post_pointer", lambda old, new: pointed.append((old, new)) or True)
    monkeypatch.setattr(chat_handoff, "find_opencode_cli", lambda: (_ for _ in ()).throw(AssertionError("CLI não deveria ser usado")))

    assert chat_handoff.move_to_new_chat("ses_antigo") == ("ses_novo", "ok")
    assert recorded == [("ses_antigo", "ses_novo")]
    assert pointed == [("ses_antigo", "ses_novo")]


def test_api_prompt_failure_deletes_orphan_session(tmp_path: Path, monkeypatch) -> None:
    calls: list[tuple] = []

    def fake_call(base, password, method, path, payload=None, timeout=10.0):
        calls.append((method, path))
        if method == "POST" and path == "/session" + "?" + chat_handoff.urllib.parse.urlencode({"directory": str(tmp_path)}):
            return 200, b'{"id":"ses_orphan"}'
        if path.endswith("/prompt_async"):
            return 500, b""
        if method == "DELETE":
            return 204, b""
        return 500, b""

    monkeypatch.setattr(chat_handoff, "_api_call", fake_call)
    info = {"title": "x", "directory": str(tmp_path), "agent": "", "model": ""}
    assert chat_handoff._api_move_to_new_chat(("http://127.0.0.1:1", "pw"), "ses_old", info, "ctx") == ("", "api_prompt_http_500")
    assert ("DELETE", "/session/ses_orphan") in calls
