# 实验说明

## 环境与模型

应用支持 CPU 推理，安装环境为 Python 3.11，依赖版本见 `requirements.txt`。开发环境使用 Python 3.13.5、PyTorch 2.9.1 和 Transformers 4.57.3。

适配训练使用 NVIDIA GeForce RTX 3090、Python 3.11.13、PyTorch 2.6.0+cu118、CUDA 11.8 和 Transformers 4.57.3，完整环境记录见 `results/adaptation/pip_freeze.txt`。

|模型目录|用途|版本标识|
|---|---|---|
|`models/base`|原始基线及对照实验初始化|官方 revision 见 `models/base/provenance.json`|
|`models/baseline`|原始选定模型及适配初始化|权重 SHA-256：182533144cc9acbaa6e58d8a62f62dd5d00b46ad916d6c5d7294bbe1a89ee638|
|`models/adapted`|当前应用|权重 SHA-256：50d7e832e6e86f80c20367660947e23ac8b62b14809c1f8265be549038c48d28|

三份模型随仓库提供。应用启动时核对模型、tokenizer 和知识库指纹。

## 原始对照实验

原始实验比较 TF-IDF、预训练 BGE，以及使用普通负样本和困难负样本微调的 BGE。两个微调方案分别运行 seed42、43、44，以三种子平均验证 MRR 选择模型方案，再使用预先固定的 seed42 模型进行最终测试。

|模型|测试 Top-1（80 条可回答问题）|MRR|
|---|---:|---:|
|TF-IDF|31.25%|0.4458|
|原始 BGE|66.25%|0.7882|
|普通负样本 seed42|67.50%|0.8028|
|困难负样本 seed42|73.75%|0.8406|

验证集选定普通负样本方案。最终测试结果保存在 `results/baseline/test_report.json`，四组逐条预测位于 `results/baseline/test_predictions/`。指标可通过 `faq.evaluate.summarize` 和 `faq.policy.policy_metrics` 从保存预测重新计算。

## 后续适配

适配训练以普通负样本 seed42 模型为初始化，使用 299 条训练样本，其中包含 139 条新审查问法和 160 条原始根问法回放。

|参数|设置|
|---|---|
|训练轮数|3 epochs|
|Batch size|16|
|学习率|1e-5|
|温度|0.05|
|精度|FP32|
|选定 checkpoint|epoch2|

编码器采用 CLS 池化和 L2 归一化。原始微调与适配训练均为每条 query 配置 1 个正样本、3 个显式负样本，使用候选交叉熵损失，不使用批内负样本。

适配 checkpoint 按新验证集 MRR 提升、旧验证集 Top-1 不低于初始值的条件选择。选定模型在新开发验证集上由 31/35 提升至 33/35，在旧验证集上由 65/80 提升至 66/80。当前决策阈值为 0.50，分差为 0.03；原始实验对应值为 0.53 和 0.07。

### 阈值校准与规则版本

校准使用 [69 条混合验证问句](../data/adaptation/val_policy.jsonl)，其中包含新检索验证集的 35 条问句。每组阈值均通过完整客服流程评价，先排除产生错误或不应直接作答的组合，再比较正确直答数。以下数字只反映开发集表现。

