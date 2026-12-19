"""Native-grade ZenCode UI, Themes/ASCII/Mascots/Media runtime, and wordmark injected inside OpenCode Desktop."""
from __future__ import annotations

import json

import zencode_brand
from zencode_common import DAEMON_HOST, DAEMON_PORT, VERSION, load_settings


def build_zencode_bundle_js() -> str:
    """Assemble the complete live runtime served at http://127.0.0.1:41990/zencode.js."""
    from opennexus_ascii_engine import ASCII_SCENES_JS
    from opennexus_prism_js import PRISM_JS
    from opennexus_spotify_js import SPOTIFY_JS
    from opennexus_themes import THEME_JS

    base_url = f"http://{DAEMON_HOST}:{DAEMON_PORT}"
    port_str = str(DAEMON_PORT)
    cfg = load_settings()
    wm_css = zencode_brand.wordmark_css() if cfg.get("zencode_wordmark", True) else ""

    raw_ui_js = (
        _ZENCODE_NATIVE_UI_JS
        .replace("__ZENCODE_BASE__", base_url)
        .replace("__ZENCODE_VERSION__", VERSION)
        .replace("__ZENCODE_WORDMARK_CSS__", json.dumps(wm_css))
    )
    ui_js = "\n".join(
        line.lstrip()
        for line in raw_ui_js.splitlines()
        if line.strip() and not line.lstrip().startswith("//")
    )

    # Electron performance guide: defer non-critical work so the first paint
    # of the renderer is not blocked by parsing/initializing optional modules.
    idle = "(window.requestIdleCallback || function (fn) { return setTimeout(fn, 1); })"
    parts = [
        ui_js,
        "if (typeof window.drawAsciiScene !== 'function') { try { (function() {\n" + ASCII_SCENES_JS + "\n})(); } catch (e) { console.error('[ZenCode ASCII]', e); } }",
        "try {\n" + THEME_JS.replace("__PORT__", port_str) + "\n} catch (e) { console.error('[ZenCode Theme]', e); }",
        "try {\n" + idle + "(() => {\n" + PRISM_JS.replace("__PORT__", port_str) + "\n}); } catch (e) { console.error('[ZenCode Prism]', e); }",
        "try {\n" + idle + "(() => {\n" + SPOTIFY_JS.replace("__PORT__", port_str) + "\n}); } catch (e) { console.error('[ZenCode Media]', e); }",
    ]
    return "\n;\n".join(parts)


