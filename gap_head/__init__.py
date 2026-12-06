"""gap-head：晚到声音包的“从 0 连续接上才播放”缓冲。

核心语义（与题面逐条对应）：

* 每个包 ``Packet(start, end, char)`` 把 ``char`` 写到半开区间
  ``[start, end)``；结束点 ``end`` 那一格不被本包写入；
* 收包侧 :class:`ReceiveBuffer` 按到达顺序保存，重叠格先到的字生效；
* 播放侧 :class:`Player` 只放行从采样点 0 连续接上的前缀
  ``[0, head)``，播放头 ``head`` 是第一个空格的位置；
* 前缀之外（空洞前方未补、后到的包）点读一律得到空字符串 ``""``；
* 补上中间空洞后，``head`` 会跳过空洞继续推进，把早已到达的
  后续包一起放出。

两条目录的文件系统形态见 :mod:`gap_head.directories`，
题面全部断言的可执行版本见 :mod:`gap_head.scenarios`。
"""

from __future__ import annotations

from .directories import (
    DirectoryPair,
    PacketFile,
    PlaybackDirectory,
    ReceiveDirectory,
    read_packets_file,
)
from .model import Packet
from .player import Player
from .receiver import ReceiveBuffer, contiguous_head
from .scenarios import (
    collect_checks,
    route_duplicate_same_start,
    route_main,
    route_main_filled,
    route_short_fill,
    run_all,
)
from .stream import Channel, GapHead, GapHeadStream, Route, Stream

__version__ = "0.1.0"

__all__ = [
    # 模型
    "Packet",
    # 收包侧
    "ReceiveBuffer",
    "Receiver",
    "RecvBuffer",
    "ReceiveStore",
    "contiguous_head",
    # 播放侧
    "Player",
    "Playback",
    "PlaybackPlayer",
    # 一路流（收包+播放成对）
    "Stream",
    "Route",
    "Channel",
    "GapHead",
    "GapHeadStream",
    "GapHeadBuffer",
    # 两个目录
    "DirectoryPair",
    "ReceiveDirectory",
    "PlaybackDirectory",
    "PacketFile",
    "read_packets_file",
    # 题面场景与验收
    "run_all",
    "collect_checks",
    "route_main",
    "route_main_filled",
    "route_short_fill",
    "route_duplicate_same_start",
    # 便捷函数
    "new_stream",
    "receive_packet",
    "read_sample",
    "playhead",
]

# -- 常用别名（贴近题面/不同测试习惯的命名） -----------------------------
Receiver = ReceiveBuffer
RecvBuffer = ReceiveBuffer
ReceiveStore = ReceiveBuffer
Playback = Player
PlaybackPlayer = Player
GapHeadBuffer = Stream


def new_stream() -> Stream:
    """新建一路从空播放重新收包的流。"""
    return Stream()


def receive_packet(stream: Stream, start: int, end: int, char: str) -> Packet:
    """在指定流上收一个包的函数式入口。"""
    return stream.receive(start, end, char)


def read_sample(stream: Stream, index: int) -> str:
    """按播放规则读一个采样点（前缀内为字，否则 ``""``）。"""
    return stream.read(index)


def playhead(stream: Stream) -> int:
    """取一路流的播放头。"""
    return stream.head
