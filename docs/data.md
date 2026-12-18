# 数据说明

数据覆盖八类数码配件店铺业务，用于 FAQ 检索训练、系统评估与网页运行。所有问题均为合成数据，由 AI 辅助编写，已全部经人工审查确认。发布文件包含来源分组、标签、上下文与审查状态。审查范围包括知识库、训练与验证/测试样本、正负候选及开发对话用例，统一确认日期为 2026-12-15。

## 应用与开发评估

|文件|内容|用途|
|---|---|---|
|`data/adaptation/knowledge_base.json`|80 条 FAQ、8 类业务|当前客服的标准问题、固定答案与适用条件|
|`data/evaluation/main/samples.jsonl`|400 条开发用例|单问题、多问题、澄清、礼貌语和能力边界评估|
|`data/evaluation/supplement/samples.jsonl`|40 条补充用例|补充开发评估|
|`data/evaluation/dialogues/cases.jsonl`|30 个多轮场景|HTTP 对话功能测试，包含既有开发案例|

评估程序读取 `samples.jsonl`，并核对对应 `manifest.json` 中的样本数与 SHA-256。`source_sha256` 记录数据来源版本，评估所需的样本内容已包含在发布文件中。

## 原始实验与适配训练

|数据|数量|用途|
|---|---:|---|
|`data/baseline/knowledge_base.json`|80|原始对照实验知识库|
|`data/baseline/train.jsonl`|320|160 条根问法及 160 条前缀增强|
|`data/baseline/val.jsonl`|104|模型选择与阈值校准；80 条可回答、16 条域外、8 条模糊问题|
|`data/baseline/test.jsonl`|104|原始最终测试；组成与验证集相同|
|`data/baseline/training_random.jsonl`、`data/baseline/training_hard.jsonl`|各 320|普通负样本与困难负样本训练输入|
|`data/adaptation/train.jsonl`|299|139 条新审查问法与 160 条原始根问法回放|
|`data/adaptation/pairs.jsonl`|299|适配训练的正负候选|
|`data/adaptation/val_retrieval.jsonl`|35|适配 checkpoint 选择|
|`data/adaptation/val_retention.jsonl`|104|原有能力评估；检索指标在 80 条可回答问题上计算|
|`data/adaptation/val_policy.jsonl`|69|混合开发验证，用于阈值校准，包含上述 35 条问题|

适配数据清单中的 `sha256` 对应随仓库发布的文件，训练时逐项核验。`source_snapshot_sha256` 以数据用途标识原始来源快照，仅供追溯。

## 划分与评价范围

划分检查基于 query ID、source group 和去标点文本，限制同源增强跨训练、验证与测试划分。`shipping_004` 与 `shipping_010` 不互作负样本，以避免相近答案造成错误负例。数据文件通过校验值固定版本。2026-12-15 的元数据修订仅涉及人工审查状态及对应校验值，问题、答案、目标 FAQ、正负候选及数据划分保持不变。

原始测试集用于原始对照实验。400 条主开发用例、40 条补充用例及多轮场景参与后续系统开发，存在重叠或关联，不构成新的独立测试集；69 条校准数据包含上述 35 条检索验证数据。

人工审查用于检查标签与业务内容，不能消除合成数据的分布偏差。上述划分检查能够发现文本重复和已知同源关系，但不保证所有语义改写相互独立。
