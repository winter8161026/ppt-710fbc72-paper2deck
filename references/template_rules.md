# 模板与版面规则（template rules）

本文件是 `deck.py` / `ooxml.py` / `preview.py` 的行为说明。

## 两种生成模式

| 模式 | 条件 | 行为 |
|---|---|---|
| `template-reuse` | case 提供 `.pptx` 模板 | 复制母版/主题/版式/媒体；在既有 slideLayouts 上**重建全部页实例**（页数严格等于 plan）；模板旧 slide 数记 `template_existing_slides_rebuilt` |
| `from-scratch` | 无模板 | 内置 16:9 极简母版 + Title / Title and Content 两个版式 |

## 模板复用细节

- 解析模板 `ppt/slideLayouts/*.xml`，建立「版式名 → 占位符(type,idx)」清单。
- 选版式：title 页优先 `Title Slide`，内容页优先 `Title and Content`；按名称/模糊匹配
  失败时按占位符 type 回退（`ctrTitle`/`title`、`body`），仍无则用第一个可用版式并
  在 `result.json.template.layouts_used` 记录实际版式。
- plan 页可写 `"layout": "<版式名>"` 覆盖该页选版式。
- 新页在模板模式下 **不写死坐标/字号**（`fit_template=True`），由所选 layout 的占位符
  继承几何与字体；非 16:9 模板对显式几何按比例缩放（`scale_slide`）；`template_slide_size`
  记录模板尺寸。
- 模板已有 slide/notes 部件与旧 sldId 引用会被清理；新 slide 从 `slide1.xml` 顺序重建，
  `presentation.xml.rels` 中 slide rId 与 `sldIdLst` 一一对应（有重复 Id/断链时
  `check` 报 `duplicate_relationship_id` / `broken_relationship`）。
- notes：每页生成 notesSlide；有 notesMaster 则复用，没有则注入最小 notesMaster 并登记
  `presentation.xml` + `[Content_Types].xml`；notesSlide rels 同时引用 slide 与 notesMaster。
- 模板原有 slide 的**内容**不会自动保留（当前策略是重建页实例，模板提供版式/主题）；
  如必须保留起始 deck 的某些页，应在 `plan` 中重建这些页（标题/要点/证据/备注）。
- 不复制模板中的动画、SmartArt、图表对象、嵌入视频；保留包内母版/主题/版式/媒体
  资源（未被引用的媒体可能成为孤立部件，不影响打开）。

## 文本始终可编辑

所有页面文字都是 `<a:t>` 文本运行（title/body 占位符），**不烘焙成图片**，因此可在
PowerPoint/WPS/Keynote 中逐页编辑。`from-scratch` 用 Arial + 主题；模板模式继承模板
主题/占位符样式。

## 长标题/长要点

- 脚本不自动裁字、不自动缩字号（避免破坏可读性下限）。
- 超长页由 `uncertainty` 提示人工精简；Agent 应把要点控制在短语级别。
- 不靠删除科学限定语来凑版面。

## 预览与导出

- `run` 生成 `preview/presentation.pdf`、`preview/slide_*.png`、`preview/contact_sheet.png`；
  `result.preview` 记录 `source` / `fonts_used` / `warnings`。
- 有 `soffice`/`libreoffice`：实际 `presentation.pptx` → PDF；有 `pdftoppm` 时再转 PNG，
  `source` 为 `libreoffice` / `libreoffice_pdf_only`。
- 无 office：Pillow 从同一 plan 画真实 PDF/PNG 分镜（`source=pillow_plan_storyboard`）；
  这是版面预览，**不是像素级 PPTX 渲染**；权威产物仍是 `presentation.pptx`。
- 两者都不可用：`preview_unavailable` → `status=partial`，不假装完成。
- 真实 PowerPoint/WPS 实机打开/放映需在目标环境确认（本机无 Microsoft PowerPoint 实机验证）。
