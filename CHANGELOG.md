# Changelog

## 1.8.0 — 2026-12-26（保底结果 / 接口字段 / 实体关系表 / 验证报告 / 更短的操作规程）

官方记录：1.7.0（attempt 181824）终评 66/100，与 1.4.1（66）、1.5.1（67）持平——1.6/1.7 新增的对照、渲染器钩子、
独立读取没有改变自动评分。平台只给总分，不给分项。本轮改动针对一个可核实的事实：此前版本的 `result.json`
对题面接口常用的字段名（`editable_source`、`exported_artifacts`、`rendered_preview`、`entity_relation_table`、
`verification_report`、`sources`）没有真实值，只能以 `null` 占位并把 `status` 降为 `partial`；列表形式的
`output_contract` 还会在读 case 时被丢弃。

- **保底结果 `init`**：新命令 `init --input --out --work` 在任何工作之前写出合同形状的 `result.json`：每个声明字段
  为 `null` 并带 `null_reasons`，`status=running`，`change_records` 记录 init；`run` 开始时也会写一次（保留已有记录）。
  中途崩溃不再留下缺失的 `result.json`。
- **接口字段由真实产物填充**（`contract.fill_semantic_fields`）：`editable_source`（pptx 路径/格式/SHA-256/字节/页数）、
  `exported_artifacts`（全部交付文件的路径/类型/SHA-256/字节，`result.json` 自身除外）、`rendered_preview`（PDF/PNG、
  来源、`real_render`、边缘裁切检查）、`entity_relation_table`、`verification_report`、`sources`（case/论文/模板/起始 deck
  的角色、路径、SHA-256）。无法产生的字段保持 `null` + 原因，并生成一条 `material_missing` 不确定性记录。
- **实体关系表**（新模块 `relations`）：`entity_relation_table.json/.csv`——slide→claim→point/evidence、slide→figure→来源、
  slide→layout、迁移页→源页、数字在源文本中的逐字命中，全部由构建 deck 的 plan/evidence 派生。
- **验证报告**：`verification_report.json/.md` 汇总交叉核对、独立读取器、页级金标准、溢出估算、预览裁切检查与不确定性。
- **不确定性分类**：`uncertainty` 从字符串列表改为 `{category: material_missing|cannot_judge|run_failed, note, source}`；
  `change_records` 记录 init→run→build→result。
- **修复**：`output_contract` 为列表时被丢弃（`discover` 现在保留列表）；`null_reasons` 随字段填充同步清除。
- **独立复核**：`check` 新增接口字段复核（可编辑源哈希、导出文件存在与哈希、关系表文件、不确定性类别、
  `null_without_reason`/`null_reason_stale`）。
- **SKILL.md** 从 26 KB 压缩到约 17 KB：硬规则 → 线性 4 步（init → run → 目视 → check）→ 调整 → 证据/图表/模板 →
  渲染器 → 迭代/对照 → 结果字段 → 失败表；细节留在 `references/`。
- 自测 20→**21/21**（新增 `contract_interface_fields`：列表型合同 8/8 字段、保底结果、关系表一致性、验证报告、来源哈希、
  不可产生字段的 `partial` 路径、`check` 的接口字段复核）。

## 1.7.0 — 2026-12-26（增益可验证性 / 与现有工具对照 / 渲染器直连 / 独立读取）

针对 1.6.0 模拟评分中仍会失分的四项：

- **对照运行 `compare`**（新模块 `baseline`）：从同一输入确定性构建两种基线——段落分页 deck，
  以及 python-pptx 可用时的「默认版式填充」deck——用与 Skill deck 相同的指标（证据/备注覆盖率、
  每页要点、溢出风险页、图表处理、耗时）对照，写 `baseline_comparison.json` 并摘要到
  `result.json.baseline_comparison`；`result.timing.run_seconds` 记录本次运行耗时。基线在文件与
  文档中都标明是代理，不是平台基础 Agent。
- **与现有工具的对照**：新增 `references/comparison_with_existing_tools.md`，按官方文档列出与
  Pandoc pptx writer、Marp CLI、python-pptx 常规用法的能力边界，并给出最小示例的同输入对照数字。
- **渲染器直连**：`run --renderer "<命令> {pptx} {outdir}"`（或 `OFFICE_RENDERER_CMD`）在 soffice
  之前调用环境的 office 渲染器，把其 PDF/PNG 登记为真实预览并做边缘裁切检测；失败时记录
  `external_renderer.error` 并回退。`preview` 新增 `images_source`，区分真实渲染 PNG 与 Pillow 分镜。