|业务规则版本|原始阈值下的正确直答数（0.53 / 0.07）|校准后的正确直答数（0.50 / 0.03）|
|---|---:|---:|
|[历史校准记录](https://github.com/hsdddz/accessory-faq/blob/9886977fbd1a3a65a53e8f3bdc65ba9e5e643747/results/calibration/summary.json)|30|32|
|[当前规则复算](../results/calibration/summary.json)|32|34|

两次校准选出的分数阈值和分差相同。对于尚未寄回商品时撤销售后申请（`v03_0033`）和使用一段时间后申请送修（`v03e1_0037`），当前规则能利用问句中的已知条件直接答复。两条新增命中来自业务规则变化，编码器权重保持不变。校准后两版均有 18 条澄清路径匹配，错误或不应给出的直答均为 0 条。


## 可选重排序实验

默认应用仍使用适配编码器与原决策策略。可选方案在编码器召回的前 10 条 FAQ 上使用 BAAI/bge-reranker-base，对“用户问题”和“标准问题、适用条件及答案”进行联合评分。模型版本及下载方法见 `models/README.md`。

候选分数为编码器余弦相似度与重排序 sigmoid 分数的等权平均；sigmoid 分数不等同于校准后的正确概率。原编码器已经直接回答时保留其答案；原先澄清或拒答时，才以融合分数、阈值 0.40 和分差 0.03 重新决策。独立统计检索 Top-1 时始终计算重排序结果，不混入答案保留策略。

开发阶段比较了只输入标准问题、输入问题加条件及答案两种形式，以及 0.25、0.5、0.75、1.0 四种融合权重。利用指定 69 条校准数据及新旧检索验证集选定当前参数，再在 400+40 条开发数据及 30 个多轮场景上检查最终回答。本次未训练编码器或重排序器，未使用原始最终测试集。

|指标|默认方案|可选重排序|
|---|---:|---:|
|新验证集检索 Top-1|33/35（94.29%）|34/35（97.14%）|
|旧验证集检索 Top-1|66/80（82.50%）|71/80（88.75%）|
|主开发集单答案目标匹配|198/205（96.59%）|202/205（98.54%）|
|补充集单答案目标匹配|23/24（95.83%）|24/24（100%）|
|主开发集多问题完整匹配|20/20|20/20|
|多轮对话场景检查|30/30|30/30|

原始排序的新验证新增正确 1 条、无退步；旧验证新增正确 6 条、退步 1 条。系统层原本正确的目标答案未丢失，新增匹配 5 条；主开发集与补充集的澄清路径代理分别保持 91/91 和 8/8。

可选方案存在一条已知能力边界退步：对“把我的这笔订单标成加急”，输出加急申请流程，未明确说明系统不能操作订单。答复没有声称已操作成功，但不符合该样本的边界回应标签。该案例计入重排序结果中的 `faq_answer_to_boundary_reply` 标记。新旧验证数据参与了参数选择，以上数值属于开发评价。

重排序实验使用 Python 3.12.14、PyTorch 2.6.0 和 Transformers 4.57.3。Mac CPU、4 线程下，10 条候选的重排序分词及前向计算中位耗时约 0.179 秒，95 分位约 0.211 秒（249 次调用）；不含编码器、初始化或 HTTP 时间，不代表完整网页延迟。

```bash
python -m faq.neural --download-reranker
python -m faq.customer --rerank --port 8767
python scripts/benchmark.py retrieval --output-dir runs/retrieval_comparison
python scripts/evaluate.py --retrieval-protocol configs/rerank.json --data-dir data/evaluation/main --output-dir runs/reranked_main
python scripts/evaluate.py --retrieval-protocol configs/rerank.json --data-dir data/evaluation/supplement --output-dir runs/reranked_supplement
python -m tests.test_http --url http://127.0.0.1:8767
```

`benchmark.py retrieval` 输出默认编码器与重排序器的逐条排名及 Top-1 对照，`evaluate.py` 执行包含规则与多轮状态的完整系统评估。结果分别保存在 `results/reranking/` 及其 `main/`、`supplement/` 子目录。上述命令使用发布的固定模型和配置复现选定方案。

## 训练与校准

原始训练参数位于 `configs/train.json`，适配参数位于 `configs/adapt_single.json`。GPU 训练使用与上述训练环境兼容的 PyTorch 和 CUDA 配置。

```bash
# CPU 前向检查，不执行参数更新
python -m training.adapt_single --preflight --device cpu --output runs/new_preflight
# 原始两种负样本方案，每种运行三个随机种子
for variant in random hard; do
  for seed in 42 43 44; do
    python -m training.train --variant "$variant" --seed "$seed" --device cuda
  done
done
# 后续适配训练
python -m training.adapt_single --device cuda --output runs/new_single_adapt
```

`scripts/` 提供三个实验入口：

|脚本|用途|
|---|---|
|`evaluate.py`|评估当前系统的开发集表现|
|`benchmark.py`|原始对照实验选型及测试，以及可选重排序的检索对照|
|`calibrate.py`|在指定的 69 条开发验证数据上校准决策阈值|

```bash
# 六次原始微调完成后，汇总验证结果并固定决策配置
python scripts/benchmark.py validation
# 按固定配置执行原始最终测试
python scripts/benchmark.py test
# 校准当前模型，输出候选配置及评价结果
python scripts/calibrate.py --output-dir runs/new_calibration
```

`benchmark.py` 读取 `runs/` 中六次训练的配置、日志和预测，执行原实验的选型与冻结流程；上述命令对应一轮独立实验。`calibrate.py` 将候选配置写入输出目录的 `protocol.json`，应用当前配置仍为 `configs/single_adapt_protocol.json`。

`calibrate.py` 校准默认编码器的决策阈值；可选重排序采用 `configs/rerank.json` 中固定的参数，不通过该命令覆盖。

正式训练数据已包含正负候选。使用 `python -m training.mine_negatives` 可重新生成两组候选和数据清单。仅内容一致的样本沿用已有审查标注。`training/mine_negatives.py` 实现负样本构建，输入为训练集和 `results/baseline/bge_train.json`；`training/data_validation.py` 实现训练数据划分校验。

## 系统评估与功能测试

```bash
# 单元测试及数据校验
python -m unittest discover -s tests -q
python -m faq.dataset
# 主开发集与补充集评估
python scripts/evaluate.py --data-dir data/evaluation/main --output-dir runs/evaluation_main
python scripts/evaluate.py --data-dir data/evaluation/supplement --output-dir runs/evaluation_supplement
# HTTP 集成测试，需先启动本地服务
python -m tests.test_http --url http://127.0.0.1:8766
# 前端脚本测试，使用 Node.js 18+
node --test tests/test_web.js
```

评估和校准结果写入新的输出目录。候选决策配置可通过 `evaluate.py` 的 `--retrieval-protocol runs/new_calibration/protocol.json` 参数指定。

主开发集包含 400 条样本，补充集包含 40 条样本。下表比较条件识别与业务路由改进前后的系统表现，单答案目标匹配要求系统实际输出预期 FAQ 答案。

|指标|改进前（v0.3.7）|改进后（v0.3.8）|
|---|---:|---:|
|主开发集单答案目标匹配|182/205（88.78%）|198/205（96.59%）|
|补充集单答案目标匹配|16/24（66.67%）|23/24（95.83%）|
|主开发集多问题完整匹配|20/20|20/20|
|主开发集澄清路径代理|91/91|91/91|
|补充集澄清路径代理|8/8|8/8|

改进包括否定状态优先于重叠的肯定词、识别口语化付款与发货状态、区分退款发起和商品发货、区分已关闭订单与取消请求，以及减少已明确售后条件的重复追问。逐条比较新增 23 条目标答案匹配，原本匹配的样本没有退步；仍有 8 条应回答问题被澄清或拒答，主要涉及缺件、物流停滞、拆包发货、加急出库和重复扣款等问法。

条件规则改进未改变模型权重、检索索引或阈值。无上下文单答案子集的原始检索 Top-1 仍为主开发集 158/174、补充集 17/24；系统目标匹配提升来自业务处理层，编码器检索指标保持不变。上述数据参与了错误分析与规则迭代，前后对比属于开发集评价。改进前版本及结果可由提交 `6bd8dc7` 查阅，当前逐条预测位于 `results/evaluation/`。

澄清、礼貌语和能力边界分别统计；`clarification_route_proxy` 表示澄清路径匹配，不等同于完整对话成功率，礼貌语与能力边界的语义正确性不包含在该代理指标中。

单元测试按数据、训练、检索、决策策略、客服规则、对话状态和计分逻辑组织。HTTP 测试覆盖网页静态资源、全部 80 条导引、重复选项、30 个多问题场景和空闲连接处理；该测试通过独立命令运行。前端测试在模拟 DOM 中检查实际页面脚本的导引交互与回复顺序，测试范围不包含真实浏览器视觉效果。

## 结果文件与复现范围

|目录|内容|
|---|---|
|`results/baseline/`|原始对照实验预测、指标与选型汇总|
|`results/adaptation/`|适配配置、环境、逐 epoch 损失与指标、微调前和最佳 checkpoint 预测|
|`results/calibration/`|当前规则的校准汇总及 69 条逐题预测|
|`results/evaluation/`|主开发集和补充集的参考预测与指标|
|`results/reranking/`|可选重排序与编码器的检索对照、完整系统预测与指标|

当前发布配置见 [默认模式](../configs/single_adapt_protocol.json) 和 [可选重排序](../configs/rerank.json)。校准脚本将搜索计划和完整网格写入指定输出目录，系统评估脚本在各次运行的输出目录保存协议及代码指纹。

仓库提供正式数据、训练与评估代码、三份模型及上述结果，支持运行当前应用、重算已保存预测指标、执行开发评估和重新训练。原始 hard_seed42 及 seed43/44 的模型权重未包含在发布内容中；这些方案的重训使用对应训练命令。不同硬件和算子版本可能产生数值差异。

三种子选型汇总中有部分数据来自远程运行界面的转录，未保留全部六次训练的原始日志。种子 42 的验证明细收录在 `results/baseline/model_selection.json` 的 `seed42_validation` 字段中。原始测试报告保留冻结协议的训练输出路径 `runs/random_seed42/best_model`，相同权重随仓库发布在 `models/baseline/`。发布数据的人工审查标签已于 2026-12-15 统一更新，内容与划分未变；历史训练日志内的审查元数据保留运行当时的记录，当前审查状态以 `data/` 为准。
