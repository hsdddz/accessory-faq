# 配件小站 FAQ 客服

《深度学习实践》进阶题 4：简易购物自动问答系统

作者：苏鸣谦（PB24061355）

面向数码配件店铺的 FAQ 问答系统，以 80 条知识库条目为依据，结合 BGE 中文语义检索、业务条件澄清和会话管理提供客服答复。

## 功能与方法

- **语义检索**：对用户问题和标准问题编码，通过相似度检索 FAQ；结合分数阈值与分差决定回答、澄清或拒答。
- **可选重排序**：使用 BGE 重排序器复核前 10 条候选，默认关闭；保留原方案已直接给出的答案。
- **条件澄清**：根据现货或预售、付款状态等条件追问，匹配适用的业务规则。
- **对话管理**：支持多个问题、条件补充与纠正，以及历史选项的重复选择。
- **网页交互**：支持自由输入、八类业务的问题导引、帮助、礼貌语与投诉回应。

答案来自固定知识库，系统不连接真实订单、支付或售后接口。

## 快速启动

推荐使用 Python 3.11。仓库包含原始、微调和适配三份编码器权重。默认网页在 CPU 上运行，安装依赖后即可启动，无需训练或额外下载模型。

```bash
git clone --depth 1 https://github.com/hsdddz/accessory-faq.git
cd accessory-faq
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m faq.customer --port 8766
```

服务地址：<http://127.0.0.1:8766/>。

Windows 环境使用 `py -3.11 -m venv .venv` 创建环境，使用 `.venv\Scripts\Activate.ps1` 激活。Conda 环境通过 `conda env create -f environment.yml` 创建，再执行 `conda activate accessory-faq`。

Linux CPU 环境可在安装依赖前执行：

```bash
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
```

## 可选重排序

默认启动仅使用仓库中的编码器。重排序模型约 1.1 GB，首次使用时单独下载并校验文件指纹，无需 GPU：

```bash
python -m faq.neural --download-reranker
python -m faq.customer --rerank --port 8767
```

上述命令默认从 ModelScope 下载固定版本；可追加 `--source huggingface` 使用官方 Hugging Face 源。下载命令会创建本地目录 `models/reranker/`；该目录不受 Git 跟踪，因此 GitHub 文件列表中不包含它。可选网页地址为 <http://127.0.0.1:8767/>，默认方案仍可通过 8766 端口独立运行。

重排序配置位于 `configs/rerank.json`，检索与完整系统的对照结果见下文。

## 项目结构

```text
faq/                 检索、业务规则、会话管理、评价指标与 HTTP 服务
web/                 聊天页面、样式与交互脚本
training/            模型训练、负样本构建与数据划分校验
scripts/             系统评估、对照实验与阈值校准
tests/               单元测试、HTTP 集成测试与前端测试
configs/             训练参数与模型决策配置
data/
  baseline/          原始对照实验数据
  adaptation/        后续微调数据及当前知识库
  evaluation/        主开发集、补充集与多轮对话用例
models/
  base/              原始 BGE 模型
  baseline/          普通负样本 seed42 微调模型
  adapted/           当前客服模型
  reranker/          可选重排序模型，按需下载，不随 Git 分发
results/             预测结果、训练日志与评价指标
docs/                数据、实验与来源说明
```

## 实验结果

原始最终测试集包含 104 条问题，下表的检索指标在其中 80 条可回答问题上计算。

|模型|Top-1|MRR|
|---|---:|---:|
|TF-IDF|31.25%|0.4458|
|原始 BGE|66.25%|0.7882|
|普通负样本 seed42|67.50%|0.8028|
|困难负样本 seed42|73.75%|0.8406|

普通负样本方案依据三种子平均验证 MRR 选定，seed42 为预先固定的代表模型。后续适配在 35 条新开发验证问题上的 Top-1 从 31/35 提高至 33/35，旧验证集从 65/80 提高至 66/80。

当前系统在主开发集的单答案目标匹配为 198/205（96.59%），补充集为 23/24（95.83%）。该指标包含业务规则与条件澄清，不等同于模型检索 Top-1；条件识别改进前后的比较见 [实验说明](docs/experiments.md)。

|开发评价指标|默认方案|可选重排序|
|---|---:|---:|
|新验证集检索 Top-1|33/35|34/35|
|旧验证集检索 Top-1|66/80|71/80|
|主开发集单答案目标匹配|198/205|202/205|
|补充集单答案目标匹配|23/24|24/24|

错误分析显示，重排序增加了 5 条正确的最终目标答案，同时新增 1 条操作请求的边界回应错误：对“把我的这笔订单标成加急”返回了政策说明，未明确说明系统不能执行订单操作。

数据为 AI 辅助编写、经人工审查确认的合成数据。后续开发集参与系统迭代，其结果用于开发评估；导引点击直接查询知识库，不计入语义检索准确率。

## 测试与评估

[原始测试报告](results/baseline/test_report.json)记录四组检索结果。[默认客服](results/evaluation/main/summary.json)与[可选重排序](results/reranking/main/summary.json)分别保留开发集指标及逐条预测。[实验说明](docs/experiments.md#阈值校准与规则版本)列出规则更新前后的校准结果。

```bash
# 单元测试
python -m unittest discover -s tests -q
# 当前系统开发集评估
python scripts/evaluate.py --data-dir data/evaluation/main --output-dir runs/evaluation_main
python scripts/evaluate.py --data-dir data/evaluation/supplement --output-dir runs/evaluation_supplement
# 可选重排序的检索对照与完整系统评估（需先下载模型）
python scripts/benchmark.py retrieval --output-dir runs/retrieval_comparison
python scripts/evaluate.py --retrieval-protocol configs/rerank.json --data-dir data/evaluation/main --output-dir runs/reranked_main
python scripts/evaluate.py --retrieval-protocol configs/rerank.json --data-dir data/evaluation/supplement --output-dir runs/reranked_supplement
# HTTP 集成测试（需先启动服务）
python -m tests.test_http --url http://127.0.0.1:8766
# 前端脚本测试（Node.js 18+）
node --test tests/test_web.js
```

单元测试覆盖数据、训练、检索、策略、客服规则、对话与计分逻辑；HTTP 测试覆盖页面资源、导引、多轮交互及连接处理；前端测试在模拟 DOM 中执行实际页面脚本。默认单元测试发现过程跳过 HTTP 测试。

各次评估写入 `runs/` 下的独立目录，仓库中的 `results/` 保存参考结果。

## 技术文档

- [数据说明](docs/data.md)：数据组成、划分方法与评价范围。
- [实验说明](docs/experiments.md)：环境、训练、模型选择、评估与结果文件。
- [模型说明](models/README.md)：默认模型、可选重排序模型及安装配置。
- [来源说明](docs/attribution.md)：预训练模型、第三方依赖及 AI 辅助范围。
