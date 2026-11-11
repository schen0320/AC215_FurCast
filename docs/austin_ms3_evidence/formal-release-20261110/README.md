# combined_competing/v1 正式交付证据

入口：[正式交接文档](../../austin_combined_competing_v1.md)。`delivery.json`汇总实际结果；`manifest.json`是GCS原件的逐字节副本。代码和数据指针版本为`4214ba9d380d2a93751609ca879fac4edd0bd6a9`，真实training loader版本为`f445d9e3e8ab9356ff45be1c193dc0b57a28bef3`。

本轮55项针对性单元测试与真实数据回验分别记录。真实loader读取了所有split用于完整性验证；没有模型训练、预测或性能评分。直接GCS读取另执行了原始materializer和默认train/validation loader。DVC初始空缓存恢复与GCS独立下载都经过完整文件哈希比对。

日志和JSON中的本机目录用`$REPO`、`$TASK`、`$MS2_REPO`、`$USER_HOME`等代替，公开日志的行末空格已规整；`evidence-sources.json`保存原始本地文件和脱敏文件的不同SHA。`SHA256SUMS.txt`校验本目录实际提交文件。原始数据行、动物姓名/地址、模型与凭据没有进入Git。

失败记录保留：DVC前两次大文件传输失败后第三次续传通过；独立GCS回验第一次在下载前的过严本地Git前置检查停止，修正后完整回验通过。SDK gsutil的匿名401通过现有ADC Storage SDK发布路径解决，没有重新登录或改变bucket访问权限。
