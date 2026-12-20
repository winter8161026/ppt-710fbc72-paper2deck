# SUBMISSION

本提交面向 Playground 题目 `ppt-710fbc72`（学术 PPT 模板与格式适配）。

## 好任务

**面向哪类任务。** 把一篇论文/研究材料转成「主线成立、页序可讲、证据可回溯、可编辑」，
并且**真正套进指定模板的母版/版式/占位符/主题字体与配色**、导出件与 pptx 渲染一致的学术
演示。论文是连续叙述，PPT 是页级离散表达，转换不是「把段落切成行」，而是一次结构重写
加持续的模板/格式适配。

**典型输入。** 论文（PDF/Markdown/纯文本）、PPTX 模板或起始 deck、听众、时长、页数上限、
`output_contract`、可选图表图像/数据文件。

**期望产出。** 可编辑 PPTX（真实文本 + 讲解备注）、逐页证据映射（图/表/章节/页码）、
真实套用模板（母版/版式继承可查）、嵌入真实图表（位图等比）或引用、逐页 diff 与版本记录、
模板/格式审计（溢出/字体/颜色/图表缩放/批量一致性）、满足 `output_contract` 的
`result.json`、渲染预览（PDF/PNG）。

**明确不处理。** 论文精读结论的语义生成、科研绘图本身的图形设计与美化、学术写作润色、
公式 OCR、扫描件文字识别、生图式自由重绘。缺失来源不虚构图/表/数字，不伪造模板继承。

**为什么值得做。** 现有工具最常见失败是「生成像 PPT、却进不了真实流程」：段落贴页、
图号错位、数字漂移、文本框溢出后靠压字号硬塞、母版与版式并未真正继承、导出 PDF 字体被换、
图片被裁。本题的判定标准——指定模板被真实套用（母版/版式/占位符继承可查）、页内内容与
源论文图表对得上、整册版式与导出结果可复跑并逐页核对——正是确定性脚本可客观核验、
而生图/大段摘要式方案最不可靠之处。

## 好作品

**整体分工。** 入口 `SKILL.md` 定义工作流与硬规则；`scripts/paper2deck.py` 与
`scripts/paper2deck/` 是确定性引擎（核心生成/核对纯标准库；预览用 Pillow/LibreOffice）；`references/` 说明契约与规则；
`examples/` 提供合成最小示例；`scripts/selftest.py` 做本地自测。

**主要步骤（一条命令 `run`）。**

1. **读题**：解析 `/input/case.json`（字段名容错），得到论文路径、模板路径、听众、
   时长、页数上限、`output_contract`。
2. **论文解析**：PDF 用 `pdftotext`（失败如实记录），或直接读 Markdown/文本；抽取
   标题、章节、图注（`Figure N.`）、表注（`Table N.`）、页码（PDF 分页符）、数字单位。
3. **主线草稿（按论文类型自适应）**：识别 `experiment`/`theory`/`review`——实验型走
   问题→方法→结果（逐图/逐表）→局限→结论；理论型走设定→主要结果→推论；综述型走
   逐维度要点→开放问题→结论与展望，均受页数预算约束；默认**逐字引用论文原句**，保证
   数字/结论不漂移；Agent 可经 `plan.json` 改写为短语。
4. **图表插入（三类 + 数据重绘）**：发现真实图表文件——位图原样嵌入（保持宽高比）、可编辑
   矢量 SVG 记为「可重绘」（不内嵌）、有 CSV/TSV/JSON 数据源时用 matplotlib **真实重绘 PNG
   并嵌入 deck**（数据不可解析则如实退回引用）；无图只文字引用；
   `result.json.figure_handling` **始终**给三类清单；Figure/Table 按类型匹配不互换。
5. **生成 deck**：有模板则复制母版/主题/版式/媒体并在其版式上重建页实例；模板布局若有
   `ftr`/`sldNum` 占位符，会复制到每页（页脚/页码继承；不复制日期占位符，避免旧日期）；
   无模板则内置 16:9 极简母版（不合成页脚）。文字始终是 `<a:t>` 文本运行，可逐页编辑。
6. **证据映射 + 讲解备注**：每页写 `evidence`（图/表/章节/页码）；备注写过渡/强调/
   补充证据，不照读页面。
7. **交叉核对 + 合同 + 页级金标准**：图/表编号必须在论文中存在（否则 error）；数字+单位
   应在论文逐字出现（否则 error）；`golden.json` 给每页叙事角色/必含要素/来源锚点并自检
   （违例为 error）；`result.json.quality` 给证据覆盖率/备注覆盖率/每页要点/溢出风险率/
   图表处理等可对照指标；`output_contract` 逐字段对齐，缺项标 `null` 不编造。
8. **版本与回退**：每次 `run`/`edit` 写追加式 `changelog.jsonl` + `versions/vNNN/plan.json`
   快照 + 逐页 `diff`；并镜像到 `output/`（`changelog.jsonl`、`run_log.jsonl`、`diff.json`、
   `versions/`）；`versions --rollback N` 后直接 `run` 回退复现（1.3.0 起 run 优先 work plan）。
