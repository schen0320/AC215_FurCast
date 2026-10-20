# Containerization 分支新增文件清单

日期：2026-10-19。此分支在本地 main 的 `d87e6c0` 基础上整理容器化工作；接入的是 `team_sources.json` 固定的团队模型提交，不改变各模型分支。

## 修改已有文件

- `.gitignore`
- `README.md`
- `test_pipeline_paths.py`

## 运行编排与依赖

- `.dockerignore`
- `.env.example`
- `compose.preprocessing.yaml`
- `compose.reference.yaml`
- `compose.yaml`
- `containers/Dockerfile`
- `containers/team/adoption.Dockerfile`
- `containers/team/austin.Dockerfile`
- `containers/team/breed-env/pyproject.toml`
- `containers/team/breed-env/uv.lock`
- `containers/team/breed.Dockerfile`
- `containers/team/pawpularity.Dockerfile`
- `pyproject.toml`
- `team_sources.json`
- `uv.lock`

## 运行脚本

- `scripts/adoption_prepare.py`
- `scripts/breed_prepare.py`
- `scripts/import_handoff.py`
- `scripts/make_smoke_data.py`
- `scripts/pawpularity_prepare.py`
- `scripts/pawpularity_setup.py`
- `scripts/pawpularity_stage.py`
- `scripts/prepare_pawpularity_bundle.sh`
- `scripts/preprocess.py`
- `scripts/run_containers.sh`
- `scripts/run_pawpularity.sh`
- `scripts/run_preprocessing.sh`
- `scripts/run_reference_containers.sh`
- `scripts/run_team_containers.sh`
- `scripts/start_team_demo.sh`
- `scripts/sync_team_sources.py`
- `scripts/task.py`
- `scripts/team_run_setup.py`
- `scripts/team_stage.py`

## 历史轻量参考模型和测试

- `baselines/__init__.py`
- `baselines/predict.py`
- `baselines/run.py`
- `test_baselines.py`

## 文档

- `docs/ADOPTION_BREED_PREPROCESSING.md`
- `docs/CONTAINERIZATION_WORK_SUMMARY_ZH.md`
- `docs/CONTAINERS.md`
- `docs/PAWPULARITY_CONTAINERS.md`
- `docs/TEAM_CONTAINERS.md`

## 验证记录与样例

- `reports/adoption_breed_preprocessing_validation.md`
- `reports/container_run.txt`
- `reports/container_sample.json`
- `reports/container_status.txt`
- `reports/container_tests.txt`
- `reports/container_validation.md`
- `reports/pawpularity_container_metrics.json`
- `reports/pawpularity_container_tests.txt`
- `reports/pawpularity_container_validation.md`
- `reports/pawpularity_data_rebuild.json`
- `reports/pawpularity_default_reuse_status.txt`
- `reports/pawpularity_integrated_run.txt`
- `reports/pawpularity_integrated_status.txt`
- `reports/pawpularity_model_verification.json`
- `reports/pawpularity_prediction_example.json`
- `reports/pawpularity_preprocessing_run.txt`
- `reports/team_adoption_tests.txt`
- `reports/team_api_example.json`
- `reports/team_austin_tests.txt`
- `reports/team_breed_tests.txt`
- `reports/team_container_run.txt`
- `reports/team_container_status.txt`
- `reports/team_container_validation.md`
- `reports/team_reuse_status.txt`

## 本清单

- `docs/CONTAINERIZATION_CHANGE_LIST_ZH.md`

## 提交边界

不包含 `artifacts/`、`team_components/`、原始数据、模型缓存、`.venv/` 或凭据。`team_components/` 由固定提交导出，需先获取远程分支 Git 对象。运行时所需授权数据不随代码提交。

默认入口为 `bash scripts/run_containers.sh`。四模型最近一次本机集成运行通过；Adoption 默认校验已处理数据，无图片的原始表格重建流程仍待接通；全新 clone 复现尚未完成。完整工作说明见 [容器化工作说明](CONTAINERIZATION_WORK_SUMMARY_ZH.md)。

## GCP 验证追加文件与修复

- `docs/GCP_CONTAINER_RUNBOOK_ZH.md`：云端运行账号、路径和复跑命令。
- `reports/gcp_container_validation.md`：云端训练与复用结论、修复及范围。
- `reports/gcp_container_summary.json`：聚合指标、退出码和模型哈希比较。
- `reports/gcp_train_status.txt`、`reports/gcp_reuse_status.txt`：两轮模型服务状态。
- `reports/gcp_pipeline_run.txt`：云端完整流水线运行日志。
- Compose、Dockerfiles 和 shell 入口已追加原生 Linux UID/GID、运行时用户名及临时缓存适配。

新设备复现已经通过；Adoption 原始表格重建仍未接通。实例上的实际数据和训练模型没有提交到 Git。
