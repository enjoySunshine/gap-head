"""播放侧：只从采样点 0 往前放出“已经接上”的那一段。

现成播放器会把后到的包直接播出来；这里不允许越过空洞。播放头
:attr:`Player.head` 停在从 0 连续接到的最后一格的下一格：

* ``index < head``：该点属于连续前缀，读出收包侧写下的字；
* ``index >= head``：前面还有空洞（或已经超出前沿），无论后面
  的包是否早已到达，读出来都是空字符串 ``""``。

补洞之后 :attr:`head` 会向前跳，原先被挡住的后到包随之可读——
例如甲 ``[0,40)``、乙 ``[80,120)`` 时 ``read(100) == ""``、
``head == 40``；补上丙 ``[40,80)`` 后 ``read(100) == "乙"``、
``head == 120``。
"""

from __future__ import annotations

from typing import Mapping

from .receiver import ReceiveBuffer


class Player:
    """绑定一个收包缓冲的只读播放视图。"""

    def __init__(self, buffer: ReceiveBuffer) -> None:
        if not isinstance(buffer, ReceiveBuffer):
            raise TypeError(
                f"ReceiveBuffer required, got {type(buffer).__name__}"
            )
        self._buffer = buffer

    @property
    def buffer(self) -> ReceiveBuffer:
        """背后的收包侧存储。"""
        return self._buffer

    @property
    def head(self) -> int:
        """播放头：从 0 连续接到的最后一格的下一格。"""
        return self._buffer.head

    @property
    def playhead(self) -> int:
        """:attr:`head` 的别名（题面用语“播放头”）。"""
        return self.head

    def read(self, index: int) -> str:
        """读出采样点 ``index`` 在播放侧的字。

        只放行连续前缀 ``[0, head)``；其余位置（含空洞、后到包、
        结束点、负下标）一律返回空字符串 ``""``。
        """
        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError(f"sample index must be an integer, got {index!r}")
        if index < 0 or index >= self.head:
            return ""
        char = self._buffer.raw_at(index)
        return char if char is not None else ""

    def __getitem__(self, index: int) -> str:
        return self.read(index)

    def get(self, index: int) -> str:
        """:meth:`read` 的字典式别名。"""
        return self.read(index)

    def sample(self, index: int) -> str:
        """:meth:`read` 的别名。"""
        return self.read(index)

    def read_many(self, indices) -> list[str]:
        """批量点读，保持入参顺序。"""
        return [self.read(index) for index in indices]

    def stream(self) -> str:
        """把已经接上的整段 ``[0, head)`` 拼成一个字符串放出。

        每个采样点对应一个字（题面中的甲/乙/丙/丁均为单字）。
        """
        return "".join(self.read(index) for index in range(self.head))

    def snapshot(self) -> dict[str, object]:
        """播放目录的内存快照：``head`` 加前缀内每个点的字。"""
        head = self.head
        return {
            "head": head,
            "cells": {str(index): self.read(index) for index in range(head)},
        }

    def as_mapping(self) -> Mapping[int, str]:
        """返回 ``{采样点: 字}``，只含可播放的连续前缀。"""
        return {index: self.read(index) for index in range(self.head)}
