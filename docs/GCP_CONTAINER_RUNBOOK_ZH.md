# GCP 四模块容器运行说明

本次验证使用 Compute Engine 项目 `llm-tutorial-508918` 的 `instance-20261020-000623`，zone 为 `us-central1-a`。实例配置为 e2-standard-4（4 vCPU、16 GB 内存）、100 GB 启动磁盘、Debian 13、x86_64；不使用 GPU。费用由实例及存储的实际使用情况决定。

## 从当前云端实例继续运行

在 GCP 网页 SSH 中先检查当前用户的代码目录：

```bash
cd /home/wenhaohu/AC215-furcast
git status --short
git pull --ff-only origin containerization
```

网页 SSH 账号可能与上传时的 `wenhaohu` 不同。若没有目录写权限或 Docker 访问权限，请切换到运行账号：

```bash
sudo -iu wenhaohu
cd ~/AC215-furcast
```

在该终端设置数据路径：

```bash
export DATA_ROOT="$PWD/artifacts/team-inputs"
export SOURCE_ROOT="$PWD/artifacts/drive-handoff/starter"
export PAWPULARITY_BUNDLE="$PWD/artifacts/pawpularity/FurCast_Pawpularity_Processed_v1"
```

已有成功模型后，运行复用验证：

```bash
TEAM_MODE=reuse PAWPULARITY_MODE=reuse bash scripts/run_containers.sh
```

要重新训练 Adoption、Austin 和 Pawpularity：

```bash
TEAM_MODE=train PAWPULARITY_MODE=train bash scripts/run_containers.sh
```

Breed 加载固定的 B3 权重。这些命令不会启动四模块统一网页；它们执行批处理检查、训练或复用及评估。

## 必需数据

```text
artifacts/
├── team-inputs/
│   ├── oxford_images.tar.gz
│   └── prepared/petfinder_adoption/  # 原模型九文件快照及配套文件
├── drive-handoff/starter/
│   ├── raw/pyqf-r2dc.json
│   ├── raw/gsvs-ypi7.json
│   └── results/stanford_dogs/joint_duplicate_split_guard.csv
└── pawpularity/FurCast_Pawpularity_Processed_v1/
    ├── Pawpularity_Photos_300.zip
    └── processed/
        ├── image_inputs.csv
        ├── prepared_image_manifest.csv
        ├── labels_train.csv
        └── labels_validation.csv
```

本次另外上传了 Adoption 原始表格、冻结图片审计和重复检测结果，供后续表格预处理串联使用；它们不代表当前流程已经完成无图片的原始表格重建。没有从 Mac 上传训练模型、虚拟环境、镜像缓存、登录凭据或旧设备的 latest 索引。

## 如何检查结果

运行脚本末尾会输出 `exit: 0` 和本次结果目录。查看该目录内的 `container-status.txt`、`containers.log`、`team_run.json`。默认模型流程有七个服务，全部应为 `Exited (0)`，不能只依据 `Built` 或 `Started` 判断成功。

本次远程验证由后台脚本执行，浏览器 SSH 断开不会终止：

```bash
tail -f ~/AC215-furcast/artifacts/gcp-evidence-003/host-run.log
```

完成后查看：

```bash
cat ~/AC215-furcast/artifacts/gcp-evidence-003/exit-code.txt
```

文件尚不存在表示后台脚本还没结束；非零表示失败，应检查日志。训练输出为 `artifacts/gcp-train-003/`，随后复用输出为 `artifacts/gcp-reuse-003/`。两次运行各有配套的 `-preprocessing` 目录。

## 原生 Linux 权限适配

云端首次复现发现：在 `cap_drop: ALL` 下，以 root 运行的容器不能直接写入普通登录用户拥有的输出目录；Mac Docker Desktop 的挂载行为此前掩盖了这个问题。

当前 shell 入口自动设置 `FURCAST_UID`／`FURCAST_GID`，Compose 以宿主相同数字 UID/GID 运行。镜像同时设置运行时用户名提示以及 `/tmp` 下的 HOME／PyTorch 编译缓存，避免数字 UID 不存在于镜像 passwd 中时触发 PyTorch 导入错误。无需将输出目录改为全员可写，也无需恢复 root capabilities。

若直接调用 Compose，而不通过 shell 入口，需要先设置：

```bash
export FURCAST_UID="$(id -u)"
export FURCAST_GID="$(id -g)"
```

还需预先创建挂载输出目录，避免 Docker 自动以 root 创建它们。

## 新实例准备与测试边界

新实例需要 Git、Python 3、Docker Engine、Buildx 和 Compose；使用固定分支提交时需获取相关模型分支对象。Debian 安装方式见 [Docker 官方文档](https://docs.docker.com/engine/install/debian/)。代码和数据准备好后使用上述命令构建、训练，再执行复用验证。

本次测试验证 Linux/x86_64 上代码获取、镜像构建、上传输入一致性、冻结数据检查和四模块训练／推理／评估及复用。Pawpularity 使用已在 Mac 验证的处理包，未在云端重跑其原始 ZIP 预处理；Adoption 使用已有矩阵，未在云端完成原始表格重建。Breed 没有重新训练，Pawpularity 保留测试集没有评分。
