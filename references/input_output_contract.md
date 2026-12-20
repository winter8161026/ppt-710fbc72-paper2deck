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
| 听众 | `audience` / `target_audience` |
| 时长(分) | `time_minutes` / `duration_minutes` / `talk_time` |
| 页数上限 | `slide_limit` / `max_slides` / `page_limit` |
| 输出契约 | `output_contract` / `contract` / `outputContract` |

论文/模板未显式给定时，按扩展名在输入目录内自动查找（论文 `.pdf/.md/.txt/.tex`，
模板 `.pptx`）。`case.json`/plan/edit JSON 读取兼容 UTF-8 BOM（`utf-8-sig`）。

## 论文解析（`paper.py`）

- PDF：优先 `pdftotext -layout <file> -`（PATH / `PDFTOTEXT` / bundled Bohrium poppler
  路径）；失败则 `pypdf` 回退；都不行如实记录，不 OCR。
- Markdown/文本：UTF-8（回退 latin-1）。
- 章节：Markdown `#` 标题、编号标题、短关键词标题；图/表：`Figure N.` / `Fig. N` /
  `Table N.`，记录图注/章节/页码；数字+单位抽取用于交叉核对。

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
| `preview/presentation.pdf`、`preview/slide_*.png`、`preview/contact_sheet.png` | 真实 PDF/PNG 预览；office 可用时用实际 PPTX 渲染，否则 Pillow plan 分镜（明确标记） |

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
  "cross_checks": {"issues":[], "summary":{"total":0,"error":0,"warn":0}},
  "template": {"mode": "from-scratch | template-reuse", "layouts_used": ["…"], "template_existing_slides_rebuilt": 0},
  "figures": {"figures": {"Figure 1": {"path": "figure1.png", "classify": "raster_embed"}}, "tables": {}},
  "figure_handling": {"embedded": ["Figure 1"], "redrawable": [], "cited_only": ["Figure 2"]},
  "version": {"version": 2, "reason": "按评审意见压缩结果页", "timestamp": "…", "diff": {"title_changed": false, "slides_changed": 1, "per_slide": [...]}, "changelog": "changelog.jsonl", "snapshot": "versions/v002/plan.json"},
  "format_audit": {"template": {"mode": "template-reuse", "layouts_used": ["…"], "theme_fonts": {"major_latin": "…", "major_ea": "…"}, "theme_colors": {"accent1": "…"}}, "overflow": {"checked_pages": 7, "pages_with_overflow_risk": 0, "per_page": []}, "figures": {"embedded": [{"ref": "Figure 1", "mode": "contain", "aspect_ratio": 1.3333}]}, "consistency": {"layouts_used": ["…"], "uniform_layout": true, "notes_present": true}},
  "preview": {"source": "pillow_plan_storyboard | libreoffice | libreoffice_pdf_only | none", "pdf": "preview/presentation.pdf", "images": ["preview/slide_01.png", "…"]},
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

### 模板与格式审计（1.4.0）

- `format_audit`：`template`（套用方式/版式/主题字体色板/继承）、`overflow`（逐页溢出
  启发式估算）、`figures`（图表缩放 mode/aspect_ratio）、`consistency`（批量一致性）。
- 溢出估算是确定性启发式（CJK≈1.0em、Latin≈0.55em），**不是渲染结果**；真实溢出以
  `preview` 渲染为准。
- 模板字段别名含 `source_deck`/`starting_deck`/`input_deck`/`existing_deck`/`base_deck` 等，
  起始 deck 与空白模板统一按「复用其母版/版式」处理。

### `output_contract` 对齐

支持 flat map、字段列表、`fields` dict、JSON-Schema-like（`required`+`properties`）、
`required_outputs`/`required_files`/`file_map`。

- 必需字段逐项检查；可推导别名（`id→case_id`、`presentation/pptx/deck_file→deck`、
  `evidence→evidence_map`、`preview/pdf→preview_pdf`、`report` 等）自动回填；无法推导的
  以 `null` 占位并记 `contract_alignment.missing`，不编造，`status` 降 `partial`。
- 必需文件在全部产物写完后检查：存在的记 `satisfied_files`；已知等价产物可复制到合同
  路径并记 `materialized_files`；仍缺失记 `missing_files` 并降 `partial`。
- 独立 `check` 重读 `result.json`，复核合同缺失与预览文件。
