"""失败测甲：互证汇总遇到空集/查询异常后仍报齐套，这一支先红。

复现夹具键：空集互证。空集不是 0==0 的对齐，必须落异常，禁止回报齐套。
"""
from __future__ import annotations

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


def test_甲_空集互证不得假齐套(隔离库):
    from app.services import 互证, 台账

    _清成空集()
    rep = 互证.跑一次()

    # 甲的第一条：空集后不得再回报“全部对齐”。
    assert rep["是否全部对齐"] is False, f"空集仍回报对齐: {rep}"
    # 甲的第二条：返回值本身不得带假齐套。
    assert rep.get("齐套") is False, f"空集回报齐套: {rep}"
    assert "异常" in str(rep.get("结论", "")), f"空集未落异常结论: {rep}"

    # 台账灯不得再把空集吞成正式齐套。
    lamp = 台账.reconsw_齐套灯()
    assert lamp["齐套"] is False, f"台账灯仍亮齐套: {lamp}"
    assert lamp["假齐套"] is False, f"台账把异常当正式齐套: {lamp}"
