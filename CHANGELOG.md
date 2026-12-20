# Changelog

## 1.5.1 — 2026-12-20（公开发布元数据与文档同步）

- 新增 `GITHUB_URL.txt`，指向本题作品的公开 GitHub 仓库，便于评审无需登录查阅。
- 同步 `README.md` 至 1.5.x 实现：论文类型自适应主线、数据源图表重绘、13 项本地自测及
  Pillow / matplotlib 依赖说明。无运行时行为变更。
- 此前已提交的 1.4.1（attempt 172440）官方终评 66/100 不变；1.5.1 为尚未提交的候选新版。

## 1.5.0 — 2026-12-20（失分点修复：可核验性 / 图表还原 / 论文类型 / 渲染验证）

- **论文类型识别 + 主线自适应**（`paper.paper_type`、`storyline`）：按章节与图/表识别
  `experiment`（方法+逐图逐表）/`theory`（设定→主要结果→推论）/`review`（逐维度要点），
  主线不再只按实验型论文组织；`plan.paper_type` 随结果输出。
- **页级金标准**（新 `golden.py`）：为每页产出 `narrative_role` + `must_have` + 来源锚点
  （章节/页码/图注）+ 逐规则 `checks`；`golden.json` 随结果输出，`check_golden` 的自检
  违例作为真实 error 计入 cross-checks。标题页只查标题（不再错误要求要点）。
- **图表数据绑定重绘**（新 `redraw.py` + `figures.generate_redraws`）：图/表名匹配到
  CSV/TSV/JSON 数据源时，用 matplotlib 真实重绘 PNG 并**升级为 raster_embed 嵌入 deck**
  （`figure_handling.embedded`）；数据不可解析则如实失败、不伪造曲线，仍按引用处理。
- **OOXML 深度结构校验**（`checks._verify_ooxml_structure`）：`[Content_Types].xml` 对每
  个 slide/layout/master/theme 的 Override 完整性、媒体扩展名 Default、
  `sldIdLst→slide` 解析、`slide→layout→master→theme` 关系链逐级校验，捕捉纯 XML
  良构检查看不到的「打不开/掉页」类缺陷。
- **溢出估算改进**（`format`）：CJK=1.0em、大写/数字=0.62em、小写=0.5em 的分档宽度 +
  词边界贪心换行 + 项目符号缩进（26pt），替换旧的 `ceil(total/box)` 近似。
- **质量指标**（`contract.compute_quality`）：证据覆盖率、备注覆盖率、每页要点数、
  溢出风险率、图表处理（embedded/redrawable/cited_only）、检查错误数，为
  base-vs-skill 对照提供可量化字段。
- **受众术语对照**（`editing.AUDIENCE_GLOSSARY`/`apply_glossary`）：`general` 受众的
  确定性术语替换（端到端/范式/消融实验/鲁棒/benchmark/SoTA），逐条记录、可复核；
  `references/audience_glossary.md` 说明换受众/换语言的两层分工。
- **渲染后边缘裁切检查**（`preview._render_edge_check`）：office 真实渲染出的 PNG 采样
  3% 边缘带，检测触边墨迹（文本/图形被裁切风险），写入 `preview_info.edge_check`。
- `_sentences` 阈值 20→6，保留「We fit a curve.」等短但真实的句子，避免短章节产生空要点页。
- 自测 8→13 项全过（新增 paper_type/golden/quality/audience_glossary/redraw_data）。

## 1.4.1 — 2026-12-20（审阅修复）

- **页脚/页码真实继承**：模板 slides 新建时原本没有 `ftr`/`sldNum` 占位符，模板页脚/
  页码可能不显示；现在从所选布局复制空 `ftr`/`sldNum` 占位符（保留 ph type/idx 与
  版式几何；**不复制日期占位符**，避免旧日期）。用 python-pptx 实读确认每页多出
  Footer/Slide Number Placeholder；从零模板不合成页脚。
- **主题色提取修复**：`theme1.xml` 的 `dk1/lt1` 常为 `sysClr`（带 `lastClr`），旧版只读
  `srgbClr` 导致这两色缺失；现回退读 `lastClr`，默认模板 12 色齐全。
