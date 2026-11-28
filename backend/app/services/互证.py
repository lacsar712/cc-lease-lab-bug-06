"""租账互证：空集/查询异常落异常轨，真差异落差异轨，只有非空且等值才算对齐。

齐套判定采互证双写：结果同时写台账轨（互证报告）与旁路切流册（异常指纹）。
异常不得被吞成齐套，读口由台账分轨给出（联查轨 / 异常轨 / 差异轨 / 跳过轨）。
"""
from __future__ import annotations

import hashlib
import json
import threading
import time

from app.db import 连接
from app.services import 校验

轨_对齐 = "对齐"
轨_差异 = "差异"
轨_异常 = "异常"

_跑锁 = threading.Lock()


def _指纹(轨: str, 摘要: str, 明细: dict) -> str:
    原样 = json.dumps([轨, 摘要, 明细], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(原样.encode("utf-8")).hexdigest()[:12]


def 跑一次() -> dict:
    # 双路并发时串行落账：不得让后一路用“通过”覆盖前一路的异常/差异。
    with _跑锁:
        return _跑一次()


def _跑一次() -> dict:
    起 = time.monotonic()
    t = 校验.此刻()

    池数 = 租约总数 = 生效 = 待回收 = 池已占合计 = 占用按租约 = 0
    跳过: list[dict] = []
    异常 = ""
    轨 = 轨_异常

    conn = 连接()
    try:
        def 查(键: str, sql: str, 参数: tuple = ()) -> int:
            """单条查询独立兜底：失败落跳过轨并标异常，绝不吞成 0。"""
            nonlocal 异常
            try:
                return int(conn.execute(sql, 参数).fetchone()[0])
            except Exception as e:
                异常 = 异常 or f"查询异常({键})：{type(e).__name__}: {e}"
                跳过.append({"键": 键, "原因": "查询异常", "异常": str(e)})
                raise

        try:
            池数 = 查("资源池", "SELECT COUNT(*) FROM 资源池")
            租约总数 = 查("租约", "SELECT COUNT(*) FROM 租约")
            生效 = 查(
                "生效租约",
                "SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约')",
            )
            待回收 = 查("回收匣", "SELECT COUNT(*) FROM 回收匣 WHERE 状态='待回收'")
            池已占合计 = 查("池已占合计", "SELECT COALESCE(SUM(已占),0) FROM 资源池")
            占用按租约 = 查(
                "按租约计占用",
                "SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约','待生效')",
            )
        except Exception:
            pass  # 异常已记入 异常/跳过，下面按异常轨落账

        if not 异常 and (池数 == 0 or 租约总数 == 0):
            异常 = "空集互证：资源池或租约为空，无从对齐"
            if 池数 == 0:
                跳过.append({"键": "资源池", "原因": "空集"})
            if 租约总数 == 0:
                跳过.append({"键": "租约", "原因": "空集"})

        if not 异常:
            try:
                for r in conn.execute("SELECT 池键,已占 FROM 资源池 ORDER BY 池键").fetchall():
                    数 = int(
                        conn.execute(
                            "SELECT COUNT(*) FROM 租约 WHERE 池键=?", (r["池键"],)
                        ).fetchone()[0]
                    )
                    if 数 == 0:
                        跳过.append(
                            {"键": r["池键"], "原因": "空集", "已占": int(r["已占"])}
                        )
            except Exception as e:
                异常 = f"跳过轨查询异常：{type(e).__name__}: {e}"

        明细 = {
            "池数": 池数,
            "租约总数": 租约总数,
            "生效中数": 生效,
            "待回收数": 待回收,
            "池已占合计": 池已占合计,
            "按租约计占用": 占用按租约,
            "跳过": 跳过,
        }
        if 异常:
            轨 = 轨_异常
            摘要 = 异常
            结论 = f"互证异常：{异常}"
            对齐 = False
        elif 池已占合计 != 占用按租约:
            轨 = 轨_差异
            摘要 = f"池已占合计 {池已占合计} ≠ 按租约计占用 {占用按租约}"
            结论 = "租账互证发现差异"
            对齐 = False
        else:
            轨 = 轨_对齐
            摘要 = "资源池占用与租约台账一致"
            结论 = "租账互证通过"
            对齐 = True

        指纹 = _指纹(轨, 摘要, 明细)
        耗时毫秒 = int((time.monotonic() - 起) * 1000)
        conn.execute(
            """INSERT INTO 互证报告
               (时刻,结论,差异摘要,租约总数,生效中数,待回收数,池已占合计,是否对齐,轨,指纹,跳过)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                t,
                结论,
                摘要,
                租约总数,
                生效,
                待回收,
                池已占合计,
                1 if 对齐 else 0,
                轨,
                指纹,
                json.dumps(跳过, ensure_ascii=False),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    # 双写第二轨：异常/差异指纹进旁路切流册并锁拒回刷；真对齐才改读活旗。
    if 对齐:
        from app.services import reconsw_dualwrite as _dual

        _dual.标齐套(指纹)
    else:
        from app.services import reconsw_cutover as _cut

        _cut.记异常(指纹, 轨, 摘要)

    return {
        "时刻": t,
        "结论": 结论,
        "差异摘要": 摘要,
        "轨": 轨,
        "指纹": 指纹,
        "是否全部对齐": 对齐,
        "齐套": 对齐,
        "跳过": 跳过,
        "耗时毫秒": 耗时毫秒,
        "租约总数": 租约总数,
        "生效中数": 生效,
        "待回收数": 待回收,
        "池已占合计": 池已占合计,
        "按租约计占用": 占用按租约,
    }
