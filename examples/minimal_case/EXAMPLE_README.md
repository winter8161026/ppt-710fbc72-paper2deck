# 示例案例（合成，非正式案例）

> 本目录是**人工合成的最小示例**，仅演示 `paper2deck` 的调用方式与输出接口，
> 不是平台正式案例，不冒充正式结果。

## 内容

- `paper.md`：一段合成论文（含 Abstract/Methods/Results 两图一表/Discussion/Conclusion，
  及数字 `0.91 Dice`、`12%`、`0.4 nm`）。
- `case.json`：听众=同行研究者、时长 10 分钟、页数上限 8、`output_contract` 五字段。

## 运行

在包根目录：

```bash
python scripts/paper2deck.py run --input examples/minimal_case --out /tmp/p2d-out --work /tmp/p2d-work
```

## 预期产物

- `presentation.pptx`：8 页（标题/问题/方法/图1/图2/表1/讨论/结论），每页含讲解备注；
- `result.json`：`status=complete`，`slide_count=8`，`cross_checks` 0 错误，
  图号 `Figure 1/2`、`Table 1` 交叉核对通过；
- `evidence.json`、`plan.json`、`report.md`。
