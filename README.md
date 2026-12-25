# 同题不同因，CAN 台架工单复核

“偶发 CAN 超时”可能来自离线回放，也可能只是一张还没有原始抓包的告警截图。这套流程让复核人员把同题的两份记录放在一起对照，看看模型引用了哪一句，又建议核对什么。样本为 8 条原创合成工单，不含实车日志。全程不连接硬件。

解压后可直接打开[独立图文演示](release/CAN-demo.html)。七幅实际工作簿画面都在文件内，无需联网、运行脚本或安装模型。也可阅读[带原始记录链接的演示](WALKTHROUGH.md)、[工单复核工作簿](outputs/her10-can/CAN-review.xlsx)与 [HER Hack-Astron #10 官方赛题](https://github.com/XHToken/spark-ace-harness/issues/7)。

如只核对这次交付，使用 Python 3.11 以上版本在解压目录执行 `python -I -B -X utf8 verify.py her10-can`。它会比对八条工单、两轮可见回复、评分、复核表与工作簿中的实际单元格。保留原始文件的编码和换行以核对 SHA-256。

另附[参赛者本人对 C03 的复核](provenance/C03-human-review.md)。这条意见没有写回原始工作簿。事后补测在 JSON 数组结尾出现了语法错误，随后仅用输出结构约束[重试一次](retry.md)。运行 `python -I -B -X utf8 verify_retry.py her10-retry` 可独立复核失败位置、两次请求之间的差异及实际重试结果，不会调用模型。

## 先看结果，再试一条

打开 `outputs/her10-can/CAN-review.xlsx` 的“工单复核”页。在 C05 和 C06 这两行看原始记录、模型分类和引文，再到 J 列选择自己的判断。改动只反映在 K 列复核状态和表头计数，保留原始模型分类。“逐条评分”把原始输出与预先写下的参考答案比较。“运行记录”给出 C06 的请求结果与 Harness 回读证据。

不使用 Excel 时，可直接打开同目录的 `review.md` 和 `predictions.json`。前者由 Harness 调用的结构化技能生成，后者保留模型原始字段。各轮可见回答与每次请求保存在 `runs/her10-can/`，`evaluation.json` 给出单条评分与整体计数。涉及判断或转交的地方均需人工核对。

## 执行边界

| 步骤 | 组件 | 可查证的记录 |
| --- | --- | --- |
| 准备 | 原始工单、提示词与独立评分标准 | cases.json、prompt.txt、protocol.md、gold.json |
| 调用 | Node.js 受控宿主调用官方 createEdgeModelGateway，再转发至仅监听回环地址的本机 llama.cpp | setup.json、machine.json、各轮的 request.json 和 response.json |
| 分类 | Spark-X2.6-1.7B Q4_K_M 选择标签和引文，生成下一步核对项 | 各请求 response.json 的 content 字段为未改写的可见回复 |
| 交付 | 官方 StructuredSkillExecutor 调用固定的 Python 工单技能，只允许在本次输出目录新建两个文件 | status.json 内有技能结果和允许写入的路径 |
| 验收 | 官方 registerArtifactTool 和 registerDeliveryGate 核对文件位置、大小和结构。独立脚本检查内容 | review-receipt.json、evaluation.json、xlsx-receipt.json |

宿主直接加载上游代码中这四个模块，未改写上游源码。没有启动工作台或通用 Agent，也没有给模型执行命令、网络检索、读取磁盘或控制设备的工具。模型只接收工单、提示和由原文自动拆出的引文选项。哈希用于核对输入是否变化。参考分类只在事后验收使用。

## 在 Windows x64 复现

需要 Python 3.12 或更高版本、Node.js 24.11 或更高版本。示例使用 Windows 11、Node.js 24.24.0、Python 3.12.16。请使用普通用户终端。在解压目录下执行，避免使用系统级安装。模型和依赖均写入当前项目的子目录。

1. 先读 [固定版本的模型卡](https://huggingface.co/XHToken/Spark-X2.6-1.7B-GGUF/blob/547ea7e236a6021ff027eab8e393f1bc38b6de81/README.md) 和 [Harness 官方指南](https://github.com/XHToken/spark-ace-harness/blob/241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6/README.zh-CN.md)。模型为 1,768,720,512 字节，配套运行时下载共 32,259,761 字节。预留约 3 GB 磁盘和至少 4.5 GiB 可用内存。先检查已有缓存。如果已有同一文件，可复制到 `models/Spark-X2.6-1.7B-Q4_K_M.gguf`，脚本会检查后复用。
2. 确认上述大小并接受下载后，执行以下命令。第一条只下载运行时，第二条只处理这一份权重。已有文件会先校验。模型下载限制为每秒 1,800 KiB，支持在服务端允许时续传。网络只用于下载公开资产。

```powershell
python -I -B -X utf8 prepare.py --download-runtime
python -I -B -X utf8 fetch_model.py
```

3. 接下来可以只在本机完成。以下先跑验证器测试，再启动真实模型。每次复现给一个新的运行名，保留之前的日志。启动器将子进程限制在两条逻辑线程，设为低于正常优先级，使用 CPU 版 llama.cpp 并关闭 GPU 分层、网页和多模态加载。模型服务只使用临时本机回环端口，结束后关闭。控制台中的拒交记录应保留。

```powershell
$env:HER_PYTHON = (Get-Command python.exe).Source
$node = (Get-Command node.exe).Source
node --test --test-concurrency=1 check.test.mjs harness.test.mjs
python -I -B -X utf8 run.py --node $node --run her10-rerun
node evaluate.mjs her10-rerun
python -I -B -X utf8 verify.py her10-rerun
```

4. 打开 `outputs/her10-rerun/review.md`。若两轮都被拒交，请检查 `runs/her10-rerun/batch/status.json` 和 `runs/her10-rerun/bounded/status.json`。不要手改模型回答冒充通过。若只想检查随附的原始交付件，运行 `python -I -B -X utf8 verify.py her10-can`，不需要网络、模型或 Node.js。

## 复核工作簿

上述可移植流程生成复核表、逐条预测和实测记录。附加的 Excel 工作簿由宿主使用 `@oai/artifact-tool` 生成，随后送回 Harness 做文件检查。该软件包未随作品分发。有可用的该工具环境时，在上一步完成后运行 `node presentation/book.mjs her10-rerun`，再运行 `python -I -B -X utf8 verify.py her10-rerun`。没有该包时，仍可独立复现实测分类、完整 Markdown 表和核验流程。

工作簿中的人工结论默认留空。所有自动评分针对预设的八条样本，没有实车结论。使用 Excel 时请另存个人复核副本，保留未修改的原始材料供校验。

## 版本和许可

- [Spark-X2.6-1.7B-GGUF](https://huggingface.co/XHToken/Spark-X2.6-1.7B-GGUF/tree/547ea7e236a6021ff027eab8e393f1bc38b6de81) 采用 Apache-2.0。Q4_K_M 文件 SHA-256 为 `7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7`。基础模型为 XHToken/Spark-X2.6-1.7B。
- `runs/her10-can/runtime.txt` 保留模型头部的原始字段。仓库名称使用 1.7B，通用元数据名为 Dense F32，大小标签为 2.0B。文件类型 15 对应 [llama.cpp 的 MOSTLY_Q4_K_M](https://github.com/ggml-org/llama.cpp/blob/b13368/include/llama.h)。本项目用仓库 ID、revision、文件名和 SHA-256 确认实际模型。可运行 `python -I -B gguf_audit.py` 复核。
- [SparkACEHarness](https://github.com/XHToken/spark-ace-harness/tree/241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6) 采用 Apache-2.0。只加载必要模块。解压时保留上游许可证及 NOTICE。依赖 fflate 0.8.3 采用 MIT，完整性值与上游 pnpm 锁一致。
- [llama.cpp b13368](https://github.com/ggml-org/llama.cpp/releases/tag/b13368) 使用 Windows CPU x64 官方构建，源代码采用 MIT。发布压缩包 SHA-256 为 `6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f`。作品包不含权重或可执行文件。
- 由 OpenAI Codex 协助设计合成工单、参考标签、调用程序、测试、复核表和图文演示。分类、引文和工单建议来自本机模型。没有用其他模型替换本地输出。
