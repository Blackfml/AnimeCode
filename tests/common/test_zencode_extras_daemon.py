from __future__ import annotations

from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import chat_handoff
import zencode_common
import zencode_daemon
import zencode_files
import zencode_skills


def _request(
    base: str,
    path: str,
    *,
    token: str | None = None,
    method: str | None = None,
    body: object | None = None,
    raw: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    hdrs = dict(headers or {})
    data: bytes | None = raw
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    if token:
        hdrs["X-ZenCode-Token"] = token
    if method is None:
        method = "POST" if data is not None else "GET"
    req = urllib.request.Request(base + path, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read()


def _json(raw: bytes) -> dict:
    return json.loads(raw.decode("utf-8"))


@pytest.fixture()
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(zencode_common, "ZENCODE_DIR", tmp_path / "ZenCode")
    monkeypatch.setattr(zencode_common, "DAEMON_TOKEN_FILE", tmp_path / "daemon.token")
    monkeypatch.setattr(zencode_daemon._ZenCodeHandler, "_cached_token", None)
    monkeypatch.setattr(zencode_daemon, "append_log", lambda *args, **kwargs: None)
    monkeypatch.delenv("ZENCODE_WORKSPACE_DIR", raising=False)

    market = tmp_path / "market"
    market.mkdir()
    (market / "catalog.json").write_text(json.dumps({"entries": [
        {"kind": "skill", "name": "alpha", "description": "Skill alpha", "repo": "acme/skills", "category": "Testes"},
        {"kind": "skill", "name": "beta", "description": "Skill beta", "repo": "acme/skills", "category": "Docs"},
    ]}), encoding="utf-8")
    with zipfile.ZipFile(market / "skills.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("alpha/SKILL.md", "---\nname: alpha\ndescription: Skill alpha\n---\n# Alpha\n")
        archive.writestr("alpha/scripts/run.sh", "#!/bin/sh\necho ok\n")
        archive.writestr("beta/SKILL.md", "---\nname: beta\ndescription: Skill beta\n---\n# Beta\n")
    skills_target = tmp_path / "ops-skills"
    monkeypatch.setattr(zencode_skills, "skills_dir", lambda: skills_target)
    monkeypatch.setattr(zencode_skills, "search_dirs", lambda: [skills_target])
    monkeypatch.setattr(zencode_skills, "marketplace_dir", lambda: market)
    monkeypatch.setattr(zencode_skills, "_CATALOG_CACHE", None)

    tok = zencode_common.daemon_token(create=True)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), zencode_daemon._ZenCodeHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield {
            "base": f"http://127.0.0.1:{srv.server_port}",
            "token": tok,
            "tmp": tmp_path,
            "workspace": tmp_path / "ZenCode" / "workspace",
            "market": market,
            "skills": skills_target,
        }
    finally:
        srv.shutdown()
        srv.server_close()


def test_new_routes_require_token(server: dict) -> None:
    base, tok = server["base"], server["token"]
    for path in (
        "/api/files/download?name=alpha.txt", "/api/skills", "/api/skills/detail?name=alpha",
        "/api/studio", "/api/dev",
    ):
        status, _, raw = _request(base, path)
        assert status == 403 and _json(raw)["ok"] is False, path
    for path in (
        "/api/skills/install", "/api/skills/uninstall", "/api/handoff/continue",
        "/api/studio/export", "/api/studio/extract", "/api/dev",
    ):
        status, _, raw = _request(base, path, body={})
        assert status == 403 and _json(raw)["ok"] is False, path
    status, _, raw = _request(base, "/api/skills?t=" + tok)
    assert status == 200 and _json(raw)["ok"] is True
    status, _, raw = _request(base, "/api/dev", token=tok, headers={"Origin": "https://evil.example"})
    assert status == 403


def test_files_download_headers_limits_and_errors(server: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    base, tok, ws = server["base"], server["token"], server["workspace"]
    ws.mkdir(parents=True, exist_ok=True)
    name = "relatório final.txt"
    raw_bytes = "conteúdo do arquivo çãé".encode("utf-8")
    zencode_files.save_stream(io.BytesIO(raw_bytes), name, len(raw_bytes))

    quoted = urllib.parse.quote(name, safe="")
    status, headers, body = _request(base, "/api/files/download?name=" + quoted + "&t=" + tok)
    assert status == 200 and body == raw_bytes
    assert headers["content-type"].startswith("text/plain")
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["content-disposition"] == f"attachment; filename=\"download\"; filename*=UTF-8''{quoted}"

    status, _, raw = _request(base, "/api/files/download?name=ausente.txt&t=" + tok)
    assert status == 404 and "não encontrado" in _json(raw)["error"]
    status, _, raw = _request(base, "/api/files/download?name=..%2Fsettings.json&t=" + tok)
    assert status == 400
    status, _, raw = _request(base, "/api/files/download?name=&t=" + tok)
    assert status in (400, 404)

    monkeypatch.setattr(zencode_files, "MAX_DOWNLOAD_BYTES", 3)
    status, _, raw = _request(base, "/api/files/download?name=" + quoted + "&t=" + tok)
    assert status == 413 and "grande" in _json(raw)["error"].lower()


def test_skills_endpoints_install_detail_uninstall(server: dict) -> None:
    base, tok = server["base"], server["token"]
    status, _, raw = _request(base, "/api/skills", token=tok)
    state = _json(raw)
    assert status == 200 and state["ok"] is True
    assert state["total"] == 2 and state["zipAvailable"] is True
    assert state["installedCount"] == 0

    status, _, raw = _request(base, "/api/skills/detail?name=alpha&t=" + tok)
    assert status == 404

    status, _, raw = _request(base, "/api/skills/install", token=tok, body={"name": "alpha"})
    installed = _json(raw)
    assert status == 200 and installed["ok"] is True
    assert installed["name"] == "alpha" and installed["files"] == 2
    assert installed["installedCount"] == 1
    alpha = next(s for s in installed["skills"] if s["name"] == "alpha")
    assert alpha["installed"] is True
    assert (server["skills"] / "alpha" / "scripts" / "run.sh").is_file()

    status, _, raw = _request(base, "/api/skills/detail?name=alpha&t=" + tok)
    detail = _json(raw)
    assert status == 200 and "# Alpha" in detail["text"]

    status, _, raw = _request(base, "/api/skills/install", token=tok, body={"name": "../evil"})
    assert status == 400 and _json(raw)["ok"] is False
    status, _, raw = _request(base, "/api/skills/install", token=tok, body={"name": "naoexiste"})
    assert status == 400

    status, _, raw = _request(base, "/api/skills/uninstall", token=tok, body={"name": "alpha"})
    removed = _json(raw)
    assert status == 200 and removed["ok"] is True and removed["name"] == "alpha"
    assert removed["installedCount"] == 0 and removed["removed"]
    assert not (server["skills"] / "alpha").exists()
    status, _, raw = _request(base, "/api/skills/uninstall", token=tok, body={"name": "alpha"})
    assert status == 400


def test_studio_endpoints_export_extract_download(server: dict) -> None:
    base, tok, ws = server["base"], server["token"], server["workspace"]
    status, _, raw = _request(base, "/api/studio/export", token=tok, body={
        "format": "docx", "title": "Relatório", "content": "# Olá\n\n- item extraído",
    })
    res = _json(raw)
    assert status == 200 and res["ok"] is True
    assert res["format"] == "docx" and res["name"] == "relatorio.docx"
    assert res["bytes"] > 0 and (ws / "relatorio.docx").is_file()

    status, _, raw = _request(base, "/api/studio/extract", token=tok, body={"name": "relatorio.docx"})
    ext = _json(raw)
    assert status == 200 and "Olá" in ext["text"] and "item extraído" in ext["text"]

    status, _, raw = _request(base, "/api/studio", token=tok)
    st = _json(raw)
    assert status == 200 and [f["id"] for f in st["formats"]] == ["docx", "pdf", "html", "pptx", "slides", "xlsx", "txt"]
    assert "relatorio.docx" in [f["name"] for f in st["files"]]

    status, headers, body = _request(base, "/api/files/download?name=relatorio.docx&t=" + tok)
    assert status == 200 and len(body) == res["bytes"] and body.startswith(b"PK")
    assert "wordprocessingml" in headers["content-type"]

    status, _, raw = _request(base, "/api/studio/export", token=tok, body={"format": "pdf", "title": "PDF", "content": "texto"})
    pdf = _json(raw)
    assert status == 200 and pdf["name"] == "pdf.pdf"
    status, _, raw = _request(base, "/api/studio/extract", token=tok, body={"name": "pdf.pdf"})
    assert status == 400 and "PDF não é suportada" in _json(raw)["error"]

    status, _, raw = _request(base, "/api/studio/export", token=tok, body={"format": "exe", "content": "x"})
    assert status == 400
    status, _, raw = _request(base, "/api/studio/extract", token=tok, body={"name": "ausente.txt"})
    assert status == 404
    status, _, raw = _request(base, "/api/studio/extract", token=tok, body={"name": "../fora.txt"})
    assert status == 400


def test_dev_endpoints_cover_all_actions(server: dict) -> None:
    base, tok, tmp = server["base"], server["token"], server["tmp"]
    project = tmp / "proj"
    (project / "src").mkdir(parents=True)
    (project / "package.json").write_text(json.dumps({"main": "src/index.ts", "scripts": {"test": "bun test"}}), encoding="utf-8")
    (project / "tsconfig.json").write_text("{}", encoding="utf-8")
    (project / "bun.lock").write_text("", encoding="utf-8")
    (project / "src" / "index.ts").write_text("export const x = 1;\n", encoding="utf-8")
    (project / "a.txt").write_text("original", encoding="utf-8")

    status, _, raw = _request(base, "/api/dev?dir=" + urllib.parse.quote(str(project)), token=tok)
    state = _json(raw)
    assert status == 200 and state["ok"] is True
    assert state["directory"] == str(project.resolve())
    assert state["dna"] is None and state["checkpoints"] == [] and state["bugs"] == []
    assert state["overnight"]["tasks"] == [] and state["report"]

    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "dna.detect", "directory": str(project)})
    detected = _json(raw)
    assert status == 200 and "TypeScript" in detected["dna"]["architecture"]["languages"]
    assert detected["dna"]["architecture"]["packageManager"] == "bun"
    assert "<project_dna" in detected["context"]

    status, _, raw = _request(base, "/api/dev", token=tok, body={
        "action": "dna.save", "directory": str(project), "name": "Projeto X", "notes": "Notas",
    })
    saved = _json(raw)
    assert status == 200 and saved["dna"]["name"] == "Projeto X" and "Notas: Notas" in saved["context"]

    status, _, raw = _request(base, "/api/dev", token=tok, body={
        "action": "tm.create", "directory": str(project), "label": "Marco zero",
    })
    created = _json(raw)
    assert status == 200 and created["checkpoint"]["label"] == "Marco zero"
    cp_id = created["checkpoint"]["id"]
    assert len(created["checkpoints"]) == 1

    (project / "a.txt").write_text("mudado", encoding="utf-8")
    status, _, raw = _request(base, "/api/dev", token=tok, body={
        "action": "tm.restore", "directory": str(project), "id": cp_id,
    })
    restored = _json(raw)
    assert status == 200 and restored["restored"] > 0
    assert (project / "a.txt").read_text(encoding="utf-8") == "original"
    assert restored["checkpoint"]["restoredAt"]

    status, _, raw = _request(base, "/api/dev", token=tok, body={
        "action": "term.analyze", "directory": str(project),
        "output": "src/app.ts(4,2): error TS2322: tipo errado", "command": "bunx tsc", "exit_code": 1,
    })
    analyzed = _json(raw)
    assert status == 200 and analyzed["diagnostic"]["category"] == "typescript"
    assert "bunx tsc" in analyzed["prompt"] and "exit code 1" in analyzed["prompt"]

    status, _, raw = _request(base, "/api/dev", token=tok, body={
        "action": "bug.save", "directory": str(project), "title": "Bug do botão",
        "notes": "ao clicar", "logs": "Error: falhou", "url": "http://127.0.0.1/session/ses_1",
    })
    bug_res = _json(raw)
    assert status == 200 and bug_res["bug"]["title"] == "Bug do botão"
    assert len(bug_res["bugs"]) == 1 and "Bug do botão" in bug_res["prompt"]
    bug_id = bug_res["bug"]["id"]
    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "bug.report", "directory": str(project), "id": bug_id})
    assert status == 200 and "Título: Bug do botão" in _json(raw)["prompt"]
    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "bug.delete", "directory": str(project), "id": bug_id})
    assert status == 200 and _json(raw)["bugs"] == []

    status, _, raw = _request(base, "/api/dev", token=tok, body={
        "action": "overnight.add", "directory": str(project), "title": "Tarefa 1",
        "prompt": "Fazer algo", "test_command": "bun test",
    })
    added = _json(raw)
    assert status == 200 and added["task"]["status"] == "queued" and len(added["overnight"]["tasks"]) == 1
    task_id = added["task"]["id"]
    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "overnight.list", "directory": str(project)})
    listed = _json(raw)
    assert status == 200 and len(listed["overnight"]["tasks"]) == 1 and "Tarefa 1" in listed["report"]
    status, _, raw = _request(base, "/api/dev", token=tok, body={
        "action": "overnight.update", "directory": str(project), "id": task_id, "status": "running",
    })
    running = _json(raw)
    assert status == 200 and running["overnight"]["running"] is True and running["task"]["status"] == "running"
    status, _, raw = _request(base, "/api/dev", token=tok, body={
        "action": "overnight.update", "directory": str(project), "id": task_id,
        "status": "ready", "summary": "feito", "testPassed": True,
    })
    ready = _json(raw)
    assert status == 200 and ready["overnight"]["running"] is False
    assert "PASSOU" in ready["report"] and "[READY] Tarefa 1" in ready["report"]
    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "overnight.report", "directory": str(project)})
    assert status == 200 and "[READY] Tarefa 1" in _json(raw)["report"]
    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "overnight.remove", "directory": str(project), "id": task_id})
    assert status == 200 and _json(raw)["overnight"]["tasks"] == []
    _request(base, "/api/dev", token=tok, body={"action": "overnight.add", "directory": str(project), "title": "T2", "prompt": "P2"})
    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "overnight.clear", "directory": str(project)})
    assert status == 200 and _json(raw)["overnight"]["tasks"] == []

    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "tm.delete", "directory": str(project), "id": cp_id})
    assert status == 200 and _json(raw)["checkpoints"] == []
    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "nao.existe", "directory": str(project)})
    assert status == 400 and "desconhecida" in _json(raw)["error"].lower()
    status, _, raw = _request(base, "/api/dev", token=tok, body={"action": "dna.detect", "directory": str(tmp / "ausente")})
    assert status == 400
    status, _, raw = _request(base, "/api/dev?dir=" + urllib.parse.quote(str(tmp / "ausente")), token=tok)
    assert status == 400


