from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app.db import connect, rows
from app.modules.发址砍半回滚 import grant_half_gate as gate


def _next(con, prefix: str) -> str:
    n = int(con.execute("SELECT 值 FROM 元 WHERE 键='序号'").fetchone()["值"]) + 1
    con.execute("UPDATE 元 SET 值=? WHERE 键='序号'", (str(n),))
    return f"{prefix}-{n:04d}"


def _next_ip(con) -> str:
    n = int(con.execute("SELECT 值 FROM 元 WHERE 键='下一址'").fetchone()["值"])
    con.execute("UPDATE 元 SET 值=? WHERE 键='下一址'", (str(n + 1),))
    return f"10.8.0.{n}"


def _表计数(con: sqlite3.Connection, 表: str, where: str = "", args=()) -> int:
    try:
        return con.execute(f"SELECT COUNT(*) c FROM {表} {where}", args).fetchone()["c"]
    except sqlite3.OperationalError:
        return 0


def 址况览() -> dict:
    con = connect()
    g = {
        "段开": con.execute("SELECT COUNT(*) c FROM 网段匣 WHERE 态='开'").fetchone()["c"],
        "笺答": con.execute("SELECT COUNT(*) c FROM 发现笺 WHERE 态='答'").fetchone()["c"],
        "牒活": con.execute("SELECT COUNT(*) c FROM 租牒本 WHERE 态='活'").fetchone()["c"],
        "续成": con.execute("SELECT COUNT(*) c FROM 续命轨 WHERE 结果文='续成'").fetchone()["c"],
        "阱收": con.execute("SELECT COUNT(*) c FROM 争址阱 WHERE 态='收'").fetchone()["c"],
        "机在": con.execute("SELECT COUNT(*) c FROM 主机谱 WHERE 在线='是'").fetchone()["c"],
        "砍半脏": con.execute("SELECT 值 FROM 元 WHERE 键='砍半脏'").fetchone()["值"] == "1",
        "砍半证": _表计数(con, "砍半证"),
        "砍半立证": _表计数(con, "砍半证", "WHERE 证态='立'"),
        "半截证": _表计数(con, "砍半证", "WHERE 证态='半'"),
    }
    con.close()
    return g


def 列表(名: str) -> list[dict]:
    table = {
        "网段匣": "网段匣",
        "发现笺": "发现笺",
        "租牒本": "租牒本",
        "续命轨": "续命轨",
        "争址阱": "争址阱",
        "主机谱": "主机谱",
        "砍半证": "砍半证",
    }.get(名)
    if not table:
        return []
    con = connect()
    out = rows(con, f"SELECT * FROM {table} ORDER BY 1")
    con.close()
    return out


def 址核位() -> dict:
    """址核位吐字契约：段号、砍半证有无、牒活、笺态（外加旧水位字段）。"""
    g = 址况览()
    核 = gate.醒后核残()
    有砍半未净 = g["砍半脏"] or (not 核["残净"])
    齐 = (not 有砍半未净) and g["段开"] > 0 and g["牒活"] > 0 and g["机在"] > 0
    return {
        "核对位": "通过" if 齐 else "未齐",
        "段号": 核["段号"],
        "段号列表": 核["段号列表"],
        "段开": g["段开"],
        "砍半证有无": 核["砍半证有无"],
        "砍半证数": 核["砍半证数"],
        "砍半证未清": 核["未清证数"],
        "半截证数": 核["半截证数"],
        "最新砍半证": 核["最新"],
        "砍半证": {
            "有": 核["砍半证有无"],
            "数": 核["砍半证数"],
            "未清": 核["未清证数"],
            "半截": 核["半截证数"],
            "最新": 核["最新"],
        },
        "牒活": g["牒活"],
        "笺态": 核["笺态"],
        "笺态文": f"待{核['笺态']['待']}/答{核['笺态']['答']}",
        "待答笺号": 核["待答笺号"],
        "机在": g["机在"],
        "砍半脏": g["砍半脏"],
        "可签": 核["可签"],
        "残净": 核["残净"],
        "权威轴": 核["权威轴"],
        "核残原因": 核["原因"],
        "残": 核["残"],
    }


