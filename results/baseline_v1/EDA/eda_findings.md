# Step A EDA 结论

数据：`results/austin_current_competing/`，结论只基于 train（n=7398），validation（n=5755）仅用于对比。CIF 均为 Aalen-Johansen 估计，数值见 `eda_a*.csv`，图见 `figures/eda_*.png`。

1. **入所类型是最强的结局分层变量。** 90 天 CIF（adopt / other_exit）：Returns 0.791 / 0.085，Owner Surrender 0.681 / 0.226，Stray 0.592 / 0.344，Community Animal - Program 0.538 / 0.416，ACO - Impound 0.332 / 0.557，Ambulance 0.263 / 0.662。Stray 的 other_exit 并不高，高的是 ACO - Impound 和 Ambulance。
2. **`sex_at_intake = Unknown`（637 条，8.6%）几乎全是 other_exit。** CIF_adopt(90)=0.015，CIF_other(90)=0.974；年龄缺失组也类似（adopt 0.093 / other 0.852）。这两个“未知”大概率是新生儿、濒危或快速处置动物的代理变量，信号很强，建模时要保留缺失/未知类别。
3. **年龄与物种明显影响领养速度。** <6 个月 CIF_adopt(90)=0.635，7 岁以上 0.290；猫 0.559，狗 0.465。年龄越大 other_exit 越高（7 岁以上 0.638）。
4. **入所状况有信息，但 83% 缺失。** Neonate 的 CIF_adopt(90) 只有 0.107（other_exit 0.821），Injured 0.353，Sick 0.347，Normal 0.540；缺失组（0.538）与整体（0.525）接近，所以主要信号来自少量已记录的非 Normal 状态。
5. **领养天数分布（仅供参考，已被截断）：** 已领养样本的中位数 25 天，p90 70 天，p99 145 天，最大 221 天。CIF_adopt 在 30/60/90 天分别为 0.302 / 0.460 / 0.525，60 天后曲线明显变平。
6. **存在时间漂移，会影响 validation 的解读。** train 内各季度 CIF_adopt(30) 为 Q2 0.262、Q3 0.336、Q4 0.305（Q2 与 Q3 置信区间不重叠）。validation 相对 train：30 天 0.315 vs 0.302（区间重叠），60 天 0.396 vs 0.460，90 天 0.435 vs 0.525（均不重叠，低 9 个百分点，主要在第 40 天之后拉开）。评估 validation 时，60/90 天的领养 CIF 校准偏差部分来自总体分布变化，不应全部归咎于模型。Q4 的最大随访只有 91.6 天，其 t=90 的估计只依赖少数 10 月入所的记录。

## 特征质量与漂移风险

- 类别合并（`min_frequency=20`）：breed 156 个取值中 128 个被合并，占 train 行数 9.0%（validation 10.4%，另有 0.6% 是 train 未见过的取值）；color 93 个中 64 个被合并，占 4.3%（validation 5.3%）；intake_type 占 0.4%；其余特征不超过 0.2%。
- `intake_condition` 的 `__MISSING__` 月度占比在 0.80–0.90 之间，没有突变，但有缓慢下降：2025-05 至 2025-11 平均约 0.87，2025-12 至 2026-06 平均约 0.82。
- 缺失并非随机：Stray / Community Animal - Program / Owner Surrender 约 0.90，ACO - Impound 约 0.71，Ambulance 约 0.57。2026 年 ACO - Impound 占比上升（2026-02 达 0.35）解释了部分下降，但录入习惯是否变化仍需向数据方确认。把它当作“弱漂移风险”写进文档；它的缺失本身和入所类型相关，模型可能借它学到入所类型信息。
