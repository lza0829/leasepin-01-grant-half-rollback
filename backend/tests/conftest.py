"""验收袋共享夹具：每个用例独立临时数据目录，中文环境变量经 monkeypatch 注入。"""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


@pytest.fixture
def 闸_env(tmp_path, monkeypatch):
    数据目录 = tmp_path / "db"
    数据目录.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("数据目录", str(数据目录))
    # 夹具袋回落仓库 /workspace/fixtures（gate 按模块路径自行定位）

    from app import service
    from app.modules.发址砍半回滚 import grant_half_gate as gate

    gate.初始化库()

    env = types.SimpleNamespace(
        tmp=tmp_path,
        db_dir=数据目录,
        gate=gate,
        service=service,
        开袋=lambda 袋名: gate.装载袋(袋名, 目标目录=数据目录),
    )
    return env