def 址面卸净() -> dict:
    con = connect()
    for t in ("网段匣", "发现笺", "租牒本", "续命轨", "争址阱", "主机谱"):
        con.execute(f"DELETE FROM {t}")
    con.execute("DROP TABLE IF EXISTS 砍半证")
    con.execute("UPDATE 元 SET 值='0' WHERE 键='砍半脏'")
    con.execute("UPDATE 元 SET 值='0' WHERE 键='序号'")
    con.execute("UPDATE 元 SET 值='10' WHERE 键='下一址'")
    for k in ("砍半世代", "砍半证序"):
        con.execute(
            "INSERT INTO 元(键,值) VALUES(?,'0') ON CONFLICT(键) DO UPDATE SET 值='0'", (k,))
    con.commit()
    con.close()
    return {"ok": True, "牒活": 0, "机在": 0}


def 开匣划段(段号: str = "段甲") -> dict:
    con = connect()
    packs = json.loads(con.execute("SELECT 值 FROM 元 WHERE 键='预置段'").fetchone()["值"])
    by = {p["段号"]: p for p in packs}
    if 段号 not in by:
        con.close()
        return {"ok": False, "错码": "无此段"}
    if con.execute("SELECT 1 FROM 网段匣 WHERE 段号=?", (段号,)).fetchone():
        con.close()
        return {"ok": False, "错码": "段已开"}
    p = by[段号]
    con.execute(
        "INSERT INTO 网段匣(段号,起始址,结束址,掩码文,态) VALUES(?,?,?,?,?)",
        (p["段号"], p["起始址"], p["结束址"], p["掩码文"], "开"),
    )
    con.commit()
    行 = rows(con, "SELECT * FROM 网段匣 WHERE 段号=?", (段号,))
    con.close()
    return {"ok": True, "段号": 段号, "行": 行}


def 塞入发现笺(主机指纹: str = "机甲") -> dict:
    con = connect()
    if not con.execute("SELECT 1 FROM 网段匣 WHERE 态='开'").fetchone():
        con.close()
        return {"ok": False, "错码": "无开段"}
    笺号 = _next(con, "笺")
    con.execute(
        "INSERT INTO 发现笺(笺号,主机指纹,请求类,态) VALUES(?,?,?,?)",
        (笺号, 主机指纹, "发现", "待"),
    )
    con.commit()
    行 = rows(con, "SELECT * FROM 发现笺 WHERE 笺号=?", (笺号,))
    con.close()
    return {"ok": True, "笺号": 笺号, "行": 行}


def 签发租牒() -> dict:
    # 发址砍半回滚闸：核残闭闸 + 并发失败闭 + 单事务签发（见 grant_half_gate）
    return gate.闸内签发()


def 延牒加代() -> dict:
    con = connect()
    lease = con.execute("SELECT * FROM 租牒本 WHERE 态='活' ORDER BY 牒号 DESC LIMIT 1").fetchone()
    if not lease:
        con.close()
        return {"ok": False, "错码": "无活牒"}
    gen = int(lease["租约世代"]) + 1
    con.execute("UPDATE 租牒本 SET 租约世代=? WHERE 牒号=?", (gen, lease["牒号"]))
    轨号 = _next(con, "轨")
    con.execute(
        "INSERT INTO 续命轨(轨号,牒号,动作,结果文) VALUES(?,?,?,?)",
        (轨号, lease["牒号"], "续", "续成"),
    )
    con.commit()
    con.close()
    return {"ok": True, "轨号": 轨号, "牒号": lease["牒号"], "租约世代": gen}


def 收牒还址() -> dict:
    con = connect()
    lease = con.execute("SELECT * FROM 租牒本 WHERE 态='活' ORDER BY 牒号 DESC LIMIT 1").fetchone()
    if not lease:
        con.close()
        return {"ok": False, "错码": "无活牒"}
    con.execute("UPDATE 租牒本 SET 态='释' WHERE 牒号=?", (lease["牒号"],))
    con.execute("UPDATE 主机谱 SET 在线='否' WHERE 主机指纹=?", (lease["主机指纹"],))
    轨号 = _next(con, "轨")
    con.execute(
        "INSERT INTO 续命轨(轨号,牒号,动作,结果文) VALUES(?,?,?,?)",
        (轨号, lease["牒号"], "释", "释成"),
    )
    con.commit()
    con.close()
    return {"ok": True, "轨号": 轨号, "牒号": lease["牒号"]}


