# 故障排查（troubleshooting）

Agent 运行脚本后，按 `result.json` 的 `status` 与 `cross_checks.issues` 判断下一步。

## `figure_ref_missing` / `table_ref_missing`

页面引用了论文里不存在的图/表号。改 `plan.json` 里该页的 `figure_refs`/`evidence`
为真实图号，或删除该引用，重跑 `run --plan ...`。

## `number_not_found`（error）

页面上的「数字+单位」在论文正文找不到逐字匹配。回论文原文核对该数字是否被改写；
是笔误就改成原文数字；是改写则改为论文原文写法（或在 `plan` 中引用原句）后重跑。
error 会阻断 `complete`，不要静默保留。

## PDF 解析失败 / 无论文

- `pdftotext` 不可用或返回非 0：脚本会尝试 PATH / `PDFTOTEXT` / bundled Bohrium poppler
  路径，再尝试 `pypdf` 回退；看 `result.json.warnings`。都不行时改用 case 提供的 md/txt 版。
- 加密/扫描件 PDF：不 OCR 硬猜，在 `uncertainty` 说明。
- 无论文文件：`status=partial`，如实说明缺输入。

## 模板无可用版式

`template.mode=template-reuse` 但 `layouts_used` 是退化的版式：说明模板版式命名与常见
命名不符。可在 `plan.json` 给某页 `layout` 指定版式名；脚本也会按占位符 type
（`ctrTitle`/`title`/`body`）回退。仍无法匹配则在 `uncertainty` 说明贴合度下降。

模板已有页会被重建（`template_existing_slides_rebuilt` 记录旧页数）；如果任务要求保留
起始 deck 的旧页内容，请在 `plan` 中重述这些页，不要依赖自动保留。

## 页数超限

`slide_limit` 是 error：默认草稿会在页数紧张时优先删支撑页并保留结论；手工 plan 超限时
合并相邻 result 页（多图→「结果概览」）、砍非主线页后重跑。

## 预览缺失 / `preview_unavailable`

`run` 需要 Pillow（无 office 环境）或 LibreOffice/soffice 生成 PDF/PNG 预览；两者都
不可用时 `status=partial`。安装 Pillow 或换有 office-renderer 的环境重跑后再交付。
本机无 LibreOffice 时 `preview.source=pillow_plan_storyboard`——这是 plan 分镜，
不是像素级 PPTX 渲染；以 `presentation.pptx` 为权威，并在目标 PowerPoint 确认。

## `broken_relationship` / `duplicate_relationship_id` / `slide_count_mismatch`

OOXML 的关系目标缺失、rId 重复或 slide 数与 plan 不一致。通常是模板/旧版脚本 bug；
更新到当前版本后重跑，`check` 必须 0 error。不要手改 XML 绕过。

## 长标题/长要点溢出

脚本不自动裁字。人工把要点压成短语、标题压到 15 字内；不删科学限定语。

## 通用

- 运行脚本必须 `python scripts/paper2deck.py ...`，不要用 PowerShell 直接执行 `.py`。
- 设置 `PYTHONIOENCODING=utf-8` 处理中文；设 `PYTHONDONTWRITEBYTECODE=1` 避免混入 `__pycache__`。
- 提交包只含文本类文件，`presentation.pptx` 等运行时产物**不属于**提交包（提交的是 Skill）。

## 编辑/版本（6ad93034 新增）

| 症状 | 处理 |
|---|---|
| `edit` 报 `JSONDecodeError: Unexpected UTF-8 BOM` | 1.3.0 起 case/plan/edit/expand 用 `utf-8-sig` 读取；确认已更新到 1.3.0。edit.json 形如 `{"edits":[{"index":2,"title":"…","points":["…"]}]}` 或直接数组。 |
| 改了页但版本号没变 / diff 为空 | 必须走 `edit`（或改 `work/plan.json` 后再 `run`）；每次 `run`/`edit` 在 `work/changelog.jsonl` 追加一行。 |
| `versions --rollback N` 后重新 `run` 仍是新内容 | 1.3.0 起 `run` 默认优先 `work/plan.json`；若仍不对，显式 `run --plan /app/work/plan.json`。回退不会删历史，下一版版本号继续递增。 |
| 交付目录找不到版本记录 | 1.3.0 起 `output/` 也镜像 `changelog.jsonl`、`run_log.jsonl`、`diff.json`、`versions/vNNN/plan.json`；`result.artifacts` 登记。旧版只在 `/app/work`。 |
| contract 要求 `version`/`changelog` 却变 partial | 迭代字段在首次 align 之后产生；1.3.0 会补字段后重新 align 并在无缺失/无 error 时恢复 complete。检查 `contract_alignment.missing`。 |

## 图表插入

| 症状 | 处理 |
|---|---|
| `figure_handling` 缺失 | 1.3.0 起即使没有任何图像也会输出 `{embedded:[], redrawable:[], cited_only:[…]}`；若仍缺，确认 `result.json` 是当前版本。 |
| Table N 插入了 figure 图 | 旧版共用候选名会错配；1.3.0 按类型匹配（`table1.png` vs `figure1.png`），裸数字只在 `figures/`/`tables/` 对应目录内使用。 |
| 声明 `raster_embed` 但页面无图 | `check` 会报 `figure_not_embedded` / `figure_image_rel_missing` / `figure_media_missing`；确认源图存在且是 PNG/JPEG/GIF（SVG 只是 `redraw`，不嵌入）。 |
| SVG/CSV 没被画到页面上 | 当前只分类为 `redraw`（可重绘）并在 `figure_handling.redrawable` 记录，**不自动重绘、不伪造图**；需要重绘时由 Agent/外部图表脚本基于真实数据生成，再把产物作为新来源重跑/核对。 |
| JPEG 比例不对 | 1.3.0 起读 JPEG 头到 256KB（EXIF 后也能找到 SOF）；GIF 也读宽高。仍失败则按 4:3 兜底并在图片框保持 `noChangeAspect`。 |
