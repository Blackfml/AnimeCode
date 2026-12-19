from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import opennexus_usage


def _make_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    now_ms = int(time.time() * 1000)
    data = {
        "tokens": {"input": 100, "output": 40, "reasoning": 10, "cache": {"read": 850, "write": 5}},
        "time": {"created": now_ms - 2000, "firstToken": now_ms - 1000, "completed": now_ms},
        "model": {"id": "test-model", "providerID": "test-provider"},
    }
    con = sqlite3.connect(path)
    try:
        con.execute("CREATE TABLE session_v2 (id TEXT PRIMARY KEY)")
        con.execute("CREATE TABLE session_message (id TEXT, session_id TEXT, type TEXT, time_created INTEGER, data TEXT)")
        con.execute("INSERT INTO session_v2 (id) VALUES ('s1')")
        con.execute(
            "INSERT INTO session_message VALUES ('m1', 's1', 'assistant', ?, ?)",
            (now_ms, json.dumps(data)),
        )
        con.execute(
            "INSERT INTO session_message VALUES ('m2', 's1', 'assistant', ?, ?)",
            (now_ms, json.dumps({"tokens": {"input": 1, "output": 1, "cache": {"read": 0}}, "model": "legacy-model"})),
        )
        con.commit()
    finally:
        con.close()


@pytest.fixture(autouse=True)
def _clear_usage_cache():
    opennexus_usage._CACHE_DATA = None
    opennexus_usage._CACHE_TS = 0.0
    yield
    opennexus_usage._CACHE_DATA = None
    opennexus_usage._CACHE_TS = 0.0


def test_find_db_uses_android_data_dir_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / "data" / "opencode.db"
    _make_db(db)
    monkeypatch.setenv("ZENCODE_OPENCODE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("ZENCODE_OPENCODE_DB", raising=False)

    result = opennexus_usage.stats(force=True)

    assert opennexus_usage._find_db() == db
    assert result["available"] is True
    totals = result["totals"]
    assert totals["total"] == 1007
    assert totals["messages"] == 2
    assert totals["sessions"] == 1
    assert totals["today_tokens"] == 1007
    assert totals["cache_hit_pct"] == 89.4
    assert result["models"][0]["id"] == "test-model"
    assert result["heatmap"][-1]["tokens"] == 1007


def test_find_db_falls_back_to_opencode1_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / ".local" / "share" / "opencode1" / "opencode" / "opencode.db"
    _make_db(db)
    monkeypatch.delenv("ZENCODE_OPENCODE_DB", raising=False)
    monkeypatch.delenv("ZENCODE_OPENCODE_DATA_DIR", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))

    assert opennexus_usage._find_db() == db


def test_ui_exposes_usage_tab_and_android_friendly_heatmap() -> None:
    from zencode_ui_js import build_zencode_bundle_js

    bundle = build_zencode_bundle_js()
    assert 'id="krTab-usage"' in bundle
    assert "Uso &amp; tokens" in bundle
    assert "function usageHeatHtml" in bundle
    assert "kr-usage-tiles" in bundle
    assert "loadUsage(true)" in bundle
    assert "usageLoading" in bundle
    assert "@media(max-width:760px)" in bundle
