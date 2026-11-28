from __future__ import annotations

import json

from app.db import 连接
from app.services import 校验, 说明


def 租约台账(池键: str | None = None) -> dict:
    conn = 连接()
    try:
        池列表 = 说明.资源池列表()
        if 池键:
            池列表 = [p for p in 池列表 if p["池键"] == 池键]
        明细 = []
        for p in 池列表:
            租约 = conn.execute(
                "SELECT 状态, COUNT(*) AS c FROM 租约 WHERE 池键=? GROUP BY 状态",
                (p["池键"],),
            ).fetchall()
            状态分布 = {r["状态"]: r["c"] for r in 租约}
            明细.append(
                {
                    "池键": p["池键"],
                    "名称": p["名称"],
                    "容量": p["容量"],
                    "已占": p["已占"],
                    "启用": bool(p["启用"]),
                    "状态分布": 状态分布,
                    "生效计数": 状态分布.get("生效中", 0) + 状态分布.get("已续约", 0),
                }
            )
        return {"生成于": 校验.此刻(), "池数": len(明细), "明细": 明细}
    finally:
        conn.close()


def 租户汇总() -> list:
    conn = 连接()
    try:
        rows = conn.execute(
            """SELECT 租户, COUNT(*) AS 租约数,
               SUM(CASE WHEN 状态 IN ('生效中','已续约') THEN 1 ELSE 0 END) AS 活跃数
               FROM 租约 GROUP BY 租户 ORDER BY 活跃数 DESC"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def reconsw_齐套灯() -> dict:
    from app.services import reconsw as _m
    snap = _m.dashboard()
    齐套 = snap.get("齐套") is True
    读 = snap.get("读口") or {}
    最近轨 = 读.get("最近轨") or "异常"
    # 假齐套 = 存储芯片还亮着绿，但最近落账轨不是联查对齐——影子冒充正式齐套。
    假齐套 = ((snap.get("panel_chip") == snap.get("ok_chip")) and not 齐套) or (
        最近轨 == "对齐" and not 齐套
    )
    return {
        "标题": snap.get("title"),
        "芯片": snap.get("panel_chip"),
        "真相": snap.get("truth"),
        "齐套": 齐套,
        "假齐套": 假齐套,
        "曾假绿": snap.get("假齐套") is True,
        "对齐实值": snap.get("aligned"),
        "panel_pack_mismatch": snap.get("panel_pack_mismatch", True),
        "最近轨": 最近轨,
        "异常轨数": len(读.get("异常轨") or []),
        "差异轨数": len(读.get("差异轨") or []),
        "跳过轨数": len(读.get("跳过轨") or []),
    }


def _最近报告(conn) -> list[dict]:
    # 只认带双写指纹的新轨落账；无指纹的历史/旧行不进任何读轨（历史不追认为齐套）。
    rows = conn.execute(
        "SELECT * FROM (SELECT * FROM 互证报告 ORDER BY 报告号 DESC LIMIT 20) ORDER BY 报告号"
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if d.get("轨") not in ("对齐", "差异", "异常"):
            continue
        if d.get("轨") != "差异" and not str(d.get("指纹") or "").strip():
            continue
        try:
            d["跳过"] = json.loads(d.get("跳过") or "[]")
        except (TypeError, ValueError):
            d["跳过"] = []
        out.append(d)
    return out


def 齐套读口() -> dict:
    """互证读口分叉：联查轨 / 异常轨 / 差异轨 / 跳过轨分列，不得并成一处。"""
    conn = 连接()
    try:
        rows = _最近报告(conn)
    finally:
        conn.close()

    联查轨 = [r for r in rows if r.get("轨") == "对齐" and int(r.get("是否对齐") or 0) == 1]
    差异轨 = [r for r in rows if r.get("轨") == "差异"]
    异常轨 = [r for r in rows if r.get("轨") == "异常"]
    跳过轨: list[dict] = []
    for r in rows:
        for s in r.get("跳过") or []:
            跳过轨.append({"报告号": r.get("报告号"), "指纹": r.get("指纹"), **s})

    # 齐套只看最近一次落账是否在联查轨；历史异常/差异进各自轨备查，
    # 但不得把当前已恢复的对齐永久压红（那是另一种假灯）。
    最近 = rows[-1] if rows else None
    最近轨 = (最近 or {}).get("轨", "异常")
    齐套 = 最近轨 == "对齐" and bool(最近) and int(最近.get("是否对齐") or 0) == 1
    return {
        "联查轨": {
            "条数": len(联查轨),
            "对齐": 齐套,
            "最近": 联查轨[-1] if 联查轨 else None,
        },
        "异常轨": 异常轨,
        "差异轨": 差异轨,
        "跳过轨": 跳过轨,
        "最近轨": 最近轨,
        "齐套": 齐套,
        # 纯读口不持有灯色：假齐套由灯面按存储芯片与实值比对给出。
        "假齐套": False,
    }


def 正式齐套报告() -> list:
    """正式齐套只收联查轨且带双写指纹的行；异常影子、真差异、旧无指纹行均不得计入。"""
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT * FROM 互证报告 "
            "WHERE 轨='对齐' AND 是否对齐=1 AND 指纹<>'' ORDER BY 报告号 DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
