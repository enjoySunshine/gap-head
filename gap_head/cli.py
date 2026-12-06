"""``gap_head`` 命令行。

子命令：

* ``demo``（默认）：逐条跑题面里的全部断言；
* ``check``：``demo`` 的别名；
* ``ingest``：把收包目录里的包全量同步到播放目录；
* ``query``：读取播放目录的播放头或某个采样点；
* ``watch``：轮询收包目录，有新包就增量收包并刷新播放目录。

示例::

    python3 -m gap_head demo
    python3 -m gap_head ingest --recv recv --play play
    python3 -m gap_head query --play play --head
    python3 -m gap_head query --play play --at 100
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Optional, Sequence

from .directories import DirectoryPair, PlaybackDirectory
from .scenarios import run_all
from .stream import Stream


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gap-head",
        description="收包与播放分离的 gap-contiguous 采样点缓冲（题面 gap-head）",
    )
    sub = parser.add_subparsers(dest="command")

    demo = sub.add_parser("demo", help="运行题面全部场景断言")
    demo.set_defaults(func=cmd_demo)

    check = sub.add_parser("check", help="demo 的别名")
    check.set_defaults(func=cmd_demo)

    ingest = sub.add_parser("ingest", help="从收包目录全量同步到播放目录")
    ingest.add_argument("--recv", default="recv", help="收包目录（默认 ./recv）")
    ingest.add_argument("--play", default="play", help="播放目录（默认 ./play）")
    ingest.add_argument("-v", "--verbose", action="store_true", help="打印读到的包")
    ingest.set_defaults(func=cmd_ingest)

    query = sub.add_parser("query", help="查询播放目录的播放头/采样点/整段流")
    query.add_argument("--play", default="play", help="播放目录（默认 ./play）")
    query.add_argument("--head", action="store_true", help="只打印播放头")
    query.add_argument("--at", type=int, default=None, help="打印指定采样点的字（repr）")
    query.add_argument("--stream", action="store_true", help="打印连续前缀字符串")
    query.set_defaults(func=cmd_query)

    watch = sub.add_parser("watch", help="轮询收包目录并增量刷新播放目录")
    watch.add_argument("--recv", default="recv")
    watch.add_argument("--play", default="play")
    watch.add_argument("--interval", type=float, default=0.5, help="轮询间隔秒")
    watch.set_defaults(func=cmd_watch)

    return parser


def cmd_demo(args: argparse.Namespace) -> int:
    return 0 if run_all(verbose=True) else 1


def cmd_ingest(args: argparse.Namespace) -> int:
    pair = DirectoryPair(args.recv, args.play)
    stream, head = pair.sync()
    print(f"收包目录: {pair.recv.path}  包文件 {len(pair.recv.list_files())} 个，"
          f"包 {len(stream.receiver)} 个")
    if args.verbose:
        for packet in stream.receiver.packets:
            print(f"  {packet.format_line()}")
    print(f"播放目录: {pair.play.path}")
    print(f"播放头 head = {head}")
    print(f"已接上的前缀 ({head} 格): {stream.stream()!r}")
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    playback = PlaybackDirectory(args.play)
    if args.head:
        print(playback.read_head())
    if args.at is not None:
        print(f"read({args.at}) = {playback.read(args.at)!r}")
    if args.stream:
        print(playback.stream_text())
    if not (args.head or args.at is not None or args.stream):
        head = playback.read_head()
        print(f"head = {head}")
        print(f"stream = {playback.stream_text()!r}")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    pair = DirectoryPair(args.recv, args.play)
    pair.recv.ensure()
    pair.play.ensure()
    stream = Stream()
    seen: dict[str, tuple[int, int]] = {}
    # 启动时先把已有文件按到达顺序收一遍并发布。
    pair.ingest_new(stream, seen)
    pair.publish(stream)
    print(f"watching {pair.recv.path} -> {pair.play.path} "
          f"(interval={args.interval}s, Ctrl-C 退出)")
    try:
        while True:
            time.sleep(args.interval)
            if pair.ingest_new(stream, seen):
                head = pair.publish(stream)
                print(f"[{time.strftime('%H:%M:%S')}] 收到新包，播放头 = {head}")
    except KeyboardInterrupt:
        print("\nstopped.")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        # 不带子命令时默认跑题面验收，方便 `python -m gap_head`。
        return cmd_demo(args)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
