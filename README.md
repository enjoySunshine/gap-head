# gap-head

晚到声音包的“**从采样点 0 连续接上以后才播放**”缓冲。

推流这一路的声音包会晚到，而且**收包和播放分成两个目录（两层）**：

- **收包侧**按到达顺序把一段段采样点存下来，后到的包也照常入库；
- **播放侧**只从采样点 `0` 往前放出已经接上的那一段。现成播放器会把
  后到的包直接播出来；这里必须等中间的空洞从 `0` 接上以后再读。

每个包有起点 `start`、结束点 `end` 和一个字 `char`：区间
`[start, end)`（起点那一格到结束点的前一格）都写成这个字，
**结束点那一格还空着**。播放头 `head` 停在“从 0 连续接到的最后
一格的下一格”。空洞还留在前面时，后面已到的包在播放侧读出来是
空字符串 `""`；补上空洞后，播放头会跳过空洞继续推进，把早已到达
的后续包一起放出。

## 题面结果（本仓库全部自动化）

| 路线 | 收包顺序 | 关键结果 |
| --- | --- | --- |
| 路线一·补洞前 | 甲 `[0,40)` → 乙 `[80,120)` | `read(20)=甲`，`read(39)=甲`，`read(40)=""`，`read(100)=""`，`head=40` |
| 路线一·补洞后 | 再补丙 `[40,80)` | `read(40)=丙`，`read(79)=丙`，`read(80)=乙`，`read(100)=乙`，`read(119)=乙`，`read(120)=""`，`head=120` |
| 路线二 | 甲 `[0,40)` → 乙 `[80,120)` → 丙 `[40,70)` | `head=70`，`read(69)=丙`，`read(70)=""`，`read(100)=""` |
| 路线三 | 甲 `[0,40)` → 丁 `[0,40)`（同起点同区间） | `read(20)=甲`（先到不被覆盖），`head=40` |

收尾句同样成立：推流收到补上的丙 `[40,80)` 时，播放头停在 `120`。

## 一键验收

零依赖，Python 3.9+（标准库即可）：

```bash
python3 scripts/check_scenarios.py     # 逐条跑题面断言，全部通过退出码 0
python3 -m gap_head demo              # 同上的 CLI 形式
python3 main.py                       # 根入口
python3 -m unittest discover -s tests -v   # 完整单元/端到端测试
```

## 库 API

```python
from gap_head import Stream

route = Stream()                 # 每一路都是独立的“收包+播放”成对实例
route.receive(0, 40, "甲")      # 先到的甲
route.receive(80, 120, "乙")     # 后到的乙（前面有空洞）

route.head        # 40：播放头停在第一个空格
route.read(20)    # "甲"
route.read(39)    # "甲"
route.read(40)    # ""   结束点 / 播放头位置
route.read(100)   # ""   乙虽已收包，但被 40..79 的空洞挡住

route.receive(40, 80, "丙")     # 补上空洞
route.head        # 120：播放头把已到的乙一起放到 120
route.read(40)    # "丙"
route.read(79)    # "丙"
route.read(80)    # "乙"
route.read(100)   # "乙"
route.read(119)   # "乙"
route.read(120)   # ""
route.stream()    # "甲"*40 + "丙"*40 + "乙"*40
```

分层语义（两个目录的对应关系）：

```python
route.receiver.raw_at(100)  # "乙"  收包目录：后到的包确实存下了
route.player.read(100)      # ""    播放目录：空洞未接上，读出来是空
```

重叠规则：同一格被多个包覆盖时，**按到达顺序先到的字生效**
（路线三的丁不会把甲在采样点 20 的字换掉）。

也可以使用别名：`Receiver`/`ReceiveBuffer`（收包侧）、
`Player`/`Playback`（播放侧）、`Route`/`Channel`/`GapHead`
（一路流）、`Packet(start, end, char)`。

## 两个目录的文件系统形态

```bash
# 把包文件放进收包目录（JSON / JSONL / 文本行，格式见 recv/README.md）
python3 -m gap_head ingest --recv recv --play play
# 然后查看播放目录：play/head、play/stream.txt、play/cells.json
python3 -m gap_head query --play play --head     # 120
python3 -m gap_head query --play play --at 100   # read(100) = '乙'

# 或者常驻轮询，新包落下即增量收包并刷新播放目录
python3 -m gap_head watch --recv recv --play play
```

文件系统 API：

```python
from gap_head import DirectoryPair

pair = DirectoryPair("recv", "play")
stream, head = pair.sync()          # 全量按到达顺序重建并发布播放视图
playback = pair.play
playback.read_head()                # 120
playback.read(100)                  # "乙"（前缀外为 ""）
```

仓库自带一份完整的主线示例（甲 → 乙 → 补丙）：输入在
`examples/route-main/recv/`，执行下面的命令会在
`examples/route-main/play/` 生成 `head=120`、`stream.txt` 与
`cells.json`：

```bash
python3 -m gap_head ingest \
  --recv examples/route-main/recv \
  --play examples/route-main/play
```

## 仓库结构

```
gap_head/
  model.py          Packet：起点/结束点/字，多种文本与 JSON 解析
  receiver.py       收包侧 ReceiveBuffer：到达顺序存储、先到先得、head 计算
  player.py         播放侧 Player：只放行 [0, head)，其余读 ""
  stream.py         Stream：一路独立的收包+播放
  directories.py    ReceiveDirectory / PlaybackDirectory / DirectoryPair
  scenarios.py      题面全部断言的可执行版本
  cli.py            demo / ingest / query / watch
scripts/check_scenarios.py   题面验收脚本（退出码即结果）
tests/              unittest 测试（核心语义 + 两目录端到端 + CLI）
recv/ play/         默认的收包目录与播放目录（含格式说明）
examples/route-main/  主线甲→乙→补丙的完整两目录示例
main.py solution.py 根入口
conftest.py pyproject.toml  pytest/打包配置（运行测试本身只需标准库）
```
