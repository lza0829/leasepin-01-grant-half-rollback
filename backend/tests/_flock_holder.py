"""跨进程 flock 持闸占位进程（仅 tests/test_同窗并发对撞.py 以子进程调用）。

用法：python _flock_holder.py <数据目录> [持闸秒数]
进入 grant_half_gate.闸临界(阻塞=True) 后打印 HOLDING 并保持，
供父测试在持闸期间发起非阻塞签发、验证跨进程失败闭。
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

数据目录 = Path(sys.argv[1])
持秒 = float(sys.argv[2]) if len(sys.argv) > 2 else 4.0
os.environ["数据目录"] = str(数据目录)

from app.modules.发址砍半回滚 import grant_half_gate as gate  # noqa: E402

with gate.闸临界(阻塞=True):
    print("HOLDING", flush=True)
    time.sleep(持秒)

print("RELEASED", flush=True)
