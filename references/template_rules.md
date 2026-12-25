# 模板与版面规则（template rules）

本文件是 `deck.py` / `ooxml.py` / `preview.py` 的行为说明。

## 两种生成模式

| 模式 | 条件 | 行为 |
|---|---|---|
| `template-reuse` | case 提供 `.pptx` 模板 | 复制母版/主题/版式/媒体；在既有 slideLayouts 上**重建全部页实例**（页数严格等于 plan）；模板旧 slide 数记 `template_existing_slides_rebuilt` |
| `from-scratch` | 无模板 | 内置 16:9 极简母版 + Title / Title and Content 两个版式 |

## 模板复用细节

- 解析模板 `ppt/slideLayouts/*.xml` 与 `ppt/slideMasters/*.xml`，建立「版式名 → 占位符
  (type, idx, xfrm)」与「母版占位符 (type, idx, xfrm)」清单；占位符无 `type` 时按 OOXML
  默认记为 `obj`。
- 选版式：title 页优先 `Title Slide` / 「标题幻灯片」/「封面」，内容页优先 `Title and Content` /
  「标题和内容」/「仅标题」/「节标题」/「比较」等；按名称/模糊匹配失败时按占位符 type
  回退（`ctrTitle`/`title`、`body`/`obj`），仍无则用第一个可用版式并在
  `result.json.template.layouts_used` 记录实际版式；`layout_names` 记录每个版式部件的名称。
- plan 页可写 `"layout": "<版式名>"` 覆盖该页选版式。
- **占位符身份**：页上的标题/正文占位符写入所选版式占位符的 `type`/`idx`（如正文 `idx="2"`
  的版式生成 `idx="2"` 的页占位符），不写死；PowerPoint 据此把页占位符与版式对应起来。
- **几何继承**：标题/正文占位符不写坐标（`<p:spPr>` 无 `xfrm`），由版式继承。版式占位符
  自身无坐标时（PowerPoint 默认版式常见），按 idx 对应到母版占位符取几何。
- **图片页**：有 `raster_embed` 图片且解析到正文框时，正文框按 `text 54% / gap 4% / 图 42%`
  切成文字框与图片区；图片等比居中放入图片区，文字框写明显式坐标（模板 EMU）。此时不做
  16:9 缩放。无正文几何时退回内置几何并按 `template_slide_size` 缩放。
- `format_audit.template.placeholder_inheritance` 统计：继承版式标题占位符 / 正文占位符 /
  版式几何 / 图片落入版式正文框的页数；`format_audit.overflow` 用同一几何框估算容量。
- 模板已有 slide/notes 部件与旧 sldId 引用会被清理；新 slide 从 `slide1.xml` 顺序重建，
  `presentation.xml.rels` 中 slide rId 与 `sldIdLst` 一一对应（有重复 Id/断链时
  `check` 报 `duplicate_relationship_id` / `broken_relationship`）。
- notes：每页生成 notesSlide；有 notesMaster 则复用，没有则注入最小 notesMaster 并登记
  `presentation.xml` + `[Content_Types].xml`；notesSlide rels 同时引用 slide 与 notesMaster。
- 模板原有 slide 的**内容**不会自动保留（模板提供版式/主题）。输入若是**起始 deck**
  （`starting_deck` 及别名，或与模板同时出现的另一份 pptx），走迁移模式：内容逐页进入
  plan（见 `input_output_contract.md` 的 `content_source`），版式/主题由模板提供。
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
- 环境提供 office 渲染器（如平台 `office-renderer`）时：按其契约把 `presentation.pptx`
  渲染为 PDF/PNG，再 `attach-preview --pdf --png-dir --source <渲染器名>` 登记；
  `result.preview.source` 为渲染器名，`office` 标外部渲染器，`warnings` 注明预览非本 Skill
  生成，并对每张 PNG 做边缘裁切检测。
- 真实 PowerPoint/WPS 实机打开/放映需在目标环境确认（本机无 Microsoft PowerPoint 实机验证）。
