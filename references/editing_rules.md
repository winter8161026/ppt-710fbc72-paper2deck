# 内容编辑规则（editing）

本 Skill 的编辑是**作用域补丁**：只改指定页的指定字段，其余页、母版、版式、主题不动。
真正的「换受众 / 换语言 / 扩写」是 Agent 的重写任务，本模块负责落地、证据与核对，不代写套话。

## 编辑接口

- `edit --edit-file edit.json`：`{"edits": [{"index": N, "title":..., "points":[...], "notes":..., "evidence":[...]}]}`。
  - `index` 从 1 起（第几页）；未列出的字段原样保留。
  - 字段替换是**整值替换**（`points` 换成新数组），不是字符串拼接。
- `edit --compress`：确定性压缩。默认单页 ≤4 条要点、每条 ≤140 字符；超长截断并加 `…`，
  `compress_plan` 返回截断计数；版本 diff 记录 before/after（CLI 当前不单独打印计数）；
  不留静默丢字。
- `edit --expand-file expand.json`：`{"expand": [{"index": N, "points": ["新要点"]}]}` 追加要点。

## 规则

1. 编辑后**重跑全部交叉核对**（图/表编号、数字+单位）；任何 error 使 `status` 降 `partial`。
2. 术语、符号、数字、单位不得因压缩/改写而改变；改字不改数。
3. 换受众/换语言只改 `points`/`notes` 文本，不改 `evidence` 与 `figure_refs`（证据定位不变）。
4. 每次编辑写版本（强烈建议 `--reason` 写清「为什么改」；未填默认 `edit`），逐页 diff
   记录 before/after。
5. 不能通过编辑把「无证据页」改成有证据——证据来自论文索引，不由编辑注入。

## 受众预置（只描述要做什么，不代写）

`editing.AUDIENCE_PRESETS`：`advisor`（导师：重动机/方法/验证，弱化实现）、`reviewer`
（评审：重新颖/严谨/SOTA 对比/局限）、`peer`（同行：保留方法与参数）、`general`（非本领域：先结论后方法）。
Agent 依据预置写出具体要点，再经 `edit` 落地。
