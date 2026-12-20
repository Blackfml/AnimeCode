from __future__ import annotations

import json
import shutil
import struct
import subprocess
from typing import Any

INLINE_JS_PATCHES = (
    (
        "function Ut(e,t){if(t.type===`model`)return{agent:t.agent,choice:t.choice,choices:e?.choices??{}};if(t.previous.agent===t.agent)return e;let n={...e?.choices},r=t.previous.agent;return r&&t.previous.choice&&(n[r]=t.previous.choice),r&&!t.previous.choice&&delete n[r],{agent:t.agent,choice:n[t.agent],choices:n}}",
        "function Ut(e,t){if(t.type===`model`)return{agent:t.agent,choice:t.choice,choices:e?.choices??{}};if(t.previous.agent===t.agent)return e;let n={...e?.choices},r=t.previous.agent;return r&&t.previous.choice&&(n[r]=t.previous.choice),r&&!t.previous.choice&&delete n[r],{agent:t.agent,choice:t.previous.choice??n[t.agent],choices:n}}",
    ),
    (
        "s=y(()=>r.models(i.search)),c=y(()=>r.groups(s())),d=e=>i.search.length>0||!i.collapsed[e],",
        "s=y(()=>r.models(i.search)),c=y(()=>{let e=r.groups(s());if(i.search.trim().length>0)return e;let t=r.favorites();if(t.length===0)return e;let n=new Set(t.map(e=>$(e)));return[{category:`__zc_favorites__`,items:t},...e.map(e=>({...e,items:e.items.filter(e=>!n.has($(e)))})).filter(e=>e.items.length>0)]}),d=e=>i.search.length>0||!i.collapsed[e],",
    ),
    (
        "S(d,p(u,{get when(){return r.current()===$(o)},get children(){return p(z,{name:`check`,class:`shrink-0 text-v2-icon-icon-base`})}})),v(e=>{",
        "S(d,p(et,{variant:`ghost-muted`,size:`small`,class:`shrink-0`,get icon(){return p(z,{name:r.favorites().some(e=>$(e)===$(o))?`star-filled`:`star`})},get\"aria-label\"(){return t.t(r.favorites().some(e=>$(e)===$(o))?`dialog.model.unfavorite`:`dialog.model.favorite`)},onClick:e=>{e.preventDefault(),e.stopPropagation(),r.toggleFavorite(o)}})),S(d,p(u,{get when(){return r.current()===$(o)},get children(){return p(z,{name:`check`,class:`shrink-0 text-v2-icon-icon-base`})}})),v(e=>{",
    ),
)

DIALOG_JS_PATCHES = (
    (
        "function D(e){let t=e.flatMap(e=>{let t=e.items.filter(e=>!w(e));return t.length>0?[{...e,items:t}]:[]}),n=e.flatMap(e=>e.items.filter(w));return{groups:t,free:n.length>0?{category:t.some(e=>e.category===`opencode`)?_e:`opencode`,items:n}:void 0}}",
        "function D(e){let t=e.flatMap(e=>{if(e.category===`__zc_favorites__`)return[e];let t=e.items.filter(e=>!w(e));return t.length>0?[{...e,items:t}]:[]}),n=e.filter(e=>e.category!==`__zc_favorites__`).flatMap(e=>e.items.filter(w));return{groups:t,free:n.length>0?{category:t.some(e=>e.category===`opencode`)?_e:`opencode`,items:n}:void 0}}",
    ),
    (
        "o=(e,n)=>e.free?t.t(`provider.connect.opencode.freeName`):n.items[0].provider.name;",
        "o=(e,n)=>n.category===`__zc_favorites__`?t.t(`dialog.model.favorites`):e.free?t.t(`provider.connect.opencode.freeName`):n.items[0].provider.name;",
    ),
    (
        "get icon(){return a(k,{get provider(){return t.group.items[0].provider},class:`shrink-0`})}",
        "get icon(){return t.group.category===`__zc_favorites__`?a(x,{name:`star-filled`,class:`shrink-0`}):a(k,{get provider(){return t.group.items[0].provider},class:`shrink-0`})}",
    ),
)


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise ValueError(f"{label}: esperado 1 trecho, encontrado {count}")
    return text.replace(old, new, 1)


def _apply_patches(text: str, patches: tuple[tuple[str, str], ...], label: str) -> str:
    for index, (old, new) in enumerate(patches, 1):
        text = _replace_once(text, old, new, f"{label} #{index}")
    return text


def patch_inline_js(text: str) -> str:
    return _apply_patches(text, INLINE_JS_PATCHES, "inline-secret-bar")


def patch_dialog_js(text: str) -> str:
    return _apply_patches(text, DIALOG_JS_PATCHES, "select-dialog")


def _brotli(data: bytes, decompress: bool = False) -> bytes:
    tool = shutil.which("brotli")
    if not tool:
        raise RuntimeError("brotli ausente para aplicar o patch da UI web")
    argv = [tool, "-dc"] if decompress else [tool, "-c", "-q", "11"]
    return subprocess.run(argv, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout


def patch_bun_app_archive(data: bytes) -> bytes:
    if len(data) < 4:
        raise ValueError("bun-app-archive inválido")
    header_len = struct.unpack("<I", data[:4])[0]
    header_end = 4 + header_len
    if header_end > len(data):
        raise ValueError("cabeçalho do bun-app-archive truncado")
    entries: dict[str, Any] = json.loads(data[4:header_end])
    if not isinstance(entries, dict):
        raise ValueError("cabeçalho do bun-app-archive inválido")
    payload = data[header_end:]

    patched: dict[str, bytes] = {}
    found_inline = False
    found_dialog = False
    for name, value in entries.items():
        if not name.endswith(".js"):
            continue
        if not (name.startswith("_assets/inline-secret-bar-") or name.startswith("_assets/select-dialog-")):
            continue
        offset, length = value
        raw = payload[offset:offset + length]
        if len(raw) != length:
            raise ValueError(f"asset truncado: {name}")
        text = _brotli(raw, decompress=True).decode("utf-8")
        if name.startswith("_assets/inline-secret-bar-") and "function Ut(e,t)" in text:
            new_text = patch_inline_js(text)
            patched[name] = _brotli(new_text.encode("utf-8"))
            found_inline = True
        elif name.startswith("_assets/select-dialog-") and "provider.connect.opencode.freeName" in text:
            new_text = patch_dialog_js(text)
            patched[name] = _brotli(new_text.encode("utf-8"))
            found_dialog = True

    if not found_inline or not found_dialog:
        raise RuntimeError(
            f"assets da UI web não encontrados (inline={found_inline}, dialog={found_dialog})"
        )

    order = sorted(entries.items(), key=lambda item: item[1][0])
    new_offsets: dict[str, list[int]] = {}
    new_payload = bytearray()
    for name, value in order:
        offset, length = value
        chunk = patched.get(name)
        if chunk is None:
            chunk = payload[offset:offset + length]
        new_offsets[name] = [len(new_payload), len(chunk)]
        new_payload.extend(chunk)

    new_entries = {name: new_offsets[name] for name in entries}
    header = json.dumps(new_entries, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return struct.pack("<I", len(header)) + header + bytes(new_payload)
