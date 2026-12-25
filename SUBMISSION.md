# SUBMISSION — paper2deck 1.8.0（学术 PPT 模板与格式适配）

文本型 Skill 作品：`SKILL.md` + 确定性脚本 + 规则说明 + 合成示例；不含正式案例的预制答案。
官方分数只引用平台回执。

## 好任务

把一篇论文/研究材料转成「主线成立、页序可讲、证据可回溯、可编辑」并且**真正套进指定模板的母版/
版式/占位符/主题字体与配色**的学术演示；或把已有的起始 deck **原样迁移**到指定模板上，不丢页、
不改字、不丢图。输入：论文（PDF/Markdown/文本，中英文）、PPTX 模板、可选起始 deck、听众/时长/
页数上限、`output_contract`、可选图表文件；环境可能另提供 office 渲染器。

现有方案的典型失败：段落整段贴页、图号错位、数字漂移、溢出后压字号、母版与版式没有真正继承
（页占位符 idx 与版式不符、坐标写死）、起始稿内容被当作模板丢弃、导出 PDF 字体被替换。本题的判定
标准——模板被真实套用、页内内容与论文图表对得上、整册版式与导出可复跑并逐页核对——正是确定性
脚本可客观核验、而生图或大段摘要式方案最不可靠之处。

不处理：论文结论的科研判断、图形美化、写作润色、公式 OCR、扫描件识别、生图式重绘。缺失来源不虚构
图/表/数字，不伪造模板继承，不为源 deck 编造备注。

## 好作品

**线性路径（`SKILL.md`，约 17 KB）**：`init` → `run` → 目视预览 → `check`，需要调整时 `plan.json`/
`edit`。单案例预算 64 请求 / 900 s 内可完成。

```bash
python3 /skills/weekly-skill/scripts/paper2deck.py init  --input /input --out /app/output --work /app/work
python3 /skills/weekly-skill/scripts/paper2deck.py run   --input /input --out /app/output --work /app/work --json
python3 /skills/weekly-skill/scripts/paper2deck.py check --input /input --out /app/output
```

1. **保底结果**（1.8.0）：`init` 在任何工作之前写出合同形状的 `result.json`——`output_contract` 的每个
   字段以 `null` + `null_reasons` 出现，`status=running`；`run` 开始时再写一次并保留历史记录。中途失败
   不会留下缺失的结果文件。
2. **读材料**：识别论文/模板/起始 deck 的角色（含两份未标注 PPTX 的判定）、听众、时长、页数上限；
   PDF 用 `pdftotext`（失败回退 `pypdf`，不 OCR），中英文章节标题与 `Figure N`/`图 N`/`表 N` 图注均识别。
3. **主线与证据**：按论文类型起草问题→方法→结果→局限→结论的页级计划，要点为短语级、默认逐字引用
   论文句子；每页绑定图/表/章节/页码（迁移稿绑定源 deck 页号）；备注写过渡与补充证据，不照读页面。
4. **生成**：复制模板的母版/主题/版式/媒体并在其版式上重建页实例；页占位符继承所选版式的 `type`/`idx`，
   几何按版式→母版解析，图片落在版式正文框内；无模板用内置 16:9 极简母版。文字是 `<a:t>` 文本运行。
5. **图表**：真实位图等比嵌入；SVG 记可重绘；CSV/TSV/JSON 数据源用 matplotlib 真实重绘；无图只写
   「见图 N」引用。不放占位框，不造曲线。
6. **核对**：图/表编号与「数字+单位」在论文中逐字核对（不符为 error，`status` 降 `partial`）；页级金标准；
   模板与格式审计（占位符继承统计、基于真实版式几何的溢出估算、主题字体色板、图表缩放、批量一致性）；
   python-pptx 可用时独立打开 deck 核对页数与占位符归属。
7. **预览**：LibreOffice 真实渲染、Pillow 分镜（明确标注非像素级），或 `run --renderer` /
   `attach-preview` 接入环境的 office 渲染器，并对每张 PNG 做边缘裁切检测。
