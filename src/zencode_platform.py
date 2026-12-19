"""Android/Termux platform helpers shared by the ZenCode backend.

Termux ships OpenCode with its XDG data/config roots moved to ``opencode1``.
Resolving those paths in one place lets the daemon, gateway and provider bridge
use the same files as the installed OpenCode CLI on Android, while keeping the
standard Linux/Windows behaviour unchanged.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import webbrowser

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_ANDROID = sys.platform == "android"
IS_APK = IS_ANDROID and os.environ.get("ZENCODE_APP", "").strip() == "1"
IS_TERMUX = IS_ANDROID and not IS_APK and (
    "com.termux" in os.environ.get("PREFIX", "")
    or "com.termux" in str(sys.prefix)
    or "com.termux" in str(sys.executable)
)


def zencode_data_home() -> Path:
    """Stable ZenCode state root; Termux's exported XDG_DATA_HOME (opencode1) must not move it."""
    override = os.environ.get("ZENCODE_DATA_HOME", "").strip()
    if override:
        return Path(override).expanduser()
    if IS_ANDROID:
        return Path.home() / ".local" / "share"
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))


def opencode_spawn_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for spawning OpenCode with the same opencode1 roots resolved here."""
    env = dict(os.environ if base is None else base)
    data_dir = opencode_data_dir()
    config_dir = opencode_config_dir()
    root = data_dir.parent.name or "opencode"
    forced = bool(
        os.environ.get("ZENCODE_OPENCODE_DATA_DIR", "").strip()
        or os.environ.get("ZENCODE_OPENCODE_CONFIG_DIR", "").strip()
    )
    pairs = (
        ("XDG_DATA_HOME", str(data_dir.parent), forced),
        ("XDG_CONFIG_HOME", str(config_dir.parent), forced),
        ("XDG_CACHE_HOME", str(Path.home() / ".cache" / root), False),
        ("XDG_STATE_HOME", str(Path.home() / ".local" / "state" / root), False),
    )
    for key, value, must_set in pairs:
        if must_set or not env.get(key):
            env[key] = value
    env.setdefault("OPENCODE_DISABLE_AUTOUPDATE", "1")
    return env


def _candidate_dir(*candidates: Path | None) -> Path:
    clean = [p for p in candidates if p is not None]
    for path in clean:
        try:
            if path.is_dir():
                return path
        except OSError:
            continue
    return clean[0]


def opencode_data_dir() -> Path:
    """Directory holding OpenCode's database, logs and tool output."""
    override = os.environ.get("ZENCODE_OPENCODE_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    home = Path.home()
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    xdg_root = Path(xdg).expanduser() if xdg else None
    if IS_ANDROID:
        # The Termux package sets XDG_DATA_HOME=~/.local/share/opencode1.
        return _candidate_dir(
            (xdg_root / "opencode") if xdg_root else None,
            home / ".local" / "share" / "opencode1" / "opencode",
            home / ".local" / "share" / "opencode",
        )
    return (xdg_root or (home / ".local" / "share")) / "opencode"


def opencode_config_dir() -> Path:
    """Directory holding OpenCode's opencode.json(c) and service.json."""
    override = os.environ.get("ZENCODE_OPENCODE_CONFIG_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    home = Path.home()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    xdg_root = Path(xdg).expanduser() if xdg else None
    if IS_ANDROID:
        # The Termux package sets XDG_CONFIG_HOME=~/.config/opencode1.
        return _candidate_dir(
            (xdg_root / "opencode") if xdg_root else None,
            home / ".config" / "opencode1" / "opencode",
            home / ".config" / "opencode",
        )
    return (xdg_root or (home / ".config")) / "opencode"


def opencode_config_path() -> Path:
    """Existing OpenCode config file, or the conventional default path."""
    folder = opencode_config_dir()
    for name in ("opencode.jsonc", "opencode.json"):
        candidate = folder / name
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return folder / "opencode.json"


def opencode_service_file() -> Path:
    return opencode_config_dir() / "service.json"


def opencode_db_path() -> Path:
    """Most recently touched ``opencode*.db`` in the active data directory."""
    data_dir = opencode_data_dir()
    default = data_dir / "opencode.db"
    best, best_mtime = default, -1.0
    try:
        for db in data_dir.glob("opencode*.db"):
            if not db.is_file():
                continue
            mtime = db.stat().st_mtime
            wal = db.with_name(db.name + "-wal")
            if wal.is_file():
                mtime = max(mtime, wal.stat().st_mtime)
            if mtime > best_mtime:
                best, best_mtime = db, mtime
    except OSError:
        pass
    return best


def opencode_cli_path() -> str | None:
    """Resolve the OpenCode CLI binary/wrapper available on PATH or env."""
    for var in ("ZENCODE_OPENCODE_CLI", "OUC_REAL_BIN"):
        explicit = os.environ.get(var, "").strip()
        if explicit and Path(explicit).is_file() and os.access(explicit, os.X_OK):
            return explicit
    found = shutil.which("opencode")
    if found:
        return found
    prefix_bin = Path(sys.prefix) / "bin" / "opencode"
    if prefix_bin.is_file() and os.access(prefix_bin, os.X_OK):
        return str(prefix_bin)
    return None


def _queue_android_url(url: str) -> bool:
    """Hand a URL to the APK's native open-url watcher through a private file."""
    target = os.environ.get("ZENCODE_ANDROID_OPEN_URL_FILE", "").strip()
    if not target:
        return False
    try:
        path = Path(target)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        tmp.write_text(url + "\n", encoding="utf-8")
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def open_external_url(url: str) -> bool:
    """Open a local/remote URL with the platform handler (Termux/APK aware)."""
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return False
    if IS_ANDROID:
        if IS_APK and _queue_android_url(url):
            return True
        argv_list = []
        if not IS_APK:
            termux_open = shutil.which("termux-open-url")
            if termux_open:
                argv_list.append([termux_open, url])
        am = shutil.which("am")
        if am:
            argv_list.append([am, "start", "-a", "android.intent.action.VIEW", "-d", url])
        for argv in argv_list:
            try:
                subprocess.Popen(
                    argv,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return True
            except OSError:
                continue
        return False
    if IS_WINDOWS:
        try:
            os.startfile(url)  # type: ignore[attr-defined]
            return True
        except OSError:
            pass
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False
