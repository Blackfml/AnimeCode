"""Zero-dependency generators for real office artifacts (DOCX, PPTX, XLSX, PDF, HTML)."""
from __future__ import annotations

from datetime import datetime
import html
import io
import json
import re
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

from zencode_common import brand_name

MAX_CONTENT_CHARS = 120_000
MAX_SLIDES = 80
MAX_TABLE_ROWS = 1000

DECK_THEMES: dict[str, dict[str, str]] = {
    "dark": {"bg": "0F131D", "fg": "F4F6FF", "accent": "70E7BC", "muted": "A3AEC4"},
    "light": {"bg": "FFFFFF", "fg": "161A26", "accent": "2563EB", "muted": "5C657A"},
    "neon": {"bg": "0B0D17", "fg": "F8FAFC", "accent": "A78BFA", "muted": "94A3B8"},
    "editorial": {"bg": "FAF6F0", "fg": "1C1917", "accent": "C2410C", "muted": "57534E"},
}


def xml_escape(text: Any) -> str:
    raw = str(text if text is not None else "")
    raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", raw)
    return (
        raw.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def html_escape(text: Any) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def build_zip(entries: list[tuple[str, str | bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, data in entries:
            payload = data.encode("utf-8") if isinstance(data, str) else bytes(data)
            info = zipfile.ZipInfo(name.replace("\\", "/"), date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, payload)
    return buffer.getvalue()


def _clip_content(content: Any) -> str:
    text = str(content if content is not None else "")
    if len(text) > MAX_CONTENT_CHARS:
        raise ValueError(f"Conteúdo muito longo (limite de {MAX_CONTENT_CHARS // 1000} mil caracteres).")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def build_docx(title: str, content: str) -> bytes:
    text = _clip_content(content)
    clean_title = str(title or "").strip()[:300]
    paragraphs: list[str] = []
    if clean_title:
        paragraphs.append(
            '<w:p><w:pPr><w:spacing w:after="200"/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="40"/>'
            f'<w:color w:val="1B2A4A"/></w:rPr><w:t xml:space="preserve">{xml_escape(clean_title)}</w:t></w:r></w:p>'
        )
    for raw in text.split("\n"):
        trimmed = raw.strip()
        if not trimmed:
            paragraphs.append("<w:p/>")
            continue
        h1 = re.match(r"^#\s+(.+)$", trimmed)
        h2 = re.match(r"^##\s+(.+)$", trimmed)
        h3 = re.match(r"^###\s+(.+)$", trimmed)
        bullet = re.match(r"^[-*•]\s+(.+)$", trimmed)
        if h1:
            paragraphs.append(
                '<w:p><w:pPr><w:spacing w:before="240" w:after="120"/></w:pPr><w:r><w:rPr><w:b/>'
                f'<w:sz w:val="32"/><w:color w:val="1B2A4A"/></w:rPr><w:t xml:space="preserve">{xml_escape(h1.group(1))}</w:t></w:r></w:p>'
            )
        elif h2:
            paragraphs.append(
                '<w:p><w:pPr><w:spacing w:before="200" w:after="80"/></w:pPr><w:r><w:rPr><w:b/>'
                f'<w:sz w:val="26"/><w:color w:val="2B4C7E"/></w:rPr><w:t xml:space="preserve">{xml_escape(h2.group(1))}</w:t></w:r></w:p>'
            )
        elif h3:
            paragraphs.append(
                '<w:p><w:pPr><w:spacing w:before="140" w:after="60"/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="24"/></w:rPr>'
                f'<w:t xml:space="preserve">{xml_escape(h3.group(1))}</w:t></w:r></w:p>'
            )
        elif bullet:
            paragraphs.append(
                '<w:p><w:pPr><w:ind w:left="420"/><w:spacing w:after="80"/></w:pPr><w:r><w:rPr><w:sz w:val="22"/></w:rPr>'
                f'<w:t xml:space="preserve">• {xml_escape(bullet.group(1).replace("**", ""))}</w:t></w:r></w:p>'
            )
        else:
            paragraphs.append(
                '<w:p><w:pPr><w:spacing w:after="120"/></w:pPr><w:r><w:rPr><w:sz w:val="22"/></w:rPr>'
                f'<w:t xml:space="preserve">{xml_escape(trimmed.replace("**", ""))}</w:t></w:r></w:p>'
            )
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join(paragraphs)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>'
        "</w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    return build_zip([
        ("[Content_Types].xml", content_types),
        ("_rels/.rels", rels),
        ("word/document.xml", document_xml),
    ])


def extract_docx_text(data: bytes) -> str:
    if not isinstance(data, (bytes, bytearray)) or len(data) > 40 * 1024 * 1024:
        raise ValueError("DOCX inválido ou grande demais.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            try:
                info = archive.getinfo("word/document.xml")
            except KeyError as exc:
                raise ValueError("DOCX sem word/document.xml.") from exc
            if info.file_size > 20 * 1024 * 1024:
                raise ValueError("DOCX grande demais para leitura.")
            xml = archive.read(info)
    except zipfile.BadZipFile as exc:
        raise ValueError("Arquivo DOCX inválido ou corrompido.") from exc
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError("XML do DOCX inválido.") from exc
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    lines: list[str] = []
    for paragraph in root.iter(ns + "p"):
        parts: list[str] = []
        for node in paragraph.iter():
            if node.tag == ns + "t":
                parts.append(node.text or "")
            elif node.tag == ns + "tab":
                parts.append("\t")
            elif node.tag in (ns + "br", ns + "cr"):
                parts.append("\n")
        line = "".join(parts).strip()
        in_list = any(True for _ in paragraph.iter(ns + "numPr"))
        if line and in_list:
            line = "• " + line
        lines.append(line)
    return "\n".join(lines).strip()


def deck_from_text(title: str, content: str, theme: str = "dark") -> dict[str, Any]:
    text = _clip_content(content)
    deck_title = str(title or "").strip()[:300] or "Apresentação"
    lines = text.split("\n")
    chunks: list[list[str]]
    if any(re.match(r"^-{3,}\s*$", line.strip()) for line in lines):
        chunks = []
        current: list[str] = []
        for line in lines:
            if re.match(r"^-{3,}\s*$", line.strip()):
                chunks.append(current)
                current = []
            else:
                current.append(line)
        chunks.append(current)
    else:
        headings = [i for i, line in enumerate(lines) if re.match(r"^#\s+\S", line.strip())]
        if len(headings) > 1 or (len(headings) == 1 and headings[0] > 0 and any(l.strip() for l in lines[:headings[0]])):
            chunks = []
            current = lines[:headings[0]] if headings and headings[0] > 0 else []
            for idx, line in enumerate(lines):
                if idx in headings:
                    if any(x.strip() for x in current):
                        chunks.append(current)
                    current = [line]
                else:
                    current.append(line)
            if any(x.strip() for x in current):
                chunks.append(current)
        else:
            chunks = [lines]
    slides: list[dict[str, Any]] = []
    for chunk in chunks:
        if not any(line.strip() for line in chunk):
            continue
        if len(slides) >= MAX_SLIDES:
            raise ValueError(f"Apresentação com slides demais (limite {MAX_SLIDES}).")
        title_value = ""
        body: list[str] = []
        for line in chunk:
            stripped = line.strip()
            if not stripped:
                continue
            heading = re.match(r"^#{1,4}\s+(.+)$", stripped)
            if heading and not title_value:
                title_value = heading.group(1).strip()
            else:
                body.append(stripped)
        if not title_value:
            title_value = deck_title if not slides else f"Slide {len(slides) + 1}"
        subtitle = ""
        if body and not re.match(r"^([-*•]|\d+[.)])\s+", body[0]):
            subtitle = body.pop(0).replace("**", "").strip()
        bullets: list[str] = []
        for line in body:
            clean = re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", line).replace("**", "").strip()
            if clean:
                bullets.append(clean[:1000])
        slides.append({"title": title_value[:300], "subtitle": subtitle[:500], "bullets": bullets[:40]})
    if not slides:
        slides.append({"title": deck_title, "subtitle": "", "bullets": []})
    return {"title": deck_title, "theme": theme if theme in DECK_THEMES else "dark", "slides": slides}


def build_pptx(deck: dict[str, Any]) -> bytes:
    if not isinstance(deck, dict):
        raise ValueError("Apresentação inválida.")
    theme = str(deck.get("theme") or "dark")
    palette = DECK_THEMES.get(theme, DECK_THEMES["dark"])
    raw_slides = deck.get("slides")
    if not isinstance(raw_slides, list):
        raise ValueError("Apresentação sem slides.")
    slides: list[dict[str, Any]] = []
    for slide in raw_slides:
        if not isinstance(slide, dict):
            continue
        bullets = slide.get("bullets")
        slides.append({
            "title": str(slide.get("title") or "Slide")[:300],
            "subtitle": str(slide.get("subtitle") or "")[:500],
            "bullets": [str(b)[:1000] for b in (bullets if isinstance(bullets, list) else []) if str(b).strip()][:40],
        })
    if not slides:
        slides = [{"title": str(deck.get("title") or "Apresentação")[:300], "subtitle": "", "bullets": []}]
    if len(slides) > MAX_SLIDES:
        raise ValueError(f"Apresentação com slides demais (limite {MAX_SLIDES}).")
    entries: list[tuple[str, str]] = []
    slide_content_types: list[str] = []
    pres_rels = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
    ]
    sld_id_lst: list[str] = []
    total = len(slides)
    for i, slide in enumerate(slides):
        idx = i + 1
        rid = f"rId{idx + 1}"
        slide_content_types.append(
            f'<Override PartName="/ppt/slides/slide{idx}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        )
        pres_rels.append(
            f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{idx}.xml"/>'
        )
        sld_id_lst.append(f'<p:sldId id="{256 + i}" r:id="{rid}"/>')
        bullet_paras = "".join(
            '<a:p><a:pPr marL="285750" indent="-228600"><a:spcBef><a:spcPts val="1000"/></a:spcBef><a:buChar char="•"/></a:pPr>'
            f'<a:r><a:rPr lang="pt-BR" sz="2200"><a:solidFill><a:srgbClr val="{palette["fg"]}"/></a:solidFill>'
            f'<a:latin typeface="Segoe UI"/></a:rPr><a:t>{xml_escape(b)}</a:t></a:r></a:p>'
            for b in slide["bullets"]
        )
        subtitle = slide["subtitle"].strip()
        subtitle_block = ""
        if subtitle:
            subtitle_block = (
                '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Subtitle"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
                '<p:spPr><a:xfrm><a:off x="762000" y="1524000"/><a:ext cx="10668000" cy="580000"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
                f'<p:txBody><a:bodyPr wrap="square"/><a:lstStyle/><a:p><a:r><a:rPr lang="pt-BR" sz="2000">'
                f'<a:solidFill><a:srgbClr val="{palette["muted"]}"/></a:solidFill><a:latin typeface="Segoe UI"/>'
                f'</a:rPr><a:t>{xml_escape(subtitle)}</a:t></a:r></a:p></p:txBody></p:sp>'
            )
        body_y = 2250000 if subtitle else 1750000
        slide_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            f'<p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{palette["bg"]}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
            '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
            f'<p:sp><p:nvSpPr><p:cNvPr id="10" name="AccentBar"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="762000" y="520000"/><a:ext cx="900000" cy="70000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="{palette["accent"]}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="762000" y="680000"/><a:ext cx="10668000" cy="800000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square"/><a:lstStyle/><a:p><a:r><a:rPr lang="pt-BR" sz="3600" b="1"><a:solidFill><a:srgbClr val="{palette["fg"]}"/></a:solidFill><a:latin typeface="Segoe UI"/></a:rPr><a:t>{xml_escape(slide["title"])}</a:t></a:r></a:p></p:txBody></p:sp>'
            + subtitle_block
            + '<p:sp><p:nvSpPr><p:cNvPr id="4" name="Content"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="762000" y="{body_y}"/><a:ext cx="10668000" cy="4000000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>{bullet_paras or "<a:p/>"}</p:txBody></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="5" name="PageNum"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="10200000" y="6280000"/><a:ext cx="1200000" cy="360000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="r"/><a:r><a:rPr lang="pt-BR" sz="1200"><a:solidFill><a:srgbClr val="{palette["muted"]}"/></a:solidFill></a:rPr><a:t>{idx} / {total}</a:t></a:r></a:p></p:txBody></p:sp>'
            "</p:spTree></p:cSld></p:sld>"
        )
        entries.append((f"ppt/slides/slide{idx}.xml", slide_xml))
        entries.append((
            f"ppt/slides/_rels/slide{idx}.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            "</Relationships>",
        ))
    entries.extend([
        (
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
            '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
            '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
            + "".join(slide_content_types)
            + "</Types>",
        ),
        (
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
            "</Relationships>",
        ),
        (
            "ppt/presentation.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            f'<p:sldIdLst>{"".join(sld_id_lst)}</p:sldIdLst>'
            '<p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>',
        ),
        (
            "ppt/_rels/presentation.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(pres_rels)}</Relationships>',
        ),
        (
            "ppt/slideMasters/slideMaster1.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>'
            '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>',
        ),
        (
            "ppt/slideMasters/_rels/slideMaster1.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
            "</Relationships>",
        ),
        (
            "ppt/slideLayouts/slideLayout1.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank">'
            '<p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld></p:sldLayout>',
        ),
        (
            "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
            "</Relationships>",
        ),
        (
            "ppt/theme/theme1.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="{brand_name()}"><a:themeElements>'
            f'<a:clrScheme name="{brand_name()}"><a:dk1><a:srgbClr val="000000"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="1F2937"/></a:dk2><a:lt2><a:srgbClr val="F3F4F6"/></a:lt2><a:accent1><a:srgbClr val="70E7BC"/></a:accent1><a:accent2><a:srgbClr val="3B82F6"/></a:accent2><a:accent3><a:srgbClr val="A78BFA"/></a:accent3><a:accent4><a:srgbClr val="F59E0B"/></a:accent4><a:accent5><a:srgbClr val="EC4899"/></a:accent5><a:accent6><a:srgbClr val="10B981"/></a:accent6><a:hlink><a:srgbClr val="3B82F6"/></a:hlink><a:folHlink><a:srgbClr val="6366F1"/></a:folHlink></a:clrScheme>'
            f'<a:fontScheme name="{brand_name()}"><a:majorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="{brand_name()}"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>'
            "</a:themeElements></a:theme>",
        ),
    ])
    return build_zip(entries)


def col_letters(idx: int) -> str:
    n = idx + 1
    out = ""
    while n > 0:
        rem = (n - 1) % 26
        out = chr(65 + rem) + out
        n = (n - 1) // 26
    return out


def parse_table_input(raw: str) -> list[list[str]]:
    trimmed = str(raw or "").strip()
    if not trimmed:
        return [["Coluna 1", "Coluna 2"]]
    if trimmed.startswith("["):
        try:
            parsed = json.loads(trimmed)
            if isinstance(parsed, list) and parsed:
                if isinstance(parsed[0], list):
                    return [[str(c if c is not None else "") for c in (row if isinstance(row, list) else [row])] for row in parsed]
                if isinstance(parsed[0], dict):
                    keys: list[str] = []
                    for item in parsed:
                        if isinstance(item, dict):
                            for key in item.keys():
                                if key not in keys:
                                    keys.append(str(key))
                    return [keys] + [[str((item.get(k) if isinstance(item, dict) else "") or "") for k in keys] for item in parsed]
        except ValueError:
            pass
    lines = [line.strip() for line in trimmed.splitlines() if line.strip()]
    if not lines:
        return [["Coluna 1", "Coluna 2"]]
    if "|" in lines[0]:
        rows: list[list[str]] = []
        for line in lines:
            if re.match(r"^\|?[\s:-]+(?:\|[\s:-]+)+\|?$", line):
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            rows.append(cells)
        return rows
    sep = "\t" if "\t" in lines[0] else (";" if ";" in lines[0] else ",")
    rows = []
    for line in lines:
        cells = [c.strip() for c in line.split(sep)]
        cells = [c[1:-1] if len(c) >= 2 and c.startswith('"') and c.endswith('"') else c for c in cells]
        rows.append(cells)
    return rows


def build_xlsx(sheet_name: str, rows: list[list[Any]]) -> bytes:
    if not isinstance(rows, list) or not rows:
        rows = [["Sem dados"]]
    if len(rows) > MAX_TABLE_ROWS:
        raise ValueError(f"Planilha com linhas demais (limite {MAX_TABLE_ROWS}).")
    safe_sheet = re.sub(r"[\[\]*?:/\\]", "", str(sheet_name or "Dados"))[:31] or "Dados"
    row_parts: list[str] = []
    for r_idx, cells in enumerate(rows):
        if not isinstance(cells, list):
            cells = [cells]
        if len(cells) > 100:
            raise ValueError("Planilha com colunas demais (limite 100).")
        row_num = r_idx + 1
        style_attr = ' s="1"' if r_idx == 0 else ""
        cell_parts: list[str] = []
        for c_idx, val in enumerate(cells):
            ref = f"{col_letters(c_idx)}{row_num}"
            text_val = str(val if val is not None else "").strip()
            is_num = False
            num_val = 0.0
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                is_num = True
                num_val = float(val)
            elif text_val and re.fullmatch(r"-?\d+(?:\.\d+)?", text_val):
                is_num = True
                num_val = float(text_val)
            if is_num and r_idx > 0:
                cell_parts.append(f'<c r="{ref}"{style_attr}><v>{num_val:g}</v></c>')
            else:
                cell_parts.append(f'<c r="{ref}" t="inlineStr"{style_attr}><is><t xml:space="preserve">{xml_escape(val if val is not None else "")}</t></is></c>')
        row_parts.append(f'<row r="{row_num}">{"".join(cell_parts)}</row>')
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_parts)}</sheetData></worksheet>'
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2"><font><sz val="11"/><name val="Segoe UI"/></font><font><b/><sz val="11"/><name val="Segoe UI"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFE8EEF7"/></patternFill></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="1" borderId="0" xfId="0" applyFont="1" applyFill="1"/></cellXfs>'
        "</styleSheet>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{xml_escape(safe_sheet)}" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    return build_zip([
        ("[Content_Types].xml", content_types),
        ("_rels/.rels", root_rels),
        ("xl/workbook.xml", workbook_xml),
        ("xl/_rels/workbook.xml.rels", wb_rels),
        ("xl/styles.xml", styles_xml),
        ("xl/worksheets/sheet1.xml", sheet_xml),
    ])


