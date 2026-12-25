# SUBMISSION

本提交面向 Playground 题目 `ppt-710fbc72`（学术 PPT 模板与格式适配）。

## 好任务

**面向哪类任务。** 把一篇论文/研究材料转成「主线成立、页序可讲、证据可回溯、可编辑」，
并且**真正套进指定模板的母版/版式/占位符/主题字体与配色**、导出件与 pptx 渲染一致的学术
演示；或者，输入已经有一份起始 deck（组会稿、旧版本汇报稿），要求把它的内容**原样迁移**
到指定模板上，不丢页、不改字、不丢图。论文是连续叙述，PPT 是页级离散表达，转换不是
「把段落切成行」，而是一次结构重写加持续的模板/格式适配。

**典型输入。** 论文（PDF/Markdown/纯文本，英文或中文）、PPTX 模板、可选的起始 deck、听众、
时长、页数上限、`output_contract`、可选图表图像/数据文件；运行环境可能另提供 office
渲染器（如 `office-renderer`）。

**期望产出。** 可编辑 PPTX（真实文本 + 讲解备注）、逐页证据映射（图/表/章节/页码，迁移
稿为源 deck 页号）、真实套用模板（页占位符的 type/idx 与几何继承可查）、嵌入真实图表
（位图等比）或引用、逐页 diff 与版本记录、模板/格式审计（占位符继承/溢出/字体/颜色/
图表缩放/批量一致性）、满足 `output_contract` 的 `result.json`、渲染预览（PDF/PNG，或登记
外部渲染器的输出）。

**明确不处理。** 论文精读结论的语义生成、科研绘图本身的图形设计与美化、学术写作润色、
公式 OCR、扫描件文字识别、生图式自由重绘。缺失来源不虚构图/表/数字，不伪造模板继承，
不为源 deck 编造演讲备注。

**为什么值得做。** 现有工具最常见失败是「生成像 PPT、却进不了真实流程」：段落贴页、
图号错位、数字漂移、文本框溢出后靠压字号硬塞、母版与版式并未真正继承（页占位符 idx 与
版式不符、坐标写死）、模板几何不认识 PowerPoint 中文版式、起始稿内容被当作模板丢弃、
导出 PDF 字体被换、图片被裁。本题的判定标准——指定模板被真实套用（母版/版式/占位符
继承可查）、页内内容与源论文图表对得上、整册版式与导出结果可复跑并逐页核对——正是
确定性脚本可客观核验、而生图/大段摘要式方案最不可靠之处。

## 好作品

**整体分工。** 入口 `SKILL.md` 定义工作流与硬规则；`scripts/paper2deck.py` 与
`scripts/paper2deck/` 是确定性引擎（核心生成/核对纯标准库；预览用 Pillow/LibreOffice，或登记
外部渲染器输出）；`references/` 说明契约与规则；`examples/` 提供合成最小示例；
`scripts/selftest.py` 做本地自测。

**主要步骤（一条命令 `run`）。**

1. **读题**：解析 `/input/case.json`（字段名容错），得到论文路径、模板路径、起始 deck、
   听众、时长、页数上限、`output_contract`。输入里的 PPTX 按角色区分：`template` 只提供
   母版/版式（原页实例被替换）；`starting_deck`（别名 `source_deck`/`input_deck`/
   `existing_deck`/`base_deck` 等）是内容来源；两者同时出现即「迁移到模板」。只有一份
   deck 时，`inspect` 按文件名（`template`/`模板`/`layout`）、`content_source`/`mode` 提示与
   deck 是否含正文内容给出 `content_source: paper | starting_deck` 的判定与依据。
2. **论文解析**：PDF 用 `pdftotext`（失败如实记录），或直接读 Markdown/文本；抽取标题、
   章节（英文标题与 `一、引言` / `第三章 方法` / `3.2 实验方法` 等中文编号标题）、图注
   （`Figure N.` / `图 N`）、表注（`Table N.` / `表 N`，行首或带冒号才算图注，`如图1所示`
   这类正文引用不算）、页码、数字单位。
