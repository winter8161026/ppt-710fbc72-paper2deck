# 输入输出契约（input/output contract）

脚本对 `/input/case.json` 做容错发现；科学内容以论文原文为准，绝不补造。

## 输入 `/input/case.json`

```json
{
  "case_id": "PPT-EXAMPLE-001",
  "paper": "paper.pdf",
  "template": "template.pptx",
  "audience": "同行研究者",
  "time_minutes": 10,
  "slide_limit": 10,
  "output_contract": {"required": ["case_id", "status", "deck", "slide_count", "evidence_map"]}
}
```

### 字段容错映射

| 语义 | 识别到的键 |
|---|---|
| 案例 id | `case_id` / `caseId` / `id` / `name` |
| 论文 | `paper` / `paper_path` / `source` / `manuscript` / `materials` |
| 模板 | `template` / `template_path` / `deck_template` / `theme` |
| 起始 deck（内容来源） | `starting_deck` / `source_deck` / `input_deck` / `existing_deck` / `base_deck` / `initial_deck` / `original_deck` / `deck_path` / `source_pptx` / `input_pptx` |
| 内容来源提示 | `content_source`（`edit` / `migrate` / `revise` / `starting_deck` 等表示「保留起始稿内容」） |
| 听众 | `audience` / `target_audience` |
| 时长(分) | `time_minutes` / `duration_minutes` / `talk_time` |
| 页数上限 | `slide_limit` / `max_slides` / `page_limit` |
| 输出契约 | `output_contract` / `contract` / `outputContract` |

论文/模板未显式给定时，按扩展名在输入目录内自动查找（论文 `.pdf/.md/.txt/.tex`，
模板 `.pptx`）。`case.json`/plan/edit JSON 读取兼容 UTF-8 BOM（`utf-8-sig`）。

**PPTX 的角色判定**（`inspect` 输出 `content_source` 与判定依据）：`template` 键指向的
pptx 是模板；`starting_deck` 键（或上表别名）指向的是内容来源。两者同时给出 = 迁移到模板
（`content_source=starting_deck`）。只有 `starting_deck` 一份 pptx 时：`content_source`/
`mode` 等提示含 `edit`/`migrate`/`revise` 等迁移含义则迁移到内置母版（`template.mode:
from-scratch`），否则沿用旧行为把它当作模板。只有 `template` 一份 pptx 时为普通模板套用；
此时若提示要求迁移但没有起始 deck，会告警并改为从论文起草。输入目录有两份未标注的 pptx
时，文件名含 `template`/`模板`/`layout` 的作模板，另一份作起始 deck（告警说明）；
都不像模板时取第一个作模板并告警。判定结果写入 `result.json.content_source`
（`paper` | `starting_deck`）。

## 论文解析（`paper.py`）

- PDF：优先 `pdftotext -layout <file> -`（PATH / `PDFTOTEXT` / bundled Bohrium poppler
  路径）；失败则 `pypdf` 回退；都不行如实记录，不 OCR。
- Markdown/文本：UTF-8（回退 latin-1）。
- 章节：Markdown `#` 标题、编号标题（`3 Methods` / `3.2 Methods` / `一、引言` / `第三章 方法`）、
  短关键词标题；图/表：`Figure N.` / `Fig. N` / `Table N.` / `图 N` / `表 N`（中文图注须在
  行首或编号后带冒号，`如图1所示` 这类正文引用不算），记录图注/章节/页码；数字+单位抽取
  用于交叉核对。

## 输出 `/app/output`

| 文件 | 说明 |
|---|---|
| `presentation.pptx` | 可编辑 deck（真实 `<a:t>` 文本 + 讲解备注 + 真实嵌入图） |
| `result.json` | `case_id` + `output_contract` 全字段 + `status`/`slides`/`evidence_map`/`cross_checks`/`template`/`figure_handling`/`version`/`preview`/`uncertainty` |
| `plan.json` | 页级主线（kind/title/points/evidence/notes/figures） |
| `evidence.json` | 逐页证据映射 |
| `report.md` | 人读摘要 |
| `changelog.jsonl` | 追加式版本历史（与 work 同步） |
| `run_log.jsonl` | 全部版本的运行/编辑日志（从 changelog 镜像） |
| `diff.json` | 本轮逐页结构 diff |
| `versions/vNNN/plan.json` | 各版页级计划快照 |
| `preview/presentation.pdf`、`preview/slide_*.png`、`preview/contact_sheet.png` | 真实 PDF/PNG 预览；office 可用时用实际 PPTX 渲染，否则 Pillow plan 分镜（明确标记）；外部渲染器输出经 `attach-preview` 登记后也放这里 |
| `migrated_media/` | 仅迁移模式：从起始 deck 抽出的图片（`migrated_sNN_k.ext`），供真实嵌入 |
| `baseline/`、`baseline_comparison.json` | 仅 `compare` 后：同输入构建的基线 deck 与同指标对照结果 |

### `result.json` 关键字段