_ZENCODE_NATIVE_UI_JS = r'''
(() => {
  if (window.__zencodeMounted && window.__zencodeDispose) {
    try { window.__zencodeDispose(); } catch (e) {}
  }
  window.__zencodeMounted = true;
  const BASE = '__ZENCODE_BASE__';
  const VERSION = '__ZENCODE_VERSION__';
  const BRAND = window.__zencodeMobile ? 'ZenCode' : 'ZenCode';
  const WORDMARK_CSS = __ZENCODE_WORDMARK_CSS__;

  let wmStyle = document.getElementById('zencode-wordmark-style');
  if (!wmStyle) {
    wmStyle = document.createElement('style');
    wmStyle.id = 'zencode-wordmark-style';
    document.head.appendChild(wmStyle);
  }
  wmStyle.textContent = WORDMARK_CSS || '';

  const style = document.createElement('style');
  style.id = 'zencode-core-style';
  style.textContent = `
  .kr-nav-item{display:flex;align-items:center;gap:9px;width:100%;padding:6px 8px;margin-top:2px;border:0;border-radius:8px;background:transparent;color:var(--text-weak,#9aa3b2);font-family:inherit;font-size:13px;font-weight:500;line-height:1.35;cursor:pointer;text-align:left;transition:background .14s,color .14s}
  .kr-nav-item:hover{background:var(--surface-base-hover,rgba(255,255,255,.06));color:var(--text-base,#eef1f7)}
  .kr-nav-icon{width:15px;height:15px;display:grid;place-items:center;flex:none;color:var(--text-interactive-base,#96a8ff)}
  .kr-nav-dot{width:6px;height:6px;border-radius:50%;margin-left:auto;background:var(--v2-state-text-success,var(--text-success,#4ade80));box-shadow:0 0 6px var(--v2-state-text-success,var(--text-success,#4ade80))}
  .kr-nav-dot[data-phase="rotating"]{background:var(--v2-state-text-warning,var(--text-warning,#fbbf24));box-shadow:0 0 6px var(--v2-state-text-warning,var(--text-warning,#fbbf24));animation:krPulse 1s infinite}
  .kr-nav-dot[data-phase="paused"],.kr-nav-dot[data-phase="offline"]{background:var(--v2-state-text-danger,var(--text-critical,#f87171));box-shadow:0 0 6px var(--v2-state-text-danger,var(--text-critical,#f87171))}
  .kr-fab{position:fixed;right:14px;top:14px;z-index:2147482400;display:inline-flex;align-items:center;gap:7px;height:30px;padding:0 11px;border-radius:9px;border:1px solid var(--border-base,rgba(255,255,255,.1));background:color-mix(in srgb,var(--surface-raised-base,#13161e) 90%,transparent);color:var(--text-base,#eef1f7);font-family:inherit;font-size:12px;font-weight:600;line-height:1.2;cursor:pointer;box-shadow:0 8px 24px rgba(0,0,0,.4);transition:border-color .15s,background .15s}
  .kr-fab:hover{border-color:var(--text-interactive-base,#96a8ff)}
  .kr-fab[hidden]{display:none!important}
  .kr-fab.kr-fab-compact{width:30px;padding:0;justify-content:center;gap:0}
  .kr-fab.kr-fab-compact #krFabLabel{display:none}
  .kr-full-access{position:fixed;left:50%;top:calc(52px + env(safe-area-inset-top,0px));transform:translateX(-50%);z-index:2147482350;display:flex;align-items:center;gap:10px;max-width:min(520px,calc(100vw - 20px));padding:7px 9px 7px 12px;border-radius:11px;border:1px solid rgba(251,191,36,.55);background:color-mix(in srgb,var(--surface-raised-strong,#1a1e28) 88%,#7c2d12);color:var(--text-base,#eef1f7);font-family:inherit;font-size:12px;font-weight:600;line-height:1.25;box-shadow:0 10px 30px rgba(0,0,0,.45);box-sizing:border-box}
  .kr-full-access[hidden]{display:none!important}
  .kr-full-access-dot{flex:none;width:7px;height:7px;border-radius:50%;background:var(--v2-state-text-warning,#fbbf24);box-shadow:0 0 8px var(--v2-state-text-warning,#fbbf24);animation:krPulse 1.2s infinite}
  .kr-full-access-label{min-width:0;flex:1 1 auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .kr-full-access-short{display:none;white-space:nowrap}
  .kr-full-access-min{flex:none;width:26px;height:26px;padding:0;border-radius:7px;border:1px solid rgba(251,191,36,.4);background:transparent;color:var(--v2-state-text-warning,#fbbf24);font-family:inherit;font-size:15px;font-weight:700;line-height:1;cursor:pointer}
  .kr-full-access-min:active{background:rgba(251,191,36,.2)}
  .kr-full-access-stop{flex:none;min-height:28px;padding:4px 10px;border-radius:7px;border:1px solid rgba(251,191,36,.55);background:rgba(251,191,36,.14);color:var(--v2-state-text-warning,#fbbf24);font-family:inherit;font-size:11.5px;font-weight:700;cursor:pointer}
  .kr-full-access-stop:active{background:rgba(251,191,36,.25)}
  .kr-full-access.kr-min{gap:6px;max-width:none;padding:5px 7px 5px 9px;border-radius:999px;cursor:pointer}
  .kr-full-access.kr-min .kr-full-access-label,.kr-full-access.kr-min .kr-full-access-stop{display:none}
  .kr-full-access.kr-min .kr-full-access-short{display:inline;font-size:11.5px}
  .kr-backdrop{position:fixed;inset:0;z-index:2147482900;background:color-mix(in srgb,var(--zencode-deep,var(--v2-background-bg-deep,#04060b)) 74%,transparent);display:grid;place-items:center;padding:12px;animation:krFade .14s ease-out;overscroll-behavior:contain}
  .kr-backdrop[hidden]{display:none!important}
  .kr-modal{--kr-bg:var(--zencode-deep,var(--background-strong,#0c0e14));--kr-panel:var(--zencode-panel,var(--surface-raised-base,#13161f));--kr-elev:var(--zencode-raised,var(--surface-raised-strong,#1a1e2a));--kr-line:var(--border-base,rgba(255,255,255,.09));--kr-text:var(--zencode-text,var(--text-base,#eef1f7));--kr-muted:var(--zencode-muted,var(--text-weak,#8f98ab));--kr-accent:var(--zencode-accent,var(--text-interactive-base,#96a8ff));--kr-on-accent:var(--zencode-on-accent,var(--text-on-brand-base,#090b10));--kr-warn:var(--v2-state-text-warning,var(--text-warning,#fbbf24));--kr-ok:var(--v2-state-text-success,var(--text-success,#4ade80));width:min(940px,calc(100vw - 24px));height:min(680px,calc(100vh - 24px));height:min(680px,calc(100dvh - 24px));display:grid;grid-template-columns:clamp(170px,22vw,214px) minmax(0,1fr);border-radius:16px;background:var(--kr-bg);border:1px solid var(--kr-line);box-shadow:0 32px 90px rgba(0,0,0,.72),inset 0 1px rgba(255,255,255,.06);color:var(--kr-text);overflow:hidden;font-family:inherit;font-size:13px;line-height:1.45}
  .kr-modal *{box-sizing:border-box}
  .kr-side{background:color-mix(in srgb,var(--kr-panel) 84%,transparent);border-right:1px solid var(--kr-line);padding:16px 12px;display:flex;flex-direction:column;gap:4px;min-height:0;overflow-y:auto;overscroll-behavior:contain}
  .kr-brand{display:flex;align-items:center;gap:9px;padding:4px 8px 14px;border-bottom:1px solid var(--kr-line);margin-bottom:8px}
  .kr-logo{width:26px;height:26px;border-radius:8px;display:grid;place-items:center;background:var(--kr-accent);color:var(--kr-on-accent);font-weight:800;font-size:14px}
  .kr-brand-name{font-size:15px;font-weight:700;letter-spacing:-.2px}
  .kr-brand-ver{margin-left:auto;font-size:10px;color:var(--kr-muted);padding:2px 6px;border-radius:999px;border:1px solid var(--kr-line)}
  .kr-side-btn{display:flex;align-items:center;gap:9px;width:100%;padding:8px 10px;border:0;border-radius:9px;background:transparent;color:var(--kr-muted);font-family:inherit;font-size:12.5px;font-weight:500;line-height:1.2;cursor:pointer;text-align:left;transition:background .14s,color .14s}
  .kr-side-btn:hover{background:color-mix(in srgb,var(--kr-text) 8%,transparent);color:var(--kr-text)}
  .kr-side-btn[aria-selected="true"]{background:color-mix(in srgb,var(--kr-accent) 16%,transparent);color:var(--kr-accent);font-weight:600}
  .kr-side-foot{margin-top:auto;padding:10px 8px 2px;border-top:1px solid var(--kr-line);font-size:11px;color:var(--kr-muted);display:flex;flex-direction:column;gap:4px}
  .kr-main{display:flex;flex-direction:column;min-width:0;min-height:0}
  .kr-main-head{display:flex;align-items:center;justify-content:space-between;gap:10px;min-width:0;padding:16px 22px 13px;border-bottom:1px solid var(--kr-line)}
  .kr-main-head h2{margin:0;font-size:16px;font-weight:700;letter-spacing:-.2px}
  .kr-main-head small{display:block;font-size:11.5px;color:var(--kr-muted);margin-top:2px}
  .kr-close{width:28px;height:28px;flex:none;border:0;border-radius:8px;background:transparent;color:var(--kr-muted);font-size:20px;cursor:pointer;display:grid;place-items:center}
  .kr-close:hover{background:color-mix(in srgb,var(--kr-text) 8%,transparent);color:var(--kr-text)}
  .kr-scroll{flex:1;min-width:0;min-height:0;overflow-y:auto;overflow-x:hidden;padding:18px 22px 24px;display:flex;flex-direction:column;gap:14px;-webkit-overflow-scrolling:touch;overscroll-behavior:contain}
  .kr-grid-2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
  .kr-grid-3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
  .kr-grid-4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
  .kr-card{min-width:0;background:color-mix(in srgb,var(--kr-panel) 78%,transparent);border:1px solid var(--kr-line);border-radius:12px;padding:14px 15px;display:flex;flex-direction:column;gap:10px}
  .kr-card h3{margin:0;font-size:13px;font-weight:650;color:var(--kr-text)}
  .kr-plugin-bar{display:flex;gap:6px;flex-wrap:wrap}
  .kr-plugin-tab{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--kr-line);border-radius:999px;padding:5px 10px;background:color-mix(in srgb,var(--kr-text) 4%,transparent);color:var(--kr-muted);font-family:inherit;font-size:11.5px;font-weight:600;cursor:pointer}
  .kr-plugin-tab[aria-pressed="true"]{border-color:color-mix(in srgb,var(--kr-accent) 55%,transparent);background:color-mix(in srgb,var(--kr-accent) 16%,transparent);color:var(--kr-accent)}
  .kr-plugin-dot{width:7px;height:7px;border-radius:50%;background:var(--kr-muted);flex:none}
  .kr-plugin-dot[data-on="true"]{background:var(--kr-ok)}
  .kr-plugin-detail{display:flex;flex-direction:column;gap:6px;min-width:0}
  .kr-plugin-canvas{min-width:0;width:100%}
  .kr-plugin-canvas .kmd-root{min-width:0}
  .kr-stat{font-size:22px;font-weight:750;letter-spacing:-.4px;color:var(--kr-text)}
  .kr-row{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}
  .kr-sub{font-size:11.5px;color:var(--kr-muted);margin:0;line-height:1.45}
  .kr-release{display:flex;flex-direction:column;gap:3px;max-height:240px;overflow:auto;padding-right:4px;font-size:11.5px;line-height:1.5;color:var(--kr-muted)}
  .kr-release-head{font-weight:650;color:var(--kr-text);margin-top:2px}
  .kr-release-item{overflow-wrap:anywhere}
  .kr-mono{font-family:var(--v2-font-family-code,var(--font-family-mono,inherit));font-size:11.5px;color:var(--kr-accent);overflow-wrap:anywhere}
  .kr-seg{display:flex;gap:4px;padding:3px;border-radius:9px;background:color-mix(in srgb,var(--kr-muted) 14%,transparent);border:1px solid var(--kr-line)}
  .kr-seg button{flex:1;border:0;border-radius:7px;padding:6px 8px;font-size:11.5px;font-weight:600;background:transparent;color:var(--kr-muted);cursor:pointer}
  .kr-seg button[aria-pressed="true"]{background:color-mix(in srgb,var(--kr-accent) 22%,transparent);color:var(--kr-accent)}
  .kr-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;max-width:100%;border:1px solid var(--kr-line);border-radius:9px;padding:7px 12px;background:var(--kr-elev);color:var(--kr-text);font-family:inherit;font-size:12px;font-weight:600;line-height:1.2;cursor:pointer;transition:border-color .15s,background .15s}
  .kr-btn:hover{border-color:color-mix(in srgb,var(--kr-accent) 55%,transparent);background:color-mix(in srgb,var(--kr-accent) 14%,transparent)}
  .kr-btn.primary{background:var(--kr-accent);color:var(--kr-on-accent);border-color:transparent}
  .kr-btn.danger{color:var(--v2-state-text-danger,var(--text-critical,#f87171));border-color:color-mix(in srgb,var(--v2-state-text-danger,var(--text-critical,#f87171)) 40%,transparent)}
  .kr-btn:disabled{opacity:.45;cursor:default}
  .kr-input,.kr-select{width:100%;padding:7px 10px;border-radius:8px;border:1px solid var(--kr-line);background:color-mix(in srgb,var(--kr-text) 6%,var(--kr-panel));color:var(--kr-text);font-family:inherit;font-size:12px;line-height:1.3;outline:none}
  .kr-input:focus,.kr-select:focus{border-color:var(--kr-accent)}
  .kr-select{appearance:none;-webkit-appearance:none;padding-right:28px;background-image:linear-gradient(45deg,transparent 50%,currentColor 50%),linear-gradient(135deg,currentColor 50%,transparent 50%);background-position:calc(100% - 15px) 50%,calc(100% - 10px) 50%;background-size:5px 5px,5px 5px;background-repeat:no-repeat}
  .kr-input[type="color"]{height:30px;padding:2px;cursor:pointer}
  .kr-textarea{min-height:190px;resize:vertical;font-family:var(--v2-font-family-code,var(--font-family-mono,inherit));font-size:11.5px;line-height:1.45;white-space:pre-wrap}
  .kr-agent-row{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding:9px 0;border-top:1px solid var(--kr-line)}
  .kr-modal :where(button,input,select,[tabindex]):focus-visible{outline:2px solid var(--kr-accent);outline-offset:2px}
  .kr-switch{position:relative;width:36px;height:20px;appearance:none;-webkit-appearance:none;background:color-mix(in srgb,var(--kr-muted) 32%,transparent);border-radius:999px;cursor:pointer;flex:none;transition:background .15s}
  .kr-switch::after{content:'';position:absolute;top:3px;left:3px;width:14px;height:14px;border-radius:50%;background:var(--kr-text);transition:transform .15s}
  .kr-switch:checked{background:var(--kr-accent)}
  .kr-switch:checked::after{transform:translateX(16px)}
  .kr-theme-card{border:1px solid var(--kr-line);border-radius:10px;padding:9px 10px;background:color-mix(in srgb,var(--kr-text) 4%,var(--kr-panel));cursor:pointer;text-align:left;color:var(--kr-text);display:flex;flex-direction:column;gap:6px;transition:border-color .15s,transform .12s;content-visibility:auto;contain-intrinsic-size:auto 66px}
  .kr-theme-card:hover{border-color:color-mix(in srgb,var(--kr-accent) 55%,transparent);transform:translateY(-1px)}
  .kr-theme-card.active{border-color:var(--kr-accent);box-shadow:inset 0 0 0 1px var(--kr-accent)}
  .kr-swatches{display:flex;gap:4px}
  .kr-swatches i{width:14px;height:14px;border-radius:4px;border:1px solid color-mix(in srgb,var(--v2-text-text-base,var(--text-base,#e2e8f0)) 24%,transparent);display:block}
  .kr-logbox{background:color-mix(in srgb,var(--kr-text) 7%,var(--kr-panel));border:1px solid var(--kr-line);border-radius:9px;padding:10px;font-family:var(--v2-font-family-code,var(--font-family-mono,inherit));font-size:11px;line-height:1.45;color:var(--kr-text);max-height:170px;overflow:auto;white-space:pre-wrap;word-break:break-word;margin:0}
  .kr-tag{font-size:10px;padding:2px 7px;border-radius:999px;background:color-mix(in srgb,var(--kr-accent) 16%,transparent);color:var(--kr-accent)}
  .kr-desc3{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
  .kr-cats{display:flex;gap:5px;flex-wrap:wrap}
  .kr-cats button{border:1px solid var(--kr-line);background:transparent;color:var(--kr-muted);border-radius:999px;padding:4px 10px;font-size:11px;cursor:pointer}
  .kr-cats button[aria-pressed="true"]{background:color-mix(in srgb,var(--kr-accent) 18%,transparent);color:var(--kr-accent);border-color:var(--kr-accent)}
  html[data-tc-theme] :is([data-component="composer-suggestions"],[data-component="popover-content"],[data-slot="popover-content"],[data-component="menu-v2-content"]){backdrop-filter:none!important;-webkit-backdrop-filter:none!important}
  /* Zooming a large image composites a mask over every frame; the fade is cosmetic. */
  html[data-tc-theme] [data-slot="image-preview-body"]{mask-image:none!important;-webkit-mask-image:none!important}
  .kr-toast{position:fixed;right:22px;bottom:22px;z-index:2147483100;max-width:calc(100vw - 44px);padding:10px 15px;border-radius:10px;background:color-mix(in srgb,var(--zencode-raised,var(--surface-raised-base,#10141b)) 94%,transparent);border:1px solid var(--v2-border-border-base,var(--border-base,rgba(150,168,255,.4)));color:var(--v2-text-text-base,var(--text-base,#eef1f7));font-family:inherit;font-size:12.5px;font-weight:500;line-height:1.3;box-shadow:0 12px 32px rgba(0,0,0,.6)}
  .kr-toast[hidden]{display:none!important}
  @keyframes krFade{from{opacity:0}to{opacity:1}}
  @keyframes krPulse{0%,100%{opacity:1}50%{opacity:.35}}
  .kr-drop{border:1.5px dashed var(--kr-line);border-radius:12px;background:color-mix(in srgb,var(--kr-text) 4%,var(--kr-panel));padding:26px 18px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;text-align:center;transition:border-color .15s,background .15s}
  .kr-drop.drag{border-color:var(--kr-accent);background:color-mix(in srgb,var(--kr-accent) 10%,var(--kr-panel))}
  .kr-drop h3{margin:0;font-size:13px;font-weight:650}
  .kr-drop-ico{width:46px;height:46px;border-radius:12px;display:grid;place-items:center;background:color-mix(in srgb,var(--kr-accent) 14%,var(--kr-panel));color:var(--kr-accent);border:1px solid var(--kr-line)}
  .kr-drop p{font-size:11.5px;color:var(--kr-muted);max-width:440px;overflow-wrap:anywhere;margin:0}
  .kr-file-error{margin:2px 0 0;font-size:11.5px;color:var(--kr-warn)}
  .kr-upload{margin-top:2px;padding:10px 12px;border:1px solid color-mix(in srgb,var(--kr-accent) 35%,var(--kr-line));border-radius:10px;background:color-mix(in srgb,var(--kr-accent) 7%,var(--kr-panel));display:flex;flex-direction:column;gap:7px}
  .kr-upload-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
  .kr-upload-name{min-width:0;font-size:11.5px;font-weight:600;overflow-wrap:anywhere}
  .kr-progress{height:6px;border-radius:999px;background:color-mix(in srgb,var(--kr-text) 10%,transparent);overflow:hidden}
  .kr-progress i{display:block;height:100%;width:0;border-radius:inherit;background:var(--kr-accent);transition:width .12s linear}
  .kr-upload .kr-btn{padding:5px 9px;font-size:10.5px}
  .kr-file-list{display:flex;flex-direction:column;gap:7px}
  .kr-file-row{display:flex;align-items:center;gap:10px;min-width:0;padding:9px 10px;border:1px solid var(--kr-line);border-radius:10px;background:color-mix(in srgb,var(--kr-text) 3%,var(--kr-panel));content-visibility:auto;contain-intrinsic-size:auto 58px}
  .kr-file-ico{width:30px;height:30px;border-radius:8px;display:grid;place-items:center;flex:none;background:color-mix(in srgb,var(--kr-accent) 14%,var(--kr-panel));color:var(--kr-accent);font-size:14px}
  .kr-file-main{min-width:0;flex:1}
  .kr-file-main strong{display:block;font-size:12px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .kr-file-main span{display:block;font-size:10.5px;color:var(--kr-muted);margin-top:1px}
  .kr-file-actions{display:flex;align-items:center;gap:5px;flex:none}
  .kr-file-actions .kr-btn{padding:6px 9px;font-size:10.5px}
  .kr-empty{font-size:11.5px;color:var(--kr-muted);padding:10px 2px;line-height:1.5;overflow-wrap:anywhere}
  .kr-usage-tiles{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px}
  .kr-ut{min-width:0;padding:8px 10px;border:1px solid var(--kr-line);border-radius:10px;background:color-mix(in srgb,var(--kr-text) 4%,var(--kr-panel));display:flex;flex-direction:column;gap:2px}
  .kr-ut b{font-size:15px;font-weight:700;letter-spacing:-.2px;color:var(--kr-text);overflow-wrap:anywhere}
  .kr-heat{display:grid;grid-auto-flow:column;grid-template-rows:repeat(7,12px);grid-auto-columns:12px;gap:3px;overflow-x:auto;padding:8px 4px}
  .kr-heat i{width:12px;height:12px;border-radius:3px;display:block;background:color-mix(in srgb,var(--kr-muted) 16%,transparent)}
  .kr-heat i.off{background:transparent}
  .kr-heat i[data-l="1"]{background:color-mix(in srgb,var(--kr-accent) 28%,transparent)}
  .kr-heat i[data-l="2"]{background:color-mix(in srgb,var(--kr-accent) 52%,transparent)}
  .kr-heat i[data-l="3"]{background:var(--kr-accent)}
  .kr-heat i[data-l="4"]{background:color-mix(in srgb,var(--kr-accent) 72%,var(--kr-text))}
  .kr-um{display:flex;flex-direction:column;gap:4px;padding:9px 0;border-top:1px solid var(--kr-line)}
  .kr-um:first-of-type{border-top:0;padding-top:0}
  .kr-um-top{display:flex;justify-content:space-between;gap:10px;font-size:12px}
  .kr-um-top strong{min-width:0;font-weight:650;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .kr-um-top span{flex:none;color:var(--kr-muted)}
  .kr-um-sub{font-size:11px;color:var(--kr-muted);line-height:1.45;overflow-wrap:anywhere}
  @media(max-width:760px){
    .kr-backdrop{padding:0}
    .kr-modal{width:100%;max-width:none;height:100vh;height:100dvh;max-height:none;border-radius:0;border:0;grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr)}
    .kr-side{flex-direction:row;align-items:center;gap:6px;padding:max(8px,env(safe-area-inset-top)) max(10px,env(safe-area-inset-right)) 8px max(10px,env(safe-area-inset-left));overflow-x:auto;overflow-y:hidden;border:0;border-bottom:1px solid var(--kr-line);-webkit-overflow-scrolling:touch}
    .kr-side-foot,.kr-brand{display:none}
    .kr-side-btn{width:auto;flex:0 0 auto;white-space:nowrap;min-height:40px;padding:9px 12px;font-size:13px}
    .kr-main-head{padding:12px max(14px,env(safe-area-inset-right)) 10px max(14px,env(safe-area-inset-left))}
    .kr-main-head h2{font-size:16px}
    .kr-main-head small{overflow-wrap:anywhere}
    .kr-close{width:40px;height:40px}
    .kr-scroll{padding:12px max(14px,env(safe-area-inset-right)) max(24px,env(safe-area-inset-bottom)) max(14px,env(safe-area-inset-left));gap:12px}
    .kr-card{padding:13px;border-radius:11px;gap:10px}
    .kr-row{gap:8px}
    .kr-grid-2,.kr-grid-3,.kr-grid-4{grid-template-columns:minmax(0,1fr)}
    .kr-usage-tiles{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}
    .kr-ut{padding:8px 9px}
    .kr-ut b{font-size:14px}
    .kr-um-top{flex-wrap:wrap;gap:2px 10px}
    .kr-um-top strong{white-space:normal;overflow-wrap:anywhere}
    .kr-theme-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
    .kr-btn{min-height:38px;padding:9px 13px;font-size:12.5px}
    .kr-scroll .kr-card .kr-select,.kr-scroll .kr-card .kr-input{width:100%!important;max-width:100%!important}
    .kr-input,.kr-select{font-size:16px}
    .kr-textarea{min-height:150px}
    .kr-seg{flex-wrap:wrap}
    .kr-seg button{white-space:normal;overflow-wrap:anywhere;min-height:36px}
    .kr-cats button{min-height:36px;padding:7px 12px}
    .kr-file-row{align-items:flex-start;flex-wrap:wrap;gap:8px 10px}
    .kr-file-actions{margin-left:40px;flex:1 1 calc(100% - 40px);justify-content:flex-end;flex-wrap:wrap}
    .kr-file-actions .kr-btn{min-height:36px}
    .kr-agent-row{flex-wrap:wrap}
    .kr-toast{left:12px;right:12px;bottom:max(12px,env(safe-area-inset-bottom));max-width:none;border-radius:10px;text-align:center}
    .kr-fab{top:max(10px,env(safe-area-inset-top));right:max(10px,env(safe-area-inset-right))}
    .kr-full-access{left:8px;right:8px;top:calc(52px + env(safe-area-inset-top,0px));transform:none;max-width:none}
  }
  @media(max-width:380px){.kr-scroll{padding-left:max(10px,env(safe-area-inset-left));padding-right:max(10px,env(safe-area-inset-right))}.kr-card{padding:11px}.kr-file-actions{margin-left:0;flex-basis:100%}}
  @media(max-height:560px) and (min-width:761px){.kr-backdrop{padding:8px}.kr-modal{height:min(680px,calc(100vh - 16px));height:min(680px,calc(100dvh - 16px))}.kr-side{padding-top:10px;padding-bottom:10px}.kr-side-foot{display:none}.kr-brand{padding-bottom:8px;margin-bottom:4px}.kr-side-btn{padding-top:6px;padding-bottom:6px}.kr-main-head{padding-top:10px;padding-bottom:8px}.kr-scroll{padding-top:12px;padding-bottom:16px}}
  .kr-mt{display:none}
  .kr-mt-tray{position:fixed;left:8px;right:8px;z-index:70;display:flex;flex-direction:column;gap:2px;width:min(360px,calc(100vw - 16px));max-height:min(52vh,320px);margin:0 auto;padding:8px;border:1px solid var(--border-base,rgba(255,255,255,.14));border-radius:14px;background:var(--surface-raised-strong,#1a1e28);color:var(--text-base,#eef1f7);box-shadow:0 18px 44px rgba(0,0,0,.48);box-sizing:border-box;overflow-y:auto;overscroll-behavior:contain;font-family:inherit}
  .kr-mt-tray[hidden]{display:none!important}
  .kr-mt-tray-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:2px 4px 6px;font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--text-weak,#9aa3b2)}
  .kr-mt-tray-close{flex:none;width:28px;height:28px;border:0;border-radius:8px;background:transparent;color:var(--text-weak,#9aa3b2);font:inherit;font-size:18px;line-height:1;cursor:pointer}
  .kr-mt-tray-close:active{background:color-mix(in srgb,var(--text-base,#eef1f7) 12%,transparent)}
  .kr-mt-tray-list{display:flex;flex-direction:column;gap:2px;min-height:0}
  .kr-mt-tray-row{display:flex;align-items:center;gap:8px;min-width:0;padding:4px 2px 4px 4px}
  .kr-mt-tray-dot{flex:none;width:6px;height:6px;border-radius:50%;background:var(--text-weak,#66707f)}
  .kr-mt-tray-title{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12.5px}
  .kr-mt-tray-restore{flex:none;height:30px;padding:0 10px;border:1px solid var(--border-base,rgba(255,255,255,.16));border-radius:8px;background:color-mix(in srgb,var(--zencode-accent,var(--text-interactive-base,#96a8ff)) 15%,transparent);color:var(--zencode-accent,var(--text-interactive-base,#96a8ff));font:inherit;font-size:11.5px;font-weight:600;cursor:pointer}
  .kr-mt-tray-restore:active{background:color-mix(in srgb,var(--zencode-accent,var(--text-interactive-base,#96a8ff)) 26%,transparent)}
  .kr-split{position:fixed;left:0;right:0;bottom:0;top:var(--kr-split-top,0px);z-index:40;display:flex;flex-direction:column;max-width:100vw;overflow:hidden;box-sizing:border-box;background:var(--zencode-deep,var(--background-strong,#0c0e14));isolation:isolate}
  .kr-split[hidden]{display:none!important}
  .kr-split-bar{display:flex;align-items:center;gap:4px;flex:0 0 auto;width:100%;max-width:100%;min-width:0;min-height:38px;padding:4px max(6px,env(safe-area-inset-right)) 4px max(6px,env(safe-area-inset-left));border-bottom:1px solid var(--border-base,rgba(255,255,255,.1));background:var(--surface-raised-base,#13161f);box-sizing:border-box}
  .kr-split-pick{display:flex;min-width:0;flex:1 1 0;align-items:center;gap:5px;color:var(--text-weak,#9aa3b2);font-size:10px;font-weight:700;letter-spacing:.04em;text-transform:uppercase}
  .kr-split-pick select{min-width:0;width:100%;height:28px;border:1px solid var(--border-base,rgba(255,255,255,.12));border-radius:8px;background:var(--surface-base,#0d1118);color:var(--text-base,#eef1f7);font:inherit;font-size:11px;font-weight:500;text-transform:none;letter-spacing:0}
  .kr-split-exit{flex:none;height:28px;padding:0 9px;border:1px solid var(--border-base,rgba(255,255,255,.12));border-radius:8px;background:var(--surface-base-hover,rgba(255,255,255,.07));color:var(--text-base,#eef1f7);font:inherit;font-size:11px;font-weight:600;cursor:pointer;white-space:nowrap}
  .kr-split-body{display:flex;flex:1 1 auto;width:100%;max-width:100%;min-height:0;min-width:0;overflow:hidden}
  .kr-split-pane{display:block;flex:1 1 0;width:0;max-width:100%;min-width:0;height:100%;border:0;box-sizing:border-box;background:var(--background-base,#0c0e14)}
  .kr-split-pane + .kr-split-pane{border-left:1px solid var(--border-base,rgba(255,255,255,.16))}
  .kr-mt button,.kr-mt-tray button,.kr-split button,.kr-split select{touch-action:manipulation}
  @media(max-width:400px){.kr-split-pick>span{display:none}.kr-split-exit{padding:0 7px;font-size:10.5px}.kr-mt-tab{min-width:64px}}
  html[data-kr-embed="1"] [data-slot="titlebar-v2"],html[data-kr-embed="1"] #zencodeFab,html[data-kr-embed="1"] .kr-mt,html[data-kr-embed="1"] .kr-split,html[data-kr-embed="1"] .kr-backdrop{display:none!important}
  @media(max-width:767px){
    html[data-kr-tabbar="1"],html[data-kr-tabbar="1"] body,html[data-kr-split="1"],html[data-kr-split="1"] body,html[data-kr-embed="1"],html[data-kr-embed="1"] body{max-width:100%;overflow-x:clip;overscroll-behavior-x:none}
    html[data-kr-tabbar="1"] [data-slot="titlebar-v2"]{order:-1!important;z-index:45;max-width:100vw;height:calc(44px + env(safe-area-inset-top,0px))!important;min-height:0!important;padding-top:env(safe-area-inset-top,0px)!important;padding-bottom:0!important;overflow:hidden!important;background:var(--v2-background-bg-deep,var(--background-strong,#0c0e14))!important}
    html[data-kr-tabbar="1"] [data-slot="titlebar-v2"] > div[class*="flex-1"]{max-width:100%;min-width:0;box-sizing:border-box;padding-top:0!important;padding-bottom:0!important;padding-left:max(6px,env(safe-area-inset-left))!important;padding-right:max(6px,env(safe-area-inset-right))!important;gap:4px!important;overflow:hidden!important}
    html[data-kr-tabbar="1"] [data-slot="mobile-tabs-trigger"]{display:none!important}
    html[data-kr-tabbar="1"] .kr-mt{display:flex;flex:1 1 auto;align-items:center;gap:4px;min-width:0;max-width:100%;height:100%;overflow:hidden;font-family:inherit}
    .kr-mt-scroll{display:flex;flex:1 1 auto;align-items:center;gap:4px;min-width:0;height:100%;overflow-x:auto;overflow-y:hidden;overscroll-behavior-x:contain;scrollbar-width:none;-webkit-overflow-scrolling:touch}
    .kr-mt-scroll::-webkit-scrollbar{display:none}
    .kr-mt-tab{display:flex;flex:none;align-items:center;max-width:min(46vw,168px);min-width:72px;height:34px;border:1px solid transparent;border-radius:10px;background:color-mix(in srgb,var(--text-base,#eef1f7) 6%,transparent);color:var(--text-weak,#9aa3b2);overflow:hidden}
    .kr-mt-tab[data-active="1"]{border-color:color-mix(in srgb,var(--zencode-accent,var(--text-interactive-base,#96a8ff)) 28%,transparent);background:color-mix(in srgb,var(--zencode-accent,var(--text-interactive-base,#96a8ff)) 15%,transparent);color:var(--text-base,#eef1f7)}
    .kr-mt-open{display:flex;flex:1 1 auto;align-items:center;gap:6px;min-width:0;height:100%;padding:0 8px 0 9px;border:0;background:transparent;color:inherit;font:inherit;font-size:12px;font-weight:550;cursor:pointer;text-align:left}
    .kr-mt-tab[data-active="1"] .kr-mt-open{padding-left:8px}
    .kr-mt-title{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;pointer-events:none}
    .kr-mt-dot{flex:none;width:6px;height:6px;border-radius:50%;background:var(--text-weak,#66707f);pointer-events:none}
    .kr-mt-tab[data-active="1"] .kr-mt-dot{background:var(--zencode-accent,var(--text-interactive-base,#96a8ff))}
    .kr-mt-tab[data-st="busy"] .kr-mt-dot{background:var(--v2-state-text-warning,#fbbf24)}
    .kr-mt-tab[data-st="failed"] .kr-mt-dot{background:var(--v2-state-text-danger,#f87171)}
    .kr-mt-tab[data-st="attention"] .kr-mt-dot,.kr-mt-tab[data-st="unread"] .kr-mt-dot{background:var(--v2-state-text-success,#4ade80)}
    .kr-mt-min{flex:none;width:24px;height:100%;padding:0;border:0;background:transparent;color:var(--text-weak,#9aa3b2);font:inherit;font-size:18px;line-height:1;cursor:pointer}
    .kr-mt-min:active,.kr-mt-btn:active{background:color-mix(in srgb,var(--text-base,#eef1f7) 12%,transparent)}
    .kr-mt-btn{position:relative;flex:none;display:grid;place-items:center;width:34px;height:34px;padding:0;border:1px solid transparent;border-radius:10px;background:transparent;color:var(--text-weak,#9aa3b2);font:inherit;font-size:22px;line-height:1;cursor:pointer}
    .kr-mt-btn[hidden]{display:none!important}
    .kr-mt-btn[data-kr-mt="menu"]{background:color-mix(in srgb,var(--text-base,#eef1f7) 6%,transparent)}
    .kr-mt-count{position:absolute;top:1px;right:1px;min-width:14px;height:14px;padding:0 3px;border-radius:999px;background:var(--zencode-accent,var(--text-interactive-base,#96a8ff));color:var(--zencode-on-accent,#090b10);font:700 9px/14px ui-sans-serif,system-ui,sans-serif;text-align:center;box-sizing:border-box;pointer-events:none}
    .kr-mt-btn[aria-pressed="true"]{border-color:color-mix(in srgb,var(--zencode-accent,var(--text-interactive-base,#96a8ff)) 35%,transparent);background:color-mix(in srgb,var(--zencode-accent,var(--text-interactive-base,#96a8ff)) 18%,transparent);color:var(--zencode-accent,var(--text-interactive-base,#96a8ff))}
    .kr-mt-btn:disabled{opacity:.35;cursor:default}
    .kr-mt-ico{display:block;width:18px;height:18px;pointer-events:none}
  }
  `;
  document.head.appendChild(style);

  // Floating fallback button when inside a chat session (hidden whenever home sidebar item is mounted)
  const fab = document.createElement('button');
  fab.type = 'button';
  fab.className = 'kr-fab';
  fab.id = 'zencodeFab';
  fab.title = 'Abrir ZenCode (Ctrl+Shift+K)';
  fab.setAttribute('aria-label', 'Abrir ZenCode');
  fab.innerHTML = '<span class="kr-nav-dot" id="krFabDot" style="margin:0"></span><span id="krFabLabel">ZenCode</span>';
  document.body.appendChild(fab);

  const fullAccessBanner = document.createElement('div');
  fullAccessBanner.className = 'kr-full-access';
  fullAccessBanner.id = 'krFullAccessBanner';
  fullAccessBanner.hidden = true;
  fullAccessBanner.setAttribute('role', 'status');
  fullAccessBanner.innerHTML = '<span class="kr-full-access-dot" aria-hidden="true"></span><span class="kr-full-access-label">Controle total ativo: o agente executa ações sem pedir aprovação</span><span class="kr-full-access-short">Controle total</span><button type="button" class="kr-full-access-min" id="krFullAccessMin" title="Minimizar aviso" aria-label="Minimizar aviso">−</button><button type="button" class="kr-full-access-stop" id="krFullAccessStop">Desligar</button>';
  if (window.__zencodeMobile) document.body.appendChild(fullAccessBanner);
  let fullAccessMinimized = false;
  try { fullAccessMinimized = localStorage.getItem('zencode.fullAccessMin') === '1'; } catch (e) {}
  function setFullAccessMinimized(value) {
    fullAccessMinimized = !!value;
    try { localStorage.setItem('zencode.fullAccessMin', fullAccessMinimized ? '1' : '0'); } catch (e) {}
    applyFullAccessBanner();
  }
  fullAccessBanner.querySelector('#krFullAccessMin').onclick = (e) => {
    e.stopPropagation();
    setFullAccessMinimized(!fullAccessMinimized);
  };
  fullAccessBanner.addEventListener('click', (e) => {
    if (fullAccessMinimized && !e.target.closest('#krFullAccessStop') && !e.target.closest('#krFullAccessMin')) setFullAccessMinimized(false);
  });
  fullAccessBanner.querySelector('#krFullAccessStop').onclick = async () => {
    try {
      const res = await api('/api/settings', { method: 'POST', body: { full_access: false } });
      if (!state.settings) state.settings = {};
      state.settings.full_access = false;
      applyFullAccessBanner();
      if (activeTab === 'settings' && !backdrop.hidden) scheduleRender();
      if (res && res.android_policy && res.android_policy !== 'ok' && res.android_policy !== 'fora do APK') toast('Controle total desativado, mas a política Android não foi aplicada: ' + res.android_policy);
      else toast('Modo controle total desligado: comandos voltam a pedir aprovação.');
    } catch (e) {
      toast(e.message);
    }
  };

  // Native-style modal dialog
  const backdrop = document.createElement('div');
  backdrop.className = 'kr-backdrop';
  backdrop.id = 'zencodeBackdrop';
  backdrop.hidden = true;
  backdrop.innerHTML = `
    <div class="kr-modal" role="dialog" aria-modal="true" aria-labelledby="krTitle" tabindex="-1">
      <nav class="kr-side" role="tablist" aria-label="Seções do ZenCode">
        <div class="kr-brand">
          <span class="kr-logo">A</span>
          <span class="kr-brand-name">ZenCode</span>
          <span class="kr-brand-ver">v${VERSION}</span>
        </div>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-overview" data-tab="overview" aria-controls="krBody" aria-selected="true">Visão geral</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-usage" data-tab="usage" aria-controls="krBody" aria-selected="false">Uso &amp; tokens</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-files" data-tab="files" aria-controls="krBody" aria-selected="false">Arquivos</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-network" data-tab="network" aria-controls="krBody" aria-selected="false">Conexão &amp; Limite</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-themes" data-tab="themes" aria-controls="krBody" aria-selected="false">Aparência &amp; Temas</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-plugins" data-tab="plugins" aria-controls="krBody" aria-selected="false">Loja de plugins</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-settings" data-tab="settings" aria-controls="krBody" aria-selected="false">Configurações</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-agents" data-tab="agents" aria-controls="krBody" aria-selected="false">Agentes</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-skills" data-tab="skills" aria-controls="krBody" aria-selected="false">Skills</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-studio" data-tab="studio" aria-controls="krBody" aria-selected="false">Code Studio</button>
        <button type="button" class="kr-side-btn" role="tab" id="krTab-dev" data-tab="dev" aria-controls="krBody" aria-selected="false">Code Dev</button>
        <div class="kr-side-foot">
          <span id="krSideStatus">Conectando…</span>
          <span>ZenCode v${VERSION} · Ctrl+Shift+K</span>
        </div>
      </nav>
      <section class="kr-main">
        <header class="kr-main-head">
          <div><h2 id="krTitle">Visão geral</h2><small id="krSubtitle">Conexão protegida, uso de tokens e status do motor de limite.</small></div>
          <button type="button" class="kr-close" id="krClose" aria-label="Fechar">×</button>
        </header>
        <div class="kr-scroll" id="krBody" role="tabpanel" aria-labelledby="krTab-overview"></div>
      </section>
    </div>
  `;
  document.body.appendChild(backdrop);

  const toastEl = document.createElement('div');
  toastEl.className = 'kr-toast';
  toastEl.setAttribute('role', 'status');
  toastEl.setAttribute('aria-live', 'polite');
  toastEl.hidden = true;
  document.body.appendChild(toastEl);

  let toastTimer = 0;
  function toast(msg) {
    toastEl.textContent = String(msg || '');
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.hidden = true; }, 3400);
  }

  async function api(path, opts = {}) {
    const url = new URL(BASE + path, location.href);
    const tok = window.__ZENCODE_TOKEN__;
    if (tok && !url.searchParams.has('t')) url.searchParams.set('t', tok);
    const res = await fetch(url.toString(), {
      method: opts.method || 'GET',
      headers: opts.body ? { 'Content-Type': 'application/json' } : {},
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      cache: 'no-store',
    });
    const data = await res.json();
    if (!res.ok || data.ok === false) {
      throw new Error((data.error || data.message || data.msg || 'Erro no ZenCode.') + ' (HTTP ' + res.status + ')');
    }
    return data;
  }

  async function mobileApi(path, opts = {}) {
    const url = new URL(path, location.origin);
    const res = await fetch(url.toString(), {
      method: opts.method || 'GET',
      headers: opts.body ? { 'Content-Type': 'application/json' } : {},
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      cache: 'no-store',
    });
    let data = {};
    try { data = await res.json(); } catch (e) {}
    if (!res.ok || data.ok === false) {
      throw new Error((data.error || data.message || 'Erro no ZenCode Mobile.') + ' (HTTP ' + res.status + ')');
    }
    return data;
  }

  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  function renderReleaseNotes(text) {
    const lines = String(text || '').replace(/\r\n?/g, '\n').split('\n');
    const out = [];
    for (const raw of lines) {
      const line = raw.trim();
      if (!line) continue;
      const safe = esc(line).replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
      if (/^#{1,6}\s+/.test(line)) out.push(`<div class="kr-release-head">${safe.replace(/^#+\s*/, '')}</div>`);
      else if (/^[-*]\s+/.test(line)) out.push(`<div class="kr-release-item">• ${safe.replace(/^[-*]\s+/, '')}</div>`);
      else out.push(`<div class="kr-release-item">${safe}</div>`);
    }
    return out.join('');
  }
  const agentSlug = s => String(s == null ? '' : s).trim().replace(/\.md$/i, '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 64).replace(/-+$/g, '');
  const fmtNum = n => { n = Number(n || 0); if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M'; if (n >= 1e3) return (n / 1e3).toFixed(1) + 'k'; return String(n); };
  const fmtTok = n => { n = Number(n || 0); if (n >= 1e9) return (n / 1e9).toFixed(2) + 'B'; if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M'; if (n >= 1e3) return (n / 1e3).toFixed(1) + 'k'; return String(Math.round(n)); };
  function usageWeeks(heat) {
    const days = Array.isArray(heat) ? heat.filter(d => d && d.date) : [];
    if (!days.length) return [];
    const byDate = new Map(days.map(d => [d.date, d]));
    const local = iso => { const parts = String(iso).split('-').map(Number); return new Date(parts[0], (parts[1] || 1) - 1, parts[2] || 1, 12); };
    const isoOf = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
    const first = local(days[0].date), last = local(days[days.length - 1].date);
    const cursor = new Date(first);
    cursor.setDate(cursor.getDate() - ((cursor.getDay() + 6) % 7));
    const weeks = [];
    while (cursor <= last) {
      const col = [];
      for (let i = 0; i < 7; i++) {
        if (cursor > last) col.push(null);
        else if (cursor < first) col.push(null);
        else {
          const iso = isoOf(cursor);
          col.push(byDate.get(iso) || { date: iso, tokens: 0, messages: 0, level: 0 });
        }
        cursor.setDate(cursor.getDate() + 1);
      }
      weeks.push(col);
    }
    return weeks;
  }
  function usageHeatHtml(heat) {
    const weeks = usageWeeks(heat);
    if (!weeks.length) return '<p class="kr-sub">Sem histórico diário registrado.</p>';
    const cells = weeks.map(col => col.map(c => c
      ? `<i data-l="${Math.max(0, Math.min(4, Number(c.level) || 0))}" title="${esc(c.date)}: ${fmtTok(c.tokens)} tokens · ${Number(c.messages || 0)} respostas"></i>`
      : '<i class="off"></i>').join('')).join('');
    return `<div class="kr-heat" role="img" aria-label="Atividade de tokens nas últimas 12 semanas">${cells}</div>`;
  }

  let activeTab = 'overview';
  let state = { network: {}, settings: {}, asar: {} };
  let lastStateSig = '';
  let usageData = null;
  let usageLoading = false;
  let usageError = '';
  let themeCatalog = null;
  let themeSub = 'ascii'; // ascii | palettes | custom | wallpaper | prism
  let asciiSearch = '';
  let pluginCatalog = { plugins: [], registry_ok: true };
  let pluginQuery = '';
  let pluginCat = 'all';
  let logsData = null;
  let memoryData = { projects: [], active: { key: 'global', name: 'global', path: '', entries: [] }, max_entries: 25 };
  let providerData = { providers: [] };
  let memoryKey = '';
  let pluginRev = '';
  let agentsState = { agents: [], dir: '', error: '' };
  let agentForm = { id: '', name: '', description: '', mode: 'primary', prompt: '' };
  let skillsState = { skills: [], total: 0, installedCount: 0, targetDir: '', dir: '', zipAvailable: false, loaded: false, loading: false, error: '', query: '', filter: 'all', limit: 60 };
  let studioState = { format: 'docx', theme: 'dark', title: '', content: '', filename: '', busy: false, notice: '', error: '', file: null, loaded: false, extractNote: '' };
  let devState = { data: null, dir: '', loading: false, loaded: false, error: '', analysis: null, prompt: '', bugPrompt: '', dnaName: '', dnaNotes: '', tmLabel: '', errText: '', errCmd: '', errCode: '', bugTitle: '', bugNotes: '', bugLogs: '', ovTitle: '', ovPrompt: '', ovTest: '' };
  let filesState = { dir: '', files: [], max_upload_bytes: 20 * 1024 * 1024, loaded: false, error: '' };
  let uploadState = { active: false, cancelRequested: false, index: 0, total: 0, done: 0, name: '', loaded: 0, completedBytes: 0, totalBytes: 0, error: '' };
  let currentUploadXhr = null;
  let runtimeState = { loaded: false, loading: false, data: null, error: '' };
  let updateState = { loaded: false, loading: false, data: null, error: '' };
  let sidebarFabHidden = false;
  let updateStatusTimer = 0;
  const pluginCleanups = [];
  let pluginHubPlugins = [];
  let pluginPanels = [];
  let pluginSelected = '';
  let pluginRuntimeErrors = {};
  let pluginServerState = { id: '', loading: false, data: null, error: '' };
  let activePluginIdForRegister = '';
  let pluginPanelRevision = 0;
  let pluginPanelMountedKey = '';
  let pluginPanelCleanup = null;
  let pluginPanelHostEl = null;

  const fmtBytes = n => {
    n = Number(n || 0);
    if (n >= 1024 * 1024) return (n / (1024 * 1024)).toFixed(n >= 10 * 1024 * 1024 ? 0 : 1) + ' MB';
    if (n >= 1024) return (n / 1024).toFixed(n >= 10 * 1024 ? 0 : 1) + ' KB';
    return n + ' B';
  };
  const fmtWhen = ms => {
    const t = Number(ms || 0);
    if (!t) return '';
    const d = new Date(t);
    const now = new Date();
    if (d.toDateString() === now.toDateString()) return d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    const yesterday = new Date(now.getTime() - 86400000);
    if (d.toDateString() === yesterday.toDateString()) return 'Ontem';
    if (now.getTime() - t < 7 * 86400000) return d.toLocaleDateString('pt-BR', { weekday: 'short' });
    return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' });
  };
  function uploadPercent() {
    if (!uploadState.totalBytes) return 0;
    return Math.max(0, Math.min(100, Math.round(((uploadState.completedBytes + uploadState.loaded) / uploadState.totalBytes) * 100)));
  }
  function renderUploadBox() {
    if (!uploadState.active) return '';
    const pct = uploadPercent();
    return `
      <div class="kr-upload" id="krUploadBox">
        <div class="kr-upload-head">
          <span class="kr-upload-name" id="krUploadLabel">Enviando ${esc(uploadState.index + 1)}/${esc(uploadState.total)}: ${esc(uploadState.name)}</span>
          <span class="kr-sub" id="krUploadPct">${pct}% · ${esc(uploadState.done)}/${esc(uploadState.total)} concluído(s)</span>
        </div>
        <div class="kr-progress"><i id="krUploadBar" style="width:${pct}%"></i></div>
        <div class="kr-row">
          <span class="kr-sub">${uploadState.error ? esc(uploadState.error) : 'Mantenha o ZenCode aberto até terminar.'}</span>
          <button type="button" class="kr-btn danger" id="krUploadCancel">Cancelar upload</button>
        </div>
      </div>`;
  }
  function updateUploadUi() {
    const box = document.getElementById('krUploadBox');
    if (!box) {
      if (uploadState.active && !backdrop.hidden && activeTab === 'files') scheduleRender();
      return;
    }
    const pct = uploadPercent();
    const label = document.getElementById('krUploadLabel');
    const pctEl = document.getElementById('krUploadPct');
    const bar = document.getElementById('krUploadBar');
    const msg = box.querySelector('.kr-upload .kr-row .kr-sub') || box.querySelector('.kr-row .kr-sub');
    if (label) label.textContent = uploadState.active
      ? ('Enviando ' + (uploadState.index + 1) + '/' + uploadState.total + ': ' + uploadState.name)
      : 'Upload finalizado';
    if (pctEl) pctEl.textContent = pct + '% · ' + uploadState.done + '/' + uploadState.total + ' concluído(s)';
    if (bar) bar.style.width = pct + '%';
    if (msg && uploadState.error) msg.textContent = uploadState.error;
  }
  function cancelUpload() {
    if (!uploadState.active) return;
    uploadState.cancelRequested = true;
    try { if (currentUploadXhr) currentUploadXhr.abort(); } catch (e) {}
    updateUploadUi();
    toast('Cancelando upload…');
  }
  async function uploadOne(file) {
    const limit = Number(filesState.max_upload_bytes || 20 * 1024 * 1024);
    if (file.size > limit) throw new Error(file.name + ' excede ' + fmtBytes(limit) + '.');
    const url = new URL(BASE + '/api/files/upload', location.href);
    url.searchParams.set('name', file.name);
    const tok = window.__ZENCODE_TOKEN__;
    if (tok) url.searchParams.set('t', tok);
    return new Promise((resolve, reject) => {
      if (uploadState.cancelRequested) { reject(new Error('Upload cancelado.')); return; }
      const xhr = new XMLHttpRequest();
      currentUploadXhr = xhr;
      xhr.open('POST', url.toString(), true);
      xhr.setRequestHeader('Content-Type', 'application/octet-stream');
      xhr.upload.onprogress = ev => {
        if (!ev.lengthComputable) return;
        uploadState.loaded = Math.min(Number(ev.loaded || 0), Number(file.size || 0));
        updateUploadUi();
      };
      xhr.onload = () => {
        if (currentUploadXhr === xhr) currentUploadXhr = null;
        let data = {};
        try { data = JSON.parse(xhr.responseText || '{}'); } catch (e) {}
        if (xhr.status < 200 || xhr.status >= 300 || data.ok === false) {
          reject(new Error(data.error || data.message || ('Upload HTTP ' + xhr.status)));
          return;
        }
        if (Array.isArray(data.files)) filesState.files = data.files;
        filesState.loaded = true;
        resolve(data.file || { name: file.name, size: file.size });
      };
      xhr.onerror = () => {
        if (currentUploadXhr === xhr) currentUploadXhr = null;
        reject(new Error('Falha de rede no upload.'));
      };
      xhr.onabort = () => {
        if (currentUploadXhr === xhr) currentUploadXhr = null;
        reject(new Error('Upload cancelado.'));
      };
      xhr.ontimeout = () => {
        if (currentUploadXhr === xhr) currentUploadXhr = null;
        reject(new Error('Upload expirou.'));
      };
      xhr.send(file);
    });
  }
  async function uploadMany(list) {
    const files = Array.from(list || []);
    if (!files.length) return [];
    if (uploadState.active) {
      toast('Aguarde o upload atual terminar ou cancele.');
      return [];
    }
    const totalBytes = files.reduce((n, f) => n + Number(f.size || 0), 0);
    uploadState = {
      active: true, cancelRequested: false, index: 0, total: files.length, done: 0,
      name: files[0].name, loaded: 0, completedBytes: 0, totalBytes, error: '',
    };
    const saved = [];
    let interrupted = '';
    updateUploadUi();
    try {
      for (let i = 0; i < files.length; i++) {
        if (uploadState.cancelRequested) { interrupted = 'cancelado'; break; }
        uploadState.index = i;
        uploadState.name = files[i].name;
        uploadState.loaded = 0;
        updateUploadUi();
        try {
          saved.push(await uploadOne(files[i]));
          uploadState.completedBytes += Number(files[i].size || 0);
          uploadState.done = i + 1;
          uploadState.loaded = 0;
          updateUploadUi();
        } catch (e) {
          const msg = e && e.message ? e.message : String(e);
          if (uploadState.cancelRequested || /cancelado/i.test(msg)) {
            interrupted = 'cancelado';
          } else {
            interrupted = 'erro';
            uploadState.error = msg;
          }
          break;
        }
      }
    } finally {
      const wasActive = uploadState.active;
      uploadState.active = false;
      uploadState.cancelRequested = false;
      currentUploadXhr = null;
      if (wasActive) updateUploadUi();
    }
    if (interrupted === 'cancelado') {
      toast(saved.length ? ('Upload cancelado. ' + saved.length + ' arquivo(s) já enviado(s).') : 'Upload cancelado.');
    } else if (interrupted === 'erro') {
      toast('Upload interrompido: ' + (uploadState.error || 'erro'));
    } else {
      toast(saved.length + ' arquivo(s) enviado(s) para o workspace.');
    }
    return saved;
  }
  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(String(text || ''));
      toast('Caminho copiado.');
    } catch (e) {
      toast('Copie manualmente: ' + text);
    }
  }
  async function loadFiles() {
    try {
      const data = await api('/api/files');
      filesState = {
        dir: data.dir || '',
        files: Array.isArray(data.files) ? data.files : [],
        max_upload_bytes: Number(data.max_upload_bytes || 20 * 1024 * 1024),
        loaded: true,
        error: '',
      };
    } catch (e) {
      filesState.loaded = true;
      filesState.error = e && e.message ? e.message : 'Falha ao carregar arquivos.';
    }
    if (!backdrop.hidden && activeTab === 'files') scheduleRender();
  }
  async function loadRuntimeStatus() {
    if (!window.__zencodeMobile) return;
    runtimeState.loading = true;
    try {
      runtimeState.data = await mobileApi('/__zencode/runtime/status');
      runtimeState.error = '';
    } catch (e) {
      runtimeState.error = e && e.message ? e.message : 'Falha ao consultar o runtime.';
    }
    runtimeState.loading = false;
    runtimeState.loaded = true;
    if (!backdrop.hidden && activeTab === 'settings') scheduleRender();
  }
  async function restartRuntime() {
    try {
      const r = await mobileApi('/__zencode/runtime/restart', { method: 'POST' });
      toast(r.message || 'Reiniciando runtime…');
    } catch (e) {
      toast(e.message);
      return;
    }
    for (let i = 0; i < 25; i++) {
      await new Promise(resolve => setTimeout(resolve, 900));
      await loadRuntimeStatus();
      const d = runtimeState.data;
      if (d && d.ready && !d.restarting) { toast('Runtime reiniciado.'); return; }
    }
    toast('O runtime ainda está iniciando. Consulte o status novamente.');
  }
  async function loadUpdateInfo() {
    if (!window.__zencodeMobile) return;
    updateState.loading = true;
    updateState.error = '';
    if (!backdrop.hidden && activeTab === 'settings') scheduleRender();
    try {
      updateState.data = await mobileApi('/__zencode/update/check');
      updateState.error = (updateState.data && updateState.data.error) || '';
    } catch (e) {
      updateState.error = e && e.message ? e.message : 'Falha ao verificar atualização.';
    }
    updateState.loading = false;
    updateState.loaded = true;
    if (!backdrop.hidden && activeTab === 'settings') scheduleRender();
  }
  function startApkDownload(data) {
    if (!data || !data.url) { toast('Nenhum APK disponível para download.'); return; }
    const bridge = window.ZenCodeNative;
    if (!bridge || typeof bridge.downloadUpdate !== 'function') {
      api('/api/open-url', { method: 'POST', body: { url: data.url } })
        .catch(e => toast(e.message));
      return;
    }
    let res = '';
    try {
      res = bridge.downloadUpdate(data.url, data.version || data.latest || '', data.sha256 || '');
    } catch (e) {
      toast('Falha ao iniciar download: ' + (e && e.message ? e.message : e));
      return;
    }
    toast(res || 'Download da atualização iniciado.');
    clearInterval(updateStatusTimer);
    let ticks = 0;
    updateStatusTimer = setInterval(() => {
      ticks++;
      let st = '';
      try { st = bridge.getUpdateStatus ? bridge.getUpdateStatus() : ''; } catch (e) {}
      const el = document.getElementById('krUpdateStatus');
      if (el && st) el.textContent = st;
      if (ticks > 180) clearInterval(updateStatusTimer);
    }, 1000);
  }
  function applyFabPrefs() {
    const cfg = state.settings || {};
    fab.classList.toggle('kr-fab-compact', cfg.mobile_fab_compact === true);
    syncFabVisibility();
    applyFullAccessBanner();
  }
  function applyFullAccessBanner() {
    const active = window.__zencodeMobile === true && state.settings && state.settings.full_access === true;
    fullAccessBanner.hidden = !active;
    fullAccessBanner.classList.toggle('kr-min', !!fullAccessMinimized);
    fullAccessBanner.setAttribute('aria-expanded', fullAccessMinimized ? 'false' : 'true');
    const minBtn = fullAccessBanner.querySelector('#krFullAccessMin');
    if (minBtn) {
      minBtn.textContent = fullAccessMinimized ? '▸' : '−';
      minBtn.title = fullAccessMinimized ? 'Expandir aviso' : 'Minimizar aviso';
      minBtn.setAttribute('aria-label', minBtn.title);
    }
  }
  function syncFabVisibility() {
    const cfg = state.settings || {};
    fab.hidden = sidebarFabHidden || cfg.mobile_fab_visible === false;
    fab.setAttribute('aria-hidden', fab.hidden ? 'true' : 'false');
  }

  window.ZenCode = {
    version: VERSION,
    apiBase: BASE,
    toast,
    open(tab) { if (tab) activeTab = tab; openModal(); },
    isOpen() { return !backdrop.hidden; },
    close() { closeModal(); return true; },
    registerCleanup(fn) { if (typeof fn === 'function') pluginCleanups.push(fn); },
    registerPanel(panel) { registerPluginPanel(panel); },
    unregisterPanel(id) { unregisterPluginPanel(id); },
    openHub(pluginId) { openPluginHub(pluginId); },
    reload() { return syncPluginBundle(true); },
  };
  window.zencode = window.ZenCode;
  window.Kore = window.ZenCode;
  window.kore = window.ZenCode;

  // Mount "ZenCode" button right below "Ajuda" / "Help" in OpenCode's left home menu
  function mountSidebarButton() {
    let navBtn = document.getElementById('zencodeSidebarNavBtn');
    const candidates = Array.from(document.querySelectorAll('button, a, [role="button"]')).filter(el => {
      if (el.id === 'zencodeSidebarNavBtn' || el.closest('#zencodeBackdrop')) return false;
      const r = el.getBoundingClientRect();
      if (r.width < 36 || r.height < 16 || r.left > window.innerWidth * 0.6) return false;
      const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
      return txt === 'ajuda' || txt === 'help';
    });
    const anchor = candidates[0];
    if (anchor && anchor.parentElement) {
      if (!navBtn) {
        navBtn = document.createElement('button');
        navBtn.type = 'button';
        navBtn.id = 'zencodeSidebarNavBtn';
        navBtn.className = 'kr-nav-item';
        navBtn.innerHTML = '<span class="kr-nav-icon"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="5"/><path d="M9 8v8M15 8l-5 4 5 4"/></svg></span><span>ZenCode</span><span class="kr-nav-dot" id="krNavDot"></span>';
        navBtn.onclick = () => openModal(navBtn);
      }
      if (navBtn.previousElementSibling !== anchor) {
        anchor.insertAdjacentElement('afterend', navBtn);
      }
      sidebarFabHidden = true;
      syncFabVisibility();
    } else {
      if (navBtn && !navBtn.isConnected) navBtn = null;
      sidebarFabHidden = Boolean(navBtn && navBtn.isConnected && navBtn.getBoundingClientRect().width > 0);
      syncFabVisibility();
    }
    syncDots();
  }

  function syncDots() {
    const phase = (state.network && state.network.phase) || 'idle';
    const d1 = document.getElementById('krNavDot');
    const d2 = document.getElementById('krFabDot');
    if (d1) d1.dataset.phase = phase;
    if (d2) d2.dataset.phase = phase;
  }

  const limitSeenBySession = new Map();
  const limitFiredAt = new Map();
  const followedHandoffs = new Set();

  function activeSessionId() {
    const hay = (window.location.pathname || '') + (window.location.search || '') + (window.location.hash || '');
    const m = hay.match(/\/session\/(ses_[A-Za-z0-9]+)/);
    return m ? m[1] : '';
  }

  function navigateToSession(oldSid, newSid) {
    if (!newSid || oldSid === newSid) return false;
    const link = Array.from(document.querySelectorAll('a[href*="/session/"]'))
      .find(a => (a.getAttribute('href') || '').includes('/session/' + newSid));
    if (link) {
      try { link.click(); return true; } catch (e) {}
    }
    const curPath = window.location.pathname || '';
    if (oldSid && curPath.includes('/session/' + oldSid)) {
      const nextPath = curPath.replace('/session/' + oldSid, '/session/' + newSid);
      try {
        window.history.pushState(null, '', nextPath + (window.location.search || '') + (window.location.hash || ''));
        window.dispatchEvent(new PopStateEvent('popstate'));
        return true;
      } catch (e) {}
    }
    const hash = window.location.hash || '';
    if (oldSid && hash.includes('/session/' + oldSid)) {
      try {
        window.location.hash = hash.replace('/session/' + oldSid, '/session/' + newSid);
        return true;
      } catch (e) {}
    }
    return false;
  }

  function followSessionHandoff() {
    const curSid = activeSessionId();
    if (!curSid) return;
    const moves = (state.network && Array.isArray(state.network.recent_handoffs))
      ? state.network.recent_handoffs
      : [];
    const hit = moves.find(m => m && m.old === curSid && m.new && m.new !== curSid);
    if (!hit) return;
    const key = hit.old + '->' + hit.new;
    if (followedHandoffs.has(key)) return;
    if (navigateToSession(curSid, hit.new)) {
      followedHandoffs.add(key);
      toast('Novo IP ativo — conversa continuada automaticamente com todo o contexto ✓');
    }
  }

  function watchInlineFreeLimit() {
    const sid = activeSessionId();
    if (!sid) return;
    const net = state.network || {};
    if (net.rotating || net.auto_resume === false) return;
    const moves = Array.isArray(net.recent_handoffs) ? net.recent_handoffs : [];
    if (moves.some(m => m && m.old === sid)) {
      followSessionHandoff();
      return;
    }
    const root = document.querySelector('main') || document.body;
    if (!root) return;
    const raw = (root.innerText || '');
    const matches = raw.match(/mensagens gratuitas de hoje|serão redefinidas às|free usage limit reached|free messages for today/gi);
    const count = matches ? matches.length : 0;
    if (!limitSeenBySession.has(sid)) {
      limitSeenBySession.set(sid, count);
      return;
    }
    const prev = limitSeenBySession.get(sid) || 0;
    limitSeenBySession.set(sid, count);
    if (count <= prev) return;
    const now = Date.now();
    if (now - (limitFiredAt.get(sid) || 0) < 45000) return;
    limitFiredAt.set(sid, now);
    toast('Limite do OpenCode detectado — trocando IP e migrando contexto…');
    api('/api/rotate', { method: 'POST', body: { reason: 'ui-inline-free-limit', session_id: sid } })
      .then(() => { setTimeout(() => refresh(false).then(followSessionHandoff), 1800); })
      .catch(() => {});
  }

  function dismissFreeLimitModal() {
    if (state.settings && state.settings.auto_dismiss_modal === false) return;
    const dialogs = document.querySelectorAll('[role="dialog"], dialog, [data-component*="dialog"]');
    for (const dlg of dialogs) {
      if (!dlg || dlg.closest('#zencodeBackdrop') || dlg.dataset.krDismissed === '1') continue;
      const r = dlg.getBoundingClientRect();
      if (r.width < 120 || r.height < 80) continue;
      const txt = (dlg.innerText || dlg.textContent || '').toLowerCase();
      if ((txt.includes('free limit reached') || txt.includes('free messages reset')
           || txt.includes('free messages for today') || txt.includes('mensagens gratuitas de hoje')
           || txt.includes('serão redefinidas'))
          && (txt.includes('opencode go') || txt.includes('subscribe') || txt.includes("don't show again"))) {
        const btns = Array.from(dlg.querySelectorAll('button, [role="button"]'));
        const target = btns.find(b => (b.innerText || '').toLowerCase().includes("don't show again"))
          || btns.find(b => ['×', '✕', 'x'].includes((b.innerText || '').trim().toLowerCase()) || (b.getAttribute('aria-label') || '').toLowerCase().includes('close'));
        if (target) {
          dlg.dataset.krDismissed = '1';
          try { target.click(); } catch (e) {}
        }
      }
    }
  }

  function pluginInstalled() {
    return Array.isArray(pluginHubPlugins) ? pluginHubPlugins : [];
  }

  function registerPluginPanel(panel) {
    if (!panel || typeof panel !== 'object') return;
    const id = String(panel.id || activePluginIdForRegister || 'panel').trim();
    const pluginId = String(panel.pluginId || activePluginIdForRegister || id).trim();
    if (!id || !pluginId) return;
    const installed = pluginInstalled();
    if (installed.length && !installed.some(p => p.id === pluginId && p.enabled !== false)) return;
    pluginPanelRevision++;
    pluginPanels = pluginPanels.filter(p => p.id !== id);
    pluginPanels.push({
      id, pluginId,
      title: String(panel.title || id),
      subtitle: panel.subtitle ? String(panel.subtitle) : '',
      badge: panel.badge ? String(panel.badge) : '',
      render: typeof panel.render === 'function' ? panel.render : null,
      onOpen: typeof panel.onOpen === 'function' ? panel.onOpen : null,
      rev: pluginPanelRevision,
    });
    if (!backdrop.hidden && activeTab === 'plugins') scheduleRender();
  }

  function unregisterPluginPanel(id) {
    const sid = String(id || '').trim();
    if (!sid) return;
    pluginPanels = pluginPanels.filter(p => p.id !== sid);
    if (!backdrop.hidden && activeTab === 'plugins') scheduleRender();
  }

  function openPluginHub(pluginId) {
    const pid = String(pluginId || '').trim();
    const installed = pluginInstalled();
    if (pid && (!installed.length || installed.some(p => p.id === pid && p.enabled !== false))) pluginSelected = pid;
    activeTab = 'plugins';
    if (backdrop.hidden) openModal();
    else { loadPlugins(false); scheduleRender(); }
  }

  function pluginChoiceId() {
    const installed = pluginInstalled();
    if (!installed.length) return '';
    if (pluginSelected && installed.some(p => p.id === pluginSelected)) return pluginSelected;
    const enabled = installed.filter(p => p.enabled !== false);
    const withPanel = enabled.find(p => pluginPanels.some(pl => pl.pluginId === p.id));
    if (withPanel) return withPanel.id;
    return (enabled[0] || installed[0]).id;
  }

  function pluginPanelFor(choiceId) {
    const pid = String(choiceId || '').trim();
    if (!pid) return null;
    const installed = pluginInstalled();
    if (installed.length && !installed.some(p => p.id === pid && p.enabled !== false)) return null;
    return pluginPanels.find(p => p.pluginId === pid) || pluginPanels.find(p => p.id === pid) || null;
  }

  function teardownPluginPanel() {
    if (pluginPanelCleanup) { try { pluginPanelCleanup(); } catch (e) {} pluginPanelCleanup = null; }
    pluginPanelMountedKey = '';
    if (pluginPanelHostEl) pluginPanelHostEl.innerHTML = '';
  }

  function mountPluginPanel() {
    if (!pluginPanelHostEl) {
      pluginPanelHostEl = document.createElement('div');
      pluginPanelHostEl.className = 'kr-plugin-canvas';
    }
    const body = backdrop.querySelector('#krBody');
    const slot = body && body.querySelector('#krPluginMountSlot');
    const panel = pluginPanelFor(pluginChoiceId());
    const key = panel ? (pluginRev + '|' + panel.pluginId + '|' + panel.id + '|' + panel.rev) : '';
    if (key !== pluginPanelMountedKey) {
      teardownPluginPanel();
      pluginPanelMountedKey = key;
      if (panel && panel.render) {
        try {
          pluginPanelHostEl.innerHTML = '';
          const done = panel.render(pluginPanelHostEl);
          if (typeof done === 'function') pluginPanelCleanup = done;
        } catch (err) {
          pluginPanelHostEl.innerHTML = '';
          const p = document.createElement('p');
          p.className = 'kr-sub';
          p.textContent = 'Erro ao renderizar painel do plugin: ' + (err && err.message ? err.message : String(err));
          pluginPanelHostEl.appendChild(p);
        }
      }
    }
    if (slot && panel && panel.render) { slot.innerHTML = ''; slot.appendChild(pluginPanelHostEl); }
  }

  function bytesToBase64(bytes) {
    let binary = '';
    const step = 0x8000;
    for (let i = 0; i < bytes.length; i += step) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + step));
    }
    return btoa(binary);
  }

  async function saveBlobViaNative(blob, filename) {
    const bridge = window.ZenCodeNative;
    if (!bridge || typeof bridge.beginBlobDownload !== 'function') throw new Error('Ponte de download indisponível.');
    const started = String(bridge.beginBlobDownload(filename || 'zencode-download', blob.type || 'application/octet-stream'));
    if (!started.startsWith('OK:')) throw new Error(started.replace(/^ERR:/, ''));
    let finished = false;
    try {
      const chunkSize = 256 * 1024;
      const push = slice => {
        const res = String(bridge.appendBlobChunk(bytesToBase64(slice)));
        if (!res.startsWith('OK:')) throw new Error(res.replace(/^ERR:/, ''));
      };
      let carry = new Uint8Array(0);
      if (blob.stream && typeof blob.stream === 'function') {
        const reader = blob.stream().getReader();
        for (;;) {
          const step = await reader.read();
          if (step.done) break;
          const value = step.value;
          if (!value || !value.length) continue;
          const merged = new Uint8Array(carry.length + value.length);
          merged.set(carry); merged.set(value, carry.length);
          let offset = 0;
          while (merged.length - offset >= chunkSize) { push(merged.subarray(offset, offset + chunkSize)); offset += chunkSize; }
          carry = merged.subarray(offset);
        }
      } else {
        const buf = new Uint8Array(await blob.arrayBuffer());
        for (let offset = 0; offset < buf.length; offset += chunkSize) push(buf.subarray(offset, offset + chunkSize));
      }
      if (carry.length) push(carry);
      const ended = String(bridge.finishBlobDownload());
      if (!ended.startsWith('OK:')) throw new Error(ended.replace(/^ERR:/, ''));
      finished = true;
    } finally {
      if (!finished && typeof bridge.cancelBlobDownload === 'function') {
        try { bridge.cancelBlobDownload(); } catch (e) {}
      }
    }
  }

  async function saveBlobViaNativeFetch(href, filename) {
    try {
      const res = await fetch(href);
      if (!res.ok) throw new Error('HTTP ' + res.status);
      await saveBlobViaNative(await res.blob(), filename);
      toast('Download salvo em Downloads: ' + filename);
    } catch (err) {
      toast('Falha ao salvar download: ' + (err && err.message ? err.message : String(err)));
    }
  }

  document.addEventListener('click', e => {
    const anchor = e.target && e.target.closest ? e.target.closest('a[download]') : null;
    if (!anchor) return;
    const href = anchor.href || anchor.getAttribute('href') || '';
    if (!href.startsWith('blob:')) return;
    const bridge = window.ZenCodeNative;
    if (!bridge || typeof bridge.beginBlobDownload !== 'function') return;
    e.preventDefault();
    e.stopPropagation();
    saveBlobViaNativeFetch(href, anchor.getAttribute('download') || 'zencode-download');
  }, true);

  function makePluginSdk(pluginId) {
    return Object.assign({}, window.ZenCode, {
      registerPanel(panel) {
        registerPluginPanel(Object.assign({}, panel || {}, {
          pluginId: (panel && panel.pluginId) || pluginId,
          id: (panel && panel.id) || pluginId,
        }));
      },
      unregisterPanel(id) { unregisterPluginPanel(id); },
      openHub(id) { openPluginHub(id || pluginId); },
      reload() { return syncPluginBundle(true); },
      registerCleanup(fn) { if (typeof fn === 'function') pluginCleanups.push(fn); },
    });
  }

  async function syncPluginBundle(force = false) {
    try {
      const b = await api('/api/plugins/bundle');
      if (!force && b.revision === pluginRev) return;
      pluginRev = b.revision;
      pluginHubPlugins = Array.isArray(b.plugins) ? b.plugins : [];
      pluginRuntimeErrors = {};
      pluginPanels = [];
      pluginSelected = '';
      teardownPluginPanel();
      while (pluginCleanups.length) { try { pluginCleanups.pop()(); } catch (e) {} }
      let pStyle = document.getElementById('zencode-plugins-style');
      if (!pStyle) { pStyle = document.createElement('style'); pStyle.id = 'zencode-plugins-style'; document.head.appendChild(pStyle); }
      pStyle.textContent = b.css || '';
      for (const item of (b.scripts || [])) {
        const perms = new Set(Array.isArray(item.permissions) ? item.permissions : ['ui.inject']);
        const auditBlock = (permission, detail) => {
          try { api('/api/plugins/audit', { method: 'POST', body: { id: item.id, plugin_id: item.id, permission, detail } }).catch(() => {}); } catch (e) {}
        };
        const mediatedFetch = (input, init) => {
          const url = typeof input === 'string' ? input : (input && input.url ? input.url : String(input || ''));
          if (!perms.has('ui.network') && !url.startsWith(BASE)) {
            auditBlock('ui.network', 'fetch blocked: ' + url.slice(0, 140));
            return Promise.reject(new Error('[ZenCode] Plugin "' + item.id + '" não possui permissão ui.network.'));
          }
          return window.fetch(input, init);
        };
        const OrigXHR = window.XMLHttpRequest;
        const MediatedXHR = function() {
          const xhr = new OrigXHR();
          const origOpen = xhr.open.bind(xhr);
          xhr.open = function(method, url) {
            const sUrl = String(url || '');
            if (!perms.has('ui.network') && !sUrl.startsWith(BASE)) {
              auditBlock('ui.network', 'XHR blocked: ' + sUrl.slice(0, 140));
              throw new Error('[ZenCode] Plugin "' + item.id + '" não possui permissão ui.network.');
            }
            return origOpen.apply(this, arguments);
          };
          return xhr;
        };
        const mediatedStorage = perms.has('storage.read') ? window.localStorage : {
          getItem(k) { auditBlock('storage.read', 'localStorage.getItem blocked: ' + k); return null; },
          key() { auditBlock('storage.read', 'localStorage.key blocked'); return null; },
          setItem(k, v) { window.localStorage.setItem('zencode.pl.' + item.id + '.' + k, v); },
          removeItem(k) { window.localStorage.removeItem('zencode.pl.' + item.id + '.' + k); },
          get length() { return 0; },
        };
        const scopedSdk = makePluginSdk(item.id);
        activePluginIdForRegister = item.id;
        try {
          new Function('zencode', 'kore', 'Kore', 'fetch', 'XMLHttpRequest', 'localStorage', item.js)(
            scopedSdk, scopedSdk, scopedSdk, mediatedFetch, MediatedXHR, mediatedStorage
          );
        } catch (err) {
          const msg = err && err.message ? err.message : String(err);
          pluginRuntimeErrors[item.id] = msg;
          console.error('[ZenCode plugin]', item.id, err);
        } finally {
          activePluginIdForRegister = '';
        }
      }
      if (pluginHubPlugins.length) {
        pluginPanels = pluginPanels.filter(p => pluginHubPlugins.some(pl => pl.id === p.pluginId && pl.enabled !== false));
      }
      if (!backdrop.hidden && activeTab === 'plugins') scheduleRender();
    } catch (e) {}
  }

  async function loadPluginServer(id) {
    const pid = String(id || '').trim();
    if (!pid) return;
    pluginServerState = { id: pid, loading: true, data: null, error: '' };
    try {
      const data = await api('/api/plugins/server?id=' + encodeURIComponent(pid));
      if (pluginServerState.id === pid) pluginServerState = { id: pid, loading: false, data, error: '' };
    } catch (e) {
      if (pluginServerState.id === pid) pluginServerState = { id: pid, loading: false, data: null, error: e.message };
    }
    if (!backdrop.hidden && activeTab === 'plugins') scheduleRender();
  }

  const TITLES = {
    overview: ['Visão geral', 'Conexão protegida, uso de tokens e status do motor de limite.'],
    usage: ['Uso & Tokens', 'Quantidade utilizada, cache, velocidade e histórico por modelo.'],
    files: ['Arquivos', 'Envie arquivos para o workspace do ZenCode e use-os nas conversas.'],
    network: ['Conexão & Limite', 'WARP isolado, Tor portátil, Proxy customizado, VPN e logs do Guard.'],
    themes: ['Aparência & Temas', 'Cenas ASCII animadas, paletas, tema customizado, wallpaper e mascotes.'],
    plugins: ['Plugins (Vercel)', 'Instale extensões da comunidade publicadas em kore-plugins.vercel.app.'],
    settings: ['Configurações', 'Preferências, conexão, aparência, backups e plugins do ZenCode.'],
    agents: ['Agentes', 'Crie novos agentes com nome e prompt.md, salvos dentro do APK e visíveis no OpenCode.'],
    skills: ['Skills', 'Instale skills offline no OpenCode sem depender da internet.'],
    studio: ['Code Studio', 'Gere DOCX, PPTX, XLSX, PDF e HTML no aparelho e extraia texto de documentos.'],
    dev: ['Code Dev', 'Project DNA, Time Machine local, Autofix de erros, gravação de bugs e Modo Madrugada.'],
  };


  const scrollByTab = Object.create(null);
  let renderQueued = false;
  function scheduleRender() {
    if (renderQueued || backdrop.hidden) return;
    renderQueued = true;
    requestAnimationFrame(() => { renderQueued = false; render(); });
  }

  function render() {
    // All layout reads happen before any write in this frame (web.dev: avoid reflow).
    const body = backdrop.querySelector('#krBody');
    const prevTab = body.dataset.tab || '';
    const scrollNow = body.scrollTop;
    const focused = document.activeElement && document.activeElement.closest && document.activeElement.closest('#krBody')
      ? document.activeElement.id : '';
    if (prevTab && prevTab !== activeTab) scrollByTab[prevTab] = scrollNow;
    const keepScroll = prevTab === activeTab ? scrollNow : (scrollByTab[activeTab] || 0);
    const setBody = html => {
      body.innerHTML = html;
      body.dataset.tab = activeTab;
      body.scrollTop = keepScroll;
      backdrop.querySelector('.kr-modal').setAttribute('aria-labelledby', 'krTab-' + activeTab);
      if (focused) {
        const again = body.querySelector('#' + focused);
        if (again) again.focus({ preventScroll: true });
      }
    };
    const net = state.network || {};
    const cfg = state.settings || {};
    const asar = state.asar || {};
    syncDots();
    const sideSt = backdrop.querySelector('#krSideStatus');
    if (sideSt) sideSt.textContent = (net.guard_running ? 'Guard ativo' : 'Guard parado') + ' · ' + String(net.mode || 'warp').toUpperCase();
    backdrop.querySelectorAll('.kr-side-btn').forEach(b => b.setAttribute('aria-selected', String(b.dataset.tab === activeTab)));
    const [t, sub] = TITLES[activeTab] || TITLES.overview;
    backdrop.querySelector('#krTitle').textContent = t;
    backdrop.querySelector('#krSubtitle').textContent = sub;

    if (activeTab === 'overview') {
      const totals = (usageData && usageData.totals) || {};
      setBody(`
        <div class="kr-grid-3">
          <div class="kr-card">
            <span class="kr-sub">IP de saída (${esc(String(net.mode || 'warp').toUpperCase())})</span>
            <div class="kr-mono" style="font-size:13px;word-break:break-all">${esc(net.public_ip || 'Verificando…')}</div>
            <span class="kr-sub">${net.proxy_running ? 'Proxy :41987 ativo ✓' : 'Proxy :41987 parado'}</span>
          </div>
          <div class="kr-card">
            <span class="kr-sub">Trocas de IP</span>
            <div class="kr-stat">${Number(net.hops || 0)}</div>
            <span class="kr-sub">${net.guard_running ? 'Guard monitorando limites ✓' : 'Guard inativo'}</span>
          </div>
          <div class="kr-card">
            <span class="kr-sub">Tokens no OpenCode</span>
            <div class="kr-stat">${fmtTok(totals.total || 0)}</div>
            <span class="kr-sub">Hoje: ${fmtTok(totals.today_tokens || 0)} · Semana: ${fmtTok(totals.week_tokens || 0)} · Cache: ${Number(totals.cache_hit_pct || 0)}%</span>
            <button type="button" class="kr-btn" id="krGoUsage" style="align-self:flex-start">Ver uso &amp; tokens →</button>
          </div>
        </div>
        <div class="kr-card">
          <div class="kr-row">
            <div>
              <h3>Ações rápidas</h3>
              <p class="kr-sub">${esc(net.last_message || 'Pronto.')}</p>
            </div>
            <div class="kr-row" style="gap:8px">
              <button type="button" class="kr-btn" id="krOvContinue" ${activeSessionId() ? '' : 'disabled'} title="Cria uma nova conversa com todo o contexto desta, sem trocar de IP">Continuar em novo chat</button>
              <button type="button" class="kr-btn primary" id="krOvRotate" ${net.rotating ? 'disabled' : ''}>${net.rotating ? 'Trocando IP…' : 'Trocar IP agora'}</button>
              <button type="button" class="kr-btn" id="krOvRefresh">Atualizar</button>
            </div>
          </div>
        </div>
        <div class="kr-grid-2">
          <div class="kr-card">
            <h3>Aparência atual</h3>
            <p class="kr-sub">Tema ativo: <strong style="color:var(--kr-text)">${esc((themeCatalog && themeCatalog.selected) || 'ascii:galaxy')}</strong></p>
            <button type="button" class="kr-btn" id="krGoThemes">Personalizar temas &amp; ASCII →</button>
          </div>
          <div class="kr-card">
            <h3>Ecossistema de Plugins</h3>
            <p class="kr-sub">${(pluginCatalog.plugins || []).filter(p => p.installed).length} instalado(s) · Registry ${pluginCatalog.registry_ok ? 'online ✓' : 'offline'}</p>
            <button type="button" class="kr-btn" id="krGoPlugins">Explorar plugins →</button>
          </div>
        </div>
      `);
      body.querySelector('#krOvRotate').onclick = async () => {
        toast('Trocando IP…');
        try { const r = await api('/api/rotate', { method: 'POST', body: {} }); toast(r.message || 'IP atualizado.'); }
        catch (e) { toast(e.message); }
        await refresh(true);
      };
      body.querySelector('#krOvContinue').onclick = async () => {
        const sid = activeSessionId();
        if (!sid) { toast('Abra uma conversa para continuar em outro chat.'); return; }
        const contBtn = body.querySelector('#krOvContinue');
        contBtn.disabled = true; contBtn.textContent = 'Continuando…';
        toast('Criando novo chat com o contexto desta conversa…');
        try {
          const r = await api('/api/handoff/continue', { method: 'POST', body: { session_id: sid } });
          const oldSid = r.old_session_id || sid, newSid = r.new_session_id || '';
          toast(r.message || 'Nova conversa criada.');
          if (newSid && newSid !== oldSid) {
            const key = oldSid + '->' + newSid;
            followedHandoffs.add(key);
            const open = () => navigateToSession(oldSid, newSid);
            if (open()) return;
            await refresh(false);
            if (open()) return;
            setTimeout(() => { refresh(false).then(open); }, 1500);
            return;
          }
        } catch (e) { toast(e.message); }
        const again = body.querySelector('#krOvContinue') || contBtn;
        if (again && again.isConnected) { again.disabled = !activeSessionId(); again.textContent = 'Continuar em novo chat'; }
      };
      body.querySelector('#krOvRefresh').onclick = () => { refresh(true); loadUsage(true); };
      body.querySelector('#krGoUsage').onclick = () => { activeTab = 'usage'; loadUsage(false); scheduleRender(); };
      body.querySelector('#krGoThemes').onclick = () => { activeTab = 'themes'; loadThemes(); scheduleRender(); };
      body.querySelector('#krGoPlugins').onclick = () => { activeTab = 'plugins'; loadPlugins(false); scheduleRender(); };
      return;
    }

    if (activeTab === 'usage') {
      const u = usageData || {};
      const t = u.totals || {};
      const sk = u.streak || {};
      const refreshBtn = `<button type="button" class="kr-btn" id="krUsageRefresh" ${usageLoading ? 'disabled' : ''}>${usageLoading ? 'Atualizando…' : 'Atualizar tokens'}</button>`;
      if (!u.available) {
        setBody(`
          <div class="kr-card">
            <h3>Uso &amp; Tokens</h3>
            <p class="kr-sub">${esc(usageLoading ? 'Lendo o histórico de tokens do OpenCode…' : (usageError || u.note || 'Sem dados de tokens ainda. Converse com o OpenCode para gerar estatísticas.'))}</p>
            ${refreshBtn}
          </div>
        `);
        body.querySelector('#krUsageRefresh').onclick = () => loadUsage(true);
        return;
      }
      const tile = (label, value) => `<div class="kr-ut"><span class="kr-sub">${label}</span><b>${value}</b></div>`;
      const models = Array.isArray(u.models) ? u.models : [];
      const modelHtml = models.length ? models.map(m => {
        const pct = Math.max(2, Math.min(100, Number(m.pct) || 0));
        const prov = m.provider ? esc(m.provider) + ' · ' : '';
        const speed = Number(m.avg_tps) ? ' · ' + Number(m.avg_tps) + ' tok/s' : '';
        return `<div class="kr-um">
          <div class="kr-um-top"><strong title="${esc(m.id)}">${esc(m.id)}</strong><span>${fmtTok(m.total)} · ${Number(m.pct || 0)}%</span></div>
          <div class="kr-progress" aria-hidden="true"><i style="width:${pct}%"></i></div>
          <div class="kr-um-sub">${prov}Entrada ${fmtTok(m.input)} · Saída ${fmtTok(m.output)} · Raciocínio ${fmtTok(m.reasoning)} · Cache ${fmtTok(m.cache_read)} (${Number(m.cache_hit_pct || 0)}%) · ${Number(m.messages || 0)} respostas${speed}</div>
        </div>`;
      }).join('') : '<p class="kr-empty">Nenhuma resposta com tokens registrada.</p>';
      setBody(`
        <div class="kr-card">
          <div class="kr-row">
            <div>
              <span class="kr-sub">Total de tokens processados</span>
              <div class="kr-stat">${fmtTok(t.total || 0)}</div>
              <p class="kr-sub">Equivale a ${Number(t.books || 0)} livros escritos · Cache hit ${Number(t.cache_hit_pct || 0)}% · ${Number(t.avg_tps || 0)} tok/s · TTFT ${Number(t.avg_ttft_ms || 0)}ms</p>
              <p class="kr-sub">Sequência atual: ${Number(sk.current || 0)} dia(s) · Recorde: ${Number(sk.best || 0)} · Dias ativos: ${Number(sk.active_days || 0)}</p>
            </div>
            ${refreshBtn}
          </div>
        </div>
        ${usageError ? `<div class="kr-card"><p class="kr-sub">${esc(usageError)}</p></div>` : ''}
        <div class="kr-usage-tiles">
          ${tile('Hoje', fmtTok(t.today_tokens || 0))}
          ${tile('Últimos 7 dias', fmtTok(t.week_tokens || 0))}
          ${tile('Entrada', fmtTok(t.input || 0))}
          ${tile('Saída', fmtTok(t.output || 0))}
          ${tile('Raciocínio', fmtTok(t.reasoning || 0))}
          ${tile('Cache lido', fmtTok(t.cache_read || 0))}
          ${tile('Cache escrito', fmtTok(t.cache_write || 0))}
          ${tile('Sessões', fmtNum(t.sessions || 0))}
          ${tile('Respostas', fmtNum(t.messages || 0))}
          ${tile('Cache hit', Number(t.cache_hit_pct || 0) + '%')}
        </div>
        <div class="kr-card">
          <div class="kr-row"><h3>Atividade das últimas 12 semanas</h3><span class="kr-sub">Cada quadrado é um dia</span></div>
          ${usageHeatHtml(u.heatmap)}
          <p class="kr-sub">Menos intenso → mais tokens processados no dia.</p>
        </div>
        <div class="kr-card">
          <div class="kr-row"><h3>Uso por modelo</h3><span class="kr-sub">${models.length} modelo(s) · ${fmtTok(t.total || 0)} tokens</span></div>
          ${modelHtml}
        </div>
      `);
      body.querySelector('#krUsageRefresh').onclick = () => loadUsage(true);
      return;
    }

    if (activeTab === 'network') {
      const mode = net.mode || 'warp';
      const scope = net.warp_scope || 'isolated';
      const gw = state.gateway || {};
      const gstats = gw.stats || {};
      const we = state.warp_embedded || {};
      const weErr = we.last_error ? String(we.last_error).slice(0, 120) : '';
      const weStatusLabel = we.ready ? 'ready' : (weErr ? 'erro' : 'parado');
      const weBackend = String(cfg.warp_backend || we.backend || 'auto');
      const ae = state.warp_aether || {};
      const aeErr = ae.last_error ? String(ae.last_error).slice(0, 120) : '';
      const aeStatusLabel = ae.ready ? 'ready' : (aeErr ? 'erro' : 'parado');
      const aeMode = String(cfg.aether_mode || 'auto');
      const aeNoize = String(cfg.aether_noize || ae.noize || 'balanced');
      const mem = memoryData || { projects: [], active: { key: 'global', name: 'global', entries: [] }, max_entries: 25 };
      const memActive = mem.active || { key: 'global', name: 'global', entries: [] };
      const memEntries = Array.isArray(memActive.entries) ? memActive.entries : [];
      const memMax = Number(mem.max_entries || cfg.memory_max_entries || 25);
      const memProjects = Array.isArray(mem.projects) && mem.projects.length
        ? mem.projects
        : [{ key: memActive.key || 'global', name: memActive.name || 'global', count: memEntries.length }];
      const guardTail = (logsData && logsData.guard && logsData.guard.length) ? logsData.guard.join('\n') : 'Sem registros recentes no guard.log.';
      const providerList = (providerData.providers || []);
      const providerCards = providerList.length ? providerList.map(p => `
        <div class="kr-card">
          <div class="kr-row"><h3>${esc(p.name || p.id)}</h3><span class="kr-tag">${esc(p.key_mode || 'missing')} · ${esc((p.models || []).length)} modelos</span></div>
          <p class="kr-sub">ID <span class="kr-mono">${esc(p.id)}</span> · ${esc((p.models || []).join(', '))}</p>
          <div class="kr-row" style="gap:8px;justify-content:flex-start">
            <button type="button" class="kr-btn danger" data-provider-clear="${esc(p.id)}">Remover chave</button>
            <button type="button" class="kr-btn" data-provider-test="${esc(p.id)}">Testar endpoint</button>
          </div>
        </div>`).join('') : `<div class="kr-card"><p class="kr-sub">Nenhum provider registrado. ${window.__zencodeMobile ? 'Configure um provider no ZenCode.' : 'Edite <span class="kr-mono">~/.local/share/ZenCode/providers.json</span>.'}</p></div>`;
      setBody(`
        <div class="kr-card">
          <div class="kr-row"><h3>Modo de saída</h3><span class="kr-mono">${esc(net.public_ip || '—')}</span></div>
          <div class="kr-seg" id="krModes">
            <button type="button" data-mode="warp" aria-pressed="${mode === 'warp' || mode === 'clean'}">Cloudflare WARP</button>
            <button type="button" data-mode="tor" aria-pressed="${mode === 'tor'}">Tor portátil</button>
            <button type="button" data-mode="custom" aria-pressed="${mode === 'custom'}">Proxy próprio</button>
            <button type="button" data-mode="vpn" aria-pressed="${mode === 'vpn'}">Minha VPN</button>
          </div>
          ${(mode === 'warp' || mode === 'clean') ? `
          <div class="kr-row">
            <div><div class="kr-label">Escopo do WARP</div><p class="kr-sub">"Só OpenCode" mantém jogos e navegador na sua rede normal.</p></div>
            <div class="kr-seg" id="krScope" style="width:230px">
              <button type="button" data-scope="isolated" aria-pressed="${scope === 'isolated'}">Só OpenCode</button>
              <button type="button" data-scope="system" aria-pressed="${scope !== 'isolated'}">PC inteiro</button>
            </div>
          </div>` : ''}
          ${mode === 'custom' ? `
          <div class="kr-row">
            <input class="kr-input" id="krCustomProxy" placeholder="host:porta (ex: 127.0.0.1:10808)" value="${esc(net.custom_proxy || '')}">
            <button type="button" class="kr-btn" id="krSaveProxy">Salvar proxy</button>
          </div>` : ''}
          <div class="kr-row" style="gap:8px">
            <button type="button" class="kr-btn primary" id="krNetRotate" ${net.rotating ? 'disabled' : ''}>${net.rotating ? 'Rotacionando…' : 'Trocar IP agora'}</button>
            ${(mode === 'warp' || mode === 'clean') ? `<button type="button" class="kr-btn" id="krHeal" ${net.healing ? 'disabled' : ''}>${net.healing ? 'Buscando endpoint…' : 'Desbloquear WARP'}</button>` : ''}
            <button type="button" class="kr-btn" id="krReloadLogs">Atualizar logs</button>
          </div>
        </div>
        <div class="kr-card">
          <div class="kr-row">
            <h3>WARP embutido</h3>
            <span class="kr-tag">${esc(weStatusLabel)}${we.usque_pid ? ' · PID ' + esc(we.usque_pid) : ''}</span>
          </div>
          <p class="kr-sub">Status: <span class="kr-mono">${esc(weStatusLabel)}</span> · Relay :${esc(we.relay_port || 41992)} · Binário: ${we.binary_ok ? 'OK ✓' : 'ausente'}${weErr ? ' · ' + esc(weErr) : ''}</p>
          <div class="kr-row">
            <span>Backend WARP</span>
            <select class="kr-select" data-cfg="warp_backend" style="width:210px">
              <option value="auto" ${weBackend === 'auto' ? 'selected' : ''}>auto (Aether → CLI → usque)</option>
              <option value="aether" ${weBackend === 'aether' ? 'selected' : ''}>aether (multi-hop)</option>
              <option value="cli" ${weBackend === 'cli' ? 'selected' : ''}>cli (warp-cli)</option>
              <option value="embedded" ${weBackend === 'embedded' ? 'selected' : ''}>embedded (usque)</option>
            </select>
          </div>
          <div class="kr-row">
            <span>Usar HTTP/2 no WARP embutido</span>
            <input class="kr-switch" type="checkbox" data-cfg="warp_embedded_http2" ${cfg.warp_embedded_http2 !== false ? 'checked' : ''}>
          </div>
          <div class="kr-row" style="gap:8px;justify-content:flex-start">
            <button type="button" class="kr-btn primary" id="krWeStart">Iniciar</button>
            <button type="button" class="kr-btn" id="krWeStop">Parar</button>
            <button type="button" class="kr-btn" id="krWeRotate">Rotacionar</button>
          </div>
        </div>
        <div class="kr-card">
          <div class="kr-row">
            <h3>Aether WARP (Multi-hop user-space)</h3>
            <span class="kr-tag">${esc(aeStatusLabel)}${ae.tier ? ' · ' + esc(ae.tier) : ''}${ae.aether_pid ? ' · PID ' + esc(ae.aether_pid) : ''}</span>
          </div>
          <p class="kr-sub">Relay :${esc(ae.relay_port || 41994)} · Slot #${esc(ae.slot || 0)} · Binário: ${ae.binary_ok ? 'OK ✓' : 'ausente'}${aeErr ? ' · ' + esc(aeErr) : ''}</p>
          <div class="kr-row">
            <span>Escalonamento Aether</span>
            <select class="kr-select" data-cfg="aether_mode" style="width:210px">
              <option value="auto" ${aeMode === 'auto' ? 'selected' : ''}>auto (masque → mim → gool → tor)</option>
              <option value="masque" ${aeMode === 'masque' ? 'selected' : ''}>masque (1 salto)</option>
              <option value="mim" ${aeMode === 'mim' ? 'selected' : ''}>mim (MASQUE-in-MASQUE)</option>
              <option value="gool" ${aeMode === 'gool' ? 'selected' : ''}>gool (WG sobre MASQUE)</option>
              <option value="tor" ${aeMode === 'tor' ? 'selected' : ''}>tor (Tor dentro do WARP)</option>
            </select>
          </div>
          <div class="kr-row">
            <span>Ofuscação de handshake (--noize)</span>
            <select class="kr-select" data-cfg="aether_noize" style="width:160px">
              <option value="off" ${aeNoize === 'off' ? 'selected' : ''}>off</option>
              <option value="light" ${aeNoize === 'light' ? 'selected' : ''}>light</option>
              <option value="firewall" ${aeNoize === 'firewall' ? 'selected' : ''}>firewall</option>
              <option value="balanced" ${aeNoize === 'balanced' ? 'selected' : ''}>balanced</option>
              <option value="gfw" ${aeNoize === 'gfw' ? 'selected' : ''}>gfw</option>
              <option value="aggressive" ${aeNoize === 'aggressive' ? 'selected' : ''}>aggressive</option>
            </select>
          </div>
          <div class="kr-row">
            <span>Forçar HTTP/2 sobre TCP 443 (--h2)</span>
            <input class="kr-switch" type="checkbox" data-cfg="aether_h2" ${cfg.aether_h2 ? 'checked' : ''}>
          </div>
          <div class="kr-row" style="gap:8px;justify-content:flex-start">
            <button type="button" class="kr-btn primary" id="krAeStart">Iniciar Aether</button>
            <button type="button" class="kr-btn" id="krAeStop">Parar</button>
            <button type="button" class="kr-btn" id="krAeRotate">Escalar / Rotacionar</button>
          </div>
        </div>
        <div class="kr-card">
          <div class="kr-row">
            <div>
              <h3>Gateway ZenCode (:4199) · Failover Keyless &amp; Reset In-Place</h3>
              <p class="kr-sub">Cascata entre 4 modelos free + 6 backends keyless, sessão virtual in-place no limite e fingerprint TLS Chrome/Edge.</p>
            </div>
            <input class="kr-switch" type="checkbox" id="krGwToggle" ${gw.running ? 'checked' : ''}>
          </div>
          <div class="kr-grid-3">
            <div><span class="kr-sub">Status</span><div class="kr-mono">${gw.running ? 'ON :' + (gw.port || 4199) : 'OFF'}</div></div>
            <div><span class="kr-sub">Req / Resets</span><div class="kr-mono">${Number(gw.requests || gstats.requests || 0)} / ${Number(gw.in_place_resets || 0)}</div></div>
            <div><span class="kr-sub">TLS Impersonate</span><div class="kr-mono">${gw.impersonate_available ? 'Ativo ✓' : 'Stdlib'}</div></div>
          </div>
          <div class="kr-row"><span>Reset in-place no limite (sem abrir novo chat)</span><input class="kr-switch" type="checkbox" data-cfg="gateway_inplace_reset" ${cfg.gateway_inplace_reset !== false ? 'checked' : ''}></div>
          <div class="kr-row"><span>Fingerprint TLS (Chrome/Edge)</span><input class="kr-switch" type="checkbox" data-cfg="gateway_tls_impersonate" ${cfg.gateway_tls_impersonate !== false ? 'checked' : ''}></div>
          <div class="kr-row"><span>Saneamento de contexto</span><input class="kr-switch" type="checkbox" data-cfg="gateway_context_sanitize" ${cfg.gateway_context_sanitize !== false ? 'checked' : ''}></div>
          <div class="kr-row"><span>Cascata de upstreams keyless no 429/401</span><input class="kr-switch" type="checkbox" data-cfg="gateway_keyless_fallback" ${cfg.gateway_keyless_fallback !== false ? 'checked' : ''}></div>
          ${gw.running ? '<div><button type="button" class="kr-btn" id="krGwClearCd">Limpar cooldowns de modelos</button></div>' : ''}
        </div>
        <div class="kr-card">
          <div class="kr-row">
            <h3>Memória por projeto</h3>
            <span class="kr-tag">${memEntries.length}/${memMax}</span>
          </div>
          <p class="kr-sub">Grave um fato com #memoria: &lt;texto&gt; em qualquer mensagem, ou adicione aqui.</p>
          <div class="kr-row">
            <span>Ativar memória por projeto</span>
            <input class="kr-switch" type="checkbox" data-cfg="memory_enabled" ${cfg.memory_enabled !== false ? 'checked' : ''}>
          </div>
          <div class="kr-row">
            <span>Auto-capturar tags &lt;memory&gt; nas respostas</span>
            <input class="kr-switch" type="checkbox" data-cfg="memory_autolearn" ${cfg.memory_autolearn === true ? 'checked' : ''}>
          </div>
          <div class="kr-row">
            <select class="kr-select" id="krMemProject">
              ${memProjects.map(p => `<option value="${esc(p.key)}" ${p.key === memActive.key ? 'selected' : ''}>${esc(p.name)} (${Number(p.count || 0)})</option>`).join('')}
            </select>
            <button type="button" class="kr-btn danger" id="krMemClearProj">Limpar</button>
          </div>
          <div class="kr-row">
            <input class="kr-input" id="krMemInput" placeholder="Adicionar fato durável para este projeto…">
            <button type="button" class="kr-btn primary" id="krMemAdd">Adicionar</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;max-height:170px;overflow:auto">
            ${memEntries.length ? memEntries.map((e, idx) => {
              const dt = e.at ? new Date(Number(e.at) * 1000).toLocaleDateString('pt-BR') : '';
              return `<div class="kr-row" style="padding:6px 8px;border:1px solid var(--kr-line);border-radius:8px;background:rgba(0,0,0,.22)">
                <div style="min-width:0;flex:1"><div style="font-size:12px;word-break:break-word">${esc(e.text)}</div><span class="kr-sub">${esc(dt)}${e.source ? ' · ' + esc(e.source) : ''}</span></div>
                <button type="button" class="kr-btn danger" data-mem-del="${idx}" style="padding:4px 8px;font-size:11px">Remover</button>
              </div>`;
            }).join('') : '<p class="kr-sub">Nenhum fato salvo para este projeto ainda.</p>'}
          </div>
        </div>
        ${providerCards}
        <div class="kr-card">
          <h3>Automação no limite</h3>
          <div class="kr-row"><span>Trocar para Tor automaticamente após falhas no WARP</span><input class="kr-switch" type="checkbox" data-net="auto_tor" ${net.auto_tor !== false ? 'checked' : ''}></div>
          <div class="kr-row"><span>Enviar "continue" automaticamente após trocar IP</span><input class="kr-switch" type="checkbox" data-net="auto_resume" ${net.auto_resume !== false ? 'checked' : ''}></div>
          <div class="kr-row"><span>Continuar em nova conversa ao atingir limite (Handoff)</span><input class="kr-switch" type="checkbox" data-net="chat_handoff" ${net.chat_handoff !== false ? 'checked' : ''}></div>
          <div class="kr-row"><span>Fechar popup "Free limit reached" automaticamente</span><input class="kr-switch" type="checkbox" data-cfg="auto_dismiss_modal" ${cfg.auto_dismiss_modal !== false ? 'checked' : ''}></div>
        </div>
        <div class="kr-card">
          <div class="kr-row"><h3>Log ao vivo do Guard (detecção de limite &amp; trocas)</h3><span class="kr-tag">${net.guard_running ? 'Guard ON' : 'Guard OFF'}</span></div>
          <pre class="kr-logbox">${esc(guardTail)}</pre>
        </div>
      `);
      const runWeAction = async (action, label) => {
        toast(label);
        try {
          const r = await api('/api/warp-embedded', { method: 'POST', body: { action } });
          toast(r.msg || 'WARP embutido atualizado.');
        } catch (err) { toast(err.message); }
        await refresh(false);
      };
      body.querySelector('#krWeStart').onclick = () => runWeAction('start', 'Iniciando WARP embutido…');
      body.querySelector('#krWeStop').onclick = () => runWeAction('stop', 'Parando WARP embutido…');
      body.querySelector('#krWeRotate').onclick = () => runWeAction('rotate', 'Rotacionando identidade WARP embutida…');
      const runAeAction = async (action, label) => {
        toast(label);
        try {
          const r = await api('/api/warp-aether', { method: 'POST', body: { action } });
          toast(r.msg || 'Aether atualizado.');
        } catch (err) { toast(err.message); }
        await refresh(false);
      };
      body.querySelector('#krAeStart').onclick = () => runAeAction('start', 'Iniciando Aether WARP…');
      body.querySelector('#krAeStop').onclick = () => runAeAction('stop', 'Parando Aether WARP…');
      body.querySelector('#krAeRotate').onclick = () => runAeAction('rotate', 'Escalando/rotacionando Aether WARP…');
      body.querySelectorAll('[data-provider-clear]').forEach(btn => {
        btn.onclick = async () => {
          try {
            const r = await api('/api/providers', { method: 'POST', body: { action: 'clear_key', id: btn.dataset.providerClear } });
            toast(r.key_mode === 'empty' ? 'Chave removida.' : 'Chave atualizada.');
            await loadProviders();
          } catch (err) { toast(err.message); }
        };
      });
      body.querySelectorAll('[data-provider-test]').forEach(btn => {
        btn.onclick = async () => {
          toast('Testando endpoint do provider…');
          try {
            const r = await api('/api/providers', { method: 'POST', body: { action: 'test', id: btn.dataset.providerTest } });
            toast(r.ok ? ('OK · ' + (r.models || []).length + ' modelos') : ('Falha: ' + (r.error || r.status)));
          } catch (err) { toast(err.message); }
        };
      });
      body.querySelector('#krMemProject').onchange = e => { memoryKey = e.target.value; loadMemory(memoryKey); };
      body.querySelector('#krMemAdd').onclick = async () => {
        const inp = body.querySelector('#krMemInput');
        const txt = inp.value.trim();
        if (!txt) return;
        try {
          await api('/api/memory', { method: 'POST', body: { action: 'add', key: memActive.key || 'global', name: memActive.name || 'global', path: memActive.path || '', text: txt } });
          inp.value = '';
          toast('Fato salvo na memória.');
          await loadMemory(memActive.key || 'global');
        } catch (err) { toast(err.message); }
      };
      body.querySelector('#krMemClearProj').onclick = async () => {
        try {
          await api('/api/memory', { method: 'POST', body: { action: 'clear_project', key: memActive.key || 'global' } });
          toast('Memória do projeto limpa.');
          await loadMemory('');
        } catch (err) { toast(err.message); }
      };
      body.querySelectorAll('[data-mem-del]').forEach(btn => {
        btn.onclick = async () => {
          try {
            await api('/api/memory', { method: 'POST', body: { action: 'delete', key: memActive.key || 'global', index: Number(btn.dataset.memDel) } });
            await loadMemory(memActive.key || 'global');
          } catch (err) { toast(err.message); }
        };
      });
      body.querySelector('#krGwToggle').onchange = async e => {
        const act = e.target.checked ? 'start' : 'stop';
        toast(act === 'start' ? 'Iniciando Gateway ZenCode (:4199)…' : 'Parando Gateway ZenCode…');
        try {
          await api('/api/gateway', { method: 'POST', body: { action: act } });
          toast(act === 'start' ? 'Gateway ZenCode ativo na porta 4199!' : 'Gateway ZenCode desativado.');
        } catch (err) { toast(err.message); }
        await refresh(false);
      };
      if (body.querySelector('#krGwClearCd')) {
        body.querySelector('#krGwClearCd').onclick = async () => {
          await api('/api/gateway', { method: 'POST', body: { action: 'clear_cooldowns' } });
          toast('Cooldowns de modelos limpos.');
          await refresh(false);
        };
      }
      body.querySelectorAll('#krModes button').forEach(b => {
        b.onclick = async () => { toast('Mudando para ' + b.dataset.mode.toUpperCase() + '…'); await api('/api/network', { method: 'POST', body: { egress_mode: b.dataset.mode } }); await refresh(true); };
      });
      body.querySelectorAll('#krScope button').forEach(b => {
        b.onclick = async () => { await api('/api/network', { method: 'POST', body: { warp_scope: b.dataset.scope } }); toast('Escopo WARP atualizado.'); await refresh(true); };
      });
      if (body.querySelector('#krSaveProxy')) {
        body.querySelector('#krSaveProxy').onclick = async () => {
          await api('/api/network', { method: 'POST', body: { egress_mode: 'custom', custom_proxy: body.querySelector('#krCustomProxy').value.trim() } });
          toast('Proxy salvo.'); await refresh(true);
        };
      }
      if (body.querySelector('#krHeal')) {
        body.querySelector('#krHeal').onclick = async () => {
          toast('Testando endpoints limpos do WARP…');
          try { const r = await api('/api/heal-warp', { method: 'POST', body: {} }); toast(r.message); } catch (e) { toast(e.message); }
          await refresh(true);
        };
      }
      body.querySelector('#krNetRotate').onclick = async () => {
        toast('Rotacionando IP…');
        try { const r = await api('/api/rotate', { method: 'POST', body: {} }); toast(r.message); } catch (e) { toast(e.message); }
        await refresh(true); await loadLogs();
      };
      body.querySelector('#krReloadLogs').onclick = () => loadLogs();
      body.querySelectorAll('[data-net]').forEach(el => { el.onchange = async () => { await api('/api/network', { method: 'POST', body: { [el.dataset.net]: el.checked } }); await refresh(false); }; });
      body.querySelectorAll('[data-cfg]').forEach(el => {
        el.onchange = async () => {
          const val = el.type === 'checkbox' ? el.checked : el.value;
          await api('/api/settings', { method: 'POST', body: { [el.dataset.cfg]: val } });
          await refresh(false);
        };
      });
      return;
    }

    if (activeTab === 'files') {
      const rows = (filesState.files || []).map(f => `
        <div class="kr-file-row">
          <span class="kr-file-ico"><svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2h8l4 4v16H6z"/><path d="M14 2v4h4"/></svg></span>
          <span class="kr-file-main"><strong>${esc(f.name)}</strong><span>${fmtBytes(f.size)}${f.modified ? ' · ' + esc(fmtWhen(Number(f.modified) * 1000)) : ''}</span></span>
          <span class="kr-file-actions">
            <a class="kr-btn" href="${BASE}/api/files/download?name=${encodeURIComponent(f.name)}&t=${encodeURIComponent(window.__ZENCODE_TOKEN__ || '')}" download="${esc(f.name)}">Baixar</a>
            <button type="button" class="kr-btn" data-file-copy="${esc(f.name)}">Copiar caminho</button>
            <button type="button" class="kr-btn danger" data-file-delete="${esc(f.name)}">Remover</button>
          </span>
        </div>`).join('');
      setBody(`
        <div class="kr-drop" id="krDrop">
          <div class="kr-drop-ico"><svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V4"/><path d="m6 10 6-6 6 6"/><path d="M4 20h16"/></svg></div>
          <h3>Arraste arquivos para o workspace</h3>
          <p class="kr-sub">Eles ficam salvos em <span class="kr-mono">${esc(filesState.dir || 'workspace')}</span> e podem ser citados nas conversas. Limite de ${fmtBytes(filesState.max_upload_bytes)} por arquivo.</p>
          <div class="kr-row" style="justify-content:center;gap:8px;flex-wrap:wrap">
            <button type="button" class="kr-btn primary" id="krPickFiles">Escolher arquivos</button>
            <button type="button" class="kr-btn" id="krFilesRefresh">Atualizar</button>
          </div>
          <input type="file" id="krFileInput" multiple hidden>
          ${filesState.error ? `<p class="kr-file-error">${esc(filesState.error)}</p>` : ''}
        </div>
        ${renderUploadBox()}
        <div class="kr-file-list">${rows || `<div class="kr-empty">${filesState.loaded ? 'Nenhum arquivo ainda. Envie o primeiro para começar.' : 'Carregando arquivos…'}</div>`}</div>
      `);
      const pick = body.querySelector('#krPickFiles');
      const fileInput = body.querySelector('#krFileInput');
      const drop = body.querySelector('#krDrop');
      const cancelBtn = body.querySelector('#krUploadCancel');
      if (cancelBtn) cancelBtn.onclick = cancelUpload;
      const doUpload = async list => {
        await uploadMany(list);
        await loadFiles();
        scheduleRender();
      };
      if (pick && fileInput) {
        pick.onclick = () => fileInput.click();
        fileInput.onchange = () => {
          const picked = Array.from(fileInput.files || []);
          fileInput.value = '';
          if (picked.length) doUpload(picked);
        };
      }
      body.querySelector('#krFilesRefresh').onclick = () => loadFiles();
      if (drop) {
        ['dragenter', 'dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('drag'); }));
        ['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('drag'); }));
        drop.addEventListener('drop', e => {
          const dropped = Array.from((e.dataTransfer && e.dataTransfer.files) || []);
          if (dropped.length) doUpload(dropped);
        });
      }
      body.querySelectorAll('[data-file-copy]').forEach(btn => {
        btn.onclick = () => copyText((filesState.dir || '') + '/' + btn.dataset.fileCopy);
      });
      body.querySelectorAll('[data-file-delete]').forEach(btn => {
        btn.onclick = async () => {
          const name = btn.dataset.fileDelete;
          if (!window.confirm('Remover "' + name + '" do workspace?')) return;
          btn.disabled = true;
          try {
            await api('/api/files/delete', { method: 'POST', body: { name } });
            toast('Arquivo removido.');
            await loadFiles();
            scheduleRender();
          } catch (e) {
            btn.disabled = false;
            toast(e.message);
          }
        };
      });
      return;
    }

    if (activeTab === 'themes') {
      const tc = themeCatalog || { selected: 'ascii:galaxy', themes: [], ascii_themes: [], custom: {}, ascii_opts: {}, wallpaper: {}, prism: {} };
      const sel = tc.selected || 'ascii:galaxy';
      const ao = tc.ascii_opts || {};
      const cu = tc.custom || {};
      const wp = tc.wallpaper || {};
      const pr = tc.prism || {};
      const geminiOn = sel === 'gemini';
      const geminiState = geminiOn
        ? 'Ativada. Desligue para voltar ao tema padrão do OpenCode.'
        : 'Desligada. Ligue para aplicar o visual Gemini ao OpenCode.';
      const wpStatus = wp.has_image ? ((wp.name || wp.file || 'imagem') + (wp.enabled ? '' : ' (desativado)')) : 'nenhum';
      const gemCard = `
        <div class="kr-card" id="krGeminiCard">
          <div class="kr-row">
            <div style="min-width:0;flex:1">
              <h3 style="margin:0 0 3px">Interface Gemini</h3>
              <p class="kr-sub" style="margin:0">Home centralizada, saudação em gradiente, composer unificado, sessões laterais e paleta e gradientes oficiais do Gemini.</p>
            </div>
            <label class="kr-row" style="gap:8px;flex:none;cursor:pointer">
              <span class="kr-sub" id="krGeminiLabel">${geminiOn ? 'Ativada' : 'Desligada'}</span>
              <input class="kr-switch" type="checkbox" id="krGeminiToggle" aria-label="Ativar interface Gemini" ${geminiOn ? 'checked' : ''}>
            </label>
          </div>
          <p class="kr-sub" id="krGeminiState" style="margin:8px 0 0">${geminiState}</p>
          <div class="kr-row" style="margin-top:10px;gap:8px">
            <span class="kr-sub">Fundo personalizado: <strong style="font-weight:600">${esc(wpStatus)}</strong></span>
            <button type="button" class="kr-btn" id="krGeminiWallpaper">${wp.has_image ? 'Trocar fundo' : 'Escolher fundo'}</button>
          </div>
        </div>
      `;

      let inner = '';
      if (themeSub === 'ascii') {
        const list = (tc.ascii_themes || []).filter(a => !asciiSearch || (a.name + ' ' + a.id).toLowerCase().includes(asciiSearch.toLowerCase()));
        inner = `
          <div class="kr-card">
            <div class="kr-row">
              <input class="kr-input" id="krAsciiSearch" placeholder="Buscar entre ${(tc.ascii_themes || []).length} cenas ASCII (ex: Spiral Galaxy, Matrix, Sakura)…" value="${esc(asciiSearch)}">
              <button type="button" class="kr-btn" id="krAsciiPause">${ao.paused ? 'Retomar' : 'Pausar'}</button>
            </div>
            <div class="kr-grid-3">
              <label class="kr-sub">Glifos<select class="kr-select" id="krAsciiGlyph">${['ascii', 'braille', 'blocks', 'katakana'].map(g => `<option value="${g}" ${ao.glyphs === g ? 'selected' : ''}>${g}</option>`).join('')}</select></label>
              <label class="kr-sub">Escala<select class="kr-select" id="krAsciiScale">${['fine', 'normal', 'chunky'].map(s => `<option value="${s}" ${ao.scale === s ? 'selected' : ''}>${s}</option>`).join('')}</select></label>
              <label class="kr-sub">Intensidade (${ao.intensity || 88}%)<input type="range" id="krAsciiInt" min="20" max="100" value="${ao.intensity || 88}" style="width:100%"></label>
            </div>
          </div>
          <div class="kr-grid-3 kr-theme-grid">
            ${list.map(a => `
              <button type="button" class="kr-theme-card ${sel === 'ascii:' + a.id ? 'active' : ''}" data-pick-theme="ascii:${esc(a.id)}">
                <div class="kr-swatches"><i style="background:${esc(a.sky)}"></i><i style="background:${esc(a.panel)}"></i><i style="background:${esc(a.accent)}"></i><i style="background:${esc(a.fg)}"></i></div>
                <strong style="font-size:12px">${esc(a.name)}</strong>
              </button>
            `).join('')}
          </div>
        `;
      } else if (themeSub === 'palettes') {
        inner = `
          <div class="kr-grid-3 kr-theme-grid">
            ${(tc.themes || []).map(th => {
              const p = th.palette || {};
              return `
                <button type="button" class="kr-theme-card ${sel === th.id ? 'active' : ''}" data-pick-theme="${esc(th.id)}">
                  <div class="kr-swatches"><i style="background:${esc(p.bg || '#111')}"></i><i style="background:${esc(p.panel || '#1a1a1a')}"></i><i style="background:${esc(p.accent || '#88f')}"></i><i style="background:${esc(p.text || '#fff')}"></i></div>
                  <strong style="font-size:12px">${esc(th.name)}</strong>
                  <span class="kr-sub" style="font-size:10.5px">${esc((th.description || '').slice(0, 56))}</span>
                </button>
              `;
            }).join('')}
          </div>
        `;
      } else if (themeSub === 'custom') {
        inner = `
          <div class="kr-card">
            <h3>Criar tema personalizado</h3>
            <div class="kr-grid-2">
              <label class="kr-row"><span>Fundo</span><input type="color" id="krCuBg" value="${esc(cu.bg || '#0d1017')}"></label>
              <label class="kr-row"><span>Painéis</span><input type="color" id="krCuPanel" value="${esc(cu.panel || '#141923')}"></label>
              <label class="kr-row"><span>Cor de destaque</span><input type="color" id="krCuAccent" value="${esc(cu.accent || '#96a8ff')}"></label>
              <label class="kr-row"><span>Texto</span><input type="color" id="krCuText" value="${esc(cu.text || '#eef1f7')}"></label>
            </div>
            <div class="kr-row">
              <span>Esquema</span>
              <select class="kr-select" id="krCuScheme" style="width:160px"><option value="dark" ${cu.scheme !== 'light' ? 'selected' : ''}>Escuro</option><option value="light" ${cu.scheme === 'light' ? 'selected' : ''}>Claro</option></select>
            </div>
            <button type="button" class="kr-btn primary" id="krApplyCustom">Aplicar tema personalizado</button>
          </div>
        `;
      } else if (themeSub === 'wallpaper') {
        const fits = [['cover', 'Cobrir a tela'], ['contain', 'Imagem inteira'], ['center', 'Tamanho original']];
        const wpPreview = wp.preview
          ? `<img src="${esc(wp.preview)}" alt="Prévia do papel de parede" style="display:block;width:100%;max-height:220px;object-fit:contain;border-radius:12px;background:rgba(0,0,0,.25)">`
          : '';
        inner = `
          <div class="kr-card">
            <h3>Fundo personalizado / Wallpaper</h3>
            <p class="kr-sub">Envie uma imagem PNG, JPG, WebP, GIF ou BMP (até 25 MB) para usar atrás da interface, inclusive no tema Gemini.</p>
            ${wpPreview}
            <div class="kr-row">
              <input type="file" id="krWpFile" accept="image/png,image/jpeg,image/webp,image/gif,image/bmp">
              ${wp.has_image ? '<button type="button" class="kr-btn danger" id="krWpClear">Remover</button>' : ''}
            </div>
            ${wp.has_image ? `<p class="kr-sub">Arquivo atual: <span class="kr-mono">${esc(wp.name || wp.file || 'imagem')}</span>${wp.enabled ? '' : ' · desativado'}</p>` : ''}
            <div class="kr-row">
              <label class="kr-row" style="gap:8px;cursor:pointer"><span>Ativar papel de parede</span><input class="kr-switch" type="checkbox" id="krWpEnabled" ${wp.enabled ? 'checked' : ''} ${wp.has_image ? '' : 'disabled'}></label>
              <label class="kr-sub">Encaixe<select class="kr-select" id="krWpFit" ${wp.has_image ? '' : 'disabled'}>${fits.map(([v, l]) => `<option value="${v}" ${(wp.fit || 'cover') === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
            </div>
            <div class="kr-grid-3">
              <label class="kr-sub">Opacidade (${wp.opacity ?? 85}%)<input type="range" id="krWpOp" min="15" max="100" value="${wp.opacity ?? 85}" style="width:100%"></label>
              <label class="kr-sub">Blur (${wp.blur ?? 0}px)<input type="range" id="krWpBlur" min="0" max="24" value="${wp.blur ?? 0}" style="width:100%"></label>
              <label class="kr-sub">Escurecer (${wp.dim ?? 35}%)<input type="range" id="krWpDim" min="0" max="85" value="${wp.dim ?? 35}" style="width:100%"></label>
            </div>
          </div>
        `;
      } else {
        const pets = ['clawd', 'cat', 'dragon', 'whale', 'cowboy', 'shades', 'wizard', 'bloub'];
        inner = `
          <div class="kr-card">
            <h3>Mascotes Pixel-Art &amp; HUD</h3>
            <div class="kr-row"><span>Mostrar mascotes no chat</span><input class="kr-switch" type="checkbox" data-pr="mascot_enabled" ${pr.mascot_enabled !== false ? 'checked' : ''}></div>
            <div class="kr-row"><span>Borda prismática animada</span><input class="kr-switch" type="checkbox" data-pr="prism_rim" ${pr.prism_rim !== false ? 'checked' : ''}></div>
            <div class="kr-row"><span>HUD de tokens &amp; cache</span><input class="kr-switch" type="checkbox" data-pr="hud_bar" ${pr.hud_bar !== false ? 'checked' : ''}></div>
            <div class="kr-grid-2">
              <label class="kr-sub">Mascote principal<select class="kr-select" id="krPet1">${pets.map(x => `<option value="${x}" ${pr.mascot_primary === x ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
              <label class="kr-sub">Mascote secundário<select class="kr-select" id="krPet2">${pets.map(x => `<option value="${x}" ${pr.mascot_secondary === x ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
            </div>
          </div>
        `;
      }

      setBody(`
        ${gemCard}
        <div class="kr-seg" id="krThemeSub">
          <button type="button" data-sub="ascii" aria-pressed="${themeSub === 'ascii'}">Cenas ASCII (53)</button>
          <button type="button" data-sub="palettes" aria-pressed="${themeSub === 'palettes'}">Paletas</button>
          <button type="button" data-sub="custom" aria-pressed="${themeSub === 'custom'}">Personalizar</button>
          <button type="button" data-sub="wallpaper" aria-pressed="${themeSub === 'wallpaper'}">Papel de parede</button>
          <button type="button" data-sub="prism" aria-pressed="${themeSub === 'prism'}">Mascotes &amp; HUD</button>
        </div>
        ${inner}
      `);
      body.querySelectorAll('#krThemeSub button').forEach(b => { b.onclick = () => { themeSub = b.dataset.sub; scheduleRender(); }; });
      const themeApi = async (path, payload, okMsg) => {
        try {
          themeCatalog = await api(path, { method: 'POST', body: payload });
          if (okMsg) toast(okMsg);
          // Keep the clicked control alive: a full render would restart its
          // transitions and make every click animate twice.
          if (path === '/api/themes/select' || path === '/api/themes/custom') {
            const selected = themeCatalog && themeCatalog.selected;
            backdrop.querySelectorAll('#krBody [data-pick-theme]').forEach(card => {
              card.classList.toggle('active', card.dataset.pickTheme === selected);
            });
            const gemOn = selected === 'gemini';
            const gemToggle = backdrop.querySelector('#krGeminiToggle');
            if (gemToggle) gemToggle.checked = gemOn;
            const gemLabel = backdrop.querySelector('#krGeminiLabel');
            if (gemLabel) gemLabel.textContent = gemOn ? 'Ativada' : 'Desligada';
            const gemState = backdrop.querySelector('#krGeminiState');
            if (gemState) gemState.textContent = gemOn
              ? 'Ativada. Desligue para voltar ao tema padrão do OpenCode.'
              : 'Desligada. Ligue para aplicar o visual Gemini ao OpenCode.';
            if (window.__opennexusTheme && typeof window.__opennexusTheme.refresh === 'function') window.__opennexusTheme.refresh();
          }
          if (path.indexOf('/api/themes/wallpaper') === 0) {
            if (window.__opennexusTheme && typeof window.__opennexusTheme.refresh === 'function') window.__opennexusTheme.refresh();
            scheduleRender();
          }
        } catch (e) {
          toast('Erro ao aplicar tema: ' + (e && e.message ? e.message : e));
        }
      };
      body.querySelectorAll('[data-pick-theme]').forEach(b => {
        b.onclick = () => themeApi('/api/themes/select', { id: b.dataset.pickTheme }, 'Tema aplicado!');
      });
      const gemWallpaper = body.querySelector('#krGeminiWallpaper');
      if (gemWallpaper) gemWallpaper.onclick = () => { themeSub = 'wallpaper'; scheduleRender(); };
      if (body.querySelector('#krGeminiToggle')) {
        const gemToggle = body.querySelector('#krGeminiToggle');
        gemToggle.onchange = async () => {
          const on = gemToggle.checked;
          await themeApi('/api/themes/select', { id: on ? 'gemini' : 'default' }, on ? 'Interface Gemini ativada!' : 'Interface Gemini desativada — tema padrão restaurado.');
          gemToggle.checked = !!(themeCatalog && themeCatalog.selected === 'gemini');
        };
      }
      if (body.querySelector('#krAsciiSearch')) {
        body.querySelector('#krAsciiSearch').oninput = e => { asciiSearch = e.target.value; scheduleRender(); };
        const pushAscii = patch => themeApi('/api/themes/ascii', patch);
        body.querySelector('#krAsciiPause').onclick = () => pushAscii({ paused: !ao.paused });
        body.querySelector('#krAsciiGlyph').onchange = e => pushAscii({ glyphs: e.target.value });
        body.querySelector('#krAsciiScale').onchange = e => pushAscii({ scale: e.target.value });
        body.querySelector('#krAsciiInt').onchange = e => pushAscii({ intensity: Number(e.target.value) });
      }
      if (body.querySelector('#krApplyCustom')) {
        body.querySelector('#krApplyCustom').onclick = () => themeApi('/api/themes/custom', {
          bg: body.querySelector('#krCuBg').value,
          panel: body.querySelector('#krCuPanel').value,
          accent: body.querySelector('#krCuAccent').value,
          text: body.querySelector('#krCuText').value,
          scheme: body.querySelector('#krCuScheme').value,
        }, 'Tema personalizado aplicado!');
      }
      if (body.querySelector('#krWpFile')) {
        body.querySelector('#krWpFile').onchange = e => {
          const f = e.target.files && e.target.files[0];
          if (!f) return;
          e.target.value = '';
          if (f.size > 25 * 1024 * 1024) { toast('A imagem deve ter até 25 MB.'); return; }
          const reader = new FileReader();
          reader.onload = () => themeApi('/api/themes/wallpaper', { data_url: reader.result, name: f.name }, 'Wallpaper aplicado!');
          reader.readAsDataURL(f);
        };
        const pushWp = patch => themeApi('/api/themes/wallpaper', patch);
        body.querySelector('#krWpEnabled').onchange = e => pushWp({ enabled: e.target.checked });
        body.querySelector('#krWpFit').onchange = e => pushWp({ fit: e.target.value });
        body.querySelector('#krWpOp').onchange = e => pushWp({ opacity: Number(e.target.value) });
        body.querySelector('#krWpBlur').onchange = e => pushWp({ blur: Number(e.target.value) });
        body.querySelector('#krWpDim').onchange = e => pushWp({ dim: Number(e.target.value) });
        if (body.querySelector('#krWpClear')) body.querySelector('#krWpClear').onclick = () => themeApi('/api/themes/wallpaper-clear', {}, 'Wallpaper removido.');
      }
      body.querySelectorAll('[data-pr]').forEach(el => {
        el.onchange = () => themeApi('/api/themes/prism', { [el.dataset.pr]: el.checked });
      });
      if (body.querySelector('#krPet1')) {
        body.querySelector('#krPet1').onchange = e => themeApi('/api/themes/prism', { mascot_primary: e.target.value });
        body.querySelector('#krPet2').onchange = e => themeApi('/api/themes/prism', { mascot_secondary: e.target.value });
      }
      return;
    }

    if (activeTab === 'plugins') {
      const cats = [['all', 'Todos'], ['appearance', 'Interface'], ['productivity', 'Produtividade'], ['audio', 'Áudio'], ['network', 'Rede'], ['installed', 'Instalados']];
      const installed = pluginInstalled();
      const choiceId = pluginChoiceId();
      pluginSelected = choiceId;
      const selectedPlugin = installed.find(p => p.id === choiceId) || null;
      const selectedPanel = pluginPanelFor(choiceId);
      const enabledCount = installed.filter(p => p.enabled !== false).length;
      const errHtml = Object.keys(pluginRuntimeErrors).map(pid => {
        const pl = installed.find(x => x.id === pid);
        return `<p class="kr-sub" style="color:var(--kr-warn)">Falha ao executar ${esc((pl && pl.name) || pid)}: ${esc(pluginRuntimeErrors[pid])}</p>`;
      }).join('');
      let serverHtml = '';
      if (selectedPlugin && selectedPlugin.server) {
        const st = pluginServerState.id === selectedPlugin.id ? pluginServerState : null;
        const running = !!(st && st.data && st.data.running);
        const srvPid = st && st.data ? Number(st.data.pid || 0) : 0;
        const srvLog = st && st.data && Array.isArray(st.data.log) ? st.data.log : [];
        const srvTag = !st || st.loading ? 'verificando…' : (st.error ? 'erro' : (running ? 'online ✓' : 'parado'));
        serverHtml = `<div class="kr-plugin-detail" style="border-top:1px solid var(--kr-line);padding-top:10px;gap:8px">
          <div class="kr-row"><strong>Servidor do plugin</strong><span class="kr-tag">${esc(srvTag)}${running && srvPid ? ' · PID ' + srvPid : ''}</span></div>
          <p class="kr-sub">${st && st.error ? esc(st.error) : 'Executa o server.py do plugin em segundo plano para liberar as ferramentas (ex.: Dark Moon na porta 8787).'}</p>
          ${srvLog.length ? `<pre class="kr-logbox" style="max-height:120px">${esc(srvLog.join('\n'))}</pre>` : ''}
          <div class="kr-row" style="gap:8px;justify-content:flex-start;flex-wrap:wrap">
            <button type="button" class="kr-btn primary" id="krPlSrvStart" ${running || (st && st.loading) ? 'disabled' : ''}>Iniciar</button>
            <button type="button" class="kr-btn" id="krPlSrvStop" ${!running || (st && st.loading) ? 'disabled' : ''}>Parar</button>
            <button type="button" class="kr-btn" id="krPlSrvRefresh" ${st && st.loading ? 'disabled' : ''}>Atualizar status</button>
          </div>
        </div>`;
      }
      const hubHtml = installed.length ? `
        <div class="kr-card">
          <div class="kr-row">
            <div>
              <h3>Plugins instalados</h3>
              <p class="kr-sub">${installed.length} instalado(s) · ${enabledCount} ativo(s)</p>
            </div>
            <button type="button" class="kr-btn" id="krPlHubReload">Recarregar painéis</button>
          </div>
          <div class="kr-plugin-bar">
            ${installed.map(p => `<button type="button" class="kr-plugin-tab" data-pl-select="${esc(p.id)}" aria-pressed="${p.id === choiceId}"><span class="kr-plugin-dot" data-on="${p.enabled !== false}"></span>${esc(p.name)}</button>`).join('')}
          </div>
          ${errHtml}
          ${selectedPanel && selectedPanel.render
            ? `<div class="kr-row"><strong>${esc(selectedPanel.title)}</strong>${selectedPanel.badge ? `<span class="kr-tag">${esc(selectedPanel.badge)}</span>` : ''}</div>
               ${selectedPanel.subtitle ? `<p class="kr-sub">${esc(selectedPanel.subtitle)}</p>` : ''}
               <div id="krPluginMountSlot" class="kr-plugin-canvas"></div>`
            : selectedPlugin
              ? `<div class="kr-plugin-detail">
                   <div class="kr-row"><strong>${esc(selectedPlugin.name)}</strong><span class="kr-tag">v${esc(selectedPlugin.version)}</span></div>
                   <p class="kr-sub">${esc(selectedPlugin.description || 'Sem descrição.')}</p>
                   <p class="kr-sub">${selectedPlugin.enabled === false
                     ? 'Plugin pausado. Ative-o na lista abaixo.'
                     : (selectedPlugin.native
                       ? 'Plugin nativo do OpenCode ativo. As ferramentas dele ficam disponíveis para o modelo; reinicie a conversa se não aparecerem.'
                       : (selectedPlugin.compatible === false
                         ? 'Incompatível: este repositório não contém um plugin de interface nem um plugin nativo compatível do OpenCode. Remova e instale outro plugin.'
                         : (selectedPlugin.entry_js
                           ? 'Script ativo, mas não registrou um painel próprio. Se ele cria um botão flutuante (como o ImGui), use o botão na interface.'
                           : 'Tema CSS ativo.')))}</p>
                   ${serverHtml}
                 </div>`
              : ''}
        </div>` : '';
      const list = (pluginCatalog.plugins || []).filter(p => {
        if (pluginCat === 'installed' && !p.installed) return false;
        if (pluginCat !== 'all' && pluginCat !== 'installed' && (p.category || '').toLowerCase() !== pluginCat) return false;
        if (pluginQuery && !(p.name + ' ' + p.description + ' ' + p.author + ' ' + p.id).toLowerCase().includes(pluginQuery.toLowerCase())) return false;
        return true;
      });
      setBody(`
        ${hubHtml}
        <div class="kr-card">
          <div class="kr-row">
            <input class="kr-input" id="krPlSearch" placeholder="Buscar plugins da comunidade…" value="${esc(pluginQuery)}">
            <button type="button" class="kr-btn" id="krPlReload">Atualizar</button>
            <button type="button" class="kr-btn" id="krOpenSite">Site Vercel ↗</button>
          </div>
          <div class="kr-cats" id="krPlCats">${cats.map(([id, lbl]) => `<button type="button" data-cat="${id}" aria-pressed="${pluginCat === id}">${lbl}</button>`).join('')}</div>
          <div class="kr-row">
            <input class="kr-input" id="krRepoUrl" placeholder="Instalar direto via link de repositório GitHub">
            <button type="button" class="kr-btn primary" id="krRepoInstall">Instalar repo</button>
          </div>
        </div>
        <div class="kr-grid-2">
          ${list.length ? list.map(p => `
            <div class="kr-card">
              <div class="kr-row"><strong>${esc(p.name)}</strong><span class="kr-tag">${esc(p.category || 'appearance')}${p.native ? ' · nativo OpenCode' : ''} · v${esc(p.version)}</span></div>
              <p class="kr-sub">${esc(p.description || 'Sem descrição.')} — por ${esc(p.author || 'comunidade')}</p>
              <div class="kr-row">
                ${p.installed
                  ? `<label class="kr-row" style="gap:6px"><input class="kr-switch" type="checkbox" data-pl-toggle="${esc(p.id)}" ${p.enabled ? 'checked' : ''}><span class="kr-sub">${p.enabled ? 'Ativo' : 'Pausado'}</span></label><button type="button" class="kr-btn danger" data-pl-del="${esc(p.id)}">Remover</button>`
                  : `<button type="button" class="kr-btn primary" data-pl-inst="${esc(p.id)}">Instalar</button>`}
              </div>
            </div>
          `).join('') : '<div class="kr-card" style="grid-column:1/-1"><p class="kr-sub">Nenhum plugin publicado ainda em kore-plugins.vercel.app. Assim que alguém publicar um link de repositório lá (ou você colar um acima), ele aparece aqui.</p></div>'}
        </div>
      `);
      if (body.querySelector('#krPlHubReload')) body.querySelector('#krPlHubReload').onclick = () => syncPluginBundle(true);
      body.querySelectorAll('[data-pl-select]').forEach(b => { b.onclick = () => { pluginSelected = b.dataset.plSelect; scheduleRender(); }; });
      body.querySelector('#krPlSearch').oninput = e => { pluginQuery = e.target.value; scheduleRender(); };
      body.querySelector('#krPlReload').onclick = () => loadPlugins(true);
      body.querySelector('#krOpenSite').onclick = () => api('/api/open-url', { method: 'POST', body: { url: 'https://kore-plugins.vercel.app' } });
      body.querySelectorAll('#krPlCats button').forEach(b => { b.onclick = () => { pluginCat = b.dataset.cat; scheduleRender(); }; });
      body.querySelector('#krRepoInstall').onclick = async () => {
        const repo = body.querySelector('#krRepoUrl').value.trim();
        if (!repo) { toast('Cole o link do repositório GitHub.'); return; }
        toast('Baixando e instalando plugin…');
        try { const r = await api('/api/plugins/install', { method: 'POST', body: { repo, branch: 'main' } }); toast(r && r.native ? 'Plugin nativo do OpenCode instalado!' : 'Plugin instalado!'); await loadPlugins(true); await syncPluginBundle(true); }
        catch (e) { toast(e.message); }
      };
      body.querySelectorAll('[data-pl-inst]').forEach(b => {
        b.onclick = async () => {
          const item = (pluginCatalog.plugins || []).find(x => x.id === b.dataset.plInst);
          if (!item) return;
          b.disabled = true; b.textContent = 'Instalando…';
          try { const r = await api('/api/plugins/install', { method: 'POST', body: { repo: item.repo, branch: item.branch || 'main', meta: item } }); toast(r && r.native ? item.name + ' instalado (nativo do OpenCode)!' : item.name + ' instalado!'); await loadPlugins(true); await syncPluginBundle(true); }
          catch (e) { toast(e.message); b.disabled = false; b.textContent = 'Instalar'; }
        };
      });
      body.querySelectorAll('[data-pl-toggle]').forEach(el => {
        el.onchange = async () => {
          pluginServerState = { id: '', loading: false, data: null, error: '' };
          await api('/api/plugins/toggle', { method: 'POST', body: { id: el.dataset.plToggle, enabled: el.checked } });
          await loadPlugins(false); await syncPluginBundle(true);
        };
      });
      body.querySelectorAll('[data-pl-del]').forEach(b => {
        b.onclick = async () => {
          pluginServerState = { id: '', loading: false, data: null, error: '' };
          await api('/api/plugins/uninstall', { method: 'POST', body: { id: b.dataset.plDel } });
          toast('Plugin removido.'); await loadPlugins(true); await syncPluginBundle(true);
        };
      });
      const srvRun = async action => {
        if (!selectedPlugin || !selectedPlugin.server) return;
        toast(action === 'start' ? 'Iniciando servidor do plugin…' : (action === 'stop' ? 'Parando servidor do plugin…' : 'Reiniciando servidor do plugin…'));
        try {
          const r = await api('/api/plugins/server', { method: 'POST', body: { id: selectedPlugin.id, action } });
          toast(r.message || (r.running ? 'Servidor do plugin online.' : 'Servidor do plugin parado.'));
        } catch (e) { toast(e.message); }
        await loadPluginServer(selectedPlugin.id);
      };
      if (body.querySelector('#krPlSrvStart')) body.querySelector('#krPlSrvStart').onclick = () => srvRun('start');
      if (body.querySelector('#krPlSrvStop')) body.querySelector('#krPlSrvStop').onclick = () => srvRun('stop');
      if (body.querySelector('#krPlSrvRefresh')) body.querySelector('#krPlSrvRefresh').onclick = () => loadPluginServer(selectedPlugin.id);
      if (selectedPlugin && selectedPlugin.server && pluginServerState.id !== selectedPlugin.id && !pluginServerState.loading) loadPluginServer(selectedPlugin.id);
      mountPluginPanel();
      return;
    }

    if (activeTab === 'agents') {
      const list = Array.isArray(agentsState.agents) ? agentsState.agents : [];
      const err = agentsState.error ? `<p class="kr-sub" style="color:var(--kr-warn)">${esc(agentsState.error)}</p>` : '';
      const editing = !!agentForm.id;
      const slugNow = agentSlug(agentForm.id || agentForm.name) || 'nome';
      setBody(`
        <div class="kr-card">
          <h3>${editing ? 'Editar agente' : 'Novo agente'}</h3>
          <p class="kr-sub">${editing ? `Atualizando <span class="kr-mono">agents/${esc(slugNow)}.md</span>; o identificador do agente não muda.` : `O agente será salvo como <span class="kr-mono" id="krAgentPreview">agents/${esc(slugNow)}.md</span> dentro dos dados do ZenCode no APK e aparecerá na lista de agentes do OpenCode.`}</p>
          <label class="kr-sub" for="krAgentName">${editing ? 'Identificador do agente' : 'Nome do agente'}</label>
          <input class="kr-input" id="krAgentName" maxlength="80" autocomplete="off" placeholder="ex.: analista (letras, números, hífen)" value="${esc(editing ? agentForm.id : agentForm.name)}" ${editing ? 'readonly' : ''}>
          <label class="kr-sub" for="krAgentDesc">Descrição (opcional)</label>
          <input class="kr-input" id="krAgentDesc" maxlength="200" autocomplete="off" placeholder="Se vazio, usa a primeira linha do prompt" value="${esc(agentForm.description || '')}">
          <label class="kr-sub" for="krAgentMode">Modo</label>
          <select class="kr-input kr-select" id="krAgentMode">
            ${['primary', 'subagent', 'all'].map(m => `<option value="${m}" ${agentForm.mode === m ? 'selected' : ''}>${m}</option>`).join('')}
          </select>
          <label class="kr-sub" for="krAgentPrompt">Prompt do agente (prompt.md)</label>
          <textarea class="kr-input kr-textarea" id="krAgentPrompt" rows="10" placeholder="Cole aqui o prompt.md completo do agente…">${esc(agentForm.prompt)}</textarea>
          <div class="kr-row">
            <span class="kr-sub">O prompt completo será gravado no corpo do arquivo Markdown.</span>
            <div class="kr-row" style="gap:6px">
              ${editing ? '<button type="button" class="kr-btn" id="krAgentCancel">Cancelar</button>' : ''}
              <button type="button" class="kr-btn primary" id="krAgentCreate">${editing ? 'Salvar alterações' : 'Criar agente'}</button>
            </div>
          </div>
        </div>
        <div class="kr-card">
          <div class="kr-row">
            <h3>Agentes disponíveis (${list.length})</h3>
            <button type="button" class="kr-btn" id="krAgentsReload">Atualizar</button>
          </div>
          ${err}
          ${list.length ? list.map(a => `
            <div class="kr-agent-row">
              <div style="min-width:0">
                <strong style="font-size:12.5px">${esc(a.name)}</strong>
                <p class="kr-sub">${esc(a.description || 'Sem descrição')}</p>
              </div>
              <div class="kr-row" style="gap:6px;flex-wrap:nowrap;align-items:center">
                <span class="kr-tag">${esc(a.mode || 'all')}</span>
                <button type="button" class="kr-btn" data-agent-edit="${esc(a.id)}">Editar</button>
                <button type="button" class="kr-btn danger" data-agent-del="${esc(a.id)}" data-agent-name="${esc(a.name)}">Excluir</button>
              </div>
            </div>
          `).join('') : '<p class="kr-sub">Nenhum agente encontrado nesta pasta.</p>'}
          <p class="kr-sub">Pasta: <span class="kr-mono">${esc(agentsState.dir || '')}</span></p>
        </div>
      `);
      const nameEl = body.querySelector('#krAgentName');
      const descEl = body.querySelector('#krAgentDesc');
      const modeEl = body.querySelector('#krAgentMode');
      const promptEl = body.querySelector('#krAgentPrompt');
      const previewEl = body.querySelector('#krAgentPreview');
      nameEl.oninput = () => {
        agentForm.name = nameEl.value;
        if (previewEl) previewEl.textContent = 'agents/' + (agentSlug(agentForm.name) || 'nome') + '.md';
      };
      descEl.oninput = () => { agentForm.description = descEl.value; };
      modeEl.onchange = () => { agentForm.mode = modeEl.value; };
      promptEl.oninput = () => { agentForm.prompt = promptEl.value; };
      body.querySelector('#krAgentsReload').onclick = () => loadAgents();
      const cancelBtn = body.querySelector('#krAgentCancel');
      if (cancelBtn) cancelBtn.onclick = () => {
        agentForm = { id: '', name: '', description: '', mode: 'primary', prompt: '' };
        scheduleRender();
      };
      const createBtn = body.querySelector('#krAgentCreate');
      const idleLabel = editing ? 'Salvar alterações' : 'Criar agente';
      createBtn.onclick = async () => {
        const name = editing ? agentForm.id : (nameEl.value || '').trim();
        const prompt = promptEl.value || '';
        if (!name) { toast('Informe o nome do agente.'); nameEl.focus(); return; }
        if (!prompt.trim()) { toast('Informe o prompt.md do agente.'); promptEl.focus(); return; }
        createBtn.disabled = true;
        createBtn.textContent = editing ? 'Salvando…' : 'Criando…';
        try {
          const bodyReq = { description: descEl.value, mode: modeEl.value, prompt };
          const res = editing
            ? await api('/api/agents/update', { method: 'POST', body: { ...bodyReq, id: agentForm.id } })
            : await api('/api/agents', { method: 'POST', body: { ...bodyReq, name } });
          const doneName = ((res.agent && res.agent.name) || name);
          agentForm = { id: '', name: '', description: '', mode: 'primary', prompt: '' };
          toast('Agente "' + doneName + '" ' + (editing ? 'atualizado!' : 'criado!'));
          await loadAgents();
        } catch (e) {
          toast(e.message);
          createBtn.disabled = false;
          createBtn.textContent = idleLabel;
        }
      };
      body.querySelectorAll('[data-agent-edit]').forEach(btn => {
        btn.onclick = async () => {
          const id = btn.dataset.agentEdit;
          btn.disabled = true;
          try {
            const res = await api('/api/agents/detail?id=' + encodeURIComponent(id));
            const a = res.agent || {};
            agentForm = { id: a.id || id, name: a.id || id, description: a.description || '', mode: a.mode || 'all', prompt: a.prompt || '' };
            scheduleRender();
          } catch (e) {
            btn.disabled = false;
            toast(e.message);
          }
        };
      });
      body.querySelectorAll('[data-agent-del]').forEach(btn => {
        btn.onclick = async () => {
          const id = btn.dataset.agentDel;
          const title = btn.dataset.agentName || id;
          if (!window.confirm('Excluir o agente "' + title + '"? O arquivo agents/' + id + '.md será removido.')) return;
          btn.disabled = true;
          try {
            await api('/api/agents/delete', { method: 'POST', body: { id } });
            if (agentForm.id === id) agentForm = { id: '', name: '', description: '', mode: 'primary', prompt: '' };
            toast('Agente "' + title + '" excluído.');
            await loadAgents();
          } catch (e) {
            btn.disabled = false;
            toast(e.message);
          }
        };
      });
      return;
    }

    if (activeTab === 'skills') {
      const q = (skillsState.query || '').trim().toLowerCase();
      const all = Array.isArray(skillsState.skills) ? skillsState.skills : [];
      const filtered = all.filter(s => {
        if (skillsState.filter === 'installed' && !s.installed) return false;
        if (skillsState.filter === 'available' && s.installed) return false;
        if (!q) return true;
        return ((s.title || s.name || '') + ' ' + (s.name || '') + ' ' + (s.description || '') + ' ' + (s.category || '') + ' ' + (s.repo || '')).toLowerCase().includes(q);
      });
      const shown = filtered.slice(0, skillsState.limit || 60);
      const cat = { all: 'Todas', installed: 'Instaladas', available: 'Disponíveis' };
      setBody(`
        <div class="kr-card">
          <div class="kr-row">
            <div>
              <h3>Skills offline (${Number(skillsState.total || all.length || 0)})</h3>
              <p class="kr-sub">${Number(skillsState.installedCount || 0)} instalada(s) em <span class="kr-mono">${esc(skillsState.targetDir || '~/.config/opencode/skills')}</span></p>
            </div>
            <button type="button" class="kr-btn" id="krSkReload" ${skillsState.loading ? 'disabled' : ''}>${skillsState.loading ? 'Carregando…' : 'Atualizar catálogo'}</button>
          </div>
          <p class="kr-sub">O catálogo e o pacote <span class="kr-mono">skills.zip</span> ${skillsState.zipAvailable ? 'estão embutidos no APK' : 'não foram encontrados neste APK'} — instalar não usa internet. As skills ficam visíveis no OpenCode como <span class="kr-mono">skill:nome</span>.</p>
          <div class="kr-seg" id="krSkFilter">
            ${Object.keys(cat).map(k => `<button type="button" data-sk-filter="${k}" aria-pressed="${skillsState.filter === k}">${cat[k]}${k === 'all' ? ' (' + Number(skillsState.total || all.length || 0) + ')' : (k === 'installed' ? ' (' + Number(skillsState.installedCount || 0) + ')' : '')}</button>`).join('')}
          </div>
          <input class="kr-input" id="krSkSearch" autocomplete="off" placeholder="Buscar por nome, categoria ou descrição…" value="${esc(skillsState.query || '')}">
          ${skillsState.error ? `<p class="kr-sub" style="color:var(--kr-warn)">${esc(skillsState.error)}</p>` : ''}
        </div>
        <div class="kr-grid-2">
          ${shown.length ? shown.map(s => `
            <div class="kr-card">
              <div class="kr-row" style="align-items:flex-start">
                <strong style="font-size:12.5px;overflow-wrap:anywhere">${esc(s.title || s.name)}</strong>
                <span class="kr-tag">${s.installed ? 'instalada ✓' : esc(s.category || 'skill')}</span>
              </div>
              <p class="kr-sub kr-desc3">${esc(s.description || 'Sem descrição.')}</p>
              <div class="kr-row" style="margin-top:auto">
                <span class="kr-sub" style="font-size:10px;overflow-wrap:anywhere">${esc(s.repo || '')}</span>
                ${s.installed
                  ? `<button type="button" class="kr-btn danger" data-sk-del="${esc(s.name)}">Desinstalar</button>`
                  : `<button type="button" class="kr-btn primary" data-sk-inst="${esc(s.name)}">Instalar</button>`}
              </div>
            </div>`).join('') : `<div class="kr-card" style="grid-column:1/-1"><p class="kr-sub">${skillsState.loading ? 'Carregando catálogo…' : (!skillsState.loaded ? 'Abra a aba para carregar o catálogo.' : 'Nenhuma skill encontrada com esse filtro.')}</p></div>`}
        </div>
        ${filtered.length > shown.length ? `<div class="kr-row"><span class="kr-sub">Mostrando ${shown.length} de ${filtered.length}</span><button type="button" class="kr-btn" id="krSkMore">Mostrar mais</button></div>` : ''}
      `);
      body.querySelector('#krSkReload').onclick = () => loadSkills(true);
      body.querySelectorAll('[data-sk-filter]').forEach(b => b.onclick = () => { skillsState.filter = b.dataset.skFilter; skillsState.limit = 60; scheduleRender(); });
      const skSearch = body.querySelector('#krSkSearch');
      skSearch.oninput = () => { skillsState.query = skSearch.value; skillsState.limit = 60; scheduleRender(); };
      const skMore = body.querySelector('#krSkMore');
      if (skMore) skMore.onclick = () => { skillsState.limit = (skillsState.limit || 60) + 60; scheduleRender(); };
      body.querySelectorAll('[data-sk-inst]').forEach(btn => btn.onclick = async () => {
        const name = btn.dataset.skInst;
        btn.disabled = true; btn.textContent = 'Instalando…';
        try {
          const r = await api('/api/skills/install', { method: 'POST', body: { name } });
          toast('Skill "' + name + '" instalada (' + Number(r.files || 0) + ' arquivo(s)).');
          await loadSkills(false);
        } catch (e) { toast(e.message); btn.disabled = false; btn.textContent = 'Instalar'; }
      });
      body.querySelectorAll('[data-sk-del]').forEach(btn => btn.onclick = async () => {
        const name = btn.dataset.skDel;
        if (!confirm('Desinstalar a skill "' + name + '"?')) return;
        btn.disabled = true; btn.textContent = 'Removendo…';
        try {
          await api('/api/skills/uninstall', { method: 'POST', body: { name } });
          toast('Skill "' + name + '" desinstalada.');
          await loadSkills(false);
        } catch (e) { toast(e.message); btn.disabled = false; btn.textContent = 'Desinstalar'; }
      });
      return;
    }

    if (activeTab === 'studio') {
      const st = studioState;
      const fmts = [['docx', 'Word (.docx)'], ['pptx', 'PowerPoint (.pptx)'], ['xlsx', 'Excel (.xlsx)'], ['pdf', 'PDF (.pdf)'], ['slides', 'Slides HTML (16:9)'], ['html', 'HTML estilizado'], ['txt', 'Texto (.txt)']];
      const themes = [['dark', 'Escuro'], ['light', 'Claro'], ['neon', 'Neon'], ['editorial', 'Editorial']];
      const hints = {
        docx: 'Use # para títulos, listas com - e **negrito**. Gera um arquivo Word editável.',
        pptx: 'Separe slides com ---. Cada slide aceita # Título, uma linha de subtítulo e tópicos com -.',
        xlsx: 'Cole CSV, TSV, tabela Markdown (| a | b |) ou JSON. A primeira linha vira cabeçalho.',
        pdf: 'Markdown simples vira PDF A4 paginado, pronto para baixar e compartilhar.',
        slides: 'Separe slides com ---; gera uma apresentação HTML 16:9 com navegação e impressão.',
        html: 'Markdown simples vira uma página HTML estilizada e imprimível.',
        txt: 'Texto puro salvo no workspace com o título no topo.'
      };
      const files = Array.isArray(filesState.files) ? filesState.files.slice() : [];
      if (!st.selFile && files.length) st.selFile = files[0].name;
      const dl = st.file ? BASE + '/api/files/download?name=' + encodeURIComponent(st.file.name) + '&t=' + encodeURIComponent(window.__ZENCODE_TOKEN__ || '') : '';
      setBody(`
        <div class="kr-card">
          <h3>Criar arquivo no aparelho</h3>
          <p class="kr-sub">Geração 100% local, sem internet. O arquivo é salvo no workspace e fica disponível para baixar e citar no chat.</p>
          <div class="kr-grid-2">
            <label class="kr-sub">Formato<select class="kr-select" id="krStFormat">${fmts.map(([v, l]) => `<option value="${v}" ${st.format === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
            <label class="kr-sub">Tema dos slides<select class="kr-select" id="krStTheme">${themes.map(([v, l]) => `<option value="${v}" ${st.theme === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
          </div>
          <input class="kr-input" id="krStTitle" maxlength="160" autocomplete="off" placeholder="Título (opcional)" value="${esc(st.title || '')}">
          <textarea class="kr-input kr-textarea" id="krStContent" placeholder="Digite ou cole o conteúdo aqui…">${esc(st.content || '')}</textarea>
          <div class="kr-row" style="align-items:stretch">
            <input class="kr-input" id="krStFilename" maxlength="120" autocomplete="off" placeholder="Nome do arquivo (opcional)" value="${esc(st.filename || '')}" style="flex:1 1 190px">
            <button type="button" class="kr-btn primary" id="krStExport" ${st.busy ? 'disabled' : ''}>${st.busy ? 'Gerando…' : 'Gerar arquivo'}</button>
          </div>
          <p class="kr-sub">${esc(hints[st.format] || '')}</p>
          ${st.notice ? `<p class="kr-sub" style="color:var(--kr-ok)">${esc(st.notice)}</p>` : ''}
          ${st.error ? `<p class="kr-sub" style="color:var(--kr-warn)">${esc(st.error)}</p>` : ''}
          ${st.file ? `<div class="kr-row"><span class="kr-mono">${esc(st.file.name)}</span><div class="kr-row" style="gap:6px"><a class="kr-btn primary" href="${dl}" download="${esc(st.file.name)}">Baixar arquivo</a><button type="button" class="kr-btn" id="krStToFiles">Ver em Arquivos</button></div></div>` : ''}
        </div>
        <div class="kr-card">
          <div class="kr-row">
            <div><h3>Extrair texto de documento</h3><p class="kr-sub">Lê .docx, .txt, .md, .csv, .json, .html e .htm do workspace e joga o texto no editor acima.</p></div>
            <button type="button" class="kr-btn" id="krStRefresh">Atualizar arquivos</button>
          </div>
          <div class="kr-row" style="align-items:stretch">
            <select class="kr-select" id="krStFile" style="flex:1 1 190px">${files.length ? files.map(f => `<option value="${esc(f.name)}" ${st.selFile === f.name ? 'selected' : ''}>${esc(f.name)}</option>`).join('') : '<option value="">Nenhum arquivo no workspace</option>'}</select>
            <button type="button" class="kr-btn" id="krStExtract" ${files.length ? '' : 'disabled'}>Extrair texto</button>
            <button type="button" class="kr-btn" id="krStRead" title="Usa a voz do sistema quando disponível">Ouvir texto</button>
          </div>
          ${st.extractNote ? `<p class="kr-sub">${esc(st.extractNote)}</p>` : ''}
        </div>
      `);
      const g = id => body.querySelector('#' + id);
      const snap = () => {
        if (g('krStTitle')) st.title = g('krStTitle').value;
        if (g('krStContent')) st.content = g('krStContent').value;
        if (g('krStFilename')) st.filename = g('krStFilename').value;
        if (g('krStFile')) st.selFile = g('krStFile').value;
      };
      g('krStFormat').onchange = () => { snap(); st.format = g('krStFormat').value; st.notice = ''; st.error = ''; scheduleRender(); };
      g('krStTheme').onchange = () => { snap(); st.theme = g('krStTheme').value; scheduleRender(); };
      g('krStFile').onchange = () => { st.selFile = g('krStFile').value; };
      g('krStRefresh').onclick = async () => { snap(); await loadFiles(); scheduleRender(); };
      const toFiles = g('krStToFiles');
      if (toFiles) toFiles.onclick = () => setActiveTab('files');
      g('krStExport').onclick = async () => {
        snap();
        const content = (st.content || '');
        if (!content.trim()) { toast(st.format === 'pptx' || st.format === 'slides' ? 'Digite o conteúdo dos slides primeiro.' : 'Digite ou extraia um conteúdo primeiro.'); return; }
        st.busy = true; st.notice = ''; st.error = '';
        const btn = g('krStExport');
        btn.disabled = true; btn.textContent = 'Gerando…';
        try {
          const res = await api('/api/studio/export', { method: 'POST', body: { format: st.format, title: st.title || '', content, filename: st.filename || '', theme: st.theme } });
          st.busy = false;
          st.file = res.file && res.file.name ? res.file : { name: res.name };
          st.notice = 'Arquivo gerado: ' + res.name + ' · ' + fmtBytes(res.bytes || 0);
          if (Array.isArray(res.files)) filesState = { ...filesState, files: res.files, dir: res.dir || filesState.dir, loaded: true };
          toast('Arquivo gerado no workspace.');
        } catch (e) {
          st.busy = false; st.error = e.message;
          toast(e.message);
        }
        if (!backdrop.hidden && activeTab === 'studio') scheduleRender();
      };
      g('krStExtract').onclick = async () => {
        snap();
        const name = st.selFile || (g('krStFile') ? g('krStFile').value : '');
        if (!name) { toast('Envie um arquivo em Arquivos primeiro.'); return; }
        const btn = g('krStExtract');
        btn.disabled = true; btn.textContent = 'Extraindo…';
        try {
          const res = await api('/api/studio/extract', { method: 'POST', body: { name } });
          st.title = st.title || String(res.name || name).replace(/\.[^.]+$/, '');
          st.content = res.text || '';
          st.file = null; st.busy = false; st.error = '';
          st.extractNote = 'Texto extraído de ' + res.name + ' (' + Number(res.chars || 0) + ' caracteres' + (res.truncated ? ', truncado' : '') + ').';
          st.notice = 'Conteúdo carregado no editor acima.';
          toast('Texto extraído.');
        } catch (e) {
          st.error = e.message; st.extractNote = '';
          toast(e.message);
        }
        if (!backdrop.hidden && activeTab === 'studio') scheduleRender();
      };
      g('krStRead').onclick = () => {
        snap();
        const txt = (st.content || '').trim();
        if (!txt) { toast('Gere ou extraia um texto primeiro.'); return; }
        if (!('speechSynthesis' in window) || typeof SpeechSynthesisUtterance === 'undefined') { toast('Leitura em voz alta não está disponível neste aparelho.'); return; }
        const readBtn = g('krStRead');
        try {
          if (window.speechSynthesis.speaking) { window.speechSynthesis.cancel(); if (readBtn) readBtn.textContent = 'Ouvir texto'; toast('Leitura interrompida.'); return; }
          const u = new SpeechSynthesisUtterance(txt.slice(0, 5000));
          u.lang = 'pt-BR'; u.rate = 1.02;
          const voices = window.speechSynthesis.getVoices ? window.speechSynthesis.getVoices() : [];
          const pt = voices.find(v => /^pt/i.test(v.lang || ''));
          if (pt) u.voice = pt;
          const done = () => { const b = g('krStRead'); if (b) b.textContent = 'Ouvir texto'; };
          u.onend = done;
          u.onerror = () => { done(); toast('Não foi possível ler o texto neste aparelho.'); };
          if (readBtn) readBtn.textContent = 'Parar leitura';
          window.speechSynthesis.speak(u);
          toast('Lendo em voz alta…');
        } catch (e) { toast('Leitura em voz alta não está disponível neste aparelho.'); }
      };
      return;
    }

    if (activeTab === 'dev') {
      const d = devState.data || {};
      const dna = d.dna || null;
      const arch = (dna && dna.architecture) || {};
      const cps = Array.isArray(d.checkpoints) ? d.checkpoints : [];
      const bugs = Array.isArray(d.bugs) ? d.bugs : [];
      const queueObj = d.overnight && Array.isArray(d.overnight.tasks) ? d.overnight : { tasks: [] };
      const tasks = queueObj.tasks;
      const an = devState.analysis;
      const dirVal = devState.dir || d.directory || '';
      const call = (action, extra = {}) => api('/api/dev', { method: 'POST', body: { action, directory: devState.dir || '', ...extra } });
      const absorb = res => {
        if (!devState.data) devState.data = {};
        if (res.directory) { devState.dir = res.directory; devState.data.directory = res.directory; }
        for (const k of ['dna', 'context', 'checkpoints', 'bugs', 'overnight', 'report']) if (res[k] !== undefined) devState.data[k] = res[k];
      };
      const ovLabels = { queued: 'na fila', running: 'rodando', ready: 'pronto', approved: 'aprovado', rejected: 'rejeitado', failed: 'falhou' };
      setBody(`
        <div class="kr-card">
          <h3>Projeto</h3>
          <p class="kr-sub">Tudo fica salvo no próprio aparelho. Use o caminho do workspace ou de uma pasta acessível.</p>
          <div class="kr-row" style="align-items:stretch">
            <input class="kr-input" id="krDevDir" style="flex:1 1 220px" placeholder="${esc(d.directory || 'workspace')}" value="${esc(dirVal)}">
            <button type="button" class="kr-btn primary" id="krDevOpen" ${devState.loading ? 'disabled' : ''}>${devState.loading ? 'Abrindo…' : 'Abrir projeto'}</button>
            <button type="button" class="kr-btn" id="krDevReload">Atualizar</button>
          </div>
          ${devState.error ? `<p class="kr-sub" style="color:var(--kr-warn)">${esc(devState.error)}</p>` : ''}
          ${d.directory ? `<p class="kr-sub">Pasta ativa: <span class="kr-mono">${esc(d.directory)}</span>${d.hash ? ' · ' + esc(d.hash) : ''}</p>` : ''}
        </div>
        <div class="kr-card">
          <div class="kr-row"><h3>Project DNA</h3><span class="kr-tag">${dna ? esc(dna.name || 'detectado') : 'não detectado'}</span></div>
          <p class="kr-sub">Mapa do projeto para o OpenCode entender stack, scripts e decisões sem reler tudo.</p>
          ${dna ? `
            <div class="kr-cats">${(arch.languages || []).map(v => `<span class="kr-tag">${esc(v)}</span>`).join('')}${(arch.frameworks || []).map(v => `<span class="kr-tag">${esc(v)}</span>`).join('')}${arch.packageManager ? `<span class="kr-tag">${esc(arch.packageManager)}</span>` : ''}</div>
            ${Array.isArray(arch.entrypoints) && arch.entrypoints.length ? `<p class="kr-sub">Entradas: <span class="kr-mono">${esc(arch.entrypoints.join(', '))}</span></p>` : ''}
            <div class="kr-row" style="gap:8px">
              <input class="kr-input" id="krDevDnaName" maxlength="120" autocomplete="off" placeholder="Nome do projeto" value="${esc(devState.dnaName || dna.name || '')}" style="flex:1 1 180px">
              <button type="button" class="kr-btn" id="krDevDnaDetect">Detectar stack</button>
            </div>
            <textarea class="kr-input kr-textarea" id="krDevDnaNotes" style="min-height:80px" placeholder="Notas para os agentes (arquitetura, comandos, cuidados)…">${esc(devState.dnaNotes || dna.notes || '')}</textarea>
            <div class="kr-row"><span class="kr-sub">${Object.keys(dna.scripts || {}).length} script(s) · ${(dna.conventions || []).length} convenção(ões) · ${(dna.decisions || []).length} decisão(ões)</span><button type="button" class="kr-btn primary" id="krDevDnaSave">Salvar DNA</button></div>
          ` : `<div class="kr-row"><span class="kr-sub">Detecte a stack do projeto para criar o DNA.</span><button type="button" class="kr-btn primary" id="krDevDnaDetect">Detectar stack</button></div>`}
          ${d.context ? `<details><summary class="kr-sub" style="cursor:pointer">Ver contexto gerado para o OpenCode</summary><pre class="kr-logbox" style="margin-top:8px">${esc(d.context)}</pre></details>` : ''}
        </div>
        <div class="kr-card">
          <div class="kr-row"><h3>Time Machine local (${cps.length})</h3><span class="kr-sub">checkpoints .zip do projeto</span></div>
          <div class="kr-row" style="align-items:stretch">
            <input class="kr-input" id="krDevTmLabel" maxlength="120" autocomplete="off" placeholder="Descrição do checkpoint (opcional)" value="${esc(devState.tmLabel || '')}" style="flex:1 1 200px">
            <button type="button" class="kr-btn primary" id="krDevTmCreate">Criar checkpoint</button>
          </div>
          ${cps.length ? cps.slice(0, 20).map(c => `
            <div class="kr-agent-row">
              <div style="min-width:0">
                <strong style="font-size:12.5px">${esc(c.label || 'Checkpoint')}</strong>
                <p class="kr-sub">${esc(fmtWhen(Date.parse(c.createdAt) || 0) || c.createdAt || '')} · ${Number(c.fileCount || 0)} arquivo(s) · ${fmtBytes(c.bytes || 0)}${c.restoredAt ? ' · restaurado' : ''}</p>
              </div>
              <div class="kr-row" style="gap:6px">
                <button type="button" class="kr-btn" data-tm-rs="${esc(c.id)}">Restaurar</button>
                <button type="button" class="kr-btn danger" data-tm-rm="${esc(c.id)}">Remover</button>
              </div>
            </div>`).join('') : '<p class="kr-sub">Nenhum checkpoint ainda. Crie antes de mudanças arriscadas.</p>'}
          ${cps.length > 20 ? `<p class="kr-sub">Mostrando os 20 mais recentes de ${cps.length}.</p>` : ''}
        </div>
        <div class="kr-card">
          <div class="kr-row"><h3>Autofix de erros</h3><span class="kr-sub">analisa saída de terminal</span></div>
          <p class="kr-sub">Cole um erro de build, teste ou terminal. O ${BRAND} extrai arquivo/linha e monta um prompt de correção.</p>
          <textarea class="kr-input kr-textarea" id="krDevErrText" style="min-height:90px" placeholder="Cole aqui a saída do erro…">${esc(devState.errText || '')}</textarea>
          <div class="kr-row" style="gap:8px">
            <input class="kr-input" id="krDevErrCmd" placeholder="Comando executado (opcional)" value="${esc(devState.errCmd || '')}" style="flex:1 1 190px">
            <input class="kr-input" id="krDevErrCode" type="number" placeholder="Exit code" value="${esc(devState.errCode || '')}" style="flex:0 1 110px">
            <button type="button" class="kr-btn primary" id="krDevErrAnalyze">Analisar erro</button>
          </div>
          ${an ? `
            <div class="kr-logbox" style="max-height:none">
              <strong>${esc(an.summary || an.category || 'Diagnóstico')}</strong>
              Categoria: ${esc(an.category || 'unknown')} · confiança ${esc(an.confidence || 'baixa')}${an.file ? ' · arquivo ' + esc(an.file) + (an.line ? ':' + esc(an.line) : '') + (an.column ? ':' + esc(an.column) : '') : ''}${an.code ? ' · código ' + esc(an.code) : ''}${an.suggestedCommand ? ' · comando ' + esc(an.suggestedCommand) : ''}
            </div>
            ${devState.prompt ? `<textarea class="kr-input kr-textarea" id="krDevPrompt" readonly style="min-height:100px">${esc(devState.prompt)}</textarea><div class="kr-row"><span class="kr-sub">Prompt de correção pronto para colar no OpenCode.</span><button type="button" class="kr-btn primary" id="krDevCopyPrompt">Copiar prompt</button></div>` : ''}
          ` : ''}
        </div>
        <div class="kr-card">
          <div class="kr-row"><h3>Registro de bugs (${bugs.length})</h3><span class="kr-sub">captura local para relatório</span></div>
          <p class="kr-sub">O registro guarda título, notas, URL e logs para gerar um relatório copiável para o OpenCode.</p>
          <input class="kr-input" id="krDevBugTitle" maxlength="200" autocomplete="off" placeholder="Título do bug" value="${esc(devState.bugTitle || '')}">
          <input class="kr-input" id="krDevBugNotes" placeholder="Passos ou descrição (opcional)" value="${esc(devState.bugNotes || '')}">
          <textarea class="kr-input kr-textarea" id="krDevBugLogs" style="min-height:70px" placeholder="Logs ou erros do console (opcional, uma linha por registro)…">${esc(devState.bugLogs || '')}</textarea>
          <div class="kr-row"><span class="kr-sub">A URL atual é anexada automaticamente.</span><button type="button" class="kr-btn primary" id="krDevBugSave">Salvar bug</button></div>
          ${devState.bugPrompt ? `<pre class="kr-logbox">${esc(devState.bugPrompt)}</pre><div class="kr-row"><span class="kr-sub">Relatório do bug pronto para enviar.</span><button type="button" class="kr-btn" id="krDevBugCopy">Copiar relatório</button></div>` : ''}
          ${bugs.length ? bugs.slice(0, 15).map(b => `
            <div class="kr-agent-row">
              <div style="min-width:0">
                <strong style="font-size:12.5px">${esc(b.title || 'Bug')}</strong>
                <p class="kr-sub">${esc(fmtWhen(Date.parse(b.createdAt) || 0) || b.createdAt || '')}${b.notes ? ' · ' + esc(b.notes) : ''}${Array.isArray(b.logs) && b.logs.length ? ' · ' + b.logs.length + ' log(s)' : ''}</p>
              </div>
              <div class="kr-row" style="gap:6px">
                <button type="button" class="kr-btn" data-bug-report="${esc(b.id)}">Relatório</button>
                <button type="button" class="kr-btn danger" data-bug-rm="${esc(b.id)}">Remover</button>
              </div>
            </div>`).join('') : '<p class="kr-sub">Nenhum bug registrado.</p>'}
        </div>
        <div class="kr-card">
          <div class="kr-row"><h3>Modo Madrugada (${tasks.length})</h3><span class="kr-sub">fila de tarefas para rodar depois</span></div>
          <p class="kr-sub">Organize tarefas para deixar rodando no OpenCode quando quiser. Cada tarefa gera um prompt copiável com critérios e comando de teste.</p>
          <input class="kr-input" id="krDevOvTitle" maxlength="200" autocomplete="off" placeholder="Título da tarefa" value="${esc(devState.ovTitle || '')}">
          <textarea class="kr-input kr-textarea" id="krDevOvPrompt" style="min-height:80px" placeholder="Prompt completo da tarefa…">${esc(devState.ovPrompt || '')}</textarea>
          <div class="kr-row" style="align-items:stretch">
            <input class="kr-input" id="krDevOvTest" placeholder="Comando de teste (opcional)" value="${esc(devState.ovTest || '')}" style="flex:1 1 190px">
            <button type="button" class="kr-btn primary" id="krDevOvAdd">Adicionar à fila</button>
            ${tasks.length ? '<button type="button" class="kr-btn danger" id="krDevOvClear">Limpar fila</button>' : ''}
          </div>
          ${tasks.length ? tasks.map(t => `
            <div class="kr-agent-row">
              <div style="min-width:0">
                <strong style="font-size:12.5px">${esc(t.title || 'Tarefa')}</strong>
                <p class="kr-sub"><span class="kr-tag">${esc(ovLabels[t.status] || t.status || 'na fila')}</span> ${esc(fmtWhen(Date.parse(t.createdAt) || 0) || t.createdAt || '')}${t.testCommand ? ' · teste: <span class="kr-mono">' + esc(t.testCommand) + '</span>' : ''}</p>
                ${t.summary ? `<p class="kr-sub">${esc(t.summary)}</p>` : ''}
                ${t.error ? `<p class="kr-sub" style="color:var(--kr-warn)">${esc(t.error)}</p>` : ''}
                <div class="kr-row" style="gap:6px;justify-content:flex-start;margin-top:6px">
                  ${t.status === 'queued' ? `<button type="button" class="kr-btn" data-ov-status="running" data-ov-id="${esc(t.id)}">Iniciar</button>` : ''}
                  ${t.status === 'running' ? `<button type="button" class="kr-btn" data-ov-status="ready" data-ov-id="${esc(t.id)}">Pronto</button><button type="button" class="kr-btn danger" data-ov-status="failed" data-ov-id="${esc(t.id)}">Falhou</button>` : ''}
                  ${t.status === 'ready' ? `<button type="button" class="kr-btn primary" data-ov-status="approved" data-ov-id="${esc(t.id)}">Aprovar</button><button type="button" class="kr-btn" data-ov-status="rejected" data-ov-id="${esc(t.id)}">Rejeitar</button>` : ''}
                  ${(t.status === 'failed' || t.status === 'rejected') ? `<button type="button" class="kr-btn" data-ov-status="queued" data-ov-id="${esc(t.id)}">Reabrir</button>` : ''}
                  <button type="button" class="kr-btn" data-ov-copy="${esc(t.id)}">Copiar prompt</button>
                  <button type="button" class="kr-btn danger" data-ov-rm="${esc(t.id)}">Remover</button>
                </div>
              </div>
            </div>`).join('') : '<p class="kr-sub">Nenhuma tarefa na fila.</p>'}
          ${d.report ? `<details><summary class="kr-sub" style="cursor:pointer">Relatório do Modo Madrugada</summary><pre class="kr-logbox" style="margin-top:8px">${esc(d.report)}</pre></details><div class="kr-row"><span class="kr-sub">Resumo copiável para acompanhar o andamento.</span><button type="button" class="kr-btn" id="krDevOvCopyReport">Copiar relatório</button></div>` : ''}
        </div>
      `);
      const g = id => body.querySelector('#' + id);
      const keep = (id, prev) => { const el = g(id); return el ? el.value : prev; };
      const sync = () => {
        const dirEl = g('krDevDir');
        if (dirEl && dirEl.value.trim()) devState.dir = dirEl.value.trim();
        devState.dnaName = keep('krDevDnaName', devState.dnaName);
        devState.dnaNotes = keep('krDevDnaNotes', devState.dnaNotes);
        devState.tmLabel = keep('krDevTmLabel', devState.tmLabel);
        devState.errText = keep('krDevErrText', devState.errText);
        devState.errCmd = keep('krDevErrCmd', devState.errCmd);
        devState.errCode = keep('krDevErrCode', devState.errCode);
        devState.bugTitle = keep('krDevBugTitle', devState.bugTitle);
        devState.bugNotes = keep('krDevBugNotes', devState.bugNotes);
        devState.bugLogs = keep('krDevBugLogs', devState.bugLogs);
        devState.ovTitle = keep('krDevOvTitle', devState.ovTitle);
        devState.ovPrompt = keep('krDevOvPrompt', devState.ovPrompt);
        devState.ovTest = keep('krDevOvTest', devState.ovTest);
      };
      const rerender = () => { if (!backdrop.hidden && activeTab === 'dev') scheduleRender(); };
      g('krDevOpen').onclick = async () => {
        sync();
        devState.dir = (g('krDevDir').value || '').trim();
        devState.data = null; devState.loaded = false; devState.loading = true; devState.error = '';
        devState.analysis = null; devState.prompt = ''; devState.bugPrompt = '';
        devState.dnaName = ''; devState.dnaNotes = ''; devState.tmLabel = ''; devState.errText = ''; devState.errCmd = ''; devState.errCode = '';
        devState.bugTitle = ''; devState.bugNotes = ''; devState.bugLogs = ''; devState.ovTitle = ''; devState.ovPrompt = ''; devState.ovTest = '';
        rerender();
        await loadDev();
      };
      g('krDevReload').onclick = async () => { sync(); devState.loading = true; rerender(); await loadDev(); };
      g('krDevDnaDetect').onclick = async () => {
        sync();
        try { const res = await call('dna.detect'); absorb(res); devState.dnaName = res.dna.name || ''; devState.dnaNotes = res.dna.notes || ''; devState.error = ''; toast('Stack detectada.'); }
        catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      };
      const dnaSave = g('krDevDnaSave');
      if (dnaSave) dnaSave.onclick = async () => {
        sync();
        try {
          const res = await call('dna.save', { name: devState.dnaName, notes: devState.dnaNotes });
          absorb(res); devState.dnaName = res.dna.name || ''; devState.dnaNotes = res.dna.notes || ''; devState.error = '';
          toast('Project DNA salvo.');
        } catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      };
      g('krDevTmCreate').onclick = async () => {
        sync();
        try {
          const res = await call('tm.create', { label: devState.tmLabel || '' });
          absorb(res); devState.tmLabel = ''; devState.error = '';
          toast('Checkpoint criado (' + Number((res.checkpoint && res.checkpoint.fileCount) || 0) + ' arquivo(s)).');
        } catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      };
      body.querySelectorAll('[data-tm-rs]').forEach(btn => btn.onclick = async () => {
        const id = btn.dataset.tmRs;
        if (!confirm('Restaurar este checkpoint? Os arquivos atuais do projeto serão substituídos.')) return;
        sync(); btn.disabled = true; btn.textContent = 'Restaurando…';
        try { const res = await call('tm.restore', { id }); absorb(res); devState.error = ''; toast(Number(res.restored || 0) + ' arquivo(s) restaurado(s).'); }
        catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      });
      body.querySelectorAll('[data-tm-rm]').forEach(btn => btn.onclick = async () => {
        const id = btn.dataset.tmRm;
        if (!confirm('Remover este checkpoint?')) return;
        sync();
        try { const res = await call('tm.delete', { id }); absorb(res); devState.error = ''; toast('Checkpoint removido.'); }
        catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      });
      g('krDevErrAnalyze').onclick = async () => {
        sync();
        if (!(devState.errText || '').trim()) { toast('Cole a saída do erro ou do terminal primeiro.'); return; }
        const btn = g('krDevErrAnalyze'); btn.disabled = true; btn.textContent = 'Analisando…';
        try {
          const res = await call('term.analyze', { output: devState.errText, command: devState.errCmd, exit_code: devState.errCode });
          devState.analysis = res.diagnostic || null; devState.prompt = res.prompt || ''; devState.error = '';
          toast(res.diagnostic ? ('Erro identificado: ' + (res.diagnostic.category || 'unknown')) : 'Não foi possível identificar um erro conhecido.');
        } catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      };
      const copyPrompt = g('krDevCopyPrompt');
      if (copyPrompt) copyPrompt.onclick = () => copyClip(devState.prompt, 'Prompt copiado.');
      g('krDevBugSave').onclick = async () => {
        sync();
        if (!(devState.bugTitle || '').trim()) { toast('Informe o título do bug.'); const el = g('krDevBugTitle'); if (el) el.focus(); return; }
        const btn = g('krDevBugSave'); btn.disabled = true; btn.textContent = 'Salvando…';
        try {
          const res = await call('bug.save', { title: devState.bugTitle, notes: devState.bugNotes, logs: devState.bugLogs, url: String(location.href || '') });
          absorb(res); devState.bugPrompt = res.prompt || '';
          devState.bugTitle = ''; devState.bugNotes = ''; devState.bugLogs = ''; devState.error = '';
          toast('Bug registrado no projeto.');
        } catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      };
      const bugCopy = g('krDevBugCopy');
      if (bugCopy) bugCopy.onclick = () => copyClip(devState.bugPrompt, 'Relatório copiado.');
      body.querySelectorAll('[data-bug-report]').forEach(btn => btn.onclick = async () => {
        sync();
        try { const res = await call('bug.report', { id: btn.dataset.bugReport }); absorb(res); devState.bugPrompt = res.prompt || ''; devState.error = ''; toast('Relatório gerado.'); }
        catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      });
      body.querySelectorAll('[data-bug-rm]').forEach(btn => btn.onclick = async () => {
        if (!confirm('Remover este registro de bug?')) return;
        sync();
        try { const res = await call('bug.delete', { id: btn.dataset.bugRm }); absorb(res); devState.bugPrompt = ''; devState.error = ''; toast('Bug removido.'); }
        catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      });
      g('krDevOvAdd').onclick = async () => {
        sync();
        if (!(devState.ovTitle || '').trim()) { toast('Informe o título da tarefa.'); const el = g('krDevOvTitle'); if (el) el.focus(); return; }
        if (!(devState.ovPrompt || '').trim()) { toast('Informe o prompt da tarefa.'); const el = g('krDevOvPrompt'); if (el) el.focus(); return; }
        const btn = g('krDevOvAdd'); btn.disabled = true; btn.textContent = 'Adicionando…';
        try {
          const res = await call('overnight.add', { title: devState.ovTitle, prompt: devState.ovPrompt, test_command: devState.ovTest || '' });
          absorb(res); devState.ovTitle = ''; devState.ovPrompt = ''; devState.ovTest = ''; devState.error = '';
          toast('Tarefa adicionada à fila.');
        } catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      };
      body.querySelectorAll('[data-ov-status]').forEach(btn => btn.onclick = async () => {
        sync(); btn.disabled = true;
        try { const res = await call('overnight.update', { id: btn.dataset.ovId, status: btn.dataset.ovStatus }); absorb(res); devState.error = ''; toast('Status: ' + (ovLabels[btn.dataset.ovStatus] || btn.dataset.ovStatus) + '.'); }
        catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      });
      body.querySelectorAll('[data-ov-copy]').forEach(btn => btn.onclick = () => {
        const t = tasks.find(x => x.id === btn.dataset.ovCopy);
        if (!t) return;
        const text = String(t.prompt || '') + (t.testCommand ? '\n\nComando de teste: ' + t.testCommand : '');
        copyClip(text, 'Prompt da tarefa copiado.');
      });
      body.querySelectorAll('[data-ov-rm]').forEach(btn => btn.onclick = async () => {
        if (!confirm('Remover esta tarefa da fila?')) return;
        sync();
        try { const res = await call('overnight.remove', { id: btn.dataset.ovRm }); absorb(res); devState.error = ''; toast('Tarefa removida.'); }
        catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      });
      const ovClear = g('krDevOvClear');
      if (ovClear) ovClear.onclick = async () => {
        if (!confirm('Limpar todas as tarefas do Modo Madrugada?')) return;
        sync();
        try { const res = await call('overnight.clear'); absorb(res); devState.error = ''; toast('Fila limpa.'); }
        catch (e) { devState.error = e.message; toast(e.message); }
        rerender();
      };
      const ovCopyReport = g('krDevOvCopyReport');
      if (ovCopyReport) ovCopyReport.onclick = () => copyClip((devState.data && devState.data.report) || '', 'Relatório copiado.');
      return;
    }

    const rd = runtimeState.data || null;
    const oc = (rd && rd.opencode) || {};
    const dm = (rd && rd.daemon) || {};
    const runtimeTag = runtimeState.loading
      ? 'verificando…'
      : (runtimeState.error ? 'offline' : (rd && rd.ready ? 'pronto ✓' : (rd && rd.restarting ? 'reiniciando…' : 'incompleto')));
    const backupStamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
    const backupToken = encodeURIComponent(window.__ZENCODE_TOKEN__ || '');
    const backupCard = `
      <div class="kr-card">
        <h3>Backup e diagnóstico</h3>
        <p class="kr-sub">O backup salva configurações, agentes, skills e plugins instalados em um arquivo ZIP. A restauração aplica o conteúdo do arquivo no aparelho.</p>
        <div class="kr-row" style="gap:8px;justify-content:flex-start;flex-wrap:wrap">
          <a class="kr-btn" id="krBackupDownload" href="${BASE}/api/backup/export?name=zencode-backup-${backupStamp}.zip&t=${backupToken}" download="zencode-backup-${backupStamp}.zip">Baixar backup</a>
          <button type="button" class="kr-btn" id="krBackupRestore">Restaurar backup</button>
          <input type="file" id="krBackupFile" accept=".zip,application/zip" hidden>
          <a class="kr-btn" id="krDiagDownload" href="${BASE}/api/diagnostics/export?name=zencode-diagnostico-${backupStamp}.json&t=${backupToken}" download="zencode-diagnostico-${backupStamp}.json">Baixar diagnóstico</a>
        </div>
        <p class="kr-sub" id="krBackupStatus">O diagnóstico inclui versão, runtime, permissões, plugins e logs recentes, sem senhas ou tokens.</p>
      </div>`;
    const runtimeCard = window.__zencodeMobile ? `
      <div class="kr-card">
        <div class="kr-row"><h3>Runtime do ZenCode</h3><span class="kr-tag">${esc(runtimeTag)}</span></div>
        <p class="kr-sub">Proxy ${rd && rd.proxy && rd.proxy.ok ? 'ativo ✓' : 'verificando'} · OpenCode ${oc.ok ? 'conectado ✓' : esc(oc.error || 'iniciando…')} · Daemon ${dm.ok ? 'conectado ✓' : esc(dm.error || 'iniciando…')}</p>
        ${runtimeState.error ? `<p class="kr-sub" style="color:var(--kr-warn)">${esc(runtimeState.error)}</p>` : ''}
        <div class="kr-row" style="gap:8px;justify-content:flex-start;flex-wrap:wrap">
          <button type="button" class="kr-btn" id="krRuntimeRefresh" ${runtimeState.loading ? 'disabled' : ''}>Atualizar status</button>
          <button type="button" class="kr-btn primary" id="krRuntimeRestart" ${!rd || rd.restarting || !rd.restart_supported ? 'disabled' : ''}>${rd && rd.restarting ? 'Reiniciando…' : 'Reiniciar runtime'}</button>
        </div>
      </div>` : '';
    const ud = updateState.data || null;
    const updateTag = updateState.loading
      ? 'verificando…'
      : (!updateState.loaded ? 'não verificado' : (updateState.error ? 'erro' : (ud && ud.available ? 'disponível' : 'atualizado ✓')));
    const updateCard = window.__zencodeMobile ? `
      <div class="kr-card">
        <div class="kr-row"><h3>Atualização do ZenCode</h3><span class="kr-tag">${esc(updateTag)}</span></div>
        <p class="kr-sub">Versão instalada: <span class="kr-mono">v${esc(VERSION)}</span>${ud && ud.latest ? ` · Última: <span class="kr-mono">v${esc(ud.latest)}</span>` : ''}</p>
        ${updateState.error ? `<p class="kr-sub" style="color:var(--kr-warn)">${esc(updateState.error)}</p>` : ''}
        ${ud && ud.available ? `<p class="kr-sub">Tamanho do APK: ${esc(ud.size ? fmtBytes(ud.size) : '—')} · checksum SHA-256 ${ud.sha256 ? 'disponível ✓' : 'ausente'}</p><div class="kr-release" id="krReleaseNotes">${renderReleaseNotes(ud.notes || 'Nova versão disponível.')}</div>` : ''}
        <p class="kr-sub" id="krUpdateStatus"></p>
        <div class="kr-row" style="gap:8px;justify-content:flex-start;flex-wrap:wrap">
          <button type="button" class="kr-btn" id="krUpdateCheck" ${updateState.loading ? 'disabled' : ''}>${updateState.loading ? 'Verificando…' : 'Verificar atualização'}</button>
          ${ud && ud.available ? `<button type="button" class="kr-btn primary" id="krUpdateInstall">${window.ZenCodeNative && window.ZenCodeNative.downloadUpdate ? 'Baixar e instalar' : 'Abrir download'}</button>` : ''}
        </div>
      </div>` : '';
    setBody(`
      <div class="kr-card">
        <h3>Preferências do ZenCode</h3>
        <div class="kr-row"><span>Iniciar o ZenCode com o sistema</span><input class="kr-switch" type="checkbox" data-cfg="start_with_windows" ${cfg.start_with_windows !== false ? 'checked' : ''}></div>
        <div class="kr-row"><span>Mostrar wordmark do ZenCode na tela inicial</span><input class="kr-switch" type="checkbox" data-cfg="zencode_wordmark" ${cfg.zencode_wordmark !== false ? 'checked' : ''}></div>
        <div class="kr-row"><span>Mostrar botão flutuante do ZenCode</span><input class="kr-switch" type="checkbox" data-cfg="mobile_fab_visible" ${cfg.mobile_fab_visible !== false ? 'checked' : ''}></div>
        <div class="kr-row"><span>Botão flutuante compacto (só ícone)</span><input class="kr-switch" type="checkbox" data-cfg="mobile_fab_compact" ${cfg.mobile_fab_compact === true ? 'checked' : ''}></div>
        ${window.__zencodeMobile ? `
        <div class="kr-row"><span>Modo controle total (executar sem pedir aprovação)</span><input class="kr-switch" type="checkbox" data-cfg="full_access" ${cfg.full_access === true ? 'checked' : ''}></div>
        <p class="kr-sub" style="color:var(--kr-warn)">Com o controle total ativado, o agente pode executar comandos, instalar pacotes, baixar, extrair e alterar arquivos sem confirmação a cada ação. Use apenas quando confiar nas instruções e no modelo; o Android ainda pode pedir confirmação para instalar apps ou acessar a memória.</p>` : ''}
        <p class="kr-sub">Integração app.asar: ${asar.patched ? 'Ativa ✓' : 'Pendente'} · Backup original: ${asar.backup_exists ? 'Salvo ✓' : '—'}${asar.opencode_version ? ' · OpenCode ' + esc(asar.opencode_version) : ''}</p>
        ${asar.legacy_patch ? '<p class="kr-sub" style="color:var(--kr-warn)">Limpeza pendente: bloco legado (opennexus-extras) detectado no app.asar. Feche o OpenCode e rode o ZenCode para limpar.</p>' : ''}
        ${asar.integrity_locked ? '<p class="kr-sub" style="color:var(--kr-warn)">Esta build do OpenCode exige integridade assinada do app.asar (Electron fuse ativo); a injeção automática foi bloqueada para manter o binário íntegro.</p>' : ''}
        ${asar.restored_by_guard ? '<p class="kr-sub" style="color:var(--kr-warn)">O guard reverteu o patch anterior automaticamente após duas inicializações sem confirmação de saúde.</p>' : ''}
        ${asar.auto_repatch ? '<p class="kr-sub" style="color:var(--kr-ok)">Re-patch automático aplicado com sucesso após atualização do OpenCode.</p>' : ''}
        <p class="kr-sub">Registry: <span class="kr-mono">${esc(cfg.registry_url || 'https://kore-plugins.vercel.app/api/plugins')}</span></p>
      </div>
      ${backupCard}
      ${runtimeCard}
      ${updateCard}
      <div class="kr-card">
        <h3>Conexão, aparência e plugins</h3>
        <div class="kr-row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap">
          <button type="button" class="kr-btn" data-open-tab="network">Conexão &amp; limite</button>
          <button type="button" class="kr-btn" data-open-tab="themes">Aparência &amp; temas</button>
          <button type="button" class="kr-btn" data-open-tab="plugins">Loja de plugins</button>
          <button type="button" class="kr-btn" data-open-tab="files">Arquivos</button>
        </div>
      </div>
      <div class="kr-card">
        <h3>Restauração limpa</h3>
        <p class="kr-sub">Remove a integração do ZenCode e devolve o OpenCode Desktop exatamente ao estado original do backup.</p>
        <div><button type="button" class="kr-btn danger" id="krUninstall">Desinstalar ZenCode e restaurar OpenCode</button></div>
      </div>
    `);
    body.querySelectorAll('[data-open-tab]').forEach(btn => {
      btn.onclick = () => setActiveTab(btn.dataset.openTab);
    });
    body.querySelectorAll('[data-cfg]').forEach(el => {
      el.onchange = async () => {
        const val = el.type === 'checkbox' ? el.checked : el.value;
        if (el.dataset.cfg === 'full_access' && val && !confirm('Ativar o Modo controle total? O agente poderá executar comandos, instalar pacotes, baixar, extrair e alterar arquivos sem pedir autorização a cada ação.')) {
          el.checked = false;
          return;
        }
        try {
          const res = await api('/api/settings', { method: 'POST', body: { [el.dataset.cfg]: val } });
          if (!state.settings) state.settings = {};
          state.settings[el.dataset.cfg] = val;
          if (el.dataset.cfg === 'zencode_wordmark') wmStyle.textContent = val ? (WORDMARK_CSS || '') : '';
          if (el.dataset.cfg === 'mobile_fab_visible' || el.dataset.cfg === 'mobile_fab_compact') applyFabPrefs();
          if (el.dataset.cfg === 'full_access') {
            if (val) setFullAccessMinimized(false);
            applyFullAccessBanner();
          }
          if (el.dataset.cfg === 'full_access') {
            if (res && res.android_policy && res.android_policy !== 'ok' && res.android_policy !== 'fora do APK') toast('Configuração salva, mas a política Android não foi aplicada: ' + res.android_policy);
            else toast(val ? 'Modo controle total ativado: o agente executará ações sem pedir aprovação.' : 'Modo controle total desativado: comandos voltam a pedir aprovação.');
          } else {
            toast('Configuração salva.');
          }
        } catch (e) {
          if (el.type === 'checkbox') el.checked = !val;
          toast(e.message);
        }
      };
    });
    const rtRefresh = body.querySelector('#krRuntimeRefresh');
    if (rtRefresh) rtRefresh.onclick = () => loadRuntimeStatus();
    const rtRestart = body.querySelector('#krRuntimeRestart');
    if (rtRestart) rtRestart.onclick = async () => {
      rtRestart.disabled = true;
      rtRestart.textContent = 'Reiniciando…';
      await restartRuntime();
    };
    const upCheck = body.querySelector('#krUpdateCheck');
    if (upCheck) upCheck.onclick = () => loadUpdateInfo();
    const upInstall = body.querySelector('#krUpdateInstall');
    if (upInstall) upInstall.onclick = () => startApkDownload(ud);
    const backupFile = body.querySelector('#krBackupFile');
    const backupRestore = body.querySelector('#krBackupRestore');
    const backupStatus = body.querySelector('#krBackupStatus');
    if (backupFile && backupRestore) {
      backupRestore.onclick = () => backupFile.click();
      backupFile.onchange = async () => {
        const file = backupFile.files && backupFile.files[0];
        if (!file) return;
        if (!confirm('Restaurar o backup "' + file.name + '"? Configurações, agentes, skills e plugins do arquivo serão aplicados no aparelho.')) {
          backupFile.value = '';
          return;
        }
        backupRestore.disabled = true;
        if (backupStatus) backupStatus.textContent = 'Enviando e restaurando backup…';
        try {
          const res = await fetch(BASE + '/api/backup/restore?t=' + encodeURIComponent(window.__ZENCODE_TOKEN__ || ''), { method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: file });
          let data = {};
          try { data = await res.json(); } catch (e) {}
          if (!res.ok || data.ok === false) throw new Error(data.error || ('HTTP ' + res.status));
          if (backupStatus) backupStatus.textContent = (data.message || 'Backup restaurado.') + ' Agentes: ' + Number(data.agents || 0) + ' · Skills: ' + Number(data.skills || 0) + ' · Plugins: ' + Number(data.plugins || 0) + '.';
          toast('Backup restaurado!');
          await refresh(false);
        } catch (e) {
          if (backupStatus) backupStatus.textContent = 'Falha ao restaurar: ' + e.message;
          toast('Falha ao restaurar backup: ' + e.message);
        } finally {
          backupRestore.disabled = false;
          backupFile.value = '';
        }
      };
    }
    body.querySelector('#krUninstall').onclick = async () => {
      if (!confirm('Desinstalar o ZenCode e restaurar o OpenCode Desktop original?')) return;
      try { const r = await api('/api/uninstall', { method: 'POST', body: {} }); toast(r.message); } catch (e) { toast(e.message); }
    };
  }

  async function refresh(forceIp = false) {
    try {
      state = await api('/api/status' + (forceIp ? '?refresh=1' : ''));
      applyFabPrefs();
      if (backdrop.hidden) { syncDots(); return; }
      // Only the fields the modal actually renders; polling must not restart
      // every animation when nothing relevant changed.
      const net = state.network || {};
      const sig = JSON.stringify([
        net.mode, net.phase, net.rotating, net.guard_running, net.public_ip,
        net.hops, net.last_message, state.settings, state.asar,
      ]);
      if (sig !== lastStateSig) { lastStateSig = sig; scheduleRender(); }
    } catch (e) { state.network = { ...(state.network || {}), phase: 'offline' }; syncDots(); }
  }
  async function loadUsage(force = false) {
    if (usageLoading && !force) return;
    usageLoading = true;
    if (!backdrop.hidden && (activeTab === 'usage' || activeTab === 'overview')) scheduleRender();
    try {
      usageData = await api('/usage/stats' + (force ? '?force=1' : ''));
      usageError = '';
    } catch (e) {
      usageError = e && e.message ? e.message : 'Falha ao carregar estatísticas de tokens.';
    }
    usageLoading = false;
    if (!backdrop.hidden && (activeTab === 'usage' || activeTab === 'overview')) scheduleRender();
  }
  async function loadThemes() { try { themeCatalog = await api('/api/themes'); if (!backdrop.hidden && (activeTab === 'themes' || activeTab === 'overview')) scheduleRender(); } catch (e) {} }
  async function loadPlugins(force = false) { try { pluginCatalog = await api('/api/plugins' + (force ? '?force=1' : '')); if (!backdrop.hidden && (activeTab === 'plugins' || activeTab === 'overview')) scheduleRender(); } catch (e) {} }
  async function loadAgents() { try { agentsState = await api('/api/agents'); if (!backdrop.hidden && activeTab === 'agents') scheduleRender(); } catch (e) { agentsState = { agents: [], dir: agentsState.dir || '', error: e.message || 'Falha ao carregar agentes.' }; if (!backdrop.hidden && activeTab === 'agents') scheduleRender(); } }
  async function loadLogs() { try { logsData = await api('/api/logs'); if (!backdrop.hidden && activeTab === 'network') scheduleRender(); } catch (e) {} }
  async function loadMemory(key = '') {
    try {
      const q = key ? ('?key=' + encodeURIComponent(key)) : '';
      memoryData = await api('/api/memory' + q);
      if (memoryData && memoryData.active && memoryData.active.key) memoryKey = memoryData.active.key;
      // Usa o agendamento do fork em vez de render() direto para não reintroduzir reflow.
      if (!backdrop.hidden && activeTab === 'network') scheduleRender();
    } catch (e) {}
  }
  async function loadProviders() {
    try {
      providerData = await api('/api/providers');
      if (!backdrop.hidden && activeTab === 'network') scheduleRender();
    } catch (e) {}
  }

  async function loadSkills(force = false) {
    skillsState.loading = true;
    try {
      const d = await api('/api/skills' + (force ? '?refresh=1' : ''));
      skillsState = { ...skillsState, skills: Array.isArray(d.skills) ? d.skills : [], total: Number(d.total || 0), installedCount: Number(d.installedCount || 0), targetDir: d.targetDir || '', dir: d.dir || '', zipAvailable: !!d.zipAvailable, loaded: true, loading: false, error: d.error || '' };
    } catch (e) {
      skillsState.loading = false; skillsState.loaded = true;
      skillsState.error = e && e.message ? e.message : 'Falha ao carregar skills.';
    }
    if (!backdrop.hidden && activeTab === 'skills') scheduleRender();
  }
  async function loadStudio() {
    try {
      const d = await api('/api/studio');
      studioState.loaded = true; studioState.error = '';
      if (Array.isArray(d.files)) filesState = { ...filesState, files: d.files, dir: d.dir || filesState.dir, loaded: true };
    } catch (e) {
      studioState.loaded = true; studioState.error = e && e.message ? e.message : 'Falha ao carregar o Studio.';
    }
    if (!backdrop.hidden && activeTab === 'studio') scheduleRender();
  }
  async function loadDev() {
    devState.loading = true;
    try {
      const d = await api('/api/dev' + (devState.dir ? '?dir=' + encodeURIComponent(devState.dir) : ''));
      devState.data = d; devState.dir = d.directory || devState.dir; devState.loaded = true; devState.loading = false; devState.error = '';
    } catch (e) {
      devState.loading = false; devState.loaded = true;
      devState.error = e && e.message ? e.message : 'Falha ao carregar o Code Dev.';
    }
    if (!backdrop.hidden && activeTab === 'dev') scheduleRender();
  }
  async function copyClip(text, msg = 'Copiado.') {
    try { await navigator.clipboard.writeText(String(text || '')); toast(msg); }
    catch (e) { toast('Não foi possível copiar automaticamente.'); }
  }

  let lastTrigger = null;
  let chromeQueued = false;
  function setActiveTab(tab) {
    activeTab = tab || 'overview';
    if (activeTab === 'usage') loadUsage(false);
    if (activeTab === 'themes' && !themeCatalog) loadThemes();
    if (activeTab === 'plugins') loadPlugins(false);
    if (activeTab === 'network') { loadLogs(); loadMemory(memoryKey); loadProviders(); }
    if (activeTab === 'agents') loadAgents();
    if (activeTab === 'skills' && !skillsState.loaded) loadSkills(false);
    if (activeTab === 'studio') { loadStudio(); loadFiles(); }
    if (activeTab === 'dev' && !devState.loaded) loadDev();
    if (activeTab === 'settings' && window.__zencodeMobile) {
      loadRuntimeStatus();
      if (!updateState.loaded && !updateState.loading) loadUpdateInfo();
    }
    scheduleRender();
  }
  function queueChrome() {
    if (chromeQueued) return;
    chromeQueued = true;
    requestAnimationFrame(() => { chromeQueued = false; mountSidebarButton(); dismissFreeLimitModal(); });
  }

  function openModal(trigger) {
    if (!backdrop.hidden) { scheduleRender(); return; }
    lastTrigger = trigger || null;
    backdrop.hidden = false;
    refresh(false);
    loadUsage(false);
    loadThemes();
    loadPlugins(false);
    loadFiles();
    if (activeTab === 'network') { loadLogs(); loadMemory(memoryKey); loadProviders(); }
    if (activeTab === 'agents') loadAgents();
    if (activeTab === 'skills' && !skillsState.loaded) loadSkills(false);
    if (activeTab === 'studio') loadStudio();
    if (activeTab === 'dev' && !devState.loaded) loadDev();
    if (activeTab === 'settings' && window.__zencodeMobile) {
      loadRuntimeStatus();
      if (!updateState.loaded && !updateState.loading) loadUpdateInfo();
    }
    scheduleRender();
    window.dispatchEvent(new Event('zencode-modal-toggle'));
    requestAnimationFrame(() => {
      const dialog = backdrop.querySelector('.kr-modal');
      if (dialog) dialog.focus({ preventScroll: true });
    });
  }
  function closeModal() {
    if (backdrop.hidden) return;
    backdrop.hidden = true;
    window.dispatchEvent(new Event('zencode-modal-toggle'));
    if (lastTrigger && lastTrigger.isConnected) lastTrigger.focus({ preventScroll: true });
    lastTrigger = null;
  }

  fab.onclick = () => openModal(fab);
  backdrop.querySelector('#krClose').onclick = closeModal;
  backdrop.onclick = e => { if (e.target === backdrop) closeModal(); };
  backdrop.querySelectorAll('.kr-side-btn').forEach(b => {
    b.onclick = () => setActiveTab(b.dataset.tab);
  });
  function onKey(e) {
    if (e.key === 'Escape' && !backdrop.hidden) { e.preventDefault(); closeModal(); return; }
    if (e.ctrlKey && e.shiftKey && (e.key === 'K' || e.key === 'k')) {
      e.preventDefault();
      backdrop.hidden ? openModal() : closeModal();
      return;
    }
    if (backdrop.hidden) return;
    const active = document.activeElement;
    if ((e.key === 'ArrowRight' || e.key === 'ArrowLeft') && active && active.classList && active.classList.contains('kr-side-btn')) {
      const tabs = Array.from(backdrop.querySelectorAll('.kr-side-btn'));
      const index = tabs.indexOf(active);
      const next = tabs[(index + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length];
      e.preventDefault();
      next.focus();
      next.click();
      return;
    }
    if (e.key === 'Tab') {
      const focusables = Array.from(backdrop.querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled])'))
        .filter(el => el.getClientRects().length);
      if (!focusables.length) return;
      const first = focusables[0], last = focusables[focusables.length - 1];
      if (e.shiftKey && active === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus(); }
      else if (!backdrop.contains(active)) { e.preventDefault(); first.focus(); }
    }
  }
  document.addEventListener('keydown', onKey, true);

  // Gemini mobile: junta a linha de controles (modelo/agente) e a barra de
  // toque na mesma linha do composer. O editor captura o mount uma única vez
  // ao montar, então mantemos um mount reserva no shell para o próximo editor.
  const gemDockSmall = window.matchMedia ? window.matchMedia('(max-width: 767px)') : null;
  const gemDockCoarse = window.matchMedia ? window.matchMedia('(hover: none) and (pointer: coarse)') : null;
  let gemDockMount = null, gemDockSpare = null, gemDockAnchor = null, gemDockComposer = null, gemDockRow = null;
  let gemDockObserver = null, gemDockQueued = false, gemDockDead = false;
  function gemDockWant() {
    return document.documentElement.getAttribute('data-tc-theme') === 'gemini' &&
      !!gemDockSmall && gemDockSmall.matches && !!gemDockCoarse && gemDockCoarse.matches;
  }
  function queueGemDock() {
    if (gemDockQueued || gemDockDead) return;
    gemDockQueued = true;
    const raf = window.requestAnimationFrame || function (fn) { return setTimeout(fn, 16); };
    raf(() => { gemDockQueued = false; syncGemDock(); });
  }
  function bindGemDock() {
    if (gemDockObserver) { gemDockObserver.disconnect(); gemDockObserver = null; }
    if (!gemDockMount || gemDockDead) return;
    gemDockObserver = new MutationObserver(queueGemDock);
    gemDockObserver.observe(gemDockMount, { childList: true });
    if (gemDockSpare) gemDockObserver.observe(gemDockSpare, { childList: true });
  }
  function gemDockForms() {
    const list = [];
    document.querySelectorAll('[data-component="composer"]').forEach(form => {
      if (form.isConnected && !(form.closest && form.closest('[data-slot="mobile-drawer-content"]'))) list.push(form);
    });
    return list;
  }
  function restoreGemDock() {
    if (gemDockObserver) { gemDockObserver.disconnect(); gemDockObserver = null; }
    const composerLive = gemDockComposer && gemDockComposer.isConnected;
    if (gemDockRow) {
      delete gemDockRow.dataset.krDock;
      if (gemDockRow.parentNode === gemDockMount) {
        if (gemDockComposer && composerLive) gemDockComposer.appendChild(gemDockRow);
        else gemDockRow.remove();
      }
      gemDockRow = null;
    }
    if (gemDockComposer) { delete gemDockComposer.dataset.krDock; gemDockComposer = null; }
    if (gemDockSpare) { gemDockSpare.remove(); gemDockSpare = null; }
    if (gemDockMount) {
      if (!composerLive) gemDockMount.querySelectorAll('[data-slot="composer-touch-bar"]').forEach(node => node.remove());
      delete gemDockMount.dataset.krDock;
      delete gemDockMount.dataset.krMount;
      gemDockMount.setAttribute('data-slot', 'composer-touch-bar-mount');
      if (gemDockAnchor && gemDockAnchor.parentNode) gemDockAnchor.parentNode.insertBefore(gemDockMount, gemDockAnchor);
    }
    if (gemDockAnchor) gemDockAnchor.remove();
    gemDockAnchor = null;
    gemDockMount = null;
  }
  function parkGemDock() {
    if (gemDockObserver) { gemDockObserver.disconnect(); gemDockObserver = null; }
    if (gemDockRow) {
      delete gemDockRow.dataset.krDock;
      if (gemDockRow.parentNode === gemDockMount) gemDockRow.remove();
      gemDockRow = null;
    }
    if (gemDockComposer) { delete gemDockComposer.dataset.krDock; gemDockComposer = null; }
    if (gemDockSpare) { gemDockSpare.remove(); gemDockSpare = null; }
    if (gemDockMount) {
      delete gemDockMount.dataset.krDock;
      delete gemDockMount.dataset.krMount;
      gemDockMount.querySelectorAll('[data-slot="composer-touch-bar"]').forEach(node => node.remove());
      gemDockMount.setAttribute('data-slot', 'composer-touch-bar-mount');
      if (gemDockAnchor && gemDockAnchor.parentNode) gemDockAnchor.parentNode.insertBefore(gemDockMount, gemDockAnchor);
    }
  }
  function promoteGemSpare() {
    if (!gemDockSpare || !gemDockSpare.isConnected) return false;
    if (gemDockMount) {
      delete gemDockMount.dataset.krDock;
      delete gemDockMount.dataset.krMount;
    }
    if (gemDockRow) { delete gemDockRow.dataset.krDock; gemDockRow = null; }
    if (gemDockComposer) { delete gemDockComposer.dataset.krDock; gemDockComposer = null; }
    gemDockMount = gemDockSpare;
    gemDockSpare = null;
    return true;
  }
  function syncGemDock() {
    if (gemDockDead) return;
    if (!gemDockWant()) {
      if (gemDockMount || gemDockSpare || gemDockAnchor) restoreGemDock();
      return;
    }
    if (gemDockAnchor && !gemDockAnchor.isConnected) {
      if (gemDockObserver) { gemDockObserver.disconnect(); gemDockObserver = null; }
      gemDockMount = null; gemDockSpare = null; gemDockAnchor = null; gemDockComposer = null; gemDockRow = null;
    }
    if (gemDockSpare && !gemDockSpare.isConnected) gemDockSpare = null;
    if (gemDockMount && !gemDockMount.isConnected) {
      if (!promoteGemSpare()) {
        gemDockRow = null;
        if (gemDockComposer) { delete gemDockComposer.dataset.krDock; gemDockComposer = null; }
        gemDockMount = null;
      }
    }
    const forms = gemDockForms();
    if (!forms.length) {
      if (gemDockMount || gemDockSpare) parkGemDock();
      if (gemDockObserver) { gemDockObserver.disconnect(); gemDockObserver = null; }
      return;
    }
    let composer = forms[forms.length - 1];
    const owner = gemDockMount && gemDockMount.closest ? gemDockMount.closest('[data-component="composer"]') : null;
    if (owner && forms.length > 1) {
      const other = forms.filter(form => form !== owner);
      if (other.length) composer = other[other.length - 1];
    }
    if (!gemDockMount) {
      const mounts = document.querySelectorAll('[data-slot="composer-touch-bar-mount"]');
      for (let i = 0; i < mounts.length; i++) {
        const node = mounts[i];
        if (node.isConnected && !(node.closest && node.closest('[data-component="composer"]'))) { gemDockMount = node; break; }
      }
      if (!gemDockMount) return;
      const parent = gemDockMount.parentNode;
      if (!parent) return;
      gemDockAnchor = document.createComment('kr-gem-dock');
      parent.insertBefore(gemDockAnchor, gemDockMount);
    } else {
      const oldConnected = gemDockComposer && gemDockComposer.isConnected;
      const changed = oldConnected ? gemDockComposer !== composer : !!gemDockComposer;
      const spareHot = gemDockSpare && gemDockSpare.querySelector('[data-slot="composer-touch-bar"]') &&
        !gemDockMount.querySelector('[data-slot="composer-touch-bar"]');
      if ((!oldConnected && gemDockSpare && gemDockSpare.isConnected) || changed || spareHot) promoteGemSpare();
    }
    if (!gemDockMount) return;
    gemDockMount.removeAttribute('data-slot');
    gemDockMount.dataset.krMount = '1';
    let spareCreated = false;
    if (!gemDockSpare && gemDockAnchor && gemDockAnchor.parentNode) {
      const sp = document.createElement('div');
      sp.setAttribute('data-slot', 'composer-touch-bar-mount');
      sp.className = 'order-last shrink-0';
      gemDockAnchor.parentNode.insertBefore(sp, gemDockAnchor.nextSibling);
      gemDockSpare = sp;
      spareCreated = true;
    }
    if (!gemDockObserver || spareCreated) bindGemDock();
    if (gemDockRow && !gemDockRow.isConnected) gemDockRow = null;
    let row = null;
    const controls = composer.querySelector('[data-slot="composer-controls"]');
    if (controls) {
      let node = controls;
      while (node && node.parentNode && node.parentNode !== composer && node.parentNode !== gemDockMount) node = node.parentNode;
      if (node && node.parentNode === composer) row = node;
    }
    if (row) {
      if (gemDockRow && gemDockRow !== row) {
        delete gemDockRow.dataset.krDock;
        if (gemDockRow.parentNode === gemDockMount) gemDockRow.remove();
      }
      gemDockRow = row;
    } else if (gemDockRow && gemDockComposer !== composer) {
      delete gemDockRow.dataset.krDock;
      if (gemDockRow.parentNode === gemDockMount) gemDockRow.remove();
      gemDockRow = null;
    }
    if (gemDockComposer && gemDockComposer !== composer) delete gemDockComposer.dataset.krDock;
    gemDockComposer = composer;
    composer.dataset.krDock = '1';
    gemDockMount.dataset.krDock = '1';
    if (gemDockMount.parentNode !== composer) composer.appendChild(gemDockMount);
    if (gemDockRow) {
      gemDockRow.dataset.krDock = 'row';
      if (gemDockRow.parentNode !== gemDockMount) gemDockMount.appendChild(gemDockRow);
    }
  }
  window.addEventListener('zencode-theme-applied', queueGemDock);
  window.addEventListener('resize', queueGemDock);
  document.addEventListener('focusin', queueGemDock, true);
  queueGemDock();

  const zencodeEmbedded = (() => {
    try { return !!(window.frameElement && window.frameElement.hasAttribute('data-kr-split-pane')); } catch (e) { return false; }
  })();
  if (zencodeEmbedded) document.documentElement.setAttribute('data-kr-embed', '1');

  let tabsBar = null, tabsScroll = null, tabsSig = '', tabsActiveKey = '', tabsObserver = null, tabsObservedList = null;
  let tabsQueued = false, tabsDead = false, tabsBootTimer = 0, tabsBootStop = 0, splitHeader = null;
  let splitEl = null, splitOn = false, splitLeftKey = '', splitRightKey = '', splitLeftUrl = '', splitRightUrl = '', splitSelSig = '';
  const MIN_KEY = 'zencode.mobile.minimized.v1';
  let minTabs = new Set(), minTray = null, tabsPrevActive = '', tabsPendingKey = '', tabsPendingAt = 0, tabsPendingTimer = 0;
  try {
    const savedMin = JSON.parse(localStorage.getItem(MIN_KEY) || '[]');
    if (Array.isArray(savedMin)) savedMin.slice(0, 80).forEach(key => { if (typeof key === 'string' && key) minTabs.add(key); });
  } catch (e) {}
  function saveMinTabs() {
    try { localStorage.setItem(MIN_KEY, JSON.stringify(Array.from(minTabs).slice(-80))); } catch (e) {}
  }
  function zencodeVisibleTabs(tabs) { return tabs.filter(tab => !minTabs.has(tab.key)); }
  const tabsRaf = window.requestAnimationFrame || function (fn) { return setTimeout(fn, 16); };
  function zencodeTabUrl(href) { try { return new URL(href, location.href).href; } catch (e) { return href || ''; } }
  function zencodeTabSlots() {
    const list = document.querySelector('[data-slot="mobile-tabs-drawer-list"]');
    if (!list) return [];
    return Array.from(list.querySelectorAll('[data-titlebar-tab-slot][data-tab-key]')).filter(slot => {
      const item = slot.querySelector('[data-titlebar-tab]');
      if (item && item.classList.contains('invisible')) return false;
      return !!slot.querySelector('[data-slot="tab-link"][data-titlebar-tab-link]');
    });
  }
  function zencodeTabs() {
    return zencodeTabSlots().map(slot => {
      const link = slot.querySelector('[data-slot="tab-link"][data-titlebar-tab-link]');
      const titleEl = slot.querySelector('[data-slot="tab-title"]');
      const item = slot.querySelector('[data-titlebar-tab]');
      const title = (titleEl && titleEl.textContent ? titleEl.textContent.trim() : '') || 'Sessão';
      return {
        key: slot.getAttribute('data-tab-key') || '',
        title,
        href: zencodeTabUrl(link.getAttribute('href') || link.href),
        active: slot.getAttribute('data-active') === 'true' || link.getAttribute('aria-current') === 'page',
        status: (item && item.getAttribute('data-status')) || '',
      };
    }).filter(tab => tab.key && tab.href);
  }
  function zencodeDrawerSlot(key) {
    return zencodeTabSlots().find(slot => slot.getAttribute('data-tab-key') === key) || null;
  }
  function closeMinTray() {
    if (!minTray) return;
    minTray.hidden = true;
    if (tabsBar) {
      const btn = tabsBar.querySelector('[data-kr-mt="min"]');
      if (btn) btn.setAttribute('aria-expanded', 'false');
    }
    document.removeEventListener('pointerdown', onTrayOutside, true);
    document.removeEventListener('keydown', onTrayKey, true);
  }
  function onTrayOutside(ev) {
    if (!minTray || minTray.hidden) return;
    const target = ev.target;
    if (minTray.contains(target) || (tabsBar && tabsBar.contains(target))) return;
    closeMinTray();
  }
  function onTrayKey(ev) {
    if (ev.key === 'Escape') { ev.preventDefault(); closeMinTray(); }
  }
  function renderMinTray(tabs) {
    if (!minTray || minTray.hidden) return;
    const items = tabs.filter(tab => minTabs.has(tab.key));
    const list = minTray.querySelector('.kr-mt-tray-list');
    if (!list) return;
    if (!items.length) { closeMinTray(); return; }
    list.textContent = '';
    for (const tab of items) {
      const row = document.createElement('div');
      row.className = 'kr-mt-tray-row';
      const dot = document.createElement('span');
      dot.className = 'kr-mt-tray-dot';
      dot.setAttribute('aria-hidden', 'true');
      const title = document.createElement('span');
      title.className = 'kr-mt-tray-title';
      title.textContent = tab.title;
      title.title = tab.title;
      const restore = document.createElement('button');
      restore.type = 'button';
      restore.className = 'kr-mt-tray-restore';
      restore.dataset.krRestore = tab.key;
      restore.setAttribute('aria-label', 'Restaurar ' + tab.title);
      restore.textContent = 'Restaurar';
      row.append(dot, title, restore);
      list.appendChild(row);
    }
  }
  function restoreMinTab(key) {
    if (!key) return;
    const tabs = zencodeTabs();
    const tab = tabs.find(item => item.key === key);
    minTabs.delete(key);
    saveMinTabs();
    closeMinTray();
    if (!tab) { queueMobileTabs(); return; }
    const slot = zencodeDrawerSlot(key);
    const link = slot && slot.querySelector('[data-slot="tab-link"][data-titlebar-tab-link]');
    if (link) link.click();
    queueMobileTabs();
  }
  function ensureMinTray() {
    if (minTray) return minTray;
    minTray = document.createElement('div');
    minTray.id = 'zencodeMinTray';
    minTray.className = 'kr-mt-tray';
    minTray.hidden = true;
    minTray.setAttribute('role', 'dialog');
    minTray.setAttribute('aria-label', 'Sessões minimizadas');
    minTray.innerHTML = '<div class="kr-mt-tray-head"><span>Sessões minimizadas</span><button type="button" class="kr-mt-tray-close" data-kr-tray-close aria-label="Fechar">×</button></div><div class="kr-mt-tray-list"></div>';
    minTray.addEventListener('click', ev => {
      const target = ev.target && ev.target.closest ? ev.target : null;
      if (!target) return;
      if (target.closest('[data-kr-tray-close]')) { closeMinTray(); return; }
      const restore = target.closest('[data-kr-restore]');
      if (restore) restoreMinTab(restore.getAttribute('data-kr-restore') || '');
    });
    document.body.appendChild(minTray);
    return minTray;
  }
  function openMinTray() {
    ensureMinTray();
    const tabs = zencodeTabs();
    if (!tabs.some(tab => minTabs.has(tab.key))) { closeMinTray(); return; }
    minTray.hidden = false;
    const btn = tabsBar && tabsBar.querySelector('[data-kr-mt="min"]');
    if (btn) btn.setAttribute('aria-expanded', 'true');
    renderMinTray(tabs);
    if (minTray.hidden) return;
    const rect = tabsBar ? tabsBar.getBoundingClientRect() : null;
    if (rect && rect.top > window.innerHeight / 2) {
      minTray.style.top = 'auto';
      minTray.style.bottom = Math.max(6, Math.round(window.innerHeight - rect.top) + 6) + 'px';
    } else {
      minTray.style.top = ((rect ? Math.round(rect.bottom) : 44) + 6) + 'px';
      minTray.style.bottom = 'auto';
    }
    document.addEventListener('pointerdown', onTrayOutside, true);
    document.addEventListener('keydown', onTrayKey, true);
  }
  function toggleMinTray() {
    if (minTray && !minTray.hidden) closeMinTray();
    else openMinTray();
  }
  function updateMinButton(tabs) {
    const btn = tabsBar && tabsBar.querySelector('[data-kr-mt="min"]');
    if (!btn) return;
    const count = tabs.reduce((total, tab) => total + (minTabs.has(tab.key) ? 1 : 0), 0);
    btn.hidden = count === 0;
    btn.setAttribute('aria-label', count === 1 ? '1 sessão minimizada' : count + ' sessões minimizadas');
    const badge = btn.querySelector('.kr-mt-count');
    if (badge) badge.textContent = count > 99 ? '99+' : String(count);
    if (!count && minTray && !minTray.hidden) closeMinTray();
  }
  function minimizeTab(key) {
    if (!key || minTabs.has(key)) return;
    const tabs = zencodeTabs();
    const active = tabs.find(tab => tab.active) || null;
    if (active && active.key === key) {
      const index = tabs.findIndex(tab => tab.key === key);
      let target = null;
      for (let step = 1; step < tabs.length && !target; step++) {
        const candidate = tabs[(index + step) % tabs.length];
        if (candidate && candidate.key !== key && !minTabs.has(candidate.key)) target = candidate;
      }
      if (!target) { toast('Mantenha ao menos uma sessão visível.'); return; }
      minTabs.add(key);
      saveMinTabs();
      tabsPendingKey = key;
      tabsPendingAt = Date.now();
      const slot = zencodeDrawerSlot(target.key);
      const link = slot && slot.querySelector('[data-slot="tab-link"][data-titlebar-tab-link]');
      if (link) link.click();
      clearTimeout(tabsPendingTimer);
      tabsPendingTimer = setTimeout(queueMobileTabs, 120);
      return;
    }
    minTabs.add(key);
    saveMinTabs();
    if (splitRightKey === key) { splitRightKey = ''; splitRightUrl = ''; }
    queueMobileTabs();
  }
  function onTabsBarClick(ev) {
    const btn = ev.target && ev.target.closest ? ev.target.closest('[data-kr-mt]') : null;
    if (!btn || !tabsBar || !tabsBar.contains(btn)) return;
    const action = btn.getAttribute('data-kr-mt');
    if (action === 'menu') { const trigger = document.querySelector('[data-slot="mobile-tabs-trigger"]'); if (trigger) trigger.click(); return; }
    if (action === 'new') { const add = document.querySelector('[data-action="mobile-tabs-new-session"]'); if (add) add.click(); return; }
    if (action === 'split') { toggleSplit(); return; }
    if (action === 'min') { toggleMinTray(); return; }
    if (action === 'minimize') { minimizeTab(btn.getAttribute('data-key') || ''); return; }
    if (action === 'open') {
      const slot = zencodeDrawerSlot(btn.getAttribute('data-key') || '');
      const link = slot && slot.querySelector('[data-slot="tab-link"][data-titlebar-tab-link]');
      if (link) link.click();
    }
  }
  function ensureTabbar() {
    if (tabsDead || zencodeEmbedded || !window.__zencodeMobile) return false;
    const trigger = document.querySelector('[data-slot="mobile-tabs-trigger"]');
    if (!trigger || !trigger.parentElement) { document.documentElement.removeAttribute('data-kr-tabbar'); return false; }
    if (!tabsBar) {
      tabsBar = document.createElement('div');
      tabsBar.className = 'kr-mt';
      tabsBar.setAttribute('role', 'tablist');
      tabsBar.setAttribute('aria-label', 'Sessões');
      tabsBar.innerHTML = '<button type="button" class="kr-mt-btn" data-kr-mt="menu" aria-label="Abrir lista de sessões"><svg class="kr-mt-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M5 7h14M5 12h14M5 17h14"/></svg></button><div class="kr-mt-scroll"></div><button type="button" class="kr-mt-btn" data-kr-mt="min" aria-label="Sessões minimizadas" aria-expanded="false" hidden><svg class="kr-mt-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg><span class="kr-mt-count" aria-hidden="true"></span></button><button type="button" class="kr-mt-btn" data-kr-mt="new" aria-label="Nova sessão"><svg class="kr-mt-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg></button><button type="button" class="kr-mt-btn" data-kr-mt="split" aria-label="Dividir tela em duas sessões" aria-pressed="false" title="Duas sessões lado a lado"><svg class="kr-mt-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M12 5v14"/></svg></button>';
      tabsScroll = tabsBar.querySelector('.kr-mt-scroll');
      tabsBar.addEventListener('click', onTabsBarClick);
    }
    if (tabsBar.parentNode !== trigger.parentElement || tabsBar.nextSibling !== trigger) trigger.parentElement.insertBefore(tabsBar, trigger);
    document.documentElement.setAttribute('data-kr-tabbar', '1');
    return true;
  }
  function updateSplitButton() {
    const btn = tabsBar && tabsBar.querySelector('[data-kr-mt="split"]');
    if (!btn) return;
    btn.disabled = zencodeVisibleTabs(zencodeTabs()).length < 2;
    btn.setAttribute('aria-pressed', splitOn ? 'true' : 'false');
  }
  function renderTabbar(tabs) {
    const sig = tabs.map(t => [t.key, t.title, t.active ? '1' : '', t.status].join('\u0001')).join('\u0002');
    if (sig !== tabsSig && tabsScroll) {
      tabsSig = sig;
      const oldLeft = tabsScroll.scrollLeft;
      tabsScroll.textContent = '';
      const frag = document.createDocumentFragment();
      for (const tab of tabs) {
        const cell = document.createElement('div');
        cell.className = 'kr-mt-tab';
        cell.dataset.key = tab.key;
        if (tab.active) cell.dataset.active = '1';
        if (tab.status) cell.dataset.st = tab.status;
        cell.setAttribute('role', 'presentation');
        const open = document.createElement('button');
        open.type = 'button';
        open.className = 'kr-mt-open';
        open.dataset.krMt = 'open';
        open.dataset.key = tab.key;
        open.setAttribute('role', 'tab');
        open.setAttribute('aria-selected', tab.active ? 'true' : 'false');
        open.setAttribute('aria-label', tab.title);
        open.title = tab.title;
        const dot = document.createElement('span');
        dot.className = 'kr-mt-dot';
        dot.setAttribute('aria-hidden', 'true');
        const title = document.createElement('span');
        title.className = 'kr-mt-title';
        title.textContent = tab.title;
        open.append(dot, title);
        const minimize = document.createElement('button');
        minimize.type = 'button';
        minimize.className = 'kr-mt-min';
        minimize.dataset.krMt = 'minimize';
        minimize.dataset.key = tab.key;
        minimize.setAttribute('aria-label', 'Minimizar ' + tab.title);
        minimize.title = 'Minimizar aba';
        minimize.textContent = '−';
        cell.append(open, minimize);
        frag.appendChild(cell);
      }
      tabsScroll.appendChild(frag);
      tabsScroll.scrollLeft = oldLeft;
      const active = tabs.find(t => t.active);
      if (active && active.key !== tabsActiveKey) {
        const node = tabsScroll.querySelector('.kr-mt-tab[data-active="1"]');
        if (node) tabsScroll.scrollLeft = Math.max(0, node.offsetLeft - (tabsScroll.clientWidth - node.offsetWidth) / 2);
        tabsActiveKey = active.key;
      }
    }
    updateSplitButton();
  }
  function splitFrames() {
    if (!splitEl) return null;
    return {
      left: splitEl.querySelector('iframe[data-kr-split-pane="left"]'),
      right: splitEl.querySelector('iframe[data-kr-split-pane="right"]'),
    };
  }
  function setSplitFrame(frame, url, title) {
    if (!frame) return;
    if (frame.getAttribute('data-kr-url') !== url) {
      frame.setAttribute('data-kr-url', url);
      frame.src = url;
    }
    if (title) frame.title = title;
  }
  function clearSplitFrame(frame) {
    if (!frame) return;
    frame.removeAttribute('data-kr-url');
    const src = frame.getAttribute('src');
    if (src && src !== 'about:blank') frame.src = 'about:blank';
  }
  function ensureSplitEl() {
    if (splitEl && splitEl.isConnected) return splitEl;
    splitEl = document.createElement('div');
    splitEl.className = 'kr-split';
    splitEl.id = 'zencodeSplit';
    splitEl.hidden = true;
    splitEl.innerHTML = '<div class="kr-split-bar"><label class="kr-split-pick"><span>Esq.</span><select data-kr-split="left" aria-label="Sessão esquerda"></select></label><button type="button" class="kr-split-exit" data-kr-split="exit" aria-label="Encerrar duas sessões">Sair do split</button><label class="kr-split-pick"><span>Dir.</span><select data-kr-split="right" aria-label="Sessão direita"><option value="">Escolha uma sessão…</option></select></label></div><div class="kr-split-body"><iframe class="kr-split-pane" data-kr-split-pane="left" title="Sessão esquerda"></iframe><iframe class="kr-split-pane" data-kr-split-pane="right" title="Sessão direita"></iframe></div>';
    splitEl.addEventListener('change', onSplitChange);
    splitEl.addEventListener('click', ev => {
      const exit = ev.target && ev.target.closest ? ev.target.closest('[data-kr-split="exit"]') : null;
      if (exit) exitSplit('Tela dividida encerrada.');
    });
    document.body.appendChild(splitEl);
    return splitEl;
  }
  function fillSplitSelect(select, tabs, selected, placeholder) {
    if (!select) return;
    select.textContent = '';
    if (placeholder) {
      const first = document.createElement('option');
      first.value = '';
      first.textContent = placeholder;
      select.appendChild(first);
    }
    for (const tab of tabs) {
      const opt = document.createElement('option');
      opt.value = tab.key;
      opt.textContent = tab.title;
      select.appendChild(opt);
    }
    select.value = selected || '';
  }
  function renderSplitSelects(tabs, active, right) {
    const leftSelect = splitEl && splitEl.querySelector('select[data-kr-split="left"]');
    const rightSelect = splitEl && splitEl.querySelector('select[data-kr-split="right"]');
    if (!leftSelect || !rightSelect) return;
    const activeKey = active ? active.key : '';
    const rightKey = right && right.key && right.key !== activeKey ? right.key : '';
    const rightTabs = tabs.filter(t => !active || t.key !== active.key);
    const listSig = tabs.map(t => t.key + '\u0003' + t.title).join('\u0002');
    const sig = listSig + '\u0001' + activeKey + '\u0001' + rightKey;
    if (sig !== splitSelSig) {
      splitSelSig = sig;
      fillSplitSelect(leftSelect, tabs, activeKey, '');
      fillSplitSelect(rightSelect, rightTabs, rightKey, 'Escolha uma sessão…');
    } else {
      leftSelect.value = activeKey;
      rightSelect.value = rightKey;
    }
  }
  function positionSplit() {
    if (!splitEl || splitEl.hidden) return;
    const header = document.querySelector('[data-slot="titlebar-v2"]');
    const bottom = header ? header.getBoundingClientRect().bottom : 0;
    splitEl.style.setProperty('--kr-split-top', Math.max(0, Math.round(bottom)) + 'px');
    splitHeader = header;
  }
  function exitSplit(notice) {
    const was = splitOn;
    splitOn = false;
    splitLeftKey = splitRightKey = splitLeftUrl = splitRightUrl = splitSelSig = '';
    if (splitEl) {
      splitEl.hidden = true;
      splitEl.querySelectorAll('iframe[data-kr-split-pane]').forEach(clearSplitFrame);
    }
    document.documentElement.removeAttribute('data-kr-split');
    splitHeader = null;
    updateSplitButton();
    if (notice && was) toast(notice);
  }
  function onSplitChange(ev) {
    const select = ev.target;
    const side = select && select.getAttribute ? select.getAttribute('data-kr-split') : '';
    if (!side || side === 'exit') return;
    const tabs = zencodeVisibleTabs(zencodeTabs());
    const active = tabs.find(tab => tab.active) || tabs[0];
    if (!active) return;
    if (side === 'right') {
      if (!select.value) {
        splitRightKey = '';
        splitRightUrl = '';
        const frames = splitFrames();
        clearSplitFrame(frames && frames.right);
        renderSplitSelects(tabs, active, null);
        return;
      }
      const chosen = tabs.find(tab => tab.key === select.value);
      if (!chosen) { select.value = splitRightKey || ''; return; }
      if (chosen.key === active.key) {
        toast('Escolha uma sessão diferente da esquerda.');
        select.value = splitRightKey || '';
        return;
      }
      splitRightKey = chosen.key;
      splitRightUrl = zencodeTabUrl(chosen.href);
      const frames = splitFrames();
      setSplitFrame(frames && frames.right, splitRightUrl, chosen.title);
      renderSplitSelects(tabs, active, chosen);
      return;
    }
    const chosen = tabs.find(tab => tab.key === select.value);
    if (!chosen || chosen.key === active.key) { select.value = active.key; return; }
    if (chosen.key === splitRightKey) {
      splitRightKey = '';
      splitRightUrl = '';
      const frames = splitFrames();
      clearSplitFrame(frames && frames.right);
    }
    const slot = zencodeDrawerSlot(chosen.key);
    const link = slot && slot.querySelector('[data-slot="tab-link"][data-titlebar-tab-link]');
    if (link) { link.click(); return; }
    splitLeftKey = chosen.key;
    splitLeftUrl = zencodeTabUrl(chosen.href);
    const frames = splitFrames();
    setSplitFrame(frames && frames.left, splitLeftUrl, chosen.title);
    renderSplitSelects(tabs, chosen, tabs.find(tab => tab.key === splitRightKey) || null);
  }
  function toggleSplit() {
    if (zencodeEmbedded) return;
    if (splitOn) { exitSplit('Tela dividida encerrada.'); return; }
    const tabs = zencodeVisibleTabs(zencodeTabs());
    const active = tabs.find(tab => tab.active) || tabs[0];
    if (!active || tabs.length < 2) { toast('Abra outra sessão para dividir a tela.'); return; }
    splitOn = true;
    splitLeftKey = active.key;
    splitRightKey = '';
    splitLeftUrl = '';
    splitRightUrl = '';
    splitSelSig = '';
    ensureSplitEl();
    syncSplit(tabs);
  }
  function syncSplit(tabs) {
    if (zencodeEmbedded) return;
    if (!splitOn) {
      if (splitEl && !splitEl.hidden) exitSplit('');
      return;
    }
    if (tabs.length < 2) { exitSplit('Abra outra sessão para manter a tela dividida.'); return; }
    const active = tabs.find(tab => tab.active) || tabs[0];
    if (!active) { exitSplit(''); return; }
    let right = splitRightKey ? tabs.find(tab => tab.key === splitRightKey) : null;
    if (right && right.key === active.key) right = null;
    if (!right) { splitRightKey = ''; splitRightUrl = ''; }
    ensureSplitEl();
    const activeUrl = zencodeTabUrl(active.href);
    const frames = splitFrames();
    if (splitLeftKey !== active.key || splitLeftUrl !== activeUrl) {
      splitLeftKey = active.key;
      splitLeftUrl = activeUrl;
      setSplitFrame(frames && frames.left, activeUrl, active.title);
    }
    if (right) {
      const rightUrl = zencodeTabUrl(right.href);
      if (splitRightKey !== right.key || splitRightUrl !== rightUrl) {
        splitRightKey = right.key;
        splitRightUrl = rightUrl;
        setSplitFrame(frames && frames.right, rightUrl, right.title);
      }
    } else {
      clearSplitFrame(frames && frames.right);
    }
    splitEl.hidden = false;
    document.documentElement.setAttribute('data-kr-split', '1');
    renderSplitSelects(tabs, active, right);
    updateSplitButton();
    const header = document.querySelector('[data-slot="titlebar-v2"]');
    if (header !== splitHeader) positionSplit();
  }
  function syncMobileTabs() {
    if (tabsDead || zencodeEmbedded || !window.__zencodeMobile) return;
    const tabs = zencodeTabs();
    const list = document.querySelector('[data-slot="mobile-tabs-drawer-list"]');
    if (list && list !== tabsObservedList) {
      if (!tabsObserver) tabsObserver = new MutationObserver(queueMobileTabs);
      else tabsObserver.disconnect();
      tabsObserver.observe(list, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['data-active', 'data-status', 'data-tab-key'] });
      tabsObservedList = list;
    }
    const active = tabs.find(tab => tab.active) || null;
    if (tabsPendingKey) {
      if (!active || active.key !== tabsPendingKey) {
        tabsPendingKey = '';
        clearTimeout(tabsPendingTimer);
        tabsPendingTimer = 0;
      } else if (Date.now() - tabsPendingAt < 650) {
        clearTimeout(tabsPendingTimer);
        tabsPendingTimer = setTimeout(queueMobileTabs, 100);
        return;
      } else {
        minTabs.delete(tabsPendingKey);
        saveMinTabs();
        tabsPendingKey = '';
        clearTimeout(tabsPendingTimer);
        tabsPendingTimer = 0;
        toast('Não foi possível trocar de sessão; aba restaurada.');
      }
    }
    if (active && minTabs.has(active.key) && (!tabsPrevActive || active.key !== tabsPrevActive)) {
      minTabs.delete(active.key);
      saveMinTabs();
    }
    tabsPrevActive = active ? active.key : '';
    const visible = zencodeVisibleTabs(tabs);
    syncSplit(visible);
    if (!tabs.length || !ensureTabbar()) {
      document.documentElement.removeAttribute('data-kr-tabbar');
      if (tabsBar && tabsBar.isConnected) tabsBar.remove();
      closeMinTray();
      tabsSig = '';
      tabsActiveKey = '';
      return;
    }
    updateMinButton(tabs);
    if (minTray && !minTray.hidden) renderMinTray(tabs);
    renderTabbar(visible);
  }
  function queueMobileTabs() {
    if (tabsQueued || tabsDead || zencodeEmbedded) return;
    tabsQueued = true;
    tabsRaf(() => { tabsQueued = false; syncMobileTabs(); });
  }
  function onTabsViewport() {
    if (minTray && !minTray.hidden) closeMinTray();
    queueMobileTabs();
    positionSplit();
  }
  if (!zencodeEmbedded && window.__zencodeMobile) {
    queueMobileTabs();
    window.addEventListener('resize', onTabsViewport);
    tabsBootTimer = setInterval(() => {
      if (tabsDead || (tabsBar && tabsBar.isConnected)) { clearInterval(tabsBootTimer); tabsBootTimer = 0; return; }
      queueMobileTabs();
    }, 250);
    tabsBootStop = setTimeout(() => { clearInterval(tabsBootTimer); tabsBootTimer = 0; }, 8000);
  }

  // The global MutationObserver fired 429 times in a 10 s trace and each
  // callback re-read every sidebar button's rect. A cheap 1 s check with an
  // early exit when the ZenCode button is already mounted is enough.
  const chromeTimer = setInterval(() => {
    if (document.hidden) return;
    queueGemDock();
    queueMobileTabs();
    const nb = document.getElementById('zencodeSidebarNavBtn');
    if (nb && nb.isConnected) return;
    queueChrome();
  }, 1000);
  mountSidebarButton();
  applyFabPrefs();
  refresh(false);
  // Low-priority work runs in idle periods so it never competes with input
  // or animation frames (Electron performance guide, item 4).
  const idleWork = window.requestIdleCallback || function (fn) { return setTimeout(fn, 1); };
  idleWork(() => syncPluginBundle(), { timeout: 1000 });
  const poll = setInterval(() => {
    if (!document.hidden) {
      idleWork(() => {
        refresh(false).then(() => { followSessionHandoff(); });
        syncPluginBundle();
        watchInlineFreeLimit();
      }, { timeout: 1000 });
      dismissFreeLimitModal();
    }
  }, 3500);

  // Localiza o prompt de permissão do terminal no APK (a UI do OpenCode não tem locale pt).
  const permissionObserver = (() => {
    if (!window.__zencodeApkPermissionUi) return null;
    const DOCK = '[data-component="dock-prompt"][data-kind="permission"]';
    const put = (el, value) => { if (el && el.textContent !== value) el.textContent = value; };
    const localize = () => {
      document.querySelectorAll(DOCK).forEach(dock => {
        put(dock.querySelector('[data-slot="permission-header-title"]'), 'Permissão necessária');
        dock.querySelectorAll('[data-slot="permission-hint"]').forEach(hint => {
          const raw = (hint.textContent || '').trim();
          if (raw === 'Run shell commands' || raw === 'Run shell command') {
            put(hint, 'O ZenCode quer executar um comando no terminal. Confira a explicação no chat e responda Sim ou Não.');
          }
        });
        dock.querySelectorAll('[data-slot="permission-footer-actions"] button').forEach(btn => {
          const raw = (btn.textContent || '').trim();
          if (raw === 'Deny' || raw === 'Reject') put(btn, 'Não');
          else if (raw === 'Allow once') put(btn, 'Sim');
          else if (raw === 'Allow always') put(btn, 'Sim, sempre');
        });
      });
    };
    let scheduled = false;
    const schedule = () => {
      if (scheduled) return;
      scheduled = true;
      const raf = window.requestAnimationFrame || function (fn) { return setTimeout(fn, 16); };
      raf(() => { scheduled = false; localize(); });
    };
    const relevant = node => {
      if (!node) return false;
      const el = node.nodeType === 1 ? node : node.parentElement;
      if (!el) return false;
      try {
        if (el.closest && el.closest(DOCK)) return true;
        if (el.matches && el.matches(DOCK)) return true;
        if (el.querySelector && el.querySelector(DOCK)) return true;
      } catch (e) {}
      return false;
    };
    const observer = new MutationObserver(muts => {
      for (const m of muts) {
        if (m.type === 'characterData') {
          if (relevant(m.target)) { schedule(); return; }
        } else if (m.type === 'childList') {
          if (relevant(m.target)) { schedule(); return; }
          for (const node of m.addedNodes) {
            if (relevant(node)) { schedule(); return; }
          }
        }
      }
    });
    observer.observe(document.body, { subtree: true, childList: true, characterData: true });
    localize();
    return observer;
  })();

  window.__zencodeDispose = () => {
    gemDockDead = true;
    tabsDead = true;
    if (tabsBootTimer) clearInterval(tabsBootTimer);
    clearTimeout(tabsBootStop);
    clearTimeout(tabsPendingTimer);
    if (tabsObserver) tabsObserver.disconnect();
    window.removeEventListener('resize', onTabsViewport);
    closeMinTray();
    if (minTray) { minTray.remove(); minTray = null; }
    if (tabsBar) tabsBar.remove();
    if (splitEl) { splitEl.remove(); splitEl = null; }
    document.documentElement.removeAttribute('data-kr-tabbar');
    document.documentElement.removeAttribute('data-kr-split');
    document.documentElement.removeAttribute('data-kr-embed');
    window.removeEventListener('zencode-theme-applied', queueGemDock);
    window.removeEventListener('resize', queueGemDock);
    document.removeEventListener('focusin', queueGemDock, true);
    restoreGemDock();
    clearInterval(poll);
    clearInterval(chromeTimer);
    if (permissionObserver) permissionObserver.disconnect();
    document.removeEventListener('keydown', onKey, true);
    const nb = document.getElementById('zencodeSidebarNavBtn');
    if (nb) nb.remove();
    fab.remove();
    backdrop.remove();
    toastEl.remove();
    style.remove();
    window.__zencodeMounted = false;
  };
})();
'''
