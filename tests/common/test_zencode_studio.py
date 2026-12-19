from __future__ import annotations

import io
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import zencode_common
import zencode_files
import zencode_studio


@pytest.fixture()
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(zencode_common, "ZENCODE_DIR", tmp_path / "ZenCode")
    monkeypatch.delenv("ZENCODE_WORKSPACE_DIR", raising=False)
    return tmp_path / "ZenCode" / "workspace"


def test_safe_name_and_format_aliases() -> None:
    assert zencode_studio.safe_name("Meu Relatório 2026", "doc", ".docx") == "meu-relatorio-2026.docx"
    assert zencode_studio.safe_name("../../Perigoso Nome.docx", "doc", ".docx") == "perigoso-nome.docx"
    assert zencode_studio.safe_name("...", "fallback", "pdf") == "fallback.pdf"
    assert zencode_studio.safe_name("a" * 200, "doc", ".txt") == "a" * 80 + ".txt"
    assert zencode_studio._format_info("word")[0] == "docx"
    assert zencode_studio._format_info("EXCEL")[0] == "xlsx"
    assert zencode_studio._format_info("presentation")[0] == "pptx"
    assert zencode_studio._format_info("md")[0] == "txt"
    with pytest.raises(ValueError, match="Formato inválido"):
        zencode_studio._format_info("exe")


@pytest.mark.parametrize(
    ("fmt", "content", "ext"),
    [
        ("docx", "# Título\n\n- item um\n- item dois", ".docx"),
        ("pdf", "# Título\n\nTexto com acentuação çãé", ".pdf"),
        ("html", "# Título\n\nTexto **forte**", ".html"),
        ("pptx", "# Slide 1\nSub\n- a\n---\n# Slide 2\n- b", ".pptx"),
        ("slides", "# Slide 1\n- a\n---\n# Slide 2\n- b", ".html"),
        ("xlsx", "Nome;Qtd\nCaneta;2\nCaderno;3", ".xlsx"),
        ("txt", "conteúdo puro çãé", ".txt"),
        ("word", "# Alias Word", ".docx"),
    ],
)
def test_export_each_format_saves_to_workspace(workspace: Path, fmt: str, content: str, ext: str) -> None:
    res = zencode_studio.export_document(fmt, "Meu Relatório", content, theme="light")
    assert res["ok"] is True
    assert res["format"] == ({"word": "docx"}.get(fmt, fmt))
    assert res["name"].endswith(ext)
    assert res["bytes"] > 0
    assert res["file"]["name"] == res["name"]
    target = workspace / res["name"]
    assert target.is_file() and target.stat().st_size == res["bytes"]
    assert any(f["name"] == res["name"] for f in res["files"])
    assert res["file"]["modified"] > 0


def test_export_alias_filename_and_errors(workspace: Path) -> None:
    res = zencode_studio.export_document("docx", "Ignorado", "Oi", filename="../../Foto do Projeto.docx")
    assert res["name"] == "foto-do-projeto.docx"
    assert (workspace / "foto-do-projeto.docx").is_file()
    xlsx = zencode_studio.export_document("xlsx", "Planilha", "", rows=[["A", "B"], ["1", 2]], sheet="Resumo")
    assert xlsx["format"] == "xlsx" and xlsx["name"] == "planilha.xlsx"
    with pytest.raises(ValueError, match="Formato inválido"):
        zencode_studio.export_document("zip", "X", "y")
    with pytest.raises(ValueError, match="Conteúdo muito longo"):
        zencode_studio.export_document("txt", "X", "a" * (zencode_studio.zencode_office.MAX_CONTENT_CHARS + 1))


def test_extract_docx_html_txt_and_pdf_error(workspace: Path) -> None:
    docx = zencode_studio.export_document("docx", "Documento", "# Olá\n\n- item extraído")
    extracted = zencode_studio.extract_document(docx["name"])
    assert extracted["ok"] is True and extracted["truncated"] is False
    assert "Olá" in extracted["text"] and "item extraído" in extracted["text"]
    assert extracted["chars"] == len(extracted["text"])

    html = "<html><head><style>p{color:red}</style><script>alert(1)</script></head><body><h1>Oi &amp; Tudo</h1><p>Texto</p></body></html>"
    raw = html.encode("utf-8")
    zencode_files.save_stream(io.BytesIO(raw), "pagina.html", len(raw))
    page = zencode_studio.extract_document("pagina.html")
    assert page["text"] == "Oi & Tudo Texto"
    assert "alert" not in page["text"] and "color:red" not in page["text"]

    raw = "linha çãé\r\nsegunda".encode("utf-8")
    zencode_files.save_stream(io.BytesIO(raw), "nota.txt", len(raw))
    note = zencode_studio.extract_document("nota.txt")
    assert note["text"] == "linha çãé\nsegunda"

    pdf = zencode_studio.export_document("pdf", "PDF", "texto")
    with pytest.raises(ValueError, match="PDF não é suportada"):
        zencode_studio.extract_document(pdf["name"])


def test_extract_limits_and_errors(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    big_text = ("x" * 41000).encode("utf-8")
    zencode_files.save_stream(io.BytesIO(big_text), "grande.txt", len(big_text))
    res = zencode_studio.extract_document("grande.txt")
    assert res["chars"] == 41000 and res["truncated"] is True
    assert len(res["text"]) == 40000

    with pytest.raises(FileNotFoundError):
        zencode_studio.extract_document("nao-existe.txt")
    with pytest.raises(ValueError):
        zencode_studio.extract_document("../fora.txt")
    with pytest.raises(ValueError):
        zencode_studio.extract_document("")

    monkeypatch.setattr(zencode_files, "MAX_DOWNLOAD_BYTES", 3)
    with pytest.raises(ValueError, match="grande demais"):
        zencode_studio.extract_document("grande.txt")


def test_studio_state_lists_formats_and_files(workspace: Path) -> None:
    zencode_studio.export_document("txt", "Nota", "olá")
    state = zencode_studio.state()
    assert state["ok"] is True
    assert state["dir"] == str(workspace.resolve())
    ids = [f["id"] for f in state["formats"]]
    assert ids == ["docx", "pdf", "html", "pptx", "slides", "xlsx", "txt"]
    assert all(f["label"] and f["ext"].startswith(".") for f in state["formats"])
    assert [f["name"] for f in state["files"]] == ["nota.txt"]
    assert state["max_upload_bytes"] == zencode_files.MAX_UPLOAD_BYTES
