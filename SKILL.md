---
name: paper2deck
description: >-
  Turn a paper (PDF / Markdown / plain text) into an editable, evidence-traceable
  academic slide deck that truly applies a given PPTX template's master, layouts,
  placeholders, theme fonts and colors, and stays editable and revisable across
  iterations. Extracts the narrative line (problem, method, results, limitations,
  conclusion), maps every page back to the paper's figures / tables / sections /
  pages, fills template title+body placeholders, embeds real figure/table images
  (raster, aspect-preserved) or cites them, generates speaker notes that do not
  duplicate the page text, cross-checks figure/table numbers and numbers-with-units,
  applies scoped per-slide edits, versions every run with a per-slide diff and
  rollback, renders PDF/PNG previews, audits template/format conformance (layout
  inheritance, text-overflow risk, theme fonts/colors, figure scaling, batch
  consistency), and writes a contract-aligned result.json. Use for 学术PPT模板与
  格式适配, research talks, lab meetings, and course/committee presentations.
  Never paraphrase facts, never invent figure/table numbers, never convert images
  to text-as-picture, never fake template inheritance.
---

# paper2deck — 学术 PPT 模板与格式适配

把一篇论文/研究材料转成**主线成立、页序可讲、证据可回溯、可编辑、可打开放映**
的学术 PPT。本文件是入口与运行规程；所有机械操作由包内 Python 脚本完成
（核心生成/核对纯标准库；PDF/PNG 预览用 Pillow 或 LibreOffice；不调用生图服务）。

**设计立场**：论文是连续叙述，PPT 是页级离散表达。本 Skill 不做「把段落切块贴进
页面」，而是先抽取叙事骨架（问题→方法→结果→局限→结论），再为每页绑定论文中的
图/表/章节/页码证据，最后在给定模板的占位符里排成可编辑的真实文本。文字始终是
`<a:t>` 文本运行，**不转图片**，因此可逐页编辑、可被 PPT 软件打开。

---

## 0. 硬规则（冲突时先读这节）

1. **先读真实输入。** 必读 `/input/task.md`、`/input/case.json`、实际 `/input` 文件树。
   论文路径、模板路径、听众/时长/页数上限、`output_contract` 以实际文件为准，不臆断。
2. **不篡改事实。** 页面上的数字、单位、方法名、结论表述必须与论文一致；图/表编号
   必须与论文里真实存在的编号对得上；不把示意图当实验数据，不把他人的结果当本文结果。
3. **真正出 deck。** 必须产出可编辑 PPTX（真实文本运行 + 讲解备注），不是只写建议，
   不把文本烘焙成图片。
4. **证据映射是硬要求。** 除标题页外，每页都要能回溯到论文的图/表/章节/页码；
   核对结果写进 `result.json` 的 `evidence_map` 与 `cross_checks`。
5. **备注 ≠ 页面文字。** 讲解备注要写过渡、强调点、被追问时的补充证据，不照抄页面。
6. **诚实性。** 只有产物、合同、独立自检都通过才写 `complete`；PDF 加密/无模板/公式为
   图片/页数超限等情况要如实说明；不写官方分数、不冒充基准；凭据不落盘。

---

## 1. 一条命令先跑通（默认路径）

先读题（读 `task.md` 与 `case.json`，不要跳过），然后直接跑完整流水线：

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
PY="${PYTHON:-python3}"                 # 若无 python3，改用 python
P2D="$SKILL_DIR/scripts/paper2deck.py"

