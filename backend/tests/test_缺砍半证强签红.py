"""验收袋 03：test_缺砍半证强签红.py

装载 01 袋 bag_cut_ok 后把砍半证整表抽掉，复刻最致命的一类错：
租牒本活行在涨、发现笺停待答、却翻不到任何砍半证
（「无证却牒活上涨整笔错」）。

钉死：
  * 醒后核残判 整笔错=True、错码=发址砍半未回滚、残类=无证残涨；
  * 服务层与 HTTP（POST /api/签发租牒）双入口强签皆红，错码精确；
  * 红闸零写入：活牒仍 1、待笺仍 1；
  * GET /api/址核位 吐齐契约四吐字：段号 / 砍半证有无 / 牒活 / 笺态；
  * GET /api/砍半闸态 是址笺眉可签灯的唯一后端依据（可签=False）。
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def _抽掉砍半证(闸_env) -> None:
    con = 闸_env.gate.连接()
    try:
        con.execute("DELETE FROM 砍半证")
        con.commit()
    finally:
        con.close()


def test_缺证核残判整笔错(闸_env):
    env = 闸_env
    env.开袋("bag_cut_ok")
    _抽掉砍半证(env)

    rep = env.gate.醒后核残()
    assert rep["砍半证有无"] is False
    assert rep["砍半证数"] == 0
    assert rep["最新"] is None
    assert rep["整笔错"] is True
    assert rep["错码"] == "发址砍半未回滚"
    assert rep["可签"] is False
    assert any(r["类"] == "无证残涨" and r["牒号"] == "牒-0002"
               for r in rep["残"])
    # 段号仍能从活牒地址 10.8.0.10 经网段匣落回段甲
    assert rep["段号"] == "段甲"
    assert rep["牒活"] == 1
    assert rep["笺态"] == {"待": 1, "答": 0}
    assert any("无证却牒活上涨" in x for x in rep["原因"])


def test_服务层缺证强签红且零写入(闸_env):
    env = 闸_env
    env.开袋("bag_cut_ok")
    _抽掉砍半证(env)

    rs = env.service.签发租牒()
    assert rs["ok"] is False
    assert rs["错码"] == "发址砍半未回滚"
    assert rs["码前缀"] == "砍半"
    assert rs["详情"]["核残"]["整笔错"] is True

    rep = env.gate.醒后核残()
    assert rep["牒活"] == 1
    assert rep["笺态"] == {"待": 1, "答": 0}
    con = env.gate.连接()
    try:
        assert con.execute(
            "SELECT COUNT(*) c FROM 租牒本 WHERE 态='活'").fetchone()["c"] == 1
        assert con.execute(
            "SELECT 态 FROM 发现笺 WHERE 笺号='笺-0001'").fetchone()["态"] == "待"
        assert con.execute(
            "SELECT COUNT(*) c FROM 租牒本").fetchone()["c"] == 1  # 无新增行
    finally:
        con.close()


def test_http强签红与址核位契约吐字(闸_env):
    env = 闸_env
    env.开袋("bag_cut_ok")
    _抽掉砍半证(env)

    with TestClient(app) as client:
        # 签发入口：HTTP 层不抛 5xx，业务红体由后端闸给出
        r = client.post("/api/签发租牒")
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is False
        assert body["错码"] == "发址砍半未回滚"
        assert body["码前缀"] == "砍半"

        # 址核位四吐字契约
        h = client.get("/api/址核位").json()
        assert h["段号"] == "段甲"
        assert h["砍半证有无"] is False
        assert h["砍半证数"] == 0
        assert h["砍半证未清"] == 0
        assert h["半截证数"] == 0
        assert h["牒活"] == 1
        assert h["笺态"] == {"待": 1, "答": 0}
        assert h["笺态文"] == "待1/答0"
        assert h["核对位"] == "未齐"
        assert h["可签"] is False
        assert h["权威轴"] == "租牒本活行清残当家"
        assert any("无证却牒活上涨" in x for x in h["核残原因"])

        # 址笺眉灯的后端依据
        g = client.get("/api/砍半闸态").json()
        assert g["可签"] is False
        assert g["错码"] == "发址砍半未回滚"
        assert g["砍半证有无"] is False

        # 证册接口为空但不炸
        lst = client.get("/api/砍半证/列表").json()
        assert lst == []

        # 红闸之后库仍只有原来那一张活牒
        览 = client.get("/api/址况览").json()
        assert 览["牒活"] == 1 and 览["笺答"] == 0 and 览["砍半证"] == 0
