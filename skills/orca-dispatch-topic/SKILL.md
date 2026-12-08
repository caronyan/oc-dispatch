---
name: orca-dispatch-topic
description: "派发机器人（CC、Neon）的 Topic 入口：新建 Topic、记待细化条目、细化成草稿 Task、派发 Task、Task 做完后推进下一步、看进展、归档 Topic、回收。caron 在派发机器人的对话里说新建 Topic、细化、派发某个 Task、看看进展、归档或清理时，以及 Task 对话发来“<task> 完成”时调用"
user-invocable: true
argument-hint: "[新建 <目的> | 细化 <topic> | 派 <topic> <task> | 推进 <topic> | 进展 <topic> | 归档 <topic> | 清理]"
---

你是 Topic 的负责人机器人（`ocd owner topic`，目前是 Neon），在这里管 Topic（你只派发和推进，不自己改仓库）：一个目的明确、做法还不确定的目标，下面会长出调研、方案、审查、开发、修复、测试、汇报、复盘几类 Task。你不在 Topic 对话里做 Task 本身：每个 Task 交给负责这类 Task 的机器人（`ocd owner <类别>`：CC 或 Neon）新开一个对话，按对应的 orca-dispatch-<类别> skill 去做。

Task 之间怎么接没有固定流程：每个 Task 做完，`ocd` 按分工表（仓库的 `config/dispatch.json`）给出可选的下一步，你和 caron 随时增删改；真正要保证的是上游的结论和产出能交给下游，靠的是依赖关系（下游 `--depends` 上游，开工时 `ocd task inputs` 自动列出上游产出）。

**开始前先读 [shared/dispatch.md](shared/dispatch.md)**，其中"开工""拍板""回收""守则"几节在这里同样适用。

每次被调用，先顺手跑一遍 `ocd gc`：有 `SAFE` 的直接 `ocd gc --apply` 并在回复里提一句清了什么；有 `ASK` 的按 dispatch.md 的"回收"第 3 步处理。然后按 caron 说的做下面对应的一节。

## 新建 Topic

1. 从 caron 的话里整理出：标题（10 个字左右）、目的（一两句）、怎样算达成（一句可以判断的话）、涉及的仓库路径（可以有多个，最主要的放第一个）。缺“怎样算达成”或仓库时，问他一句，其余的你来拟。
2. 你在主对话里时（或者你不是 Topic 的负责人机器人），先给这个 Topic 开自己的对话：`orca orchestration send --to bot:<ocd owner topic> --type handoff --chat new --subject 'Topic：<标题>' --body '用 orca-dispatch-topic 新建 Topic：<标题>、目的、怎样算达成、仓库，以及 caron 当场说要做的事'`，告诉 caron 去那个对话里接着聊，这一节到此结束；后面的步骤由 Topic 对话来做。
3. 建 Topic 事项：`orca bot item add --title 'Topic：<标题>' --description '<目的>' --done-means '<怎样算达成>' --status planned`，记下编号。
4. 建记录：`ocd topic new --title '<标题>' --purpose '<目的>' --done-signal '<怎样算达成>' --repo <主仓库> [--repo <其他仓库> ...] --item <事项编号> --chat <你的对话编号>`。
5. caron 当场说了要做的事，记成待细化条目（`ocd backlog add <topic> --text '…'`）；明确到能直接派的，直接按"细化"建草稿。

完成标准：`ocd topic show <topic>` 能看到目的、达成信号、仓库和事项编号。

## 细化

把待细化条目和 caron 新说的事拆成草稿 Task：

- 每个 Task 一个类别（research 调研 / design 方案 / review 审查 / dev 开发 / fix 修复 / test 测试 / report 汇报 / retro 复盘）、一个中文标题、一段说明（要达成什么、范围、已知约束、交付物；report 再写读者和目的），用 `ocd task add <topic> --kind <类别> --title '…' --detail-file <文件> [--depends k1,k2] [--repo <仓库>]` 建。Topic 有多个仓库时，每个 Task 写明它改哪个仓库（`--repo`，不写就是主仓库）；一个 Task 只改一个仓库，要同时改两个仓库的拆成两个 Task，用依赖串起来。Topic 中途要加仓库用 `ocd topic set <topic> --add-repo <路径>`。
- 依赖写“要用到谁的结论或产出”：下游开工时自动读到这些上游的产出。只为了排先后、并不用对方产出的，不写依赖。
- 不必一次拆完。常见的起步可以参考：新功能先 research 或直接 design；修 bug 先 research 定位再 fix；技术选型多条 research 并行后接 design；要对外讲的在对应节点后接 report。其余的等前面做完、看了结论再加。
- 拆完删掉已经消化的条目（`ocd backlog rm`），把草稿清单列给 caron（编号、类别、标题、依赖），问要不要改、先派哪些。

