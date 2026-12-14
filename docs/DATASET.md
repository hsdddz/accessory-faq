# 数据说明

仓库提供可直接用于训练、评估与网页运行的正式数据。数据由 AI 辅助编写，部分经过人工审查；审查工作表、语料草稿和重复快照留在开发者本地归档，不是复现依赖。正式文件保留原始来源和审查状态，未将未审查样本改写为人工标注。

## 应用与开发评估

|文件|内容|用途|
|---|---|---|
|`data/single_adaptation_v1/knowledge_base.json`|80 条 FAQ、8 类业务|当前网页的标准问题、固定答案与适用条件|
|`data/v033_development/samples.jsonl`|400 条开发用例|单问题、多问题、澄清、礼貌语和能力边界回归|
|`data/single_supplement_20261211_development/samples.jsonl`|40 条补充用例|补充开发回归|
|`data/multi_question_reviewed_20261213/cases.jsonl`|30 个多轮场景|HTTP 对话验收，包含既有案例，不能当作额外 30 条独立数据|

开发评估直接读取最终 samples.jsonl，并检查其 manifest 中的样本数及 SHA-256。manifest 中的历史 source_sha256 仅记录来源，指向的审查快照不要求随仓库分发。实际分组、上下文、标签和审查状态均保留在发布样本中。

## 原始实验与适配

|数据|数量|用途|
|---|---:|---|
|`data/knowledge_base.json`|80|原始实验知识库；与当前客服知识库分别保留|
|`data/train.jsonl`|320|160 条根问法及 160 条前缀增强|
|`data/val.jsonl`|104|原始选型与阈值；80 可回答、16 域外、8 模糊|
|`data/test.jsonl`|104|已经使用的原始最终测试，同上组成|
|`data/training_random.jsonl`、`data/training_hard.jsonl`|各 320|原始两种负样本训练输入|
|`data/single_adaptation_v1/train.jsonl`|299|139 条新审查问法 + 160 条旧根问法回放|
|`data/single_adaptation_v1/pairs.jsonl`|299|适配训练的正负候选|
|`data/single_adaptation_v1/val_retrieval.jsonl`|35|选择适配 checkpoint 的新开发验证|
|`data/single_adaptation_v1/val_retention.jsonl`|104|旧验证保留能力；检索分母为 80|
|`data/single_adaptation_v1/val_policy.jsonl`|69|混合开发验证，包含上述 35 条，用于阈值校准|

所有问题均为合成数据。人工审查不使开发数据变成独立测试。380 条单问题审查、400 条原始快照中的审查数和后续多问题批准范围不同，不能直接求和；正式数据保持各自生成时的元数据。

划分检查使用 query ID、source group 与去标点文本。同源增强不得跨训练与验证/测试；shipping_004 与 shipping_010 不互作负样本。检查不能保证所有语义改写相互独立。已有最终测试不能再用于调参，400+40 开发用例也不能用于宣称新的无偏最终成绩。

冻结数据及校验文件保留原始字节。若新增数据，应另建版本，不覆盖已有划分或修改历史指标。
