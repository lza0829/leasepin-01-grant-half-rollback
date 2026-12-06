#!/usr/bin/env python3
"""砍半证半截注入 —— 半截证识别与归零演练。

两条路径：
  1. 默认：新建干净残局（开段+塞笺+旧路径半写活牒残、无证），再低阶注入
     一张半截砍半证（票据截断、证态='半'），随后核残 → 收半截归零 → 再签绿；
  2. --袋 bag_cut_torn：直接装载 fixtures/bag_cut_torn 夹具袋点验。

验收点：
  * 核残识别「半截证残」，证书验真为假并给出原因；
  * 收半截后残牒清零（牒活=0）、半截证收废留痕、砍半世代归零；
  * 归零后再签必须绿；半截证仍可翻到（证态=废，世代/笺号同屏）。

用法：python3 scripts/砍半证半截注入.py [--workdir DIR] [--袋 bag_cut_torn]
退出码 0 通过。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))


def _load_gate(workdir: str | Path):
    os.environ["数据目录"] = str(Path(workdir))
    from app.modules.发址砍半回滚 import grant_half_gate as gate
    return gate


def _check(cond: bool, msg: str, n: list[int]) -> None:
    print(f"  [{'PASS' if cond else 'FAIL'}] {msg}")
    n[0] += 1
    if not cond:
        raise AssertionError(msg)


def 处理并验收(gate, workdir: Path, checks: list[int], *, 来自袋: str | None) -> None:
    print(f"\n===== 半截证归零验收（来源：{来自袋 or '现场注入'}；库：{workdir}）=====")

    rep0 = gate.醒后核残()
    print(f"  注入/装袋后核残：牒活={rep0['牒活']}，证数={rep0['砍半证数']}，"
          f"半截证数={rep0['半截证数']}，原因={rep0['原因']}")
    _check(rep0["半截证数"] >= 1 or any(r["类"] == "半截证残" for r in rep0["残"]),
           "核残识别出半截砍半证/半截证残", checks)

    half = [c for c in rep0["证册"] if not c["验真"] or c["证态"] == "半"]
    _check(bool(half), "证册中存在验假的半截证", checks)
    h = half[0]
    ok, why = gate.证书验真(h)
    print(f"  半截证 {h['证号']}（砍半世代={h['砍半世代']}，笺号={h['笺号']}，段号={h['段号']}）"
          f" 验真={ok}，原因={why}，票据={h['票据指纹']!r}")
    _check(ok is False, "半截证证书验真为假", checks)
    _check(h["砍半世代"] is not None and h["笺号"], "半截证仍带 砍半世代+笺号 同屏字段", checks)

    牒活前 = rep0["牒活"]
    _check(牒活前 >= 1, f"归零前确有残牒活行（牒活={牒活前}）", checks)

    归 = gate.收半截证归零()
    print(f"  收半截结果：{json.dumps(归, ensure_ascii=False)}")
    _check(归["ok"] is True, "收半截归零动作成功", checks)
    _check(归["清牒数"] >= 1, f"残牒被清零（清牒数={归['清牒数']}）", checks)
    _check(归["牒活"] == 0, f"归零后对外牒活=0（实际 {归['牒活']}）", checks)
    _check(归["世代归零"] is True and str(归["砍半世代"]) == "0",
           f"砍半世代归零（实际 {归['砍半世代']}）", checks)

    h2 = gate.取砍半证(h["证号"])
    _check(h2["证态"] == gate.证态_废,
           f"半截证收废留痕可回翻（证态={h2['证态']}）", checks)

    # 归零后再签必须绿
    rs = gate.闸内签发()
    _check(rs.get("ok") is True, f"归零后再签绿：{rs.get('牒号') or rs}", checks)
    rep1 = gate.醒后核残()
    _check(rep1["牒活"] == 1 and rep1["笺态"]["答"] == 1,
           f"再签后一牒一答账平（牒活={rep1['牒活']}，笺态={rep1['笺态']}）", checks)

    # 同屏翻证：废证的世代与笺号仍在一起可翻
    flip = gate.翻砍半证(h["证号"], "下")
    cur = flip["当前"]
    _check(cur is not None and cur["证号"] == h["证号"]
           and cur["砍半世代"] is not None and cur["笺号"],
           f"翻页可回翻半截证：{cur['证号']} / 世代{cur['砍半世代']} / {cur['笺号']}",
           checks)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--袋", default=None, choices=["bag_cut_ok", "bag_cut_torn"],
                    help="直接点验夹具袋（默认现场注入半截证）")
    args = ap.parse_args()

    workdir = Path(args.workdir) if args.workdir else Path(
        tempfile.mkdtemp(prefix="leasepin-半截注入-"))
    workdir.mkdir(parents=True, exist_ok=True)
    gate = _load_gate(workdir)
    checks = [0]

    try:
        if args.袋:
            r = gate.装载袋(args.袋, 目标目录=workdir)
            print(f"已装载夹具袋 {args.袋} → {r['库']}")
            处理并验收(gate, workdir, checks, 来自袋=args.袋)
        else:
            gate.初始化库()
            seed = gate.演练备种(段号="段甲", 主机指纹="机甲")
            print(f"备种完成：{seed}")
            残 = gate.埋下活牒残(段号="段甲", 主机指纹="机甲")
            print(f"旧式半写残牒：{残}")
            注 = gate.注入半截证(
                段号=残["段号"], 笺号=残["笺号"], 主机指纹=残["主机指纹"],
                地址=残["地址"], 牒号=残["牒号"],
                票据值="砍半半截指纹", 证态=gate.证态_半)
            print(f"已注入半截证：{注['证']['证号']}")
            处理并验收(gate, workdir, checks, 来自袋=None)
    except AssertionError as e:
        print(f"\nFAIL: {e}", file=sys.stderr)
        return 1

    print(f"\n===== 砍半证半截注入验收全部通过：{checks[0]} 项 =====")
    print(f"工作目录：{workdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