def _pdf_escape(text: str) -> bytes:
    raw = text.encode("cp1252", errors="replace")
    out = bytearray()
    for byte in raw:
        if byte in (0x28, 0x29, 0x5C):
            out.append(0x5C)
        if byte < 32:
            out.append(32)
        else:
            out.append(byte)
    return bytes(out)


def _wrap_text(text: str, size: float, bold: bool, max_width: float) -> list[str]:
    factor = 0.56 if bold else 0.52
    max_chars = max(8, int(max_width / (size * factor)))
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return [""]
    words = clean.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        while len(word) > max_chars:
            room = max_chars - len(current) - (1 if current else 0)
            if room <= 0:
                lines.append(current)
                current = ""
                continue
            if current:
                current += " " + word[:room]
                word = word[room:]
            else:
                current = word[:max_chars]
                word = word[max_chars:]
            lines.append(current)
            current = ""
        if not word:
            continue
        candidate = (current + " " + word).strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current or not lines:
        lines.append(current)
    return lines


def build_pdf(title: str, content: str) -> bytes:
    text = _clip_content(content)
    clean_title = str(title or "").strip()[:300] or "Documento"
    page_w, page_h = 595.28, 841.89
    margin_x, top, bottom = 56.69, 60.0, 58.0
    max_width = page_w - margin_x * 2
    pages: list[list[bytes]] = []
    ops: list[bytes] = []
    y = page_h - top

    def new_page() -> None:
        nonlocal ops, y
        if ops:
            pages.append(ops)
        ops = []
        y = page_h - top

    def ensure(needed: float) -> None:
        nonlocal y
        if y - needed < bottom:
            new_page()

    def draw(text_value: str, size: float, bold: bool, indent: float = 0.0, color: tuple[float, float, float] = (0.09, 0.11, 0.16)) -> None:
        nonlocal y
        line_height = size * 1.42
        for line in _wrap_text(text_value, size, bold, max_width - indent):
            ensure(line_height)
            y -= line_height
            font = "/F2" if bold else "/F1"
            x = margin_x + indent
            r, g, b = color
            ops.append(
                f"BT {r:.3f} {g:.3f} {b:.3f} rg {font} {size:.2f} Tf 1 0 0 1 {x:.2f} {y + size * 0.22:.2f} Tm (".encode("ascii")
                + _pdf_escape(line)
                + b") Tj ET\n"
            )

    draw(clean_title, 20.0, True)
    y -= 8.0
    ops.append(f"0.15 0.39 0.92 RG 2 w {margin_x:.2f} {y:.2f} m {page_w - margin_x:.2f} {y:.2f} l S\n".encode("ascii"))
    y -= 10.0
    for raw in text.split("\n"):
        trimmed = raw.strip()
        if not trimmed:
            y -= 7.0
            ensure(7.0)
            continue
        h1 = re.match(r"^#\s+(.+)$", trimmed)
        h2 = re.match(r"^##\s+(.+)$", trimmed)
        h3 = re.match(r"^###\s+(.+)$", trimmed)
        bullet = re.match(r"^[-*•]\s+(.+)$", trimmed)
        if h1:
            y -= 8.0
            draw(h1.group(1).replace("**", ""), 16.0, True)
            y -= 2.0
        elif h2:
            y -= 6.0
            draw(h2.group(1).replace("**", ""), 13.5, True, color=(0.12, 0.23, 0.54))
            y -= 1.0
        elif h3:
            y -= 4.0
            draw(h3.group(1).replace("**", ""), 12.0, True, color=(0.20, 0.25, 0.33))
        elif bullet:
            draw("• " + bullet.group(1).replace("**", ""), 10.5, False, indent=14.0)
        else:
            draw(trimmed.replace("**", ""), 10.5, False)
    if ops:
        pages.append(ops)
    if not pages:
        pages = [[b"BT /F1 11 Tf 56.69 780 Tm (Documento vazio) Tj ET\n"]]
    total_pages = len(pages)
    for index, page_ops in enumerate(pages, start=1):
        footer = (
            f"BT 0.42 0.45 0.52 rg /F1 8.5 Tf 1 0 0 1 {margin_x:.2f} 28 Tm (".encode("ascii")
            + _pdf_escape(f"Code Studio · {clean_title[:80]}")
            + f") Tj ET\nBT 0.42 0.45 0.52 rg /F1 8.5 Tf 1 0 0 1 {page_w - margin_x - 38:.2f} 28 Tm (".encode("ascii")
            + _pdf_escape(f"{index} / {total_pages}")
            + b") Tj ET\n"
        )
        page_ops.append(footer)

    objects: list[bytes] = []
    page_count = total_pages
    page_ids = [6 + 2 * i for i in range(page_count)]
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(("<< /Type /Pages /Kids [" + " ".join(f"{pid} 0 R" for pid in page_ids) + f"] /Count {page_count} >>").encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    objects.append(
        b"<< /Title (" + _pdf_escape(clean_title) + b") /Producer (Code Studio) /Creator (ZenCode) >>"
    )
    for i, page_ops in enumerate(pages):
        page_id = page_ids[i]
        content_id = page_id + 1
        stream = b"".join(page_ops)
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w:.2f} {page_h:.2f}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref_at = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def _inline_html(text: str) -> str:
    safe = html_escape(text)
    safe = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", safe)
    safe = re.sub(r"`([^`]+)`", r"<code>\1</code>", safe)
    return safe


