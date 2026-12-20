# 版本与回退规则（versioning）

演示稿是多轮产物，必须能回答「这一轮改了什么、为什么改、改坏怎么回退」。本模块用
**页级计划（plan.json）** 作为版本化单元，而非二进制 PPTX diff。

## 版本记录（1.3.0 起 work 与 output 双写）

- `/app/work/changelog.jsonl`：追加式（不重写历史），每行一个版本：
  `{version, timestamp, reason, case_id, slide_count, summary, diff, plan_snapshot}`。
- `/app/work/versions/vNNN/plan.json`：每版页级计划快照。
- `/app/output/changelog.jsonl`：同上，镜像到交付目录（供评审无需 work 即可复核）。
- `/app/output/run_log.jsonl`：从 changelog 重新生成的完整运行/编辑日志（每版一行，
  含 summary/diff/plan_snapshot）。
- `/app/output/diff.json`：本轮逐页 diff。
- `/app/output/versions/vNNN/plan.json`：各版 plan 快照镜像。
- `result.json.version`：本轮 `{version, reason, timestamp, diff, changelog, snapshot}`；
  `result.artifacts` 登记 `changelog`/`run_log`/`diff`/`versions`。
- 这些迭代字段也会参与 `output_contract` 对齐：若合同要求 `version`/`changelog` 等，
  `cli` 在版本记录产生后会重新 align 并（无缺失/无 check error 时）恢复 `complete`。

## 逐页 diff（结构对比）

`diff_plans(before, after)` 输出：
- `title_changed`：标题是否变。
- `slides_changed`：发生变化的页数。
- `per_slide`：每页 `{slide, added|removed|changed:{field:{before,after}}}`，
  字段覆盖 `kind/title/subtitle/points/notes/evidence/figures/figure_refs`。

只有值变化才记录；`evidence` 与 `figures` 也纳入 diff，因此「改证据定位/换图」同样可追溯。

## 编辑与回退

- `edit --edit-file`：只改指定的页/字段（作用域补丁），未列出的字段/页面不动；
  `--compress` 确定性截断要点（加省略号并记数量）；`--expand-file` 追加要点。
- `edit` 基于 `/app/work/plan.json`（上次版本），并写新版本；不会从草稿重来。
- `versions --rollback N`：把 `versions/vNNN/plan.json` 复制回 `work/plan.json`。
- **回退后复现**：直接 `run` 即可（1.3.0 起 `run` 优先用 `work/plan.json`，不再重新
  起草）；也可显式 `run --plan /app/work/plan.json`。回退后下一次运行产生新的版本号
  （不删历史），diff 相对被回退的当前 plan 计算。
- 版本号单调递增；交付版 = 最高版本号；`changelog.jsonl`、`run_log.jsonl`、
  `diff.json`、`versions/` 一并保留供他人复核。

## 诚实性

- `reason` 由调用方填写，写清动机；Skill 不臆造「为什么」。
- 快照只存 plan（文本 JSON），不存二进制 deck；复现时按 plan + 同一模板/论文重生成，
  保证可核验、可复跑。
- `edit` 不是自由改写：数字/单位/图表编号仍由交叉核对把关；压缩可能截断科学句子，
  截断加 `…` 并在版本里可查，Agent 应复核截断后的科学限定语。
