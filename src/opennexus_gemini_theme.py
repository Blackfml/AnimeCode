"""Optional Gemini-inspired theme and structural CSS for ZenCode."""
from __future__ import annotations

GEMINI_ID = "gemini"
GEMINI_THEME = {
    "id": GEMINI_ID,
    "name": "Gemini",
    "description": "Home centralizada, saudação em gradiente, composer unificado, sessões laterais e paleta e gradientes oficiais do Gemini.",
    "scheme": "dark",
    "palette": {
        "bg": "#131314",
        "deep": "#0e0e0e",
        "panel": "#1e1f20",
        "raised": "#282a2c",
        "hover": "#2d2f31",
        "line": "#444746",
        "strong": "#5f6368",
        "text": "#e3e3e3",
        "muted": "#9aa0a6",
        "faint": "#8e918f",
        "accent": "#a8c7fa",
        "secondary": "#3186ff",
        "on_accent": "#062e6f",
        "green": "#00b95c",
        "red": "#fc413d",
        "yellow": "#fbbc04",
        "blue": "#3186ff",
    },
}

_CSS = r'''
__G__ {
  --nxg-bg: #131314;
  --nxg-deep: #0e0e0e;
  --nxg-panel: #1e1f20;
  --nxg-raised: #282a2c;
  --nxg-hover: #2d2f31;
  --nxg-line: #444746;
  --nxg-text: #e3e3e3;
  --nxg-muted: #9aa0a6;
  --nxg-faint: #8e918f;
  --nxg-accent: #a8c7fa;
  --nxg-on-accent: #062e6f;
  --nxg-blue: #3186ff;
  --nxg-red: #fc413d;
  --nxg-yellow: #fbbc04;
  --nxg-green: #00b95c;
}
__G__ body { background: var(--nxg-bg) !important; }
__G__ ::-webkit-scrollbar { width: 8px; height: 8px; }
__G__ ::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, .14);
  border: 2px solid transparent;
  border-radius: 999px;
  background-clip: padding-box;
}
__G__ ::-webkit-scrollbar-track { background: transparent; }

__G__ :is(.zencode-prism-home-card, .zencode-composer-pets, .zencode-prism-rim, .nxp-home-card, .nxp-mascot-dock, .nxp-rim-line, .nxp-rim-spot) {
  display: none !important;
}

__G__ [data-component="new-session"] {
  border: 1px solid rgba(255, 255, 255, .07) !important;
  border-radius: 24px !important;
  background:
    radial-gradient(120% 85% at 12% 0%, rgba(49, 134, 255, .18) 0%, rgba(49, 134, 255, 0) 54%),
    radial-gradient(90% 75% at 92% 12%, rgba(252, 65, 61, .10) 0%, rgba(252, 65, 61, 0) 55%),
    radial-gradient(90% 70% at 88% 100%, rgba(0, 185, 92, .10) 0%, rgba(0, 185, 92, 0) 55%),
    radial-gradient(60% 45% at 50% 42%, rgba(251, 188, 4, .04) 0%, rgba(251, 188, 4, 0) 70%),
    var(--nxg-bg) !important;
  box-shadow: none !important;
}
__G__ [data-component="new-session"] > div.absolute:has([data-component="composer"]) {
  inset: 0 !important;
  display: flex !important;
  flex-direction: column !important;
  justify-content: flex-start !important;
  align-items: stretch !important;
  padding:
    max(22px, env(safe-area-inset-top))
    max(18px, env(safe-area-inset-right))
    max(26px, env(safe-area-inset-bottom))
    max(18px, env(safe-area-inset-left)) !important;
  overflow-y: auto !important;
  scrollbar-width: none;
}
__G__ [data-component="new-session"] > div.absolute:has([data-component="composer"]) > div:first-child {
  width: 100% !important;
  max-width: 780px !important;
  margin: auto !important;
}
__G__ [data-component="new-session"] [data-slot="new-session-composer"] {
  width: 100% !important;
  gap: 10px !important;
}

__G__ [data-component="new-session-wordmark"] {
  display: flex !important;
  flex-direction: column !important;
  align-items: center !important;
  width: 100% !important;
  max-width: 760px !important;
  height: auto !important;
  aspect-ratio: auto !important;
  margin: 0 auto clamp(18px, 3vh, 28px) !important;
  padding: 0 4px !important;
  text-align: center !important;
  color: var(--nxg-text) !important;
}
__G__ [data-component="new-session-wordmark"] > * { display: none !important; }
__G__ [data-component="new-session-wordmark"]::before {
  content: "Olá";
  display: block;
  font-family: inherit;
  font-size: clamp(40px, 6.5vw, 64px);
  font-weight: 500;
  line-height: 1.08;
  letter-spacing: -.035em;
  padding: 0 .08em .06em;
  background: linear-gradient(90deg, #3186ff 0%, #fc413d 34%, #fbbc04 67%, #00b95c 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  -webkit-text-fill-color: transparent;
}
__G__ [data-component="new-session-wordmark"]::after {
  content: "Como posso ajudar você hoje?";
  display: block;
  margin-top: 8px;
  font-family: inherit;
  font-size: clamp(19px, 2.9vw, 30px);
  font-weight: 400;
  line-height: 1.28;
  letter-spacing: -.02em;
  color: #c4c7c5;
}

__G__ [data-component="composer"] {
  border: 1px solid rgba(255, 255, 255, .11) !important;
  border-radius: 28px !important;
  background: linear-gradient(180deg, rgba(40, 42, 44, .98) 0%, rgba(30, 31, 32, .99) 100%) !important;
  box-shadow: 0 2px 5px rgba(0, 0, 0, .22), 0 10px 30px rgba(0, 0, 0, .22) !important;
  transition: border-color .18s ease, box-shadow .18s ease, background-color .18s ease !important;
}
__G__ [data-component="composer"]:focus-within {
  border-color: rgba(168, 199, 250, .55) !important;
  background: linear-gradient(180deg, rgba(44, 46, 48, .99) 0%, rgba(32, 33, 35, 1) 100%) !important;
  box-shadow: 0 2px 7px rgba(0, 0, 0, .25), 0 14px 38px rgba(0, 0, 0, .28), 0 0 0 3px rgba(49, 134, 255, .16) !important;
}
__G__ [data-component="composer-editor"] {
  padding: 16px 22px 8px !important;
  min-height: 58px !important;
  font-family: inherit !important;
  font-size: 15px !important;
  font-weight: 400 !important;
  line-height: 1.55 !important;
  color: var(--nxg-text) !important;
  caret-color: var(--nxg-accent) !important;
}
__G__ [data-component="composer-scroll"] > div:not([data-component="composer-editor"]) {
  padding: 16px 22px 8px !important;
  font-family: inherit !important;
  font-size: 15px !important;
  font-weight: 400 !important;
  line-height: 1.55 !important;
  color: var(--nxg-faint) !important;
}
__G__ [data-component="composer"] > div:has(> [data-slot="composer-controls"]) {
  height: 46px !important;
  padding: 0 9px 6px 10px !important;
  gap: 2px !important;
}
__G__ [data-component="composer"] [data-action="composer-attach"] {
  width: 34px !important;
  height: 34px !important;
  border-radius: 50% !important;
  background: transparent !important;
  color: var(--nxg-text) !important;
}
__G__ [data-component="composer"] [data-action="composer-attach"]:hover {
  background: rgba(255, 255, 255, .08) !important;
}
__G__ [data-component="composer"] [data-action="composer-model"] {
  max-width: min(64cqw, 340px) !important;
  height: 30px !important;
  padding: 0 11px !important;
  border: 1px solid rgba(255, 255, 255, .085) !important;
  border-radius: 999px !important;
  background: rgba(255, 255, 255, .055) !important;
  color: var(--nxg-text) !important;
  font-size: 12.5px !important;
  font-weight: 500 !important;
}
__G__ [data-component="composer"] [data-action="composer-model"]:hover {
  background: rgba(255, 255, 255, .10) !important;
}
__G__ [data-component="composer"] [data-action="composer-submit"] {
  width: 36px !important;
  height: 36px !important;
  padding: 8px !important;
  border-radius: 50% !important;
  background: linear-gradient(135deg, #0b57d0 0%, #3186ff 100%) !important;
  color: #fff !important;
  box-shadow: 0 2px 10px rgba(49, 134, 255, .32) !important;
  transition: filter .15s ease, opacity .15s ease !important;
}
__G__ [data-component="composer"] [data-action="composer-submit"]:not(:disabled):hover {
  filter: brightness(1.12);
}
__G__ [data-component="composer"] [data-action="composer-submit"]:disabled {
  background: rgba(255, 255, 255, .08) !important;
  color: var(--nxg-faint) !important;
  box-shadow: none !important;
  opacity: 1 !important;
}
__G__ [data-component="composer-suggestions"] {
  padding: 8px !important;
  border: 1px solid rgba(255, 255, 255, .10) !important;
  border-radius: 22px !important;
  background: var(--nxg-raised) !important;
  box-shadow: 0 14px 40px rgba(0, 0, 0, .45) !important;
}
__G__ [data-component="composer-suggestions"] [data-suggestion-id] {
  border-radius: 12px !important;
}

__G__ [data-slot="session-chat-panel"] > div.bg-v2-background-bg-base,
__G__ [data-slot="session-chat-panel"] > div:has([data-slot="session-timeline-scroll"]) {
  border: 1px solid rgba(255, 255, 255, .06) !important;
  border-radius: 24px !important;
  background: var(--nxg-bg) !important;
  box-shadow: none !important;
}
__G__ [data-session-title] > div {
  background: var(--nxg-bg) !important;
}
__G__ [data-slot="home-panel"] {
  border: 1px solid rgba(255, 255, 255, .06) !important;
  border-radius: 24px !important;
  background: linear-gradient(180deg, rgba(30, 31, 32, .86) 0%, rgba(19, 19, 20, .96) 100%) !important;
  box-shadow: none !important;
}
__G__ [data-slot="home-panel"] :is(input:not([type="checkbox"]):not([type="radio"]), [data-component="text-input"]) {
  border-radius: 999px !important;
}

__G__ [data-component="user-message"] [data-slot="user-message-text"] {
  box-sizing: border-box;
  padding: 10px 15px !important;
  border: 1px solid rgba(255, 255, 255, .055) !important;
  border-radius: 20px !important;
  background: var(--nxg-raised) !important;
  color: var(--nxg-text) !important;
  line-height: 1.55;
}

__G__ [data-component="dialog-v2"],
__G__ [data-component="select-dialog"] {
  border: 1px solid rgba(255, 255, 255, .09) !important;
  border-radius: 22px !important;
  box-shadow: 0 18px 48px rgba(0, 0, 0, .5) !important;
}
__G__ [data-component="menu-v2-content"],
__G__ [data-component="popover-content"] {
  border-radius: 16px !important;
}

__G__ .ksb-rail {
  border: 1px solid rgba(255, 255, 255, .07) !important;
  border-radius: 24px !important;
  background: linear-gradient(180deg, #282a2c 0%, #1b1b1b 100%) !important;
  box-shadow: 0 14px 36px rgba(0, 0, 0, .35) !important;
  padding: 0 12px 12px !important;
}
__G__ .ksb-rail::before { display: none !important; }
__G__ .ksb-brand {
  min-height: 60px !important;
  border-bottom-color: rgba(255, 255, 255, .07) !important;
}
__G__ .ksb-avatar { border-radius: 50% !important; }
__G__ .ksb-online {
  border-color: #1b1b1b !important;
  border-radius: 50% !important;
  background: var(--nxg-green) !important;
}
__G__ .ksb-badges { padding-bottom: 10px !important; }
__G__ .ksb-meta { border-bottom-color: rgba(255, 255, 255, .07) !important; }
__G__ .ksb-group {
  padding: 10px 12px 4px !important;
  color: var(--nxg-muted) !important;
  font-size: 11.5px !important;
}
__G__ .ksb-item {
  padding: 0 14px !important;
  border: 1px solid transparent !important;
  border-radius: 999px !important;
  color: #c4c7c5 !important;
  font-size: 13.5px !important;
}
__G__ .ksb-item:hover {
  background: rgba(255, 255, 255, .07) !important;
  color: var(--nxg-text) !important;
}
__G__ .ksb-item.active {
  border-color: transparent !important;
  background: rgba(168, 199, 250, .16) !important;
  color: #e8f0fe !important;
  font-weight: 600 !important;
  box-shadow: none !important;
}
__G__ .ksb-item.active .ksb-ico { color: var(--nxg-accent) !important; }
__G__ .ksb-active-bar { display: none !important; }

__G__ [data-titlebar-tab] { border-radius: 999px !important; }
__G__ [data-titlebar-tab][data-active="true"] {
  background: rgba(168, 199, 250, .16) !important;
}
__G__ [data-slot="sidebar-header"] { background: transparent !important; }

@media (max-width: 767px) {
  __G__ [data-component="new-session"] { border-radius: 20px !important; }
  __G__ [data-component="new-session"] > div.absolute:has([data-component="composer"]) {
    padding:
      max(18px, env(safe-area-inset-top))
      14px
      max(20px, env(safe-area-inset-bottom))
      14px !important;
  }
  __G__ [data-component="new-session-wordmark"] { margin-bottom: 18px !important; }
  __G__ [data-component="new-session-wordmark"]::before {
    font-size: clamp(34px, 11vw, 48px);
  }
  __G__ [data-component="new-session-wordmark"]::after {
    margin-top: 6px;
    font-size: clamp(17px, 5.4vw, 24px);
  }
  __G__ [data-component="composer"] { border-radius: 26px !important; }
  __G__ [data-component="composer-editor"],
  __G__ [data-component="composer-scroll"] > div:not([data-component="composer-editor"]) {
    padding: 14px 18px 7px !important;
    font-size: 16px !important;
  }
  __G__ [data-component="composer"] > div:has(> [data-slot="composer-controls"]) {
    height: 46px !important;
    padding: 0 8px 6px 8px !important;
  }
  __G__ [data-slot="session-chat-panel"] > div.bg-v2-background-bg-base,
  __G__ [data-slot="session-chat-panel"] > div:has([data-slot="session-timeline-scroll"]),
  __G__ [data-slot="home-panel"] {
    border-radius: 20px !important;
  }
  __G__ [data-component="user-message"] [data-slot="user-message-text"] {
    padding: 9px 13px !important;
    border-radius: 18px !important;
  }

  __G__ [data-slot="mobile-drawer-overlay"] { background: rgba(0, 0, 0, .58) !important; }
  __G__ [data-slot="mobile-drawer-content"] {
    left: 0 !important;
    right: auto !important;
    top: 0 !important;
    bottom: 0 !important;
    width: min(86vw, 340px) !important;
    height: 100vh !important;
    height: 100dvh !important;
    max-height: none !important;
    padding: max(18px, env(safe-area-inset-top)) 12px max(14px, env(safe-area-inset-bottom)) max(12px, env(safe-area-inset-left)) !important;
    border: 1px solid rgba(255, 255, 255, .08) !important;
    border-left: 0 !important;
    border-radius: 0 26px 26px 0 !important;
    background:
      radial-gradient(130% 60% at 0% 0%, rgba(49, 134, 255, .16) 0%, rgba(49, 134, 255, 0) 55%),
      linear-gradient(180deg, #1e1f20 0%, #131314 100%) !important;
    box-shadow: 16px 0 42px rgba(0, 0, 0, .45) !important;
    transform: none !important;
    transition: none !important;
    overflow: hidden !important;
  }
  __G__ [data-slot="mobile-drawer-content"]:is([data-closing], [data-closed]) {
    visibility: hidden !important;
    pointer-events: none !important;
  }
  __G__ [data-slot="mobile-drawer-handle"] { display: none !important; }
  __G__ [data-slot="mobile-tabs-drawer"] {
    position: relative !important;
    display: flex !important;
    flex: 1 1 auto !important;
    flex-direction: column !important;
    min-height: 0 !important;
    gap: 12px !important;
    margin: 0 !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"]::before {
    content: "Sessões";
    display: block;
    order: 0;
    flex: none;
    padding: 2px 52px 4px 8px;
    color: #e8f0fe;
    font-size: 22px;
    font-weight: 500;
    line-height: 1.25;
    letter-spacing: -.025em;
  }
  __G__ [data-action="mobile-tabs-new-session"] {
    order: 1;
    flex: none;
    height: 44px !important;
    padding: 0 16px !important;
    gap: 10px !important;
    border: 1px solid rgba(255, 255, 255, .09) !important;
    border-radius: 999px !important;
    background: rgba(255, 255, 255, .065) !important;
    color: #e8f0fe !important;
    font-size: 14px !important;
    font-weight: 500 !important;
  }
  __G__ [data-action="mobile-tabs-new-session"]:hover {
    border-color: rgba(168, 199, 250, .30) !important;
    background: rgba(168, 199, 250, .16) !important;
  }
  __G__ [data-action="mobile-tabs-new-session"] svg { width: 16px !important; height: 16px !important; }
  __G__ [data-slot="mobile-tabs-drawer-list"] {
    order: 2;
    display: flex !important;
    flex: 1 1 auto !important;
    flex-direction: column !important;
    min-height: 0 !important;
    overflow: hidden !important;
  }
  __G__ [data-slot="mobile-tabs-drawer-list"] > [data-slot="vertical-tabs"] {
    display: flex !important;
    flex: 1 1 auto !important;
    flex-direction: column !important;
    min-height: 0 !important;
    overflow: hidden !important;
  }
  __G__ [data-slot="mobile-tabs-drawer-list"] [data-slot="vertical-tabs-scroll"] {
    flex: 1 1 auto !important;
    min-height: 0 !important;
    overflow-x: hidden !important;
    overflow-y: auto !important;
    overscroll-behavior: contain !important;
    gap: 4px !important;
    padding: 2px 2px 12px !important;
    scrollbar-width: none;
    -webkit-mask-image: none !important;
    mask-image: none !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-titlebar-tab] {
    height: auto !important;
    min-height: 48px !important;
    padding: 0 !important;
    gap: 0 !important;
    border-radius: 12px !important;
    background: transparent !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-titlebar-tab]:hover {
    background: rgba(255, 255, 255, .055) !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-titlebar-tab][data-active="true"] {
    background: rgba(168, 199, 250, .14) !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-titlebar-tab] [data-slot="tab-link"] {
    min-height: 48px !important;
    padding: 0 58px 0 14px !important;
    gap: 10px !important;
    color: #c4c7c5 !important;
    font-size: 13.5px !important;
    font-weight: 500 !important;
    text-decoration: none !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-titlebar-tab][data-active="true"] [data-slot="tab-link"] {
    color: #e8f0fe !important;
    font-weight: 600 !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-titlebar-tab] [data-slot="tab-title"] {
    color: inherit !important;
    font-weight: inherit !important;
    line-height: 1.3 !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-titlebar-tab] [data-slot="tab-project"] {
    color: var(--nxg-muted) !important;
    font-size: 11.5px !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-slot="tab-close"] button {
    border-radius: 50% !important;
    color: var(--nxg-muted) !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-slot="tab-close"] button:hover {
    background: rgba(255, 255, 255, .08) !important;
    color: var(--nxg-text) !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] > div:last-child {
    order: 3;
    flex: none;
    margin-top: 4px;
    padding-top: 8px;
    border-top: 1px solid rgba(255, 255, 255, .08) !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-action="mobile-tabs-home"],
  __G__ [data-slot="mobile-tabs-drawer"] [data-action="mobile-tabs-help"] {
    flex: 1 1 auto !important;
    height: 40px !important;
    padding: 0 12px !important;
    gap: 10px !important;
    border-radius: 12px !important;
    color: #c4c7c5 !important;
    font-size: 13.5px !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-action="mobile-tabs-home"]:hover,
  __G__ [data-slot="mobile-tabs-drawer"] [data-action="mobile-tabs-help"]:hover {
    background: rgba(255, 255, 255, .06) !important;
    color: var(--nxg-text) !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-action="mobile-tabs-home"][data-state="pressed"] {
    background: rgba(168, 199, 250, .14) !important;
    color: #e8f0fe !important;
  }
  __G__ [data-slot="mobile-tabs-drawer"] [data-action="mobile-tabs-home"] svg,
  __G__ [data-slot="mobile-tabs-drawer"] [data-action="mobile-tabs-help"] svg {
    width: 16px !important;
    height: 16px !important;
  }
  __G__ [data-action="mobile-tabs-settings"] {
    position: absolute !important;
    top: 0 !important;
    right: 0 !important;
    z-index: 2;
    display: flex !important;
    flex: none !important;
    align-items: center !important;
    justify-content: center !important;
    width: 40px !important;
    min-width: 40px !important;
    height: 40px !important;
    padding: 0 !important;
    border: 1px solid rgba(255, 255, 255, .08) !important;
    border-radius: 50% !important;
    background: rgba(255, 255, 255, .055) !important;
    color: #c4c7c5 !important;
    font-size: 0 !important;
    overflow: hidden !important;
  }
  __G__ [data-action="mobile-tabs-settings"]:hover {
    background: rgba(168, 199, 250, .18) !important;
    color: #e8f0fe !important;
  }
  __G__ [data-action="mobile-tabs-settings"] svg {
    width: 19px !important;
    height: 19px !important;
  }
  __G__:has([data-slot="mobile-drawer-content"]:not([data-closed])) #zencodeFab { display: none !important; }

  __G__ [data-kr-mount="1"][data-kr-dock="1"] {
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    box-sizing: border-box !important;
    width: 100% !important;
    height: 46px !important;
    min-height: 46px !important;
    margin: 0 !important;
    padding: 0 7px 6px !important;
    gap: 4px !important;
    background: transparent !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-kr-dock="row"] { display: contents !important; }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-kr-dock="row"].hidden { display: none !important; }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] {
    display: contents !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-controls"] {
    order: 2 !important;
    display: flex !important;
    flex: 1 1 0% !important;
    align-items: center !important;
    min-width: 0 !important;
    height: 34px !important;
    overflow-x: auto !important;
    overflow-y: hidden !important;
    overscroll-behavior-x: contain !important;
    scrollbar-width: none !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-controls"] > div {
    display: flex !important;
    align-items: center !important;
    gap: 4px !important;
    width: max-content !important;
    min-width: 100% !important;
    height: 100% !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-controls"] [data-component="button-v2"] {
    flex: 0 1 auto !important;
    min-width: 0 !important;
    max-width: min(42vw, 190px) !important;
    height: 32px !important;
    padding: 0 10px !important;
    border: 1px solid rgba(255, 255, 255, .085) !important;
    border-radius: 999px !important;
    background: rgba(255, 255, 255, .055) !important;
    color: var(--nxg-text) !important;
    font-size: 12px !important;
    font-weight: 500 !important;
    white-space: nowrap !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-controls"] [data-component="button-v2"]:hover {
    background: rgba(255, 255, 255, .10) !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > :is(
    [data-action="composer-attach-file"],
    [data-action="composer-commands"],
    [data-action="composer-context"],
    [data-action="composer-shell"]
  ) {
    order: 1 !important;
    flex: 0 0 34px !important;
    width: 34px !important;
    height: 34px !important;
    min-width: 34px !important;
    padding: 0 !important;
    margin: 0 !important;
    border: 0 !important;
    border-radius: 50% !important;
    background: transparent !important;
    color: var(--nxg-text) !important;
    font-size: 15px !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > :is(
    [data-action="composer-attach-file"],
    [data-action="composer-commands"],
    [data-action="composer-context"],
    [data-action="composer-shell"]
  ):hover {
    background: rgba(255, 255, 255, .08) !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > :is(
    [data-action="composer-attach-file"],
    [data-action="composer-commands"],
    [data-action="composer-context"],
    [data-action="composer-shell"]
  ):disabled {
    color: var(--nxg-muted) !important;
    opacity: .55 !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > [data-action="composer-attach-file"] svg {
    width: 20px !important;
    height: 20px !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > [data-action="composer-exit-shell"] {
    order: 1 !important;
    flex: 0 1 auto !important;
    height: 34px !important;
    max-width: 42vw !important;
    padding: 0 12px !important;
    border-radius: 999px !important;
    font-size: 12.5px !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > [data-action="composer-alternate-delivery"] {
    order: 3 !important;
    flex: 0 1 auto !important;
    height: 34px !important;
    max-width: 30vw !important;
    padding: 0 10px !important;
    border-color: rgba(168, 199, 250, .24) !important;
    border-radius: 999px !important;
    background: rgba(168, 199, 250, .14) !important;
    color: #e8f0fe !important;
    font-size: 12px !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > .flex-1 {
    display: none !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > [data-action="composer-submit"] {
    order: 5 !important;
    margin-left: auto !important;
    flex: 0 0 38px !important;
    width: 38px !important;
    height: 38px !important;
    min-width: 38px !important;
    gap: 0 !important;
    padding: 0 !important;
    border: 0 !important;
    border-radius: 50% !important;
    background: linear-gradient(135deg, #0b57d0 0%, #3186ff 100%) !important;
    color: #fff !important;
    font-size: 0 !important;
    box-shadow: 0 2px 10px rgba(49, 134, 255, .32) !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > [data-action="composer-submit"] svg {
    width: 18px !important;
    height: 18px !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > [data-action="composer-submit"]:disabled,
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > [data-action="composer-submit"][data-disabled] {
    background: rgba(255, 255, 255, .08) !important;
    color: var(--nxg-faint) !important;
    box-shadow: none !important;
    opacity: 1 !important;
  }
  __G__ [data-kr-mount="1"][data-kr-dock="1"] [data-slot="composer-touch-bar"] > [data-action="composer-submit"][data-variant="neutral"] {
    background: rgba(255, 255, 255, .12) !important;
    color: #e8f0fe !important;
    box-shadow: none !important;
  }
  __G__ [data-component="session-composer-dock"]:has([data-slot="composer-touch-bar"]) {
    padding-bottom: max(12px, env(safe-area-inset-bottom)) !important;
  }
}
'''


def gemini_css() -> str:
    return _CSS.replace("__G__", 'html[data-tc-theme="gemini"]')
