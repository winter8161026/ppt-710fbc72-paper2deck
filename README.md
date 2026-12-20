# paper2deck — 学术 PPT 模板与格式适配 Skill

面向 Playground 题目 `ppt-710fbc72`（学术 PPT 模板与格式适配）的可复用 Skill。它把一篇论文
转成**主线成立、页序可讲、证据可回溯、可编辑、可打开放映**的学术演示，并真正套进指定模板的
母版/版式/占位符/主题字体配色，支持多轮编辑、图表插入、版本回退与格式审计：

1. **主线抽取（按论文类型自适应）**：实验型走方法→结果→局限→结论，理论型走设定→主要结果→推论，
   综述型按主题维度组织；受输入页数上限约束；
2. **证据映射**：每页回溯到论文的图/表/章节/页码；
3. **模板套用**：有模板/起始 deck 则复用其母版/版式/页脚/主题，无模板则内置 16:9 极简母版；
4. **图表插入**：位图等比嵌入（contain）、矢量/数据记「可重绘」、无图仅引用（不伪造图）；
5. **讲解备注**：与页面内容分离（过渡/强调/补充证据），不照读页面；
6. **内容编辑**：作用域补丁（只改指定页）、确定性压缩、追加要点；
7. **交叉核对**：图/表编号、数字+单位是否与论文一致；
8. **版本与回退**：每次运行写逐页 diff、追加式 changelog、快照，支持 `rollback`；
   版本记录同时镜像到 `output/`（`changelog.jsonl`、`run_log.jsonl`、`diff.json`、`versions/`）；
9. **模板与格式审计**：溢出启发式估算、主题字体/色板、图表缩放、批量一致性。

## 入口

- `SKILL.md`：Agent 主入口（合法 `name`/`description` YAML frontmatter）。
- `SUBMISSION.md`：提交说明（好任务 / 好作品 / 好效果三段）。
- `scripts/paper2deck.py`：确定性执行入口（`inspect/plan/run/edit/versions/check/version`）。
- `references/`：输入输出契约、主线/证据/模板/编辑/图表/版本/格式规则、验证与限制、故障排查。
- `examples/`：合成最小示例（明确标注非正式案例）。

## 快速开始

```bash
python scripts/paper2deck.py inspect --input /input --out /app/work/inspection.json
python scripts/paper2deck.py run --input /input --out /app/output --work /app/work
```

局部编辑（只改指定页）与版本回退：

```bash
python scripts/paper2deck.py edit --input /input --out /app/output --work /app/work \
    --edit-file /app/work/edit.json --reason "按评审意见压缩结果页"
python scripts/paper2deck.py versions --work /app/work
python scripts/paper2deck.py versions --work /app/work --rollback 1 --out /app/work/rollback.json
```

本地自测（合成样例，共 13 项；核心生成纯标准库，完整 13/13 需要 Pillow 与 matplotlib）：

```bash
python scripts/selftest.py
```

## 设计要点

- **核心纯标准库**：自建 OOXML + `zipfile` 生成可编辑 PPTX（真实 `<a:t>` 文本，不烘焙成图），
  核心生成/核对无第三方依赖，平台环境可运行；预览用 Pillow 或 LibreOffice。
- **真实模板继承**：模板模式复制母版/版式/主题/媒体并在其版式上重建页实例，继承关系可查。
- **逐字引用优先**：默认草稿引用论文原句，保证数字/结论不漂移；Agent 可改写为短语，
  但不改事实。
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
- 本地自测 13/13 为合成样例（无 matplotlib 的环境仅 12/13，数据重绘项失败），**不是**平台隐藏案例，
  也不是官方评分。

## 许可

见 `LICENSE`。
