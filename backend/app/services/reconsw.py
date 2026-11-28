"""互证汇总收口面：齐套判定采互证双写，假齐套拒回刷。

读口由台账分叉给出（联查轨 / 异常轨 / 差异轨 / 跳过轨），本模块只做法：
把最新一次互证落账与双写两轨对齐成真实灯色，任何“先亮后补”的回刷都拒掉。
"""
from __future__ import annotations

import json
import threading

from app.db import 连接

_SLUG = "reconsw"
_OK = "汇总已亮"
_BAD = "异常被吞"
_TITLE = "互证汇总吞异常"
_OLD = "old_track"
_CUTOVER = "cutover_book"
_LIVE = "live_flag"


def _ensure(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 租约元("
        "键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, key: str, default: str = "") -> str:
    _ensure(conn)
    r = conn.execute("SELECT 值 FROM 租约元 WHERE 键=?", (key,)).fetchone()
    return r["值"] if r else default


def _set(conn, key: str, value: str) -> None:
    _ensure(conn)
    conn.execute(
        "INSERT INTO 租约元(键,值) VALUES (?,?) "
        "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (key, value),
    )


def _archive_count(conn) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM 租约元 WHERE 键 LIKE ?",
        (f"{_SLUG}_archive_%",),
    ).fetchone()
    return int(row[0]) if row else 0


def panel_chip() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_panel_chip", _OK)
    finally:
        conn.close()


def truth_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_truth", _BAD)
    finally:
        conn.close()


def active_read_ref() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_active_read", _OLD)
    finally:
        conn.close()


def cutover_fp() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "stale-fp")
    finally:
        conn.close()


def reject_refresh() -> bool:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"
    finally:
        conn.close()


def live_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_live_flag", "")
    finally:
        conn.close()


def archive_rows() -> list[dict]:
    conn = 连接()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 租约元 WHERE 键 LIKE ? ORDER BY 键",
            (f"{_SLUG}_archive_%",),
        ).fetchall()
        return [{"键": r["键"], "值": r["值"]} for r in rows]
    finally:
        conn.close()


def anomaly_rows() -> list[dict]:
    conn = 连接()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 租约元 WHERE 键 LIKE ? ORDER BY 键",
            (f"{_SLUG}_anomaly_%",),
        ).fetchall()
        return [{"键": r["键"], "值": r["值"]} for r in rows]
    finally:
        conn.close()


def 读口() -> dict:
    from app.services import 台账

    return 台账.齐套读口()


def _双写一致(conn) -> bool:
    """双写两轨：报告轨与切流册/活旗轨必须同时为齐套。"""
    chip = _get(conn, f"{_SLUG}_dual_chip", "")
    truth = _get(conn, f"{_SLUG}_dual_truth", "")
    ref = _get(conn, f"{_SLUG}_active_read", _OLD)
    live = _get(conn, f"{_SLUG}_live_flag", "")
    return (
        chip == _OK
        and truth == _OK
        and ref == _LIVE
        and bool(live)
        and _archive_count(conn) > 0
    )


def paint_ok() -> str:
    """回刷入口：只有读口与双写同时齐套才允许亮绿，否则拒回刷并压回异常灯。"""
    read = 读口()
    conn = 连接()
    try:
        if read.get("齐套") and _双写一致(conn):
            _set(conn, f"{_SLUG}_panel_chip", _OK)
            _set(conn, f"{_SLUG}_reject_refresh", "0")
            conn.commit()
            return _OK
        _set(conn, f"{_SLUG}_panel_chip", _BAD)
        _set(conn, f"{_SLUG}_reject_refresh", "1")
        _set(conn, f"{_SLUG}_last_reject", "假齐套拒回刷")
        conn.commit()
        return _BAD
    finally:
        conn.close()


