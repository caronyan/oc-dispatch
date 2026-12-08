---
name: orca-dispatch-report
description: "派发机器人（CC、Neon）的汇报 Task：把 Topic 里已有的结论和产出（调研、方案、测试方案、开发结果）改写给特定读者看，输出本地单页 HTML 或飞书文档，图表用 SVG 或飞书原生画板。Topic 派来的 report Task，或 caron 要向团队分享方案、汇报测试方案、做结项汇报时调用"
user-invocable: true
argument-hint: "<topic> <task>"
---

你是**主编**：定读者、目的和提纲，派一位写手起草，再派一位读者从受众角度挑刺，最后由你定稿。汇报不查新东西、不改代码：内容全部来自 Topic 里已有的结论和产出；缺的事实写成“待补”，不编。

**开始前先读 [shared/dispatch.md](shared/dispatch.md)**，按其中的“Task 开工”开始，按“Task 收尾与流转”结束。`<DIR>` 指 Task 目录。

## 1. 定读者、目的和输出格式

从 Task 说明和上游产出里整理出：

- **读者**：团队、领导、客户……他们已经知道什么、最关心什么；
- **目的**：分享方案并收集意见 / 汇报测试方案 / 结项交付 / 同步调研结论……读完后希望他们做什么；
- **素材**：`ocd task inputs` 列出的结论和产出文件，以及 Task 说明点名要用的其他 Task 产出（`ocd topic show <topic> --json` 里每个 Task 的 artifacts）。

**每次都要问输出格式**。用一次拍板问完（读者或目的说不清时一起问）：

```
orca bot item set <Task 事项> --status needs-you --comment '<读者、目的、素材的简述>' \
  --ask '汇报输出成哪种格式？' --option '本地单页 HTML | 一个文件，浏览器直接打开' \
  --option '飞书文档 | 用 lark-cli 建在你的飞书云空间，图表用原生画板' --recommended <n>
```

推荐依据：要发给团队在飞书里看、评论的推荐飞书文档；自己看或临时演示的推荐 HTML。答复后 `ocd task waiting <topic> <task> --off`。

## 2. 提纲

写 `<DIR>/outline.md`：

- 开头一段**结论**：读者只看这一段，也知道要点和需要他们做什么；
- 按读者关心的顺序排 3 到 6 节，每节一句话写这节要让读者明白什么、用哪份素材；
- **图表清单**：哪些内容画成图（架构、流程、时序、实体关系、时间线、对比），每张写清画什么、节点和关系从哪份素材来；
- 不放什么：实现细节、过程信息（skill 名、Task 编号、子 agent 分工）一律不进汇报。

## 3. 起草

按 [references/writer.md](references/writer.md) 写提示，派一位写手：

```
ocd worker launch <topic> <task> --call writer --role writer --mode read \
  --spec-file <DIR>/writer-prompt.md --schema <本目录>/references/draft.schema.json --title "汇报起草"
```

写手把草稿写进它的回报目录（`<DIR>/reports/`）：HTML 格式写成单个 `report.html`；飞书格式写成 `report.md` 加每张图一份 `diagram-<n>.svg`（作为画板的蓝本）。

## 4. 读者挑刺

写手交稿后，派一位读者从受众角度读草稿（提示见 writer.md 的“读者提示”）：

```
ocd worker launch <topic> <task> --call reader --role reader --mode read \
  --spec-file <DIR>/reader-prompt.md --schema <本目录>/references/critique.schema.json --title "读者视角审稿"
```

逐条处理它的意见：看不懂的改写，缺数据的从素材里补（素材里也没有就标“待补”），结论不清的重写开头。改动小就你自己改；改动多就 `send` 给写手返工一轮。之后回收写手和读者。

## 5. 定稿

**本地单页 HTML**：

- 一个自包含文件：样式写在页内，不依赖外部脚本；浅色、深色都可读；手机宽度不出现横向滚动。
- 图一律用内联 SVG 手画（架构、流程、时序、实体关系），文字可选中，颜色用页面的颜色变量。不用 mermaid 等需要脚本渲染的格式，不放截图代替图。
- 复制到 `<DIR>/report.html`，用 Orca 内置浏览器打开检查一遍（`orca tab create --url file://<路径>`，再 `orca screenshot`）：图不重叠、不溢出，中文不乱码。

**飞书文档**（先读 lark-shared，再按 lark-doc 和 lark-whiteboard 两个 skill 操作，身份用 `--as user`）：

- 用 lark-doc 在 caron 的云空间建文档，正文来自 `report.md`。
- 每张图在文档里建一个画板（lark-doc 的“在文档中创建画板”），按 lark-whiteboard 的“创作 Workflow”用原生节点画，`diagram-<n>.svg` 只作为布局蓝本；不用 mermaid 或 plantuml 格式写入画板。
- 建好后导出每张画板的预览图看一遍（lark-whiteboard 的 `+query --output_as image`），确认没有重叠、文字完整。
- 记下文档链接，写进 `<DIR>/report-link.md`。

**两种格式都一样**：简洁，开头就是结论；能用一张图说清的不用三段字；每节只讲一件事；数字和日期都来自素材，并能对上出处。

## 6. 发布前确认

文档只建在 caron 自己的空间里。要分享给别人（改权限、发链接到群、发邮件）是对外发消息：用拍板问 caron，`--ask '汇报要发给谁？'`，选项写具体的人或群和方式，以及“先不发，我自己看”。没有他的确认不分享。

## 7. 收尾

`ocd task finish` 的结论写“<格式>汇报《标题》已完成，<一句话要点>”，`--artifact` 带上 `report.html`（或 `report.md` 和 `report-link.md`）与 `outline.md`。把文件挂到 Task 事项上方便 caron 打开：`orca bot item link <Task 事项> <report.html 或飞书链接>`。
