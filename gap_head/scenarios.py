"""题面场景的可执行验收。

把题目里给出的每一个确定结果都编成一条检查，``run_all`` 逐条执行。
任何一条不符都会返回 ``False``，因此 ``python3 scripts/check_scenarios.py``
可以直接作为这道题的验收命令（退出码 0 表示全部落到题面要求的结果）。

每一路都用全新的 :class:`~gap_head.stream.Stream`，对应题面
“下面每一路都从空播放重新收包”。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .stream import Stream

#: 题面里的四个“字”。
JIA = "甲"
YI = "乙"
BING = "丙"
DING = "丁"


def route_main() -> Stream:
    """主线第一阶段：先到甲 [0,40)，后到乙 [80,120)。"""
    route = Stream()
    route.receive(0, 40, JIA)   # 先到的甲，从 0 覆盖到 40
    route.receive(80, 120, YI)  # 后到的乙，从 80 覆盖到 120
    return route


def route_main_filled() -> Stream:
    """主线第二阶段：在主线上补上丙 [40,80)。"""
    route = route_main()
    route.receive(40, 80, BING)  # 补上的丙，从 40 覆盖到 80
    return route


def route_short_fill() -> Stream:
    """另一路：甲 [0,40)、乙 [80,120)，丙只补 [40,70)。"""
    route = Stream()
    route.receive(0, 40, JIA)
    route.receive(80, 120, YI)
    route.receive(40, 70, BING)  # 丙从 40 覆盖到 70（不到 80）
    return route


def route_duplicate_same_start() -> Stream:
    """再开一路：甲 [0,40) 先到，同一起点的丁 [0,40) 后到。"""
    route = Stream()
    route.receive(0, 40, JIA)
    route.receive(0, 40, DING)
    return route


@dataclass(frozen=True)
class Check:
    group: str
    name: str
    actual: Any
    expected: Any

    @property
    def ok(self) -> bool:
        return self.actual == self.expected


def collect_checks() -> list[Check]:
    """按题面顺序收集全部断言（含收包侧/播放侧的分层对照）。"""
    checks: list[Check] = []

    def add(group: str, name: str, actual: Any, expected: Any) -> None:
        checks.append(Check(group, name, actual, expected))

    # -- 路线一（补洞前）：甲 + 乙，空洞留在 40..79 --------------------
    g1 = "路线一 · 甲[0,40) 先到、乙[80,120) 后到（补 40–80 之前）"
    s1 = route_main()
    add(g1, "采样点 20", s1.read(20), JIA)
    add(g1, "采样点 39", s1.read(39), JIA)
    add(g1, "采样点 40（甲的结束点，仍空）", s1.read(40), "")
    add(g1, "采样点 100（乙在空洞后面，播放读空）", s1.read(100), "")
    add(g1, "播放头", s1.head, 40)
    # 分层对照：收包目录里乙确实已经存下，只是播放侧被空洞挡住。
    add(g1 + " · 收包侧原始存储", "收包侧 raw_at(100)", s1.receiver.raw_at(100), YI)
    add(g1 + " · 收包侧原始存储", "收包侧 raw_at(40)", s1.receiver.raw_at(40), None)

    # -- 路线一（补洞后）：丙 [40,80) 接上，乙被一起放出 --------------
    g2 = "路线一 · 补上丙[40,80) 以后（题面要落到的结果）"
    s2 = route_main_filled()
    add(g2, "采样点 40（丙的起点）", s2.read(40), BING)
    add(g2, "采样点 79（丙的最后一格）", s2.read(79), BING)
    add(g2, "采样点 80（丙的结束点 / 乙的起点）", s2.read(80), YI)
    add(g2, "采样点 100（乙）", s2.read(100), YI)
    add(g2, "采样点 119（乙的最后一格）", s2.read(119), YI)
    add(g2, "采样点 120（乙的结束点，仍空）", s2.read(120), "")
    add(g2, "播放头", s2.head, 120)

    # 题面收尾句：推流收到补上的丙时，播放头停在 120。
    add("收尾 · 收到补上的丙时", "播放头", route_main_filled().head, 120)

    # -- 路线二：丙只补到 70，70..79 仍是空洞 --------------------------
    g3 = "路线二 · 甲[0,40)、乙[80,120)、丙[40,70)"
    s3 = route_short_fill()
    add(g3, "播放头", s3.head, 70)
    add(g3, "采样点 69（丙的最后一格）", s3.read(69), BING)
    add(g3, "采样点 70（丙的结束点，仍空）", s3.read(70), "")
    add(g3, "采样点 100（乙在 70–79 空洞之后，仍读空）", s3.read(100), "")

    # -- 路线三：同起点同区间的丁后到，先到的甲不被覆盖 ----------------
    g4 = "路线三 · 甲[0,40) 先到，丁[0,40) 同起点后到"
    s4 = route_duplicate_same_start()
    add(g4, "采样点 20（仍写成甲）", s4.read(20), JIA)
    add(g4, "播放头", s4.head, 40)
    add(g4, "收包侧 raw_at(20)（到达顺序优先）", s4.receiver.raw_at(20), JIA)

    return checks


def run_all(verbose: bool = True) -> bool:
    """执行全部题面检查，打印逐条结果；全部通过返回 ``True``。"""
    checks = collect_checks()
    passed = 0
    failed_checks: list[Check] = []
    current_group: str | None = None

    for check in checks:
        if verbose and check.group != current_group:
            current_group = check.group
            print()
            print(f"【{current_group}】")
        if check.ok:
            passed += 1
            if verbose:
                print(
                    f"  PASS  {check.name}: "
                    f"actual={check.actual!r} expected={check.expected!r}"
                )
        else:
            failed_checks.append(check)
            if verbose:
                print(
                    f"  FAIL  {check.name}: "
                    f"actual={check.actual!r} expected={check.expected!r}"
                )

    total = len(checks)
    print()
    print(f"合计 {passed}/{total} 条检查通过。")
    if failed_checks:
        print(f"失败 {len(failed_checks)} 条：")
        for check in failed_checks:
            print(f"  - [{check.group}] {check.name}")
        return False
    print("全部落到题面要求的结果。")
    return True


def scenario_runners() -> dict[str, Callable[[], Stream]]:
    """供外部脚本/测试按名字取路线路由构造器。"""
    return {
        "main": route_main,
        "main-filled": route_main_filled,
        "short-fill": route_short_fill,
        "duplicate": route_duplicate_same_start,
    }
