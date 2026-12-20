# 验证与限制（validation and limits）

本文件说明脚本做了什么验证、什么是近似、什么是明确不处理。所有本地验证都是
**合成样例**，不代表平台隐藏案例或官方分数。

## 已做的验证（`scripts/selftest.py` + `check` 命令）

| 项 | 方法 |
|---|---|
| zip 完整 | `ZipFile.testzip()` |
| 部件齐全 | `[Content_Types].xml`、`ppt/presentation.xml`、slide/notes 部件存在 |
| XML 良构 | 逐部件 `ET.fromstring` |
| 关系完整 | 每个 `.rels` 内部 Target 存在；关系 Id 不重复 |
| slide/notes 数 | 实际 slide 数 == `plan.slides`；notes 部件数 ≥ slide 数 |
| 图/表编号 | 页面/`figure_refs`/evidence 引用号 vs 论文索引；索引为空也报错 |
| 数字+单位 | 页面 vs 论文（去全部空白）逐字匹配；缺失记 error |
| 图表插入 | 声明的 `raster_embed` 页必须有 `<p:pic>` + image rel + `ppt/media`；Figure/Table 按类型匹配不互换 |
| 版本 | 每次 run/edit 版本递增、diff 逐页、快照存在；回退+run 复原；work/output 双写 |
| 合同 | flat/list/`fields`/JSON-Schema-like/`required_outputs`；缺字段/文件 → partial；迭代字段补 align |
| 预览 | `preview/presentation.pdf` + `preview/slide_*.png` 存在非空；`check` 读取 result 复核 |
| 模板 | 复制母版/主题/版式/媒体，重建页实例；sldId↔rels 一致；4:3 缩放；模板页 `layout` 可指定 |
| 模板/格式审计 | `format_audit` 四块：模板套用/主题字体色板（含 sysClr lastClr）/逐页溢出估算（4:3 按 slide_size 比例）/图表 contain 框/批量一致性；模板模式复制 ftr/sldNum 占位符（不复制日期） |

本地自测 **8/8**：完整流程（8 页/8 notes、8 预览 PNG + PDF、0 error）、图号缺失/空索引、
模板 8 旧页重建、合同变体与文件物化、edit→版本 2→回退→run 版本 3、Figure/Table 图片
嵌入与不互换、迭代字段合同（version/figure_handling/changelog/run_log/diff）、
`format_audit` 超长页风险与结果字段。
见 `references/validation_report.json`。另用本地 `python-pptx` 实读验证 8 页/8 notes
（仅本地验证，不随包依赖）。

## 近似与依赖

- **核心纯标准库**：`zipfile`、`xml.etree`、`re`、`json`、`subprocess`、`shutil`。
- **预览**：优先 `soffice`/`libreoffice` 实际 PPTX→PDF；本机无 office 时 Pillow
  从同一 plan 画真实 PDF/PNG 分镜（`preview.source=pillow_plan_storyboard`，明确
  标注不是像素级渲染）；两者都不可用 → `preview_unavailable` → partial。
- **PDF 文本**：优先 `pdftotext`（PATH / `PDFTOTEXT` / bundled Bohrium poppler），
  失败用 `pypdf` 回退；扫描件/加密/图片式 PDF 不 OCR。
- **图片**：PNG/JPEG/GIF 原样嵌入；JPEG 头读 256KB 以跨过 EXIF/ICC；GIF 读宽高；
  失败按 4:3，`noChangeAspect=1` 不裁切。SVG 仅记 `redrawable`，不嵌入/不自动重绘。
- **版本**：plan 文本快照 + 逐页结构 diff，不是二进制 PPTX diff；动画/图表对象等不纳入。
- **编辑**：`--compress` 为确定性截断（省略号）而非语义改写；换受众/换语言由 Agent 写，
  Skill 只落地、核对、版本化。

## 明确不处理

- 论文精读结论生成、科研绘图美化、学术写作润色；
- 公式 OCR、扫描件文字识别、生图式自由重绘；
- SVG/CSV 自动重绘或 PPTX 内嵌（当前只分类为 redrawable）；
- PowerPoint 实机放映/像素级渲染验证；
- 模板旧 slide 内容自动保留（当前重建全部页实例）。

## 已知风险

- 手写 OOXML 已通过 zip/XML/关系自检并用 python-pptx 实读，但**未在 Microsoft
  PowerPoint 实机**打开；模板特殊效果（动画、SmartArt、图表对象、复杂页脚）不会复现。
- 模板原 slide 被重建；若任务要求保留起始 deck 旧页，需在 `plan` 中重述。
- 本机无 LibreOffice：预览为 Pillow plan 分镜，不保证与实际 PPTX 分页/换行完全一致。
- 无官方隐藏案例/白板；不声称官方分数。