3. **主线草稿（按论文类型自适应）**：识别 `experiment`/`theory`/`review`——实验型走
   问题→方法→结果（逐图/逐表）→局限→结论；理论型走设定→主要结果→推论；综述型走
   逐维度要点→开放问题→结论与展望，均受页数预算约束；章节角色按中英文别名识别，证据
   引用写实际章节标题。要点取论文原句并**在子句边界截短为短语**（`，`/`;`/`,` 处截断，
   尾部加 `…`，不拆数字），不靠改写保证数字/结论不漂移；Agent 可经 `plan.json` 改写。
4. **起始 deck 迁移**（`content_source=starting_deck`）：读取源 deck 的页序、每页标题/
   正文/备注/图片（表格行按 ` | ` 拼成要点），图片从媒体部件抽出后真实嵌入；每页证据为
   `starting deck slide N`。无标题占位符的页按「首段很短」提升标题（记录
   `title_from_body`），纯图片页保持为内容页；源页无备注只告警不编造；页数超限只告警
   不丢页，由 Agent 用 `edit` 合并。
5. **图表插入（三类 + 数据重绘）**：发现真实图表文件——位图原样嵌入（保持宽高比）、可编辑
   矢量 SVG 记为「可重绘」（不内嵌）、有 CSV/TSV/JSON 数据源时用 matplotlib **真实重绘 PNG
   并嵌入 deck**（数据不可解析则如实退回引用）；无图只文字引用；
   `result.json.figure_handling` **始终**给三类清单；Figure/Table 按类型匹配不互换。
6. **生成 deck（占位符真实继承）**：有模板则复制母版/主题/版式/媒体并在其版式上重建页
   实例。标题页/内容页版式按名称选择（`Title Slide`/`Title and Content` 及中文名「标题
   幻灯片」「标题和内容」「仅标题」「节标题」等），名称不识别时按占位符类型回退（无
   `type` 的占位符按 OOXML 默认视为 `obj`）。页占位符写所选版式的 `type`/`idx`（正文
   `idx="2"` 的版式生成 `idx="2"`），标题/正文占位符不写坐标、由版式继承；几何按「版式
   占位符 → 母版占位符（按 idx 对应）」解析，有图片的页在该正文框内切出文字框与图片区
   （图片等比居中，文字框坐标为模板 EMU，不做 16:9 缩放）。模板布局若有 `ftr`/`sldNum`
   占位符，会复制到每页（不复制日期占位符，避免旧日期）；无模板则内置 16:9 极简母版。
   文字始终是 `<a:t>` 文本运行，可逐页编辑。
7. **证据映射 + 讲解备注**：每页写 `evidence`（图/表/章节/页码，迁移稿为源页）；备注写
   过渡/强调/补充证据，不照读页面。
8. **交叉核对 + 合同 + 页级金标准**：图/表编号（`Figure N` 与 `图 N`）必须在论文中存在
   （否则 error）；数字+单位应在论文（迁移稿为源 deck 全文）逐字出现（否则 error）；
   `golden.json` 给每页叙事角色/必含要素/来源锚点并自检（违例为 error；迁移稿的
   「源页无备注」记为不适用）；`result.json.quality` 给证据覆盖率/备注覆盖率/每页要点/
   溢出风险率/图表处理等可对照指标；`output_contract` 逐字段对齐，缺项标 `null` 不编造。
9. **版本与回退**：每次 `run`/`edit` 写追加式 `changelog.jsonl` + `versions/vNNN/plan.json`
   快照 + 逐页 `diff`；并镜像到 `output/`；`versions --rollback N` 后直接 `run` 回退复现。
10. **模板与格式审计**：`result.json.format_audit`——模板套用（mode/版式名/继承，含
    `placeholder_inheritance`：继承版式标题/正文占位符、使用版式几何、图片落入版式正文框
    的页数）、逐页溢出估算（模板场景下容量取自版式/母版占位符的真实几何框）、图表缩放
    （contain/aspect_ratio/box_emu）、批量一致性。溢出为估算，非渲染结果；真实渲染出的
    PNG 另做边缘裁切检查。
