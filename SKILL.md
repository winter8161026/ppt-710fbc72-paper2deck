---
name: paper2deck
description: >-
  Turn a paper (PDF/Markdown/text, English or Chinese) — or carry over an existing
  starting deck — into an editable, evidence-traceable academic slide deck that truly
  applies a given PPTX template's master, layouts, placeholders, theme fonts and colors.
  Extracts the narrative line (problem, method, results, limitations, conclusion), maps
  every slide to the paper's figures/tables/sections/pages, fills the template's real
  placeholders, embeds real figure images or cites them, writes speaker notes that do
  not duplicate slide text, cross-checks figure/table numbers and numbers-with-units,
  renders PDF/PNG previews (LibreOffice, Pillow storyboard, or the environment's office
  renderer), audits template/format conformance, versions every run with per-slide diff
  and rollback, and writes a contract-aligned result.json with entity–relation table and
  verification report. Use for 学术PPT模板与格式适配, research talks, lab meetings and
  committee presentations. Never paraphrase facts, never invent figure/table numbers,
  never convert text to pictures, never fake template inheritance.
---

# paper2deck — 学术 PPT 模板与格式适配

把一篇论文/研究材料转成**主线成立、页序可讲、证据可回溯、可编辑、可打开放映**的学术
PPT；若输入已有起始演示稿（`starting_deck`），则把它的每一页原样迁移到目标模板上，不丢页、
不改字、不丢图。所有机械操作由包内 Python 脚本完成（核心生成/核对纯标准库；PDF/PNG 预览用
Pillow、LibreOffice 或环境自带的 office 渲染器；不调用生图服务）。文字始终是 `<a:t>` 文本运行。

运行位置：输入 `/input/case.json` + `/input/task.md`；工作目录 `/app/work`；输出 `/app/output`；
本 Skill 安装在 `/skills/weekly-skill`。单案例预算 64 requests / 900 s / 16384 tokens——按下面的
线性路径执行，不自行发明步骤。

## 0. 硬规则（冲突时先读这节）

1. **先读真实输入**：`/input/task.md`、`/input/case.json`、`find /input -type f`。论文、模板、
   听众/时长/页数上限、`output_contract` 以实际文件为准。输入里的 PPTX 分两种角色：
   `template`（只提供母版/版式）与 `starting_deck`（内容来源，每页原样迁移）；两者同时出现 = 迁移到模板。
2. **不篡改事实**：页面上的数字、单位、方法名、结论与论文一致；图/表编号必须在论文里真实存在。
3. **真正出 deck**：必须产出可编辑 PPTX（真实文本运行 + 讲解备注），不是只写建议。
4. **证据映射是硬要求**：除标题页外每页都能回溯到论文的图/表/章节/页码（迁移稿回溯到源 deck 页）。
5. **备注 ≠ 页面文字**：备注写过渡、强调点、被追问时的补充证据。
6. **诚实**：只有产物、合同字段、独立自检都通过才写 `complete`；做不到的写进 `uncertainty`
   （三类：`material_missing` 材料缺失 / `cannot_judge` 无法判定 / `run_failed` 运行失败），不编造。

## 1. 线性路径（默认 4 步）

```bash
export SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
export PY="${PYTHON:-python3}"          # 无 python3 时用 python
export PYTHONUTF8=1
P2D="$SKILL_DIR/scripts/paper2deck.py"
mkdir -p /app/work /app/output
find /input -maxdepth 3 -type f | sort   # 先看清楚有哪些材料（含 resources/执行契约）

# 步骤 0：保底结果——把 output_contract 的每个字段以 null+原因写入 result.json（status=running）
"$PY" "$P2D" init --input /input --out /app/output --work /app/work

# 步骤 1：一条命令完成 读 case → 解析论文/起始 deck → 起草主线 → 生成 PPTX → 证据映射与备注
#         → 交叉核对 → 预览 → 版本记录 → 写 result.json（含合同字段、实体关系表、验证报告）
"$PY" "$P2D" run --input /input --out /app/output --work /app/work --json

# 步骤 2：用图像查看工具打开 preview/contact_sheet.png（或逐页 PNG）目视检查标题换行、截断、重叠
# 步骤 3：独立复核（重读磁盘上的 deck / 映射 / 合同字段 / 导出文件哈希）
"$PY" "$P2D" check --input /input --out /app/output
```

退出码：`0` = complete；`3` = partial（有产物但自检或合同未全过）；`2` = 用法/输入错误。
`run` 内部会再次写保底结果再构建，因此中途失败也留下合同形状的 `result.json`。

**步骤 2 发现问题时**：改页级内容后重跑（见 §2），不要手改 PPTX。预览来源写在
`result.json.preview.source`：`libreoffice`（真实 PPTX 渲染）、`pillow_plan_storyboard`（按同一
plan 绘制的版面分镜，**不是像素级渲染**）、外部渲染器名。环境提供 office 渲染器时优先用它（§4）。

