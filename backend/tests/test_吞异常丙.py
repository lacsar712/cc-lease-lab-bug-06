"""争用失败测丙：两路同时跑互证，吞异常与真差异互盖，静默成功。

并发跑互证时，后跑的一路不得用“通过”覆盖先跑一路的“异常/差异”结论；
异常轨与真差异必须分挂两侧，并发的两路要能各自留下可辨认的结论。
"""
from __future__ import annotations

import threading

import pytest

from app.db import 连接


@pytest.fixture()
def 隔离库(tmp_path, monkeypatch):
    from app import db as dbmod, seed

    monkeypatch.setattr(dbmod, "数据目录", tmp_path)
    monkeypatch.setattr(dbmod, "库路径", tmp_path / "租约台.db")
    seed.初始化库()
    return tmp_path


def _清成空集() -> None:
    conn = 连接()
    try:
        for 表 in ("心跳", "回收匣", "租约", "资源池", "互证报告", "操作留痕"):
            conn.execute(f"DELETE FROM {表}")
        conn.execute("DELETE FROM 租约元")
        conn.commit()
    finally:
        conn.close()


def _造真差异() -> None:
    """池已占 5，但只剩 1 条未回收租约：这是真差异，不是异常。"""
    conn = 连接()
    try:
        conn.execute(
            """INSERT INTO 资源池(池键,名称,容量,已占,启用,说明,更新时)
               VALUES ('pool-compute','计算槽池',64,5,1,'','2026-01-01T00:00:00Z')
               ON CONFLICT(池键) DO UPDATE SET 已占=5"""
        )
        conn.execute("DELETE FROM 回收匣")
        conn.execute("DELETE FROM 心跳")
        conn.execute("DELETE FROM 租约")
        conn.execute(
            """INSERT INTO 租约(租约号,池键,租户,状态,申领时,生效时,到期时刻,续约次数,更新时)
               VALUES ('ls-only-01','pool-compute','team-x','生效中',
                       '2026-01-01T00:00:00Z','2026-01-01T00:00:00Z',
                       '2026-12-31T00:00:00Z',0,'2026-01-01T00:00:00Z')"""
        )
        conn.commit()
    finally:
        conn.close()


def test_丙_双跑互证不得互盖结论(隔离库):
    from app.services import 互证, 台账

    _清成空集()
    异常结论 = 互证.跑一次()
    assert 异常结论["是否全部对齐"] is False, f"空集未落异常: {异常结论}"

    _造真差异()
    差异结论 = 互证.跑一次()
    assert 差异结论["是否全部对齐"] is False, f"真差异被吞: {差异结论}"

    口 = 台账.齐套读口()
    # 异常轨与真差异轨分挂两侧，不得并成一处。
    assert 口["异常轨"], f"空集异常轨被真差异互盖: {口}"
    assert 口["差异轨"], f"真差异轨为空或被吞: {口}"
    异常指纹们 = {r.get("指纹") for r in 口["异常轨"]}
    差异指纹们 = {r.get("指纹") for r in 口["差异轨"]}
    assert 异常指纹们 and 差异指纹们
    assert not (异常指纹们 & 差异指纹们), f"异常与真差异同名互盖: {异常指纹们 & 差异指纹们}"

    # 并发的两路互证：结论必须可辨认，禁止静默成功。
    起跑 = threading.Barrier(4)
    结果: list[dict] = []
    锁 = threading.Lock()

    def 一路():
        起跑.wait()
        rep = 互证.跑一次()
        with 锁:
            结果.append(rep)

    线们 = [threading.Thread(target=一路) for _ in range(4)]
    for t in 线们:
        t.start()
    for t in 线们:
        t.join()

    assert len(结果) == 4
    assert all(r["是否全部对齐"] is False for r in 结果), f"并发中有路静默成功: {结果}"
    assert all(r.get("齐套") is False for r in 结果), f"并发中有路回报齐套: {结果}"
