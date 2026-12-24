# Minitab 19 对标：固定输入

下列两个 JSON 均逐字节复制自 MiniJMP 提交 `b498d3d742cb8525b667fe09ce7314aa39c2c67f` 的 `Out/statistics_minitab19_parity/` 同名相对路径。它们是已存档研究的输入，不是本轮重新运行 Minitab 的输出。这里保留副本，使解压后的源码测试不需要研究归档或 Git。

| 输入 | 活动测试用途 | SHA-256 |
|---|---|---|
| `phase4/case_inputs.json` | 合并方差 t 检验、Poisson 回归、OLS 与 ANOVA 的留一预测 | `928646dbc76f56ae32f099a2dcc6e1dedc776a70248198eba917aaf5968e2468` |
| `phase5/case_inputs.json` | 两组缺失位置不同的 Welch t 检验、单侧置信界 | `b80a7335b90dbce79018442ac5752592672b2cebbeeafbde08698c461f1207d1` |