11. **预览**：有 `soffice`/`libreoffice`（PATH、环境变量 `SOFFICE`/`SOFFICE_PATH`/
    `OFFICE_RENDERER_BIN` 或常见安装目录）则实际渲染 PPTX→PDF/PNG；否则 Pillow 按同一
    plan 画分镜预览并标注非像素级渲染。环境提供命令行 office 渲染器时，`run --renderer
    "<命令> {pptx} {outdir}"`（或 `OFFICE_RENDERER_CMD`）直接调用它并把输出登记为真实预览；
    非命令行接口则 `attach-preview` 登记。真实渲染的 PNG 另做边缘裁切检测。
12. **独立读取与对照运行**：环境有 python-pptx 时，`run`/`check` 用它独立打开 deck，核对页数并
    确认每页占位符的 `idx` 存在于其版式（`cross_checks.reader`）。`compare` 从同一输入确定性
    构建两种基线（段落分页 deck；python-pptx 默认版式填充 deck），用与 Skill deck 相同的指标
    （证据/备注覆盖率、每页要点、溢出风险页、图表处理、耗时）对照，写 `baseline_comparison.json`。

**内容编辑。** `edit --edit-file` 作用域补丁（只改指定页指定字段）、`edit --compress`
确定性压缩、`edit --expand-file` 追加要点；换受众/换语言分两层——`editing.apply_glossary`
做确定性术语替换（逐条记录、可复核），自由改写由 Agent 完成、Skill 落地并对照校验
（`references/editing_rules.md`、`references/audience_glossary.md`）。

**调用与复用。** `python scripts/paper2deck.py run --input /input --out /app/output
--work /app/work`；新案例只需换 `case.json` 与论文/模板/起始 deck。`inspect` 只读盘点、
`plan` 生成草稿、`edit` 局部编辑、`versions` 查看/回退、`check` 独立复核、
`attach-preview` 登记外部渲染预览、`compare` 基线对照。

## 好效果

**验证过什么。** `scripts/selftest.py` 20/20（有 Pillow + matplotlib 的环境；无 matplotlib
的环境 19/20，仅数据重绘用例失败；python-pptx 可用时额外覆盖独立读取与 python-pptx 基线）：
①合成论文 → 8 页可编辑 PPTX（8 slide + 8 notes 部件、逐页证据映射、真实 PDF/PNG 预览、
0 错误 0 警告）；②伪造 `Figure 9` 引用被交叉核对标记为 error；③把生成 deck 当模板再跑，验证
`template-reuse` 模式重建页实例；④**模板几何继承**：构造中文版式名、正文 `idx="2"`、自定义
占位符坐标、4:3 页面的模板，断言页占位符 `idx` 与版式一致、标题/正文占位符不带坐标、图片落在
版式正文框内、文字框坐标等于版式框的切分值（未被缩放到 16:9）、几何放在母版而版式占位符无
坐标时同样解析；⑤**起始 deck 迁移**：源 deck + 目标模板 → 标题/要点/备注逐页相同、图片真实
嵌入、`content_source=starting_deck`、`complete`，两份无名 pptx 按文件名自动区分角色；
⑥**中文论文**：`一、引言`…`五、结论` 章节识别、`图 1`/`表 1` 图注、要点在子句边界截短、
证据引用为实际章节标题、金标准自检通过；⑦短语截断规则（中英文，不拆数字）；⑧`attach-preview`
登记外部 PDF/PNG、边缘裁切检测、非 PDF 拒绝；⑨**对照运行**：`compare` 产出两种基线并用相同
指标对照，Skill 的证据/备注覆盖率高于基线，python-pptx 可用时独立读取通过、占位符全部在版式内；
⑩**外部渲染器钩子**：`--renderer` 调用替身渲染器得到登记的 PDF/PNG 与边缘检测，失败的渲染器
记录错误并回退；⑪合同形态与缺项降 `partial`；⑫`edit` 局部改页 → 版本、逐页 diff、`rollback`
复原；⑬`figure1.png` 与 `table1.png` 各自嵌入不互换，无图的 `Figure 2` 记为 `cited_only`；
⑭合同要求版本字段时仍 `complete`；⑮超长页被 `overflow` 标风险、普通页不误报；⑯论文类型
三分支；⑰金标准；⑱质量指标；⑲受众术语替换；⑳CSV 数据源经 matplotlib 真实重绘，坏数据如实失败。

