"""附加验收：test_同窗并发对撞.py

任务书硬要求「同窗真并发必须失败闭，双线程签发中途对撞也须整拒」。
本文件补两层自动验收（双杀脚本 scripts/签发中途双杀.py 另做真实
SIGKILL 子进程 + 双线程对撞演练）：
  1. 同进程双线程 Barrier 同发：非阻塞进程闸 + BEGIN IMMEDIATE 下
     恰好一胜一整拒，输家错码带「砍半」前缀，租牒本活行恰 1、账不花；
  2. 跨进程 flock：另一进程持闸临界时，本进程签发被 NB flock 整拒
     （砍半并发对撞）；持闸进程退出后闸释放，再签转绿 —— 失败闭但不楔死。
"""

from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
持闸脚本 = Path(__file__).resolve().parent / "_flock_holder.py"


def test_双线程Barrier对撞一胜一拒零花账(闸_env):
    env = 闸_env
    gate = env.gate
    gate.演练备种(段号="段甲", 主机指纹="机甲")

    barrier = threading.Barrier(2)
    results: list[dict] = []

    def worker() -> None:
        barrier.wait()
        results.append(gate.闸内签发())

    threads = [threading.Thread(target=worker, name=f"对撞-{i}") for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert len(results) == 2
    oks = [r for r in results if r.get("ok")]
    bads = [r for r in results if not r.get("ok")]
    assert len(oks) == 1 and len(bads) == 1, results
    assert bads[0]["错码"].startswith(gate.码前缀)
    assert "对撞" in bads[0]["错码"] or "对撞" in bads[0].get("原因", "")

    rep = gate.醒后核残()
    assert rep["牒活"] == 1
    assert rep["笺态"] == {"待": 0, "答": 1}
    con = gate.连接()
    try:
        活行数 = con.execute(
            "SELECT COUNT(*) c FROM 租牒本 WHERE 态='活'").fetchone()["c"]
        总行 = con.execute("SELECT COUNT(*) c FROM 租牒本").fetchone()["c"]
        答行数 = con.execute(
            "SELECT COUNT(*) c FROM 发现笺 WHERE 态='答'").fetchone()["c"]
    finally:
        con.close()
    assert 活行数 == 1 and 总行 == 1 and 答行数 == 1  # 输家零写入


def test_跨进程flock持闸时签发整拒_释放后转绿(闸_env):
    env = 闸_env
    gate = env.gate
    gate.演练备种(段号="段甲", 主机指纹="机甲")

    # 独立子进程进入闸临界并持 flock 约 4 秒（脚本自行设置 数据目录）
    proc = subprocess.Popen(
        [sys.executable, str(持闸脚本), str(env.db_dir), "4"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        cwd=str(BACKEND),
    )
    try:
        line = proc.stdout.readline().strip()  # 等到子进程确持 flock
        assert line == "HOLDING", line

        # 父进程同数据目录签发：进程内锁空闲，但跨进程 NB flock 必败
        rs = gate.闸内签发()
        assert rs.get("ok") is False
        assert rs["错码"] == "砍半并发对撞"
        assert rs["码前缀"] == "砍半"

        # 被拒未写：待笺仍在、无新活牒
        rep = gate.醒后核残()
        assert rep["牒活"] == 0 and rep["笺态"] == {"待": 1, "答": 0}

        rc = proc.wait(timeout=15)
        assert rc == 0, proc.stdout.read()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)

    # 持闸进程退出、flock 释放后，同一目录再签必须绿（闸不楔死）
    rs2 = gate.闸内签发()
    assert rs2.get("ok") is True, rs2
    rep2 = gate.醒后核残()
    assert rep2["牒活"] == 1 and rep2["笺态"] == {"待": 0, "答": 1}