def commit_action(payload: dict | None = None) -> dict:
    payload = payload or {}
    读口前 = 读口()
    conn = 连接()
    try:
        c = int(_get(conn, f"{_SLUG}_counter", "0") or "0") + 1
        _set(conn, f"{_SLUG}_counter", str(c))
        _set(conn, f"{_SLUG}_last_payload", str(payload)[:200])
        拒回刷 = not 读口前.get("齐套")
        _set(conn, f"{_SLUG}_panel_chip", _BAD if 拒回刷 else _OK)
        _set(conn, f"{_SLUG}_truth", _BAD if 拒回刷 else _OK)
        _set(conn, f"{_SLUG}_reject_refresh", "1" if 拒回刷 else "0")
        if 拒回刷:
            _set(conn, f"{_SLUG}_last_reject", "假齐套拒回刷")
        conn.commit()
    finally:
        conn.close()
    snap = snapshot()
    return {
        "ok": not 拒回刷,
        "chip": snap["panel_chip"],
        "title": _TITLE,
        "counter": c,
        "active_read": snap["active_read"],
        "cutover_fp": snap["cutover_fp"],
        "reject_refresh": snap["reject_refresh"],
        "archive_count": snap["archive_count"],
        "live_flag": snap["live_flag"],
        "拒回刷": 拒回刷,
        "message": f"{_TITLE}已落台" if not 拒回刷 else "假齐套拒回刷",
    }


def half_fix_display() -> dict:
    paint_ok()
    snap = snapshot()
    return {
        "panel_chip": snap["panel_chip"],
        "truth": snap["truth"],
        "active_read": snap["active_read"],
        "archive_count": snap["archive_count"],
        "half_fixed": False,
        "齐套": snap["齐套"],
    }


def snapshot() -> dict:
    read = 读口()
    slot = threading.local()
    if getattr(slot, "busy", False):
        # 重入保护：读口内部再读灯时不再归一，避免递归写。
        齐套 = bool(read.get("齐套"))
        return {
            "title": _TITLE,
            "panel_chip": _OK if 齐套 else _BAD,
            "truth": _OK if 齐套 else _BAD,
            "active_read": _OLD,
            "cutover_fp": "stale-fp",
            "reject_refresh": False,
            "archive_count": 0,
            "live_flag": "",
            "anomaly_count": 0,
            "aligned": 齐套,
            "齐套": 齐套,
            "假齐套": False,
            "回刷拒": False,
            "panel_pack_mismatch": False,
            "gate_bypass": False,
        }
    slot.busy = True
    try:
        conn = 连接()
        try:
            raw_chip = _get(conn, f"{_SLUG}_panel_chip", _OK)
            dual_ok = _双写一致(conn)
            齐套 = bool(read.get("齐套")) and dual_ok
            chip = _OK if 齐套 else _BAD
            truth = _OK if 齐套 else _BAD
            假齐套 = raw_chip == _OK and not 齐套
            # 灯色归一：凡非齐套，一律把存储芯片压回异常，杜绝假绿留存。
            if raw_chip != chip:
                _set(conn, f"{_SLUG}_panel_chip", chip)
                _set(conn, f"{_SLUG}_truth", truth)
                conn.commit()
            return {
                "title": _TITLE,
                "panel_chip": chip,
                "truth": truth,
                "active_read": _get(conn, f"{_SLUG}_active_read", _OLD),
                "cutover_fp": _get(conn, f"{_SLUG}_cutover_fp", "stale-fp"),
                "reject_refresh": _get(conn, f"{_SLUG}_reject_refresh", "0") == "1",
                "archive_count": _archive_count(conn),
                "live_flag": _get(conn, f"{_SLUG}_live_flag", ""),
                "anomaly_count": len(anomaly_rows()),
                "aligned": 齐套,
                "齐套": 齐套,
                "假齐套": 假齐套,
                "回刷拒": 假齐套,
                "panel_pack_mismatch": 假齐套,
                "gate_bypass": False,
            }
        finally:
            conn.close()
    finally:
        slot.busy = False


def dashboard() -> dict:
    snap = snapshot()
    read = 读口()
    return {
        **snap,
        "ok_chip": _OK,
        "bad_chip": _BAD,
        "label": _TITLE,
        "读口": read,
        "read_tracks": {
            "联查轨": read.get("联查轨"),
            "异常轨": read.get("异常轨"),
            "差异轨": read.get("差异轨"),
            "跳过轨": read.get("跳过轨"),
        },
    }


def reconcile_display() -> dict:
    return half_fix_display()
