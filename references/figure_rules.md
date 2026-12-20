# 图表插入规则（figures）

把论文图表还原到页面时，核心不是「把图放上去」，而是**诚实区分来源**：哪些能原样嵌入、
哪些能重绘、哪些只能文字引用。绝不放占位图，绝不凭空生成曲线。

## 发现与匹配

脚本遍历输入目录，把真实图像文件（`.png/.jpg/.jpeg/.gif/.svg`）与论文图/表编号匹配。

- 图候选：`figure1.png`、`fig1.png`、`figure_1.png`、`figure-1.svg`、`Fig.1.png`、`f1.png` 等；
- 表候选：`table1.png`、`tab1.png`、`table_1.png`、`tbl1.png` 等；
- **按类型匹配**（1.3.0）：Figure 不会误拿 `table1.png`，Table 不会误拿 `figure1.png`；
  裸数字文件（`1.png`）只在 `figures/`（图）或 `tables/`（表）目录内使用。
- 匹配失败则按 `cited_only`。`figure_handling` **始终输出**（即使一个图都没匹配）：
  `{embedded: [], redrawable: [], cited_only: [论文里有但没图的 Figure/Table]}`。

## 三类处理

| classify | 条件 | 动作 |
|---|---|---|
| `raster_embed` | PNG/JPEG/GIF 真实位图 | 原样嵌入页面右侧（`ppt/media/`、`<p:pic>`、图片 rel、内容类型）；按真实宽高比（读 PNG/JPEG/GIF 头，JPEG 读到 256KB）等比 contain 到右侧区域，`noChangeAspect=1`，文字区收窄；小图会等比放大以适合页面；不裁切、不重绘 |
| `redraw` | 提供 SVG 等可编辑矢量或数据表 | 仅**记录为可重绘**，列入 `figure_handling.redrawable`；当前**不自动重绘、不嵌入、不画占位** |
| `cited_only` | 论文提到但无图像/数据 | 页面只写「见图 N」文字引用，不补图 |

> **重要边界**：当前版本没有自动 SVG/CSV 重绘脚本。`redrawable` 是“可重绘”的诚实分类，
> 不是已生成重绘图。若案例要求真正重绘，Agent 应基于真实数据用外部图表脚本生成图表
> 文件（或作为新 `figureN.png` 输入），再重跑、核对；不能把 `redrawable` 说成已重绘。

## 规则

1. **无真实图像就不放图**。禁止占位框、禁止 AI 臆造曲线/示意图冒充论文结果。
2. 图注、编号、单位、引用与论文一致；嵌入不改编号、不改图注。
3. `result.json.figure_handling` 输出 `{embedded, redrawable, cited_only}` 三类清单，
   `result.json.figures` 给出 `{label: {path, classify}}` 供复核。
4. 图表引用必须过交叉核对：页面引用的 `Figure N`/`Table N` 必须存在于论文索引。
5. 独立 `check` 会核对声明 `raster_embed` 的页是否真有 `<p:pic>`、图片 rel 与
   `ppt/media`；缺失报 `figure_not_embedded` / `figure_image_rel_missing` /
   `figure_media_missing`。
6. SVG 不做 PPTX 内嵌（兼容性/回退复杂）；只记为 `redrawable`，不混入嵌入路径。
   需要矢量/数据图时，走独立重绘并由 Agent 核对，不伪造。
