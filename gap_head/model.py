"""数据包模型。

一路推流由若干个包组成。每个包有：

* ``start``：起点采样点（含）；
* ``end``：结束点采样点（不含）；
* ``char``：写到 ``[start, end)`` 这一格区间里的那个字。

规则按题面严格实现：起点那一格到结束点的前一格都写成这个字，
结束点那一格保持空（除非另一个从该点开始的包覆盖它）。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

#: 各种常见的字段名别名（含题面使用的中文键名）。
_START_KEYS = (
    "start",
    "start_point",
    "startpoint",
    "startSample",
    "begin",
    "from",
    "s",
    "起点",
    "起始点",
    "开始点",
    "起点采样点",
)
_END_KEYS = (
    "end",
    "end_point",
    "endpoint",
    "endSample",
    "stop",
    "to",
    "t",
    "e",
    "结束点",
    "终点",
    "结束采样点",
)
_CHAR_KEYS = (
    "char",
    "word",
    "ch",
    "value",
    "text",
    "symbol",
    "c",
    "字",
    "字符",
    "内容",
)

#: 形如 ``0-40 甲`` / ``0-40:甲`` / ``0-40=甲`` 的区间写法。
_RANGE_RE = re.compile(
    r"^\s*(?P<start>\d+)\s*[-–—~～]\s*(?P<end>\d+)\s*"
    r"[:：=,，\s]\s*(?P<char>.+?)\s*$"
)
#: 形如 ``0,40,甲`` / ``0，40，甲`` 的逗号写法。
_COMMA_RE = re.compile(
    r"^\s*(?P<start>\d+)\s*[,，]\s*(?P<end>\d+)\s*[,，]\s*(?P<char>.+?)\s*$"
)
#: 形如 ``0 40 甲`` 的空白分隔写法（第三个字段可以含空格）。
_SPACE_RE = re.compile(r"^\s*(?P<start>\d+)\s+(?P<end>\d+)\s+(?P<char>.+?)\s*$")


def _pick(mapping: Mapping[str, Any], keys: Iterable[str]) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    raise KeyError(f"missing field; tried keys: {', '.join(keys)}")


def _as_int(value: Any, field: str) -> int:
    if isinstance(value, bool):  # bool 是 int 的子类，这里显式拒绝
        raise TypeError(f"{field} must be an integer, got bool")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("+").isdigit():
        return int(value.strip())
    if isinstance(value, float) and value.is_integer():
        return int(value)
    raise TypeError(f"{field} must be an integer, got {value!r}")


@dataclass(frozen=True)
class Packet:
    """一个声音包：把 ``char`` 写到采样点区间 ``[start, end)``。"""

    start: int
    end: int
    char: str

    def __post_init__(self) -> None:
        start = _as_int(self.start, "start")
        end = _as_int(self.end, "end")
        char = self.char
        if not isinstance(char, str):
            raise TypeError(f"char must be a string, got {type(char).__name__}")
        if char == "":
            raise ValueError("char must be a non-empty string (一个字)")
        if start < 0:
            raise ValueError(f"start must be >= 0, got {start}")
        if end < start:
            raise ValueError(f"end ({end}) must be >= start ({start})")
        # frozen dataclass 里校验后回写规范化的值。
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)
        object.__setattr__(self, "char", char)

    @property
    def length(self) -> int:
        """区间覆盖的格子数 ``end - start``（结束点不计）。"""
        return self.end - self.start

    def covers(self, index: int) -> bool:
        """采样点 ``index`` 是否落在本包写入的 ``[start, end)`` 内。"""
        return self.start <= index < self.end

    def to_dict(self) -> dict[str, Any]:
        return {"start": self.start, "end": self.end, "char": self.char}

    def to_json(self, *, ensure_ascii: bool = False) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=ensure_ascii)

    def format_line(self) -> str:
        """序列化为收包目录里的一行文本：``start end char``。"""
        return f"{self.start} {self.end} {self.char}"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Packet":
        """从字典构造，兼容 ``start/end/char`` 及中文键名等别名。"""
        if not isinstance(data, Mapping):
            raise TypeError(f"packet dict required, got {type(data).__name__}")
        start = _pick(data, _START_KEYS)
        end = _pick(data, _END_KEYS)
        char = _pick(data, _CHAR_KEYS)
        if not isinstance(char, str):
            char = str(char)
        return cls(start=start, end=end, char=char)

    @classmethod
    def from_json(cls, text: str) -> "Packet":
        return cls.from_dict(json.loads(text))

    @classmethod
    def parse_line(cls, line: str) -> "Packet":
        """解析单行包描述。

        支持：

        * ``0 40 甲``（空白分隔，最常见）；
        * ``0,40,甲`` / ``0，40，甲``；
        * ``0-40 甲`` / ``0-40:甲`` / ``0-40=甲`` / ``0–40：甲``。

        空行和以 ``#`` 开头的注释行由调用方过滤。
        """
        text = line.strip()
        if not text or text.startswith("#"):
            raise ValueError(f"cannot parse empty/comment packet line: {line!r}")

        for regex in (_SPACE_RE, _COMMA_RE, _RANGE_RE):
            match = regex.match(text)
            if match:
                return cls(
                    start=int(match.group("start")),
                    end=int(match.group("end")),
                    char=match.group("char").strip(),
                )
        raise ValueError(
            "unrecognized packet line (expected 'start end char', "
            f"'start,end,char' or 'start-end char'): {line!r}"
        )
