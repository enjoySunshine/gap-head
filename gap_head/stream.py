"""一路推流：收包侧与播放侧成对出现，各路状态互相独立。

题面最后要求“下面每一路都从空播放重新收包”，所以每个场景都
新建一个 :class:`Stream`（等价于一对独立的收包/播放目录）。
"""

from __future__ import annotations

from .player import Player
from .receiver import ReceiveBuffer


class Stream:
    """一条 ``收包 -> 播放`` 的完整通路。

    用法::

        route = Stream()
        route.receive(0, 40, "甲")   # 先到的甲
        route.receive(80, 120, "乙")  # 后到的乙，前面有空洞
        route.head                   # 40
        route.read(100)              # ""（被 40..79 的空洞挡住）
        route.receive(40, 80, "丙")  # 补上空洞
        route.head                   # 120
        route.read(100)              # "乙"
    """

    def __init__(
        self,
        receiver: ReceiveBuffer | None = None,
        player: Player | None = None,
    ) -> None:
        self.receiver = receiver or ReceiveBuffer()
        # 播放侧默认绑定本路的收包缓冲；也允许注入自定义播放器。
        self.player = player if player is not None else Player(self.receiver)

    # -- 收包（写到收包侧目录） ----------------------------------------
    def receive(self, start: int, end: int, char: str):
        """收下一个包 ``[start, end) <- char``，返回该 :class:`Packet`。"""
        return self.receiver.receive(start, end, char)

    #: 收包的动词别名，贴近题面“收包”的说法。
    recv = receive

    def put(self, start: int, end: int, char: str):
        """``receive`` 的别名。"""
        return self.receive(start, end, char)

    def push(self, start: int, end: int, char: str):
        """``receive`` 的别名。"""
        return self.receive(start, end, char)

    def add_packet(self, packet):
        """收下一个现成的 :class:`~gap_head.model.Packet`。"""
        return self.receiver.add(packet)

    # -- 播放（从播放侧目录读） ----------------------------------------
    @property
    def head(self) -> int:
        """播放头：从 0 连续接到的最后一格的下一格。"""
        return self.player.head

    @property
    def playhead(self) -> int:
        return self.player.playhead

    def read(self, index: int) -> str:
        """按播放规则读采样点：前缀内是字，其余位置是空字符串。"""
        return self.player.read(index)

    def at(self, index: int) -> str:
        """:meth:`read` 的别名。"""
        return self.player.read(index)

    def get(self, index: int) -> str:
        """:meth:`read` 的字典式别名。"""
        return self.player.read(index)

    def sample(self, index: int) -> str:
        """:meth:`read` 的别名（按采样点读）。"""
        return self.player.read(index)

    def __getitem__(self, index: int) -> str:
        return self.player.read(index)

    def stream(self) -> str:
        """放出当前已经接上的整段前缀。"""
        return self.player.stream()

    def reset(self) -> None:
        """清空本路，回到“空播放重新收包”的状态。"""
        self.receiver.clear()

    def __repr__(self) -> str:  # pragma: no cover - 调试辅助
        return f"<Stream packets={len(self.receiver)} head={self.head}>"


#: 语义别名，方便按“路线/通道”的说法使用。
Route = Stream
Channel = Stream
GapHeadStream = Stream
GapHead = Stream
