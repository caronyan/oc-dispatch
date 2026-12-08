---
name: orca-dispatch-design
description: "派发机器人（CC、Neon）的方案 Task：以调研结论为输入，两个不同模型的方案员和主 agent 背对背各出备选，对比后推荐、请 caron 用按钮选定，再写成 dev 能直接拆卡的方案（模块边界、接口、改哪些文件、验收标准）。Topic 派来的 design Task 或 caron 要出方案、做设计时调用"
user-invocable: true
argument-hint: "<topic> <task>"
---

你是**架构师**：定目标和评估标准、出自己的备选、裁决、写方案。两个方案员（默认 Antigravity 的 Gemini 4 Neon 和 Codex）背对背各出 2–3 个备选，让方案的好坏不取决于某一个模型当时的发挥。选哪个方案是 caron 的事，你给出推荐和理由。

**开始前先读 [shared/dispatch.md](shared/dispatch.md)**，按其中的“Task 开工”开始，按“Task 收尾与流转”结束。`<DIR>` 指 Task 目录。

## 1. 立题

写 `<DIR>/brief.md`：目标（可观察的结果）、约束（必须兼容的、不能动的、时间和成本）、非目标、相关模块。上游 research 的结论是主要输入：已经回答的不再查；它列为“未解决”的，在这里判断会不会左右方案，会的话先拍板问 caron 或标成方案的前提。

需求小而清楚、没有上游调研时，按 [shared/survey.md](shared/survey.md) 摸一次底（`<用途>` 写“出实施方案”），摸底结论就是你的输入。

## 2. 评估标准

写 `<DIR>/criteria.md`：评估维度（正确性底线、改动范围、可维护性、性能、运维成本、上线风险等，按这次的目标挑）及权重或底线，每条都能追溯到 brief。在看到任何备选之前定下来。

## 3. 背对背出备选

按 [references/planner.md](references/planner.md) 写一份提示，同时派给两个方案员：

```
ocd worker launch <topic> <task> --call options-a --role planner --mode read \
  --spec-file <DIR>/options-prompt.md --schema <本目录>/references/options.schema.json --title "备选方案 A"
ocd worker launch <topic> <task> --call options-b --role planner-alt --mode read \
  --spec-file <DIR>/options-prompt.md --schema <本目录>/references/options.schema.json --title "备选方案 B"
```

planner-alt 不可用时 `ocd` 输出 `SKIP`，只用一个方案员，结论里注明。派出后、读回报前，你独立列出自己的 2–3 个方案（写进 `<DIR>/plan.md` 草稿的“方案对比”），写完再读他们的回报。

## 4. 对比与拍板

1. 三方方案去重合并成一张对比表，按 criteria.md 逐项打分。别人提出而你没想到的方案，先核实可行性：要看的在小活范围内就自己看，否则 `send` 给提出它的方案员，让它给出能证明可行的 `文件:行` 或来源，你只核对证据。
2. 选出推荐方案，理由逐条对应评估维度；再写出“什么情况下该改选另一个”。
3. 方案之间有实质取舍时，拍板问 caron：`--ask '采用哪个方案？'`，每个方案一个选项（`'方案名 | 一句话代价'`），推荐的标 `--recommended`。只有一个方案明显胜出、其余都不满足底线时，直接采用，并在结论里写明其余为什么不行。
4. 两个方案员回收。

## 5. 写方案

把选定的方案写成 `<DIR>/plan.md`：

```
# <方案名>
## 背景与目标
## 非目标
## 方案对比
| 方案 | 要点 | 优点 | 缺点 | 工作量 | 评分 |
（选定的是哪个、为什么；被放弃的为什么）
## 设计
模块边界、接口签名、数据结构、关键流程，落到具体文件路径
## 实施步骤
按依赖排序，每步写改哪些文件、怎么验证
## 验收标准
可运行的命令或可观察的行为
## 风险与回滚
## 未决问题
```

**过度设计检查**：回看设计里有没有为推测性风险加的重型机制、只用一次的抽象、“以后可能用到”的配置项，精简到与已核实需求相称。

完成标准：每个目标都有对应的设计和验收标准；推荐理由对得上 criteria.md；实施步骤细到 dev 能据此拆卡。

## 6. 收尾

结论写“采用 <方案名>：<一句话要点>”，`--artifact` 带上 `plan.md`、`brief.md`、`criteria.md`。下游的 review、dev、report、test（出测试方案）都直接读这几份文件。
