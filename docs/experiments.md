# 实验与复现

## 环境和模型

开发环境：Python 3.13.5、PyTorch 2.9.1、Transformers 4.57.3，CPU。推荐安装环境为 Python 3.11，依赖版本见 `requirements.txt`。
适配训练日志：NVIDIA GeForce RTX 3090、Python 3.11.13、PyTorch 2.6.0+cu118、CUDA 11.8、Transformers 4.57.3。完整版本见 `results/adaptation/pip_freeze.txt`。

|模型目录|用途|权重 SHA-256|
|---|---|---|
|`models/base`|原始基线及原始微调初始化|官方 revision 见 `provenance.json`|
|`models/baseline`|原始选定模型及适配初始化|182533144cc9acbaa6e58d8a62f62dd5d00b46ad916d6c5d7294bbe1a89ee638|
|`models/adapted`|当前应用|50d7e832e6e86f80c20367660947e23ac8b62b14809c1f8265be549038c48d28|

三份模型直接包含在仓库的 `models/base/`、`models/baseline/` 和 `models/adapted/`。克隆仓库或下载源码 ZIP 即可获得模型，无需额外安装脚本。当前应用启动时核对模型、tokenizer 和知识库指纹。

## 已完成结果

原始最终测试见 `results/baseline/test_report.json`，对应四组逐条预测在 `results/baseline/test_predictions/`。已保存预测可使用 `faq.evaluate.summarize` 和 `faq.policy.policy_metrics` 重算指标，无需重新运行模型。三种子选型汇总部分来自远程屏幕转录，证据强度低于原始日志；不宣称已保存全部六次训练原始日志。

|模型|测试 Top-1（80 条）|MRR|
|---|---:|---:|
|TF-IDF|31.25%|0.4458|
|BGE 原始|66.25%|0.7882|
|随机负样本 seed42|67.50%|0.8028|
|困难负样本 seed42|73.75%|0.8406|

原始模型家族根据三种子平均验证 MRR 选择，使用事先固定的 seed42；不会因为 hard 在测试上更高而追溯修改选型。

后续适配 epoch2：新开发验证 31/35 → 33/35，旧验证 65/80 → 66/80。299 条训练，3 epochs，batch16，学习率 1e-5，温度 0.05，FP32。当前阈值 0.50、margin0.03；原始实验为 0.53、0.07。新旧模型的协议必须配套。当前开发集不是新的独立测试。

## 测试与评估

```bash
python -m unittest discover -s tests -q
python -m faq.dataset
python scripts/evaluate.py --data-dir data/evaluation/main --retrieval-protocol configs/single_adapt_protocol.json --output-dir runs/recheck_400
python scripts/evaluate.py --data-dir data/evaluation/supplement --retrieval-protocol configs/single_adapt_protocol.json --output-dir runs/recheck_40
```

评估输出目录需为新目录，避免覆盖已有证据。400 条中目标为单答案的 205 条命中 182 条；补充集 24 条命中16条。其余有澄清、礼貌语或能力边界，不能用一个总准确率混算。`clarification_route_proxy` 只评价澄清路径，不是完整人机对话成功率。

## 训练复现命令

以下仅供需要重跑时参考。需要 NVIDIA GPU 时使用原兼容服务器环境，并在新的结果目录或仓库副本运行。重训可能因平台与算子版本产生数值差异，不保证权重哈希逐字节一致。

```bash
# 无反向传播的本地前向检查
python -m training.adapt_single --preflight --device cpu --output runs/new_preflight
# 已有原始输入，每个 family 分别运行 seed42、43、44
python -m training.train --variant random --seed 42 --device cuda
python -m training.train --variant hard --seed 42 --device cuda
# 后续单问题适配，需已有冻结 random_seed42 初始化权重
python -m training.adapt_single --device cuda --output runs/new_single_adapt
```

原始训练参数在 `configs/train.json`；适配参数在 `configs/adapt_single.json`。两者均共享 BGE 编码器，CLS 池化、L2 归一化，每条 query 采用 1 正样本 + 3 显式负样本交叉熵，不使用批内负样本。不要在已经用过的最终测试集上调参或挑 checkpoint。

`training/mine_negatives.py` 保留原始负样本抽样方法，输入为正式训练集及 `results/baseline/bge_train.json`；冻结候选已提供，普通复现无需重新生成。语料草稿生成与人工审查工具已移出仓库。训练所需划分检查位于 `training/data_validation.py`。

## 实验脚本与功能测试

`scripts/` 提供三个命令：`evaluate.py` 评估当前系统，`benchmark.py` 汇总原始对照实验并执行最终测试，`calibrate.py` 为当前模型校准决策阈值。共用的检索指标和对话计分函数位于 `faq/evaluate.py`。

```bash
# 当前模型阈值校准：输出新结果及候选 protocol.json
python scripts/calibrate.py --output-dir runs/new_calibration
# 完成 random/hard 各三个种子训练后，在独立实验副本汇总选型
python scripts/benchmark.py validation
# 验证集选型完成、协议冻结后，执行该轮最终测试
python scripts/benchmark.py test
```

校准命令将候选协议写入指定新目录，不覆盖应用的 `configs/single_adapt_protocol.json`。评估候选协议时，在 `evaluate.py` 命令中指定 `--retrieval-protocol runs/new_calibration/protocol.json`。原始对照脚本需要六次训练产物，沿用原实验的验证选型约束；已有测试结果不应反复用于调参。

`tests/` 按数据、训练、检索、决策策略、客服规则、对话状态和计分逻辑组织单元测试；公共模拟检索器位于 `tests/helpers.py`。默认发现测试时跳过 HTTP 集成测试，不要求后台服务已启动。

```bash
# 另一个终端启动 python -m faq.customer --port 8766 后运行
python -m tests.test_http --url http://127.0.0.1:8766
# Node.js 18+；执行实际网页脚本的模拟 DOM 测试
node --test tests/test_web.js
```

HTTP 测试包含全部 80 条导引、重复选项、30 个多问题对话和空闲连接处理。前端测试检查导引交互及回复顺序，不能替代真实浏览器的视觉验收。

## 可复现范围

仓库提供全部数据与训练代码、当前及初始化模型、原始 BGE，以及已保存预测和关键运行日志，可复现当前应用、结果统计、开发回归及从正式数据开始的训练流程。原始 hard_seed42 和 seed43/44 的权重及全部原始日志未从服务器接收；其历史结果只能依据所存预测或明确标注的转录核对，不能宣称已发布全部六次原始 checkpoint。要重新得到这些方案，需要运行对应 GPU 训练，另行记录新实验结果。


## 结果文件约定

原始测试保留四组逐条预测与汇总；适配训练保留配置、环境、逐 epoch 损失和指标、微调前与最佳 checkpoint 预测。每个中间 epoch 的完整预测已移出，训练曲线仍可由 history.jsonl 生成。当前开发回归仅保留 `results/evaluation/main/` 与 `results/evaluation/supplement/` 一套参考结果。历史日志中的路径、时间和源代码哈希描述当时运行，不因整理而改写；训练校验函数后来移入独立模块，历史代码哈希不表示当前源码完全相同。

目录按用途划分：`data/` 是正式输入，`results/` 保存实验结果，`runs/` 是新运行输出。旧日志内的来源路径和源代码哈希保留当时的记录，不作为当前运行路径；目录移动不改变已冻结的数据或权重字节。
