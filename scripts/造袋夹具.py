#!/usr/bin/env python3
"""造袋夹具：确定性生成 fixtures/bag_cut_ok 与 fixtures/bag_cut_torn。

bag_cut_ok  ＝ 01 袋：开段→塞笺→签发中途闪退，砍半证（立，四要件齐、票真）
              先落，租牒本留一张活牒残，发现笺仍待答。可回翻、可清残、可再签。
bag_cut_torn ＝ 半截袋：旧式半写留下活牒残，但砍半证被半截注入
              （票据截断、证态='半'），用于 test_砍半证半截归零。

仅依赖标准库 + grant_half_gate；用任意 python3 均可运行：
    python3 scripts/造袋夹具.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

from app.modules.发址砍半回滚 import grant_half_gate as gate  # noqa: E402

FIX = REPO / "fixtures"


def _写袋(袋名: str, build_db: Path, manifest: dict) -> Path:
    d = FIX / 袋名
    d.mkdir(parents=True, exist_ok=True)
    dst_db = d / "leasepin.db"
    shutil.copyfile(build_db, dst_db)
    for suffix in ("-wal", "-shm", "-journal"):
        side = d / ("leasepin.db" + suffix)
        if side.exists():
            side.unlink()
    (d / "bag.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[造袋] {袋名}: {dst_db}")
    return d


def build_ok() -> None:
    work = Path(tempfile.mkdtemp(prefix="造袋-ok-"))
    os.environ["数据目录"] = str(work)
    gate.初始化库()
    seed = gate.演练备种(段号="段甲", 主机指纹="机甲")
    drill = gate.制造中途残局(杀点="牒落", 致死=False)
    c = drill["残局"]
    rep = gate.醒后核残()
    cert = gate.取砍半证(c["证号"])
    assert cert is not None and cert["验真"] is True, cert
    manifest = {
        "袋名": "bag_cut_ok",
        "点验号": "01",
        "标题": "发址砍半·有效证残局（01袋可回翻）",
        "情景": "开匣划段后塞入发现笺；签发中途闪退：砍半证已先落（立），"
                "租牒本多出一张活牒，发现笺停在待答，主机谱在线。",
        "权威轴": gate.权威轴,
        "四要件": {
            "段号": cert["段号"], "笺号": cert["笺号"],
            "砍半世代": cert["砍半世代"], "证号": cert["证号"],
        },
        "实况": {"seed": seed, "残局": c,
                 "牒活": rep["牒活"], "笺态": rep["笺态"]},
        "期望": {
            "闪退后牒活": 1,
            "笺态初始": "待",
            "核残类别": "有证残",
            "清残后牒活": 0,
            "清残后证态": "清",
            "邻票强清": "砍半邻票不符",
            "清残后再签": "绿",
        },
    }
    _写袋("bag_cut_ok", work / "leasepin.db", manifest)


def build_torn() -> None:
    work = Path(tempfile.mkdtemp(prefix="造袋-torn-"))
    os.environ["数据目录"] = str(work)
    gate.初始化库()
    seed = gate.演练备种(段号="段甲", 主机指纹="机甲")
    残 = gate.埋下活牒残(段号="段甲", 主机指纹="机甲")
    注 = gate.注入半截证(
        段号=残["段号"], 笺号=残["笺号"], 主机指纹=残["主机指纹"],
        地址=残["地址"], 牒号=残["牒号"],
        票据值="砍半半截指纹", 证态=gate.证态_半,
        备注文="造袋：砍半证半截（票据截断、证写中断）")
    cert = 注["证"]
    assert cert["验真"] is False, cert
    rep = gate.醒后核残()
    manifest = {
        "袋名": "bag_cut_torn",
        "点验号": "02",
        "标题": "发址砍半·半截证残局",
        "情景": "旧路径半写留下活牒残；砍半证只写了半截（票据非64位、证态='半'），"
                "不得当作有效证抬段。",
        "权威轴": gate.权威轴,
        "四要件残像": {
            "段号": cert["段号"], "笺号": cert["笺号"],
            "砍半世代": cert["砍半世代"], "证号": cert["证号"],
        },
        "实况": {"seed": seed, "残牒": 残, "半截证": {
            "证号": cert["证号"], "票据指纹": cert["票据指纹"],
            "证态": cert["证态"], "验因": cert["验因"]},
            "牒活": rep["牒活"], "笺态": rep["笺态"]},
        "期望": {
            "核残": "半截证残",
            "收半截后牒活": 0,
            "半截证收态": "废",
            "砍半世代归零": 0,
            "归零后再签": "绿",
        },
    }
    _写袋("bag_cut_torn", work / "leasepin.db", manifest)


if __name__ == "__main__":
    build_ok()
    build_torn()
    print("[造袋] 完成：fixtures/bag_cut_ok、fixtures/bag_cut_torn")
