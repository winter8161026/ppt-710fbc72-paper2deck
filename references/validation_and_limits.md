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
| 模板 | 复制母版/主题/版式/媒体，重建页实例；sldId↔rels 一致；页占位符 `type`/`idx` 与所选版式一致、标题/正文占位符无显式坐标、几何按版式→母版解析；图片落在版式正文框内、文字框坐标等于版式框切分值（4:3 模板下也不被缩放）；`placeholder_inheritance` 统计与实际一致 |
| 起始 deck 迁移 | 源 deck + 模板 → 每页标题/要点/备注与源相同、图片真实嵌入、`content_source=starting_deck`、`complete`；单份起始 deck + 迁移提示 → 迁移到内置母版；两份未命名 pptx 按文件名分角色 |
| 中文论文 | `一、引言`…`五、结论` 章节、`图 1`/`表 1` 图注、要点子句截短、证据引用为实际章节标题、金标准通过 |
| 模板/格式审计 | `format_audit` 四块：模板套用/主题字体色板（含 sysClr lastClr）/逐页溢出估算（模板场景用版式/母版几何框，4:3 按 slide_size 比例）/图表 contain 框/批量一致性；模板模式复制 ftr/sldNum 占位符（不复制日期） |
| 外部预览登记 | `attach-preview` 复制 PDF/PNG、边缘裁切检测、`preview.source` 与 `external_previews` 记录；非 PDF 拒绝；`run --renderer` 调用替身渲染器得到登记的 PDF/PNG，失败的渲染器记录错误并回退 |
| 对照运行 | `compare` 生成两种基线并用同指标对照：Skill 的证据/备注覆盖率高于基线；python-pptx 可用时独立读取通过、每页占位符 idx 均在其版式内、python-pptx 基线生成 |

本地自测 **21/21**（有 Pillow + matplotlib；无 matplotlib 时 20/21，仅数据重绘项失败；python-pptx
不可用时相关断言走「不可用」分支）：完整流程（8 页/8 notes、预览 PNG + PDF、0 error）、图号缺失、
模板复用、模板几何继承（含母版几何回退）、起始 deck 迁移、中文论文、短语截断、外部预览登记、
对照运行与独立读取、外部渲染器钩子、合同变体与文件物化、edit→版本 2→回退→run 版本 3、
Figure/Table 图片嵌入与不互换、迭代字段合同、`format_audit` 超长页风险、论文类型、页级金标准、
质量指标、受众术语、CSV 重绘、接口字段（列表型合同 8/8、保底结果、关系表一致性、验证报告、来源哈希、
不可产生字段的 partial 路径、`check` 的接口字段复核）。
见 `references/validation_report.json`。

同输入对照（最小示例，`compare`，Python 3.12.14 + python-pptx 1.0.2）：paper2deck 8 页、证据覆盖率
1.0、备注覆盖率 1.0；段落分页基线与 python-pptx 默认版式基线各 4 页、两项覆盖率均为 0。
基线是确定性代理，不是平台基础 Agent；见 `references/comparison_with_existing_tools.md`。

另在本机一份真实 PowerPoint 制作的中文模板/演示稿（14 页、42 张图片、版式占位符无坐标且
无 `type`；文件不随包提交）上探测：论文→该模板 `complete`，版式名「标题幻灯片/标题和内容」
识别，7 个内容页的标题/正文占位符继承版式且几何经母版解析；该稿作起始 deck 迁移 →
14 页、42 张图片全部嵌入、`complete`（14 条「源页无备注」告警）。这是对一份真实文件的
读取与套用验证，不代表对任意模板的效果。

## 近似与依赖

- **核心纯标准库**：`zipfile`、`xml.etree`、`re`、`json`、`subprocess`、`shutil`。
- **预览**：优先 `soffice`/`libreoffice`（PATH、`SOFFICE`/`SOFFICE_PATH`/`OFFICE_RENDERER_BIN`
  或常见安装目录）实际 PPTX→PDF；本机无 office 时 Pillow 从同一 plan 画真实 PDF/PNG 分镜
  （`preview.source=pillow_plan_storyboard`，明确标注不是像素级渲染）；两者都不可用 →
  `preview_unavailable` → partial。环境提供 office 渲染器时经 `attach-preview` 登记其输出。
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
- SVG/CSV 自动重绘或 PPTX 内嵌（当前只分类为 redrawable；CSV 数据源在 matplotlib 可用时重绘）；
- PowerPoint 实机放映/像素级渲染验证；
- 起始 deck 的版式/母版/主题、组合形状排版、SmartArt、艺术字与表格几何的迁移（迁移只搬
  文字、备注与图片，表格转为文字行）；源 deck 缺失的演讲备注不代写。

## 已知风险

- 手写 OOXML 已通过 zip/XML/关系自检，在 python-pptx 可用时由其独立打开核对占位符归属，并在一份
  真实 PowerPoint 文件上验证了读取与套用，但**未在 Microsoft PowerPoint 实机**打开生成的 deck；
  模板特殊效果（动画、SmartArt、图表对象、复杂页脚）不会复现。
- 模板原 slide 被重建；需要保留起始 deck 内容时应以 `starting_deck` 输入（迁移模式），或在
  `plan` 中重述。
- 无标题占位符的源页按「首段很短」提升标题，属启发式；提升与未提升都记录在 plan 中，可用
  `edit` 改回。
- 本机无 LibreOffice 与平台渲染器：预览为 Pillow plan 分镜，不保证与实际 PPTX 分页/换行完全一致；
  `--renderer`/`attach-preview` 的集成路径用替身渲染器测试，未对接真实平台渲染器。
- `compare` 的基线是确定性代理（段落分页 / python-pptx 默认版式），不是平台基础 Agent 的实际输出。
- 无官方隐藏案例/白板；不声称官方分数。此前两次官方评分（66、67）之后按公开维度对照代码
  做了修改，修改对隐藏案例得分的影响未经验证。
