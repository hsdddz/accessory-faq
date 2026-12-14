# 实验与复现

## 环境和模型

开发环境：Python 3.13.5、PyTorch 2.9.1、Transformers 4.57.3，CPU。隔离环境另用 Python 3.12.14、PyTorch 2.6.0 验证；GitHub Actions 使用 Python 3.11 和 PyTorch 2.6.0 CPU。
适配训练日志：NVIDIA GeForce RTX 3090、Python 3.11.13、PyTorch 2.6.0+cu118、CUDA 11.8、Transformers 4.57.3。完整版本见 `outputs/single_adapt_received_20261213/runs/single_adapt_seed42/pip_freeze.txt`。

|模型目录|用途|权重 SHA-256|
|---|---|---|
|`models/bge-small-zh-v1.5`|原始基线及原始微调初始化|官方 revision 见 `provenance.json`|
|`models/faq-random-seed42`|原始选定模型及适配初始化|182533144cc9acbaa6e58d8a62f62dd5d00b46ad916d6c5d7294bbe1a89ee638|
|`models/faq-single-adapt-seed42`|当前应用|50d7e832e6e86f80c20367660947e23ac8b62b14809c1f8265be549038c48d28|

当前应用启动时自动校验完整模型、tokenizer 和知识库文件。源码包不包含权重；执行 `python tools/model_assets.py install` 从本仓库 models-v1 Release 下载三份冻结模型并校验归档与每个文件。离线时先下载三个 tar.gz，再使用 `--from-dir 模型包目录`。不能用随机新下载的预训练权重代替微调权重。

## 已完成结果

原始最终测试见 `outputs/final_test_report_user_supplied.json`，对应四组逐条预测在 `outputs/imported_final_predictions/`。统计代码 `tools/analyze_final_predictions.py` 只重算已保存预测，不调用模型重新触碰测试集。三种子选型汇总部分来自远程屏幕转录，证据强度低于原始日志；不宣称已保存全部六次训练原始日志。

|模型|测试 Top-1（80 条）|MRR|
|---|---:|---:|
|TF-IDF|31.25%|0.4458|
|BGE 原始|66.25%|0.7882|
|随机负样本 seed42|67.50%|0.8028|
|困难负样本 seed42|73.75%|0.8406|

原始模型家族根据三种子平均验证 MRR 选择，使用事先固定的 seed42；不会因为 hard 在测试上更高而追溯修改选型。

后续适配 epoch2：新开发验证 31/35 → 33/35，旧验证 65/80 → 66/80。299 条训练，3 epochs，batch16，学习率 1e-5，温度 0.05，FP32。当前阈值 0.50、margin0.03；原始实验为 0.53、0.07。新旧模型的协议必须配套。当前开发集不是新的独立测试。

## 本地复核

```bash
python -m unittest discover -s tests -q
python -m faq.dataset
python tools/verify_results.py
python tools/evaluate_development.py --data-dir data/v033_development --retrieval-protocol configs/single_adapt_protocol.json --output-dir outputs/recheck_400
python tools/evaluate_development.py --data-dir data/single_supplement_20261211_development --retrieval-protocol configs/single_adapt_protocol.json --output-dir outputs/recheck_40
```

评估输出目录需为新目录，避免覆盖已有证据。400 条中目标为单答案的 205 条命中 182 条；补充集 24 条命中16条。其余有澄清、礼貌语或能力边界，不能用一个总准确率混算。`clarification_route_proxy` 只评价澄清路径，不是完整人机对话成功率。

## 训练复现命令

以下仅供需要重跑时参考。需要 NVIDIA GPU 时使用原兼容服务器环境，并在新的结果目录或仓库副本运行。重训可能因平台与算子版本产生数值差异，不保证权重哈希逐字节一致。

```bash
# 无反向传播的本地前向检查
python -m training.adapt_single --preflight --device cpu --output outputs/new_preflight
# 已有原始输入，每个 family 分别运行 seed42、43、44
python -m training.train --variant random --seed 42 --device cuda
python -m training.train --variant hard --seed 42 --device cuda
# 后续单问题适配，需已有冻结 random_seed42 初始化权重
python -m training.adapt_single --device cuda --output runs/new_single_adapt
```

原始训练参数在 `configs/train.json`；适配参数在 `configs/adapt_single.json`。两者均共享 BGE 编码器，CLS 池化、L2 归一化，每条 query 采用 1 正样本 + 3 显式负样本交叉熵，不使用批内负样本。不要在已经用过的最终测试集上调参或挑 checkpoint。

`data_tools/mine_negatives.py` 保留原始负样本抽样方法，输入为正式训练集及 `outputs/bge_train.json`；冻结候选已提供，普通复现无需重新生成。语料草稿生成与人工审查工具已移出仓库。训练所需划分检查位于 `training/data_validation.py`。`tools/calibrate_single_adaptation.py` 会重新生成校准结果和协议，只能在隔离实验副本使用，不属于日常启动步骤。

## 可复现范围

仓库提供全部数据与训练代码、当前及初始化模型、原始 BGE，以及已保存预测和关键运行日志，可复现当前应用、结果统计、开发回归及训练流程。原始 hard_seed42 和 seed43/44 的权重及全部原始日志未从服务器接收；其历史结果只能依据所存预测或明确标注的转录核对，不能宣称已发布全部六次原始 checkpoint。要重新得到这些方案，需要运行对应 GPU 训练，另行记录新实验结果。

一键 CPU 检查：`python tools/reproduce.py --development`。它验证模型与数据、执行单元测试、重算保存结果并重跑 400+40 条开发集；不会训练，也不会用新模型重新评测最终测试集。GitHub Actions 的 CPU reproduction 工作流在模型 Release 发布时或手动触发时执行同样检查。

## 结果文件约定

原始测试保留四组逐条预测与汇总；适配训练保留配置、环境、逐 epoch 损失和指标、微调前与最佳 checkpoint 预测。每个中间 epoch 的完整预测已移出，训练曲线仍可由 history.jsonl 生成。当前开发回归仅保留 `outputs/development_400/` 与 `outputs/development_40/` 一套参考结果。历史日志中的路径、时间和源代码哈希描述当时运行，不因整理而改写；训练校验函数后来移入独立模块，历史代码哈希不表示当前源码完全相同。
