---
name: orca-dispatch-review
description: "调度机器人的审查 Task：方案或代码的三方背对背交叉审查（主 agent、Codex 主审、Gemini 旁路），再由子 agent 找反例并用测试复现，主 agent 分诊、补强、复查。Topic 派来的 review Task 或 caron 要审方案、审代码时调用"
user-invocable: true
argument-hint: "<topic> <task> [--no-fix]"
---

你是**防守方**兼**裁判**。交叉审查时，你、Codex 主审、Gemini 旁路是平级的三位审查者，背对背各审一遍，由你整合、裁决；反例测试时，子 agent 是验证工程师，专找对象在什么条件下不满足需求，能复现的写成复现测试，你分诊、补强，再交给它复查。你的立场是让对象经得起反例，不是捍卫原有写法：反例成不成立看证据，不看最后谁让步。

发给子 agent 的一切都按 [references/counterexample.md](references/counterexample.md) 的“措辞”写，攻击性说法会被内容过滤拦下。

**开始前先读 [shared/dispatch.md](shared/dispatch.md)**，按其中的“Task 开工”开始，按“Task 收尾与流转”结束。`<DIR>` 指 Task 目录。

## 0. 对象与模式

- **方案模式**：对象是上游 design 的 `plan.md`（`ocd task inputs` 里能找到），或 Task 说明指定的文档。补强 = 原地修改方案文件；改好的方案作为本 Task 的产出交给下游。
- **代码模式**：对象是一段改动（分支、提交范围、合并后的代码，或 caron 工作区相对 HEAD 的改动）。冻结快照：`ocd snapshot --repo <仓库>` 得到 `SNAP`，所有子 agent 审这个快照。补强 = 修复代码。
- **只审不修**：Task 说明写了“只审不修”“只出报告”，或参数带 `--no-fix`：只审查、找反例和分诊，不改方案和代码。

写 `<DIR>/target.md`：审什么、范围（写到文件和行范围，代码模式附 `git diff --stat`）、背景（需求、约束、相关模块）。敏感文件不写进去。

## 1. 交叉审查（背对背）

1. 写 `<DIR>/reviewer-prompt.md`：严格的技术审查者，从正确性、可行性、完整性、边界条件、安全、性能、架构、可维护性、过度设计这些角度审 target；每条意见写位置、问题、证据和建议；先读 target 列出的文件，只为核实具体问题才扩大阅读，不遍历仓库、不跑全量测试。代码模式写明审 `git diff <base>..<SNAP>`，并给出快照的获取方式。同时派出两位审查者：

   ```
   ocd worker launch <topic> <task> --call reviewer --role reviewer --mode read \
     --spec-file <DIR>/reviewer-prompt.md --schema <本目录>/references/review.schema.json --title "主审"
   ocd worker launch <topic> <task> --call reviewer-gemini --role side-reviewer --mode read \
     --spec-file <DIR>/reviewer-prompt.md --schema <本目录>/references/review.schema.json --title "旁路审查"
   ```
   旁路输出 `SKIP` 时不派、不换人，结论里注明。改动不到约 300 行（或方案不到约 3 页）时用 `--effort medium`。
2. **派出后你独立审查**，写 `<DIR>/claude-review.md`（同样的字段）。写完之前不读两位审查者的回报。你审全局：需求是否达成、架构与模块边界、契约和跨模块影响、方案层面的遗漏；逐行细节由审查者覆盖。
3. **合并**进 `<DIR>/cross.md`，逐条标来源：
   - 两方或三方都提出：直接进待修清单；
   - 单方提出：回到代码或方案里核实（只读那一段），结论只能是成立或不成立并附理由；要读的超出小活范围，就 `send` 给提出者补证据；核实不了的标存疑；
   - 审查者之间矛盾：看证据裁决，写明采信哪方和理由；
   - 存疑项，以及成立与否取决于只有 caron 知道的信息（需求意图、业务取舍、可接受的风险）的：合并完一次性拍板问 caron。答复前不进待修清单。
4. **修交叉审查发现的问题**：按第 4 步“补强”的分工做。高严重度必须修，低的可以记下留待以后。只审不修时跳过。

完成标准：cross.md 每条都有结论；要修时所有成立的高严重度问题都已修复。两位审查者回收。

## 2. 反例测试

按 counterexample.md 写首轮提示，把 cross.md 已确认的问题放进 `<known-issues>`。

