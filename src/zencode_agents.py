"""Create, list, edit and remove Markdown agents stored in OpenCode's configuration directory."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile
import threading
import unicodedata
from typing import Any

import zencode_platform

MAX_PROMPT_BYTES = 512 * 1024
MAX_NAME_CHARS = 80
_MODES = frozenset({"primary", "subagent", "all"})
_LOCK = threading.RLock()


def agents_dir() -> Path:
    return zencode_platform.opencode_config_dir() / "agents"


def slugify(name: str) -> str:
    raw = str(name or "").strip()
    if raw.lower().endswith(".md"):
        raw = raw[:-3].strip()
    normalized = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    slug = slug[:64].strip("-")
    return slug


def _split_frontmatter_raw(text: str) -> tuple[str | None, str]:
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return None, text
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return "".join(lines[1:index]), "".join(lines[index + 1:])
    return None, text


def _split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    raw, body = _split_frontmatter_raw(text)
    return (_parse_frontmatter(raw) if raw is not None else {}), body


def _parse_frontmatter(raw: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, raw_value = stripped.split(":", 1)
        key = key.strip()
        value = raw_value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            if value[0] == '"':
                try:
                    value = str(json.loads(value))
                except ValueError:
                    value = value[1:-1]
            else:
                value = value[1:-1].replace("''", "'")
        data[key] = value
    return data


def _yaml_single_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _derive_description(prompt: str) -> str:
    for raw_line in prompt.splitlines():
        line = " ".join(raw_line.strip().lstrip("#").split())
        if line:
            return line[:160].rstrip()
    return "Agente personalizado criado no ZenCode."


def _agent_meta(path: Path, text: str) -> dict[str, Any]:
    frontmatter, _body = _split_frontmatter(text)
    return {
        "name": frontmatter.get("name") or path.stem,
        "id": path.stem,
        "description": frontmatter.get("description") or "",
        "mode": frontmatter.get("mode") or "all",
        "file": path.name,
    }


def _normalize_name(name: str) -> tuple[str, str]:
    raw_name = str(name or "").strip()
    if not raw_name:
        raise ValueError("Informe o nome do agente.")
    if len(raw_name) > MAX_NAME_CHARS:
        raise ValueError("Nome de agente muito longo.")
    if "/" in raw_name or "\\" in raw_name or ".." in raw_name or raw_name.startswith("."):
        raise ValueError("Nome de agente inválido. Não use caminhos, pontos ou barras.")
    slug = slugify(raw_name)
    if not slug:
        raise ValueError("Nome de agente inválido. Use letras, números, hífen ou sublinhado.")
    return raw_name, slug


def _normalize_prompt(prompt: Any) -> str:
    if not isinstance(prompt, str):
        raise ValueError("Informe o prompt.md do agente.")
    body = prompt.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not body:
        raise ValueError("Informe o prompt.md do agente.")
    if len(body.encode("utf-8")) > MAX_PROMPT_BYTES:
        raise ValueError("Prompt do agente muito grande (limite de 512 KB).")
    return body


def _normalize_mode(mode: Any) -> str:
    clean_mode = str(mode or "primary").strip().lower()
    if clean_mode not in _MODES:
        raise ValueError("Modo inválido. Use primary, subagent ou all.")
    return clean_mode


def _normalize_description(description: Any, body: str) -> str:
    desc = " ".join(str(description or "").split())[:200]
    return desc or _derive_description(body)


def _atomic_write_agent(directory: Path, target: Path, slug: str, content: str) -> None:
    temp_name = ""
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=directory, prefix=f".{slug}.", suffix=".tmp", delete=False
        ) as handle:
            temp_name = handle.name
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, target)
    except OSError as exc:
        if temp_name:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
        raise ValueError(f"Não foi possível salvar o agente: {exc}") from exc


def list_agents() -> list[dict[str, Any]]:
    directory = agents_dir()
    try:
        entries = sorted(directory.glob("*.md"), key=lambda item: item.name.casefold())
    except OSError:
        return []
    agents: list[dict[str, Any]] = []
    for path in entries:
        try:
            if path.is_symlink() or not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        agents.append(_agent_meta(path, text))
    return agents


def _resolve_agent(agent_id: str) -> tuple[Path, dict[str, Any]]:
    raw_id = str(agent_id or "").strip()
    if raw_id.lower().endswith(".md"):
        raw_id = raw_id[:-3].strip()
    if (
        not raw_id
        or len(raw_id) > 200
        or "/" in raw_id
        or "\\" in raw_id
        or "\x00" in raw_id
        or raw_id in (".", "..")
        or raw_id.startswith(".")
    ):
        raise ValueError("Identificador de agente inválido.")
    directory = agents_dir()
    for item in list_agents():
        if item["id"] != raw_id:
            continue
        target = directory / item["file"]
        if target.name != item["file"] or target.is_symlink() or not target.is_file():
            raise ValueError("Arquivo de agente inválido.")
        return target, item
    raise FileNotFoundError("Agente não encontrado.")


def get_agent(agent_id: str) -> dict[str, Any]:
    with _LOCK:
        target, _meta = _resolve_agent(agent_id)
        try:
            text = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("O arquivo do agente não está em UTF-8 válido.") from exc
        except OSError as exc:
            raise FileNotFoundError("Agente não encontrado.") from exc
        meta = _agent_meta(target, text)
        _raw, body = _split_frontmatter_raw(text)
        return {**meta, "prompt": body.strip()}


def _render_frontmatter(raw: str | None, updates: dict[str, str]) -> str:
    pending = dict(updates)
    out: list[str] = []
    for line in (raw or "").splitlines():
        if line and not line[0].isspace() and not line.lstrip().startswith("#") and ":" in line:
            key = line.split(":", 1)[0].strip()
            if key in pending:
                value = pending.pop(key)
                out.append(f"{key}: {value if key == 'mode' else _yaml_single_quote(value)}")
                continue
        out.append(line)
    for key, value in pending.items():
        out.append(f"{key}: {value if key == 'mode' else _yaml_single_quote(value)}")
    return "\n".join(out)


def create_agent(name: str, prompt: str, *, mode: str = "primary", description: str = "") -> dict[str, Any]:
    _raw_name, slug = _normalize_name(name)
    body = _normalize_prompt(prompt)
    clean_mode = _normalize_mode(mode)
    desc = _normalize_description(description, body)

    directory = agents_dir()
    with _LOCK:
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ValueError(f"Não foi possível preparar a pasta de agentes: {exc}") from exc
        target = directory / f"{slug}.md"
        existing_names = {str(item.get("name") or item.get("id") or "").casefold() for item in list_agents()}
        if os.path.lexists(target) or slug.casefold() in existing_names:
            raise FileExistsError("Já existe um agente com este nome.")
        frontmatter = _render_frontmatter(None, {"description": desc, "mode": clean_mode})
        content = f"---\n{frontmatter}\n---\n\n{body}\n"
        _atomic_write_agent(directory, target, slug, content)
    return {
        "name": slug,
        "id": slug,
        "description": desc,
        "mode": clean_mode,
        "file": target.name,
    }


def update_agent(
    agent_id: str,
    prompt: Any,
    *,
    mode: Any = None,
    description: Any = None,
) -> dict[str, Any]:
    body = _normalize_prompt(prompt)
    directory = agents_dir()
    with _LOCK:
        target, meta = _resolve_agent(agent_id)
        try:
            text = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("O arquivo do agente não está em UTF-8 válido.") from exc
        except OSError as exc:
            raise FileNotFoundError("Agente não encontrado.") from exc
        raw_fm, _old_body = _split_frontmatter_raw(text)
        clean_mode = meta["mode"] if mode is None else _normalize_mode(mode)
        if not str(clean_mode).strip():
            clean_mode = "all"
        if description is None:
            desc = meta["description"] or _derive_description(body)
        else:
            desc = _normalize_description(description, body)
        updates = {"description": desc}
        if mode is not None or _parse_frontmatter(raw_fm or "").get("mode"):
            updates["mode"] = clean_mode
        frontmatter = _render_frontmatter(raw_fm, updates)
        content = f"---\n{frontmatter}\n---\n\n{body}\n"
        _atomic_write_agent(directory, target, meta["id"], content)
    return {
        "name": meta["name"],
        "id": meta["id"],
        "description": desc,
        "mode": clean_mode,
        "file": target.name,
    }


def delete_agent(agent_id: str) -> dict[str, Any]:
    with _LOCK:
        target, meta = _resolve_agent(agent_id)
        try:
            target.unlink()
        except FileNotFoundError as exc:
            raise FileNotFoundError("Agente não encontrado.") from exc
        except OSError as exc:
            raise ValueError(f"Não foi possível excluir o agente: {exc}") from exc
    return {"id": meta["id"], "name": meta["name"], "file": meta["file"]}
