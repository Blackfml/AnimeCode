from __future__ import annotations

from http.server import ThreadingHTTPServer
import json
import sys
from pathlib import Path
import threading
import urllib.error
import urllib.request

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import zencode_agents
import zencode_common
import zencode_daemon
from zencode_ui_js import build_zencode_bundle_js


@pytest.fixture()
def isolated_agents(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    config_dir = tmp_path / "config" / "opencode"
    monkeypatch.setenv("ZENCODE_OPENCODE_CONFIG_DIR", str(config_dir))
    return config_dir / "agents"


def test_create_and_list_agent_in_config_dir(isolated_agents: Path) -> None:
    created = zencode_agents.create_agent("Analista de Dados", "Você é um analista.\n\nLinha 2")
    path = isolated_agents / "analista-de-dados.md"

    assert created == {
        "name": "analista-de-dados",
        "id": "analista-de-dados",
        "description": "Você é um analista.",
        "mode": "primary",
        "file": "analista-de-dados.md",
    }
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\ndescription: 'Você é um analista.'\nmode: primary\n---\n\n")
    assert text.endswith("Você é um analista.\n\nLinha 2\n")
    assert zencode_agents.list_agents() == [created]


def test_frontmatter_quotes_and_existing_agents_are_preserved(isolated_agents: Path) -> None:
    isolated_agents.mkdir(parents=True)
    ghost = isolated_agents / "ghost.md"
    ghost.write_text("---\ndescription: 'Agente do operador'\nmode: primary\n---\n\n[GHOST]\n", encoding="utf-8")

    created = zencode_agents.create_agent("Revisor", "# Revisar\n\nUse o operador's prompt.", description="Operador's revisor")
    assert created["description"] == "Operador's revisor"
    text = (isolated_agents / "revisor.md").read_text(encoding="utf-8")
    assert "description: 'Operador''s revisor'" in text
    assert ghost.read_text(encoding="utf-8").startswith("---\ndescription: 'Agente do operador'")

    names = [item["name"] for item in zencode_agents.list_agents()]
    assert names == ["ghost", "revisor"]


def test_existing_name_is_not_overwritten_and_invalid_inputs_fail(isolated_agents: Path) -> None:
    zencode_agents.create_agent("ghost", "prompt original")
    original = (isolated_agents / "ghost.md").read_text(encoding="utf-8")

    with pytest.raises(FileExistsError):
        zencode_agents.create_agent("Ghost", "prompt novo")
    assert (isolated_agents / "ghost.md").read_text(encoding="utf-8") == original

    for bad_name in ("", "   ", ".", "..", "../escapar", "a/b", "a\\b", ".oculto", "!!!"):
        with pytest.raises(ValueError):
            zencode_agents.create_agent(bad_name, "prompt")
    with pytest.raises(ValueError):
        zencode_agents.create_agent("valido", "   \n  ")
    with pytest.raises(ValueError):
        zencode_agents.create_agent("valido", "prompt", mode="invalido")
    assert [item["name"] for item in zencode_agents.list_agents()] == ["ghost"]
    assert not (isolated_agents.parent.parent / "escapar.md").exists()


def test_list_skips_symlinks_and_invalid_utf8(isolated_agents: Path) -> None:
    isolated_agents.mkdir(parents=True)
    outside = isolated_agents.parent / "fora.md"
    outside.write_text("---\ndescription: fora\n---\n\nfora", encoding="utf-8")
    (isolated_agents / "link.md").symlink_to(outside)
    (isolated_agents / "ruim.md").write_bytes(b"\xff\xfe\x00")
    zencode_agents.create_agent("bom", "prompt bom")

    agents = zencode_agents.list_agents()
    assert [item["name"] for item in agents] == ["bom"]


def test_get_update_and_delete_agent_preserve_metadata(isolated_agents: Path) -> None:
    isolated_agents.mkdir(parents=True)
    manual = isolated_agents / "manual.md"
    manual.write_text(
        "---\n"
        "name: Manual\n"
        "description: 'Descrição antiga'\n"
        "mode: primary\n"
        "model: provider/model\n"
        "tools:\n"
        "  read: true\n"
        "---\n\n"
        "Prompt manual\n",
        encoding="utf-8",
    )
    zencode_agents.create_agent("Outro", "Prompt do outro")

    detail = zencode_agents.get_agent("manual")
    assert detail["name"] == "Manual"
    assert detail["description"] == "Descrição antiga"
    assert detail["mode"] == "primary"
    assert detail["prompt"] == "Prompt manual"

    updated = zencode_agents.update_agent(
        "manual",
        "Novo prompt\n\nCom duas linhas",
        mode="subagent",
        description="Descrição nova",
    )
    assert updated == {
        "name": "Manual",
        "id": "manual",
        "description": "Descrição nova",
        "mode": "subagent",
        "file": "manual.md",
    }
    text = manual.read_text(encoding="utf-8")
    assert "description: 'Descrição nova'" in text
    assert "mode: subagent" in text
    assert "name: Manual" in text
    assert "model: provider/model" in text
    assert "tools:\n  read: true" in text
    assert text.endswith("---\n\nNovo prompt\n\nCom duas linhas\n")
    assert (isolated_agents / "outro.md").is_file()

    with pytest.raises(ValueError):
        zencode_agents.update_agent("manual", "   ")
    with pytest.raises(ValueError):
        zencode_agents.update_agent("manual", "prompt", mode="invalido")
    with pytest.raises(FileNotFoundError):
        zencode_agents.update_agent("nao-existe", "prompt")
    with pytest.raises(ValueError):
        zencode_agents.get_agent("../manual")
    assert "Novo prompt" in manual.read_text(encoding="utf-8")

    removed = zencode_agents.delete_agent("manual")
    assert removed == {"id": "manual", "name": "Manual", "file": "manual.md"}
    assert not manual.exists()
    assert [item["id"] for item in zencode_agents.list_agents()] == ["outro"]
    with pytest.raises(FileNotFoundError):
        zencode_agents.delete_agent("manual")


def test_daemon_agents_routes_create_and_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_dir = tmp_path / "config" / "opencode"
    monkeypatch.setenv("ZENCODE_OPENCODE_CONFIG_DIR", str(config_dir))
    monkeypatch.setattr(zencode_common, "DAEMON_TOKEN_FILE", tmp_path / "daemon.token")
    monkeypatch.setattr(zencode_daemon._ZenCodeHandler, "_cached_token", None)
    monkeypatch.setattr(zencode_daemon, "append_log", lambda *args, **kwargs: None)
    tok = zencode_common.daemon_token(create=True)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), zencode_daemon._ZenCodeHandler)
    port = srv.server_port
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"

        with urllib.request.urlopen(base + "/api/agents", timeout=3) as response:
            data = json.loads(response.read().decode("utf-8"))
        assert data["ok"] is True
        assert data["agents"] == []

        req = urllib.request.Request(
            base + "/api/agents",
            data=json.dumps({"name": "teste", "prompt": "Prompt de teste"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-ZenCode-Token": tok},
        )
        with urllib.request.urlopen(req, timeout=3) as response:
            created = json.loads(response.read().decode("utf-8"))
        assert created["ok"] is True
        assert created["agent"]["name"] == "teste"
        assert (config_dir / "agents" / "teste.md").is_file()

        with urllib.request.urlopen(base + "/api/agents", timeout=3) as response:
            data = json.loads(response.read().decode("utf-8"))
        assert [item["name"] for item in data["agents"]] == ["teste"]

        detail_req = urllib.request.Request(
            base + "/api/agents/detail?id=teste",
            headers={"X-ZenCode-Token": tok},
        )
        with urllib.request.urlopen(detail_req, timeout=3) as response:
            detail = json.loads(response.read().decode("utf-8"))
        assert detail["agent"]["prompt"] == "Prompt de teste"
        assert detail["agent"]["mode"] == "primary"

        update_req = urllib.request.Request(
            base + "/api/agents/update",
            data=json.dumps(
                {"id": "teste", "prompt": "Prompt atualizado", "mode": "subagent", "description": "Nova descrição"}
            ).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-ZenCode-Token": tok},
        )
        with urllib.request.urlopen(update_req, timeout=3) as response:
            updated = json.loads(response.read().decode("utf-8"))
        assert updated["agent"]["mode"] == "subagent"
        assert updated["agent"]["description"] == "Nova descrição"
        with urllib.request.urlopen(detail_req, timeout=3) as response:
            detail = json.loads(response.read().decode("utf-8"))
        assert detail["agent"]["prompt"] == "Prompt atualizado"

        duplicate = urllib.request.Request(
            base + "/api/agents",
            data=json.dumps({"name": "teste", "prompt": "Outro"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-ZenCode-Token": tok},
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(duplicate, timeout=3)
        assert exc.value.code == 409

        invalid = urllib.request.Request(
            base + "/api/agents",
            data=json.dumps({"name": "../fora", "prompt": "Outro"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-ZenCode-Token": tok},
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(invalid, timeout=3)
        assert exc.value.code == 400

        delete_req = urllib.request.Request(
            base + "/api/agents/delete",
            data=json.dumps({"id": "teste"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-ZenCode-Token": tok},
        )
        with urllib.request.urlopen(delete_req, timeout=3) as response:
            deleted = json.loads(response.read().decode("utf-8"))
        assert deleted["deleted"]["id"] == "teste"
        assert not (config_dir / "agents" / "teste.md").exists()
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(detail_req, timeout=3)
        assert exc.value.code == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_agent_ui_controls_and_bundle_include_editing_flow() -> None:
    ui = (ROOT / "src" / "zencode_ui_js.py").read_text(encoding="utf-8")
    assert 'id="krTab-agents"' in ui
    assert 'id="krAgentName"' in ui
    assert 'id="krAgentDesc"' in ui
    assert 'id="krAgentMode"' in ui
    assert 'id="krAgentPrompt"' in ui
    assert 'Prompt do agente (prompt.md)' in ui
    assert "api('/api/agents'" in ui
    assert "api('/api/agents/update'" in ui
    assert "api('/api/agents/delete'" in ui
    assert "api('/api/agents/detail?id='" in ui
    assert 'data-agent-edit=' in ui
    assert 'data-agent-del=' in ui
    assert "Salvar alterações" in ui
    assert "async function loadAgents()" in ui
    bundle = build_zencode_bundle_js()
    assert "krAgentCreate" in bundle
    assert "Criar agente" in bundle
    assert "Salvar alterações" in bundle
    assert "data-agent-del" in bundle
