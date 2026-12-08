# oc-dispatch

基于 Orca 的派发工作流：一个常驻的调度机器人当负责人，Topic 和 Task 都是它名下的事项，每个 Task 由它新开的对话执行，调研、审查、开发、修复、测试、复盘六类任务按 `orca-dispatch-*` skill 的流程派给最合适的子 agent，用完即回收。

方案见 [docs/design.html](docs/design.html)。当前处于第 0 阶段：实测方案依赖的 Orca 能力。