- **方案模式**：`--mode read`。
- **代码模式**：`--mode write --base <SNAP>`，子 agent 在自己的快照工作区里写复现测试并运行。

```
ocd worker launch <topic> <task> --call stress-r<k> --role stress --mode read|write [--base <SNAP>] \
  --spec-file <DIR>/stress-r<k>.md --schema <本目录>/references/counterexample.schema.json --title "反例测试第 <k> 轮"
```

代码模式下对象涉及请求入口、权限、文件或 URL 处理时，同时派出只读的校验点盘点（`checks-r<k>`，见 counterexample.md），访问控制这一维度由它负责。

## 3. 分诊

每个反例给一个结论，写进 `<DIR>/rounds/r<k>.md`：

| 结论 | 依据 |
|---|---|
| 证实 | 你亲自在它的工作区里重跑复现测试复现了；或推理链每一步都能在代码或方案里找到对应 |
| 存疑 | 依赖你无法确认的外部条件（部署环境、流量规模、下游行为） |
| 驳回 | 前提不成立、已有防护（指出位置）、或超出对象的职责；必须附证据 |

复现测试必须亲自重跑，不能只看它写的 confidence，只看能判定成立与否的那几行输出。

## 4. 补强

只审不修时整步跳过：证实项连同修复建议写进 rounds/r1.md，直接到第 6 步。

- 证实项：critical、high 必须补强；medium 看成本；low 记下。
- **方案模式**：直接改方案文件，把补强写进对应章节，不附在文末。
- **代码模式**：修复落在 caron 的工作区，不提交。每个修复都把复现测试转成正式的回归测试（测试名描述被保护的行为，不用反例编号）。按量分三档：
  - 小活（一个文件约 20 行以内、修法已定，连同回归测试都很小）：你直接在工作区改；
  - 其余修法明确的：本轮的证实项合成一次，按 orca-dispatch-fix 在你的对话里做（`--target` 是工作区，`--repro` 是反例工作区里的 repro 目录，`--no-regress`）；
  - 需要重新设计的（改接口契约、跨多个模块）：不在这里修，写进 `<DIR>/followup.md`（问题、证据、约束、建议方向），收尾时交给 Topic 推进。
- **回归**：本轮有代码改动时，按 orca-dispatch-test 的执行模式在你的对话里回归本轮改动的文件。修复引入的失败当作新的证实项再修一次（同一轮最多补修 2 次，仍失败就写进残余风险）。回归通过后重新快照 `SNAP`。
- 存疑项：写清需要什么信息才能下结论。

每轮给 caron 一句摘要：`第 k 轮：反例 N 条 → 证实 a / 存疑 b / 驳回 c；补强：…；回归：PASS | FAIL`。

## 5. 复查

- 方案模式：把 counterexample.md 的“复查提示”（附更新后的方案）`send` 给 `stress-r1`，同一个子 agent 接着复查。
- 代码模式：回收上一轮的反例子 agent（复现已转成回归测试就 `--discard`），对新快照开 `stress-r<k+1>`，把之前各轮的反例和处理结果写进复查提示；校验点盘点同样开新的。

回到第 3 步。满足任一就停：子 agent 给出 HOLDS，或本轮没有新的 critical/high 证实项；已经跑满 3 轮；连续两轮反例全部被驳回（僵持，把争议点拍板交给 caron）。

## 6. 收尾

1. **过度设计检查**（方案模式、要修时）：回看各轮补强，有没有为推测性风险加的重型机制、只用一次的抽象、“以后可能用到”的配置，精简到与已证实风险相称。
2. 回收所有子 agent。
3. 最终结论补进 cross.md：一句话说现在能不能放心往下走、还剩什么风险；交叉审查的计数（共识 / 各方单独提出 → 成立、不成立、存疑）；反例的轮数和最终状态；残余风险和待决事项。
4. `ocd task finish`：结论写那一句话，`--artifact` 带上 cross.md、rounds/、followup.md（有的话），方案模式再带上改过的方案文件。followup.md 不为空时，结论里写明“有 N 个问题需要重新设计”，Topic 对话会建议 design 或 dev。

## 守则

- 子 agent 写的复现测试不会自动进入 caron 的代码，转成回归测试在补强阶段完成。
- 你是裁判：反例成立就改，证据不足就存疑，不因为对方坚持就让步，也不因为想收尾就驳回。
