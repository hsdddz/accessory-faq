# 模型说明

仓库包含以下三份模型，均使用 BGE 中文编码器。

|目录|模型|用途|
|---|---|---|
|`base/`|BAAI/bge-small-zh-v1.5|原始语义检索基线及对照实验初始化|
|`baseline/`|普通负样本 seed42 微调模型|验证集选定的原始方案及后续适配初始化|
|`adapted/`|单问题适配 seed42 的 epoch2|当前客服使用的检索模型|

各目录包含权重、编码器配置、tokenizer 文件和许可。单份模型权重约 91.4 MiB，三份模型文件合计约 276 MiB。

当前应用的模型、知识库和决策阈值绑定于 `configs/single_adapt_protocol.json`；适配训练配置位于 `configs/adapt_single.json`。原始模型的来源版本记录于 `base/provenance.json`。
