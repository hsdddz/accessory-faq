# 配件小站 FAQ 客服

《深度学习实践》进阶题 4，苏鸣谦（PB24061355）。系统使用 BGE 中文语义检索、业务条件澄清和多问题会话管理，回答 80 条固定 FAQ，提供聊天网页、问题导引、帮助与可重复选择的选项。

## 快速启动

需要 Python 3.11，CPU 即可运行。**三份模型权重直接包含在 `models/` 中**，克隆仓库后不需要额外下载模型，也不需要 Git LFS。

```bash
git clone --depth 1 https://github.com/hsdddz/accessory-faq.git
cd accessory-faq
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m faq.customer --port 8766
```

浏览器打开 <http://127.0.0.1:8766/>，保持终端运行。Windows 可用 `py -3.11 -m venv .venv` 创建环境，使用 `.venv\Scripts\Activate.ps1` 激活。

使用 Conda 时，运行 `conda env create -f environment.yml` 和 `conda activate accessory-faq`，然后执行同一启动命令。Linux 仅使用 CPU 时，可在安装 requirements.txt 前执行 `python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu`。

## 项目结构

```text
faq/                 检索、客服规则、会话状态与 HTTP 服务
web/                 聊天网页
training/            训练、负样本构建与划分校验
scripts/             评估、复现、网页检查与报告生成
tests/              自动化测试
configs/             训练参数与当前模型决策协议
data/
  baseline/          原始对照实验的数据
  adaptation/        后续微调的数据及当前知识库
  evaluation/        main、supplement、dialogues 三组开发用例
models/
  base/              原始 BGE
  baseline/          普通负样本 seed42，后续微调的初始化模型
  adapted/           当前客服使用的微调模型
results/             baseline、adaptation、calibration、evaluation 的保存结果
docs/                数据、实验、来源和演示说明
reports/             课程报告正文、Word、PDF 与图表
runs/                本机运行新产生的结果，不提交到 Git
```

## 检查与复现

[独立环境验证已通过](https://github.com/hsdddz/accessory-faq/actions/runs/49459173801)：直接使用 Git 仓库中的模型，98 项测试、400+40 开发回归、80 条导引、30 个对话场景及训练入口 CPU 前向检查通过，未执行 GPU 重训。

```bash
# 校验仓库模型、正式数据、单元测试与已保存的实验指标
python scripts/reproduce.py
# 重新运行 400+40 条开发回归；输出目录须为新目录
python scripts/reproduce.py --development --output-dir runs/reproduced
# CPU 前向检查训练输入，不更新模型参数
python -m training.adapt_single --preflight --device cpu --output runs/preflight
# 网页启动后检查 80 条导引与 30 个多问题场景
python scripts/check_multi_reviewed.py --output runs/http_check.json
```

安装 Node.js 后可运行 `node scripts/check_customer_guide_dom.js` 与 `node scripts/check_customer_reply_order.js`。GitHub 的 [CPU reproduction 工作流](https://github.com/hsdddz/accessory-faq/actions/workflows/reproduce.yml) 从干净仓库检出代码和模型，在独立 Linux 环境安装依赖后执行这些检查。最近的验证记录保存于 `results/verification.json`。

模型校验表在 `models/checksums.json`。日常启动也会检查当前模型、tokenizer 与知识库指纹。正式数据保持原始字节；草稿、审查工作表和重复开发快照不属于复现依赖。

## 实验结果

|原始测试模型|Top-1（80 条可回答问题）|MRR|
|---|---:|---:|
|TF-IDF|31.25%|0.4458|
|原始 BGE|66.25%|0.7882|
|普通负样本 seed42|67.50%|0.8028|
|困难负样本 seed42|73.75%|0.8406|

普通负样本方案由验证集选定。后续适配在 35 条开发验证问题上从 31 条提高到 33 条，不作为新的独立测试成绩。网页的导引点击直接查知识库，不计入神经检索准确率。

可复现范围为当前应用、保存预测的统计、开发回归及从正式数据开始的训练流程。仓库提供上面列明的三份权重；原始 hard_seed42 和 seed43/44 的完整权重及全部训练日志未接收，需要按 [实验说明](docs/experiments.md) 重训。不同硬件重训不保证权重逐字节相同。

## 文档与报告

- [数据说明](docs/data.md)：文件用途、划分和评价边界。
- [实验说明](docs/experiments.md)：训练命令、模型选择与结果文件。
- [来源说明](docs/attribution.md)：预训练模型、数据与 AI 辅助范围。
- [报告正文](reports/report.md)，Word/PDF 在同一 `reports/` 目录。
- [演示脚本](docs/demo.md)：约 90 秒的实际操作录屏流程，视频另行提供。

数据为 AI 辅助编写的合成数据，部分经人工审查，不包含真实订单和客户记录。系统不连接真实支付或售后接口。模型的 MIT 许可保留于各模型目录及 `third_party/BGE_LICENSE`。

重新生成报告：安装 `requirements-report.txt`，依次运行 `python scripts/build_figures.py`、`python scripts/build_report.py`；字体可改为本机可用中文字体，导出 PDF 后检查排版。
