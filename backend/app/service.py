from __future__ import annotations

import json

from app.db import connect, rows


def _next(con, prefix: str) -> str:
    n = int(con.execute("SELECT 值 FROM 元 WHERE 键='序号'").fetchone()["值"]) + 1
    con.execute("UPDATE 元 SET 值=? WHERE 键='序号'", (str(n),))
    return f"{prefix}-{n:04d}"


def _next_ip(con) -> str:
    n = int(con.execute("SELECT 值 FROM 元 WHERE 键='下一址'").fetchone()["值"])
    con.execute("UPDATE 元 SET 值=? WHERE 键='下一址'", (str(n + 1),))
    return f"10.8.0.{n}"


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
    }.get(名)
    if not table:
        return []
    con = connect()
    out = rows(con, f"SELECT * FROM {table} ORDER BY 1")
    con.close()
    return out


def 址核位() -> dict:
    g = 址况览()
    半截 = g["砍半脏"]
    齐 = (not 半截) and g["段开"] > 0 and g["牒活"] > 0 and g["机在"] > 0
    return {
        "核对位": "通过" if 齐 else "未齐",
        "段开": g["段开"],
        "牒活": g["牒活"],
        "机在": g["机在"],
        "砍半脏": 半截,
    }


def 址面卸净() -> dict:
    con = connect()
    for t in ("网段匣", "发现笺", "租牒本", "续命轨", "争址阱", "主机谱"):
        con.execute(f"DELETE FROM {t}")
    con.execute("UPDATE 元 SET 值='0' WHERE 键='砍半脏'")
    con.execute("UPDATE 元 SET 值='0' WHERE 键='序号'")
    con.execute("UPDATE 元 SET 值='10' WHERE 键='下一址'")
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
    con = connect()
    if con.execute("SELECT 值 FROM 元 WHERE 键='砍半脏'").fetchone()["值"] == "1":
        con.close()
        return {"ok": False, "错码": "砍半脏"}
    d = con.execute("SELECT * FROM 发现笺 WHERE 态='待' ORDER BY 笺号 LIMIT 1").fetchone()
    if not d:
        con.close()
        return {"ok": False, "错码": "无待笺"}
    if not con.execute("SELECT 1 FROM 网段匣 WHERE 态='开'").fetchone():
        con.close()
        return {"ok": False, "错码": "无开段"}
    地址 = _next_ip(con)
    牒号 = _next(con, "牒")
    谱号 = _next(con, "谱")
    con.execute("UPDATE 发现笺 SET 态='答' WHERE 笺号=?", (d["笺号"],))
    con.execute(
        "INSERT INTO 租牒本(牒号,地址,主机指纹,租约世代,态) VALUES(?,?,?,?,?)",
        (牒号, 地址, d["主机指纹"], 1, "活"),
    )
    exist = con.execute("SELECT * FROM 主机谱 WHERE 主机指纹=?", (d["主机指纹"],)).fetchone()
    if exist:
        con.execute(
            "UPDATE 主机谱 SET 末址=?, 在线='是' WHERE 主机指纹=?",
            (地址, d["主机指纹"]),
        )
    else:
        con.execute(
            "INSERT INTO 主机谱(谱号,主机指纹,末址,在线) VALUES(?,?,?,?)",
            (谱号, d["主机指纹"], 地址, "是"),
        )
    con.commit()
    行 = rows(con, "SELECT * FROM 租牒本 WHERE 牒号=?", (牒号,))
    con.close()
    return {"ok": True, "牒号": 牒号, "地址": 地址, "行": 行}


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
