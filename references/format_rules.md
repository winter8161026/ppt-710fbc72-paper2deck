# 模板与格式适配规则（format）

本模块做**确定性、可解释**的模板/格式审计，不依赖真实渲染器。审计结果写入
`result.json.format_audit`，逐页偏差记录支撑他人独立复核。

## 模板套用

- 有模板（`.pptx`）时：复制其 `slideMasters` / `slideLayouts` / `theme` / `media`，
  在既有版式上**重建**全部页实例；`template_existing_slides_rebuilt` 记录被重建的
  模板页数。继承关系真实发生（slide → layout → master → theme），不是「贴内容到默认模板」。
- 按版式名选「Title」/「Title and Content」，非常规名按占位符 `type`（`ctrTitle`/`title`/`body`）回退；
  `plan` 页的 `layout` 可指定版式名。
- `case.json` 的模板字段别名含 `template`/`template_path`/`deck_template`/`theme`/
  `source_deck`/`starting_deck`/`input_deck`/`existing_deck`/`base_deck`/`initial_deck`/`deck_path`
  ——起始 deck（需适配的既有 deck）与空白模板统一按「复用其母版/版式」处理。

## 版式约束 / 溢出估算

- 用「CJK 全角 ≈ 1.0em、Latin/数字 ≈ 0.55em、空格 ≈ 0.3em」的宽度启发式，按字体磅值
  估算每页标题/正文所需行数，与占位符盒容量比较，标 `title_overflow_risk` /
  `body_overflow_risk`。
- 这是**估算**，不是像素级渲染；结果明确标注 `method`。真实溢出以 `preview` 渲染为准。
- 溢出风险页应精简要点（`edit`），**不靠压缩字号硬塞**（可读性优先级高于塞满内容）。

## 字体颜色

- 读 `ppt/theme/theme1.xml` 的 `fontScheme`（`majorFont`/`minorFont` 的 latin/ea/cs）
  与 `clrScheme`（dk1/lt1/dk2/lt2/accent1..6/hlink/folHlink）；`sysClr` 读 `lastClr`
  （默认模板的 dk1/lt1 正是 sysClr）。
- 若 East Asian（`ea`）typeface 为空，标注 CJK 依赖渲染器回退的风险。
- 模板复用模式不写死 run 字号/颜色，文本继承主题；从零模式用内置 `Arial` 主题。

## 图表适配

- 位图（PNG/JPEG/GIF）：读头得到真实宽高比，`contain` 等比放入右侧容器（不拉伸、不裁切），
  `mode: contain`、`aspect_ratio` 记入 `embedded_figures`。
- SVG/数据表：`redrawable`，不内嵌、不画占位。
- 无图像：`cited_only`，仅文字引用。
- 禁止拉伸变形、禁止裁剪坐标轴/图例、禁止把矢量降成低清位图。

## 批量一致性

- 整册统一：内容页用同一组版式（`layouts_used` ≤2）、每页备注齐全、标题位置由母版/
  版式继承。模板模式下，若所选 layout 含 `ftr`/`sldNum` 占位符，脚本会把它们的空壳
  复制到每个新 slide（保留 ph type/idx，页脚文字/页码由版式与字段继承），**不复制
  `dt` 日期占位符**（避免旧日期）；母版/版式上的静态页脚形状自动继承。from-scratch
  不合成页脚。
- 校验文件完整性：zip 完整、`[Content_Types].xml` 齐全、XML/rels 良构、关系目标存在、
  slide/notes 部件数与 plan 一致、导出预览存在且非空（见 `checks`）。

## 导出渲染（横切）

- 优先 `soffice`/`libreoffice` 把实际 PPTX 转 PDF（可再 `pdftoppm` 转 PNG）；无 office 时
  Pillow 分镜预览并如实标 `pillow_plan_storyboard`。
- 导出件的字体替换、图片丢失、备注错位等风险写入 `uncertainty`，不假装渲染一致。
