from __future__ import annotations

import os
from pathlib import Path

from app.db import connect, data_dir


DDL = """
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


def 初始化库() -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    con = connect()
    con.executescript(DDL)
    if not con.execute("SELECT 1 FROM 元 WHERE 键='序号'").fetchone():
        con.execute("INSERT INTO 元(键,值) VALUES('序号','0')")
    if not con.execute("SELECT 1 FROM 元 WHERE 键='砍半脏'").fetchone():
        con.execute("INSERT INTO 元(键,值) VALUES('砍半脏','0')")
    if not con.execute("SELECT 1 FROM 元 WHERE 键='下一址'").fetchone():
        con.execute("INSERT INTO 元(键,值) VALUES('下一址','10')")
    fx = Path(os.environ.get("预置目录", str(Path(__file__).resolve().parents[2] / "fixtures")))
    pref = fx / "预置段.json"
    if pref.exists():
        raw = pref.read_text(encoding="utf-8")
        con.execute(
            "INSERT INTO 元(键,值) VALUES('预置段',?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
            (raw,),
        )
    else:
        con.execute(
            "INSERT INTO 元(键,值) VALUES('预置段',?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
            ('[{"段号":"段甲","起始址":"10.8.0.10","结束址":"10.8.0.40","掩码文":"24"}]',),
        )
    con.commit()
    con.close()