8. **接口字段**（1.8.0）：运行后由真实产物填充 `editable_source`（pptx 路径/格式/SHA-256/字节/页数）、
   `exported_artifacts`（全部交付文件哈希）、`rendered_preview`、`entity_relation_table`
   （slide→claim→evidence、slide→figure→来源、slide→layout、数字逐字命中，JSON+CSV）、
   `verification_report`（JSON+MD）、`sources`（输入材料哈希）；`uncertainty` 按
   `material_missing` / `cannot_judge` / `run_failed` 分类；`change_records` 记录每一步；无法产生的字段
   保持 `null` 并说明原因。
9. **迭代与对照**：每次 `run`/`edit` 写逐页 diff、追加式 changelog、plan 快照，支持 `rollback`；
   `compare` 从同一输入生成基线并用相同指标对照。

## 好效果

**官方记录**：1.4.1（attempt 172440）66、1.5.1（173157）67、1.7.0（181824）66，均为 `partial`。平台只返回
总分与同一评语，没有分项。1.6/1.7 新增的对照运行、渲染器直连、独立读取没有改变总分，因此 1.8.0 转而
修复一个可核实的缺项：此前 `result.json` 对接口常用字段名没有真实值（只能以 `null` 占位并降为
`partial`），列表形式的 `output_contract` 在读 case 时被丢弃。1.8.0 的官方分数以平台回执为准。

**本地可复算证据**（合成样例，不是官方分数）：

- `scripts/selftest.py` **21/21**（有 Pillow + matplotlib；无 matplotlib 时 20/21）。1.8.0 新增用例：列表型
  合同 8 个字段全部由真实产物满足（pptx SHA-256 与文件一致、23 个导出文件带哈希、34 个实体/42 条关系与
  CSV 一致、验证报告、来源哈希）；`init` 单独运行写出保底结果；不可产生的声明字段保持 `null`、生成
  `material_missing` 记录并降为 `partial`；`check` 复核接口字段。
- 其余 20 项覆盖：完整流程、图号缺失检出、模板复用与几何继承（含母版几何回退、4:3）、起始 deck 迁移、
  中文论文、短语截断、外部预览登记、基线对照与 python-pptx 独立读取、渲染器钩子（替身渲染器与失败回退）、
  合同变体、edit→版本→回退、图片嵌入、格式审计、论文类型分支、页级金标准、质量指标、受众术语、CSV 重绘。
- 本机一份真实 PowerPoint 中文模板（14 页、42 张图）上的本地探测：论文套用与起始 deck 迁移均 `complete`
  （文件不随包提交）。最小示例 `examples/minimal_case` 用六字段接口合同实跑：`init`→`run`→`check` 均通过，
  `status=complete`。

**未声称**：1.8.0 的官方分数、对隐藏案例的表现、相对平台基础 Agent 的增益（`compare` 的基线是代理）；
本机无 office 渲染器，真实 PPTX 渲染只在有 LibreOffice/平台渲染器的环境中发生；溢出审计是宽度启发式，
真实溢出以渲染预览为准。

## 创新边界（相对已有方案）

- **通用 LLM 直接排版**：能把段落搬进默认模板，但母版/版式不真正继承、溢出靠压字号、图号与数字易错位、
  不可复跑。本 Skill 在模板既有版式上重建页实例（`type`/`idx`/几何可查），逐字核对编号与数字，溢出即要求精简。
- **python-pptx 裸脚本或 Pandoc/Marp**：能写文本框或把 Markdown 转成幻灯片，但没有证据映射、备注、模板
  继承审计、版本记录与合同字段。本 Skill 交付 `evidence_map`、`entity_relation_table`、`verification_report`、
  `change_records` 等可逐条复核的产物。
- **商业排版工具（PowerPoint 主题、Canva、Gamma 等）**：交互式、易用，但批量一致性与「源文件 + 模板 +
  导出件 + 逐页偏差」的证据链靠人工。本 Skill 把这些做成脚本输出，并用 python-pptx 独立读回核对。
- **相邻课题**：论文主线提炼与讲稿写作、机制图重绘由相邻课题承担；本 Skill 只负责把内容套进模板并
  保证可核对、可迭代。

## 文件类型与凭证

纯文本包（`.md/.py/.json/.txt/.svg`），无二进制、无账号或凭据；`GITHUB_URL.txt` 指向公开仓库
`winter8161026/ppt-710fbc72-paper2deck`（与提交包同一提交）。
