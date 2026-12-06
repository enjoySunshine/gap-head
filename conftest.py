"""Pytest bootstrap: 保证无论从哪个目录启动 pytest，都能导入仓库里的
``gap_head`` 包（本仓库零第三方依赖，测试也可以直接用
``python3 -m unittest discover -s tests`` 运行）。"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