def 记入争址阱() -> dict:
    con = connect()
    lease = con.execute("SELECT * FROM 租牒本 WHERE 态='活' ORDER BY 牒号 DESC LIMIT 1").fetchone()
    if not lease:
        con.close()
        return {"ok": False, "错码": "无活牒"}
    阱号 = _next(con, "阱")
    con.execute(
        "INSERT INTO 争址阱(阱号,地址,指纹甲,指纹乙,态) VALUES(?,?,?,?,?)",
        (阱号, lease["地址"], lease["主机指纹"], "机乙", "开"),
    )
    con.commit()
    con.close()
    return {"ok": True, "阱号": 阱号}


def 合阱收址() -> dict:
    con = connect()
    w = con.execute("SELECT * FROM 争址阱 WHERE 态='开' ORDER BY 阱号 LIMIT 1").fetchone()
    if not w:
        con.close()
        return {"ok": False, "错码": "无开阱"}
    con.execute("UPDATE 争址阱 SET 态='收' WHERE 阱号=?", (w["阱号"],))
    con.execute("UPDATE 租牒本 SET 态='夺' WHERE 地址=? AND 态='活'", (w["地址"],))
    con.commit()
    con.close()
    return {"ok": True, "阱号": w["阱号"]}


def 发址砍半票() -> dict:
    con = connect()
    con.execute("UPDATE 元 SET 值='1' WHERE 键='砍半脏'")
    con.commit()
    con.close()
    return {"ok": True, "砍半脏": True}


# ---------------------------------------------------------------- 砍半闸 API 面

def 砍半闸态() -> dict:
    return gate.闸态()


def 砍半证列表() -> list[dict]:
    return gate.列砍半证()


def 砍半证详情(证号: str) -> dict:
    c = gate.取砍半证(证号)
    if c is None:
        return {"ok": False, "错码": f"{gate.码前缀}证无", "证号": 证号}
    return {"ok": True, "证": c}


def 砍半证翻页(证号: str | None = None, 方向: str = "下") -> dict:
    try:
        return gate.翻砍半证(证号, 方向)
    except gate.砍半闸错 as e:
        return gate.闸错字典(e)


def 砍半核残() -> dict:
    return gate.醒后核残()


def 砍半清残(body: dict | None = None) -> dict:
    b = body or {}
    try:
        return gate.清残回滚(
            证号=b.get("证号") or None,
            段号=b.get("段号") or None,
            笺号=b.get("笺号") or None,
            票据指纹=b.get("票据指纹") or None,
            邻证号=b.get("邻证号") or None,
        )
    except gate.砍半闸错 as e:
        return gate.闸错字典(e)


def 砍半收半截() -> dict:
    try:
        return gate.收半截证归零()
    except gate.砍半闸错 as e:
        return gate.闸错字典(e)


def 砍半邻对照(body: dict | None = None) -> dict:
    b = body or {}
    try:
        return gate.邻指纹对照(
            b.get("本段证号", ""),
            邻证号=b.get("邻证号") or None,
            邻段号=b.get("邻段号") or None,
            邻主机指纹=b.get("邻主机指纹") or None,
            邻票据=b.get("邻票据") or None,
        )
    except gate.砍半闸错 as e:
        return gate.闸错字典(e)


def 导出砍半世代() -> dict:
    return gate.导出砍半世代()


def 砍半装袋(袋名: str) -> dict:
    try:
        r = gate.装载袋(袋名)
    except FileNotFoundError as e:
        return {"ok": False, "错码": "袋不存在", "原因": str(e)}
    except gate.砍半闸错 as e:
        return gate.闸错字典(e)
    r["核残"] = gate.醒后核残()
    return r
