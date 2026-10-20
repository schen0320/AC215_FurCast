# 把现有原始 ZIP 接入 Pawpularity DVC 流程

更新：2026-10-19。运行入口代码固定在
`485f2a56ff006a862e69fce8c93684a5cec0d832`。
主分支 10 月 18 日新增 Austin 生存分析修改；本入口沿用 PR #1/#2
已审计的 Pawpularity 版本，不改变分组、去重和图像处理规则。

## 准备两份文件

| 文件 | 字节数 | 用途 |
|---|---:|---|
| `petfinder-pawpularity-score.zip` | 1,030,728,211 | 原始 train.csv 和训练图片 |
| `FurCast_Pawpularity_Processed_2026-10-16.zip` | 186,240,803 | 跨来源去重指纹和冻结结果比对基准 |

使用已有授权交接文件，保持原样，无需手动解压。第二份是此前交付的
Pawpularity 处理包，不是 10 月 12 日 Starter，也不是只有几 KB 的 Verification 包。
代码仓库不包含这些数据。只给原始 ZIP 无法复现跨数据集去重结果。
全部预期哈希见 `config/pawpularity-source.json`；入口会自动检查。
哈希不同就停止调查，不重新压缩 ZIP，不修改配置绕过校验。

## Colab：无需本机安装

[打开运行 notebook](https://colab.research.google.com/github/schen0320/AC215-furcast/blob/data/pawpularity-dvc/notebooks/Pawpularity_DVC_Rebuild.ipynb)

1. 使用普通 CPU 运行时。把两份 ZIP 放入有权使用的 Drive 目录，例如
   `我的云端硬盘/FurCast`。如果来自「与我共享」，在自己的目录添加快捷方式即可；
   左侧文件栏显示的实际路径为准。
2. 运行挂载单元格，在自己的 Colab 界面授权 Drive。无需 Kaggle token。
3. 修改 `RAW_ZIP` 和 `DELIVERY_ZIP`，依次运行后续单元格。
   notebook 下载指定 Git 提交，创建隔离的 Python 3.12.14 环境并安装锁定依赖。
4. 完成后下载 `FurCast_Pawpularity_Rebuild_Evidence.zip`，检查其中
   `reproduction.json` 的 `status` 为 `passed`，且 `same_release_reproduced` 为 `true`。

原始文件从挂载目录复制到 `/content` 后再处理，图片不逐张写回 Drive。
至少预留 6 GiB 临时磁盘。Colab 资源可用性、运行时间和 Drive 配额由服务决定；
本流程不购买计算资源或存储。Colab 临时磁盘会被回收，下载审计包后保留两份输入 ZIP。
分享 notebook 前清除运行输出。参见 [Colab 官方说明](https://research.google.com/colaboratory/faq.html)。

## 本地：Linux / WSL2

使用 Git 和 Python 3.12.14，至少 6 GiB 空闲工作磁盘。其他平台的图片编码结果
必须通过同样的逐字节比对，不能只凭包版本推断一致。若本机没有对应 Python，
可用已安装的 [uv](https://docs.astral.sh/uv/guides/install-python/)
执行 `uv python install 3.12.14` 和 `uv venv --seed --python 3.12.14 .venv`。

新建独立 checkout，不覆盖已有数据工作区：

```bash
git clone --branch data/pawpularity-dvc --single-branch https://github.com/schen0320/AC215-furcast.git furcast-rebuild
cd furcast-rebuild
git checkout --detach 485f2a56ff006a862e69fce8c93684a5cec0d832
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dvc.lock.txt
python run_pawpularity_rebuild.py \
  --raw-zip /absolute/path/petfinder-pawpularity-score.zip \
  --delivery-zip /absolute/path/FurCast_Pawpularity_Processed_2026-10-16.zip
```

路径含空格时加引号。运行期间不要编辑代码或数据。
入口要求干净 Git 工作树和全新数据目录；若先前运行中断，保留失败现场，
重新 clone 到另一个目录再跑。它不自动删除原有成果。

## 成功代表什么

统一入口依次完成：

1. 检查两份 ZIP 的冻结 SHA-256；导入交接包及原始跨来源指纹。
2. 用已有 `.dvc` 指针填充本地缓存并独立验证已交付图片。
3. 将原始 ZIP 复制到忽略的输入目录，执行 `dvc add`。
4. 执行 `dvc repro validate_pawpularity`，包括输入校验、安全解压、
   原有预处理、分组拆分及独立输出验证。
5. 对所有生成表格、审计 JSON 和整个图片 ZIP 逐字节比较，核对验证报告，
   确认 DVC 状态无变更后才报告同一版本复现成功。

预期为 7,811 张图片，train / validation / test = 4,689 / 1,562 / 1,560。
数量正确但文件哈希不同仍然失败。`raw_rebuild_validated=true` 仅表示新结果
通过自身一致性检查；`same_release_reproduced=true` 才表示与交接版本一致。

运行生成：

| 位置 | 内容 |
|---|---|
| `artifacts/processed/pawpularity/` | 标签、拆分、指纹、审计 |
| `artifacts/processed/Pawpularity_Photos_300.zip` | 处理后图片 |
| `artifacts/validation/rebuild.json` | 独立校验结果 |
| `artifacts/inputs/pawpularity.zip.dvc`、`dvc.lock` | 本次真实运行产生的数据指针与锁 |
| `artifacts/reproduction/FurCast_Pawpularity_Rebuild_Evidence.zip` | 小型版本与审计交接包 |

审计包采用固定文件清单，只含配置、依赖版本、Git 提交、DVC 指针和汇总报告；
不含原始数据、图片、逐行 CSV、缓存或访问凭证。先审核成功报告，再把真实运行的
`dvc.lock` 与原始 ZIP `.dvc` 指针一起提交 PR；不要提交整个 `artifacts`。
失败也可能产生审计包，其状态明确为 `failed`，不能当作完成证明。

要让其他组员直接 `dvc pull`，还需按 [DVC 文档](DVC.md#storage-without-a-paid-cloud-decision)
配置已有且访问权限合适的私有目录并推送数据。本入口不自动配置 remote 或上传数据。
没有共享 remote 时，组员使用同一提交和两份相同 ZIP 重建即可。

## 当前验证边界

10 月 19 日：27 项单元测试通过；统一两 ZIP 入口在隔离合成数据上完成 DVC 重建、
与基准逐字节比对、审计包导出；错误 ZIP、缺失文件和改动标签被拒绝。
详细记录见 `reports/dvc_2026-10-19/local_entrypoint_test.json`。
notebook 结构和 Python 单元格语法已检查，但尚未在用户 Colab 会话中运行。
这不代表 1 GB 真实原始 ZIP 已在本轮工作环境完成重建；须以你运行后生成的真实审计包为证。
