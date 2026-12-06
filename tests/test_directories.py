"""两个目录（收包目录 / 播放目录）与 CLI 的端到端测试。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gap_head import Stream  # noqa: E402
from gap_head.directories import (  # noqa: E402
    CELLS_FILENAME,
    HEAD_FILENAME,
    STREAM_FILENAME,
    DirectoryPair,
    PlaybackDirectory,
    ReceiveDirectory,
)


def write_packet(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


class TestDirectoryPair(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.recv = self.root / "recv"
        self.play = self.root / "play"
        self.recv.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_full_two_directory_flow_matches_spec(self) -> None:
        # 按到达顺序落下三个包文件：甲、乙、丙（丙最后补 40–80）。
        write_packet(self.recv / "001-jia.json", {"start": 0, "end": 40, "char": "甲"})
        write_packet(self.recv / "002-yi.json", {"start": 80, "end": 120, "char": "乙"})
        (self.recv / "003-bing.txt").write_text("40 80 丙\n", encoding="utf-8")

        pair = DirectoryPair(self.recv, self.play)
        stream, head = pair.sync()

        self.assertEqual(len(stream.receiver), 3)
        self.assertEqual(head, 120)

        # 播放目录落盘的播放头。
        self.assertEqual((self.play / HEAD_FILENAME).read_text(encoding="utf-8"), "120\n")
        # 连续前缀字符串：40 甲 + 40 丙 + 40 乙。
        self.assertEqual(
            (self.play / STREAM_FILENAME).read_text(encoding="utf-8"),
            "甲" * 40 + "丙" * 40 + "乙" * 40,
        )
        cells = json.loads((self.play / CELLS_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(cells["20"], "甲")
        self.assertEqual(cells["39"], "甲")
        self.assertEqual(cells["40"], "丙")
        self.assertEqual(cells["79"], "丙")
        self.assertEqual(cells["80"], "乙")
        self.assertEqual(cells["100"], "乙")
        self.assertEqual(cells["119"], "乙")
        self.assertNotIn("120", cells)  # 结束点 / 前沿之外不进播放视图

        # 通过播放目录对象做点读：前缀外一律空字符串。
        playback = PlaybackDirectory(self.play)
        self.assertEqual(playback.read_head(), 120)
        self.assertEqual(playback.read(100), "乙")
        self.assertEqual(playback.read(120), "")
        self.assertEqual(playback.read(999), "")

    def test_hole_keeps_later_packets_empty_in_play_dir(self) -> None:
        write_packet(self.recv / "a.json", {"start": 0, "end": 40, "char": "甲"})
        (self.recv / "b.jsonl").write_text(
            '{"start": 80, "end": 120, "char": "乙"}\n', encoding="utf-8"
        )

        pair = DirectoryPair(self.recv, self.play)
        _, head = pair.sync()
        self.assertEqual(head, 40)

        playback = PlaybackDirectory(self.play)
        self.assertEqual(playback.read(20), "甲")
        self.assertEqual(playback.read(40), "")
        self.assertEqual(playback.read(100), "")  # 空洞在前，后到的乙读空
        cells = json.loads((self.play / CELLS_FILENAME).read_text(encoding="utf-8"))
        self.assertEqual(set(cells), {str(i) for i in range(40)})

        # 补上丙之后重新同步，播放目录前进到 120。
        (self.recv / "c.txt").write_text("40,80,丙\n", encoding="utf-8")
        _, head = pair.sync()
        self.assertEqual(head, 120)
        self.assertEqual(PlaybackDirectory(self.play).read(100), "乙")

    def test_chinese_key_packet_and_line_formats(self) -> None:
        (self.recv / "zh.json").write_text(
            json.dumps({"起点": 40, "结束点": 70, "字": "丙"}, ensure_ascii=False),
            encoding="utf-8",
        )
        (self.recv / "dup.txt").write_text("0-40 甲\n0 40 丁\n", encoding="utf-8")
        pair = DirectoryPair(self.recv, self.play)
        stream, head = pair.sync()
        # 中文键的丙 [40,70) + 文本里甲 [0,40) 与丁 [0,40)（甲先）。
        self.assertEqual(head, 70)
        self.assertEqual(stream.read(20), "甲")
        self.assertEqual(stream.read(69), "丙")
        self.assertEqual(stream.read(70), "")

    def test_incremental_ingest_new_files(self) -> None:
        pair = DirectoryPair(self.recv, self.play)
        stream = Stream()
        seen: dict = {}

        write_packet(self.recv / "1.json", {"start": 0, "end": 40, "char": "甲"})
        self.assertTrue(pair.ingest_new(stream, seen))
        self.assertEqual(stream.head, 40)
        self.assertFalse(pair.ingest_new(stream, seen))  # 无变化

        write_packet(self.recv / "2.json", {"start": 80, "end": 120, "char": "乙"})
        self.assertTrue(pair.ingest_new(stream, seen))
        self.assertEqual(stream.head, 40)  # 空洞仍在
        pair.publish(stream)
        self.assertEqual(PlaybackDirectory(self.play).read(100), "")

        (self.recv / "3.json").write_text(
            json.dumps({"start": 40, "end": 80, "char": "丙"}), encoding="utf-8"
        )
        pair.ingest_new(stream, seen)
        pair.publish(stream)
        self.assertEqual(stream.head, 120)
        self.assertEqual(PlaybackDirectory(self.play).read(100), "乙")

    def test_receive_directory_missing_is_empty(self) -> None:
        recv = ReceiveDirectory(self.root / "does-not-exist")
        self.assertEqual(recv.list_files(), [])
        self.assertEqual(list(recv.iter_packets()), [])


class TestEntrypoints(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, *args],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_check_scenarios_script_exits_zero(self) -> None:
        result = self._run("scripts/check_scenarios.py")
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("全部落到题面要求的结果", result.stdout)

    def test_module_demo_exits_zero(self) -> None:
        result = self._run("-m", "gap_head", "demo")
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("合计", result.stdout)

    def test_root_main_exits_zero(self) -> None:
        result = self._run("main.py")
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_cli_ingest_and_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recv, play = root / "recv", root / "play"
            recv.mkdir()
            (recv / "p.json").write_text(
                json.dumps({"start": 0, "end": 40, "char": "甲"}, ensure_ascii=False),
                encoding="utf-8",
            )
            ing = self._run(
                "-m", "gap_head", "ingest", "--recv", str(recv), "--play", str(play)
            )
            self.assertEqual(ing.returncode, 0, msg=ing.stdout + ing.stderr)
            q_head = self._run("-m", "gap_head", "query", "--play", str(play), "--head")
            self.assertEqual(q_head.returncode, 0, msg=q_head.stderr)
            self.assertEqual(q_head.stdout.strip(), "40")
            q_at = self._run(
                "-m", "gap_head", "query", "--play", str(play), "--at", "20"
            )
            self.assertEqual(q_at.returncode, 0, msg=q_at.stderr)
            self.assertIn("'甲'", q_at.stdout)
            q_blocked = self._run(
                "-m", "gap_head", "query", "--play", str(play), "--at", "40"
            )
            self.assertIn("''", q_blocked.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