- **4:3 模板溢出估算修复**：format 的正文宽度对模板模式改用 slide_size 比例
  （带图时按收窄后的显式盒缩放），不再用 16:9 的固定 10.287M EMU；`audit_figures`
  增加 `box_emu`（x,y,cx,cy）供核对 contain 框。
- **页脚审计措辞**：`format_audit.consistency.footer` 如实说明模板模式复制 ftr/sldNum、
  不复制日期；from-scratch 无页脚。文档同步。
- `format_audit`、`version/figure_handling/...` 等字段在 build_result 后产生，会重新
  align 合同并恢复 complete；已在模板 4:3 + `format_audit` 合同上实测。

## 1.4.0 — 2026-12-20（面向 `ppt-710fbc72` 学术 PPT 模板与格式适配）

- **模板与格式审计**：新增 `format` 模块，产出 `result.json.format_audit`，覆盖五个适配点
  ——模板套用（mode/layouts/主题字体色板/继承）、逐页溢出启发式估算（`title_overflow_risk`/
  `body_overflow_risk`，CJK≈1.0em/Latin≈0.55em）、字体颜色（读 theme1.xml 的 fontScheme/
  clrScheme，标 East Asian 回退风险）、图表缩放（contain/aspect_ratio）、批量一致性
  （统一版式/页脚/标题位置/备注）。
- **起始 deck 适配**：`discovery` 模板字段别名新增 `source_deck`/`starting_deck`/
  `input_deck`/`existing_deck`/`base_deck`/`initial_deck`/`deck_path`，起始 deck 与空白模板
  统一按「复用其母版/版式」处理。
- `deck` 在 `deck_info` 返回 `embedded_figures`（每图 `{ref, media, mode: contain, aspect_ratio}`）
  供格式审计。
- 自测由 7 项扩为 8 项（新增 `format_audit`），8/8 通过。

## 1.3.0 — 2026-12-20（审阅修复）

- **图表匹配修复**：Figure/Table 共用候选名会让 Table 1 错配 `figure1.png`；现按
  类型分候选名（table1/tab1… vs figure1/fig1…），裸数字文件只在对应
  `figures/`/`tables/` 目录内使用；JPEG 头读取扩大到 256KB（EXIF/ICC 后仍可读），
  新增 GIF 宽高解析。验证同时存在 `figure1.png` + `table1.png`。
- **`figure_handling` 不再缺失**：论文有图/表但没有任何可用图像时，也输出
  `{embedded: [], redrawable: [], cited_only: [...]}`，不再漏报引用。
- **版本证据进入交付目录**：除 `/app/work` 外，`/app/output` 也写
  `changelog.jsonl`、`run_log.jsonl`、`diff.json`、`versions/vNNN/plan.json`；
  `result.artifacts` 登记；`result.version` 仍是本轮摘要。
- **回退可复现**：`versions --rollback N` 后普通 `run` 会优先复用 `work/plan.json`
  （不再重新起草），并用同一 `work` 继续递增版本；`run --plan` 仍显式优先。
- **迭代字段参与合同对齐**：`version`/`changelog`/`run_log`/`diff` 在首次 align 之后
  才产生；现补充后重新 align，并在无缺失且无 check error 时恢复 `complete`；
  新增 `iteration_contract_fields` 测试（7/7）。
- **健壮性**：`case.json`/plan/edit/expand 读取支持 UTF-8 BOM（Windows 下
  `Set-Content -Encoding UTF8` 生成的文件不再报 JSONDecodeError）。

## 1.2.0 — 2026-12-20（面向 `ppt-6ad93034` 学术 PPT 生成与编辑）

- **内容编辑**：新增 `edit` 子命令，作用域补丁只改指定页指定字段（`--edit-file`）、
  确定性压缩（`--compress`，单页要点数/字符上限，截断加省略号可追溯）、追加要点
  （`--expand-file`）；新增 `editing.AUDIENCE_PRESETS`（导师/评审/同行/通用）。
- **图表插入**：新增 `figures` 模块，发现真实图表文件并分三类——`raster_embed`
  （PNG/JPEG/GIF 原样嵌入）、`redraw`（SVG/数据可重绘）、`cited_only`（无图仅引用）；
  `ooxml.build_picture` + `deck` 图片嵌入（`ppt/media/`、图片关系、内容类型、宽高比保持、
  文字区收窄）；`result.json.figure_handling` 输出 `embedded/redrawable/cited_only`。
