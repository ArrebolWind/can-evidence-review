# 针对实测语法错误的单次重试

补测时模型在数组的最后一个对象和闭合方括号之间多写了一个引号。HTTP 返回 200，模型完成标志为 stop，宿主仍然无法解析 JSON，第 801 列报错。没有交付文件，没有对残片评分，也没有修改原始文本。

接下来只做一次单独的重试。启动器先核对补测错误和原始文本，确认 JSON 确实无法解析，再提交原始八条工单和完全相同的提示词。唯一的请求变化是增加 JSON Schema，限定八个对象以及 id、label、quote、next 四个字符串字段。不提供参考分类、引文选项或现成的 ID。模型仍然要独立选择分类并摘录引文。若该次返回仍有错误，将保留失败，停止重试。

本次重试只验证这种具体失败是否可以通过输出结构约束恢复。它属于事后探索。两次探索都不会替换前两轮工作簿和成绩。要单独复现对原始失败的重试，先完成 README 中的依赖准备，再在同一目录执行以下命令。

```powershell
$node = (Get-Command node.exe).Source
python -I -B -X utf8 run.py --node $node --run her10-retry-example --retry-structure
python -I -B -X utf8 verify_retry.py her10-retry-example
```
