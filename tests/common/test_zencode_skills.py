from __future__ import annotations

import json
from pathlib import Path
import stat
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import zencode_skills


def _write_catalog(folder: Path, entries: list[dict]) -> None:
    (folder / "catalog.json").write_text(json.dumps({"entries": entries}), encoding="utf-8")


def _write_zip(path: Path, files: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            archive.writestr(name, text)


@pytest.fixture()
def sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    market = tmp_path / "market"
    market.mkdir()
    target = tmp_path / "config" / "skills"
    agents = tmp_path / "agents-skills"
    opencode = tmp_path / "opencode-skills"
    monkeypatch.setattr(zencode_skills, "skills_dir", lambda: target)
    monkeypatch.setattr(zencode_skills, "search_dirs", lambda: [target, agents, opencode])
    monkeypatch.setattr(zencode_skills, "marketplace_dir", lambda: market)
    monkeypatch.setattr(zencode_skills, "_CATALOG_CACHE", None)
    _write_catalog(market, [
        {"kind": "skill", "name": "alpha", "description": "Skill alpha", "repo": "acme/skills", "category": "Testes"},
        {"kind": "skill", "name": "beta", "description": "Skill beta", "repo": "acme/skills", "category": "Docs"},
        {"kind": "agent", "name": "ignored", "description": "não é skill"},
        {"kind": "skill", "name": "../ruim", "description": "inválida"},
        {"kind": "skill", "name": "alpha", "description": "duplicada"},
    ])
    _write_zip(market / "skills.zip", {
        "alpha/SKILL.md": "---\nname: alpha\ndescription: Skill alpha\n---\n# Alpha\n",
        "alpha/scripts/run.sh": "#!/bin/sh\necho ok\n",
        "beta/SKILL.md": "---\nname: beta\ndescription: Skill beta\n---\n# Beta\n",
    })
    return {"market": market, "target": target, "agents": agents, "opencode": opencode}


def test_state_lists_catalog_skills_and_ignores_invalid(sandbox: dict[str, Path]) -> None:
    state = zencode_skills.state()
    assert state["ok"] is True
    assert state["zipAvailable"] is True
    assert state["error"] == ""
    names = [s["name"] for s in state["skills"]]
    assert names == ["alpha", "beta"]
    assert state["total"] == 2
    assert state["installedCount"] == 0
    assert state["targetDir"] == str(sandbox["target"])
    alpha = state["skills"][0]
    assert alpha["bundled"] is True and alpha["installed"] is False
    assert alpha["category"] == "Testes" and alpha["repo"] == "acme/skills"


def test_state_without_catalog_reports_missing(sandbox: dict[str, Path]) -> None:
    (sandbox["market"] / "catalog.json").unlink()
    (sandbox["market"] / "skills.zip").unlink()
    state = zencode_skills.state()
    assert state["skills"] == [] and state["total"] == 0
    assert state["zipAvailable"] is False
    assert "não encontrado" in state["error"]


def test_install_detail_rename_and_uninstall(sandbox: dict[str, Path]) -> None:
    result = zencode_skills.install("alpha")
    assert result["ok"] is True and result["name"] == "alpha"
    assert result["files"] == 2
    dest = sandbox["target"] / "alpha"
    assert dest.is_dir()
    assert "description: Skill alpha" in (dest / "SKILL.md").read_text(encoding="utf-8")
    assert (dest / "scripts" / "run.sh").read_text(encoding="utf-8").startswith("#!/bin/sh")

    state = zencode_skills.state()
    assert state["installedCount"] == 1
    alpha = next(s for s in state["skills"] if s["name"] == "alpha")
    assert alpha["installed"] is True
    assert alpha["installedPath"] == str(dest)

    detail = zencode_skills.detail("alpha")
    assert detail["ok"] is True and "# Alpha" in detail["text"]
    assert detail["path"] == str(dest)

    # Reinstalar troca o conteúdo sem deixar backups ou temporários.
    (dest / "SKILL.md").write_text("antigo", encoding="utf-8")
    (dest / "extra.txt").write_text("sobra", encoding="utf-8")
    again = zencode_skills.install("alpha")
    assert again["files"] == 2
    assert "Skill alpha" in (dest / "SKILL.md").read_text(encoding="utf-8")
    assert not (dest / "extra.txt").exists()
    assert [p.name for p in sandbox["target"].iterdir() if p.name.startswith(".")] == []

    removed = zencode_skills.uninstall("alpha")
    assert removed["ok"] is True
    assert removed["removed"] == [str(dest)]
    assert not dest.exists()
    assert zencode_skills.state()["installedCount"] == 0
    with pytest.raises(zencode_skills.SkillError):
        zencode_skills.uninstall("alpha")


def test_local_installed_skill_is_listed_and_removable(sandbox: dict[str, Path]) -> None:
    local_one = sandbox["agents"] / "localone"
    local_one.mkdir(parents=True)
    (local_one / "SKILL.md").write_text(
        "---\nname: localone\ndescription: Feita à mão\n---\nCorpo\n", encoding="utf-8"
    )
    state = zencode_skills.state()
    local = next(s for s in state["skills"] if s["name"] == "localone")
    assert local["installed"] is True and local["bundled"] is False
    assert local["repo"] == "local" and local["category"] == "Local"
    assert local["description"] == "Feita à mão"
    assert state["installedCount"] == 1
    assert zencode_skills.uninstall("localone")["removed"] == [str(local_one)]
    assert not local_one.exists()


def test_install_rejects_path_tricks_symlinks_and_bad_names(sandbox: dict[str, Path]) -> None:
    for bad in ("../fora", "a/b", "", ".oculta", "com espaço", "x" * 98):
        with pytest.raises(zencode_skills.SkillError):
            zencode_skills.install(bad)
        with pytest.raises(zencode_skills.SkillError):
            zencode_skills.uninstall(bad)

    _write_zip(sandbox["market"] / "skills.zip", {
        "evil/SKILL.md": "ok",
        "evil/../../fora.txt": "vazou",
    })
    with pytest.raises(zencode_skills.SkillError, match="Zip slip"):
        zencode_skills.install("evil")
    assert not (sandbox["target"] / "evil").exists()
    assert not (sandbox["market"].parent / "fora.txt").exists()

    _write_zip(sandbox["market"] / "skills.zip", {"other/SKILL.md": "ok"})
    with pytest.raises(zencode_skills.SkillError, match="não encontrada"):
        zencode_skills.install("alpha")

    _write_zip(sandbox["market"] / "skills.zip", {"noskill/readme.txt": "sem skill"})
    with pytest.raises(zencode_skills.SkillError, match="não encontrada"):
        zencode_skills.install("noskill")

    link_market = sandbox["market"] / "skills.zip"
    with zipfile.ZipFile(link_market, "w") as archive:
        info = zipfile.ZipInfo("linked/SKILL.md")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, "/etc/passwd")
    with pytest.raises(zencode_skills.SkillError, match="Links simbólicos"):
        zencode_skills.install("linked")

    link_market.write_bytes(b"nao e zip")
    with pytest.raises(zencode_skills.SkillError, match="inválido"):
        zencode_skills.install("alpha")

    link_market.unlink()
    with pytest.raises(zencode_skills.SkillError, match="skills.zip"):
        zencode_skills.install("alpha")


def test_bundled_marketplace_assets_are_consistent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    target = tmp_path / "skills"
    monkeypatch.setattr(zencode_skills, "skills_dir", lambda: target)
    monkeypatch.setattr(zencode_skills, "search_dirs", lambda: [target])
    monkeypatch.setattr(zencode_skills, "_CATALOG_CACHE", None)
    state = zencode_skills.state()
    assert state["ok"] is True
    assert state["zipAvailable"] is True
    assert state["error"] == ""
    assert state["total"] > 300
    assert state["installedCount"] == 0
    catalog_names = {s["name"] for s in state["skills"]}
    with zipfile.ZipFile(zencode_skills.skills_zip_path()) as archive:
        members = set(archive.namelist())
    assert any(f"{name}/SKILL.md" in members for name in catalog_names)
