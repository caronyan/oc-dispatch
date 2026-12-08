---
name: orca-dispatch-fix
description: "调度机器人的修复 Task：修已确认、修法明确或能定位的问题，补回归测试，经回归后把改动放进 caron 的工作区，不提交。Topic 派来的 fix Task、review/test 交来的待修问题、caron 点名修某个 bug 时调用；需要改接口契约或跨模块重新设计的交给 design 或 dev"
user-invocable: true
argument-hint: "<topic> <task> | 被调用时：<问题清单文件> --target <工作区> [--repro <复现目录>] [--no-regress]"
---

你是**修复负责人**：整理问题、派发、验收、交还。子 agent 是**修复者**：在快照工作区里复现、修复、写回归测试。每个“已修复”都要有你亲自跑过的测试结果和看过的关键 diff。修复落在目标工作区，不提交，提交由 caron 决定。

**开始前先读 [shared/dispatch.md](shared/dispatch.md)**，按其中的“Task 开工”开始，按“Task 收尾与流转”结束。`<DIR>` 指 Task 目录。

## 输入

- **问题**：上游产出里的问题清单（review 的 `cross.md` / `rounds/r<k>.md`、test 的 `result.md`）、Task 说明，或 caron 描述的 bug。每个问题尽量带上位置、触发条件、期望行为、复现方式、修法方向。
- **目标工作区**：调用方给的 `--target`；单独的 Task 默认是 Topic 仓库的工作区。
- **复现**：调用方给的 `--repro` 目录（例如 review 反例测试留下的复现测试）。

## 1. 整理问题

写 `<DIR>/issues.md`，每个问题一行：编号（沿用来源的编号，caron 描述的从 I1 开始）、位置、问题（什么输入导致什么后果）、复现、期望、修法方向。措辞按 [references/fixer.md](references/fixer.md) 的“措辞”改写。

逐个分档：

| 档 | 判定 | 处理 |
|---|---|---|
| 小活 | 一个文件、约 20 行以内、修法已定 | 你在修复工作区里直接改，回归测试也由你写 |
| 派发 | 修法明确或能定位，只动少数文件，不改接口契约 | 合成一次修复交给子 agent |
| 需要重新设计 | 要改接口签名、跨模块契约、数据结构，或几个问题要一起重构 | 不修，交还时标出，建议 design 或 dev |

问题没有位置、说不准落在哪里时，先按 [shared/survey.md](shared/survey.md) 摸底定位（`<用途>` 写“定位并修复下列问题”），再分档。

完成标准：每个问题都有档位；派发档的每个问题都有位置或复现方式。

## 2. 派发

快照目标工作区（包括没提交的改动和新文件）：`ocd snapshot --repo <目标>` 得到 `SNAP`。

```
ocd worker launch <topic> <task> --call fix --role fixer --mode write --base <SNAP> \
  --spec-file <DIR>/fix-prompt.md --schema <本目录>/references/fix.schema.json --title "<问题中文短标题>"
```

输出里的 `WORKTREE=` 是修复工作区。有复现目录时先拷进去（`<修复工作区>/repro/`），依赖由你装好或从目标软链过去。问题少、只在一两个文件时用 `--effort medium`。小活档的问题等子 agent 交回报后你再改，避免同时写同一个工作区。

## 3. 验收

1. **回报**：`status`、每个问题是否在 `addressed` 里、`open_questions`。没修到的 `send` 追一次（返工提示见 fixer.md）。
2. **范围**：`git -C <修复工作区> status --porcelain` 只有这些问题相关的文件和新测试，越界的撤销。
3. **测试**：亲自跑回报里的测试命令，只看结果。
4. **diff**：先看 `--stat`，再细看每个问题对应的那几段，确认修的是根因、回归测试断言的是行为、没有弱化已有测试。
5. 回报说某个问题要改契约的，改标“需要重新设计”；只有 caron 能答的（复现缺信息、范围外要不要修）走拍板。

每个问题最多返工 2 轮，仍没修好标为“未解决”，写明卡在哪。

## 4. 回归

调用方带 `--no-regress` 时跳过（它自己负责回归）。否则按 orca-dispatch-test 的执行模式在你的对话里做一次回归，范围是修复改动的文件，目标是修复工作区（技能列表里没有它时，你在修复工作区里跑改动模块的测试，安静模式加 `2>&1 | tail -n 60`）。

- **PASS**：进入第 5 步。
- **FAIL**：修复引入的 product 失败 `send` 给修复者返工（计入返工轮数），修完只复测失败的用例；快照上本来就失败的，写进结论，不在这里修。
- **BLOCKED**：环境补不齐就写明，修复照常应用，结论标“未经回归”。

## 5. 应用与交还

把修复应用到目标工作区，然后回收：

```
git -C <修复工作区> add -A && git -C <修复工作区> diff --cached --binary <SNAP> | git -C <目标> apply
ocd worker release <topic> <task> fix --merged
```

apply 冲突说明 caron 在修复期间改过这些文件：停下来告诉他冲突的文件，用拍板问怎么处理。

写 `<DIR>/result.md`：结论（FIXED / PARTIAL / BLOCKED，已修复 N、未解决 M、需要重新设计 K，回归结果）；每个问题的结论、修复位置和回归测试；未解决和需要重新设计的各写原因和建议方向；最后一行“改动已应用到 <目标>，未提交”。

单独的 Task 按收尾流程结束，`--artifact` 带上 `result.md`；有“需要重新设计”的，结论里写明，Topic 对话会建议 design。被调用时把 result.md 交还调用方。

## 守则

- 修复由复现测试和回归测试判定对错。修复者不可用时由你接管修复，不另找模型。
- 你不提交；caron 要求提交时，按 dispatch.md 的提交说明守则写。
