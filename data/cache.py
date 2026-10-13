# -*- coding: utf-8 -*-
"""Daily-bar SQLite store: the bars.db schema and a reader (DailyCache) for one market's database.

data/markets.py puts each market's stores under <CACHE_DIR>/markets/<id>/; data/market_store.py
writes bars.db with _SCHEMA and reads it through DailyCache(db_path=...).
adjust: 'qfq' (split- and dividend-adjusted) / 'split' (split-adjusted only).
"""
import os
import sqlite3
from pathlib import Path

import pandas as pd


# cache dir: env LWQUANT_CACHE_DIR > config/params.yaml data.cache_dir > data/cache
def _resolve_cache_dir() -> Path:
    env = os.environ.get("LWQUANT_CACHE_DIR")
    if env:
        return Path(env)
    try:
        import yaml
        cfg_path = Path(__file__).resolve().parent.parent / "config" / "params.yaml"
        if cfg_path.exists():
            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
            d = (cfg or {}).get("data", {}).get("cache_dir")
            if d:
                p = Path(str(d))
                return p if p.is_absolute() else Path(__file__).resolve().parent.parent / p
    except Exception:
        pass
    return Path(__file__).resolve().parent.parent / "data" / "cache"


CACHE_DIR = _resolve_cache_dir()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_bar (
    code       TEXT NOT NULL,
    date       TEXT NOT NULL,
    open       REAL, high REAL, low REAL, close REAL,
    preclose   REAL, volume REAL, amount REAL,
    turn       REAL, pct_chg REAL, is_st INTEGER,
    adjust     TEXT NOT NULL,
    source     TEXT NOT NULL,
    PRIMARY KEY (code, date, adjust)
);
CREATE INDEX IF NOT EXISTS idx_daily_bar ON daily_bar (code, adjust, date);

CREATE TABLE IF NOT EXISTS bar_meta (
    code       TEXT NOT NULL,
    adjust     TEXT NOT NULL,
    start_date TEXT,
    end_date   TEXT,
    rows       INTEGER,
    updated_at TEXT,
    PRIMARY KEY (code, adjust)
);
"""

_NUM_COLS = ["open", "high", "low", "close", "preclose",
             "volume", "amount", "turn", "pct_chg"]
_ALL_COLS = ["code", "date", "open", "high", "low", "close", "preclose",
             "volume", "amount", "turn", "pct_chg", "is_st", "adjust", "source"]


class DailyCache:
    """Reader for one bars.db. Reads use read-only connections, so a reader never blocks the
    writer (market_update) and never sees a half-written file as immutable."""

    def __init__(self, db_path):
        self.db_path = Path(db_path).resolve()   # file: URIs need an absolute path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as con:
            con.executescript(_SCHEMA)

    def _connect_ro(self):
        return sqlite3.connect(f"{self.db_path.as_uri()}?mode=ro", uri=True, timeout=10)

    def get_daily(self, code, start=None, end=None, adjust="qfq"):
        """Bars for one code and adjust, ascending by date; None when there are none."""
        sql = "SELECT " + ",".join(_ALL_COLS) + " FROM daily_bar WHERE code=? AND adjust=?"
        args = [code.upper(), adjust]
        if start:
            sql += " AND date>=?"
            args.append(start)
        if end:
            sql += " AND date<=?"
            args.append(end)
        con = self._connect_ro()
        try:
            rows = con.execute(sql + " ORDER BY date", args).fetchall()
        finally:
            con.close()
        if not rows:
            return None
        df = pd.DataFrame(rows, columns=_ALL_COLS)
        for c in _NUM_COLS:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        return df

    def get_daily_batch(self, codes, start=None, end=None, adjust="qfq", fields=None):
        """{code: bars ascending by date} for many codes in chunks of 500 (SQLite variable limit);
        codes without bars are left out. fields=["close", ...] reads only those columns."""
        codes = [str(c).upper() for c in codes if c]
        if not codes:
            return {}
        if fields is None:
            sel_cols, num_cols = _ALL_COLS, _NUM_COLS
        else:
            flds = [f for f in fields if f in _NUM_COLS or f == "is_st"]
            sel_cols = ["code", "date"] + flds + ["adjust"]
            num_cols = [f for f in flds if f in _NUM_COLS]
        sql_head = "SELECT " + ",".join(sel_cols) + " FROM daily_bar WHERE adjust=? AND code IN ("
        out = {}
        con = self._connect_ro()
        try:
            for i in range(0, len(codes), 500):
                chunk = codes[i:i + 500]
                sql = sql_head + ",".join("?" * len(chunk)) + ")"
                args = [adjust] + chunk
                if start:
                    sql += " AND date>=?"
                    args.append(start)
                if end:
                    sql += " AND date<=?"
                    args.append(end)
                rows = con.execute(sql + " ORDER BY code, date", args).fetchall()
                if not rows:
                    continue
                df = pd.DataFrame(rows, columns=sel_cols)
                for c in num_cols:
                    df[c] = pd.to_numeric(df[c], errors="coerce")
                for code, g in df.groupby("code"):
                    out[code] = g.reset_index(drop=True)
        finally:
            con.close()
        return out

    def get_meta(self, code, adjust="qfq"):
        """Stored date range and row count for one code, or None."""
        con = self._connect_ro()
        try:
            row = con.execute("SELECT code,adjust,start_date,end_date,rows,updated_at FROM bar_meta "
                              "WHERE code=? AND adjust=?", (code.upper(), adjust)).fetchone()
        finally:
            con.close()
        if not row:
            return None
        return dict(zip(("code", "adjust", "start_date", "end_date", "rows", "updated_at"), row))
