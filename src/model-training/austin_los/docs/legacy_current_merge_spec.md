# Austin LOS：legacy + current 数据合并与切分规范

## 目标
把 legacy 数据（2013-10 ~ 2025-05-05，旧系统，ID 是 A 开头）合并进现有的 current 数据（2025-05-05 之后，ShelterBuddy，纯数字 ID），
生成一个新的数据集 combined_competing/v1，供训练使用。
**val 和 test 必须和现在完全一致**，只有 train 变多。这样 v1 和 combined 的结果才能直接比较。

## 一、切分规则（最重要）
1. **不修改 furcast_data.py 里的 CURRENT_CUTOFFS**：
   train < 2026-01-01 ≤ val < 2026-07-01 ≤ test ≤ 快照时间
   legacy 数据全部早于 2025-05-05，所以会自然全部进 train；val 和 test 里不会有任何 legacy 记录。
2. 继续使用现有的 competing_split(raw, CURRENT_CUTOFFS)，不要另写切分逻辑，也不要按比例切分。
3. 每个集合各自的结局截止规则不变（train 的结局只看到 2026-01-01，之后的记为删失）。
4. val 和 test 名单已经冻结在 git 里：src/model-training/austin_los/splits/val_ids_v1.csv 和 test_ids_v1.csv。
   合并后生成的 val 和 test 的 episode_id 必须和这两份名单**完全一致**（见第五部分的断言）。

## 二、legacy 数据的处理
1. **intake 和 outcome 的配对**：legacy 的 intake 表和 outcome 表是分开的，同一只动物可能多次入所。
   每条 intake 要配对到**同一个 animal_id、时间晚于这条 intake 的最近一条 outcome**，
   并且这条 outcome 要早于这只动物的下一次 intake。配对不上的 intake 记为删失。
   生成 episode_id 的规则要和 current 数据保持一致。
2. **ID 加来源前缀**：legacy 的记录用 legacy_A786884，current 的记录用 sb_123456。两套 ID 之间没有对应关系，不要尝试 join。
3. **schema 统一**：列名、数据类型、类别取值（animal_type、sex、intake_type、intake_condition、breed、color 等）
   映射到 current 的定义。映射表写成代码或 yaml，commit 进 repo。
   结局原因的映射必须和 current 一致：Adoption → adopt，其他离开方式 → other，按 current 现有的定义。
   映射不上的类别值，归为 Other/Unknown，并把数量打印出来。
4. **系统切换那一天（2025-05-05）**：
   - legacy 里到 2025-05-05 还没有 outcome 的 episode：在 2025-05-05 当天删失
   - current 里属于迁移批次的记录（intake 时间集中在 2025-05-05 前后，或者有迁移标记）：先统计数量和日期分布告诉我，
     再一起决定是排除还是保留。这批记录的入所日期很可能是迁移日，而不是真实的入所日，会让 LOS 偏短
5. 已知局限（写进 README）：新旧系统的 ID 无法对应，所以"跨系统的同一只动物"无法识别，
   "跨时间段的动物整体排除"这条规则只在每个系统内部生效。

## 三、特征和 preprocessor
- preprocessor **只在合并后的 train 上 fit**，再用它去 transform val 和 test。不能用 val 或 test 来 fit
- 输出的特征列和格式要和 current_competing/v1 完全一致（现在是 86 维），不然训练代码和 API 都要跟着改。
  如果因为新的类别值导致维度变化，先告诉我

## 四、输出和发布
1. 用现有的 export_competing_arrays.py 导出，文件名和格式要和 current_competing/v1 的 11 个文件完全一致（包括 npz）
2. 用 DVC 管理合并后的数据：dvc add，然后 commit .dvc 文件，再 dvc push
3. 用 src/model-training/austin_los/scripts/publish_processed.sh 发布到：
   gs://ac215-furcast/processed/austin_los/combined_competing/v1/
   （目标目录已经存在会报错退出，不会覆盖；manifest.json 会自动写入 split_ids 的 md5）

## 五、必须通过的检查（写成断言，放进合并脚本或者测试）
- [ ] val 的 episode_id 集合 == splits/val_ids_v1.csv；test 的 episode_id 集合 == splits/test_ids_v1.csv
- [ ] train、val、test 两两之间，episode_id 和 animal_id 都没有交集
- [ ] val 和 test 里没有任何 legacy_ 开头的 ID
- [ ] train 里 legacy 和 current 记录的数量，以及每类结局（adopt / other / 删失）的数量，打印出来
- [ ] 特征维度 == 86（或者事先说明为什么变了）
- [ ] 没有 intake 时间晚于 outcome 时间的记录，没有负的 LOS

## 六、做完后发给我
- GCS 路径 + manifest.json
- 第五部分的检查结果，以及 train 里 legacy 和 current 的记录数
- 迁移批次的统计，以及最后是怎么处理的
- 类别映射表里映射不上的数量
我拿到之后，用 --data-uri 指向新路径，三个模型各重新跑一次 Vertex job，和 v1 的结果对比。
