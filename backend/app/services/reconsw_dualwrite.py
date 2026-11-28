"""互证汇总双写两轨：真对齐指纹归档旧档并改读活旗，假齐套不许迁入。

只有互证跑出联查轨对齐结论时才调用 标齐套；异常/差异一律走切流册，本模块
的 apply_dualwrite 不得把异常镜像成齐套。
"""
from __future__ import annotations

from app.db import 连接
from app.services import reconsw as core

_SLUG = "reconsw"
_TITLE = "互证汇总吞异常"
_OK = "汇总已亮"
_CUTOVER = "cutover_book"
_LIVE = "live_flag"


def 标齐套(指纹: str) -> dict:
    """真对齐：双写两轨同亮，旧档迁入只读归档，活面改读活旗。"""
    conn = 连接()
    try:
        core._ensure(conn)
        core._set(conn, f"{_SLUG}_archive_{指纹}", _OK)
        core._set(conn, f"{_SLUG}_dual_chip", _OK)
        core._set(conn, f"{_SLUG}_dual_truth", _OK)
        core._set(conn, f"{_SLUG}_active_read", _LIVE)
        core._set(conn, f"{_SLUG}_live_flag", 指纹)
        core._set(conn, f"{_SLUG}_cutover_fp", 指纹)
        core._set(conn, f"{_SLUG}_reject_refresh", "0")
        conn.commit()
    finally:
        conn.close()
    return {
        "双写芯片": _OK,
        "活旗": 指纹,
        "active_read": _LIVE,
        "archive_count": len(core.archive_rows()),
    }


def apply_dualwrite(note: str = "") -> dict:
    """动作入口：锁未解时只记笔记，绝不回刷齐套。"""
    读 = core.读口()
    if not 读.get("齐套"):
        conn = 连接()
        try:
            core._ensure(conn)
            core._set(conn, f"{_SLUG}_dual_note", note or _TITLE)
            core._set(conn, f"{_SLUG}_reject_refresh", "1")
            conn.commit()
        finally:
            conn.close()
        return {
            "dual_chip": core.panel_chip(),
            "truth": core.truth_flag(),
            "active_read": core.active_read_ref(),
            "archive_count": len(core.archive_rows()),
            "live_flag": core.live_flag(),
            "拒回刷": True,
        }
    # 真齐套：动作不得反手把轨拨回旧档，只补一次双写核对。
    return {
        "dual_chip": _OK,
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "archive_count": len(core.archive_rows()),
        "live_flag": core.live_flag(),
        "拒回刷": False,
    }


def dual_board() -> dict:
    dash = core.dashboard()
    return {
        "dual_chip": dash.get("panel_chip"),
        "truth": dash.get("truth"),
        "active_read": core.active_read_ref(),
        "archive": core.archive_rows(),
        "live_flag": core.live_flag(),
        "dash": dash,
        "fate": "dualwrite",
        "panel_pack_mismatch": dash.get("假齐套", False),
        "title": f"{_TITLE}双写面",
    }
