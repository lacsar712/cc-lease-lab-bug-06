"""互证汇总异常旁路切流册：异常/差异指纹写入，锁指纹拒回刷。

活面报齐套只认双写两轨；异常一律落本册并锁 reject_refresh，任何动作/半修
都不得把锁解掉、不得把异常指纹洗成齐套。
"""
from __future__ import annotations

import json

from app.db import 连接
from app.services import reconsw as core

_SLUG = "reconsw"
_TITLE = "互证汇总吞异常"
_OK = "汇总已亮"


def 记异常(指纹: str, 轨: str, 摘要: str) -> dict:
    conn = 连接()
    try:
        core._ensure(conn)
        core._set(conn, f"{_SLUG}_reject_refresh", "1")
        core._set(conn, f"{_SLUG}_cutover_fp", 指纹)
        core._set(
            conn,
            f"{_SLUG}_anomaly_{指纹}",
            json.dumps({"轨": 轨, "摘要": 摘要}, ensure_ascii=False),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "指纹": 指纹,
        "轨": 轨,
        "panel": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "reject_refresh": core.reject_refresh(),
    }


def append_cutover(ref_id: int, note: str = "") -> dict:
    """落旁路笔记，但不得回刷齐套；锁仍在时只记异常，不动活旗。"""
    conn = 连接()
    try:
        core._ensure(conn)
        core._set(conn, f"{_SLUG}_cutover_note_{ref_id}", note or _TITLE)
        core._set(conn, f"{_SLUG}_reject_refresh", "1")
        conn.commit()
    finally:
        conn.close()
    return {
        "ref_id": ref_id,
        "note": note,
        "panel": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "reject_refresh": core.reject_refresh(),
    }


def board() -> dict:
    dash = core.dashboard()
    dash["fate"] = "cutover_book"
    read = dash.get("读口") or {}
    dash["panel_pack_mismatch"] = dash.get("假齐套", False)
    dash["异常指纹"] = [r["键"].split(f"{_SLUG}_anomaly_", 1)[-1] for r in core.anomaly_rows()]
    dash["拒回刷"] = bool(read.get("齐套")) is False
    return dash
