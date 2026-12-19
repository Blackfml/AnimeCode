"""Read-only analytics for OpenCode Desktop local SQLite database (opencode.db).

Computes real token usage per model, daily activity heatmap (84 days / 12 weeks),
streaks, cache hit rate, average TPS / TTFT, and book-length equivalence without
ever locking or writing to OpenCode's database.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

_CACHE_LOCK = threading.Lock()
_CACHE_TS = 0.0
_CACHE_DATA: dict | None = None
_CACHE_TTL = 15.0


def _latest_db_in(directory: Path) -> Path | None:
    try:
        files = [p for p in directory.glob('opencode*.db') if p.is_file()]
        if not files:
            return None
        def stamp(path: Path) -> float:
            mtime = path.stat().st_mtime
            wal = path.with_name(path.name + '-wal')
            if wal.is_file():
                mtime = max(mtime, wal.stat().st_mtime)
            return mtime
        return max(files, key=stamp)
    except OSError:
        return None


def _find_db() -> Path | None:
    explicit_file = os.environ.get('ZENCODE_OPENCODE_DB', '').strip()
    if explicit_file:
        path = Path(explicit_file).expanduser()
        if path.is_file():
            return path
    explicit_dir = os.environ.get('ZENCODE_OPENCODE_DATA_DIR', '').strip()
    if explicit_dir:
        directory = Path(explicit_dir).expanduser()
        found = _latest_db_in(directory) or directory / 'opencode.db'
        if found.is_file():
            return found
    try:
        import zencode_platform
        found = zencode_platform.opencode_db_path()
        if found.is_file():
            return found
    except Exception:
        pass
    home = Path.home()
    roots = []
    xdg = os.environ.get('XDG_DATA_HOME', '').strip()
    if xdg:
        roots.append(Path(xdg).expanduser() / 'opencode')
    roots.extend([
        home / '.local' / 'share' / 'opencode1' / 'opencode',
        home / '.local' / 'share' / 'opencode',
    ])
    for variable in ('LOCALAPPDATA', 'APPDATA'):
        value = os.environ.get(variable, '').strip()
        if value:
            roots.append(Path(value).expanduser() / 'opencode')
    for root in roots:
        found = _latest_db_in(root)
        if found:
            return found
    for root in roots:
        candidate = root / 'opencode.db'
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def _ts_to_local_date(ts_val) -> _dt.date | None:
    if not ts_val:
        return None
    try:
        v = float(ts_val)
        if v > 1e12:
            v /= 1000.0
        return _dt.datetime.fromtimestamp(v).date()
    except (ValueError, OSError, OverflowError):
        return None


def _empty_result(note: str = '') -> dict:
    today = _dt.date.today()
    days = []
    for i in range(83, -1, -1):
        d = today - _dt.timedelta(days=i)
        days.append({'date': d.isoformat(), 'tokens': 0, 'messages': 0, 'level': 0})
    return {
        'ok': True,
        'available': False,
        'note': note,
        'totals': {
            'input': 0, 'output': 0, 'reasoning': 0,
            'cache_read': 0, 'cache_write': 0, 'total': 0,
            'messages': 0, 'sessions': 0, 'books': 0.0,
            'cache_hit_pct': 0.0, 'avg_tps': 0.0, 'avg_ttft_ms': 0,
            'today_tokens': 0, 'week_tokens': 0,
        },
        'streak': {'current': 0, 'best': 0, 'active_days': 0},
        'heatmap': days,
        'models': [],
    }


def _compute() -> dict:
    db = _find_db()
    if not db:
        return _empty_result('Banco de dados do OpenCode ainda não encontrado.')

    uri = f'file:{db.as_posix()}?mode=ro'
    today = _dt.date.today()
    week_cutoff = today - _dt.timedelta(days=6)

    tot_in = tot_out = tot_reas = tot_cr = tot_cw = 0
    tot_msgs = 0
    today_tokens = 0
    week_tokens = 0
    tps_sum = 0.0
    tps_cnt = 0
    ttft_sum = 0.0
    ttft_cnt = 0

    by_day: dict[str, list[int]] = {}  # iso -> [tokens, msgs]
    by_model: dict[str, dict] = {}

    con = None
    try:
        con = sqlite3.connect(uri, uri=True, timeout=2.0)
        con.execute('PRAGMA query_only = ON')
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        sessions_count = 0
        if 'session_v2' in tables:
            sessions_count = int(con.execute('SELECT COUNT(*) FROM session_v2').fetchone()[0] or 0)
        if 'session_message' not in tables:
            return _empty_result('Nenhuma mensagem registrada ainda no OpenCode.')

        def legacy_rows() -> list[tuple]:
            out = []
            cur = con.execute(
                "SELECT time_created, data FROM session_message WHERE type = 'assistant'"
            )
            for t_created, raw in cur:
                if not raw:
                    continue
                try:
                    d = json.loads(raw)
                except (ValueError, TypeError):
                    continue
                if not isinstance(d, dict):
                    continue
                toks = d.get('tokens')
                if not isinstance(toks, dict):
                    continue
                cache = toks.get('cache') if isinstance(toks.get('cache'), dict) else {}
                tm = d.get('time') if isinstance(d.get('time'), dict) else {}
                m_obj = d.get('model')
                if isinstance(m_obj, dict):
                    m_id = str(m_obj.get('id') or m_obj.get('modelID') or 'desconhecido')
                    m_prov = str(m_obj.get('providerID') or '')
                elif isinstance(m_obj, str) and m_obj:
                    m_id = m_obj
                    m_prov = ''
                else:
                    m_id = 'desconhecido'
                    m_prov = ''
                out.append((
                    t_created or 0,
                    int(toks.get('input') or 0),
                    int(toks.get('output') or 0),
                    int(toks.get('reasoning') or 0),
                    int(cache.get('read') or 0),
                    int(cache.get('write') or 0),
                    int(tm.get('created') or 0),
                    int(tm.get('firstToken') or 0),
                    int(tm.get('completed') or tm.get('streamed') or 0),
                    m_id,
                    m_prov,
                ))
            return out

        query = """
            SELECT
                time_created,
                COALESCE(CAST(json_extract(data, '$.tokens.input') AS INTEGER), 0),
                COALESCE(CAST(json_extract(data, '$.tokens.output') AS INTEGER), 0),
                COALESCE(CAST(json_extract(data, '$.tokens.reasoning') AS INTEGER), 0),
                COALESCE(CAST(json_extract(data, '$.tokens.cache.read') AS INTEGER), 0),
                COALESCE(CAST(json_extract(data, '$.tokens.cache.write') AS INTEGER), 0),
                COALESCE(CAST(json_extract(data, '$.time.created') AS INTEGER), 0),
                COALESCE(CAST(json_extract(data, '$.time.firstToken') AS INTEGER), 0),
                COALESCE(CAST(json_extract(data, '$.time.completed') AS INTEGER),
                         CAST(json_extract(data, '$.time.streamed') AS INTEGER), 0),
                CASE WHEN json_type(data, '$.model') = 'text'
                     THEN json_extract(data, '$.model')
                     ELSE COALESCE(json_extract(data, '$.model.id'),
                                   json_extract(data, '$.model.modelID'),
                                   'desconhecido') END,
                COALESCE(json_extract(data, '$.model.providerID'), '')
            FROM session_message
            WHERE type = 'assistant' AND json_valid(data) = 1
        """
        try:
            raw_rows = con.execute(query).fetchall()
        except sqlite3.Error:
            raw_rows = legacy_rows()

        for (
            t_created, t_in, t_out, t_reas, t_cr, t_cw,
            created_ms, ft_ms, done_ms, m_id, m_prov,
        ) in raw_rows:
            t_in = int(t_in or 0)
            t_out = int(t_out or 0)
            t_reas = int(t_reas or 0)
            t_cr = int(t_cr or 0)
            t_cw = int(t_cw or 0)
            msg_total = t_in + t_out + t_reas + t_cr + t_cw
            if msg_total <= 0:
                continue

            tot_in += t_in
            tot_out += t_out
            tot_reas += t_reas
            tot_cr += t_cr
            tot_cw += t_cw
            tot_msgs += 1

            c_ms = int(created_ms or t_created or 0)
            ft_ms = int(ft_ms or 0)
            done_ms = int(done_ms or 0)
            msg_tps = 0.0
            if ft_ms and done_ms and done_ms > ft_ms and (t_out + t_reas) > 0:
                dur_s = (done_ms - ft_ms) / 1000.0
                if 0.05 <= dur_s <= 600.0:
                    msg_tps = (t_out + t_reas) / dur_s
                    if msg_tps <= 2500.0:
                        tps_sum += msg_tps
                        tps_cnt += 1
            if c_ms and ft_ms and ft_ms > c_ms:
                ttft = ft_ms - c_ms
                if 10 <= ttft <= 120_000:
                    ttft_sum += ttft
                    ttft_cnt += 1

            day = _ts_to_local_date(c_ms)
            if day:
                iso = day.isoformat()
                slot = by_day.get(iso)
                if slot is None:
                    by_day[iso] = [msg_total, 1]
                else:
                    slot[0] += msg_total
                    slot[1] += 1
                if day == today:
                    today_tokens += msg_total
                if day >= week_cutoff:
                    week_tokens += msg_total

            m_id = str(m_id or 'desconhecido')
            m_prov = str(m_prov or '')
            mslot = by_model.get(m_id)
            if mslot is None:
                mslot = {
                    'id': m_id, 'provider': m_prov,
                    'input': 0, 'output': 0, 'reasoning': 0,
                    'cache_read': 0, 'cache_write': 0, 'total': 0,
                    'messages': 0, '_tps_sum': 0.0, '_tps_cnt': 0,
                }
                by_model[m_id] = mslot
            mslot['input'] += t_in
            mslot['output'] += t_out
            mslot['reasoning'] += t_reas
            mslot['cache_read'] += t_cr
            mslot['cache_write'] += t_cw
            mslot['total'] += msg_total
            mslot['messages'] += 1
            if msg_tps > 0:
                mslot['_tps_sum'] += msg_tps
                mslot['_tps_cnt'] += 1
    except sqlite3.Error as exc:
        return _empty_result(f'Leitura temporariamente indisponível: {exc}')
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass

    grand_total = tot_in + tot_out + tot_reas + tot_cr + tot_cw
    cache_denom = tot_in + tot_cr
    cache_hit_pct = round((tot_cr / cache_denom) * 100.0, 1) if cache_denom > 0 else 0.0
    avg_tps = round(tps_sum / tps_cnt, 1) if tps_cnt > 0 else 0.0
    avg_ttft_ms = int(round(ttft_sum / ttft_cnt)) if ttft_cnt > 0 else 0

    # Build 84-day heatmap (12 weeks)
    heat_raw = []
    max_day_toks = 0
    for i in range(83, -1, -1):
        d = today - _dt.timedelta(days=i)
        iso = d.isoformat()
        toks_d, msgs_d = by_day.get(iso, (0, 0))
        if toks_d > max_day_toks:
            max_day_toks = toks_d
        heat_raw.append((iso, toks_d, msgs_d))

    heatmap = []
    for iso, toks_d, msgs_d in heat_raw:
        if toks_d <= 0 or max_day_toks <= 0:
            lvl = 0
        else:
            ratio = toks_d / max_day_toks
            lvl = 1 if ratio < 0.22 else (2 if ratio < 0.48 else (3 if ratio < 0.76 else 4))
        heatmap.append({'date': iso, 'tokens': toks_d, 'messages': msgs_d, 'level': lvl})

    # Streaks over all recorded days
    active_dates = sorted(_dt.date.fromisoformat(k) for k, v in by_day.items() if v[0] > 0)
    active_set = set(active_dates)
    best_streak = 0
    cur_run = 0
    prev_d = None
    for d in active_dates:
        if prev_d is not None and (d - prev_d).days == 1:
            cur_run += 1
        else:
            cur_run = 1
        if cur_run > best_streak:
            best_streak = cur_run
        prev_d = d

    current_streak = 0
    probe = today if today in active_set else (today - _dt.timedelta(days=1))
    while probe in active_set:
        current_streak += 1
        probe -= _dt.timedelta(days=1)

    # Sort models by total tokens
    models_out = []
    for m in sorted(by_model.values(), key=lambda x: x['total'], reverse=True)[:12]:
        m_cd = m['input'] + m['cache_read']
        models_out.append({
            'id': m['id'],
            'provider': m['provider'],
            'input': m['input'],
            'output': m['output'],
            'reasoning': m['reasoning'],
            'cache_read': m['cache_read'],
            'total': m['total'],
            'messages': m['messages'],
            'pct': round((m['total'] / grand_total) * 100.0, 1) if grand_total > 0 else 0.0,
            'avg_tps': round(m['_tps_sum'] / m['_tps_cnt'], 1) if m['_tps_cnt'] > 0 else 0.0,
            'cache_hit_pct': round((m['cache_read'] / m_cd) * 100.0, 1) if m_cd > 0 else 0.0,
        })

    return {
        'ok': True,
        'available': True,
        'note': '',
        'totals': {
            'input': tot_in,
            'output': tot_out,
            'reasoning': tot_reas,
            'cache_read': tot_cr,
            'cache_write': tot_cw,
            'total': grand_total,
            'messages': tot_msgs,
            'sessions': sessions_count,
            'books': round((tot_in + tot_out + tot_reas) / 120_000.0, 1),
            'cache_hit_pct': cache_hit_pct,
            'avg_tps': avg_tps,
            'avg_ttft_ms': avg_ttft_ms,
            'today_tokens': today_tokens,
            'week_tokens': week_tokens,
        },
        'streak': {
            'current': current_streak,
            'best': best_streak,
            'active_days': len(active_dates),
        },
        'heatmap': heatmap,
        'models': models_out,
    }


def stats(force: bool = False) -> dict:
    global _CACHE_TS, _CACHE_DATA
    now = time.monotonic()
    with _CACHE_LOCK:
        if not force and _CACHE_DATA is not None and (now - _CACHE_TS) < _CACHE_TTL:
            return _CACHE_DATA
    data = _compute()
    with _CACHE_LOCK:
        _CACHE_TS = now
        _CACHE_DATA = data
    return data