"$PY" "$P2D" inspect --input /input --out /app/work/inspection.json   # 只读盘点
"$PY" "$P2D" run --input /input --out /app/output --work /app/work --json
```

`run` 依次完成：读 case → 解析论文（PDF 用 `pdftotext`，或直接读 md/txt）→ 抽取
图/表/章节/页码索引 → 自动起草页级主线（可被 `plan.json` 覆盖）→ 生成 PPTX（有模板
则复用模板，无模板则 16:9 极简模板）→ 逐页写证据映射与讲解备注 → 交叉核对图/表编号
与数字单位 → 生成 `preview/presentation.pdf` + `preview/slide_*.png` 预览 →
写 `result.json` / `evidence.json` / `report.md` / `plan.json`。

**预览依赖**：核心引擎纯标准库；预览生成使用 Pillow（若 PATH/环境有 `soffice` 或
`libreoffice`，会优先把实际 PPTX 转成 PDF；否则用 Pillow 从同一页级 plan 画真实
PDF/PNG 分镜预览，`result.preview.source=pillow_plan_storyboard`，并在 `uncertainty`
注明不是像素级 PPTX 渲染）。若两者都不可用，会记 `preview_unavailable` 并降为
`partial`，不假装有预览。

**退出码**：`0` = `complete`；`3` = `partial`（有产物但自检或合同未全过）；`2` = 用法错误。
终端摘要后，完整机器可读结果在 `/app/output/result.json`。

---

## 2. 需要调整主线时：写 `plan.json` 再重跑

默认草稿是**逐字引用论文句子**（保证数字/结论不漂移），但页级叙事通常需要改写为短语。
Agent 读 `inspection.json` 与 `report.md`，写一份 `plan.json` 覆盖默认草稿：

```json
{
  "title": "论文标题",
  "slides": [
    {
      "kind": "problem",
      "title": "研究问题",
      "points": ["一句话问题", "为何重要"],
      "evidence": [{"type": "section", "ref": "Introduction", "page": "p.1"}],
      "notes": "过渡：从背景到本文要解决的具体缺口。"
    },
    {
      "kind": "result",
      "title": "Figure 2：主结果",
      "points": ["关键数字与单位，须与论文一致"],
      "figure_refs": ["Figure 2"],
      "evidence": [{"type": "figure", "ref": "Figure 2"}],
      "notes": "强调横轴单位与样本量；被追问时补充该图所在章节的限定。"
    }
  ]
}
```

`kind` 取值：`title | problem | method | result | discussion | conclusion | content`。
- `title` 用标题版式（副标题可放听众/时长）；其余用标题+内容版式。
- `points` 每条一个要点，**写成短语而非整段**；单页要点数控制信息密度。
- `evidence` 每项 `{type: figure|table|section|page, ref, section?, page?, detail?}`。
- `notes` 写过渡/强调/补充证据，不重复页面文字。

改完重跑 `run --plan /app/work/plan.json`。没有 `plan.json` 就用默认草稿，仍保证证据映射与核对。

### 2.1 内容编辑（局部改写，不碰其他页）

多轮修改走 `edit` 子命令，用**作用域补丁**只改指定页，其余页与母版不动：

```bash
# edit.json: 只改第 2 页标题与要点；未列出的字段/页面原样保留
"$PY" "$P2D" edit --input /input --out /app/output --work /app/work \
     --edit-file /app/work/edit.json --reason "按评审意见压缩结果页"
# 确定性压缩：单页要点数上限与每条字符上限（截断处加省略号，可追溯）
"$PY" "$P2D" edit --input /input --out /app/output --work /app/work --compress \
     --reason "压缩到 4 条/页"
