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
起始 deck 的旧页内容，把该 deck 作为 `starting_deck` 输入（迁移模式，见下节），不要把它
放进 `template`。

## 占位符继承看起来不对（页上的框位置/层级与版式不符）

看 `format_audit.template.placeholder_inheritance`：`slides_with_layout_body_ph`/`_body_box`
为 0 说明版式里没有识别到正文占位符或几何。脚本已按 `body`/`obj`（含无 `type` 的占位符）
识别并按 idx 回退到母版几何；仍为 0 时模板版式可能只有非占位符文本框——此时退回内置几何，
`template_fit` 会说明。可在 `plan` 页指定 `layout` 换一个有占位符的版式。

## 起始 deck 内容被当成模板 / 迁移结果

- 输入里已有演示稿却只给了 `template` → 内容会被重建页替换。改为 `starting_deck`（或
  `source_deck` 等别名）指向该稿；同时给 `template` 即迁移到模板。
- 只有一份 pptx 又想保留内容：`case.json` 写 `content_source: "edit"`（或 `mode` 含
  迁移含义），`inspect` 会显示 `content_source: starting_deck`。
- 迁移后出现 `missing_notes`（warn）：源页本来没有备注，不代写；需要时用 `edit` 逐页补。
- 源页标题显示「源稿第 N 页无标题」：源页既无标题占位符也无短首段；用 `edit` 改标题。
- 源 deck 的组合形状排版、SmartArt、艺术字不会迁移，表格转为文字行；这是设计边界，
  不是故障。

## 中文论文只识别出部分章节 / 图注

章节须是 Markdown 标题或编号标题（`一、引言`、`第三章 方法`、`3.2 实验方法`）；图注须在
行首（`图 1 说明`）或编号后带冒号（`图1：说明`），正文中的「如图1所示」不算图注。
用 `inspect` 看识别到的章节与图表列表，必要时调整论文 Markdown 的标题/图注行。

## 页数超限

`slide_limit` 是 error：默认草稿会在页数紧张时优先删支撑页并保留结论；手工 plan 超限时
合并相邻 result 页（多图→「结果概览」）、砍非主线页后重跑。

## 预览缺失 / `preview_unavailable`

`run` 需要 Pillow（无 office 环境）或 LibreOffice/soffice 生成 PDF/PNG 预览；两者都
不可用时 `status=partial`。安装 Pillow 或换有 office-renderer 的环境重跑后再交付。
有 office 渲染器但不是 soffice 时：按渲染器契约把 `presentation.pptx` 渲染为 PDF/PNG，
再 `attach-preview --out /app/output --pdf … --png-dir … --source <渲染器名>` 登记；
`preview.source` 会标为该渲染器，并注明预览非本 Skill 生成。`soffice` 不在 PATH 时可用
`SOFFICE`/`SOFFICE_PATH`/`OFFICE_RENDERER_BIN` 指向可执行文件。命令行渲染器可直接
`run --renderer "<命令> {pptx} {outdir}"`；若结果里出现 `external_renderer.error`，说明渲染器
返回非 0 或没有把 PDF/PNG 写进 `{outdir}`——核对平台执行契约里的参数名与输出目录后重跑。

## `compare` 报缺文件 / 基线数字异常

`compare` 读取 `out/plan.json`、`result.json` 与 deck，必须先 `run`。基线页数很少（3–5 页）是正常的：
它按段落长度分组，不做主线抽取。若 python-pptx 不可用，`baseline_python_pptx.ok` 为 `false`
并给出原因，段落分页基线仍然生成。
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
