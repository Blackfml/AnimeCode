"""Code Studio backend: create office files in the workspace and extract uploaded documents."""
from __future__ import annotations

import html
import io
import re
import unicodedata
from typing import Any

import zencode_files
import zencode_office

FORMATS: dict[str, dict[str, str]] = {
    "docx": {"label": "Word (.docx)", "ext": ".docx", "fallback": "documento"},
    "pdf": {"label": "PDF (A4)", "ext": ".pdf", "fallback": "documento"},
    "html": {"label": "HTML imprimível", "ext": ".html", "fallback": "documento"},
    "pptx": {"label": "PowerPoint (.pptx)", "ext": ".pptx", "fallback": "apresentacao"},
    "slides": {"label": "Slides HTML", "ext": ".html", "fallback": "apresentacao"},
    "xlsx": {"label": "Excel (.xlsx)", "ext": ".xlsx", "fallback": "planilha"},
    "txt": {"label": "Texto (.txt)", "ext": ".txt", "fallback": "documento"},
}


def safe_name(name: str, fallback: str = "documento", ext: str = ".docx") -> str:
    raw = unicodedata.normalize("NFKC", str(name or "")).strip()
    raw = re.sub(r"[<>:\"/\\|?*\x00-\x1f\x7f]", "", raw)
    raw = re.sub(r"\s+", "-", raw).strip(".-")
    normalized = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii").lower()
    normalized = re.sub(r"[^a-z0-9._-]+", "-", normalized).strip("-.")
    safe_ext = ext if ext.startswith(".") else "." + ext
    base = normalized
    if base.endswith(safe_ext):
        base = base[: -len(safe_ext)]
    elif "." in base:
        stem, existing = base.rsplit(".", 1)
        if existing and len(existing) <= 6 and existing.isalnum():
            base = stem
    base = base[:80].strip(".-") or fallback
    return base + safe_ext


def _format_info(fmt: str) -> tuple[str, dict[str, str]]:
    key = str(fmt or "").strip().lower()
    aliases = {"word": "docx", "excel": "xlsx", "powerpoint": "pptx", "presentation": "pptx", "markdown": "txt", "md": "txt"}
    key = aliases.get(key, key)
    if key not in FORMATS:
        raise ValueError("Formato inválido. Use docx, pdf, html, pptx, slides, xlsx ou txt.")
    return key, FORMATS[key]


def export_document(
    fmt: str,
    title: str = "",
    content: str = "",
    *,
    filename: str = "",
    sheet: str = "Dados",
    theme: str = "dark",
    rows: Any = None,
    deck: Any = None,
) -> dict[str, Any]:
    key, info = _format_info(fmt)
    text = str(content if content is not None else "")
    clean_title = str(title or "").strip()[:300]
    if len(text) > zencode_office.MAX_CONTENT_CHARS:
        raise ValueError(f"Conteúdo muito longo (limite de {zencode_office.MAX_CONTENT_CHARS // 1000} mil caracteres).")
    if key == "docx":
        raw = zencode_office.build_docx(clean_title, text)
    elif key == "pdf":
        raw = zencode_office.build_pdf(clean_title, text)
    elif key == "html":
        raw = zencode_office.build_printable_html(clean_title, text).encode("utf-8")
    elif key == "txt":
        raw = (text if not clean_title else clean_title + "\n\n" + text).encode("utf-8")
    elif key == "xlsx":
        table = rows if isinstance(rows, list) and rows else zencode_office.parse_table_input(text)
        raw = zencode_office.build_xlsx(sheet or clean_title or "Dados", table)
    else:
        deck_value = deck if isinstance(deck, dict) else zencode_office.deck_from_text(clean_title, text, theme)
        if key == "pptx":
            raw = zencode_office.build_pptx(deck_value)
        else:
            raw = zencode_office.build_presentation_html(deck_value).encode("utf-8")
    target_name = safe_name(filename or clean_title, info["fallback"], info["ext"])
    if not filename and clean_title:
        target_name = safe_name(clean_title, info["fallback"], info["ext"])
    saved = zencode_files.save_stream(io.BytesIO(raw), target_name, len(raw))
    return {
        "ok": True,
        "format": key,
        "bytes": len(raw),
        "name": saved["name"],
        "path": saved.get("path", ""),
        "file": saved,
        "files": zencode_files.list_files(),
    }


def extract_document(name: str) -> dict[str, Any]:
    clean = str(name or "").strip()
    if not clean:
        raise ValueError("Informe o arquivo do workspace.")
    target, info = zencode_files.file_info(clean)
    if info["size"] > zencode_files.MAX_DOWNLOAD_BYTES:
        raise ValueError("Arquivo grande demais para leitura.")
    raw = target.read_bytes()
    lower = target.name.lower()
    if lower.endswith(".docx"):
        text = zencode_office.extract_docx_text(raw)
    elif lower.endswith((".html", ".htm")):
        decoded = raw.decode("utf-8", errors="replace")
        decoded = re.sub(r"<style[\s\S]*?</style>", "", decoded, flags=re.IGNORECASE)
        decoded = re.sub(r"<script[\s\S]*?</script>", "", decoded, flags=re.IGNORECASE)
        decoded = re.sub(r"<[^>]+>", " ", decoded)
        text = html.unescape(re.sub(r"\s+", " ", decoded)).strip()
    elif lower.endswith(".pdf"):
        raise ValueError("Extração de texto de PDF não é suportada neste aparelho.")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    truncated = len(text) > 40000
    return {
        "ok": True,
        "name": target.name,
        "text": text[:40000],
        "chars": len(text),
        "truncated": truncated,
    }


def state() -> dict[str, Any]:
    return {
        "ok": True,
        "dir": str(zencode_files.workspace_dir()),
        "formats": [{"id": k, **v} for k, v in FORMATS.items()],
        "files": zencode_files.list_files(),
        "max_upload_bytes": zencode_files.MAX_UPLOAD_BYTES,
    }
