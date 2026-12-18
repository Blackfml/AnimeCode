"""AnimeCode wordmark ("animecode") and splash emblem for OpenCode Desktop."""
from __future__ import annotations

from urllib.parse import quote

_WORD = "animecode"
_W = 272
_H = 42


def _svg_uri(fill: str) -> str:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_W} {_H}" fill="{fill}">'
        f'<text x="0" y="35" font-family="Arial Black,Arial,Helvetica,sans-serif" '
        f'font-size="44" font-weight="900" letter-spacing="-1.2" '
        f'textLength="{_W}" lengthAdjust="spacingAndGlyphs">{_WORD}</text></svg>'
    )
    return "data:image/svg+xml," + quote(svg, safe="/:=;,. -")


def wordmark_css() -> str:
    box = "[data-component=new-session-wordmark] [data-slot=wordmark-box]"
    layer = "content:'';position:absolute;inset:0;pointer-events:none;opacity:.18;"
    mask = f'url("{_svg_uri("#000")}") center/contain no-repeat'
    return (
        f"{box}>*{{visibility:hidden!important;pointer-events:none!important}}"
        f"{box}::before{{{layer}-webkit-mask:{mask};mask:{mask};background:var(--icon-base,currentColor)}}"
        f"{box}::after{{{layer}opacity:.62;-webkit-mask:{mask};mask:{mask};"
        f"background:linear-gradient(90deg,#96a8ff 0%,#c8b3ff 52%,#f3b6d5 100%)}}"
    )
