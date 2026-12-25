# 看到误判后再试一次

首轮整批推理对原文的逐字引用通过了八项检查，但 C02、C03 和 C08 都被归入 DECODE。第二轮逐条输出起初同样将 C03 判为 DECODE。看到这些失误后，我在原提示末尾增加一组要求模型先区分数据来源、再核对分类条件的说明，见 [evidence.txt](evidence.txt)。

这次仍使用第一轮的同一批八条记录、原始顺序、整批方式和采样参数，启动新进程后只运行一次。评分脚本和原工单不变。模型看不到参考答案。完整输入和输出都将保留，交付未通过时只报告失败。在本次试验中调整过提示词，结果只能描述这八条样本，不是对新样本的预测，也不与原来预设的两轮混合计分。

这次补测单独保存在 runs/her10-evidence 下，只作进一步研究，不会覆盖工作簿或两轮原始结果。在完成 README 里的准备步骤后，运行以下命令可以在全新目录复现。

```powershell
$node = (Get-Command node.exe).Source
python -I -B -X utf8 run.py --node $node --run her10-trial --evidence
python -I -B -X utf8 verify_trial.py her10-trial
```
