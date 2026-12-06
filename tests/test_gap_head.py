"""gap-head 核心语义测试：逐条对应题面给出的结果。

运行：``python3 -m unittest discover -s tests -v``
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gap_head import Packet, Player, ReceiveBuffer, Stream, contiguous_head
from gap_head.scenarios import (
    collect_checks,
    route_duplicate_same_start,
    route_main,
    route_main_filled,
    route_short_fill,
)


class TestPromptSpec(unittest.TestCase):
    """题面正文里写明的每一个取值。"""

    def test_all_collected_checks_pass(self) -> None:
        failed = [
            f"[{c.group}] {c.name}: {c.actual!r} != {c.expected!r}"
            for c in collect_checks()
            if not c.ok
        ]
        self.assertEqual(failed, [])

    def test_route1_before_gap_filled(self) -> None:
        # 先到的甲从 0 覆盖到 40；后到的乙从 80 覆盖到 120。
        s = route_main()
        self.assertIsInstance(s, Stream)
        self.assertEqual(s.read(20), "甲")
        self.assertEqual(s.read(39), "甲")
        self.assertEqual(s.read(40), "")  # 甲的结束点那一格空着
        self.assertEqual(s.read(100), "")  # 前面有 40..79 的空洞
        self.assertEqual(s.head, 40)

    def test_route1_after_filling_40_to_80(self) -> None:
        # 补上的丙从 40 覆盖到 80；播放头把已到的乙一起放到 120。
        s = route_main_filled()
        self.assertEqual(s.read(40), "丙")
        self.assertEqual(s.read(79), "丙")
        self.assertEqual(s.read(80), "乙")
        self.assertEqual(s.read(100), "乙")
        self.assertEqual(s.read(119), "乙")
        self.assertEqual(s.read(120), "")  # 乙的结束点空着
        self.assertEqual(s.head, 120)

    def test_closing_statement_head_is_120(self) -> None:
        self.assertEqual(route_main_filled().head, 120)

    def test_route2_short_fill_to_70(self) -> None:
        # 另一路：甲 0-40、乙 80-120、丙 40-70。
        s = route_short_fill()
        self.assertEqual(s.head, 70)
        self.assertEqual(s.read(69), "丙")
        self.assertEqual(s.read(70), "")
        self.assertEqual(s.read(100), "")  # 70..79 仍是空洞

    def test_route3_duplicate_same_start_first_wins(self) -> None:
        # 甲 0-40 先到；同起点的丁 0-40 后到。
        s = route_duplicate_same_start()
        self.assertEqual(s.read(20), "甲")
        self.assertEqual(s.head, 40)

    def test_each_route_starts_empty_and_independent(self) -> None:
        a = route_main()
        b = route_short_fill()
        c = route_duplicate_same_start()
        self.assertEqual(a.head, 40)
        self.assertEqual(b.head, 70)
        self.assertEqual(c.head, 40)
        # 在一路补洞不影响其他路。
        a.receive(40, 80, "丙")
        self.assertEqual(a.head, 120)
        self.assertEqual(b.head, 70)
        self.assertEqual(c.read(20), "甲")


class TestReceiveVsPlaybackLayers(unittest.TestCase):
    """收包侧存得到，播放侧未必读得出——两个目录的分层。"""

    def test_late_packet_stored_but_hidden_behind_gap(self) -> None:
        buf = ReceiveBuffer()
        buf.receive(0, 40, "甲")
        buf.receive(80, 120, "乙")
        player = Player(buf)

        # 收包目录里乙确实在采样点 100。
        self.assertEqual(buf.raw_at(100), "乙")
        self.assertIsNone(buf.raw_at(40))
        # 播放目录里同一格读出来是空字符串，播放头停在 40。
        self.assertEqual(player.read(100), "")
        self.assertEqual(player.head, 40)

        # 补洞后同一播放器视角自动放行。
        buf.receive(40, 80, "丙")
        self.assertEqual(player.head, 120)
        self.assertEqual(player.read(100), "乙")

    def test_stream_prefix_string(self) -> None:
        s = route_main_filled()
        self.assertEqual(s.stream(), "甲" * 40 + "丙" * 40 + "乙" * 40)
        self.assertEqual(len(s.stream()), 120)

    def test_partial_overlap_first_arrival_wins(self) -> None:
        s = Stream()
        s.receive(0, 10, "甲")
        s.receive(5, 15, "乙")  # 后到，重叠格不覆盖
        self.assertEqual(s.read(4), "甲")
        self.assertEqual(s.read(5), "甲")   # 重叠处保留先到的甲
        self.assertEqual(s.read(9), "甲")
        self.assertEqual(s.read(10), "乙")  # 甲结束点 / 乙起点
        self.assertEqual(s.read(14), "乙")
        self.assertEqual(s.read(15), "")
        self.assertEqual(s.head, 15)


class TestHeadProgression(unittest.TestCase):
    def test_fill_gap_in_two_steps(self) -> None:
        s = Stream()
        s.receive(0, 40, "甲")
        s.receive(80, 120, "乙")
        self.assertEqual(s.head, 40)
        self.assertEqual(s.read(100), "")

        s.receive(40, 60, "丙")  # 只补一半
        self.assertEqual(s.head, 60)
        self.assertEqual(s.read(59), "丙")
        self.assertEqual(s.read(60), "")
        self.assertEqual(s.read(100), "")  # 60..79 仍空

        s.receive(60, 80, "丁")  # 补齐
        self.assertEqual(s.head, 120)  # 一次跳过整个残余空洞
        self.assertEqual(s.read(100), "乙")
        self.assertEqual(s.read(79), "丁")

    def test_arrival_order_does_not_change_head_or_chars(self) -> None:
        orders = [
            [("甲", 0, 40), ("丙", 40, 80), ("乙", 80, 120)],
            [("乙", 80, 120), ("甲", 0, 40), ("丙", 40, 80)],
            [("丙", 40, 80), ("乙", 80, 120), ("甲", 0, 40)],
        ]
        for order in orders:
            s = Stream()
            for char, start, end in order:
                s.receive(start, end, char)
            self.assertEqual(s.head, 120, order)
            self.assertEqual(s.read(20), "甲", order)
            self.assertEqual(s.read(60), "丙", order)
            self.assertEqual(s.read(100), "乙", order)

    def test_no_packet_at_zero_head_is_zero(self) -> None:
        s = Stream()
        s.receive(80, 120, "乙")
        self.assertEqual(s.head, 0)
        self.assertEqual(s.read(0), "")
        self.assertEqual(s.read(100), "")

    def test_zero_length_packet_is_noop(self) -> None:
        buf = ReceiveBuffer()
        buf.receive(0, 0, "甲")
        self.assertEqual(contiguous_head(buf.packets), 0)
        buf.receive(0, 5, "甲")
        self.assertEqual(buf.head, 5)


class TestPacketParsingAndValidation(unittest.TestCase):
    def test_parse_line_formats(self) -> None:
        self.assertEqual(Packet.parse_line("0 40 甲"), Packet(0, 40, "甲"))
        self.assertEqual(Packet.parse_line("0,40,甲"), Packet(0, 40, "甲"))
        self.assertEqual(Packet.parse_line("0，40，甲"), Packet(0, 40, "甲"))
        self.assertEqual(Packet.parse_line("80-120 乙"), Packet(80, 120, "乙"))
        self.assertEqual(Packet.parse_line("40-80:丙"), Packet(40, 80, "丙"))
        self.assertEqual(Packet.parse_line("40–80=丁"), Packet(40, 80, "丁"))

    def test_from_dict_chinese_keys(self) -> None:
        p = Packet.from_dict({"起点": 40, "结束点": 80, "字": "丙"})
        self.assertEqual((p.start, p.end, p.char), (40, 80, "丙"))

    def test_validation(self) -> None:
        with self.assertRaises(ValueError):
            Packet(-1, 10, "甲")
        with self.assertRaises(ValueError):
            Packet(10, 5, "甲")
        with self.assertRaises(ValueError):
            Packet(0, 10, "")
        with self.assertRaises(TypeError):
            Packet(0, 10, "x".encode())  # type: ignore[arg-type]

    def test_player_rejects_non_int_index(self) -> None:
        player = Player(ReceiveBuffer())
        with self.assertRaises(TypeError):
            player.read("20")  # type: ignore[arg-type]

    def test_negative_index_reads_empty(self) -> None:
        s = route_main_filled()
        self.assertEqual(s.read(-1), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