- **演示稿迭代**：新增 `versioning` 模块，每次 `run`/`edit` 写追加式 `changelog.jsonl`
  + `versions/vNNN/plan.json` 快照 + 逐页结构 diff；`versions` 子命令查看/`--rollback`
  回退；`result.json.version` 记录本轮版本/原因/差异。
- `result.json` 新增 `figures` / `figure_handling` / `version` 字段。
- 自测由 4 项扩为 6 项（新增 `versioning_and_edit`、`figure_embed`），6/6 通过
  （1.3.0 增 `iteration_contract_fields`，7/7）。

## 1.1.0 — 2026-12-20

- **修复 from-scratch OOXML 关系冲突**：`presentation.xml` 的 `sldIdLst` 与 rels 的
  slide rId 曾与 layout rId（rId10/rId11）冲突，8 页以上会指向 SlideLayoutPart；
  现按顺序分配 rId；全部 8 页/8 notes 已用 `python-pptx` 实读通过。
- **修复 notes 关系**：notesSlide 增加 notesMaster 关系；注入/复用模板 notesMaster。
- **模板复用重做**：复制模板母版/主题/版式/媒体，重建全部 slide 实例（不再覆盖 slide1
  后留下旧 sldId/旧页）；修复 sldId↔rels 不一致；适配非 16:9（4:3）模板；模板页
  `layout` 可指定；内容页在模板模式下继承占位符几何/字体（fit_template）。
- **新增真实预览**：`preview/presentation.pdf`、`preview/slide_*.png`、
  `preview/contact_sheet.png`；有 LibreOffice 时用实际 PPTX 转 PDF，否则用 Pillow
  从同一 plan 绘制分镜预览并如实标 `pillow_plan_storyboard`；`preview_unavailable`
  会降 `partial`；`check` 校验预览存在。
- **合同鲁棒性**：支持 flat map、list、`fields`、`required`/`properties`（JSON-Schema-like）
  与 `required_outputs`/`required_files`；缺字段/缺文件降 `partial`；已知等价文件
  （deck→deck.pptx、preview→slides.pdf 等）可物化并记 `materialized_files`；支持
  `report`/`plan`/`preview`/`previews`/`pdf` 等别名。
- **交叉核对加严**：`number_not_found` 由 warn 改为 error；论文图表索引为空时引用
  图表号也报错；`_ref_numbers` 纳入 `figure_refs`；数字比对去掉全部空白。
- **独立 QA 加严**：关系目标存在、rel 重复 Id、slide/notes 数与 plan 一致、
  `check` 读取 result.json/合同/预览；`slide_limit`、缺标题/备注/证据改为 error。
- **主线修复**：不再把 Markdown `##` 标题当要点；页数紧张时优先删支撑页、保留结论；
  PDF 解析支持 `pdftotext` 路径发现与 `pypdf` 回退。
- 自测由 3 项扩为 4 项；最小示例 8/8、合同 5/5、预览 8 PNG + PDF。

## 1.0.0 — 2026-12-20

- 首发版本，面向 `ppt-c7b80f0d`（论文转学术 PPT）。
- 论文解析：PDF（pdftotext）/ Markdown / 纯文本；抽取标题、章节、图注、表注、页码、数字单位。
- 主线草稿：问题→方法→结果（逐图/逐表）→局限→结论，页数预算约束；支持 `plan.json` 覆盖。
- 证据映射：每页回溯图/表/章节/页码；图/表编号与数字单位交叉核对。
- PPTX 生成（纯标准库 OOXML + zipfile）：模板复用（复制母版/版式）与内置 16:9 极简母版
  两种模式；真实 `<a:t>` 文本 + 讲解备注（与页面内容分离）。
- `output_contract` 字段对齐（缺项标 `null`，不编造）。
- 独立检查 `check`：zip/XML 结构、部件齐全、交叉核对、页数/标题/备注/证据。
- 本地合成自测 `scripts/selftest.py`（3/3；1.1.0 扩为 4/4）。
