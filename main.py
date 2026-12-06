#!/usr/bin/env python3
"""gap-head 根入口：直接运行即执行题面全部场景断言。

等价于 ``python3 -m gap_head demo`` 与
``python3 scripts/check_scenarios.py``。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 保证“直接运行 /workspace/main.py”时能导入同目录下的 gap_head 包。
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gap_head import (  # noqa: E402
    Packet,
    Player,
    ReceiveBuffer,
    Stream,
    run_all,
)

__all__ = ["Packet", "Player", "ReceiveBuffer", "Stream", "run_all"]


def main() -> int:
    return 0 if run_all(verbose=True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
