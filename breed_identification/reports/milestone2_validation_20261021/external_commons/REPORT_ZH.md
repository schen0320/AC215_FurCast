# Oxford B3 外部照片实测报告

本次使用真实模型逐张重新推理，模型 SHA-256：`bf48b4d645343c2e844a01ea24b1c087b8a2bdc5666a23f2c958b8809f4d2008`。
模型只接收图片像素，不读取文件名或正确品种；正确标签仅用于预测后计分。

- 已保存照片：95 张；计分：86 张；覆盖：37 类。
- 排除：4 张不在模型类别中、4 张与 Oxford 疑似重复、1 张外部集合内部重复。
- 纠正旧统计：ID 29 与 ID 28 字节相同；原来 87 张的统计已作废，保留在 history 中。
- Top-1：76/86 = 88.37%。
- Top-3：84/86 = 97.67%。
- Macro F1：87.55%。

## 必须说明的限制

这是每类仅 1–3 张的人工便利抽样，不是随机收容所测试集。标签来自 Commons 标题/描述/分类，未核验血统。
与 Oxford 的 pHash 排查只能发现近似重复，不能证明与 ImageNet 预训练数据独立。
本轮未改变模型权重或按这些照片调参；修正了重复计数及手机照片 EXIF 方向处理。
如果以后用这些结果调整模型，就不能再把这个集合称为未看过的盲测。
37 类之外/混血/非宠物也可能得到高分；输出只能作为工作人员确认的候选建议。

## Top-1 错误案例（全部保留）

| ID | 来源标签 | 模型第一名 | 分数 | Top-3 包含来源标签 |
|---|---|---|---:|---|
| 26 | British_Shorthair | Maine_Coon | 50.7% | 是 |
| 27 | British_Shorthair | Bombay | 84.3% | 是 |
| 30 | american_pit_bull_terrier | staffordshire_bull_terrier | 47.8% | 是 |
| 47 | Birman | Maine_Coon | 80.7% | 否 |
| 48 | Birman | Ragdoll | 62.1% | 是 |
| 61 | english_cocker_spaniel | english_setter | 73.9% | 是 |
| 62 | english_cocker_spaniel | english_setter | 51.8% | 是 |
| 81 | Persian | Ragdoll | 53.0% | 是 |
| 87 | Ragdoll | Birman | 69.5% | 是 |
| 93 | wheaten_terrier | english_setter | 84.5% | 否 |

所有 95 张的逐图预测见 `predictions.csv` / `predictions.json`；对应照片、来源、作者、许可及排除理由见数据目录的 manifest 和 ATTRIBUTION。