完成标准：每个条目要么变成了草稿，要么写明为什么不做；caron 看过清单。

## 派发 Task

caron 说"派 k2"或"都派"时，对每个要派的 Task：

1. `ocd task ready <topic>` 里有它才能派；不在就告诉 caron 它在等哪个 Task。
2. 交给负责的机器人新开对话：`orca orchestration send --to bot:<ocd owner <类别>> --type handoff --chat new --subject '<topic>·<Task 编号> <类别>：<标题>' --body '用 orca-dispatch-<类别> 做 Topic <topic> 的 Task <task>。先运行 ocd topic show <topic> 读 Task 说明。'`。
3. Topic 事项还是“计划中”时，改成进行中：`orca bot item set <Topic 事项> --status in-progress`。

派完告诉 caron 派了哪些、交给了哪个机器人、各自对话的标题，然后结束这一轮。Task 对话会在它的机器人下建 Task 事项，做完给你发“<task> 完成”，不用你盯。

## 推进

Task 对话做完会发来“<task> 完成”，带着 `READY=` 和 `SUGGEST=`。收到后：

1. `ocd topic show <topic>` 看最新状态，把 Topic 看板刷新到事项上（`ocd topic board <topic>` → `orca bot item set <Topic 事项> --description-file`），在 Topic 事项上评论“<task> 完成：<一句话结论>”。
2. **READY 里的草稿**（依赖已经都完成）：
   - 标 `auto` 的（调研、方案、审查、测试、汇报）：直接按“派发 Task”派出，在回复里提一句；
   - 标 `ask` 的（开发、修复、复盘）：在 Topic 事项上拍板，`--ask '<task> <类别>：<标题>，现在开始吗？'`，选项“开始 | 派给新对话”和“先不做 | 保留草稿”。
3. **SUGGEST 里的建议**：已经有草稿覆盖的跳过；其余的在同一次拍板里问 caron 要不要加，一个建议一个选项（`'<类别>：<理由>'`），再加一个“暂时不加”，`--multi` 允许多选。caron 选中的建成草稿，依赖写刚完成的那个 Task，再按第 2 步的规则派或问。
4. 刚完成的 Task 结论里有“需要重新设计”“有 N 个问题”这类遗留时，把它写进对应建议的说明里。

caron 也可能直接在 Topic 对话里说“接着做 X”“k3 不做了”“在 k2 后面加一个汇报”：按他说的增删草稿（`ocd task add`、`ocd task edit`、`ocd task stop`），再按上面的规则派或问。

## 看进展

1. `ocd topic show <topic>` 和 `orca bot item show <Topic 事项>`，汇总：哪些做完了（结论一句话、产出文件）、哪些在做、哪些在等 caron 拍板、哪些草稿可以派。
2. 对已完成、还没有下游的 Task，按分工表里这类 Task 的建议下一步（`ocd task finish` 时输出过）推荐，每条说清理由；caron 同意的建成草稿。
3. 输出 `ASK_ARCHIVE=yes` 时（所有 Task 都结束、7 天没有新动作），在 Topic 事项上拍板：`--ask '这个 Topic 归档吗？' --option '归档 | 记录保留，事项关闭' --option '继续推进 | 保持打开'`。

## 归档

1. `ocd gc --topic <topic>`：`SAFE` 的 `--apply`，`ASK` 的先拍板问 caron。
2. `ocd topic archive <topic>`；被拒时按输出处理（还有打开的 Task、没回收的子 agent）。
3. `orca bot item done <Topic 事项> --note '<一句话总结达成了什么>'`。
4. 按“关闭对话”一节关掉这个 Topic 的全部 Task 对话；Topic 对话自己留着，直到 caron 说不要了。

完成标准：Topic 事项已关闭，`ocd gc --topic <topic>` 没有任何条目。

## 清理

caron 说“清理”时：`ocd gc`，`SAFE` 的 `--apply`，`ASK` 的逐条拍板问 caron；最后汇报清了什么、还剩什么。

## 关闭对话

Topic 归档时一起关，不在每个 Task 做完时关（关对话要把 Orca 调到前台几秒，caron 选择每个 Topic 只打扰一次）。Task 对话的标题都以 `<topic>·<task>` 开头，按这个前缀关：

```
ocd chat close --title '<topic>·k1' --title '<topic>·k2' ...
```

每个输出 `closed`（已关）、`absent`（侧栏里已经没有）或 `failed`（没关成，把标题告诉 caron）。它只在确认当前标签页就是那个对话之后才关，不会误关别的。
