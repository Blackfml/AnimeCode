from __future__ import annotations

import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import zencode_office


def _zip_names(raw: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        return archive.namelist()


def _assert_xml_entries(raw: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for name in archive.namelist():
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(archive.read(name))


def _assert_pdf_structure(raw: bytes) -> int:
    assert raw.startswith(b"%PDF-1.4\n")
    assert raw.endswith(b"%%EOF\n")
    xref_pos = raw.rindex(b"startxref\n") + len(b"startxref\n")
    xref_offset = int(raw[xref_pos : raw.index(b"\n", xref_pos)])
    assert raw[xref_offset : xref_offset + 4] == b"xref"
    table_end = raw.index(b"trailer", xref_offset)
    lines = raw[xref_offset:table_end].decode("ascii").splitlines()
    assert lines[0] == "xref"
    start_num, count = (int(x) for x in lines[1].split())
    assert start_num == 0 and count == len(lines) - 2
    offsets: dict[int, int] = {}
    for index, line in enumerate(lines[2:]):
        parts = line.split()
        assert len(parts) == 3 and parts[2] in ("f", "n")
        if parts[2] == "n":
            offsets[index] = int(parts[0])
            assert raw[offsets[index] : offsets[index] + 12].startswith(f"{index} 0 obj".encode())
    trailer = raw[table_end : raw.index(b"startxref", table_end)].decode("latin-1")
    assert "/Root 1 0 R" in trailer and f"/Size {count}" in trailer
    assert b"/Type /Catalog" in raw and b"/Type /Pages" in raw
    for num, offset in offsets.items():
        end = min([pos for pos in offsets.values() if pos > offset] + [xref_offset])
        body = raw[offset:end]
        header = re.search(rb"stream\r?\n", body)
        if header:
            length = re.search(rb"/Length (\d+)", body)
            assert length is not None, f"stream sem /Length no objeto {num}"
            size = int(length.group(1))
            data = body[header.end() : header.end() + size]
            assert len(data) == size
            assert body[header.end() + size :].lstrip().startswith(b"endstream")
    return len(re.findall(rb"/Type /Page\b", raw))


def test_docx_package_roundtrip_and_escaping() -> None:
    raw = zencode_office.build_docx("Título & <Teste>", "# Cabeçalho\n\n- item **negrito**\n- segundo\n\nTexto normal")
    assert _zip_names(raw)[:3] == ["[Content_Types].xml", "_rels/.rels", "word/document.xml"]
    _assert_xml_entries(raw)
    text = zencode_office.extract_docx_text(raw)
    lines = text.splitlines()
    assert lines[0] == "Título & <Teste>"
    assert "Cabeçalho" in lines
    assert "• item negrito" in text and "• segundo" in text
    assert "Texto normal" in text

    empty = zencode_office.build_docx("", "")
    assert zencode_office.extract_docx_text(empty).strip() == ""
    with pytest.raises(ValueError):
        zencode_office.extract_docx_text(b"nao e docx")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("word/other.xml", "<x/>")
    with pytest.raises(ValueError, match="word/document.xml"):
        zencode_office.extract_docx_text(buf.getvalue())


def test_deck_parsing_pptx_and_slides_html() -> None:
    content = "# Abertura\nSubtítulo\n- ponto 1\n- ponto 2\n---\n# Fechamento\n- obrigado"
    deck = zencode_office.deck_from_text("Meu Deck", content, "neon")
    assert deck["title"] == "Meu Deck" and deck["theme"] == "neon"
    assert len(deck["slides"]) == 2
    assert deck["slides"][0]["title"] == "Abertura"
    assert deck["slides"][0]["subtitle"] == "Subtítulo"
    assert deck["slides"][0]["bullets"] == ["ponto 1", "ponto 2"]
    assert deck["slides"][1]["bullets"] == ["obrigado"]

    raw = zencode_office.build_pptx(deck)
    names = _zip_names(raw)
    for required in (
        "[Content_Types].xml", "_rels/.rels", "ppt/presentation.xml",
        "ppt/slides/slide1.xml", "ppt/slides/slide2.xml",
        "ppt/slideMasters/slideMaster1.xml", "ppt/slideLayouts/slideLayout1.xml",
        "ppt/theme/theme1.xml",
    ):
        assert required in names
    _assert_xml_entries(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        slide = archive.read("ppt/slides/slide1.xml").decode("utf-8")
        assert "Abertura" in slide and "ponto 1" in slide
        theme = archive.read("ppt/theme/theme1.xml").decode("utf-8")
        assert "A78BFA" in theme.upper()
        presentation = archive.read("ppt/presentation.xml").decode("utf-8")
        assert presentation.count("<p:sldId ") == 2

    html = zencode_office.build_presentation_html(deck)
    assert html.startswith("<!doctype html>") and 'lang="pt-BR"' in html
    assert "Meu Deck" in html and "Abertura" in html and "obrigado" in html
    assert html.count('class="slide"') == 2
    assert "#A78BFA" in html or "#a78bfa" in html.lower()

    with pytest.raises(ValueError):
        zencode_office.build_pptx({"slides": "nao"})
    with pytest.raises(ValueError):
        zencode_office.build_presentation_html([])
    too_many = {"title": "X", "slides": [{"title": str(i)} for i in range(zencode_office.MAX_SLIDES + 1)]}
    with pytest.raises(ValueError, match="slides demais"):
        zencode_office.build_presentation_html(too_many)


def test_parse_table_input_variants_and_xlsx() -> None:
    assert zencode_office.parse_table_input("") == [["Coluna 1", "Coluna 2"]]
    assert zencode_office.parse_table_input("| A | B |\n|---|---|\n| 1 | 2 |") == [["A", "B"], ["1", "2"]]
    assert zencode_office.parse_table_input("Nome;Qtd\nCaneta;2") == [["Nome", "Qtd"], ["Caneta", "2"]]
    assert zencode_office.parse_table_input("a\tb\n1\t2") == [["a", "b"], ["1", "2"]]
    assert zencode_office.parse_table_input('"a","b"') == [["a", "b"]]
    assert zencode_office.parse_table_input(json.dumps([["x", "y"], ["1", None]])) == [["x", "y"], ["1", ""]]
    assert zencode_office.parse_table_input(json.dumps([{"b": 2, "a": "x"}])) == [["b", "a"], ["2", "x"]]

    raw = zencode_office.build_xlsx("[Dados]:*?", [["Nome", "Qtd"], ["A", 10], ["B", "x"]])
    names = _zip_names(raw)
    for required in ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml", "xl/styles.xml", "xl/worksheets/sheet1.xml"):
        assert required in names
    _assert_xml_entries(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        workbook = archive.read("xl/workbook.xml").decode("utf-8")
        assert 'name="Dados"' in workbook
        sheet = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "Nome" in sheet and "Qtd" in sheet and "<v>10</v>" in sheet
        assert 'r="A3"' in sheet and 't="inlineStr"' in sheet
    with pytest.raises(ValueError, match="colunas demais"):
        zencode_office.build_xlsx("D", [["x"] * 101])
    with pytest.raises(ValueError, match="linhas demais"):
        zencode_office.build_xlsx("D", [["x"]] * (zencode_office.MAX_TABLE_ROWS + 1))
    assert "Sem dados" in "".join(
        zipfile.ZipFile(io.BytesIO(zencode_office.build_xlsx("D", []))).read("xl/worksheets/sheet1.xml").decode("utf-8").split("<")
    )


def test_pdf_structure_pages_and_encoding() -> None:
    raw = zencode_office.build_pdf("Relatório Ação", "# Título\n\n- item\nTexto com acentuação çãé")
    pages = _assert_pdf_structure(raw)
    assert pages == 1
    assert b"Code Studio \xb7 Relat\xf3rio A\xe7\xe3o" in raw
    assert b"A\xe7\xe3o" in raw
    assert b"1 / 1" in raw
    assert b"/F1" in raw and b"/F2" in raw and b"/Title" in raw

    long_content = "\n".join(f"Linha {i} " + "palavra " * 14 for i in range(90))
    multi = zencode_office.build_pdf("Longo", long_content)
    count = _assert_pdf_structure(multi)
    assert count > 1
    assert f"{count} / {count}".encode() in multi
    assert b"1 / " + str(count).encode() in multi

    with pytest.raises(ValueError, match="Conteúdo muito longo"):
        zencode_office.build_pdf("X", "a" * (zencode_office.MAX_CONTENT_CHARS + 1000))


def test_printable_html_escapes_markdown() -> None:
    html = zencode_office.build_printable_html("Título <x>", "# Oi & <script>\n\n- item **forte**\n- outro\n\nTexto")
    assert "<h1>Oi &amp; &lt;script&gt;</h1>" in html
    assert "<li>item <strong>forte</strong></li>" in html
    assert "<title>Título &lt;x&gt;</title>" in html
    assert "<script>" not in html
    assert "@page { size: A4" in html and 'lang="pt-BR"' in html
