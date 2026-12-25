# 示例案例（合成，非正式案例）

> 本目录是**人工合成的最小示例**，仅演示 `paper2deck` 的调用方式与输出接口，
> 不是平台正式案例，不冒充正式结果。

## 内容

- `paper.md`：一段合成论文（含 Abstract/Methods/Results 两图一表/Discussion/Conclusion，
  及数字 `0.91 Dice`、`12%`、`0.4 nm`）。
- `case.json`：听众=同行研究者、时长 10 分钟、页数上限 8、`output_contract` 为字段列表
  `case_id, status, editable_source, exported_artifacts, rendered_preview, entity_relation_table,
  verification_report, sources`（1.8.0 起这些接口字段由真实产物填充）。

## 运行

在包根目录：

```bash
python scripts/paper2deck.py init  --input examples/minimal_case --out /tmp/p2d-out --work /tmp/p2d-work
python scripts/paper2deck.py run   --input examples/minimal_case --out /tmp/p2d-out --work /tmp/p2d-work
python scripts/paper2deck.py check --input examples/minimal_case --out /tmp/p2d-out
```

## 预期产物

- `presentation.pptx`：8 页（标题/问题/方法/图1/图2/表1/讨论/结论），每页含讲解备注；
- `result.json`：`status=complete`，`slide_count=8`，`cross_checks` 0 错误，图号 `Figure 1/2`、`Table 1`
  交叉核对通过；`editable_source`（pptx 哈希）、`exported_artifacts`（带哈希的交付文件清单）、
  `rendered_preview`（Pillow 分镜，`real_render=false`）、`entity_relation_table`（JSON/CSV，34 个实体、
  42 条关系）、`verification_report`、`sources`（case 与论文的哈希）、`uncertainty`（分类对象）、
  `change_records`；
- `entity_relation_table.json/.csv`、`verification_report.json/.md`、`evidence.json`、`plan.json`、`report.md`。
