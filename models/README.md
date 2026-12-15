# 模型

权重直接随仓库提供。运行网页使用 adapted；训练和对照实验还需要 base 与 baseline。

|目录|内容|用途|
|---|---|---|
|base|BAAI/bge-small-zh-v1.5，固定官方 revision|原始语义基线、原始微调初始化|
|baseline|普通负样本 seed42|原始选定模型、后续适配初始化|
|adapted|单问题适配 seed42 的 epoch2|当前客服|

每个目录包含权重、配置、tokenizer 和模型许可。当前客服模型与知识库的绑定见 `configs/single_adapt_protocol.json`，训练初始化要求见 `configs/adapt_single.json`。三个模型各约 91.4 MiB，总体约 276 MiB。
