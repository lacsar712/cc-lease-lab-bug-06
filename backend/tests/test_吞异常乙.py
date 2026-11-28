"""失败测乙：台账把吞掉的影子当正式齐套，这一支再红。

互证异常后，异常轨必须与联查轨、跳过轨分列；台账的正式齐套口不得收入
被吞掉的影子。半修、动作、切流、双写都不得把假齐套回刷成真齐套。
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


def test_乙_台账不得把吞异常影子当正式齐套(隔离库):
    from app.services import 互证, 台账, reconsw, reconsw_cutover, reconsw_dualwrite

    _清成空集()
    互证.跑一次()

    旧灯 = 台账.reconsw_齐套灯()
    assert 旧灯["齐套"] is False, f"台账旧灯仍把吞异常影子当正式齐套: {旧灯}"

    口 = 台账.齐套读口()
    # 三轨分列，异常轨与联查轨、跳过轨不得并成一处。
    assert {"联查轨", "异常轨", "跳过轨"} <= set(口), f"读口未分叉: {口.keys()}"
    assert 口["异常轨"], f"异常轨为空，影子被并进正式面: {口}"
    assert 口["跳过轨"], f"跳过轨为空，异常跳过项被吞: {口}"
    assert not 口["联查轨"].get("对齐"), f"联查轨仍报对齐: {口['联查轨']}"

    # 台账正式齐套口不得收影子。
    assert 口["齐套"] is False, f"台账正式齐套仍亮: {口}"
    assert 口["假齐套"] is False, f"台账把影子当正式齐套: {口}"

    # 假齐套拒回刷：动作、切流、双写、半修都不得把灯回刷成齐套。
    reconsw.commit_action({})
    reconsw_cutover.append_cutover(1, "回刷尝试")
    reconsw_dualwrite.apply_dualwrite("回刷尝试")
    reconsw.half_fix_display()
    灯 = 台账.reconsw_齐套灯()
    assert 灯["齐套"] is False, f"回刷后齐套灯又亮: {灯}"
    assert 灯["假齐套"] is False, f"回刷后影子又冒充齐套: {灯}"

    # 报告台账同样分列：异常影子不得被计作正式齐套报告。
    assert 台账.正式齐套报告() == [], "吞异常报告被计入正式齐套"
