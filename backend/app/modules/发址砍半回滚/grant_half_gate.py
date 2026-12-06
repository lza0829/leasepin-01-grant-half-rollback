"""grant_half_gate —— 发址砍半回滚闸（leasepin 01 · grant-half-rollback）

夜班签发写库闪退，次日租牒本多出一张活牒、发现笺却停在待答。本模块把
「发址砍半」钉成可证、可清、可翻、可再签的闭环：

* 砍半证（砍半证表）四要件同屏可翻：段号 / 笺号 / 砍半世代 / 证号，
  另绑票据指纹（sha256，含权威轴），邻段/邻机指纹票对不上本段；
* 权威轴自选并钉死：**租牒本活行清残当家**（``权威轴``）。清残以租牒本
  活行为准，把残牒置 ``砍`` 作废，再把关联发现笺归回 ``待``、主机谱下线，
  砍半证同事务结清 —— 清残写入与砍半证状态同成败；
* 醒后核残绝不假定活牒：活牒若无答笺背书，又无有效砍半证覆盖，即
  「无证却牒活上涨」整笔错，核心错码 ``发址砍半未回滚``（本闸料名前缀 ``砍半``）；
* 签发经非阻塞进程闸 + 跨进程 flock + ``BEGIN IMMEDIATE``：同窗真并发
  失败闭，双线程中途对撞的输家整拒、零写入；
* 半截证（字段残缺/票据半截/证态半）不得当有效证用，``收半截证归零``
   fail-safe 把残牒清零、半截证收废、砍半世代归零；
* 清残之后再签必须绿；砍半世代册可导出，世代与笺号始终同屏。

仅依赖 Python 标准库，脚本可直接用系统 python3 运行。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------- 命名契约

模块名 = "grant_half_gate"
错码_未回滚 = "发址砍半未回滚"   # 任务书钉死的核心错码
码前缀 = "砍半"                  # 本闸号段/料名前缀
权威轴 = "租牒本活行清残当家"     # 自选权威轴（拍错会让牒活/待答水位拧花）

袋_OK = "bag_cut_ok"          # 有效砍半证 + 有证残（01 袋，可回翻）
袋_TORN = "bag_cut_torn"      # 半截砍半证 + 残牒（半截注入袋）

证态_立 = "立"   # 有效砍半证在案，残态待清
证态_清 = "清"   # 残已清、证已结
证态_废 = "废"   # 半截/伪证已收废留痕
证态_半 = "半"   # 证写中断的半截态

牒态_砍 = "砍"   # 被砍半回滚作废的租牒（不再计入 牒活）

# 进程内签发/清残互斥；签发用非阻塞准入，对撞即整拒
_进程闸锁 = threading.Lock()


class 砍半闸错(Exception):
    """本闸业务拒绝。``错码`` 为返回给验收方的中文错码。"""

    def __init__(self, 错码: str = 错码_未回滚, *, 原因: str = "",
                 详情: dict[str, Any] | None = None, http: int = 409):
        super().__init__(f"{错码}：{原因}")
        self.错码 = 错码
        self.原因 = 原因
        self.详情 = 详情 or {}
        self.http = http


def 闸错字典(e: 砍半闸错) -> dict[str, Any]:
    d: dict[str, Any] = {"ok": False, "错码": e.错码, "码前缀": 码前缀, "原因": e.原因}
    if e.详情:
        d["详情"] = e.详情
    return d


# ---------------------------------------------------------------- 路径/库

def 数据目录() -> Path:
    return Path(os.environ.get("数据目录", "data-smoke"))


def 库路径() -> Path:
    return 数据目录() / "leasepin.db"


def 夹具根() -> Path:
    """夹具根目录：优先 夹具目录/预置目录 环境，其次仓库 /workspace/fixtures。"""
    for key in ("夹具目录", "预置目录"):
        v = os.environ.get(key)
        if v:
            return Path(v)
    # 本文件：<repo>/backend/app/modules/发址砍半回滚/grant_half_gate.py
    return Path(__file__).resolve().parents[4] / "fixtures"


def 连接() -> sqlite3.Connection:
    数据目录().mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(库路径()), timeout=0.6)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=600")
    return con


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# 底座六表（与 app/main.py DDL 保持同构；本模块自带来源，脚本脱离 FastAPI 也能跑）
DDL_BASE = """
CREATE TABLE IF NOT EXISTS 元(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS 网段匣(
  段号 TEXT PRIMARY KEY, 起始址 TEXT, 结束址 TEXT, 掩码文 TEXT, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 发现笺(
  笺号 TEXT PRIMARY KEY, 主机指纹 TEXT, 请求类 TEXT, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 租牒本(
  牒号 TEXT PRIMARY KEY, 地址 TEXT, 主机指纹 TEXT, 租约世代 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 续命轨(
  轨号 TEXT PRIMARY KEY, 牒号 TEXT, 动作 TEXT, 结果文 TEXT
);
CREATE TABLE IF NOT EXISTS 争址阱(
  阱号 TEXT PRIMARY KEY, 地址 TEXT, 指纹甲 TEXT, 指纹乙 TEXT, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 主机谱(
  谱号 TEXT PRIMARY KEY, 主机指纹 TEXT, 末址 TEXT, 在线 TEXT
);
"""

DDL_砍半证 = """
CREATE TABLE IF NOT EXISTS 砍半证(
  证号 TEXT PRIMARY KEY,
  砍半世代 INTEGER NOT NULL,
  段号 TEXT NOT NULL,
  笺号 TEXT NOT NULL,
  主机指纹 TEXT,
  地址 TEXT,
  牒号 TEXT,
  残活数 INTEGER NOT NULL DEFAULT 0,
  票据指纹 TEXT NOT NULL,
  证态 TEXT NOT NULL DEFAULT '立',
  袋名 TEXT,
  残态轴 TEXT NOT NULL DEFAULT '租牒本活行清残当家',
  备注文 TEXT,
  建时 TEXT NOT NULL,
  清时 TEXT,
  清牒数 INTEGER NOT NULL DEFAULT 0
);
"""

_默认预置段 = [
    {"段号": "段甲", "起始址": "10.8.0.10", "结束址": "10.8.0.40", "掩码文": "24"},
    {"段号": "段乙", "起始址": "10.8.1.10", "结束址": "10.8.1.20", "掩码文": "24"},
]


def 确保库表(con: sqlite3.Connection) -> None:
    """确保底座表 + 砍半证表 + 闸元键齐全（幂等）。"""
    con.executescript(DDL_BASE)
    con.execute(DDL_砍半证)
    for k, v in (("序号", "0"), ("下一址", "10"), ("砍半脏", "0"),
                 ("砍半世代", "0"), ("砍半证序", "0")):
        con.execute(
            "INSERT INTO 元(键,值) VALUES(?,?) ON CONFLICT(键) DO NOTHING", (k, v))
    if not con.execute("SELECT 1 FROM 元 WHERE 键='预置段'").fetchone():
        pref = 夹具根() / "预置段.json"
        raw = pref.read_text(encoding="utf-8") if pref.exists() else json.dumps(
            _默认预置段, ensure_ascii=False)
        con.execute("INSERT INTO 元(键,值) VALUES('预置段',?)", (raw,))
    con.commit()


def 初始化库() -> None:
    """独立入口：建库建表（等价 app.main.初始化库 + 闸表）。"""
    con = 连接()
    try:
        确保库表(con)
    finally:
        con.close()


# ---------------------------------------------------------------- 元/号序

def _元值(con: sqlite3.Connection, key: str, default: str = "0") -> str:
    r = con.execute("SELECT 值 FROM 元 WHERE 键=?", (key,)).fetchone()
    return r["值"] if r else default


def _置元(con: sqlite3.Connection, key: str, val: Any) -> None:
    con.execute(
        "INSERT INTO 元(键,值) VALUES(?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (key, str(val)))


def _下编号(con: sqlite3.Connection) -> int:
    """与底座 service._next 共用 序号 计数器（笺/牒/谱/轨/阱同序）。"""
    n = int(_元值(con, "序号", "0")) + 1
    _置元(con, "序号", n)
    return n


def _分配签发号(con: sqlite3.Connection) -> tuple[str, str, str]:
    """复刻底座签发的号段分配：下一址 10.8.0.N；牒号/谱号各吃一个序号。"""
    n = int(_元值(con, "下一址", "10"))
    _置元(con, "下一址", str(n + 1))
    地址 = f"10.8.0.{n}"
    牒号 = f"牒-{_下编号(con):04d}"
    谱号 = f"谱-{_下编号(con):04d}"
    return 地址, 牒号, 谱号


def _开证号(con: sqlite3.Connection) -> tuple[int, str]:
    """砍半世代单调递增；证号用独立证序，保证唯一且带 ``砍半`` 前缀。"""
    gen = int(_元值(con, "砍半世代", "0")) + 1
    seq = int(_元值(con, "砍半证序", "0")) + 1
    _置元(con, "砍半世代", gen)
    _置元(con, "砍半证序", seq)
    return gen, f"{码前缀}证-{seq:04d}"


# ---------------------------------------------------------------- 票据指纹

def 票据指纹(*, 段号: str, 笺号: str, 主机指纹: str | None, 牒号: str | None,
             地址: str | None, 砍半世代: int) -> str:
    """把权威轴与四要件/残牒身份绑成一张指纹票。

    邻段（段号不同）或邻机（主机指纹不同）算出的票必然不同，
    因此邻指纹票抬不起本段。
    """
    raw = "|".join(str(x if x is not None else "") for x in (
        权威轴, 段号, 笺号, 主机指纹, 牒号, 地址, 砍半世代))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


_票式 = re.compile(r"^[0-9a-f]{64}$")


def 证书验真(c: dict[str, Any]) -> tuple[bool, str]:
    """结构 + 票据双验。半截证（缺要件/票截断/票不符）一律判假。"""
    try:
        if not c.get("证号"):
            return False, "缺证号"
        if not c.get("段号"):
            return False, "缺段号"
        if not c.get("笺号"):
            return False, "缺笺号"
        gen = int(c["砍半世代"])
        if gen < 1:
            return False, "砍半世代非正"
        fp = c.get("票据指纹") or ""
        if not _票式.fullmatch(fp):
            return False, "票据指纹半截（非64位sha256）"
        expect = 票据指纹(
            段号=str(c["段号"]), 笺号=str(c["笺号"]),
            主机指纹=c.get("主机指纹"), 牒号=c.get("牒号"),
            地址=c.get("地址"), 砍半世代=gen)
        if not hmac.compare_digest(fp, expect):
            return False, "票据指纹与四要件对不上"
        return True, "真"
    except Exception as e:  # 任何畸形行都按半截处理
        return False, f"证书残缺:{e}"


# ---------------------------------------------------------------- 闸临界锁

@contextmanager
def 闸临界(*, 阻塞: bool = True):
    """进程内互斥 + 跨进程 flock。``阻塞=False`` 用于签发准入，对撞即抛错。"""
    if not _进程闸锁.acquire(blocking=阻塞):
        raise 砍半闸错(f"{码前缀}并发对撞",
                       原因="同窗已有签发/清残在途，真并发对撞，失败闭整拒", http=409)
    lock_f = None
    try:
        数据目录().mkdir(parents=True, exist_ok=True)
        lock_f = open(数据目录() / "闸.lock", "w")
        try:
            import fcntl
            flags = fcntl.LOCK_EX if 阻塞 else fcntl.LOCK_EX | fcntl.LOCK_NB
            fcntl.flock(lock_f, flags)
        except OSError:
            raise 砍半闸错(f"{码前缀}并发对撞",
                           原因="另一进程正持闸，跨进程并发失败闭整拒", http=409)
        yield
    finally:
        if lock_f is not None:
            try:
                import fcntl
                fcntl.flock(lock_f, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                lock_f.close()
            except Exception:
                pass
        _进程闸锁.release()


# ---------------------------------------------------------------- 核残（醒后审计）

def _ip_int(s: str | None) -> int | None:
    if not s:
        return None
    try:
        parts = [int(x) for x in s.split(".")]
        if len(parts) != 4 or any(p < 0 or p > 255 for p in parts):
            return None
        return (parts[0] << 24) | (parts[1] << 16) | (parts[2] << 8) | parts[3]
    except Exception:
        return None


def _段号_of_地址(con: sqlite3.Connection, addr: str | None) -> str | None:
    a = _ip_int(addr)
    if a is None:
        return None
    for r in con.execute("SELECT 段号,起始址,结束址 FROM 网段匣"):
        lo, hi = _ip_int(r["起始址"]), _ip_int(r["结束址"])
        if lo is not None and hi is not None and lo <= a <= hi:
            return r["段号"]
    return None


def _核残(con: sqlite3.Connection) -> dict[str, Any]:
    """只读审计当前残态。权威轴＝租牒本活行：逐张活牒找背书。"""
    certs: list[dict[str, Any]] = []
    for r in con.execute("SELECT * FROM 砍半证 ORDER BY 砍半世代 ASC, 证号 ASC"):
        c = dict(r)
        c["验真"], c["验因"] = 证书验真(c)
        certs.append(c)

    live = [dict(r) for r in con.execute(
        "SELECT * FROM 租牒本 WHERE 态='活' ORDER BY 牒号")]
    slips = [dict(r) for r in con.execute("SELECT * FROM 发现笺")]
    segs = [dict(r) for r in con.execute(
        "SELECT 段号,起始址,结束址,态 FROM 网段匣")]

    残: list[dict[str, Any]] = []
    for L in live:
        seg = _段号_of_地址(con, L.get("地址"))
        cover = None
        for c in certs:
            if c.get("证态") == 证态_废:
                continue
            if c.get("牒号") and c["牒号"] == L["牒号"]:
                cover = c
                break
            if (c.get("地址") and c["地址"] == L.get("地址")
                    and (c.get("主机指纹") or "") == (L.get("主机指纹") or "")):
                cover = c
                break
        有答笺背书 = any(
            s.get("主机指纹") == L.get("主机指纹") and s.get("态") == "答"
            for s in slips)
        if cover is not None:
            if cover["验真"] and cover.get("证态") == 证态_立:
                类 = "有证残"
            else:
                类 = "半截证残"
            证号, 世代 = cover["证号"], cover["砍半世代"]
        elif 有答笺背书:
            类, 证号, 世代 = "正常活牒", None, None
        else:
            # 故事核心事故：多出活牒、笺仍待答、又没有砍半证 → 整笔错
            类, 证号, 世代 = "无证残涨", None, None
        if 类 != "正常活牒":
            残.append({
                "牒号": L["牒号"], "地址": L.get("地址"),
                "主机指纹": L.get("主机指纹"), "段号": seg,
                "类": 类, "证号": 证号, "砍半世代": 世代,
            })

    半截在案 = [c for c in certs
              if (not c["验真"] or c.get("证态") == 证态_半)
              and c.get("证态") != 证态_废]
    立证 = [c for c in certs if c.get("证态") == 证态_立 and c["验真"]]
    无证残 = [r for r in 残 if r["类"] == "无证残涨"]
    半残 = [r for r in 残 if r["类"] == "半截证残"]
    有证残 = [r for r in 残 if r["类"] == "有证残"]

    脏 = _元值(con, "砍半脏", "0") == "1"
    待 = con.execute("SELECT COUNT(*) c FROM 发现笺 WHERE 态='待'").fetchone()["c"]
    答 = con.execute("SELECT COUNT(*) c FROM 发现笺 WHERE 态='答'").fetchone()["c"]
    开段 = con.execute("SELECT COUNT(*) c FROM 网段匣 WHERE 态='开'").fetchone()["c"]

    段号: str | None = None
    for r in 残:
        if r["段号"]:
            段号 = r["段号"]
            break
    if 段号 is None:
        for c in 立证:
            if c.get("段号"):
                段号 = c["段号"]
                break
    if 段号 is None:
        row = con.execute(
            "SELECT 段号 FROM 网段匣 WHERE 态='开' ORDER BY 段号 LIMIT 1").fetchone()
        if row:
            段号 = row["段号"]

    原因: list[str] = []
    if 脏:
        原因.append("元.砍半脏=1（旧脏票未销）")
    if 无证残:
        原因.append("无证却牒活上涨（整笔错）：" + "、".join(
            f"{r['牒号']}@{r['段号'] or '段?'}无砍半证" for r in 无证残))
    if 半截在案:
        原因.append("半截砍半证在案：" + "、".join(
            f"{c['证号']}（{c['验因']}）" for c in 半截在案))
    if 半残:
        原因.append("残牒仅由半截证覆盖")
    if 立证:
        原因.append("砍半证已立未清残：" + "、".join(
            f"{c['证号']}/世代{c['砍半世代']}/笺{c['笺号']}" for c in 立证))
    if 有证残:
        原因.append("有证半切残牒待清：" + "、".join(r["牒号"] for r in 有证残))
    if 待 == 0:
        原因.append("无待答笺")
    if 开段 == 0:
        原因.append("无开段")

    残净 = not (脏 or 无证残 or 半截在案 or 半残 or 立证 or 有证残)
    可签 = 残净 and 待 > 0 and 开段 > 0
    最新 = certs[-1] if certs else None

    return {
        "ok": True,
        "权威轴": 权威轴,
        "整笔错": bool(无证残),
        "错码": 错码_未回滚 if (脏 or 无证残 or 半截在案 or 半残 or 立证 or 有证残) else None,
        "残净": 残净,
        "可签": 可签,
        "原因": 原因,
        "段号": 段号,
        "段号列表": [s["段号"] for s in segs if s.get("态") == "开"],
        "砍半证有无": bool(certs),
        "砍半证数": len(certs),
        "有效证数": len([c for c in certs if c["验真"]]),
        "未清证数": len(立证),
        "半截证数": len(半截在案),
        "最新": ({"证号": 最新["证号"], "砍半世代": 最新["砍半世代"],
                "笺号": 最新["笺号"], "段号": 最新["段号"],
                "证态": 最新["证态"], "验真": 最新["验真"]} if 最新 else None),
        "牒活": len(live),
        "笺态": {"待": 待, "答": 答},
        "待答笺号": [r["笺号"] for r in con.execute(
            "SELECT 笺号 FROM 发现笺 WHERE 态='待' ORDER BY 笺号")],
        "残": 残,
        "证册": certs,
        "砍半脏": 脏,
    }


def 醒后核残() -> dict[str, Any]:
    """进程醒来后的第一件事：核残（不假定任何活牒有效）。"""
    con = 连接()
    try:
        确保库表(con)
        return _核残(con)
    finally:
        con.close()


# ---------------------------------------------------------------- 证册读取/翻页

def 列砍半证() -> list[dict[str, Any]]:
    con = 连接()
    try:
        确保库表(con)
        return _核残(con)["证册"]
    finally:
        con.close()


def 取砍半证(证号: str) -> dict[str, Any] | None:
    con = 连接()
    try:
        确保库表(con)
        r = con.execute("SELECT * FROM 砍半证 WHERE 证号=?", (证号,)).fetchone()
        if not r:
            return None
        c = dict(r)
        c["验真"], c["验因"] = 证书验真(c)
        return c
    finally:
        con.close()


def 翻砍半证(证号: str | None = None, 方向: str = "下") -> dict[str, Any]:
    """同屏翻证：按砍半世代/证号排序，返回 当前 + 上一张 + 下一张。"""
    册 = 列砍半证()
    if not 册:
        return {"当前": None, "上一张": None, "下一张": None, "序号": 0, "总数": 0}
    idx = 0
    if 证号:
        for i, c in enumerate(册):
            if c["证号"] == 证号:
                idx = i
                break
        else:
            raise 砍半闸错(f"{码前缀}证无", 原因=f"翻不到证 {证号}", http=404)
    elif 方向 == "上":
        idx = max(0, len(册) - 1)
    cur = 册[idx]
    prev = 册[idx - 1] if idx > 0 else None
    nxt = 册[idx + 1] if idx + 1 < len(册) else None
    return {"当前": cur, "上一张": prev, "下一张": nxt,
            "序号": idx + 1, "总数": len(册)}


# ---------------------------------------------------------------- 写证（内部）

def _插证(con: sqlite3.Connection, *, 证号: str, 砍半世代: int, 段号: str,
          笺号: str, 主机指纹: str | None, 地址: str | None, 牒号: str | None,
          残活数: int, 票据指纹值: str, 证态: str, 袋名: str | None,
          备注文: str | None) -> dict[str, Any]:
    建时 = _now()
    con.execute(
        """INSERT INTO 砍半证(证号,砍半世代,段号,笺号,主机指纹,地址,牒号,残活数,
             票据指纹,证态,袋名,残态轴,备注文,建时,清时,清牒数)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,0)""",
        (证号, 砍半世代, 段号, 笺号, 主机指纹, 地址, 牒号, 残活数,
         票据指纹值, 证态, 袋名, 权威轴, 备注文, 建时))
    return dict(con.execute("SELECT * FROM 砍半证 WHERE 证号=?", (证号,)).fetchone())


def 登记砍半证(*, 段号: str, 笺号: str, 主机指纹: str = "", 地址: str = "",
               牒号: str = "", 残活数: int = 0, 袋名: str | None = "live",
               证态: str = 证态_立, 备注文: str = "") -> dict[str, Any]:
    """登记一张有效砍半证（独立提交）。票据指纹按四要件自动绑算。"""
    with 闸临界(阻塞=True):
        con = 连接()
        try:
            确保库表(con)
            gen, 证号 = _开证号(con)
            票 = 票据指纹(段号=段号, 笺号=笺号, 主机指纹=主机指纹, 牒号=牒号,
                          地址=地址, 砍半世代=gen)
            row = _插证(con, 证号=证号, 砍半世代=gen, 段号=段号, 笺号=笺号,
                        主机指纹=主机指纹, 地址=地址, 牒号=牒号, 残活数=残活数,
                        票据指纹值=票, 证态=证态, 袋名=袋名, 备注文=备注文)
            con.commit()
            row["验真"], row["验因"] = 证书验真(row)
            return {"ok": True, "证": row}
        finally:
            con.close()


# ---------------------------------------------------------------- 邻指纹对照

def 邻指纹对照(本段证号: str, *, 邻证号: str | None = None,
               邻段号: str | None = None, 邻主机指纹: str | None = None,
               邻票据: str | None = None) -> dict[str, Any]:
    """只读对照：邻段/邻机的指纹票能否抬本段。结论必须是不能。"""
    con = 连接()
    try:
        确保库表(con)
        r = con.execute("SELECT * FROM 砍半证 WHERE 证号=?", (本段证号,)).fetchone()
        if not r:
            raise 砍半闸错(f"{码前缀}证无", 原因=f"本段证 {本段证号} 不存在", http=404)
        c = dict(r)
        if 邻证号:
            n = con.execute("SELECT * FROM 砍半证 WHERE 证号=?", (邻证号,)).fetchone()
            if not n:
                raise 砍半闸错(f"{码前缀}邻票不符", 原因=f"邻证 {邻证号} 不存在", http=404)
            n = dict(n)
            邻 = {"证号": n["证号"], "段号": n["段号"],
                  "主机指纹": n.get("主机指纹"), "票据指纹": n["票据指纹"]}
        else:
            邻段 = 邻段号 or ("段乙" if c["段号"] == "段甲" else "段甲")
            邻机 = 邻主机指纹 or "机邻"
            邻 = {"证号": None, "段号": 邻段, "主机指纹": 邻机,
                  "票据指纹": 邻票据 or 票据指纹(
                      段号=邻段, 笺号="笺-邻票", 主机指纹=邻机,
                      牒号="牒-邻", 地址="10.8.1.11", 砍半世代=99)}
        同段 = 邻["段号"] == c["段号"]
        同指纹 = (邻["主机指纹"] or "") == (c.get("主机指纹") or "")
        同票 = hmac.compare_digest(邻["票据指纹"] or "", c["票据指纹"] or "")
        可抬 = bool(同段 and 同指纹 and 同票)
        if 可抬:
            判定 = "邻票与本段同段同机同票，可作对照凭证"
        else:
            不符 = []
            if not 同段:
                不符.append(f"段号 {邻['段号']}≠{c['段号']}")
            if not 同指纹:
                不符.append(f"指纹 {邻['主机指纹']}≠{c.get('主机指纹')}")
            if not 同票:
                不符.append("票据指纹不一致")
            判定 = "邻指纹票抬不起本段（" + "，".join(不符) + "）"
        return {"ok": True, "本段": {"证号": c["证号"], "砍半世代": c["砍半世代"],
                                   "段号": c["段号"], "笺号": c["笺号"],
                                   "主机指纹": c.get("主机指纹")},
                "邻票": 邻, "同段": 同段, "同指纹": 同指纹, "同票据": 同票,
                "可抬本段": 可抬, "判定": 判定}
    finally:
        con.close()


# ---------------------------------------------------------------- 清残回滚（权威轴 A）

def _选目标证(con: sqlite3.Connection, *, 证号: str | None,
              段号: str | None, 笺号: str | None) -> list[dict[str, Any]]:
    if 证号:
        r = con.execute("SELECT * FROM 砍半证 WHERE 证号=?", (证号,)).fetchone()
        return [dict(r)] if r else []
    sql = "SELECT * FROM 砍半证 WHERE 证态=? ORDER BY 砍半世代 ASC, 证号 ASC"
    args: list[Any] = [证态_立]
    if 段号:
        sql += " AND 段号=?"
        args.append(段号)
    if 笺号:
        sql += " AND 笺号=?"
        args.append(笺号)
    return [dict(r) for r in con.execute(sql, args)]


def _作废残牒(con: sqlite3.Connection, c: dict[str, Any]) -> int:
    """权威轴落地：以租牒本行准，把残活牒置 ``砍``。"""
    if c.get("牒号"):
        cur = con.execute(
            "UPDATE 租牒本 SET 态=? WHERE 态='活' AND 牒号=?",
            (牒态_砍, c["牒号"]))
        if cur.rowcount:
            return cur.rowcount
    if c.get("地址"):
        cur = con.execute(
            "UPDATE 租牒本 SET 态=? WHERE 态='活' AND 地址=? AND 主机指纹=?",
            (牒态_砍, c["地址"], c.get("主机指纹") or ""))
        return cur.rowcount
    return 0


def 清残回滚(*, 证号: str | None = None, 段号: str | None = None,
             笺号: str | None = None, 票据指纹: str | None = None,
             邻证号: str | None = None) -> dict[str, Any]:
    """按砍半证清残回滚。写前完成验真/邻票核对；清残与证结清同一事务。

    核对失败抛 ``砍半闸错``（错码前缀 ``砍半``；核心未回滚场景为
    ``发址砍半未回滚``），且零写入。
    """
    with 闸临界(阻塞=True):
        con = 连接()
        try:
            确保库表(con)
            con.commit()
            targets = _选目标证(con, 证号=证号, 段号=段号, 笺号=笺号)
            if not targets:
                raise 砍半闸错(错码_未回滚,
                               原因="没有可清的有效砍半证；缺证不得清残（无证却牒活上涨整笔错）",
                               http=409)
            # ---- 写前核对：证必须真；所呈票必须就是本段票（邻票抬不起）----
            for c in targets:
                ok, why = 证书验真(c)
                if not ok:
                    raise 砍半闸错(f"{码前缀}证半截",
                                   原因=f"证 {c['证号']} 非有效砍半证：{why}；请改走收半截归零",
                                   详情={"证号": c["证号"]}, http=409)
                if 邻证号:
                    n = con.execute("SELECT * FROM 砍半证 WHERE 证号=?",
                                     (邻证号,)).fetchone()
                    if not n:
                        raise 砍半闸错(f"{码前缀}邻票不符",
                                       原因=f"邻证 {邻证号} 不存在", http=409)
                    n = dict(n)
                    if (n["段号"] != c["段号"]
                            or (n.get("主机指纹") or "") != (c.get("主机指纹") or "")
                            or n["票据指纹"] != c["票据指纹"]):
                        raise 砍半闸错(
                            f"{码前缀}邻票不符",
                            原因=f"邻指纹票 {邻证号}（段{n['段号']}/机{n.get('主机指纹')}）"
                                 f"抬不起本段 {c['证号']}（段{c['段号']}/笺{c['笺号']}）",
                            详情={"本段证号": c["证号"], "邻证号": 邻证号}, http=409)
                if 票据指纹 is not None and not hmac.compare_digest(
                        str(票据指纹), c["票据指纹"] or ""):
                    raise 砍半闸错(
                        f"{码前缀}邻票不符",
                        原因="所呈指纹票与本段砍半证票据不一致；邻指纹票抬不起本段",
                        详情={"本段证号": c["证号"], "段号": c["段号"],
                              "笺号": c["笺号"]}, http=409)
            # ---- 原子清残：残牒作废 / 笺回待 / 机下线 / 证结清，同成败 ----
            con.execute("BEGIN IMMEDIATE")
            清牒 = 回笺 = 机下 = 0
            明细 = []
            now = _now()
            for c in targets:
                n碟 = _作废残牒(con, c)
                清牒 += n碟
                回笺 += con.execute(
                    "UPDATE 发现笺 SET 态='待' WHERE 笺号=?", (c["笺号"],)).rowcount
                if c.get("地址"):
                    机下 += con.execute(
                        "UPDATE 主机谱 SET 在线='否' WHERE 主机指纹=? AND 末址=?",
                        (c.get("主机指纹") or "", c["地址"])).rowcount
                con.execute(
                    "UPDATE 砍半证 SET 证态=?, 清时=?, 清牒数=? WHERE 证号=?",
                    (证态_清, now, n碟, c["证号"]))
                明细.append({"证号": c["证号"], "砍半世代": c["砍半世代"],
                            "段号": c["段号"], "笺号": c["笺号"], "清牒数": n碟})
            con.execute("UPDATE 元 SET 值='0' WHERE 键='砍半脏'")
            con.commit()
            核后 = _核残(con)
            return {"ok": True, "动作": "清残回滚", "权威轴": 权威轴,
                    "清牒数": 清牒, "回笺数": 回笺, "机下数": 机下,
                    "清证明细": 明细, "牒活": 核后["牒活"], "笺态": 核后["笺态"],
                    "核后残净": 核后["残净"], "核后可签": 核后["可签"]}
        except 砍半闸错:
            try:
                con.rollback()
            except Exception:
                pass
            raise
        except Exception:
            try:
                con.rollback()
            except Exception:
                pass
            raise
        finally:
            con.close()


# ---------------------------------------------------------------- 半截证归零

def 收半截证归零() -> dict[str, Any]:
    """半截砍半证不可信：fail-safe 把其残牒清零、证收废留痕、世代归零。"""
    with 闸临界(阻塞=True):
        con = 连接()
        try:
            确保库表(con)
            con.commit()
            rep = _核残(con)
            half = [c for c in rep["证册"]
                    if (not c["验真"] or c.get("证态") == 证态_半)
                    and c.get("证态") != 证态_废]
            if not half:
                return {"ok": True, "动作": "收半截归零", "半截证": [],
                        "清牒数": 0, "收证数": 0, "世代归零": False,
                        "砍半世代": _元值(con, "砍半世代", "0"),
                        "牒活": rep["牒活"], "说明": "无半截证"}
            con.execute("BEGIN IMMEDIATE")
            清牒 = 0
            收证: list[str] = []
            now = _now()
            for c in half:
                清牒 += _作废残牒(con, c)
                con.execute(
                    "UPDATE 砍半证 SET 证态=?, 清时=?, "
                    "备注文=COALESCE(备注文,'')||? WHERE 证号=?",
                    (证态_废, now, "；半截证已收归零", c["证号"]))
                收证.append(c["证号"])
            剩余有效 = con.execute(
                "SELECT COUNT(*) c FROM 砍半证 WHERE 证态 IN (?,?)",
                (证态_立, 证态_清)).fetchone()["c"]
            世代归零 = False
            if 剩余有效 == 0:
                _置元(con, "砍半世代", "0")
                世代归零 = True
            con.execute("UPDATE 元 SET 值='0' WHERE 键='砍半脏'")
            con.commit()
            核后 = _核残(con)
            return {"ok": True, "动作": "收半截归零", "半截证": 收证,
                    "收证数": len(收证), "清牒数": 清牒,
                    "世代归零": 世代归零,
                    "砍半世代": _元值(con, "砍半世代", "0"),
                    "牒活": 核后["牒活"], "笺态": 核后["笺态"],
                    "核后残净": 核后["残净"], "核后可签": 核后["可签"]}
        except Exception:
            try:
                con.rollback()
            except Exception:
                pass
            raise
        finally:
            con.close()


# ---------------------------------------------------------------- 闸内签发

def 闸内签发() -> dict[str, Any]:
    """唯一签发入口：先核残闭闸，再单事务写 笺答/活牒/主机谱。

    并发准入失败（同进程在途或跨进程持闸）直接返回 ``砍半并发对撞``，
    输家整拒、零写入。
    """
    if not _进程闸锁.acquire(blocking=False):
        return 闸错字典(砍半闸错(
            f"{码前缀}并发对撞",
            原因="同窗已有签发在途，双线程中途对撞，整笔整拒", http=409))
    lock_f = None
    try:
        数据目录().mkdir(parents=True, exist_ok=True)
        lock_f = open(数据目录() / "闸.lock", "w")
        try:
            import fcntl
            fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 闸错字典(砍半闸错(
                f"{码前缀}并发对撞", 原因="另一进程正持签发闸，真并发失败闭整拒", http=409))
        return _签发临界()
    finally:
        if lock_f is not None:
            try:
                import fcntl
                fcntl.flock(lock_f, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                lock_f.close()
            except Exception:
                pass
        _进程闸锁.release()


def _签发临界() -> dict[str, Any]:
    con = 连接()
    try:
        确保库表(con)
        con.commit()
        rep = _核残(con)
        if not rep["可签"]:
            return 闸错字典(砍半闸错(
                错码_未回滚,
                原因="；".join(rep["原因"]) or "砍半残态未回滚",
                详情={"核残": {k: rep[k] for k in
                       ("整笔错", "残净", "原因", "段号", "砍半证有无",
                        "未清证数", "半截证数", "牒活", "笺态", "残")}},
                http=409))
        con.execute("BEGIN IMMEDIATE")
        d = con.execute(
            "SELECT * FROM 发现笺 WHERE 态='待' ORDER BY 笺号 LIMIT 1").fetchone()
        if d is None:
            con.rollback()
            return {"ok": False, "错码": "无待笺"}
        seg = con.execute(
            "SELECT * FROM 网段匣 WHERE 态='开' ORDER BY 段号 LIMIT 1").fetchone()
        if seg is None:
            con.rollback()
            return {"ok": False, "错码": "无开段"}
        地址, 牒号, 谱号 = _分配签发号(con)
        con.execute("UPDATE 发现笺 SET 态='答' WHERE 笺号=?", (d["笺号"],))
        con.execute(
            "INSERT INTO 租牒本(牒号,地址,主机指纹,租约世代,态) VALUES(?,?,?,?,?)",
            (牒号, 地址, d["主机指纹"], 1, "活"))
        exist = con.execute("SELECT 1 FROM 主机谱 WHERE 主机指纹=?",
                            (d["主机指纹"],)).fetchone()
        if exist:
            con.execute("UPDATE 主机谱 SET 末址=?, 在线='是' WHERE 主机指纹=?",
                        (地址, d["主机指纹"]))
        else:
            con.execute(
                "INSERT INTO 主机谱(谱号,主机指纹,末址,在线) VALUES(?,?,?,?)",
                (谱号, d["主机指纹"], 地址, "是"))
        con.commit()
        行 = dict(con.execute("SELECT * FROM 租牒本 WHERE 牒号=?", (牒号,)).fetchone())
        return {"ok": True, "牒号": 牒号, "地址": 地址, "行": 行, "闸": 模块名}
    except sqlite3.OperationalError as e:
        try:
            con.rollback()
        except Exception:
            pass
        if "locked" in str(e).lower() or "busy" in str(e).lower():
            return 闸错字典(砍半闸错(
                f"{码前缀}并发对撞", 原因=f"写库对撞（{e}），整笔回滚整拒", http=409))
        raise
    finally:
        con.close()


# ---------------------------------------------------------------- 演练/造袋/注入

def 演练备种(*, 段号: str = "段甲", 主机指纹: str = "机甲") -> dict[str, Any]:
    """开匣划段 + 塞一张待答发现笺（号序与底座一致），供双杀脚本/造袋。"""
    with 闸临界(阻塞=True):
        con = 连接()
        try:
            确保库表(con)
            con.commit()
            if not con.execute("SELECT 1 FROM 网段匣 WHERE 段号=?", (段号,)).fetchone():
                包 = None
                try:
                    packs = json.loads(_元值(con, "预置段", "[]"))
                    包 = next((p for p in packs if p.get("段号") == 段号), None)
                except Exception:
                    包 = None
                if 包 is None:
                    包 = next((p for p in _默认预置段 if p["段号"] == 段号),
                              _默认预置段[0])
                con.execute(
                    "INSERT INTO 网段匣(段号,起始址,结束址,掩码文,态) VALUES(?,?,?,?, '开')",
                    (段号, 包["起始址"], 包["结束址"], 包.get("掩码文", "24")))
            笺号 = f"笺-{_下编号(con):04d}"
            con.execute(
                "INSERT INTO 发现笺(笺号,主机指纹,请求类,态) VALUES(?,?,?, '待')",
                (笺号, 主机指纹, "发现"))
            con.commit()
            return {"ok": True, "段号": 段号, "笺号": 笺号, "主机指纹": 主机指纹}
        finally:
            con.close()


def 埋下活牒残(*, 段号: str | None = None,
               主机指纹: str | None = None) -> dict[str, Any]:
    """模拟旧路径的非原子半写：只落活牒+主机谱，笺仍待答，且无砍半证。"""
    with 闸临界(阻塞=True):
        con = 连接()
        try:
            确保库表(con)
            con.commit()
            d = con.execute(
                "SELECT * FROM 发现笺 WHERE 态='待' ORDER BY 笺号 LIMIT 1").fetchone()
            if d is None:
                raise 砍半闸错("无待笺", 原因="埋残需要一张待答笺")
            if 段号 is None:
                seg = con.execute(
                    "SELECT * FROM 网段匣 WHERE 态='开' ORDER BY 段号 LIMIT 1").fetchone()
                段号 = seg["段号"] if seg else "段甲"
            地址, 牒号, 谱号 = _分配签发号(con)
            con.execute(
                "INSERT INTO 租牒本(牒号,地址,主机指纹,租约世代,态) VALUES(?,?,?,?, '活')",
                (牒号, 地址, d["主机指纹"], 1))
            exist = con.execute("SELECT 1 FROM 主机谱 WHERE 主机指纹=?",
                                (d["主机指纹"],)).fetchone()
            if exist:
                con.execute("UPDATE 主机谱 SET 末址=?, 在线='是' WHERE 主机指纹=?",
                            (地址, d["主机指纹"]))
            else:
                con.execute(
                    "INSERT INTO 主机谱(谱号,主机指纹,末址,在线) VALUES(?,?,?, '是')",
                    (谱号, d["主机指纹"], 地址))
            con.commit()
            return {"ok": True, "段号": 段号, "笺号": d["笺号"],
                    "主机指纹": d["主机指纹"], "地址": 地址, "牒号": 牒号,
                    "谱号": 谱号}
        finally:
            con.close()


def _硬杀() -> None:
    """模拟签发中途进程被 SIGKILL：不跑任何清理/flush 收尾。"""
    sys.stdout.flush()
    sys.stderr.flush()
    os.kill(os.getpid(), 9)
    time.sleep(0.5)
    os._exit(137)


def 制造中途残局(*, 杀点: str = "牒落", 致死: bool = False,
                 段号: str | None = None, 主机指纹: str = "机甲") -> dict[str, Any]:
    """确定性复现夜班事故 + 新闸的砍半证先落。

    流程：分配号段（提交）→ 砍半证先落（提交，杀后可读）→ 旧式半写
    活牒/主机谱（提交，笺仍待答）→ 在 ``杀点`` 处硬杀或返回。
    杀点：``证落``（证后、牒前）/ ``牒落``（牒后、笺答前，即故事残局）。
    """
    with 闸临界(阻塞=True):
        con = 连接()
        try:
            确保库表(con)
            con.commit()
            d = con.execute(
                "SELECT * FROM 发现笺 WHERE 态='待' ORDER BY 笺号 LIMIT 1").fetchone()
            if d is None:
                raise 砍半闸错("无待笺", 原因="制造残局需要一张待答笺")
            if 段号 is None:
                seg = con.execute(
                    "SELECT * FROM 网段匣 WHERE 态='开' ORDER BY 段号 LIMIT 1").fetchone()
                if seg is None:
                    raise 砍半闸错("无开段", 原因="制造残局需要开段")
                段号 = seg["段号"]
            地址, 牒号, 谱号 = _分配签发号(con)
            con.commit()  # 号段分配先 durable
            gen, 证号 = _开证号(con)
            票 = 票据指纹(段号=段号, 笺号=d["笺号"], 主机指纹=d["主机指纹"],
                          牒号=牒号, 地址=地址, 砍半世代=gen)
            _插证(con, 证号=证号, 砍半世代=gen, 段号=段号, 笺号=d["笺号"],
                  主机指纹=d["主机指纹"], 地址=地址, 牒号=牒号, 残活数=0,
                  票据指纹值=票, 证态=证态_立, 袋名="live",
                  备注文="签发中途：砍半证先落，等待残态收口")
            con.commit()  # 砍半证与号段/四要件同批可见 —— 杀后必能翻到
            残局 = {"证号": 证号, "砍半世代": gen, "段号": 段号,
                    "笺号": d["笺号"], "主机指纹": d["主机指纹"],
                    "牒号": 牒号, "地址": 地址, "谱号": 谱号}
            if 杀点 == "证落":
                if 致死:
                    _硬杀()
                return {"ok": True, "杀点": 杀点, "残局": 残局}
            # 旧路径式半写窗口：活牒已落、笺答未写
            con.execute(
                "INSERT INTO 租牒本(牒号,地址,主机指纹,租约世代,态) VALUES(?,?,?,?, '活')",
                (牒号, 地址, d["主机指纹"], 1))
            exist = con.execute("SELECT 1 FROM 主机谱 WHERE 主机指纹=?",
                                (d["主机指纹"],)).fetchone()
            if exist:
                con.execute("UPDATE 主机谱 SET 末址=?, 在线='是' WHERE 主机指纹=?",
                            (地址, d["主机指纹"]))
            else:
                con.execute(
                    "INSERT INTO 主机谱(谱号,主机指纹,末址,在线) VALUES(?,?,?, '是')",
                    (谱号, d["主机指纹"], 地址))
            con.execute("UPDATE 砍半证 SET 残活数=1 WHERE 证号=?", (证号,))
            con.commit()
            if 杀点 == "牒落" and 致死:
                _硬杀()
            return {"ok": True, "杀点": 杀点, "残局": 残局}
        finally:
            con.close()


def 注入半截证(*, 段号: str = "段甲", 笺号: str = "笺-0001",
               主机指纹: str = "机甲", 地址: str = "10.8.0.10",
               牒号: str = "牒-0001", 证态: str = 证态_半,
               票据值: str = "砍半半截指纹", 袋名: str = "live",
               备注文: str = "砍半证半截注入：证写中断，票不全") -> dict[str, Any]:
    """低阶注入一张半截砍半证（票据截断/态为半），用于半截袋与注入脚本。"""
    with 闸临界(阻塞=True):
        con = 连接()
        try:
            确保库表(con)
            con.commit()
            gen, 证号 = _开证号(con)
            row = _插证(con, 证号=证号, 砍半世代=gen, 段号=段号, 笺号=笺号,
                        主机指纹=主机指纹, 地址=地址, 牒号=牒号, 残活数=1,
                        票据指纹值=票据值, 证态=证态, 袋名=袋名, 备注文=备注文)
            con.commit()
            row["验真"], row["验因"] = 证书验真(row)
            return {"ok": True, "证": row}
        finally:
            con.close()


# ---------------------------------------------------------------- 袋装载/导出

def 袋清单(袋名: str) -> dict[str, Any]:
    p = 夹具根() / 袋名 / "bag.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def 装载袋(袋名: str, 目标目录: str | Path | None = None) -> dict[str, Any]:
    """把夹具袋（含 leasepin.db 快照）复制到当前数据目录并生效。

    bag_cut_ok＝有效砍半证+有证残（01 袋可回翻）；
    bag_cut_torn＝半截砍半证+残牒。
    """
    src = 夹具根() / 袋名 / "leasepin.db"
    if not src.exists():
        raise FileNotFoundError(f"夹具袋不存在：{src}")
    dst_dir = Path(目标目录) if 目标目录 is not None else 数据目录()
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / "leasepin.db"
    shutil.copyfile(src, dst)
    for suffix in ("-wal", "-shm", "-journal"):
        side = dst_dir / ("leasepin.db" + suffix)
        if side.exists():
            side.unlink()
    return {"ok": True, "袋名": 袋名, "库": str(dst), "清单": 袋清单(袋名)}


def 导出砍半世代(路径: str | Path | None = None) -> dict[str, Any]:
    """导出砍半世代册：每条同屏带 砍半世代 + 笺号 + 证号 + 段号。"""
    rep = 醒后核残()
    册 = [{"砍半世代": c["砍半世代"], "证号": c["证号"], "段号": c["段号"],
           "笺号": c["笺号"], "牒号": c.get("牒号"), "证态": c["证态"],
           "票据验真": c["验真"], "验因": c["验因"]} for c in rep["证册"]]
    payload = {
        "模块": 模块名,
        "权威轴": 权威轴,
        "导出时": _now(),
        "袋": None,
        "最新砍半世代": max((c["砍半世代"] for c in rep["证册"]), default=0),
        "世代册": 册,
    }
    if 路径 is not None:
        p = Path(路径)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                     encoding="utf-8")
        payload["导出文件"] = str(p)
    return payload


def 闸态() -> dict[str, Any]:
    """址笺眉可签灯的唯一依据：后端闸态，前端不得自行画绿。"""
    return 醒后核残()
