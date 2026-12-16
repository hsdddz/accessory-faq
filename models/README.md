# 模型说明

仓库直接包含以下三份 BGE 中文编码器；可选重排序器另行下载。

|目录|模型|用途|
|---|---|---|
|`base/`|BAAI/bge-small-zh-v1.5|原始语义检索基线及对照实验初始化|
|`baseline/`|普通负样本 seed42 微调模型|验证集选定的原始方案及后续适配初始化|
|`adapted/`|单问题适配 seed42 的 epoch2|当前客服使用的检索模型|

各目录包含权重、编码器配置、tokenizer 文件和许可。单份模型权重约 91.4 MiB，三份模型文件合计约 276 MiB。

当前应用的模型、知识库和决策阈值绑定于 `configs/single_adapt_protocol.json`；适配训练配置位于 `configs/adapt_single.json`。原始模型的来源版本记录于 `base/provenance.json`。

## 可选重排序器

使用 BAAI/bge-reranker-base，固定 Hugging Face revision 为 `2cfc18c9415c912f9d8155881c133215df768a70`。ModelScope 发布版本为 `313e6ba57eab108a5b2e9e3c6810840755528349`；两源权重的 SHA-256 相同：`ced967c45fd1902eb92716c9ceeca7c95a936770ea9db611f5a841b926e33fbd`。

执行 `python -m faq.neural --download-reranker` 安装到 `models/reranker/`。默认使用 ModelScope，追加 `--source huggingface` 可改用 Hugging Face。下载与启动均校验文件哈希；下载中断后可重新执行同一命令续传。权重约 1.1 GB。`models/reranker/` 由下载命令创建，仅存在于本地，不出现在 GitHub 文件列表中；默认模式不依赖该目录。

可选配置位于 `configs/rerank.json`，引用默认检索配置，增加重排序模型指纹与决策参数。本项目未微调该重排序器，使用 CPU、FP32 推理；启动命令为 `python -m faq.customer --rerank`。若离线安装，将固定版本的五个文件放到上述目录即可：`model.safetensors`、`config.json`、`tokenizer.json`、`tokenizer_config.json`、`special_tokens_map.json`，文件哈希见配置。
