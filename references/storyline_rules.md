# 主线与页结构规则（storyline rules）

本文件是 `storyline.py` 的行为说明。原则：**先逐字引用，再允许改写**——默认草稿引用
论文原句以保证数字/结论不漂移，Agent 可改写为短语，但改写不得改变事实。

## 默认页序

| 序号 | kind | 内容 | 来源 |
|---|---|---|---|
| 1 | title | 论文标题 + 听众/时长 | 论文标题行 |
| 2 | problem | 研究问题/动机（2 句） | Abstract/Introduction |
| 3 | method | 方法要点（≤3 句） | Methods/Approach |
| 4..n | result | 每图/每表一页（图注为要点） | Results 的 Figure/Table 图注 |
| n+1 | discussion | 局限与讨论（若可提取） | Discussion/Limitations |
| 末 | conclusion | 结论（1–2 句） | Conclusion/Abstract |

## 页数预算

- 目标页数受 `slide_limit` 约束；超限时从 result 页开始合并（多图合并为「结果概览」），
  再砍 discussion。
- 图/表过多时按预算截断，其余不丢弃但不在默认 deck 中出现（可经 `plan.json` 调整）。

## 句子抽取

- `_sentences`：按句号/问号/叹号分句，只取长度 >20 字符的实质句。
- `_find_sentences`：在目标章节里按关键词（`problem`、`however`、`limitation`、
  `future work`、`propose`、`present` 等）找句子，找不到则退回前 N 句。
- 找不到可提取内容时写占位「（论文未提供可提取的 …）」，不编造。

## 改写约束（Agent 侧）

1. 一条要点一个主张，写成短语，不整段搬运。
2. 数字、单位、方法名、结论必须与论文一致；改写只压缩句式，不压缩科学限定语。
3. 单页要点数按信息密度控制；超长页由 `uncertainty` 提示，人工精简。

## 讲解备注

- 与页面内容分离：写过渡、强调点、被追问时的补充证据，不照读页面。
- 默认模板已写入 `notes`；Agent 可按演讲节奏改写。
