# oc-dispatch

基于 Orca 的派发工作流：一个常驻的调度机器人当负责人，Topic 和 Task 都是它名下的事项，每个 Task 由它新开的对话执行，调研、审查、开发、修复、测试、复盘六类任务按 `orca-dispatch-*` skill 的流程派给最合适的子 agent，用完即回收。

方案和第 0 阶段实测结果见 [docs/design.html](docs/design.html)。

## 组成

```
skills/orca-dispatch-*/   Topic 入口和 8 类 Task（调研、方案、审查、开发、修复、测试、汇报、复盘）的 SKILL.md 与参考文件
shared/dispatch.md        各 skill 共用的约定：派发、被叫醒、拍板、回收、失败处理、交接
shared/routing.json       模型分工表：每个角色派给哪个 agent、哪个模型、不可用时怎么办
shared/flow.json          流转表：每类 Task 做完建议的下一步，以及哪些类别可以自动开始
shared/survey.md          代码摸底的做法
ocd/                      ocd 命令行工具：Topic 记录、模型选择、启动子 agent、回报检查、回收
bot/SOUL.md               调度机器人的设定，安装时写进机器人主文件夹
```

Topic 记录默认放在 `~/.orca/bots/bot/dispatch/`（`OCD_HOME` 可改）。

## 安装

前提：Orca（已建好名为“调度”的机器人）、Codex CLI、Python 3.10+；调研默认派 Antigravity（`agy`），没有时自动换 Codex。

```sh
./install.sh
```

它把 `skills/orca-dispatch-*` 链接到 `~/.claude/skills/` 和 `~/.codex/skills/`，把 `bin/ocd` 链接到 `~/.local/bin/ocd`，并把 `bot/SOUL.md` 写进机器人主文件夹（`OCD_BOT_HOME` 可改）。链接指向这个目录，装好后别移动它。

## 开发

```sh
python -m unittest discover -s tests -t .
mypy
```

合并请求会自动跑这两项。
