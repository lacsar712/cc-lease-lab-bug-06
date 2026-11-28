"""互证汇总吞异常读轨审计：三轨分列结果与双写/切流命运并检。"""
from __future__ import annotations

from app.services import 台账
from app.services import reconsw as core
from app.services import reconsw_cutover as cutover
from app.services import reconsw_dualwrite as dual


def audit_summary() -> dict:
    return {
        "title": "互证汇总吞异常审计",
        "core": core.dashboard(),
        "cutover": cutover.board(),
        "dualwrite": dual.dual_board(),
        "half": core.half_fix_display(),
        "读口": 台账.齐套读口(),
        "齐套灯": 台账.reconsw_齐套灯(),
    }
