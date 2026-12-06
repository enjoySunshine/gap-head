"""收包侧：按到达顺序保存一段段采样点。

收包目录（内存里对应 :class:`ReceiveBuffer`）只负责“存下来”：

* 包按到达顺序追加保存；
* 一个采样点被多个包覆盖时，**先到的字生效**，后到的包不覆盖
  （题面路线四：甲先到、同区间的丁后到，采样点 20 仍是甲）；
* 收包侧可以查到任何已到包覆盖的字——哪怕它前面还有空洞，
  比如甲 ``[0,40)``、乙 ``[80,120)`` 都到了以后，收包侧的
  采样点 100 存的是 ``乙``。

“能不能读出来”是播放侧 :class:`gap_head.player.Player` 的职责。
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Optional

from .model import Packet


def contiguous_head(packets: Iterable[Packet]) -> int:
    """计算播放头：从采样点 0 开始连续接上的最后一格的下一格。

    所有包的写入区间都是半开区间 ``[start, end)``，区间的并集
    决定哪些格子已经接上（与字是谁、是否重叠无关）。把区间排序
    合并后从 0 往前走，遇到第一个 ``start > head`` 的区间就是空洞，
    此时 ``head`` 即第一个空格里的位置；全部接上则返回最远的 end。

    例：

    * 甲 ``[0,40)`` + 乙 ``[80,120)`` -> ``40``；
    * 补上丙 ``[40,80)`` 后 -> ``120``；
    * 丙只补到 ``[40,70)`` -> ``70``。
    """
    intervals = sorted(
        (packet.start, packet.end)
        for packet in packets
        if packet.end > packet.start
    )
    head = 0
    for start, end in intervals:
        if start > head:
            #  head 与本区间之间存在空洞 [head, start)。
            return head
        if end > head:
            head = end
    return head


class ReceiveBuffer:
    """收包缓冲：到达顺序的包列表 + 基于区间的点查与播放头计算。"""

    def __init__(self, packets: Optional[Iterable[Packet]] = None) -> None:
        self._packets: list[Packet] = []
        if packets is not None:
            for packet in packets:
                self.add(packet)

    # -- 收包 -----------------------------------------------------------
    def add(self, packet: Packet) -> Packet:
        """按到达顺序收下一个包（同格先到先得，不覆盖）。"""
        if not isinstance(packet, Packet):
            raise TypeError(f"Packet required, got {type(packet).__name__}")
        self._packets.append(packet)
        return packet

    def receive(self, start: int, end: int, char: str) -> Packet:
        """便捷收包：``receive(0, 40, "甲")``。"""
        return self.add(Packet(start=start, end=end, char=char))

    def accept(self, packet: Packet) -> None:
        """:meth:`add` 的别名，供“收包”语义调用。"""
        self.add(packet)

    def clear(self) -> None:
        """清空已收的包（每一路从空播放重新收包时可新建实例）。"""
        self._packets.clear()

    # -- 查询 -----------------------------------------------------------
    @property
    def packets(self) -> tuple[Packet, ...]:
        """按到达顺序保存的全部包。"""
        return tuple(self._packets)

    def __len__(self) -> int:
        return len(self._packets)

    def __iter__(self) -> Iterator[Packet]:
        return iter(self._packets)

    def raw_at(self, index: int) -> Optional[str]:
        """收包侧的原始存储：返回**最早到达**且覆盖 ``index`` 的包的字。

        没有任何已到包覆盖该点时返回 ``None``（结束点那一格、空洞、
        超出最远区间都算未写）。注意：这里不做“从 0 接上”的过滤，
        空洞后面已到的包依然查得到，例如 ``raw_at(100) == "乙"``。
        """
        for packet in self._packets:  # 到达顺序即优先级顺序
            if packet.covers(index):
                return packet.char
        return None

    def stored_at(self, index: int) -> Optional[str]:
        """:meth:`raw_at` 的别名。"""
        return self.raw_at(index)

    @property
    def head(self) -> int:
        """播放头（前沿）：从 0 连续接到的最后一格的下一格。"""
        return contiguous_head(self._packets)

    def occupied_prefix_length(self) -> int:
        """:attr:`head` 的语义化别名。"""
        return self.head

    def prefix_chars(self) -> list[str]:
        """连续前缀 ``[0, head)`` 每个采样点上的字（按点序）。"""
        head = self.head
        chars: list[str] = []
        for index in range(head):
            char = self.raw_at(index)
            # head 的定义保证每个 index 都被某个包覆盖。
            chars.append(char if char is not None else "")
        return chars
