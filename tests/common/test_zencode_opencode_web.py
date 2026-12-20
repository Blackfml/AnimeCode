from __future__ import annotations

import json
import shutil
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import zencode_opencode_web as web_patch


def test_patch_inline_js_keeps_selected_model_and_adds_favorite_control() -> None:
    source = "\n".join(old for old, _new in web_patch.INLINE_JS_PATCHES)
    result = web_patch.patch_inline_js(source)
    assert "choice:t.previous.choice??n[t.agent]" in result
    assert "choice:n[t.agent]" not in result
    assert "__zc_favorites__" in result
    assert "toggleFavorite(o)" in result
    assert "dialog.model.favorite" in result
    for old, new in web_patch.INLINE_JS_PATCHES:
        assert new in result
    assert web_patch.INLINE_JS_PATCHES[0][0] not in result
    assert web_patch.INLINE_JS_PATCHES[1][0] not in result


def test_patch_dialog_js_keeps_favorites_group_in_mobile_list() -> None:
    source = "\n".join(old for old, _new in web_patch.DIALOG_JS_PATCHES)
    result = web_patch.patch_dialog_js(source)
    assert "__zc_favorites__" in result
    assert "dialog.model.favorites" in result
    assert "star-filled" in result
    for old, new in web_patch.DIALOG_JS_PATCHES:
        assert old not in result
        assert new in result


def test_patches_reject_unknown_ui_version() -> None:
    with pytest.raises(ValueError):
        web_patch.patch_inline_js("sem os trechos esperados")
    with pytest.raises(ValueError):
        web_patch.patch_dialog_js("sem os trechos esperados")


def test_patch_bun_app_archive_rebuilds_header_and_offsets() -> None:
    if not shutil.which("brotli"):
        pytest.skip("brotli ausente")
    assets = {
        "_assets/inline-secret-bar-TEST.js": "\n".join(old for old, _new in web_patch.INLINE_JS_PATCHES),
        "_assets/select-dialog-TEST.js": "\n".join(old for old, _new in web_patch.DIALOG_JS_PATCHES),
        "_assets/other.js": "console.log('intacto')",
    }
    payload = bytearray()
    header = {}
    for name, text in assets.items():
        compressed = web_patch._brotli(text.encode("utf-8"))
        header[name] = [len(payload), len(compressed)]
        payload.extend(compressed)
    raw_header = json.dumps(header, separators=(",", ":")).encode("utf-8")
    archive = struct.pack("<I", len(raw_header)) + raw_header + bytes(payload)

    patched = web_patch.patch_bun_app_archive(archive)
    header_len = struct.unpack("<I", patched[:4])[0]
    new_header = json.loads(patched[4:4 + header_len])
    new_payload = patched[4 + header_len:]
    assert list(new_header) == list(assets)
    assert sum(value[1] for value in new_header.values()) == len(new_payload)
    previous_end = 0
    for offset, length in sorted(new_header.values()):
        assert offset == previous_end
        previous_end = offset + length

    def decode(name: str) -> str:
        offset, length = new_header[name]
        return web_patch._brotli(new_payload[offset:offset + length], decompress=True).decode("utf-8")

    assert "choice:t.previous.choice??n[t.agent]" in decode("_assets/inline-secret-bar-TEST.js")
    assert "__zc_favorites__" in decode("_assets/select-dialog-TEST.js")
    assert decode("_assets/other.js") == assets["_assets/other.js"]
    other_offset, other_length = new_header["_assets/other.js"]
    original_other = header["_assets/other.js"]
    assert new_payload[other_offset:other_offset + other_length] == payload[
        original_other[0]:original_other[0] + original_other[1]
    ]