**与现有工具的对照。** `references/comparison_with_existing_tools.md` 按官方文档列出与 Pandoc
pptx writer、Marp CLI、python-pptx 常规用法的能力边界（模板版式套用方式、可编辑性、证据映射、
版本、对照运行），并给出最小示例上的同输入对照：paper2deck 8 页、证据覆盖率 1.0、备注覆盖率
1.0、3 个图/表引用；段落分页基线与 python-pptx 默认版式基线各 4 页、证据/备注覆盖率 0、不识别
图表。基线是确定性代理，不是平台基础 Agent；对照证明的是方法差异，不是排版美观程度。

另用本机一份 **PowerPoint 制作的中文模板/演示稿**（14 页、42 张图片、中文版式名、版式占位
符无坐标且无 `type`）做本地探测（该文件不随包提交）：论文→该模板 `complete`，版式名
识别为「标题幻灯片/标题和内容」，7 个内容页的标题/正文占位符均继承版式、几何经母版解析；
该稿作为起始 deck 迁移 → 14 页、42 张图片全部嵌入、`complete`，仅 14 条「源页无备注」
告警。最小示例 `examples/minimal_case/` 端到端 `status=complete`。

**方法。** 合成 Markdown 论文（英文与中文）与最小 PNG/CSV 内嵌于测试；逐项断言 zip 完整、
所有 XML/rels 良构、`[Content_Types].xml` 齐全、slide/notes 部件存在、嵌入媒体/图片关系/
内容类型正确、slide→layout→master→theme 链完整、占位符 type/idx/坐标继承、证据映射非空、
图号交叉核对、金标准自检、版本 diff 与回退复原、数据重绘产物真实存在。

**与平台评分的关系。** 此前提交的 1.4.1（attempt 172440）与 1.5.1（attempt 173157）官方
终评分别为 66 与 67（`partial`，评语「Solid — refine for a more complete and rigorous
solution」）。按公开评分维度对照代码逐项核查后，1.6.0 针对可核验的失分点做了上列修改
（占位符继承与几何、起始 deck 迁移、中文解析、外部渲染预览、非循环的模板自测），1.7.0 补上
对照运行、独立读取验证与渲染器直连。这些修改对隐藏案例得分的影响未经验证：这两个版本均
尚未提交。

**仍会失败或有限制。** ①手写 OOXML 通过结构/关系/内容类型/关系链深度自检，并在 python-pptx
可用时由其独立打开核对，也在一份真实 PowerPoint 文件上验证了读取与套用，但**未在 Microsoft
PowerPoint 实机**打开/放映生成的 deck（建议目标环境确认）；②模板版式名非常规时按占位符类型
回退，仍可能退化；模板旧 slide 实例会重建（需在 plan 重述旧页）；③PDF 依赖 `pdftotext`（支持
bundled 路径发现与 pypdf 回退），扫描件/加密/图片式 PDF 不 OCR；④本机无 LibreOffice 与平台
渲染器：预览为 Pillow 分镜（非像素级渲染），`--renderer`/`attach-preview` 的集成路径已用替身
渲染器测试，但未对接真实平台渲染器；⑤数据重绘依赖 matplotlib，无 matplotlib 时数据源图退回
引用；SVG 仍只记录不自动重绘/内嵌；⑥迁移只搬内容：源 deck 的版式/母版/主题、组合形状的排版、
SmartArt 与艺术字不随内容迁移，表格转为文字行；⑦`edit --compress` 与要点截断是确定性截断
（省略号），不是语义改写，截断后的科学限定语需复核；⑧溢出检查是确定性启发式估算，不是像素级
渲染，真实溢出以 `preview` 渲染为准；⑨`golden.json` 是自推导页级金标准，非平台隐藏金标准；
⑩`compare` 的基线是确定性代理，不是平台基础 Agent 的实际输出，对照只说明方法差异；
⑪未取得平台隐藏案例与白板，不声称对隐藏案例的表现，也不声称官方分数。以上均写入
`NOTICE.md` 与 `references/`。

## 文件类型与凭证

提交包只含文本类文件（.md/.txt/.json/.yaml/.toml/.csv/.tex/.py/.sh/.js/.html/.css/.svg/LICENSE），
无二进制文档（运行时产物 `presentation.pptx` 由平台测试时生成，**不在提交包内**）；
任何文件均不写入账号、密码、令牌或 API Key。