**最终答复**：deck 路径与页数、`status` 与自检计数、证据映射/交叉核对结果、模板复用与占位符
继承情况、`uncertainty` 中的限制、输出路径。不把本地自检说成官方评分。

## 2. 调整主线：`plan.json` → `run --plan`，或 `edit`

默认草稿逐字引用论文句子（保证数字不漂移）。需要短语化要点、改页序或增删页时，读
`/app/work/plan.json`（`run` 写出的当前计划）修改后重跑：

```bash
"$PY" "$P2D" run --input /input --out /app/output --work /app/work --plan /app/work/plan.json
# 局部改写（未列出的页/字段原样保留）；每次 edit 都重生成、重核对、记版本
"$PY" "$P2D" edit --input /input --out /app/output --work /app/work --edit-file /app/work/edit.json --reason "压缩结果页"
```

`plan.json`：`{"title", "slides":[{"kind": "title|problem|method|result|discussion|conclusion|content",
"title", "points": ["短语级要点"], "evidence": [{"type": "figure|table|section|page|slide", "ref", "page?"}],
"figure_refs": ["Figure 2"], "notes": "过渡/强调/补充证据", "layout": "可选版式名"}]}`。
`edit.json`：`{"edits": [{"index": 2, "title": "...", "points": ["..."]}]}`；`--compress` 确定性压缩要点数。
字段与规则见 `references/plan_schema.md`（本包为 `references/storyline_rules.md`、`evidence_rules.md`）。

**起始 deck 迁移**（`content_source=starting_deck`）：脚本逐页迁移标题/要点/备注/图片到目标模板版式，
证据为 `{"type":"slide","ref":"starting deck slide N"}`；源页无备注只告警不代写；页数超限只告警不丢页，
由你用 `edit` 合并。只有起始 deck 没有模板时迁移到内置极简母版。

## 3. 证据、图表与模板（脚本自动执行，你负责核对）

- **交叉核对**：页面引用的 `Figure N`/`Table N`/`图 N`/`表 N` 必须在论文中存在（否则
  `figure_ref_missing`，error）；「数字+单位」须在论文正文逐字出现（否则 `number_not_found`，error，
  回原文核对，不要静默改数）。两者都会把 `status` 降为 `partial`。
- **图表**：有真实图像文件（`figure1.png` 等）才原样等比嵌入；SVG 记 `redrawable`；CSV/TSV/JSON 数据源
  用 matplotlib 真实重绘；论文提到但无图像/数据的只写「见图 N」文字引用（`cited_only`）。
  **绝不放占位框或臆造曲线**；`result.json.figure_handling` 始终给出三类清单。
- **模板**：复制模板的母版/主题/版式/媒体，在既有 slideLayouts 上重建全部页实例；新页占位符继承所选
  版式的 `type`/`idx`，几何按版式→母版解析；按版式名选标题页/内容页（中英文名均识别）。无模板用内置
  16:9 极简母版（`mode: from-scratch`）。长标题/长要点不自动裁字：`format_audit.overflow` 标出风险页，
  应精简要点而不是缩小字号。
- **实体关系表**：`entity_relation_table.json/.csv` 列出 slide→claim→point/evidence、slide→figure→来源、
  slide→layout、数字在源文本中的逐字命中；它是从构建 deck 的 plan/evidence 派生的，用于逐条复核。

## 4. 预览与外部 office 渲染器

`run` 生成 `preview/presentation.pdf`、`preview/slide_NN.png`、`preview/contact_sheet.png`。
有 `soffice`/`libreoffice` 时用真实 PPTX 渲染；否则 Pillow 分镜。环境另提供 office 渲染器
（读 `resources`/执行契约得到调用方式）时：

```bash
# A. 命令行渲染器：{pptx} / {outdir} 会被替换；渲染器把 PDF/PNG 写进 {outdir}
"$PY" "$P2D" run --input /input --out /app/output --work /app/work --renderer "office-renderer --to pdf --png --out {outdir} {pptx}"
# B. 任意接口：先用渲染器产出 PDF/PNG，再登记（非 PDF 退出 2）
"$PY" "$P2D" attach-preview --out /app/output --pdf /app/work/rendered.pdf --png-dir /app/work/rendered_pages --source office-renderer
```

两种方式都对每张 PNG 做边缘裁切检测并改写 `result.json.preview`；A 失败时记 `external_renderer.error`
并回退 soffice/Pillow。Pillow 与渲染器都不可用时记 `preview_unavailable`，`status` 为 `partial`，不假装有预览。

## 5. 迭代、对照与复核

```bash
"$PY" "$P2D" versions --work /app/work                                  # 版本列表（每版含逐页 diff 与 plan 快照）
"$PY" "$P2D" versions --work /app/work --rollback 2 --out /app/work/rollback.json   # 回退后直接 run
"$PY" "$P2D" compare --input /input --out /app/output                   # 同输入基线对照（先 run）
```