```json
{
  "case_id": "PPT-EXAMPLE-001",
  "status": "complete | partial",
  "deck": "presentation.pptx",
  "slide_count": 8,
  "title": "…",
  "slides": [{"index": 1, "kind": "result", "title": "…", "evidence": [{"type":"figure","ref":"Figure 1"}], "has_notes": true}],
  "evidence_map": {"slides": [{"slide":1, "evidence":[{"type":"figure","ref":"Figure 1","caption":"…","section":"Results","page":3}]}]},
  "cross_checks": {"issues":[], "summary":{"total":0,"error":0,"warn":0}, "deck": {"ok": true, "slide_parts": 8}, "reader": {"available": true, "reader": "python-pptx", "slides": 8, "pictures": 1, "notes_pages": 8, "placeholders_outside_layout": 0}},
  "template": {"mode": "from-scratch | template-reuse", "layouts_used": ["…"], "layout_names": {"ppt/slideLayouts/slideLayout2.xml": "标题和内容"}, "template_existing_slides_rebuilt": 0, "placeholder_inheritance": {"slides_with_layout_title_ph": 8, "slides_with_layout_body_ph": 7, "slides_with_layout_body_box": 7, "slides_with_picture_container": 1}},
  "figures": {"figures": {"Figure 1": {"path": "figure1.png", "classify": "raster_embed"}}, "tables": {}},
  "figure_handling": {"embedded": ["Figure 1"], "redrawable": [], "cited_only": ["Figure 2"]},
  "version": {"version": 2, "reason": "按评审意见压缩结果页", "timestamp": "…", "diff": {"title_changed": false, "slides_changed": 1, "per_slide": [...]}, "changelog": "changelog.jsonl", "snapshot": "versions/v002/plan.json"},
  "format_audit": {"template": {"mode": "template-reuse", "layouts_used": ["…"], "theme_fonts": {"major_latin": "…", "major_ea": "…"}, "theme_colors": {"accent1": "…"}}, "overflow": {"checked_pages": 7, "pages_with_overflow_risk": 0, "per_page": []}, "figures": {"embedded": [{"ref": "Figure 1", "mode": "contain", "aspect_ratio": 1.3333}]}, "consistency": {"layouts_used": ["…"], "uniform_layout": true, "notes_present": true}},
  "preview": {"source": "pillow_plan_storyboard | libreoffice | libreoffice_pdf_only | <外部渲染器名> | none", "pdf": "preview/presentation.pdf", "images": ["preview/slide_01.png", "…"], "images_source": "libreoffice | pillow_plan_storyboard | null", "external_renderer": {"command": "office-renderer --to pdf --png --out {outdir} {pptx}", "returncode": 0}, "edge_check": {"slides_checked": 8, "slides_with_clip_risk": 0, "any_clip_risk": false}},
  "content_source": "paper | starting_deck",
  "starting_deck": {"path": "…", "source_slide_count": 14, "migrated_slide_count": 14, "pictures_carried": 42, "table_rows_carried": 0, "slides_titled_from_body": 3},
  "external_previews": [{"source": "office-renderer", "pdf": "preview/presentation.pdf", "images": 8}],
  "timing": {"run_seconds": 0.51, "note": "wall-clock for this run/edit"},
  "baseline_comparison": {"file": "baseline_comparison.json", "skill": {"evidence_coverage": 1.0, "notes_coverage": 1.0, "…": "…"}, "baseline_paragraph_split": {"evidence_coverage": 0.0, "…": "…"}, "deltas_skill_minus_baseline": {"evidence_coverage": 1.0, "notes_coverage": 1.0, "overflow_risk_rate": 0.0}},
  "contract_alignment": {"required": 5, "satisfied": 5, "missing": [], "required_files": [], "missing_files": [], "valid": true}
}
```

### 迭代/编辑字段（1.2.0，1.3.0 增强）

- `figure_handling` **始终输出**（有图/无图都给出三类清单）；`figures` 给 `{label: {path, classify}}`。
- `version`：本轮版本号、reason、逐页 diff、changelog/snapshot 位置；`changelog`/`run_log`/
  `diff`/`versions` 也作为顶层字段和 `artifacts` 提供；它们参与合同对齐。
- 编辑：`edit --edit-file` 作用域补丁、`--compress` 确定性压缩、`--expand-file` 追加要点；
  `versions --rollback N` 回退后普通 `run` 即用 `work/plan.json`（或 `run --plan`）。
- `run` 首次无 `work/plan.json` 时用草稿；之后默认沿用 work plan（`--plan` 显式覆盖）。

### 模板与格式审计（1.4.0；1.6.0 增加占位符继承）

- `format_audit`：`template`（套用方式/版式名/主题字体色板/继承，`placeholder_inheritance`
  统计继承版式标题/正文占位符、使用版式几何、图片落入版式正文框的页数）、`overflow`
  （逐页溢出启发式估算；模板场景下容量取自版式/母版占位符几何）、`figures`（图表缩放
  mode/aspect_ratio）、`consistency`（批量一致性）。
