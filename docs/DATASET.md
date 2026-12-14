# 数据说明

## 当前入口

- 运行知识库：`data/single_adaptation_v1/knowledge_base.json`，80 条、8 类业务；问题、答案、适用条件与此前运行版本一致，仅审查日期元数据更新。
- 便于阅读：`docs/CURRENT_KNOWLEDGE_READABLE.md` 与 `docs/CURRENT_SINGLE_QUESTIONS_READABLE.md`。
- 400 条开发集：`data/v033_development/samples.jsonl`；原始审查记录在 `data/v033_reviewed/`。
- 补充 40 条：`data/single_supplement_20261211_development/samples.jsonl`；原始审查记录在同名 `reviewed` 目录。
- 多问题验收：`data/multi_question_reviewed_20261213/cases.jsonl`，30 个场景，包含既有 20 个案例及新增案例，不能作为另外 30 条全新独立数据与前述 440 条相加。

## 冻结实验与适配

|数据|数量|用途|
|---|---:|---|
|`data/train.jsonl`|320|原始训练；160 根问法及其 160 条前缀增强|
|`data/val.jsonl`|104|原始选型与阈值；80 可回答、16 域外、8 模糊|
|`data/test.jsonl`|104|已使用的原始最终测试，同上组成|
|`single_adaptation_v1/train.jsonl`|299|139 条新审查问法 + 160 条旧根问法回放|
|`single_adaptation_v1/val_retrieval.jsonl`|35|新开发验证，选择适配 checkpoint|
|`single_adaptation_v1/val_retention.jsonl`|104|旧验证保留能力；检索指标分母为 80|
|`single_adaptation_v1/val_policy.jsonl`|69|混合开发验证，包含上述 35 条，用于阈值校准|

所有问题均为合成数据。人工审查确认了内容，并不使开发数据变成独立测试。380 条单问题审查、既有原始快照中的审查数和后续多问题审查属于不同范围，不能直接求和。历史快照保持不变，最新多问题批准记录作为独立覆盖层保留。

划分检查使用 query ID、source group 与去标点后的文本；同源增强不得跨训练与验证/测试。已知近义 FAQ shipping_004 与 shipping_010 不互作负样本。分组检查不能保证所有语义改写相互独立。

不要直接修改冻结数据；有内容更新时新建数据版本并保存来源、审查记录、划分和 SHA-256。