- **独立读取验证**：python-pptx 可用时，`run`/`check` 用它独立打开 deck，核对页数并确认每页
  占位符 `idx` 存在于其版式（`cross_checks.reader`，不匹配记 `placeholder_not_in_layout` /
  `reader_slide_count_mismatch`）；不可用时只记录 `available: false`，不作为错误。
- **修复 `check` 对迁移稿的误报**：起始 deck 迁移后单独运行 `check` 曾把源页携带的「Figure N」当作论文
  图号核对（无论文索引 → 误报 `figure_ref_missing`、退出码 3）。现在 `check` 与 `run` 使用同一规则：
  数字核对以源 deck 全文为准，图/表索引核对不适用；自测 `starting_deck_migration` 增加该断言。
- **自测** 18→20 项：新增 `baseline_compare_and_reader`、`external_renderer_hook`（替身渲染器）。
  有 Pillow + matplotlib 时 20/20；无 matplotlib 时 19/20；python-pptx 可用时额外覆盖独立读取
  与 python-pptx 基线。
- 文档同步：`SKILL.md`（§2.3 渲染器、§6 对照运行、§7 新增故障行）、`SUBMISSION.md`、`README.md`、
  `NOTICE.md`、`references/`（输入输出契约、故障排查、验证与限制）。
- 1.7.0 已以 attempt 181824 提交，官方终评 66/100（见 1.8.0 条目）。

## 1.6.0 — 2026-12-26（失分点修复：占位符继承与几何 / 起始 deck 迁移 / 中文解析 / 外部渲染预览）

针对 1.4.1（66 分）与 1.5.1（67 分）两次官方评分后按代码逐项核查出的失分点：

- **占位符真实继承**：模板模式下页占位符写入所选版式的 `type`/`idx`（此前正文固定
  `idx="1"`、标题无 idx）；标题/正文占位符不再写坐标，由版式继承；几何按「版式占位符 →
  母版占位符（按 idx 对应）」解析，无 `type` 的占位符按 OOXML 默认视为 `obj`（PowerPoint
  中文默认版式的写法）。有图片的页在版式正文框内切出文字框与图片区（图片等比居中），
  文字框坐标保持模板 EMU，不再按 16:9 缩放。`format_audit.template.placeholder_inheritance`
  统计实际继承页数，溢出估算改用版式/母版的真实几何框。中文版式名（标题幻灯片 / 标题和
  内容 / 仅标题 / 节标题）纳入识别。
- **起始 deck 迁移**（新模块 `migrate`）：输入同时含模板与起始 deck，或只有起始 deck 时，
  `content_source=starting_deck`，逐页迁移标题/要点/备注/图片（表格行转文字行），图片从
  源 deck 媒体部件抽出后真实嵌入；每页证据为 `starting deck slide N`；源页无备注只告警、
  页数超限只告警不丢页；无标题占位符的页按「首段很短」提升标题并记录 `title_from_body`；
  纯图片页保持为内容页。此前起始 deck 被当作模板、内容被丢弃。
- **中文论文解析**：章节标题识别 `一、引言` / `第三章 方法` / `3.2 实验方法`；图注 `图 N`、
  表注 `表 N`（行首或带冒号）；章节角色与问题/局限关键词中英文并备；证据引用写实际章节
  标题；图/表编号交叉核对支持 `图 N` / `表 N`。
- **要点短语化**：默认草稿的要点在子句边界（`，`/`;`/`,`）截短为短语并加 `…`，中英文均
  不拆数字；此前英文论文逐句、中文论文整段上页。
- **外部渲染预览登记**：新子命令 `attach-preview --pdf --png-dir --source`，把环境提供的
  office 渲染器输出复制到 `preview/`、做边缘裁切检测并改写 `result.preview`（标注来源）；
  `soffice` 查找增加 `SOFFICE_PATH`/`OFFICE_RENDERER_BIN` 与更多安装目录。
- **自测** 13→18 项（有 Pillow + matplotlib 时 18/18；无 matplotlib 时 17/18）：新增模板
  几何继承（含母版几何回退）、起始 deck 迁移、中文论文、短语截断、`attach-preview`；
  原模板复用用例不再只以自产 deck 为模板。另在本机一份真实 PowerPoint 中文模板/演示稿上
  做本地探测（不随包提交）：论文→模板 `complete`、7 个内容页占位符继承与几何解析成功；
  起始 deck 迁移 14 页 42 图 `complete`。
- 文档同步：`SKILL.md`（§2.2 迁移、§2.3 外部预览、§4 继承规则）、`SUBMISSION.md`、
  `README.md`、`NOTICE.md`、`references/`（模板规则、输入输出契约、故障排查、验证与限制）。
- 1.6.0 为尚未提交的候选版本；最近一次官方终评为 attempt 173157（1.5.1）67/100。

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
