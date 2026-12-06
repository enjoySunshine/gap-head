#!/usr/bin/env python3
"""gap-head 的 solution 入口（与 main.py 同一实现）。

库的核心 API 从 :mod:`gap_head` 导入，例如::

    from gap_head import Stream

    route = Stream()
    route.receive(0, 40, "甲")
    route.receive(80, 120, "乙")
    assert route.head == 40
    assert route.read(100) == ""
    route.receive(40, 80, "丙")
    assert route.head == 120
    assert route.read(100) == "乙"

直接运行本文件会跑题面的全部验收检查。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gap_head import *  # noqa: F401,F403,E402
from gap_head.scenarios import run_all  # noqa: E402


def solve() -> bool:
    """执行题面全部场景；返回是否全部通过。"""
    return run_all(verbose=True)


if __name__ == "__main__":
    raise SystemExit(0 if solve() else 1)
