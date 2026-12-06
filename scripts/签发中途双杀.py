#!/usr/bin/env python3
"""签发中途双杀 —— 发址砍半回滚端到端演练（真实杀程，非模拟断言）。

两轮「开段→塞笺→签发中途 SIGKILL」（双杀），每轮醒后：
  1. 翻到砍半证（段号/笺号/砍半世代/证号同屏）；
  2. 邻指纹对照：邻段/邻机票抬不起本段，邻票强清必须被整拒且零写入；
  3. 本票清残回滚（权威轴：租牒本活行清残当家）→ 残牒空、证结清；
  4. 再签必须绿；
两轮后导出砍半世代册（世代与笺号同屏）。
最后补一组双线程同窗对撞：一胜一拒，输家整拒、账不花。

用法：
  python3 scripts/签发中途双杀.py [--workdir DIR] [--keep]
退出码 0 全部通过；非 0 有验收失败。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
sys.path.insert(0, str(BACKEND))

CHILD_FLAG = "--child"


def _load_gate(workdir: str | Path):
    os.environ["数据目录"] = str(Path(workdir))
    from app.modules.发址砍半回滚 import grant_half_gate as gate
    return gate


def _ok(cond: bool, msg: str, bucket: list[str]) -> None:
    mark = "PASS" if cond else "FAIL"
    print(f"  [{mark}] {msg}")
    bucket.append(("PASS" if cond else "FAIL", msg))
    if not cond:
        raise AssertionError(msg)


def run_child(workdir: str, round_no: int) -> int:
    """子进程：备种后在签发中途硬杀自己（SIGKILL）。"""
    gate = _load_gate(workdir)
    print(f"[child 第{round_no}轮] 工作目录 {workdir}", flush=True)
    # 第 1 轮建段+笺-0001；第 2 轮段已在，再塞笺-0002
    gate.演练备种(段号="段甲", 主机指纹="机甲")
    print(f"[child 第{round_no}轮] 已开段塞笺，进入签发中段，杀点=牒落", flush=True)
    gate.制造中途残局(杀点="牒落", 致死=True)
    return 0  # 理论不可达


def _一轮恢复(gate, rnd: int, checks: list[str]) -> dict:
    print(f"\n===== 双杀第 {rnd} 轮：醒后读证 / 邻票对照 / 清残 / 再签 =====")
    rep = gate.醒后核残()
    立证 = [c for c in rep["证册"] if c["证态"] == "立"]
    _ok(len(立证) == 1, f"第{rnd}轮恰有一张在案砍半证（实际 {len(立证)}）", checks)
    cert = 立证[-1]

    # 四要件可翻
    for k in ("段号", "笺号", "砍半世代", "证号"):
        _ok(cert.get(k) not in (None, ""), f"砍半证四要件 {k}={cert.get(k)!r}", checks)
    _ok(cert["段号"] == "段甲", f"段号=段甲（实际 {cert['段号']}）", checks)
    _ok(cert["砍半世代"] == rnd, f"砍半世代={rnd}（实际 {cert['砍半世代']}）", checks)
    _ok(cert["证号"] == f"砍半证-{rnd:04d}",
        f"证号=砍半证-{rnd:04d}（实际 {cert['证号']}）", checks)
    con0 = gate.连接()
    笺行 = con0.execute("SELECT * FROM 发现笺 WHERE 笺号=?", (cert["笺号"],)).fetchone()
    con0.close()
    _ok(笺行 is not None,
        f"砍半证笺号 {cert['笺号']} 在发现笺册可回翻（与世代同屏）", checks)
    _ok(笺行 is not None and 笺行["态"] == "待",
        f"闪退瞬间该发现笺仍停在待答（笺 {cert['笺号']} 态="
        f"{笺行['态'] if 笺行 else '缺失'}）", checks)
    flip = gate.翻砍半证(cert["证号"], "下")
    _ok(flip["当前"]["证号"] == cert["证号"] and flip["总数"] >= rnd,
        f"翻证可定位当前证（第 {flip['序号']}/{flip['总数']} 张）", checks)

    # 邻指纹对照（构造段乙/机邻票）
    cmp = gate.邻指纹对照(cert["证号"])
    print(f"  邻票判定：{cmp['判定']}")
    _ok(cmp["可抬本段"] is False, "邻指纹票对照结论=抬不起本段", checks)

    # 邻票强清：必须整拒，且残态不动
    邻票 = cmp["邻票"]["票据指纹"]
    try:
        gate.清残回滚(证号=cert["证号"], 票据指纹=邻票)
        _ok(False, "邻指纹票强清应被拒绝", checks)
    except gate.砍半闸错 as e:
        _ok(e.错码.startswith(gate.码前缀),
            f"邻票强清被整拒，错码={e.错码}（前缀 {gate.码前缀}）", checks)
    after_bad = gate.醒后核残()
    _ok(any(r.get("证号") == cert["证号"] for r in after_bad["残"]),
        "邻票被拒后本段残牒仍在、零写入", checks)

    # 本票清残（权威轴 A：租牒本活行清残当家）
    clean = gate.清残回滚(证号=cert["证号"])
    _ok(clean["ok"] and clean["清牒数"] == 1,
        f"本票清残作废活牒 1 张（实际清牒 {clean['清牒数']}）", checks)
    c2 = gate.取砍半证(cert["证号"])
    _ok(c2["证态"] == "清" and c2["清牒数"] == 1,
        f"砍半证同事务结清：证态={c2['证态']}，清牒数={c2['清牒数']}", checks)
    con = gate.连接()
    牒态 = con.execute("SELECT 态 FROM 租牒本 WHERE 牒号=?", (cert["牒号"],)).fetchone()["态"]
    笺态 = con.execute("SELECT 态 FROM 发现笺 WHERE 笺号=?", (cert["笺号"],)).fetchone()["态"]
    con.close()
    _ok(牒态 == gate.牒态_砍, f"残牒 {cert['牒号']} 已置「砍」不再算活（态={牒态}）", checks)
    _ok(笺态 == "待", f"关联发现笺 {cert['笺号']} 归回待答（态={笺态}）", checks)

    # 清残后再签必须绿
    rs = gate.闸内签发()
    _ok(rs.get("ok") is True, f"清残后再签绿：{rs.get('牒号') or rs}", checks)
    览 = gate.醒后核残()
    _ok(览["牒活"] >= 1 and 览["笺态"]["答"] >= rnd,
        f"再签后账平：牒活={览['牒活']}，笺态={览['笺态']}", checks)
    return cert


def run_collision(gate, workdir: Path, checks: list[str]) -> None:
    print("\n===== 双线程签发中途对撞：同窗真并发必须失败闭 =====")
    cg = _load_gate(workdir)  # 切换到独立对撞库
    cg.初始化库()
    cg.演练备种(段号="段甲", 主机指纹="机甲")
    barrier = threading.Barrier(2)
    results: list[dict] = []

    def worker() -> None:
        barrier.wait()
        results.append(cg.闸内签发())

    threads = [threading.Thread(target=worker, name=f"签发对撞-{i}") for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    oks = [r for r in results if r.get("ok")]
    bads = [r for r in results if not r.get("ok")]
    _ok(len(results) == 2, "两个线程都返回", checks)
    _ok(len(oks) == 1 and len(bads) == 1,
        f"一胜一整拒（胜 {len(oks)} / 拒 {len(bads)}）", checks)
    if bads:
        _ok(str(bads[0].get("错码", "")).startswith("砍半"),
            f"对撞输家错码带砍半前缀：{bads[0].get('错码')}", checks)
    rep = cg.醒后核残()
    _ok(rep["牒活"] == 1 and rep["笺态"]["答"] == 1,
        f"对撞后账不花：牒活={rep['牒活']}（应 1），答笺={rep['笺态']['答']}（应 1）", checks)
    con = cg.连接()
    活行数 = con.execute("SELECT COUNT(*) c FROM 租牒本 WHERE 态='活'").fetchone()["c"]
    con.close()
    _ok(活行数 == 1, f"租牒本活行恰 1 行（实际 {活行数}），输家零写入", checks)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--child", action="store_true", help="子进程杀程模式")
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    if args.child:
        if not args.workdir:
            print("--child 需要 --workdir", file=sys.stderr)
            return 2
        return run_child(args.workdir, args.round)

    workdir = Path(args.workdir) if args.workdir else Path(
        tempfile.mkdtemp(prefix="leasepin-双杀-"))
    workdir.mkdir(parents=True, exist_ok=True)
    print(f"签发中途双杀演练；工作目录：{workdir}")
    checks: list[str] = []
    gate = _load_gate(workdir)

    for rnd in (1, 2):
        proc = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()),
             "--child", "--workdir", str(workdir), "--round", str(rnd)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            out, _ = proc.communicate(timeout=90)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate()
            _ok(False, f"第{rnd}轮子进程超时", checks)
            print(out)
            return 1
        print(f"--- 第{rnd}轮杀程子进程输出（returncode={proc.returncode}）---")
        print(out.strip())
        _ok(proc.returncode == -9,
            f"第{rnd}轮签发进程被 SIGKILL 中途击杀（returncode={proc.returncode}，期望 -9）",
            checks)
        try:
            _一轮恢复(gate, rnd, checks)
        except AssertionError as e:
            print(f"\n双杀演练在第{rnd}轮验收失败：{e}", file=sys.stderr)
            return 1

    # 导出砍半世代（两代同屏：世代+笺号+证号+段号）
    export_path = REPO / "exports" / "砍半世代.json"
    payload = gate.导出砍半世代(export_path)
    册 = payload["世代册"]
    _ok(payload["最新砍半世代"] == 2 and len(册) == 2,
        f"导出砍半世代 2 代（最新={payload['最新砍半世代']}，册长={len(册)}）", checks)
    for row in 册:
        _ok(bool(row["砍半世代"] is not None and row["笺号"] and row["证号"] and row["段号"]),
            f"世代册同屏四列：世代{row['砍半世代']} / {row['笺号']} / {row['证号']} / {row['段号']}",
            checks)
        _ok(row["证态"] == "清", f"导出第{row['砍半世代']}代证态=清（实际 {row['证态']}）", checks)
    print(f"\n[导出] 砍半世代册 → {export_path}")
    print(json.dumps(payload, ensure_ascii=False, indent=2))

    collide_dir = workdir.parent / (workdir.name + "-对撞")
    collide_dir.mkdir(parents=True, exist_ok=True)
    try:
        run_collision(gate, collide_dir, checks)
    except AssertionError as e:
        print(f"\n对撞验收失败：{e}", file=sys.stderr)
        return 1

    passed = sum(1 for s, _ in checks if s == "PASS")
    print(f"\n===== 签发中途双杀全部通过：{passed}/{len(checks)} 项 =====")
    if not args.keep:
        print(f"（工作目录保留在 {workdir}，可用 --keep 显式保留提示；临时目录系统可回收）")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as e:
        print(f"FAIL: {e}", file=sys.stderr)
        sys.exit(1)