def test_handoff_continue_endpoint_states_and_alias(server: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    base, tok = server["base"], server["token"]
    for bad in ("", "abc", "ses_", "ses_abc-def", "../ses_abc"):
        status, _, raw = _request(base, "/api/handoff/continue", token=tok, body={"session_id": bad})
        assert status == 400 and "inválida" in _json(raw)["error"]

    monkeypatch.setattr(chat_handoff, "AVAILABLE", False)
    status, _, raw = _request(base, "/api/handoff/continue", token=tok, body={"session_id": "ses_abc123"})
    assert status == 503 and "desativado" in _json(raw)["error"]

    monkeypatch.setattr(chat_handoff, "AVAILABLE", True)
    calls: list[str] = []

    def fake_move(sid, model_override=""):
        calls.append(sid)
        return "ses_nova999", "ok"

    monkeypatch.setattr(chat_handoff, "move_to_new_chat", fake_move)
    status, _, raw = _request(base, "/api/handoff/continue", token=tok, body={"session_id": "ses_abc123"})
    res = _json(raw)
    assert status == 200 and res["ok"] is True
    assert res["old_session_id"] == "ses_abc123" and res["new_session_id"] == "ses_nova999"
    assert res["note"] == "ok" and res["message"] == "Nova conversa criada com todo o contexto desta."
    assert calls == ["ses_abc123"]

    status, _, raw = _request(base, "/api/continuar", token=tok, body={"sessionId": "ses_abc123"})
    assert status == 200 and _json(raw)["new_session_id"] == "ses_nova999"

    monkeypatch.setattr(chat_handoff, "move_to_new_chat", lambda sid, model_override="": ("ses_done000", "already moved"))
    status, _, raw = _request(base, "/api/handoff/continue", token=tok, body={"session_id": "ses_abc123"})
    res = _json(raw)
    assert status == 200 and res["new_session_id"] == "ses_done000"
    assert "já foi continuada" in res["message"]

    monkeypatch.setattr(chat_handoff, "move_to_new_chat", lambda sid, model_override="": ("", "that chat is archived"))
    status, _, raw = _request(base, "/api/handoff/continue", token=tok, body={"session_id": "ses_abc123"})
    err = _json(raw)
    assert status == 400 and err["code"] == "that chat is archived" and "arquivada" in err["error"]

    monkeypatch.setattr(chat_handoff, "move_to_new_chat", lambda sid, model_override="": ("", "OpenCode didn't open the new chat (timeout)"))
    status, _, raw = _request(base, "/api/handoff/continue", token=tok, body={"session_id": "ses_abc123"})
    err = _json(raw)
    assert status == 400 and err["error"].startswith("O OpenCode não abriu") and "timeout" in err["error"]

    def boom(sid, model_override=""):
        raise RuntimeError("falhou")

    monkeypatch.setattr(chat_handoff, "move_to_new_chat", boom)
    status, _, raw = _request(base, "/api/handoff/continue", token=tok, body={"session_id": "ses_abc123"})
    assert status == 500 and "Falha ao continuar" in _json(raw)["error"]
