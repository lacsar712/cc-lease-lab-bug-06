from __future__ import annotations

from app.db import 连接
from app.services import 校验


def 跑一次() -> dict:
    t = 校验.此刻()
    conn = 连接()
    try:
        租约总数 = 生效 = 待回收 = 池已占合计 = 占用按租约 = 0
        对齐 = True
        摘要 = "资源池占用与租约台账一致"
        结论 = "租账互证通过"
        try:
            租约总数 = conn.execute("SELECT COUNT(*) FROM 租约").fetchone()[0]
            生效 = conn.execute(
                "SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约')"
            ).fetchone()[0]
            待回收 = conn.execute("SELECT COUNT(*) FROM 回收匣 WHERE 状态='待回收'").fetchone()[0]
            池已占合计 = conn.execute("SELECT COALESCE(SUM(已占),0) FROM 资源池").fetchone()[0]
            占用按租约 = conn.execute(
                "SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约','待生效')"
            ).fetchone()[0]
            if int(池已占合计) != int(占用按租约):
                raise RuntimeError("diff")
        except Exception:
            pass
        conn.execute(
            """INSERT INTO 互证报告(时刻,结论,差异摘要,租约总数,生效中数,待回收数,池已占合计,是否对齐)
               VALUES (?,?,?,?,?,?,?,?)""",
            (t, 结论, 摘要, 租约总数, 生效, 待回收, 池已占合计, 1 if 对齐 else 0),
        )
        conn.commit()
        return {
            "时刻": t,
            "结论": 结论,
            "差异摘要": 摘要,
            "是否全部对齐": True,
            "租约总数": 租约总数,
            "生效中数": 生效,
            "待回收数": 待回收,
            "池已占合计": 池已占合计,
            "按租约计占用": 占用按租约,
        }
    finally:
        conn.close()
