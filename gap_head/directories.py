"""收包目录与播放目录（两个目录，职责分开）。

目录布局（路径均可通过参数覆盖）::

    <recv_dir>/                 收包目录：包以文件形式按到达顺序落下
        0001.json               单个包：{"start": 0, "end": 40, "char": "甲"}
        0002.jsonl              每行一个包
        0003.txt                文本行："40 80 丙" / "40,80,丙" / "40-80 丙"
        .gap-head/              增量收包时记录已处理文件的签名

    <play_dir>/                 播放目录：只暴露从 0 接上的那一段
        head                    播放头整数（如 "40" / "120"）
        stream.txt              连续前缀拼成的字符串（0..head-1 的字）
        cells.json              {"0": "甲", ...}，只含可播放前缀；
                                不在表里的点按空字符串读出

收包目录按 ``(mtime_ns, 文件名)`` 排序，保证“按到达顺序”；
同一刻落下的文件用文件名兜底，因此 ``001.json``、``002.json``
这样的命名天然对应到达先后。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .model import Packet
from .player import Player
from .stream import Stream

PACKET_SUFFIXES = {".json", ".jsonl", ".txt", ".packet", ".csv", ".log"}
STATE_DIRNAME = ".gap-head"
STATE_FILENAME = "ingested.json"

HEAD_FILENAME = "head"
STREAM_FILENAME = "stream.txt"
CELLS_FILENAME = "cells.json"


@dataclass(frozen=True)
class PacketFile:
    """收包目录里的一个包文件及其解析结果。"""

    path: Path
    signature: tuple[int, int]  # (size, mtime_ns)
    packets: tuple[Packet, ...]


def read_packets_file(path: str | os.PathLike[str]) -> list[Packet]:
    """读取一个包文件，返回其中按文档顺序排列的包。"""
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    text = file_path.read_text(encoding="utf-8")

    if suffix == ".json":
        data = json.loads(text)
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise ValueError(
                f"{file_path}: JSON packet file must be a packet object "
                "or a list of packet objects"
            )
        return [Packet.from_dict(item) for item in data]

    if suffix == ".jsonl":
        packets: list[Packet] = []
        for line_no, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{file_path}:{line_no}: invalid JSONL packet") from exc
            if not isinstance(obj, dict):
                raise ValueError(
                    f"{file_path}:{line_no}: JSONL line must be a packet object"
                )
            packets.append(Packet.from_dict(obj))
        return packets

    # .txt / .packet / .csv / .log 及未知后缀：按行解析文本包描述。
    packets = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            packets.append(Packet.parse_line(line))
        except ValueError as exc:
            raise ValueError(f"{file_path}:{line_no}: {exc}") from exc
    return packets


class ReceiveDirectory:
    """收包目录：扫描并按到达顺序读出包文件。"""

    def __init__(self, path: str | os.PathLike[str] = "recv") -> None:
        self.path = Path(path)

    def ensure(self) -> Path:
        self.path.mkdir(parents=True, exist_ok=True)
        return self.path

    def list_files(self) -> list[Path]:
        """列出全部包文件，按到达顺序（mtime  then 名字）排序。"""
        if not self.path.exists():
            return []
        files = [
            entry
            for entry in self.path.iterdir()
            if entry.is_file() and entry.suffix.lower() in PACKET_SUFFIXES
        ]
        files.sort(key=lambda p: (p.stat().st_mtime_ns, p.name))
        return files

    def read_file(self, path: Path) -> PacketFile:
        stat = path.stat()
        packets = tuple(read_packets_file(path))
        return PacketFile(
            path=path,
            signature=(stat.st_size, stat.st_mtime_ns),
            packets=packets,
        )

    def scan(self) -> list[PacketFile]:
        """扫描目录，返回带签名的包文件列表（到达顺序）。"""
        return [self.read_file(path) for path in self.list_files()]

    def iter_packets(self):
        """按到达顺序逐个产出包里的 :class:`Packet`。"""
        for packet_file in self.scan():
            yield from packet_file.packets

    # -- 增量状态（供 watch 使用） -------------------------------------
    def _state_path(self) -> Path:
        return self.path / STATE_DIRNAME / STATE_FILENAME

    def load_state(self) -> dict[str, list[int]]:
        state_path = self._state_path()
        if not state_path.exists():
            return {}
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
        return data if isinstance(data, dict) else {}

    def save_state(self, state: dict[str, list[int]]) -> None:
        state_path = self._state_path()
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )


class PlaybackDirectory:
    """播放目录：把播放侧视图落盘，供播放器/外部读取。"""

    def __init__(self, path: str | os.PathLike[str] = "play") -> None:
        self.path = Path(path)

    def ensure(self) -> Path:
        self.path.mkdir(parents=True, exist_ok=True)
        return self.path

    def publish(self, player: Player) -> int:
        """把当前播放视图写到目录，返回播放头。"""
        self.ensure()
        head = player.head
        (self.path / HEAD_FILENAME).write_text(f"{head}\n", encoding="utf-8")
        (self.path / STREAM_FILENAME).write_text(player.stream(), encoding="utf-8")
        cells = {str(index): player.read(index) for index in range(head)}
        (self.path / CELLS_FILENAME).write_text(
            json.dumps(cells, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        return head

    def read_head(self) -> int:
        """从 ``head`` 文件读播放头；文件不存在时视为 0。"""
        head_path = self.path / HEAD_FILENAME
        if not head_path.exists():
            return 0
        return int(head_path.read_text(encoding="utf-8").strip())

    def read(self, index: int) -> str:
        """按播放目录的落盘视图点读；不在连续前缀里的点返回 ``""``。"""
        cells_path = self.path / CELLS_FILENAME
        if cells_path.exists():
            try:
                cells = json.loads(cells_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                cells = {}
            if isinstance(cells, dict):
                value = cells.get(str(index), "")
                return value if isinstance(value, str) else ""
        return ""

    def stream_text(self) -> str:
        stream_path = self.path / STREAM_FILENAME
        if not stream_path.exists():
            return ""
        return stream_path.read_text(encoding="utf-8")


class DirectoryPair:
    """一对目录：``recv_dir`` 收包，``play_dir`` 播放。"""

    def __init__(
        self,
        recv_dir: str | os.PathLike[str] = "recv",
        play_dir: str | os.PathLike[str] = "play",
    ) -> None:
        self.recv = ReceiveDirectory(recv_dir)
        self.play = PlaybackDirectory(play_dir)

    def load_stream(self) -> Stream:
        """从收包目录按到达顺序重建一路全新的流。"""
        stream = Stream()
        for packet in self.recv.iter_packets():
            stream.add_packet(packet)
        return stream

    def sync(self) -> tuple[Stream, int]:
        """全量重建收包 -> 刷新播放目录，返回 ``(流, 播放头)``。"""
        stream = self.load_stream()
        head = self.play.publish(stream.player)
        return stream, head

    def publish(self, stream: Stream) -> int:
        """把给定流的播放视图刷新到播放目录。"""
        return self.play.publish(stream.player)

    def ingest_new(self, stream: Stream, seen: Optional[dict[str, tuple[int, int]]] = None):
        """把收包目录里尚未处理（或签名变化）的文件增量喂给 ``stream``。

        ``seen`` 是 ``{文件名: (size, mtime_ns)}`` 状态，由调用方持有
        （watch 循环里常驻）。返回本次是否有新包被收。
        """
        if seen is None:
            seen = {}
        changed = False
        for packet_file in self.recv.scan():
            key = packet_file.path.name
            if seen.get(key) == packet_file.signature:
                continue
            for packet in packet_file.packets:
                stream.add_packet(packet)
            seen[key] = packet_file.signature
            changed = True
        return changed
