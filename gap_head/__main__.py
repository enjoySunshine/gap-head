"""支持 ``python3 -m gap_head`` 调用 CLI。"""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
