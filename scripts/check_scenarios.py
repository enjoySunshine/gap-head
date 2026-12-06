#!/usr/bin/env python3
"""gap-head 题面验收脚本：逐条执行题目给出的全部确定结果。

用法（无需安装任何依赖，Python 3.9+）::

    python3 scripts/check_scenarios.py

退出码 0 表示题面所有断言都成立；否则为 1，并打印失败条目。
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gap_head.scenarios import run_all  # noqa: E402


def main() -> int:
    return 0 if run_all(verbose=True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
