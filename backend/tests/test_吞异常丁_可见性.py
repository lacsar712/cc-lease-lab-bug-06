"""复用测甲/乙/丙的隔离库，补可见性与正例回归。

- 真对齐必须真亮齐套（防把缺陷修成恒红）。
- 五页芯片不得硬编码绿色；前端不得洗白互证结论。
- 查询异常必须归因到具体查询键，不得并到空集。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.db import 连接

_STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


@pytest.fixture()
def 隔离库(tmp_path, monkeypatch):
    from app import db as dbmod, seed

    monkeypatch.setattr(dbmod, "数据目录", tmp_path)
    monkeypatch.setattr(dbmod, "库路径", tmp_path / "租约台.db")
    seed.初始化库()
    return tmp_path


def test_真对齐必须真亮齐套(隔离库):
    from app.services import 互证, 台账

    conn = 连接()
    try:
        租约数 = conn.execute(
            "SELECT COUNT(*) FROM 租约 WHERE 状态 IN ('生效中','已续约','待生效')"
        ).fetchone()[0]
        conn.execute("UPDATE 资源池 SET 已占=0")
        conn.execute("UPDATE 资源池 SET 已占=? WHERE 池键='pool-compute'", (租约数,))
        conn.commit()
    finally:
        conn.close()

    rep = 互证.跑一次()
    assert rep["是否全部对齐"] is True, f"真对齐被误判: {rep}"
    assert rep["齐套"] is True
    assert rep["轨"] == "对齐"

    灯 = 台账.reconsw_齐套灯()
    assert 灯["齐套"] is True, f"真对齐灯不亮: {灯}"
    assert 灯["假齐套"] is False


def test_查询异常归因到具体键(隔离库):
    from app.services import 互证

    conn = 连接()
    try:
        conn.execute("DROP TABLE 回收匣")
        conn.commit()
    finally:
        conn.close()

    rep = 互证.跑一次()
    assert rep["齐套"] is False
    assert rep["轨"] == "异常"
    跳过键 = {s["键"] for s in rep["跳过"]}
    assert "回收匣" in 跳过键, f"查询异常未归因到回收匣: {rep['跳过']}"
    assert "空集" in rep["结论"] or "查询异常" in rep["结论"]


def test_历史报告不得冒充正式齐套(隔离库):
    """播种里的历史报告 是否对齐=1 但无指纹，且数据实为 95≠5；不得据此亮灯。"""
    from app.services import 台账

    conn = 连接()
    try:
        历史 = conn.execute(
            "SELECT COUNT(*) FROM 互证报告 WHERE 轨='历史' OR 指纹=''"
        ).fetchone()[0]
    finally:
        conn.close()
    assert 历史 >= 1, "播种历史报告缺失，测不到该路径"

    口 = 台账.齐套读口()
    assert 口["联查轨"]["条数"] == 0, f"历史无指纹报告进了联查轨: {口['联查轨']}"
    assert 口["齐套"] is False, f"历史报告冒充齐套: {口}"
    assert 台账.reconsw_齐套灯()["齐套"] is False


def test_五页芯片不硬编码绿色():
    for name in ("回收匣.html", "租约台.html", "租账互证.html", "租账规.html", "续约心跳.html", "资源池.html"):
        body = (_STATIC / name).read_text(encoding="utf-8")
        assert 'id="reconsw-chip"' in body, f"{name} 缺芯片"
        assert ">汇总已亮<" not in body, f"{name} 芯片仍硬编码绿色"
        assert 'data-state="未知"' in body, f"{name} 芯片未接接口初始态"


def test_互证页不洗白结论():
    js = (_STATIC / "js" / "pages" / "reconcile.js").read_text(encoding="utf-8")
    assert "是否全部对齐: true" not in js, "前端仍把结论洗白成对齐"
    assert "Object.assign({是否全部对齐" not in js
    assert "是否全部对齐: true" not in js
