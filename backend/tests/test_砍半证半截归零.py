"""验收袋 02：test_砍半证半截归零.py

点验 fixtures/bag_cut_torn：旧路径半写留下活牒残（牒-0002@10.8.0.10，
主机机甲），但砍半证只写了半截（票据值「砍半半截指纹」非 64 位 sha256、
证态='半'）。半截证不得当有效证抬段：
  * 核残识别「半截证残」，证书验真为假并给出半截原因；
  * 半截态下强签仍红（发址砍半未回滚）；
  * 收半截证归零：残牒置「砍」、牒活=0、半截证收废留痕、砍半世代归零；
  * 废证仍可同屏翻到（世代1 + 笺-0001）；归零后再签必须绿、账平。
"""

from __future__ import annotations


def test_半截袋核残识别且验假(闸_env):
    env = 闸_env
    env.开袋("bag_cut_torn")
    gate = env.gate

    rep = gate.醒后核残()
    assert rep["牒活"] == 1
    assert rep["砍半证数"] == 1
    assert rep["半截证数"] == 1
    assert rep["可签"] is False
    assert any(r["类"] == "半截证残" for r in rep["残"])
    assert any("半截砍半证在案" in x for x in rep["原因"])

    h = rep["证册"][0]
    assert h["证号"] == "砍半证-0001"
    assert (h["砍半世代"], h["笺号"], h["段号"]) == (1, "笺-0001", "段甲")
    assert h["证态"] == "半"
    assert h["票据指纹"] == "砍半半截指纹"

    ok, why = gate.证书验真(h)
    assert ok is False
    assert "半截" in why

    # 半截证覆盖的残牒身份
    残 = [r for r in rep["残"] if r["牒号"] == "牒-0002"][0]
    assert 残["类"] == "半截证残" and 残["证号"] == "砍半证-0001"


def test_半截态强签红且零写入(闸_env):
    env = 闸_env
    env.开袋("bag_cut_torn")

    rs = env.service.签发租牒()
    assert rs["ok"] is False
    assert rs["错码"] == "发址砍半未回滚"
    assert rs["码前缀"] == "砍半"

    rep = env.gate.醒后核残()
    assert rep["牒活"] == 1 and rep["笺态"] == {"待": 1, "答": 0}


def test_收半截归零后残空证废世代归零再签绿(闸_env):
    env = 闸_env
    env.开袋("bag_cut_torn")
    gate = env.gate

    归 = gate.收半截证归零()
    assert 归["ok"] is True
    assert 归["动作"] == "收半截归零"
    assert 归["半截证"] == ["砍半证-0001"]
    assert 归["收证数"] == 1
    assert 归["清牒数"] == 1
    assert 归["牒活"] == 0
    assert 归["世代归零"] is True
    assert str(归["砍半世代"]) == "0"
    assert 归["核后残净"] is True and 归["核后可签"] is True

    # 半截证收废留痕，仍可回翻，世代与笺号同屏不丢
    c = gate.取砍半证("砍半证-0001")
    assert c["证态"] == gate.证态_废
    assert "半截证已收归零" in (c["备注文"] or "")
    flip = gate.翻砍半证("砍半证-0001")
    assert flip["当前"]["证号"] == "砍半证-0001"
    assert flip["当前"]["砍半世代"] == 1
    assert flip["当前"]["笺号"] == "笺-0001"

    con = gate.连接()
    try:
        assert con.execute(
            "SELECT 态 FROM 租牒本 WHERE 牒号='牒-0002'").fetchone()["态"] == "砍"
        assert con.execute(
            "SELECT 值 FROM 元 WHERE 键='砍半世代'").fetchone()["值"] == "0"
        assert con.execute(
            "SELECT COUNT(*) c FROM 租牒本 WHERE 态='活'").fetchone()["c"] == 0
    finally:
        con.close()

    # 归零之后再签必须绿（新号段继续，不与废证/残牒撞号）
    rs = env.service.签发租牒()
    assert rs.get("ok") is True, rs
    assert rs["牒号"] == "牒-0004"          # 笺-0001(序1) / 残牒牒-0002(序2) / 残谱谱-0003(序3)
    # 造袋埋残时已消费 下一址=10（残牒占 10.8.0.10），再签分到 10.8.0.11
    assert rs["地址"] == "10.8.0.11"

    rep = gate.醒后核残()
    assert rep["牒活"] == 1
    assert rep["笺态"] == {"待": 0, "答": 1}
    assert rep["半截证数"] == 0             # 废证不再算半截在案
    核 = env.service.址核位()
    assert 核["核对位"] == "通过"