def build_printable_html(title: str, markdown: str) -> str:
    text = _clip_content(markdown)
    blocks: list[str] = []
    for raw in text.split("\n"):
        trimmed = raw.strip()
        if not trimmed:
            blocks.append("<div class='sp'></div>")
        elif trimmed.startswith("### "):
            blocks.append(f"<h3>{_inline_html(trimmed[4:])}</h3>")
        elif trimmed.startswith("## "):
            blocks.append(f"<h2>{_inline_html(trimmed[3:])}</h2>")
        elif trimmed.startswith("# "):
            blocks.append(f"<h1>{_inline_html(trimmed[2:])}</h1>")
        elif re.match(r"^[-*•]\s+", trimmed):
            blocks.append(f"<li>{_inline_html(re.sub(r'^[-*•]\s+', '', trimmed))}</li>")
        else:
            blocks.append(f"<p>{_inline_html(trimmed)}</p>")
    today = datetime.now().strftime("%d/%m/%Y")
    page_title = html_escape(title or "Documento Code Studio")
    return (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"/>'
        f"<title>{page_title}</title><style>"
        "@page { size: A4; margin: 18mm; }\n"
        'body { font-family: "Segoe UI", system-ui, sans-serif; color: #171a24; line-height: 1.55; font-size: 11.5pt; }\n'
        "header { border-bottom: 2px solid #2563eb; padding-bottom: 10px; margin-bottom: 18px; }\n"
        "header h1 { margin: 0; font-size: 20pt; color: #0f172a; }\n"
        "header small { color: #64748b; }\n"
        "h1 { font-size: 16pt; color: #0f172a; margin: 18px 0 6px; }\n"
        "h2 { font-size: 13.5pt; color: #1e3a8a; margin: 14px 0 6px; }\n"
        "h3 { font-size: 12pt; color: #334155; margin: 12px 0 4px; }\n"
        "p { margin: 0 0 8px; }\n"
        "li { margin: 0 0 5px 18px; }\n"
        ".sp { height: 6px; }\n"
        f"</style></head><body><header><h1>{page_title}</h1><small>Gerado pelo Code Studio · {today}</small></header>"
        + "\n".join(blocks)
        + "</body></html>"
    )


