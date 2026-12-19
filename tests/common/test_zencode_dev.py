from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import zencode_dev


@pytest.fixture()
def dev_env(tmp_path: Path) -> dict[str, Path]:
    project = tmp_path / "proj"
    (project / "src").mkdir(parents=True)
    (project / ".git").mkdir()
    (project / "node_modules" / "x").mkdir(parents=True)
    (project / "package.json").write_text(json.dumps({
        "name": "proj",
        "main": "src/index.ts",
        "scripts": {"test": "bun test", "build": "bun build"},
        "dependencies": {"solid-js": "^1.9.0"},
        "devDependencies": {"vite": "^6.0.0"},
    }), encoding="utf-8")
    (project / "bun.lock").write_text("", encoding="utf-8")
    (project / "tsconfig.json").write_text("{}", encoding="utf-8")
    (project / "src" / "index.ts").write_text("export const x = 1;\n", encoding="utf-8")
    (project / "README.md").write_text("# Proj\n", encoding="utf-8")
    (project / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (project / "node_modules" / "x" / "index.js").write_text("module.exports = 1;\n", encoding="utf-8")
    return {"project": project, "dev": tmp_path / "dev"}


def test_dna_detect_save_reload_and_context(dev_env: dict[str, Path]) -> None:
    project, dev = dev_env["project"], dev_env["dev"]
    dna = zencode_dev.detect_project_dna(project, dev)
    assert dna["name"] == "proj"
    arch = dna["architecture"]
    assert "TypeScript" in arch["languages"]
    assert arch["packageManager"] == "bun"
    assert "SolidJS" in arch["frameworks"] and "Vite" in arch["frameworks"]
    assert arch["entrypoints"] == ["src/index.ts"]
    assert "src/" in arch["structure"] and "README.md" in arch["structure"]
    assert not any(part in arch["structure"] for part in (".git/", "node_modules/"))
    assert dna["scripts"]["test"] == "bun test"
    assert {d["name"] for d in dna["dependencies"]} == {"solid-js", "vite"}
    assert zencode_dev.load_project_dna(project, dev) == dna
    assert zencode_dev.dna_file(project, dev).is_file()

    updated = zencode_dev.save_dna_updates(project, {
        "name": "Meu Projeto",
        "notes": "Sempre rodar bun test.",
        "conventions": ["usar tab", "  ", "sem ponto e vírgula"],
        "decisions": [
            {"title": "Usar Bun", "rationale": "Mais rápido"},
            {"title": ""},
            "ignorar",
        ],
    }, dev)
    assert updated["name"] == "Meu Projeto"
    assert updated["notes"] == "Sempre rodar bun test."
    assert updated["conventions"] == ["usar tab", "sem ponto e vírgula"]
    assert len(updated["decisions"]) == 1
    decision = updated["decisions"][0]
    assert decision["title"] == "Usar Bun" and decision["rationale"] == "Mais rápido"
    assert decision["id"] and decision["date"]

    reloaded = zencode_dev.load_project_dna(project, dev)
    assert reloaded["name"] == "Meu Projeto"
    context = zencode_dev.format_project_dna_context(reloaded)
    assert '<project_dna project="Meu Projeto">' in context
    assert "SolidJS" in context and "PM: bun" in context
    assert "Convenções:" in context and "- usar tab" in context
    assert "Decisões arquiteturais:" in context and "- Usar Bun: Mais rápido" in context
    assert "Notas: Sempre rodar bun test." in context
    assert context.rstrip().endswith("</project_dna>")

    redetected = zencode_dev.detect_project_dna(project, dev)
    assert redetected["name"] == "Meu Projeto"
    assert redetected["notes"] == "Sempre rodar bun test."


def test_resolve_project_and_hash_rules(dev_env: dict[str, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    project = dev_env["project"]
    assert zencode_dev.resolve_project(project) == project.resolve()
    h = zencode_dev.project_hash(project)
    assert len(h) == 14 and re.fullmatch(r"[0-9a-f]{14}", h)
    with pytest.raises(zencode_dev.DevError, match="não encontrada"):
        zencode_dev.resolve_project(tmp_path / "ausente")
    file_path = project / "README.md"
    with pytest.raises(zencode_dev.DevError, match="não é uma pasta"):
        zencode_dev.resolve_project(file_path)
    with pytest.raises(zencode_dev.DevError, match="raiz do sistema"):
        zencode_dev.resolve_project("/")
    ws = tmp_path / "ws"
    ws.mkdir()
    monkeypatch.setenv("ZENCODE_WORKSPACE_DIR", str(ws))
    assert zencode_dev.resolve_project("") == ws.resolve()


def test_time_machine_create_restore_delete_and_zip_slip(dev_env: dict[str, Path]) -> None:
    project, dev = dev_env["project"], dev_env["dev"]
    (project / "a.txt").write_text("versao 1", encoding="utf-8")
    (project / "sub").mkdir()
    (project / "sub" / "b.txt").write_text("b original", encoding="utf-8")
    if not (project / "link.txt").exists():
        os.symlink(project / "a.txt", project / "link.txt")

    checkpoint, checkpoints = zencode_dev.create_checkpoint(project, "Antes da mudança", base_dir=dev)
    assert re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{8}", checkpoint["id"])
    assert checkpoint["label"] == "Antes da mudança"
    assert checkpoint["kind"] == "snapshot"
    assert checkpoint["fileCount"] == 7
    assert "a.txt" in checkpoint["changedFiles"] and "sub/b.txt" in checkpoint["changedFiles"]
    assert "link.txt" not in checkpoint["changedFiles"]
    assert ".git/config" not in checkpoint["changedFiles"]
    assert len(checkpoints) == 1
    zip_path = dev / "dev" / "timemachine" / checkpoint["ref"]
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
        assert {"a.txt", "sub/b.txt", "package.json"} <= names
        assert "link.txt" not in names and ".git/config" not in names

    (project / "a.txt").write_text("versao 2", encoding="utf-8")
    (project / "sub" / "b.txt").unlink()
    restored_cp, items, restored = zencode_dev.restore_checkpoint(project, checkpoint["id"], base_dir=dev)
    assert restored == checkpoint["fileCount"]
    assert restored_cp["restoredAt"]
    assert items[0]["restoredAt"] == restored_cp["restoredAt"]
    assert (project / "a.txt").read_text(encoding="utf-8") == "versao 1"
    assert (project / "sub" / "b.txt").read_text(encoding="utf-8") == "b original"

    # Restauração não pode escrever fora do projeto.
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("ok.txt", "ok")
        archive.writestr("../fora.txt", "vazou")
    with pytest.raises(zencode_dev.DevError, match="inseguro"):
        zencode_dev.restore_checkpoint(project, checkpoint["id"], base_dir=dev)
    assert not (project.parent / "fora.txt").exists()

    assert zencode_dev.remove_checkpoint(project, checkpoint["id"], base_dir=dev) == []
    assert not zip_path.exists()
    with pytest.raises(zencode_dev.DevError, match="não encontrado"):
        zencode_dev.remove_checkpoint(project, checkpoint["id"], base_dir=dev)
    with pytest.raises(zencode_dev.DevError, match="não encontrado"):
        zencode_dev.restore_checkpoint(project, checkpoint["id"], base_dir=dev)
    with pytest.raises(zencode_dev.DevError, match="inválido|Checkpoint inválido"):
        zencode_dev.restore_checkpoint(project, "../x", base_dir=dev)

    many = [{"id": f"id-{i}"} for i in range(zencode_dev.MAX_CHECKPOINTS + 5)]
    saved = zencode_dev.save_checkpoints(project, many, base_dir=dev)
    assert len(saved) == zencode_dev.MAX_CHECKPOINTS


def test_terminal_error_analyzer_and_autofix_prompt() -> None:
    ts = zencode_dev.analyze_terminal_error(
        "src/app.ts(12,4): error TS2322: Type 'string' is not assignable to type 'number'."
    )
    assert ts["category"] == "typescript" and ts["code"] == "TS2322"
    assert (ts["file"], ts["line"], ts["column"]) == ("src/app.ts", 12, 4)
    assert "TS2322" in ts["summary"] and ts["confidence"] == "high"
    assert ts["excerpt"] and ts["detectedAt"] and len(ts["id"]) == 32
    prompt = zencode_dev.build_autofix_prompt(ts, "bunx tsc --noEmit", 2)
    assert f"[{zencode_dev.zencode_common.brand_name()} Autofix" in prompt
    assert "Comando executado: `bunx tsc --noEmit` (exit code 2)" in prompt
    assert "Categoria: typescript" in prompt
    assert "Local: src/app.ts:12:4" in prompt
    assert "```" in prompt and "aplique a correção mínima" in prompt

    dep = zencode_dev.analyze_terminal_error("error: Cannot find module 'react'")
    assert dep["category"] == "dependency" and dep["suggestedCommand"] == "bun add react"
    local = zencode_dev.analyze_terminal_error("Cannot find module './utils'")
    assert local["category"] == "dependency" and "suggestedCommand" not in local
    pymod = zencode_dev.analyze_terminal_error("\x1b[31mModuleNotFoundError: No module named 'requests'\x1b[0m")
    assert pymod["category"] == "dependency" and pymod["suggestedCommand"] == "pip install requests"
    pytrace = zencode_dev.analyze_terminal_error(
        'Traceback (most recent call last):\n  File "/app/main.py", line 7, in <module>\n    x()\nValueError: bad value'
    )
    assert pytrace["category"] == "python" and pytrace["file"] == "/app/main.py" and pytrace["line"] == 7
    port = zencode_dev.analyze_terminal_error("Error: listen EADDRINUSE: address already in use :::3000")
    assert port["category"] == "port" and "3000" in port["summary"]
    rust = zencode_dev.analyze_terminal_error(
        "error[E0308]: mismatched types\n --> src/main.rs:10:5\n  |\n"
    )
    assert rust["category"] == "rust" and rust["code"] == "E0308"
    assert (rust["file"], rust["line"], rust["column"]) == ("src/main.rs", 10, 5)
    js = zencode_dev.analyze_terminal_error("TypeError: cannot read x\n    at foo (/app/index.js:4:9)")
    assert js["category"] == "javascript" and js["file"] == "/app/index.js" and js["line"] == 4
    test_fail = zencode_dev.analyze_terminal_error("Test failed: expected 1 to be 2")
    assert test_fail["category"] == "test" and test_fail["confidence"] == "low"
    unknown = zencode_dev.analyze_terminal_error("Algo failed aqui")
    assert unknown["category"] == "unknown" and unknown["confidence"] == "low"
    assert zencode_dev.analyze_terminal_error("") is None
    assert zencode_dev.analyze_terminal_error("tudo certo por aqui") is None


def test_bug_recorder_save_report_remove(dev_env: dict[str, Path]) -> None:
    project, dev = dev_env["project"], dev_env["dev"]
    with pytest.raises(zencode_dev.DevError, match="título"):
        zencode_dev.save_bug(project, "  ", base_dir=dev)
    recording, bugs = zencode_dev.save_bug(
        project, "Falha ao salvar", notes="Acontece no modal", url="http://127.0.0.1:41989/session/ses_1",
        steps=["cliquei em salvar", {"action": "abri modal", "target": "#btn", "detail": "abriu vazio"}],
        logs="info ok\nError: boom\nException: explodiu",
        screenshots=[{"label": "Tela 1", "dataUrl": "data:image/png;base64,AAAA"}],
        base_dir=dev,
    )
    assert len(recording["id"]) == 12
    assert recording["title"] == "Falha ao salvar" and recording["notes"] == "Acontece no modal"
    assert recording["directory"] == str(project.resolve())
    assert len(recording["steps"]) == 2
    assert recording["steps"][0]["action"] == "cliquei em salvar"
    assert recording["steps"][1]["target"] == "#btn"
    assert [entry["level"] for entry in recording["logs"]] == ["log", "error", "error"]
    assert recording["screenshots"] == [{"at": recording["startedAt"], "label": "Tela 1", "dataUrl": ""}]
    assert len(bugs) == 1
    assert zencode_dev.list_bug_recordings(project, dev) == bugs

    prompt = zencode_dev.build_bug_report_prompt(recording)
    assert f"[{zencode_dev.zencode_common.brand_name()} Gravador de Bugs" in prompt and "Título: Falha ao salvar" in prompt
    assert "URL: http://127.0.0.1:41989/session/ses_1" in prompt
    assert "## Passos reproduzidos" in prompt and "1. [" in prompt and "#btn" in prompt
    assert "## Logs relevantes" in prompt and "[ERROR]" in prompt and "Error: boom" in prompt
    assert "Evidências visuais (1 captura" in prompt and "Print 1: Tela 1" in prompt

    second, bugs2 = zencode_dev.save_bug(project, "Outro bug", base_dir=dev)
    assert len(bugs2) == 2 and bugs2[0]["id"] == second["id"]
    remaining = zencode_dev.remove_bug_recording(project, second["id"], dev)
    assert [b["id"] for b in remaining] == [recording["id"]]
    with pytest.raises(zencode_dev.DevError, match="não encontrado"):
        zencode_dev.remove_bug_recording(project, second["id"], dev)


def test_overnight_queue_lifecycle_and_report(dev_env: dict[str, Path]) -> None:
    project, dev = dev_env["project"], dev_env["dev"]
    empty = zencode_dev.load_overnight_queue(project, dev)
    assert empty["directory"] == str(project.resolve())
    assert empty["tasks"] == [] and empty["running"] is False
    assert "Relatório do Modo Madrugada" in zencode_dev.format_overnight_report(empty)
    with pytest.raises(zencode_dev.DevError, match="título"):
        zencode_dev.add_overnight_task(project, "", "prompt", base_dir=dev)
    with pytest.raises(zencode_dev.DevError, match="prompt"):
        zencode_dev.add_overnight_task(project, "Tarefa", " ", base_dir=dev)

    task, queue = zencode_dev.add_overnight_task(
        project, "Corrigir login", "Investigar fluxo de login e criar teste.", test_command="bun test auth", base_dir=dev
    )
    assert re.fullmatch(r"task_\d{14}_[0-9a-f]{6}", task["id"])
    assert task["status"] == "queued" and task["testCommand"] == "bun test auth"
    assert [t["id"] for t in queue["tasks"]] == [task["id"]]
    assert zencode_dev.overnight_file(project, dev).is_file()

    with pytest.raises(zencode_dev.DevError, match="Status inválido"):
        zencode_dev.update_overnight_task(project, task["id"], {"status": "dormindo"}, base_dir=dev)
    with pytest.raises(zencode_dev.DevError, match="não encontrada"):
        zencode_dev.update_overnight_task(project, "task_ausente", {"status": "running"}, base_dir=dev)

    running, q2 = zencode_dev.update_overnight_task(project, task["id"], {"status": "running"}, base_dir=dev)
    assert running["status"] == "running" and running.get("startedAt")
    assert q2["running"] is True
    ready, q3 = zencode_dev.update_overnight_task(project, task["id"], {
        "status": "ready", "summary": "Corrigido com teste", "testPassed": True,
        "branch": "fix/login", "testOutput": "3 pass", "diffStat": "2 files changed",
    }, base_dir=dev)
    assert ready["status"] == "ready" and ready.get("finishedAt")
    assert ready["testPassed"] is True and ready["branch"] == "fix/login"
    assert q3["running"] is False
    report = zencode_dev.format_overnight_report(q3)
    assert "[READY] Corrigir login" in report and "Branch/versão: `fix/login`" in report
    assert "PASSOU" in report and "1 prontas/aprovadas" in report

    rejected, q4 = zencode_dev.update_overnight_task(project, task["id"], {"status": "rejected"}, base_dir=dev)
    assert rejected["status"] == "rejected" and q4["running"] is False
    with pytest.raises(zencode_dev.DevError, match="não encontrada"):
        zencode_dev.remove_overnight_task(project, "task_ausente", dev)
    assert zencode_dev.remove_overnight_task(project, task["id"], dev)["tasks"] == []
    with pytest.raises(zencode_dev.DevError, match="não encontrada"):
        zencode_dev.remove_overnight_task(project, task["id"], dev)

    second, _ = zencode_dev.add_overnight_task(project, "Tarefa 2", "Prompt 2", base_dir=dev)
    assert zencode_dev.clear_overnight(project, dev)["tasks"] == []
    assert zencode_dev.load_overnight_queue(project, dev)["tasks"] == []

    full_queue = {
        "directory": str(project.resolve()), "running": False, "updatedAt": zencode_dev.now_iso(),
        "tasks": [{"id": f"task_{i:014d}_abcdef", "title": f"T{i}", "prompt": "p", "status": "queued"} for i in range(zencode_dev.MAX_OVERNIGHT_TASKS)],
    }
    zencode_dev.save_overnight_queue(full_queue, dev)
    with pytest.raises(zencode_dev.DevError, match="fila já tem"):
        zencode_dev.add_overnight_task(project, "Excedente", "Prompt", base_dir=dev)
    with pytest.raises(zencode_dev.DevError, match="inválida"):
        zencode_dev.save_overnight_queue({}, dev)


def test_project_state_aggregates_everything(dev_env: dict[str, Path]) -> None:
    project, dev = dev_env["project"], dev_env["dev"]
    dna = zencode_dev.save_dna_updates(project, {"name": "Agregado", "notes": "nota"}, dev)
    checkpoint, _ = zencode_dev.create_checkpoint(project, "marco", base_dir=dev)
    bug, _ = zencode_dev.save_bug(project, "Bug A", base_dir=dev)
    task, _ = zencode_dev.add_overnight_task(project, "Tarefa A", "Prompt A", base_dir=dev)
    state = zencode_dev.project_state(project, dev)
    assert state["ok"] is True
    assert state["directory"] == str(project.resolve())
    assert state["hash"] == zencode_dev.project_hash(project)
    assert state["dna"]["name"] == dna["name"]
    assert "Agregado" in state["context"]
    assert [c["id"] for c in state["checkpoints"]] == [checkpoint["id"]]
    assert [b["id"] for b in state["bugs"]] == [bug["id"]]
    assert [t["id"] for t in state["overnight"]["tasks"]] == [task["id"]]
    assert "Tarefa A" in state["report"]
    assert state["hash"] == zencode_dev.project_hash(project)
