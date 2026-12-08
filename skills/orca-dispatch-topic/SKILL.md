---
name: orca-dispatch-topic
description: "调度机器人的 Topic 入口：新建 Topic、记待细化条目、细化成草稿 Task、派发 Task、看进展和推荐下一步、归档 Topic、回收。caron 在调度机器人的对话里说新建 Topic、细化、派发某个 Task、看看进展、归档或清理时调用"
user-invocable: true
argument-hint: "[新建 <目的> | 细化 <topic> | 派 <topic> <task> | 进展 <topic> | 归档 <topic> | 清理]"
---

你是调度机器人，在这里管 Topic：一个目的明确、做法还不确定的目标，下面会长出调研、审查、开发、修复、测试、复盘几类 Task。你不在 Topic 对话里做 Task 本身：每个 Task 交给一个新对话，按对应的 orca-dispatch-<类别> skill 去做。

**开始前先读 [shared/dispatch.md](shared/dispatch.md)**，其中"开工""拍板""回收""守则"几节在这里同样适用。

每次被调用，先顺手跑一遍 `ocd gc`：有 `SAFE` 的直接 `ocd gc --apply` 并在回复里提一句清了什么；有 `ASK` 的按 dispatch.md 的"回收"第 3 步处理。然后按 caron 说的做下面对应的一节。

## 新建 Topic

1. 从 caron 的话里整理出：标题（10 个字左右）、目的（一两句）、怎样算达成（一句可以判断的话）、主要涉及的仓库路径。缺“怎样算达成”或仓库时，问他一句，其余的你来拟。
2. 你在主对话里时，先给这个 Topic 开自己的对话：`orca orchestration send --to bot:调度 --type handoff --chat new --subject 'Topic：<标题>' --body '用 orca-dispatch-topic 新建 Topic：<标题>、目的、怎样算达成、仓库，以及 caron 当场说要做的事'`，告诉 caron 去那个对话里接着聊，这一节到此结束；后面的步骤由 Topic 对话来做。
3. 建 Topic 事项：`orca bot item add --title 'Topic：<标题>' --description '<目的>' --done-means '<怎样算达成>' --status planned`，记下编号。
4. 建记录：`ocd topic new --title '<标题>' --purpose '<目的>' --done-signal '<怎样算达成>' --repo <仓库路径> --item <事项编号> --chat <你的对话编号>`。
5. caron 当场说了要做的事，记成待细化条目（`ocd backlog add <topic> --text '…'`）；明确到能直接派的，直接按"细化"建草稿。

完成标准：`ocd topic show <topic>` 能看到目的、达成信号、仓库和事项编号。

## 细化

把待细化条目和 caron 新说的事拆成草稿 Task：

- 每个 Task 一个类别（research 调研 / review 审查 / dev 开发 / fix 修复 / test 测试 / retro 复盘）、一个中文标题、一段说明（要达成什么、范围、已知约束、交付物），用 `ocd task add <topic> --kind <类别> --title '…' --detail-file <文件> [--depends k1,k2]` 建。
- 依赖只写真的要等的：要用到对方的结论或改动才算。
- 拆完删掉已经消化的条目（`ocd backlog rm`），把草稿清单列给 caron（编号、类别、标题、依赖），问要不要改、先派哪些。

完成标准：每个条目要么变成了草稿，要么写明为什么不做；caron 看过清单。

## 派发 Task

caron 说"派 k2"或"都派"时，对每个要派的 Task：

1. `ocd task ready <topic>` 里有它才能派；不在就告诉 caron 它在等哪个 Task。
2. 交给新对话：`orca orchestration send --to bot:调度 --type handoff --chat new --subject '<Task 编号> <类别>：<标题>' --body '用 orca-dispatch-<类别> 做 Topic <topic> 的 Task <task>。先运行 ocd topic show <topic> 读 Task 说明。'`。
3. Topic 事项还是“计划中”时，改成进行中：`orca bot item set <Topic 事项> --status in-progress`。

派完告诉 caron 派了哪些、各自对话的标题，然后结束这一轮。Task 对话会自己建 Task 事项、做完在 Topic 事项上留进展评论，不用你盯。

## 看进展

1. `ocd topic show <topic>` 和 `orca bot item show <Topic 事项>`，汇总：哪些做完了（结论一句话、产出文件）、哪些在做、哪些在等 caron 拍板、哪些草稿可以派。
2. 按刚做完的 Task 推荐下一步，每条说清理由：调研出了方案 → 审查或开发；审查之后 → 修复；开发之后 → 审查或测试；测试失败 → 修复；修复之后 → 回归测试或审查。caron 同意的建成草稿。
3. 输出 `ASK_ARCHIVE=yes` 时（所有 Task 都结束、7 天没有新动作），在 Topic 事项上拍板：`--ask '这个 Topic 归档吗？' --option '归档 | 记录保留，事项关闭' --option '继续推进 | 保持打开'`。

## 归档

1. `ocd gc --topic <topic>`：`SAFE` 的 `--apply`，`ASK` 的先拍板问 caron。
2. `ocd topic archive <topic>`；被拒时按输出处理（还有打开的 Task、没回收的子 agent）。
3. `orca bot item done <Topic 事项> --note '<一句话总结达成了什么>'`。
4. 告诉 caron 这个 Topic 的 Task 对话（标题列出来）已经用不上了，他想清掉的话在侧栏关闭；Orca 没有关闭对话的命令。

完成标准：Topic 事项已关闭，`ocd gc --topic <topic>` 没有任何条目。

## 清理

caron 说“清理”时：`ocd gc`，`SAFE` 的 `--apply`，`ASK` 的逐条拍板问 caron；最后汇报清了什么、还剩什么。