- 溢出估算是确定性启发式（CJK≈1.0em、Latin≈0.55em），**不是渲染结果**；真实溢出以
  `preview` 渲染为准。

### 起始 deck 迁移（1.6.0）

- `content_source=starting_deck` 时，plan 由 `migrate.plan_from_deck` 生成：每页
  `title / points / notes / figures` 来自源 deck 同一页（文字不改），`evidence` 为
  `{"type": "slide", "ref": "starting deck slide N"}`，`source_slide`/`source_layout`
  记录来源。数字交叉核对以源 deck 全文为准；图/表编号核对不适用（跳过）。
- 源页没有标题占位符且首段很短时，首段提升为标题并记 `title_from_body: true`；纯图片页
  保持为内容页；表格行按 ` | ` 拼接为要点；源页无备注记 `missing_notes`（warn）；
  源页数超过 `slide_limit` 只告警不丢页。
- 迁移稿的版式/母版/主题来自模板（或内置母版），不来自源 deck。

### 外部渲染预览（1.6.0；1.7.0 增加 `--renderer`）

- 方式 A：`run --renderer "<命令> {pptx} {outdir}"`（或环境变量 `OFFICE_RENDERER_CMD`）。`{pptx}` 替换为
  deck 路径、`{outdir}` 为 `preview/` 目录；渲染器写进该目录的 PDF/PNG 被登记为预览
  （PDF → `presentation.pdf`，PNG 按文件名顺序 → `slide_NN.png`），`preview.source` 为命令名，
  `preview.external_renderer` 记录命令与返回码。失败时记 `external_renderer.error` 并回退到
  soffice / Pillow。`preview.images_source` 标明 PNG 是真实渲染还是 Pillow 分镜。
- 方式 B：`attach-preview --out --pdf --png-dir --source`：复制已有 PDF/PNG 到 `preview/`，对 PNG 做
  边缘裁切检测，改写 `result.preview`（`source` 为 `--source`，`office` 标外部渲染器，
  `warnings` 注明非本 Skill 生成），并追加 `external_previews` 记录。非 PDF 文件退出 `2`。

### 对照运行（1.7.0）

- `compare --input --out`（先 `run`）：读取 `out/plan.json` 与 deck，从同一输入构建基线并写入
  `out/baseline/baseline_paragraph_split.pptx`（及 python-pptx 可用时的 `baseline_python_pptx.pptx`），
  `out/baseline_comparison.json` 给出双方指标与差值；`result.json.baseline_comparison` 为摘要。
- 指标与 `result.quality` 同源（`contract.compute_quality` + `format.audit`）：`evidence_coverage`、
  `notes_coverage`、`avg_points_per_slide`、`overflow_risk_rate`、`pages_with_overflow_risk`、
  `figure_handling`、`run_seconds`/`build_seconds`。基线是代理，文件中注明。

### 接口字段与保底结果（1.8.0）

- `init --input --out --work` 先写保底 `result.json`：`output_contract` 的每个字段（对象、字段列表、
  `fields`/`properties` 均可；列表形式不再被丢弃）以 `null` + `null_reasons` 出现，`status=running`。
- `run` 结束时由真实产物填充：`editable_source`（路径/格式/SHA-256/字节/页数）、`exported_artifacts`
  （全部交付文件，`result.json` 自身除外）、`rendered_preview`（PDF/PNG、来源、`real_render`、边缘检查）、
  `entity_relation_table`（JSON/CSV 与实体/关系统计）、`verification_report`（JSON/MD 与核对摘要）、
  `sources`（输入材料的角色/路径/SHA-256）。
- `uncertainty` 为对象列表 `{category, note, source}`，类别只有 `material_missing` / `cannot_judge` /
  `run_failed`；无法产生的声明字段额外生成一条 `material_missing` 记录。
- `change_records`：`init` → `run` → `build` → `result` 的时间戳记录；多次运行保留历史。
- `check` 复核接口字段：可编辑源与导出文件的 SHA-256、关系表文件存在、不确定性类别合法、
  `null_without_reason` / `null_reason_stale`（warn）。

### `output_contract` 对齐

支持 flat map、字段列表、`fields` dict、JSON-Schema-like（`required`+`properties`）、
`required_outputs`/`required_files`/`file_map`。

- 必需字段逐项检查；可推导别名（`id→case_id`、`presentation/pptx/deck_file→deck`、
  `evidence→evidence_map`、`preview/pdf→preview_pdf`、`report` 等）自动回填；无法推导的
  以 `null` 占位并记 `contract_alignment.missing`，不编造，`status` 降 `partial`。
- 必需文件在全部产物写完后检查：存在的记 `satisfied_files`；已知等价产物可复制到合同
  路径并记 `materialized_files`；仍缺失记 `missing_files` 并降 `partial`。
- 独立 `check` 重读 `result.json`，复核合同缺失与预览文件。
