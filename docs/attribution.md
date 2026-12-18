# 来源与实现说明

## 预训练模型与依赖

- 预训练模型：[BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5)，固定 revision 为 `7999e1d3359715c523056ef9478215996d62a620`。
- 可选重排序模型：[BAAI/bge-reranker-base](https://huggingface.co/BAAI/bge-reranker-base)，固定 revision 为 `2cfc18c9415c912f9d8155881c133215df768a70`，采用 MIT 许可；原始权重未在本项目中微调，另提供 [ModelScope 发布源](https://modelscope.cn/models/BAAI/bge-reranker-base)。
- 模型架构参考：Devlin 等，[BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding](https://arxiv.org/abs/1810.04805)。
- 主要依赖：PyTorch、Hugging Face Transformers、NumPy、Safetensors；具体版本见 `requirements.txt`。

原始编码器配置中的 `_name_or_path` 使用公开模型标识替代上游缓存路径，模型结构和权重不变。模型采用 MIT 许可，许可原文保留于各模型目录及 `third_party/BGE_LICENSE`。

## 项目实现与 AI 辅助范围

项目实现包括字符 TF-IDF 基线、候选交叉熵训练、负样本对照实验、评价指标、决策阈值校准、条件澄清、多问题会话管理和网页交互。

数据编写、代码实现、调试与文档整理使用了 AI 辅助。人工完成需求选择、全部发布数据的审查确认和运行验收，审查状态记录于数据文件。预训练模型及第三方库作为外部依赖使用。
