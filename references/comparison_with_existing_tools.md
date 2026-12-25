# 与现有工具的对照（comparison with existing tools）

本文件说明 paper2deck 与三类现成方案的能力边界，并给出用**同一输入、同一指标**测得的对照数字。
能力对照来自各工具的官方文档（链接见文末），数字来自 `python scripts/paper2deck.py compare`
（可复跑）；两者都不等于平台基础 Agent 的表现，也不代表官方评分。

## 能力对照

| 能力 | Pandoc（pptx writer） | Marp CLI | python-pptx（常规用法） | paper2deck |
|---|---|---|---|---|
| 输入 → 页 | Markdown 标题层级决定分页（`--slide-level`） | Markdown（Marpit）分页 | 手写代码逐页填充 | 论文（PDF/MD/TXT）或起始 deck → 按论文类型起草主线，受页数上限约束 |
| 套用指定模板 | `--reference-doc` 指定模板；按固定英文名选用其中的版式（Title Slide / Section Header / Two Content / Comparison / Content with Caption / Blank / Title and Content） | 不套用 PPTX 模板（主题由 CSS 决定） | `Presentation(template)` 后用 `slide_layouts[i]` 建页 | 复制母版/版式/主题/媒体；按中英文版式名或占位符类型选版式；页占位符继承版式 `type`/`idx`，几何按版式→母版解析 |
| 可编辑文本 | 是（占位符文本） | 默认 `--pptx` 为**预渲染背景图，内容不可修改**；`--pptx-editable` 为实验性，官方说明其还原度更低且不支持演讲者备注 | 是 | 是（真实 `<a:t>` 文本运行 + 备注） |
| 图表 | 图片按 Markdown 插入 | 渲染为页面的一部分 | 手动 `add_picture` | 真实位图等比 contain 嵌入；SVG 记为可重绘；CSV/TSV/JSON 数据源可用 matplotlib 真实重绘；无图只引用、不放占位 |
| 证据映射与核对 | 无 | 无 | 无 | 每页回溯到图/表/章节/页码（迁移稿回溯到源页）；图/表编号与数字+单位交叉核对；页级金标准自检 |
| 演讲者备注 | `::: notes` 区域写入备注 | 默认 pptx 支持备注；`--pptx-editable` 不支持 | 可写 | 每页备注与页面文字分离生成，可 `edit` |
| 迁移已有演示稿 | 可读 pptx 为 Markdown 再写回（结构扁平化） | 无 | 手写代码 | `starting_deck` 逐页迁移标题/要点/备注/图片到目标模板 |
| 版本与回退 | 无 | 无 | 无 | 每次 run/edit 追加版本、逐页 diff、快照、`rollback` |
| 对照运行 | 无 | 无 | 无 | `compare`：同输入构建两种基线并用相同指标对照 |
| 格式审计 | 无 | 无 | 无 | 占位符继承统计、基于版式几何的溢出估算、主题字体/色板、图表缩放、批量一致性；边缘裁切检测 |
| 独立读取验证 | — | — | 本身即读取器 | `check` 在 python-pptx 可用时用它独立打开 deck，并核对每页占位符 idx 存在于其版式 |

边界：Pandoc 与 Marp 的目标是「Markdown → 演示」，不处理论文结构、证据与模板占位符几何；python-pptx 是库，
上述能力都要自行实现。paper2deck 不做图形设计、动画、SmartArt 与公式 OCR，迁移时不保留源 deck 的版式与组合形状排版。

## 同输入对照（最小示例 `examples/minimal_case`）

运行环境：Windows，Python 3.12.14，python-pptx 1.0.2，无 office 渲染器。命令：

```bash
python scripts/paper2deck.py run --input examples/minimal_case --out /tmp/cmp/out --work /tmp/cmp/work
python scripts/paper2deck.py compare --input examples/minimal_case --out /tmp/cmp/out
```

| 指标（同一函数计算） | paper2deck | 基线 A：段落分页 | 基线 B：python-pptx 默认版式 |
|---|---|---|---|
| 页数 | 8（封面→问题→方法→结果×3→讨论→结论） | 4（标题页 + 3 组段落） | 4 |
| 证据覆盖率 | 1.0 | 0.0 | 0.0 |
| 备注覆盖率 | 1.0 | 0.0 | 0.0 |
| 每页平均要点数 | 1.14（短语级） | 2.67（整段） | 2.67（整段） |
| 溢出风险页 | 0 | 0 | 未按其页面尺寸测量 |
| 图表处理 | 3 个图/表引用（示例无图像文件） | 不识别图表 | 不识别图表 |
| 生成耗时 | 0.51 s（含核对、预览、版本） | 0.00 s | 0.23 s |

基线 A 是「把段落按长度分组、首句作标题」的文本 deck；基线 B 用 python-pptx 的 `Title Slide` /
`Title and Content` 版式填充同一段落计划。两者都没有证据、备注、图表识别与核对，因此对照反映的是
**方法差异**（结构与可核验性），不是排版美观程度；美观程度需由真实渲染与人工评价。
在有模板的案例中，基线 B 还会把文本放进模板的默认占位符，不处理占位符 idx/几何与图片区切分。

## 基线的定义与局限

- 基线由 `paper2deck/baseline.py` 确定性生成，输入与 Skill 运行相同（论文全文或源 deck 页），
  指标由 `contract.compute_quality` 与 `format.audit` 对双方同样计算；结果写入 `baseline_comparison.json`，
  `result.json.baseline_comparison` 为摘要。
- 基线不是平台的基础 Agent（DeepSeek Harness + deepseek-flash 不加载本 Skill）。平台的基础 Agent 可能
  使用 python-pptx 或直接写 OOXML，其表现可能优于或劣于基线 B；本对照只证明「在同一输入上，本 Skill 的
  方法相对直接的段落分页/默认版式填充带来可测量的差异」。
- 复现任何案例：先 `run`，再 `compare`；也可在迁移稿上运行（基线只复制文字，不复制图片与备注）。

## 来源

- Pandoc User's Guide，PowerPoint presentation 一节（版式选择与 `--reference-doc`）：<https://pandoc.org/MANUAL.html#powerpoint-presentation>
- Marp CLI README（`--pptx` 为预渲染背景图；`--pptx-editable` 为实验性）：<https://github.com/marp-team/marp-cli>
- python-pptx Getting Started（`slide_layouts[i]` 与 `placeholders[1]` 的常规用法）：<https://python-pptx.readthedocs.io/en/latest/user/quickstart.html>