9. **模板与格式审计**：产出 `result.json.format_audit`——模板套用（mode/layouts/主题字体
   色板/继承，含 sysClr lastClr）、逐页溢出启发式估算（`title_overflow_risk`/`body_overflow_risk`，
   4:3 按实际 slide_size 比例，CJK/拉丁分档宽度 + 词边界换行 + 项目符号缩进）、图表缩放
   （contain/aspect_ratio/box_emu）、批量一致性（统一版式/页脚/标题位置/备注）。溢出为估算，
   非渲染结果；office 真实渲染出的 PNG 另做边缘裁切检查。

**内容编辑。** `edit --edit-file` 作用域补丁（只改指定页指定字段）、`edit --compress`
确定性压缩、`edit --expand-file` 追加要点；换受众/换语言分两层——`editing.apply_glossary`
做确定性术语替换（逐条记录、可复核），自由改写由 Agent 完成、Skill 落地并对照校验
（`references/editing_rules.md`、`references/audience_glossary.md`）。

**模板适配。** 模板字段别名含 `source_deck`/`starting_deck`/`input_deck`/`existing_deck`/
`base_deck` 等，起始 deck 与空白模板统一按「复用其母版/版式」处理；`references/format_rules.md`
写清溢出估算、字体颜色、图表缩放、批量一致性规则。

**调用与复用。** `python scripts/paper2deck.py run --input /input --out /app/output
--work /app/work`；新案例只需换 `case.json` 与论文/模板。`inspect` 只读盘点、
`plan` 生成草稿、`edit` 局部编辑、`versions` 查看/回退、`check` 独立复核（zip/XML/交叉核对）。

## 好效果

**验证过什么。** `scripts/selftest.py` 13/13：①合成论文 → 8 页可编辑 PPTX（8 slide 部件 +
8 notes 部件、逐页证据映射、真实 PDF/PNG 预览、0 错误 0 警告）；②伪造 `Figure 9` 引用被
交叉核对标记为 error；③把生成 deck 当模板再跑，验证 `template-reuse` 模式重建页实例（含
OOXML 深度结构链）；④合同形态（flat / schema-like / required_outputs）与缺项降 `partial`；
⑤`edit` 局部改页 → 版本 2、逐页 diff 记录、`rollback` 回退到版本 1 复原、回退后 plain run
版本 3 仍复原；⑥同时提供 `figure1.png` 与 `table1.png` → 各自嵌入 `ppt/media`、`<p:pic>` +
关系正确、`figure_handling.embedded=["Figure 1","Table 1"]`、无图的 `Figure 2` 记为
`cited_only`，不互换；⑦合同要求 `version/figure_handling/changelog/run_log/diff` + 版本文件
时仍 `complete`；⑧超长标题/正文页被 `format_audit.overflow` 标 `overflow_risk`，普通页不
误报；⑨论文类型识别（experiment/theory/review 三分支）；⑩页级金标准 `golden.json` 生成 +
自检通过（结果页锚定图注/来源章节）；⑪质量指标 `quality` 输出证据/备注覆盖率与图表处理；
⑫受众术语替换（端到端→整体、鲁棒→稳健）逐条记录；⑬CSV 数据源经 matplotlib 真实重绘 PNG
（`figure_handling.embedded`），坏数据如实失败不伪造曲线。最小示例 `examples/minimal_case/`
端到端 `status=complete`、`contract_alignment` 5/5 满足。

**方法。** 合成 Markdown 论文与最小 PNG/CSV（纯标准库 + matplotlib 生成）内嵌于测试；逐项
断言 zip 完整、所有 XML/rels 良构、`[Content_Types].xml` 齐全、slide/notes 部件存在、嵌入
媒体/图片关系/内容类型正确、slide→layout→master→theme 链完整、证据映射非空、图号交叉核对
通过、金标准自检、版本 diff 与回退复原、数据重绘产物真实存在。

**仍会失败或有限制。** ①手写 OOXML 通过结构/关系/内容类型/关系链深度自检，但**未在
Microsoft PowerPoint 实机**打开/放映（建议目标环境确认）；②模板版式名非常规时按
占位符类型回退，仍可能退化；模板旧 slide 实例会重建（需在 plan 重述旧页）；③PDF 依赖
`pdftotext`（支持 bundled 路径发现与 pypdf 回退），扫描件/加密/图片式 PDF 不 OCR；
④本机无 LibreOffice：预览为 Pillow plan 分镜（非像素级渲染），有 office 环境会自动优先
实际渲染并做边缘裁切检查；⑤数据重绘依赖 matplotlib（平台提供），无 matplotlib 时数据源
图退回引用；SVG 仍只记录不自动重绘/内嵌；⑥`edit --compress` 是确定性截断（省略号），
不是语义改写，截断后的科学限定语需复核；⑦溢出检查是分档宽度 + 词边界换行的**确定性
启发式估算**，不是像素级渲染，真实溢出以 `preview` 渲染为准；⑧`golden.json` 是自推导
页级金标准，非平台隐藏金标准；⑨未内置基础 Agent 对照运行结果；⑩未取得平台隐藏案例与
白板，不声称对隐藏案例的表现，也不声称官方分数。以上均写入 `NOTICE.md` 与
`references/`。

## 文件类型与凭证

提交包只含文本类文件（.md/.txt/.json/.yaml/.toml/.csv/.tex/.py/.sh/.js/.html/.css/.svg/LICENSE），
无二进制文档（运行时产物 `presentation.pptx` 由平台测试时生成，**不在提交包内**）；
任何文件均不写入账号、密码、令牌或 API Key。
