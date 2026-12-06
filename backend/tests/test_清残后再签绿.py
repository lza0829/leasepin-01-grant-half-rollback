"""验收袋 01 续：test_清残后再签绿.py

bag_cut_ok 清残闭环的「再签」半边，以及服务层签发入口的闭/开：
  * 残态未清时，service.签发租牒() 必须红，错码钉死「发址砍半未回滚」；
  * 本票清残成功、核后可签为真后，再签必须绿，且一牒一答账平、
    址核位核对位=通过；旧残牒保留为「砍」行可回翻，新牒为「活」。
"""

from __future__ import annotations


def test_残态未清时服务层强签红(闸_env):
    env = 闸_env
    env.开袋("bag_cut_ok")

    rs = env.service.签发租牒()
    assert rs["ok"] is False
    assert rs["错码"] == "发址砍半未回滚"          # 任务书钉死的核心错码
    assert rs["码前缀"] == "砍半"                  # 本闸料名前缀
    assert "砍半证" in rs["原因"] or "残" in rs["原因"]

    # 闭闸拒绝不得产生任何签发写入
    rep = env.gate.醒后核残()
    assert rep["牒活"] == 1
    assert rep["笺态"] == {"待": 1, "答": 0}
    con = env.gate.连接()
    try:
        assert con.execute(
            "SELECT COUNT(*) c FROM 租牒本 WHERE 态='活'").fetchone()["c"] == 1
        assert con.execute(
            "SELECT COUNT(*) c FROM 发现笺 WHERE 态='答'").fetchone()["c"] == 0
    finally:
        con.close()


def test_清残后再签必须绿且账平核位通过(闸_env):
    env = 闸_env
    gate = env.gate
    env.开袋("bag_cut_ok")

    # 先红一次，证明灯由后端闸态驱动而非前端乐观
    assert env.service.签发租牒()["ok"] is False

    clean = gate.清残回滚(证号="砍半证-0001")
    assert clean["ok"] is True and clean["牒活"] == 0
    assert clean["核后可签"] is True

    # 清残后再签必须绿
    rs = env.service.签发租牒()
    assert rs.get("ok") is True, rs
    assert rs["闸"] == "grant_half_gate"
    assert rs["牒号"] and rs["地址"].startswith("10.8.0.")
    assert rs["行"]["态"] == "活"
    新笺 = rs["行"]["主机指纹"]  # 与 01 袋待答笺同主机（机甲）

    # 水位账平：租牒本活 1、发现笺答 1
    览 = env.service.址况览()
    assert 览["牒活"] == 1
    assert 览["笺答"] == 1
    assert 览["砍半证"] == 1 and 览["砍半立证"] == 0  # 旧证已清，不再立

    核 = env.service.址核位()
    assert 核["核对位"] == "通过"
    assert 核["段号"] == "段甲"
    assert 核["砍半证有无"] is True                # 砍半证留痕仍可翻
    assert 核["砍半证"]["最新"]["证态"] == "清"
    assert 核["牒活"] == 1
    assert 核["笺态"] == {"待": 0, "答": 1}
    # 唯一待答笺已被本次再签消费：残态仍净、核对位通过；此时要续签须先再塞笺
    assert 核["残净"] is True
    assert 核["可签"] is False
    assert 核["权威轴"] == "租牒本活行清残当家"

    # 租牒本主改视角：旧残牒「砍」、新签牒「活」两行俱在，历史可翻
    con = gate.连接()
    try:
        态计数 = {r["态"]: r["c"] for r in con.execute(
            "SELECT 态, COUNT(*) c FROM 租牒本 GROUP BY 态")}
        旧牒 = con.execute(
            "SELECT 态 FROM 租牒本 WHERE 牒号='牒-0002'").fetchone()["态"]
        答笺 = con.execute(
            "SELECT 笺号,态 FROM 发现笺 WHERE 主机指纹=?", ("机甲",)).fetchone()
    finally:
        con.close()
    assert 态计数 == {"砍": 1, "活": 1}
    assert 旧牒 == "砍"
    assert 答笺["态"] == "答" and 答笺["笺号"] == "笺-0001"
    assert 新笺 == "机甲"

    # 砍半世代册导出：世代与笺号同屏
    册 = gate.导出砍半世代()
    assert 册["最新砍半世代"] == 1
    row = 册["世代册"][0]
    assert (row["砍半世代"], row["笺号"], row["证号"], row["段号"]) == (
        1, "笺-0001", "砍半证-0001", "段甲")
    assert row["证态"] == "清" and row["票据验真"] is True
