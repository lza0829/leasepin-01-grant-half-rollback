"""验收袋 01：test_闪退后活牒须空.py

点验 fixtures/bag_cut_ok（袋清单「点验号=01」）。复现任务书事故：
夜班签发写库闪退，次日租牒本多出一张活牒、发现笺仍停在待答，
砍半证（立，四要件齐、票真）先落可翻。

本袋钉死：
  * 醒后核残不假定活牒：初始 牒活=1 / 笺态 待1答0 / 残类=有证残；
  * 砍半证四要件精确同屏：段甲 / 笺-0001 / 砍半世代1 / 砍半证-0001；
  * 邻指纹票（段乙/机邻/异票）对照结论=抬不起本段，拿邻票强清必须
    整拒（错码前缀「砍半」）且零写入、证仍立、残牒仍活；
  * 本票清残回滚（权威轴：租牒本活行清残当家）后，租牒本活行须空：
    残牒置「砍」、发现笺归回「待」、主机谱下线、证同事务结清为「清」。
"""

from __future__ import annotations

import pytest


def test_01袋闪退后残局水位与砍半证四要件(闸_env):
    env = 闸_env
    装袋 = env.开袋("bag_cut_ok")
    assert 装袋["袋名"] == "bag_cut_ok"
    assert 装袋["清单"]["点验号"] == "01"

    gate = env.gate
    rep = gate.醒后核残()

    # 故事残局水位：多一张活牒，笺还停在待答
    assert rep["牒活"] == 1
    assert rep["笺态"] == {"待": 1, "答": 0}
    assert rep["砍半证有无"] is True
    assert rep["砍半证数"] == 1
    assert rep["未清证数"] == 1
    assert rep["可签"] is False  # 立证未清，闸必须闭

    cert = rep["证册"][0]
    # 砍半证四要件必须与 bag.json 完全一致且同屏
    assert (cert["段号"], cert["笺号"], cert["砍半世代"], cert["证号"]) == (
        "段甲", "笺-0001", 1, "砍半证-0001")
    assert cert["票据指纹"] and len(cert["票据指纹"]) == 64
    assert cert["验真"] is True and cert["验因"] == "真"
    assert cert["残态轴"] == gate.权威轴 == "租牒本活行清残当家"

    # 残牒被有效砍半证覆盖，归类「有证残」，段号由地址落到段甲
    残 = [r for r in rep["残"] if r["牒号"] == "牒-0002"]
    assert len(残) == 1
    assert 残[0]["类"] == "有证残"
    assert 残[0]["段号"] == "段甲"
    assert 残[0]["证号"] == "砍半证-0001"

    # 同屏翻页：世代与笺号在当前证上一起可翻
    flip = gate.翻砍半证("砍半证-0001")
    assert flip["总数"] == 1 and flip["序号"] == 1
    cur = flip["当前"]
    assert cur["证号"] == "砍半证-0001"
    assert cur["砍半世代"] == 1 and cur["笺号"] == "笺-0001" and cur["段号"] == "段甲"


def test_邻指纹票抬不起本段且强清整拒零写入(闸_env):
    env = 闸_env
    env.开袋("bag_cut_ok")
    gate = env.gate

    cmp = gate.邻指纹对照("砍半证-0001")
    assert cmp["ok"] is True
    assert cmp["可抬本段"] is False
    assert cmp["同段"] is False
    assert cmp["同指纹"] is False
    assert cmp["同票据"] is False
    assert "抬不起本段" in cmp["判定"]
    邻票 = cmp["邻票"]["票据指纹"]
    assert 邻票 != gate.取砍半证("砍半证-0001")["票据指纹"]

    前 = gate.醒后核残()
    with pytest.raises(gate.砍半闸错) as exc:
        gate.清残回滚(证号="砍半证-0001", 票据指纹=邻票)
    assert  exc.value.错码.startswith(gate.码前缀)
    assert  exc.value.错码 == "砍半邻票不符"

    # 整拒后必须零写入：残牒仍活、笺仍待、证仍立
    后 = gate.醒后核残()
    assert 后["牒活"] == 前["牒活"] == 1
    assert 后["笺态"] == {"待": 1, "答": 0}
    assert 后["砍半证数"] == 1
    cert = gate.取砍半证("砍半证-0001")
    assert cert["证态"] == gate.证态_立
    assert cert["清时"] is None and cert["清牒数"] == 0

    con = gate.连接()
    try:
        assert con.execute(
            "SELECT 态 FROM 租牒本 WHERE 牒号='牒-0002'").fetchone()["态"] == "活"
        assert con.execute(
            "SELECT 态 FROM 发现笺 WHERE 笺号='笺-0001'").fetchone()["态"] == "待"
    finally:
        con.close()


def test_本票清残后闪退后活牒须空(闸_env):
    env = 闸_env
    env.开袋("bag_cut_ok")
    gate = env.gate

    out = gate.清残回滚(证号="砍半证-0001")
    assert out["ok"] is True
    assert out["动作"] == "清残回滚"
    assert out["权威轴"] == "租牒本活行清残当家"
    assert out["清牒数"] == 1
    assert out["回笺数"] == 1
    assert out["机下数"] == 1
    # 文件名契约：清残之后对外活牒必须为空
    assert out["牒活"] == 0
    assert out["笺态"] == {"待": 1, "答": 0}
    assert out["核后残净"] is True
    assert out["核后可签"] is True
    assert out["清证明细"][0]["证号"] == "砍半证-0001"
    assert out["清证明细"][0]["清牒数"] == 1

    cert = gate.取砍半证("砍半证-0001")
    assert cert["证态"] == gate.证态_清
    assert cert["清牒数"] == 1 and cert["清时"]

    con = gate.连接()
    try:
        活行数 = con.execute("SELECT COUNT(*) c FROM 租牒本 WHERE 态='活'").fetchone()["c"]
        砍行数 = con.execute("SELECT COUNT(*) c FROM 租牒本 WHERE 态='砍'").fetchone()["c"]
        牒态 = con.execute(
            "SELECT 态 FROM 租牒本 WHERE 牒号='牒-0002'").fetchone()["态"]
        笺态 = con.execute(
            "SELECT 态 FROM 发现笺 WHERE 笺号='笺-0001'").fetchone()["态"]
        机态 = con.execute(
            "SELECT 在线 FROM 主机谱 WHERE 主机指纹='机甲'").fetchone()["在线"]
        脏 = con.execute("SELECT 值 FROM 元 WHERE 键='砍半脏'").fetchone()["值"]
    finally:
        con.close()
    assert 活行数 == 0          # 砍半后对外不得留下活牒
    assert 砍行数 == 1 and 牒态 == gate.牒态_砍
    assert 笺态 == "待"          # 发现笺侧随权威轴归回待答
    assert 机态 == "否"          # 主机谱侧栏同步下线
    assert 脏 == "0"
