# 证据映射与交叉核对规则（evidence rules）

本文件是 `evidence.py` / `checks.py` 的行为说明。目标：让每页都能回溯到论文的
图/表/章节/页码，并防止「图号错位」「数字漂移」「把示意图当数据」三类错误。

## 证据映射

每页 `evidence` 为数组，每项：

```json
{"type": "figure|table|section|page", "ref": "Figure 2", "section": "Results", "page": 3, "caption": "…"}
```

- `figure`/`table`：`ref` 为 `Figure N` / `Table N`；脚本回填 `caption`/`section`/`page`。
- `section`：`ref` 为章节名；用于 problem/method/discussion/conclusion 页。
- `page`：PDF 页码（来自 `pdftotext` 分页符）；Markdown 输入无分页时页码缺省。

## 图/表编号交叉核对（`figure_ref_missing` / `table_ref_missing`）

页面上（标题+要点+`figure_refs`+证据）出现的每个 `Figure N` / `Table N` 都要在
论文图/表索引中存在。否则记 `severity: error`，`status` 降 `partial`。
**论文索引为空时也不会静默通过**：若页面引用了 Figure/Table 编号但论文未抽出任何
图/表，仍按 `figure_ref_missing` / `table_ref_missing` 报错（detail 注明索引为空）。

## 数字与单位核对（`number_not_found`）

页面上「数字+单位」组合（`0.91 Dice`、`12%`、`0.4 nm` 等）若在论文正文（去掉全部
空白后）找不到逐字匹配，记 `severity: error`（`number_not_found`），`status` 降
`partial`——可能被改写、单位不符或正则边界；回论文原文核对后改为逐字引用再重跑。
无单位数字（如 `32 layers`、`Figure 2`）不由该规则检查；它们由原文引用/图号核对覆盖。

## 处理建议

| 结果 | 含义 | 处理 |
|---|---|---|
| `figure_ref_missing` | 引用不存在的图号 | 改 `plan.json` 引用或补真实图号 |
| `table_ref_missing` | 引用不存在的表号 | 同上 |
| `number_not_found` | 数字/单位可能被改写 | 回论文原文核对，改为逐字引用后重跑（error 会阻断 complete） |

交叉核对是证据，不是官方评审；它帮助发现问题，不替代人工核对。
