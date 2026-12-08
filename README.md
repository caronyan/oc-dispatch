# oc-dispatch

基于 Orca 的派发工作流：两个常驻的负责人机器人——Neon（Antigravity · Orchestrator Neon）管 Topic 以及调研、修复、测试、复盘，CC（Claude Opus）管方案、审查、开发、汇报——把每类 Task 按 `orca-dispatch-*` skill 的流程派给合适的子 agent（Codex、Gemini、Opus），验收后回收。Topic 和 Task 都是机器人名下的事项，每个 Task 一个对话。

谁负责哪类 Task、子 agent 用什么模型和推理档位，都在 [config/dispatch.json](config/dispatch.json) 里，改这一个文件即可。方案和实测结果见 [docs/design.html](docs/design.html)。

## 组成

```
skills/orca-dispatch-*/   Topic 入口和 8 类 Task（调研、方案、审查、开发、修复、测试、汇报、复盘）的 SKILL.md 与参考文件
shared/dispatch.md        各 skill 共用的约定：派发、被叫醒、拍板、回收、失败处理、交接
config/dispatch.json      分工表：负责人机器人、每类 Task 由谁负责、派哪些子 agent、用什么模型和推理档位、是否自动开始、建议的下一步。改这一个文件即可
shared/survey.md          代码摸底的做法
ocd/                      ocd 命令行工具：Topic 记录、模型选择、启动子 agent、回报检查、回收
bot/CC.md、bot/Neon.md    两个机器人的设定，安装时写进各自的主文件夹（Claude 机器人另写一份精简配置）
```

Topic 记录放在两个机器人共用的 `~/.ocd/`（`OCD_HOME` 可改）。一个 Topic 可以涉及多个仓库，每个 Task 只改其中一个。所有 Topic 合计同时运行的子 agent 有上限（分工表里的 `limits.workers`，默认 6），满了的派发排队，有空位时自动通知。

## 安装

前提：Orca（已建好名为 CC 和 Neon 的机器人）、Codex CLI、Antigravity CLI（`agy`）、Python 3.10+。

```sh
./install.sh
```

它把 `skills/orca-dispatch-*` 链接到 Claude Code、Codex 和 Antigravity 的 skill 目录，把 `bin/ocd` 链接到 `~/.local/bin/ocd`，再给每个机器人写设定（`ocd bot setup`）：Claude 机器人另写一份项目配置，只完整加载 orca-dispatch 这套 skill，其余 skill 只露出名字、用到时再加载，不读个人的全局 CLAUDE.md。链接指向这个目录，装好后别移动它。

## 开发

```sh
python -m unittest discover -s tests -t .
mypy
```

合并请求会自动跑这两项。
