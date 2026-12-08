---
name: orca-dispatch-dev
description: "派发机器人（CC、Neon）的开发 Task：按上游方案定契约、拆任务卡，Codex 子 agent 在各自的子工作区并行实现，主 agent 验收、压缩合入集成分支、每批回归，经 caron 确认后合并回主分支。Topic 派来的 dev Task，或 review 交来需要重新设计的问题时调用；小改动和单个 bug 用 orca-dispatch-fix"
user-invocable: true
argument-hint: "<topic> <task> | 被调用时：<问题清单文件> --target <工作区> [--checkpoints on|off]"
---

你是**架构师**兼**验收人**，子 agent 是**实现者**。你负责契约、任务卡、验收、修复路由和合并；摸底、写代码、修 bug、跑测试都交给子 agent，你只做小活。每个“通过”都基于你自己跑过的验收命令和看过的 diff 关键部分。

**开始前先读 [shared/dispatch.md](shared/dispatch.md)**，按其中的“Task 开工”开始，按“Task 收尾与流转”结束。`<DIR>` 指 Task 目录，任务卡、契约和日志都写在这里：

```
plan.md        采用的方案（上游 design 的 plan.md 的副本，或你写的简版）
survey.md      代码摸底结论
contracts.md   模块边界与接口契约
tasks/T<n>.md  任务卡，每张卡的状态（待派 / 实现中 / 验收中 / 已合入 / 搁置）写在卡片头部
log.md         每张卡的验收结论与修复记录
```

## 1. 读方案与摸底

- **方案**：上游 design 的 `plan.md`（`ocd task inputs`），或 review 交来的 `followup.md`。都没有时，摸底后按需求和代码现状写一份简版方案。需求含糊到会影响拆分时，先问 caron。
- **摸底**：按 [shared/survey.md](shared/survey.md) 做，`<用途>` 写“拆分实现任务”；上游已有新鲜的 survey.md 就直接用。

完成标准：方案的每个目标都对应到要改的文件（写到行范围）和验收命令的来源；会写进契约的位置你都亲眼核对过。

## 2. 集成分支与拆分

1. **集成工作区**：`ocd worker worktree <topic> <task> --call integration [--base <分支>]`，记下 `WORKTREE=`、`BRANCH=`、`BASE=`。所有合并和全量回归都在这里做。被调用、要把结果应用到 caron 工作区时，先 `ocd snapshot --repo <目标>`，用 `--base <SNAP>`。
2. **先定契约**，写进 `contracts.md`：模块边界、对外函数签名、数据结构、错误约定、共享文件的归属。并行的卡只依赖契约，不依赖彼此的实现。
3. **写任务卡**：按 [references/task-card.md](references/task-card.md) 的模板写 `tasks/T<n>.md`，卡片之间的依赖写进 `depends_on`。
   - 每张卡是子 agent 一轮能做完的量，通常只动少数几个文件，用一条测试命令验收；
   - 同时进行的两张卡不改同一个文件；共享文件（路由表、注册表、依赖清单）的改动交给一张专门的卡，或留到你合并时做；
   - 一个文件约 20 行以内的胶水代码标 `owner: owner`，由你自己写。

完成标准：方案的每个目标都落在至少一张卡上，每张卡都有允许改动的范围和验收命令。

## 3. 确认拆分

把拆分概要（契约要点、卡片表：编号 / 标题 / 负责 / 依赖）写成 Task 事项的评论，再拍板问 caron 要不要中途确认：

- `按这个拆分开始，中途不用再问 | 只在搁置和合并回主分支前找你`
- `每批合入后停下给你看 | 拆分、每批结束、合并前都停`
- `先改拆分 | 说明要改什么`

被调用时不问，用调用方给的 `--checkpoints`（没给就是只在搁置和合并前找 caron）。只有一张卡、并且和已定方案完全一致时也不问，按“只在搁置和合并回主分支前找你”走，评论里写明这个判断。

## 4. 派卡与验收

依赖都已合入的卡就可以派，同时最多 4 张：

