# NOTICE

- 本包是 Playground 题目 `ppt-710fbc72`（学术 PPT 模板与格式适配）的参赛 Skill，仅含文本类文件，
  不写入任何账号、密码、令牌或 API Key。
- `scripts/selftest.py` 中的 20/20（无 matplotlib 时 19/20）等数字均为**本地合成测试**结果，不是
  平台隐藏案例的官方评分；官方分数以 Playground 提交后的评分回执为准。本地另在一份真实
  PowerPoint 中文模板/演示稿上做过套用与迁移探测，该文件不随包提交，探测结果同样不代表隐藏案例表现。
- `compare` 生成的基线（段落分页 deck、python-pptx 默认版式填充 deck）是确定性代理，不是平台基础
  Agent 的实际输出；对照数字只说明同一输入下方法带来的可测量差异，不是官方对照结果，也不评价排版美观。
- `--renderer` / `attach-preview` 的集成路径用替身渲染器测试过，但本机没有平台 office 渲染器，
  未对接真实渲染器；python-pptx 独立读取在 python-pptx 可用时才执行。
- 起始 deck 迁移只搬内容：标题/要点/备注/图片逐页迁移，源 deck 的版式/母版/主题、组合形状排版、
  SmartArt 与艺术字不随内容迁移，表格转为文字行；源页没有演讲备注时只告警，不代写。
- `examples/` 下所有材料为人工合成示例，仅演示接口，不冒充正式案例。
- PPTX 以标准 OOXML 生成，并通过 zip/XML 良构 + 关系完整性 + `[Content_Types]` 完整性 +
  `slide→layout→master→theme` 链 + 媒体引用等**深度结构自检**；但未在本环境用 Microsoft
  PowerPoint 实机打开验证，交付前建议用目标软件打开一次确认放映。PPTX→PDF 导出优先用外部
  LibreOffice，无 office 时用 Pillow 分镜预览（非像素级 PPTX 渲染，权威产物仍是
  `presentation.pptx`）。
- `format_audit` 的溢出检查是「CJK≈1.0em、大写/数字≈0.62em、小写≈0.5em + 词边界贪心换行 +
  项目符号缩进」的**确定性启发式估算**，不是像素级渲染；真实溢出/字体替换/图片裁剪以
  `preview` 渲染为准。
- 图表处理分三类：真实位图（PNG/JPEG/GIF）按原样 `raster_embed`；有 SVG 矢量源记为
  `redraw`（不内嵌）；有 CSV/TSV/JSON 数据源时用 matplotlib **真实重绘 PNG 并嵌入**
  （数据不可解析则如实失败、退回引用）；无图像/无数据的图表仅文字引用，不放占位图、不臆造曲线。
- 重绘依赖 matplotlib（平台 `scientific-python` 提供）；无 matplotlib 时数据源图退回引用，
  不影响 PPTX 本身有效性。
- `golden.json` 是**由 plan + 论文证据确定性推导**的页级金标准（叙事角色/必含要素/来源锚点），
  用于自检与复核；它不是平台隐藏的官方金标准，仅提供「每页该有什么、来自哪里、如何复核」的可
  核验参照。
- `quality` 指标由 plan + 真实文件审计计算，供 base-vs-skill 公平对照；本包未内置基础 Agent
  的对照运行结果。
- 版本记录与逐页 diff 同时写 `/app/work` 与 `/app/output`；回退后普通 `run` 复用
  `work/plan.json`。
- 论文数字、单位、方法名、结论以输入论文原文为准；脚本不补造，缺失则如实说明。
- 本包不包含平台隐藏测试案例、白板或预生成答案；Skill 在平台运行时按案例输入现场生成结果。
