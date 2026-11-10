**Austin LOS 正式模型（MS3）交接**

| | 目标①：剩余 LOS | 目标②：30 天内被领养的概率 |
|---|---|---|
| W&B artifact | `furcast215/furcast215/austin_los-cox_cs:production`（v9） | `furcast215/furcast215/austin_los-lgbm:production`（v3） |
| GCS 目录 | `gs://ac215-furcast/models/austin_los/cox_cs/jdimt3hz/` | `gs://ac215-furcast/models/austin_los/lgbm/dgc7360k/` |
| 训练数据 | current_competing/v1 | combined_competing/v1（legacy ≥ 2020） |
| preprocessor 输出维度 | 86 | 90 |
| 模型输入维度 | 86 | **92** = 90 + `landmark_day` + `age_at_landmark_days` |

每个目录里都有 5 个文件：model.joblib、preprocessor.joblib、schema.json、metrics.json、config.yaml。

⚠️ 必须注意的几点：
1. **两个模型各用各自目录里的 preprocessor.joblib**，不能共用，也不能混用（维度和列顺序都不一样）。可以用 schema.json 里的 preprocessor SHA256 核对。
2. **cox 的 preprocessor 是旧格式的 pickle**，必须用 `los_cox.artifacts.load_artifact` 加载，直接 `joblib.load` 会失败。
3. **API 容器里必须安装 `los_cox` 这个包**（model-deploy 的依赖里要包含训练包），否则 model.joblib 也加载不了。
4. **lgbm 需要在 preprocessor 输出之后再加两列**：`landmark_day` = 动物已经在收容所待的天数 d，`age_at_landmark_days` = 入所时的年龄 + d。具体的列顺序见它的 schema.json。请求里要带上 d，或者带上入所日期，由 API 计算。
5. 建议 API 返回结果时，注明每个字段来自哪个模型：
   `{"expected_remaining_los_days": ..., "los_model": "cox_cs/jdimt3hz", "p_adopt_30d": ..., "adopt_model": "lgbm/dgc7360k"}`

加载方式建议按 W&B 的 `production` 别名下载，这样以后换模型不用改代码。也可以直接用上面的 GCS 路径。
