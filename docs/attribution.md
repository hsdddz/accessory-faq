# 来源与实现说明

- 预训练模型：BAAI/bge-small-zh-v1.5，模型卡 <https://huggingface.co/BAAI/bge-small-zh-v1.5>，MIT 许可；本项目固定 revision `7999e1d3359715c523056ef9478215996d62a620`。发布权重时需保留其许可声明。
- 网络基础：Devlin 等，BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding，<https://arxiv.org/abs/1810.04805>。
- 使用 PyTorch、Hugging Face Transformers、NumPy、Safetensors；未把预训练模型或第三方库声明为原创。
- 项目实现包括字符 TF-IDF、逐查询候选交叉熵训练、冻结数据与模型校验、评估、条件澄清、多问题状态管理和网页交互。实现采用 AI 辅助编写、调试及文档整理；数据主要由 AI 辅助生成，人工审核范围在数据记录中标明。
- 课程提交者负责检查实现、理解算法、复核结果并确认课程对 AI 辅助的要求。本项目不声称全部代码为未经辅助的独立手写实现。

模型再分发的 MIT 原文见 `third_party/BGE_LICENSE`，同时包含于每份模型附件。官方模型卡指向 FlagEmbedding 的此许可文件；项目自身代码不自动继承第三方模型的版权归属。