- 每次 `run`/`edit` 追加一条版本记录（`changelog.jsonl`、`versions/vNNN/plan.json`、`diff.json`，
  在 work 与 output 双写），`--reason` 写明改了什么、为什么。
- `check`：zip/XML/rels 良构、slide 与 notes 部件与 plan 一致、图/表编号与数字核对、页数上限、
  每页标题/备注/证据、合同字段与文件、导出文件哈希、实体关系表文件；有 python-pptx 时独立打开 deck
  核对页数与占位符 `idx`。退出 `0` = 通过。
- `compare`：从同一输入确定性生成段落分页基线（有 python-pptx 时再加默认版式基线），用与 Skill deck
  相同的指标（证据覆盖率、备注覆盖率、要点数、溢出风险页、图表处理、耗时）对照，写
  `baseline_comparison.json`。基线是代理，不是平台基础 Agent；最终答复只给差值，不夸大。

## 6. 结果字段（`result.json`）

`case_id`、`status`、`deck`/`presentation`/`pptx`、`slide_count`、`slides`、`title`、`evidence_map`、
`cross_checks`、`template`、`figure_handling`、`format_audit`、`golden`、`quality`、`preview`、
`version`、`content_source`、`timing`，以及接口字段：

| 字段 | 内容 |
|---|---|
| `editable_source` | `presentation.pptx` 的路径/格式/SHA-256/字节数/页数/可编辑文本与备注声明 |
| `exported_artifacts` | 全部交付文件的路径/类型/SHA-256/字节数（`result.json` 自身除外） |
| `rendered_preview` | PDF/PNG 路径、来源、`real_render` 是否真实渲染、边缘裁切检查 |
| `entity_relation_table` | JSON/CSV 路径与实体/关系统计 |
| `verification_report` | `verification_report.json/.md` 路径、交叉核对摘要、读取器、溢出/裁切计数 |
| `sources` | 输入材料（case/论文/模板/起始 deck）的角色、路径、SHA-256 |
| `uncertainty` | `{category: material_missing|cannot_judge|run_failed, note, source}` 列表 |
| `change_records` | init → run → build → result 的时间戳记录 |
| `null_reasons` / `contract_alignment` | 未产出字段的原因；合同必需字段的满足情况 |

`case.json.output_contract` 声明的其他字段由真实结果按名称回填；无法产生的字段保持 `null` 并在
`null_reasons` 说明，`status` 降为 `partial`。**不要手改 `result.json` 来消除缺项。**

## 7. 失败与边界

| 症状 | 处理 |
|---|---|
| `figure_ref_missing` / `number_not_found`（error） | 引用了不存在的图号或改写了数字；改 plan 后重跑，不静默改数 |
| `preview_unavailable` | Pillow 与渲染器都不可用；安装 Pillow 或用 §4 的渲染器；保持 `partial` |
| PDF 无法解析（加密/扫描件） | 在 `uncertainty` 说明，改用 case 提供的文本版；不 OCR 硬猜 |
| 模板无可用版式/占位符不足 | 按名称→占位符类型回退，仍无则用第一个可用版式并记录；不伪造占位符 |
| 页数超限（`slide_limit`，error） | 用 `edit` 合并相邻结果页，再砍非主线页 |
| `placeholder_not_in_layout` / `reader_slide_count_mismatch` | 版式异常或结构问题；换版式或重新 `run`，`check` 须重新通过 |
| 输入只有一份 PPTX | `inspect --input /input --out /app/work/inspection.json` 给出 `content_source` 与依据 |
| 合同字段为 null | 看 `null_reasons`：材料缺失→补材料；无法产生→在答复中说明，不编造 |

明确不处理：论文结论的科研判断、图形美化、写作润色、公式 OCR、扫描件识别、生图式重绘。
更多情况见 `references/troubleshooting.md`；输入容错映射见 `references/input_output_contract.md`。

## 8. 文件地图

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 本入口/规程 |
| `scripts/paper2deck.py` | CLI：`init / inspect / plan / run / edit / versions / check / compare / attach-preview / version` |
| `scripts/paper2deck/` | `discovery` 读 case 与角色判定、`paper` 论文解析、`migrate` 起始 deck 迁移、`storyline` 主线草稿、`evidence` 证据映射与核对、`figures`/`redraw` 图表嵌入与重绘、`golden` 页级金标准、`deck`/`ooxml` PPTX 生成、`preview` 预览、`format` 格式审计、`editing`/`versioning` 编辑与版本、`relations` 实体关系表、`contract` 结果与合同字段、`checks` 独立验收、`baseline` 对照基线、`cli` |
| `references/` | 输入输出契约、主线/证据/模板/编辑/图表/版本/格式规则、与现有工具对照、验证与限制、故障排查 |
| `examples/` | 标注为合成的最小案例（非官方答案） |
| `SUBMISSION.md` / `README.md` / `CHANGELOG.md` / `NOTICE.md` / `LICENSE` | 提交说明、文档与归属 |