```

`edit.json` 形如 `{"edits": [{"index": 2, "title": "...", "points": ["..."]}]}`；
`--expand-file` 可给 `{"expand": [{"index": 3, "points": ["新增要点"]}]}` 追加要点。
编辑是「改 plan → 重生成 → 重核对 → 记版本」，术语/符号/数字一致性仍由交叉核对把关，
不是自由改写。换受众（导师/评审/同行）与换语言属于 Agent 的重写任务：Agent 产出新要点
文本后经 `edit` 落地，Skill 负责作用域、证据、核对与版本，不代写套话。

`--reason` 会写进版本记录，回答「这一轮改了什么、为什么改」。

---

## 3. 证据映射与交叉核对

脚本自动建立「论文 → 页」的证据索引并做两项交叉核对：

1. **图/表编号核对**：页面上引用的 `Figure N` / `Table N` 必须在论文中真实存在，
   否则记 `figure_ref_missing` / `table_ref_missing`（`severity: error`，`status` 降 `partial`）。
2. **数字与单位核对**：页面上「数字+单位」（如 `0.91 Dice`、`12%`、`0.4 nm`）应在论文正文
   逐字出现；不在则记 `number_not_found`（`severity: error`，`status` 降 `partial`；
   回论文原文核对，不要静默改数）。

若页面引用了图表编号但论文索引为空，也按缺失处理（`figure_ref_missing` /
`table_ref_missing`），不会因为“没有索引”而静默通过。

证据映射写入 `evidence.json` 与 `result.json.evidence_map`，每页含
`{slide, title, evidence:[{type, ref, section?, page?, caption?}]}`。论文图/表索引来自
图注编号（`Figure 1.` / `Table 1.`）与所在章节/页码（PDF 用 `pdftotext` 分页符）。

### 3.1 图表插入：重绘 vs 引用（不伪造图）

脚本自动在输入目录发现真实图表文件（`figure1.png` / `fig1.png` / `figure_1.svg` /
`figures/` 下的 `1.png` 等命名），按来源分三类并如实记录在 `result.json.figure_handling`：

| 分类 | 条件 | 处理 |
|---|---|---|
| `raster_embed` | 提供真实 PNG/JPEG/GIF | 原样嵌入页面右侧（等比 contain 到右侧区域，不裁切、不重绘；小图会等比放大以适合页面；文字区自动收窄） |
| `redraw` | 提供 SVG 可编辑矢量 | 记为 `redrawable`，不自动重绘/不嵌入/不画占位；需要真重绘时由 Agent 用外部图表脚本基于真实数据生成后再核对 |
| `raster_embed`（数据重绘） | 提供 CSV/TSV/JSON 数据源且可解析 | matplotlib 真实重绘 PNG 并嵌入（`figure_redraws/`）；数据不可解析则如实退回 `cited_only`，**不伪造曲线** |
| `cited_only` | 论文提到但无图像/数据文件 | 页面只写「见图 N」文字引用，不补图 |

规则：
1. 有真实图像才嵌入；**没有就不放图**，绝不放占位框或 AI 臆造的曲线。
   `figure_handling` 始终输出三类清单（即使没有匹配到任何图像）；Figure/Table
   按类型匹配（`figure1.png` 不会误给 Table 1），裸数字只在 `figures/`/`tables/` 对应目录使用。
2. 图注/编号/单位/引用与论文一致；嵌入图不改编号、不改图注。
3. `figure_map` 写进 `plan.json`，页级 `figures` 写清 `{ref, path, classify}`。

---

## 4. 模板与版面

- **有模板**（`case.json` 的 `template`/`template_path` 指向 `.pptx`）：脚本复制模板的
  母版/主题/版式/媒体，并**在既有 slideLayouts 上重建全部页实例**（页数严格等于
  `plan.slides`；模板原有 slide 实例被替换，数量记入 `template.template_existing_slides_rebuilt`）。
  按版式名选「Title Slide」/「Title and Content」等，名称非常规时按占位符 `type`
  回退；`plan` 页的 `layout` 可指定版式名。新页沿用模板占位符的几何与字体（不写死
  坐标/字号），非 16:9 模板按比例缩放；保留母版/主题/媒体，页脚等版式继承项由模板
  版式决定。`template.template_fit` 记录这一模式。
- **无模板**：脚本内置 16:9 极简母版（Title + Title and Content 两个版式），保证可打开。
- 长标题/长要点：脚本不自动裁字；`result.json` 的 `uncertainty` 会提示超长页需人工精简，
  并把正文要点控制在短语级别。**不靠删科学限定语来凑版面。**

### 预览与导出

`run` 生成 `preview/presentation.pdf`、`preview/slide_01.png`… 与 `preview/contact_sheet.png`，
并在 `result.json.preview` 记录 `source` / `fonts_used` / `images` / `warnings`。
- 有 `soffice`/`libreoffice` 时：用**实际 PPTX** → PDF（可再配 `pdftoppm` 转 PNG），
  `preview.source` 为 `libreoffice` / `libreoffice_pdf_only`。
- 无 office 时：Pillow 按同一 plan 绘制真实 PDF/PNG 分镜（`pillow_plan_storyboard`）；
  这是版面预览，**不是像素级 PPTX 渲染**，权威产物仍是 `presentation.pptx`。
- 交付前用图像查看工具看 `preview/contact_sheet.png`（或逐页 PNG）：检查标题换行、
  要点截断/重叠、中文/µ/°C/上下标。预览只是辅助；真实 PowerPoint/WPS 打开与放映
  需在目标环境确认（本机无 office 时的固有限制）。

### 4.1 模板与格式审计（`result.json.format_audit`）

每次运行自动产出确定性格式审计，覆盖五个适配点，**不依赖真实渲染器**：

| 关注点 | 审计内容 |
|---|---|
| 模板套用 | `mode`、`layouts_used`、继承是否真实发生（master/theme/layout 保留、页实例在模板版式上重建）、`template_existing_slides_rebuilt` |
| 版式约束/溢出 | 逐页 `title_overflow_risk` / `body_overflow_risk`：用「CJK≈1.0em、Latin≈0.55em」宽度启发式估算行数 vs 占位符容量，标出风险页 |
| 字体颜色 | 读取主题 `major/minor` 字体与色板（`theme_fonts`/`theme_colors`），标注 East Asian 字体缺失时的回退风险 |
| 图表适配 | 每个嵌入图 `{ref, media, mode: contain, aspect_ratio}`；位图等比缩放不裁切/不拉伸，SVG 记可重绘 |
| 批量一致性 | `layouts_used` 是否 ≤2、每页备注是否齐全、页脚/标题位置是否由母版统一继承 |

溢出估算**不是渲染结果**，会明确标注为启发式估算；真实溢出以 `preview` 渲染为准。若某页
标 `body_overflow_risk`，应精简该页要点（用 `edit`），而不是把字号压到不可读。

---

## 5. 讲解备注

每页 `notes` 与页面内容分离生成。默认模板：指出本页关键坐标/单位/样本量、写过渡句、
写被追问时的补充证据，**明确不照读页面文字**。Agent 可按实际演讲节奏改写 `notes`。

---

## 5.5 演示稿迭代：版本、逐页 diff 与回退

每次 `run` / `edit` 都写一条**追加式**版本记录，支撑「改了什么、为什么改、怎么回退」：

- `/app/work/changelog.jsonl`：每行一个版本 `{version, timestamp, reason, diff, plan_snapshot, summary}`。
- `/app/work/versions/vNNN/plan.json`：每版页级计划的快照。
- `/app/output/` 同步镜像：`changelog.jsonl`、`run_log.jsonl`、`diff.json`、
  `versions/vNNN/plan.json`；`result.artifacts` 登记。评审无需 work 也能复核版本记录。
- `diff`：逐页结构对比（`title` / `points` / `notes` / `evidence` / `figures` 的 before/after），
  以及 `slides_changed` 计数；`result.json.version` 记录本轮 `version`、`reason`、`diff`。

```bash
"$PY" "$P2D" versions --work /app/work                       # 列出全部版本
"$PY" "$P2D" versions --work /app/work --rollback 1 --out /app/work/rollback.json  # 回退到 v1
# 回退后直接 run 即可复现旧版 deck（1.3.0 起 run 优先用 work/plan.json；或 run --plan）
```

改坏一页只回退该页的 plan 快照，不必整体重做；版本号单调递增，交付版即最高版本。

---

## 6. 独立检查

```bash
"$PY" "$P2D" check --input /input --out /app/output   # 重读磁盘复核 deck + 映射 + 合同
```

`check` 验证：zip 完整、`[Content_Types].xml` 齐全、所有 XML/rels 良构、关系目标
存在且 Id 不重复、slide 数与 notes 部件与 plan 一致、图/表编号交叉核对、数字+单位、
页数上限、每页标题/备注/证据齐全、`result.json` 的合同缺项/文件、预览文件存在且非空。
退出 `0` = 通过。

---

## 7. 失败与边界（如实记录，别硬撑）

| 症状 | 处理 |
|---|---|
| `status=partial`，`cross_checks` 有 `figure_ref_missing` | 页面引用了论文里不存在的图号；改 `plan.json` 的引用或补真实图号，重跑。 |
| `number_not_found`（error） | 数字可能被改写；回到论文原文核对，改为逐字引用后重跑。 |
| `preview_unavailable` | Pillow 与 office 渲染器都不可用；安装 Pillow，或在目标 office 环境重跑以生成真实 PDF/PNG 预览。 |
| `broken_relationship` / `duplicate_relationship_id` | OOXML 关系损坏（模板/旧版 bug）；更新脚本后重跑，`check` 必须重新通过。 |
| PDF 无法解析 | `pdftotext` 失败（加密/扫描件/图片式 PDF）：在 `result.json.uncertainty` 说明，改用 case 提供的文本版；不 OCR 硬猜。 |
| 公式为图片 | 不提取公式内容；在页面引用公式编号并标注「公式见论文 Eq. N」。 |
| 模板无可用版式/占位符不足 | 按名称→占位符类型回退；仍无则用第一个可用版式；`template` 记录 `mode`/`layouts_used`；不伪造占位符。 |
| 页数超限 | 先合并相邻结果页（多图合并为「结果概览」），再砍非主线页；`slide_limit` 是 error，会阻断 `complete`。 |
| 图表嵌入失败/错配 | `check` 会报 `figure_not_embedded` / `figure_image_rel_missing` / `figure_media_missing`；确认 `raster_embed` 源图真实存在且类型匹配；SVG 仅 `redrawable`；CSV/TSV/JSON 数据源由 matplotlib 重绘，不可解析则退回 `cited_only`。 |
| `edit` 后版本/回退不生效 | 必须走 `edit`（不是手改 plan）；`versions --rollback N` 后直接 `run`；版本证据在 `work` 与 `output` 双写。 |
| 无模板 | 用内置极简母版；标注 `mode: from-scratch`。 |

**明确不处理**：论文精读结论的生成、科研绘图本身的图形设计与美化、学术写作润色、
公式 OCR、扫描件文字识别、生图式自由重绘。缺失来源时不会虚构图/表/数字。

---

## 8. 文件地图

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 本入口/规程 |
| `scripts/paper2deck.py` | CLI 入口（`inspect/plan/run/edit/versions/check/version`） |
| `scripts/paper2deck/` | `discovery` 读 case、`paper` 论文解析（pdftotext→pypdf 回退 + 类型识别）、`storyline` 主线草稿（按论文类型自适应）、`evidence` 证据映射与交叉核对、`figures` 图表发现与重绘/引用分类、`redraw` 数据表重绘（matplotlib）、`golden` 页级金标准、`editing` 作用域编辑/受众术语与压缩、`versioning` 逐页 diff/快照/回退、`format` 模板与格式审计（溢出/字体/颜色/图表缩放/一致性）、`ooxml`/`deck` PPTX 生成（纯标准库，含图片嵌入）、`preview` PDF/PNG 预览与边缘裁切检查（Pillow/LibreOffice）、`contract` 结果/合同/质量指标、`checks` 独立验收（含 OOXML 深度结构校验）、`cli` |
| `references/` | 输入输出契约、主线/证据/模板/编辑/图表/版本/格式规则、验证与限制、故障排查 |
| `examples/` | 标注为合成的最小案例（非官方答案） |
| `SUBMISSION.md` / `README.md` / `CHANGELOG.md` / `NOTICE.md` / `LICENSE` | 提交说明、文档与归属 |

**最终答复给用户的摘要**：输出 deck 路径与页数、`status`/自检计数、证据映射与交叉核对
结果、模板复用情况、仍存在的限制；不把本地自检说成官方评分。
