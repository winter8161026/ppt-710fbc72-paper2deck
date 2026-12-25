# paper2deck — 学术 PPT 模板与格式适配 Skill

面向 Playground 题目 `ppt-710fbc72`（学术 PPT 模板与格式适配）的可复用 Skill。它把一篇论文
（英文或中文）转成**主线成立、页序可讲、证据可回溯、可编辑、可打开放映**的学术演示，或把
已有的起始 deck **逐页原样迁移**到指定模板上，并真正套进模板的母版/版式/占位符/主题字体配色，
支持多轮编辑、图表插入、版本回退与格式审计：

1. **主线抽取（按论文类型自适应）**：实验型走方法→结果→局限→结论，理论型走设定→主要结果→推论，
   综述型按主题维度组织；受输入页数上限约束；要点为短语级（子句边界截短，不拆数字）；
2. **证据映射**：每页回溯到论文的图/表/章节/页码（迁移稿回溯到源 deck 页号）；
3. **模板套用**：页占位符继承所选版式的 `type`/`idx`，几何按版式→母版解析，图片落在版式正文框内；
   中英文版式名均可识别；无模板则内置 16:9 极简母版；
4. **起始 deck 迁移**：标题/要点/备注/图片逐页迁移、不丢页不改字，源页无备注只告警不编造；
5. **图表插入**：位图等比嵌入（contain）、矢量/数据记「可重绘」、无图仅引用（不伪造图）；
6. **讲解备注**：与页面内容分离（过渡/强调/补充证据），不照读页面；
7. **内容编辑**：作用域补丁（只改指定页）、确定性压缩、追加要点；
8. **交叉核对**：图/表编号（`Figure N` / `图 N`）、数字+单位是否与论文一致；
9. **版本与回退**：每次运行写逐页 diff、追加式 changelog、快照，支持 `rollback`；
   版本记录同时镜像到 `output/`（`changelog.jsonl`、`run_log.jsonl`、`diff.json`、`versions/`）；
10. **模板与格式审计**：占位符继承统计、基于真实版式几何的溢出估算、主题字体/色板、图表缩放、批量一致性；
11. **预览**：LibreOffice 实际渲染、Pillow 分镜，或 `run --renderer` / `attach-preview` 接入环境自带的 office 渲染器；
12. **独立读取与对照运行**：python-pptx 可用时独立打开 deck 核对占位符归属；`compare` 用同输入基线与同指标给出增益证据；
13. **保底结果与接口字段**（1.8.0）：`init` 在任何工作前写出合同形状的 `result.json`；运行后由真实产物填充
    `editable_source`、`exported_artifacts`、`rendered_preview`、`entity_relation_table`、`verification_report`、`sources`，
    `uncertainty` 按 `material_missing` / `cannot_judge` / `run_failed` 分类，`change_records` 记录每一步。

## 入口

- `SKILL.md`：Agent 主入口（合法 `name`/`description` YAML frontmatter）。
- `SUBMISSION.md`：提交说明（好任务 / 好作品 / 好效果三段）。
- `scripts/paper2deck.py`：确定性执行入口（`init/inspect/plan/run/edit/versions/check/compare/attach-preview/version`）。
- `references/`：输入输出契约、主线/证据/模板/编辑/图表/版本/格式规则、验证与限制、故障排查。
- `examples/`：合成最小示例（明确标注非正式案例）。

## 快速开始

```bash
python scripts/paper2deck.py init --input /input --out /app/output --work /app/work   # 保底 result.json
python scripts/paper2deck.py run --input /input --out /app/output --work /app/work     # 论文/起始 deck -> PPTX + 证据 + 预览 + result.json
python scripts/paper2deck.py check --input /input --out /app/output                   # 独立复核
```

局部编辑（只改指定页）与版本回退：

```bash
python scripts/paper2deck.py edit --input /input --out /app/output --work /app/work \
    --edit-file /app/work/edit.json --reason "按评审意见压缩结果页"
python scripts/paper2deck.py versions --work /app/work
python scripts/paper2deck.py versions --work /app/work --rollback 1 --out /app/work/rollback.json
```

登记环境提供的 office 渲染器输出为真实预览（命令行渲染器可让 `run` 直接调用）：

```bash
python scripts/paper2deck.py run --input /input --out /app/output --work /app/work \
    --renderer "office-renderer --to pdf --png --out {outdir} {pptx}"
python scripts/paper2deck.py attach-preview --out /app/output --pdf /app/work/rendered.pdf \
    --png-dir /app/work/rendered_pages --source office-renderer
```

同输入基线对照（先 `run`）：

```bash
python scripts/paper2deck.py compare --input /input --out /app/output
```

本地自测（合成样例，共 21 项；核心生成纯标准库，完整 21/21 需要 Pillow 与 matplotlib；python-pptx 可用时额外覆盖独立读取）：

```bash
python scripts/selftest.py
```

## 设计要点

- **核心纯标准库**：自建 OOXML + `zipfile` 生成可编辑 PPTX（真实 `<a:t>` 文本，不烘焙成图），
  核心生成/核对无第三方依赖，平台环境可运行；预览用 Pillow 或 LibreOffice。
- **真实模板继承**：模板模式复制母版/版式/主题/媒体并在其版式上重建页实例；页占位符的
  `type`/`idx` 来自所选版式，坐标由版式/母版继承，继承关系在 `format_audit` 中可查。
- **逐字引用优先**：默认草稿引用论文原句并在子句边界截短，保证数字/结论不漂移；Agent 可改写为
  短语，但不改事实。
- **图表诚实**：真实位图按原生 `raster_embed` 等比 contain；有 CSV/TSV/JSON 数据源且 matplotlib
  可用时真实重绘 PNG 并嵌入；SVG 记为可重绘（不内嵌）；无图仅引用。数据不可解析时如实失败；
  `figure_handling` 始终给出三类清单；绝不放占位图或臆造曲线。
- **格式审计**：确定性溢出启发式 + 主题字体色板 + 图表缩放 + 批量一致性，逐页可复核。
- **诚实降级**：PDF 加密/扫描件、无模板、公式为图片、页数超限等情况如实说明，不硬猜。

## 限制

- 不做论文精读结论的生成、科研绘图美化、学术写作润色、公式 OCR。
- 手写 OOXML 通过 zip/XML 结构自检（并用 python-pptx 实读），但建议交付前用 PowerPoint 实机打开确认。
- 无 office 时预览为 Pillow 分镜（非像素级 PPTX 渲染），权威产物仍是 `presentation.pptx`。
- 溢出审计为宽度启发式估算，非像素级渲染；真实溢出以预览渲染为准。
- 本地自测 21/21 为合成样例（无 matplotlib 的环境 20/21，数据重绘项失败），**不是**平台隐藏案例，
  也不是官方评分。另在本机一份真实 PowerPoint 中文模板上做过本地探测（论文套用与起始 deck 迁移均
  `complete`），该文件不随包提交。`compare` 的基线是确定性代理，不是平台基础 Agent。
- 官方记录：1.4.1 = 66、1.5.1 = 67、1.7.0 = 66（attempt 172440 / 173157 / 181824）。1.8.0 的改动
  （保底结果、接口字段、实体关系表、验证报告）针对的是可核实的缺项，官方分数以平台返回为准。

## 许可

见 `LICENSE`。