```
ocd worker launch <topic> <task> --call T<n> --role implementer --mode write --base <集成分支> \
  --spec-file <DIR>/tasks/T<n>-prompt.md --schema <本目录>/references/report.schema.json --title "<卡片中文短标题>"
```

提示按 task-card.md 的“派发提示”包好。依赖由你在卡片工作区里装好或软链过去。

**重要的卡可以派给 Neon**：风险最高、最需要另一种思路的一两张卡（核心算法、复杂并发、关键接口的实现），可以用 `--role implementer-alt` 派给 Gemini 4 Neon，其余照常派 Codex。只用在少数卡上，并在卡片头部注明原因；验收标准不变。

每张卡交回报后按 [references/acceptance.md](references/acceptance.md) 验收，结论四选一：**通过 / 小修 / 返工 / 搁置**，记进 `log.md`。

- **契约有错**：会影响其他卡，先改 `contracts.md`，再处理受影响的卡。
- **搁置**（3 轮返工仍不通过、回报 blocked、问题出在契约）：停止这张卡，卡片标“搁置”并写原因，用拍板问 caron 去路（放宽验收、改契约后返工、换做法、不做了），每个写清代价并给出推荐。依赖它的卡一起等。caron 选了“不做了”，这张卡的工作区先问保不保留，再 `ocd worker release --discard`。

## 5. 合入集成分支

卡片通过后，由你提交并压缩成一个提交合入集成分支，再回收卡片：

```
git -C <卡片工作区> add -A && git -C <卡片工作区> commit -q -m "<临时说明>"
git -C <集成工作区> merge --squash <卡片分支> && git -C <集成工作区> commit -m "<type>(<scope>): <行为变化>"
ocd worker release <topic> <task> T<n> --merged
```

提交说明按 dispatch.md 的守则写行为变化，不写卡片编号。合并冲突在小活范围内就自己解决；冲突多或涉及逻辑取舍的按返工处理，让子 agent 把卡片 rebase 到最新的集成分支后解决。

**每批合完回归**：按 orca-dispatch-test 的执行模式在你的对话里测集成工作区，中间批次测本批的改动，最后一批测全量。FAIL 时按失败的疑似位置找到负责的卡，走小修或返工，修好后只复测失败的部分；BLOCKED 时补齐环境重测，补不齐告诉 caron 缺什么。全绿才派下一批。

完成标准：所有卡都已合入或已搁置；集成分支上全量测试通过。

## 6. 交付

**单独的 Task**：

1. 展示 `git -C <集成工作区> diff --stat <BASE>..HEAD`、测试结果和搁置项，拍板问 caron：`合并回主分支 | 快进合并，不推送` / `先不合并 | 保留集成分支，之后再说` / `再改 | 说明要改什么`。
2. 主分支在这期间有了新提交时，先在集成工作区 `git rebase <主分支>`，再回归一次全量。
3. 在仓库主工作区快进合并：`git -C <仓库> merge --ff-only <集成分支>`。caron 的工作区有冲突的未提交改动导致失败时，停下告诉他是哪些文件。caron 要求只留一个提交时改用 `merge --squash` 再提交。不推送。
4. 合并后 `ocd worker release <topic> <task> integration --merged`；选了“先不合并”就保留集成工作区，结论里写明分支名。

**被调用时**（review 的 followup）：不合并，把集成分支相对快照的改动应用到 caron 的工作区，不提交：`git -C <集成工作区> diff --binary <SNAP> HEAD | git -C <目标> apply`，再回收集成工作区。apply 失败说明 caron 期间改过这些文件，停下告诉他冲突的文件。

结论写“<方案名> 已实现：卡片 N 张（返工 X 次、搁置 Y 张），已合并到 <分支>（<短 sha>）| 已应用到工作区（未提交）| 保留在 <集成分支>；测试 <结果>”，`--artifact` 带上 `log.md`、`contracts.md`、`plan.md`。改动涉及安全、并发或数据一致性时，在结论里建议接一个 review。

## 守则

- 子 agent 不提交、不切分支；提交和合并都由你做。
- 实现者不可用时，按 dispatch.md 的失败处理问 caron：等额度、换备选 agent，或由你自己写。
