# 配件小站 FAQ 客服

《深度学习实践》进阶题 4，苏鸣谦（PB24061355）。使用 BGE 中文语义检索、业务条件澄清和多问题会话管理回答固定知识库中的 80 条 FAQ，提供聊天网页、问题导引、帮助与可重复选择的选项。

## 从零运行

需要 Python 3.11（推荐），网页推理只需 CPU。首次安装依赖和模型需要联网，之后可离线使用。

```bash
git clone https://github.com/hsdddz/accessory-faq.git
cd accessory-faq
python3.11 -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell 改用：.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python tools/model_assets.py install
python -m faq.customer --port 8766
```

浏览器打开 <http://127.0.0.1:8766/>。保持终端运行。仅体验 Demo 时，模型安装命令可加 `--model faq-single-adapt-seed42`；完整测试和训练复现需要三份模型。

也可在本目录使用 Conda：`conda env create -f environment.yml`，然后 `conda activate accessory-faq`。Windows 的 `python3.11` 命令可换为已安装的 `py -3.11`。

Linux 仅用 CPU 时，可先执行 `python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu`，再安装 requirements.txt，避免下载 CUDA 运行库。GPU 重训环境和命令见 [实验说明](docs/EXPERIMENTS.md)。

## 验证与复现

已通过 [GitHub 独立环境验证](https://github.com/hsdddz/accessory-faq/actions/runs/49318411858)：从仓库检出源码，安装 CPU 依赖并下载公开模型；98 项单元测试、400+40 开发回归、80 条导引、30 个多轮场景、页面脚本及训练入口前向检查通过。此次未执行 GPU 重训。

```bash
# 校验三份模型、数据和训练输入；执行单元测试；重算已保存实验指标
python tools/reproduce.py
# 再运行 400+40 条开发回归，输出目录须为新目录
python tools/reproduce.py --development --output-dir outputs/reproduced
# 网页启动后，检查导引与多问题 HTTP 交互
python tools/check_multi_reviewed.py --output outputs/current_http_check.json
```

安装 Node.js 后还能运行两项页面脚本检查：`node tools/check_customer_guide_dom.js` 和 `node tools/check_customer_reply_order.js`。GitHub Actions 中的 **CPU reproduction** 工作流从仓库检出源码，在新建 Linux 环境安装依赖并从公开 Release 下载模型，再执行同样检查。

模型下载由 `configs/model_assets.json` 固定 Release 标签、压缩包和每个文件的 SHA-256，不下载浮动的 latest 权重。离线部署可先下载 Release 的三个 tar.gz，然后执行 `python tools/model_assets.py install --from-dir /path/to/assets`。已存在但校验失败的模型不会被静默覆盖。

## 项目结构

|目录|用途|
|---|---|
|`faq/`、`web/`|检索、规则、会话状态、HTTP 服务和网页|
|`training/`、`configs/`|对照训练、后续适配和冻结配置|
|`data/`|知识库、冻结划分、开发用例与必要元数据|
|`models/`|下载后恢复的三份权重，存于 Release，不进入 Git 历史|
|`tests/`、`tools/`|测试、评估、模型恢复与复现入口|
|`outputs/`|已保存预测、关键日志和指标证据|
|`docs/`、`deliverables/`|说明、录屏脚本、图表和课程报告|

## 实验结果与范围

|原始测试模型|Top-1（80 条可回答问题）|MRR|
|---|---:|---:|
|TF-IDF|31.25%|0.4458|
|原始 BGE|66.25%|0.7882|
|普通负样本 seed42|67.50%|0.8028|
|困难负样本 seed42|73.75%|0.8406|

普通负样本方案由验证集选定；原始阈值策略在全部 104 条测试中直接回答 41 条，其中 35 条正确。后续单问题适配在 35 条开发验证问题上从 31 条提高到 33 条，不能当作新的独立测试成绩。导引点击直接查知识库，不计入神经检索准确率。

可复现内容包括当前应用、保存预测的统计、开发回归及从已发布正式数据开始的训练流程。语料编写、人工审查工作表与历次开发快照不属于复现依赖。三份实际提供的权重为原始 BGE、普通负样本 seed42 和当前适配模型。原始其他种子的完整 checkpoint 与训练日志未全部接收，未伪装为已经发布；需要重训时按实验说明执行。跨平台重训不保证权重逐字节相同。

数据为 AI 辅助编写的合成数据，部分经人工审查；没有真实订单与客户信息，不连接真实支付或售后接口。数据来源、评价口径和 AI 辅助范围分别见 [数据说明](docs/DATASET.md)、[实验说明](docs/EXPERIMENTS.md)、[来源说明](docs/ATTRIBUTION.md)。BGE 的 MIT 许可保留于 `third_party/BGE_LICENSE` 及模型附件。

## 报告与演示

课程报告在 `deliverables/`，可编辑正文为 `docs/REPORT.md`；[演示脚本](docs/DEMO_SCRIPT.md) 按约 90 秒设计。实际录屏视频另行补充。

重新生成图表和 Word：安装 `requirements-report.txt`，依次运行 `python tools/build_figures.py`、`python tools/build_report.py`。字体使用 Songti SC / Heiti SC，可改为本机可用中文字体；导出 PDF 后逐页检查排版。

`python tools/package_project.py` 生成源码包；加 `--include-models` 生成恢复模型后的完整离线包。开发历史已移到项目外归档，仓库运行不依赖归档或开发者电脑的绝对路径。