def build_presentation_html(deck: dict[str, Any]) -> str:
    if not isinstance(deck, dict):
        raise ValueError("Apresentação inválida.")
    palette = DECK_THEMES.get(str(deck.get("theme") or "dark"), DECK_THEMES["dark"])
    raw_slides = deck.get("slides") if isinstance(deck.get("slides"), list) else []
    slides = [s for s in raw_slides if isinstance(s, dict)] or [{"title": str(deck.get("title") or "Apresentação"), "bullets": []}]
    if len(slides) > MAX_SLIDES:
        raise ValueError(f"Apresentação com slides demais (limite {MAX_SLIDES}).")
    total = len(slides)
    slides_html = "\n".join(
        '<section class="slide"><div class="bar"></div>'
        f'<h1>{html_escape(s.get("title") or "")}</h1>'
        + (f'<p class="sub">{html_escape(s.get("subtitle"))}</p>' if s.get("subtitle") else "")
        + "<ul>" + "".join(f"<li>{html_escape(b)}</li>" for b in (s.get("bullets") if isinstance(s.get("bullets"), list) else [])) + "</ul>"
        + f"<footer>{i + 1} / {total}</footer></section>"
        for i, s in enumerate(slides)
    )
    title = html_escape(deck.get("title") or "Apresentação")
    bg, fg, accent, muted = palette["bg"], palette["fg"], palette["accent"], palette["muted"]
    return (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"/>'
        f"<title>{title}</title><style>"
        "@page { size: 1280px 720px; margin: 0; }\n"
        "* { box-sizing: border-box; }\n"
        f'body {{ margin: 0; font-family: "Segoe UI", system-ui, sans-serif; background: #{bg}; color: #{fg}; }}\n'
        f".slide {{ width: 1280px; height: 720px; padding: 64px 80px; position: relative; page-break-after: always; display: flex; flex-direction: column; background: #{bg}; }}\n"
        f".bar {{ width: 84px; height: 7px; border-radius: 99px; background: #{accent}; margin-bottom: 22px; }}\n"
        "h1 { margin: 0 0 12px; font-size: 42px; line-height: 1.15; }\n"
        f".sub {{ margin: 0 0 28px; font-size: 22px; color: #{muted}; }}\n"
        "ul { margin: 12px 0 0; padding-left: 26px; font-size: 24px; line-height: 1.55; }\n"
        "li { margin-bottom: 14px; }\n"
        f"footer {{ position: absolute; right: 64px; bottom: 36px; font-size: 16px; color: #{muted}; }}\n"
        f"</style></head><body>{slides_html}</body></html>"
    )
