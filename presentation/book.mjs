import assert from 'node:assert/strict'
import path from 'node:path'
import fs from 'node:fs/promises'
import {FileBlob,SpreadsheetFile,Workbook} from '@oai/artifact-tool'
import {base,loadJson,runLocations,delivery,sha} from '../harness.mjs'

const {trace,output}=runLocations(process.argv[2])
const preview=path.join(trace,'walkthrough')
await fs.mkdir(preview,{recursive:true})
const source=await loadJson(path.join(base,'cases.json'))
const gold=await loadJson(path.join(base,'gold.json'))
const [batch,single]=await loadJson(path.join(trace,'evaluation.json'))
const receipt=await loadJson(path.join(trace,'review-receipt.json'))
const setup=await loadJson(path.join(trace,'setup.json'))
const machine=await loadJson(path.join(trace,'machine.json'))
const chosen=receipt.arm==='bounded'?single:batch
const other=chosen===single?batch:single
const status=await loadJson(path.join(trace,chosen.name,'status.json'))
const example='C06'
const focus=source.find(row=>row.id===example)
const local=await loadJson(path.join(trace,chosen.name,chosen===single?example+'.response.json':'all.response.json'))
const raw=chosen===single?local.content:JSON.stringify(JSON.parse(local.content).find(r=>r.id===example))
const checked=chosen.checked
const sample=checked.report.find(r=>r.id===example)
const modelRows=await loadJson(path.join(output,'predictions.json'))
const file=path.join(output,'CAN-review.xlsx')
const publish=delivery(output,'把 8 条合成工单交付为可核对的 CAN 台架记录工作簿。')
const book=Workbook.create({defaultFont:'Helvetica Neue'})
const review=book.worksheets.add('工单复核')
const audit=book.worksheets.add('逐条评分')
const proof=book.worksheets.add('运行记录')
const theme={ink:'#132F41',sub:'#47596A',teal:'#046761',line:'#BDD3D5',band:'#D6EBEA',neutral:'#EEF4F6',input:'#FFF4CB',
  amber:{fill:'#FEF0CC',font:{bold:true,color:'#83460D'}},warn:{fill:'#FEE4DF',font:{bold:true,color:'#9E342B'}}}
const range=(s,addr)=>s.getRange(addr)
const val=(s,addr,v)=>{range(s,addr).values=[[v]]}
const formula=(s,addr,f)=>{range(s,addr).formulas=[[f]]}
const label=(s,addr,text)=>{val(s,addr,text);range(s,addr).format.font.bold=true}
const row=(s,n,values)=>{s.getRangeByIndexes(n-1,1,1,values.length).values=[values]}
const mark=(s,n)=>{val(s,'A'+n,'x');range(s,'A'+n).format.font.color='#CBD5DC'}
const native=(s,addr,name)=>{
  const tab=s.tables.add(addr,true,name)
  tab.style='TableStyleLight1'
  tab.showFilterButton=true
  tab.showBandedRows=false
}
const top=(s,title,widths,end,n)=>{
  s.showGridLines=false
  const active=range(s,'A1:'+end+n)
  active.format.font={name:'Helvetica Neue',size:10,color:theme.ink}
  active.format.verticalAlignment='center'
  active.format.rowHeightPx=24
  range(s,'A1:A'+n).format.columnWidth=2
  widths.forEach((w,i)=>{s.getRangeByIndexes(0,i+1,n,1).format.columnWidthPx=w})
  range(s,'A1').format.rowHeightPx=9
  range(s,'B2:'+end+'2').format.borders={bottom:{style:'thin',color:theme.line}}
  val(s,'B2',title)
  range(s,'B2').format.font={name:'Helvetica Neue',size:14,color:theme.ink,bold:true}
  range(s,'B2').format.rowHeightPx=33
  val(s,'B3',s.name)
  range(s,'B3').format.font.color=theme.teal
  range(s,'B4').format.rowHeightPx=9
}
const strip=(s,n,end)=>{
  const r=range(s,'B'+n+':'+end+n)
  r.format.fill=theme.band
  r.format.rowHeightPx=32
  r.format.font={name:'Helvetica Neue',size:10,bold:true,color:theme.ink}
  r.format.verticalAlignment='center'
  r.format.horizontalAlignment='center'
  mark(s,n)
}
const zone=(s,addr)=>{const r=range(s,addr);r.format.wrapText=true;r.format.verticalAlignment='center'}
const flag=(s,addr,exp,style=theme.amber)=>range(s,addr).conditionalFormats.addCustom(exp,style)
const kpis=(s,items)=>{
  range(s,'B5:K5').format.fill=theme.neutral
  range(s,'B5:K5').format.rowHeightPx=33
  for(const [col,dest,text,fx] of items){
    label(s,col+'5',text)
    range(s,col+'5').format.horizontalAlignment='center'
    formula(s,dest+'5',fx)
    const r=range(s,dest+'5')
    r.format.font={name:'Helvetica Neue',color:theme.teal,size:10,bold:true}
    r.format.fill='#DFEEEB'
    r.format.borders={right:{style:'medium',color:'#FFFFFF'}}
    r.format.horizontalAlignment='right'
    r.setNumberFormat('#,##0')
  }
  range(s,'A6').format.rowHeightPx=10
}
const note=(s,n,text)=>{
  val(s,'B'+n,text)
  range(s,'B'+n).format.font={name:'Helvetica Neue',size:10,italic:true,color:theme.sub}
  range(s,'B'+n).format.rowHeightPx=24
}
const fill=(s,col,fx)=>{formula(s,col+'8',fx);range(s,col+'8:'+col+'15').fillDown()}
const sentinel='未交付'
const strategy=chosen===single?'逐条约束':'整批直出'
const alt=other===batch?'整批直出':'逐条约束'
const reviewed=checked.report
top(review,'同题不同因，CAN 台架工单复核',[80,153,293,96,204,218,94,92,98,102,102],'L',19)
kpis(review,[
  ['B','C','工单数','=COUNTIFS(B8:B15,"<>")'],
  ['D','E','待人工复核','=COUNTIFS(K8:K15,"待复核")'],
  ['F','G','人工要求补证','=COUNTIFS(K8:K15,"待补证")'],
  ['H','I','引文待查','=COUNTIFS(H8:H15,"待查")'],
  ['J','K','人工改判','=COUNTIFS(K8:K15,"已改判")']
])
row(review,7,['工单','相同标题','原始记录',strategy,'Spark 引文','模型建议核对项','引文检查','先核什么','人工结论','复核状态',alt])
for(const [i,t] of source.entries()){
  const r=modelRows.find(x=>x.id===t.id)
  row(review,8+i,[t.id,t.subject,t.note,r.label,r.quote,r.next])
  val(review,'L'+(8+i),other.checked?.report.find(x=>x.id===t.id)?.label??sentinel)
}
fill(review,'H','=IF(OR(LEN(TRIM(F8))<4,ISERROR(FIND(F8,D8))),"待查","匹配")')
fill(review,'I','=IF(H8="待查","核引文",IF(OR(E8="REVIEW",L8="REVIEW"),"补证据",IF(AND(L8<>"未交付",E8<>L8),"核分歧","核分类")))')
fill(review,'K','=IF(J8="","待复核",IF(J8="REVIEW","待补证",IF(E8=J8,"已确认","已改判")))')
native(review,'B7:L15','CanReview')
strip(review,7,'L')
zone(review,'B8:L15')
range(review,'B8:L15').format.rowHeightPx=88
for(const n of [10,11,14,15])range(review,'B'+n+':L'+n).format.fill='#F2F7F8'
for(const col of ['B','E','H','I','J','K','L'])range(review,col+'8:'+col+'15').format.horizontalAlignment='center'
range(review,'E8:E15').format.font.bold=true
range(review,'J8:J15').format.fill=theme.input
range(review,'J8:J15').dataValidation={rule:{type:'list',values:['REVIEW','BUS','VIEW','DECODE']}}
flag(review,'H8:H15','=H8="待查"',theme.warn)
flag(review,'I8:I15','=I8="补证据"')
flag(review,'I8:I15','=I8="核分歧"',theme.warn)
flag(review,'L8:L15','=AND(L8<>"未交付",L8<>E8)',theme.warn)
flag(review,'K8:K15','=K8="待补证"')
flag(review,'K8:K15','=K8="已改判"',theme.warn)
range(review,'A16').format.rowHeightPx=10
note(review,17,'BUS 表示实机目标帧中断。VIEW 表示显示或回放异常。DECODE 表示字段解释不符。REVIEW 表示需要补充证据。')
note(review,18,'请对照原文选择人工结论。E 列为交付意见，L 列供对照。引文匹配只说明原文包含这段文字。')
note(review,19,'来源为八条原创合成工单与本地 Spark-X2.6-1.7B 输出。当前交付采用'+strategy+'。')

top(audit,'模型分流与预设答案对照',[82,156,105,104,108,105,100,104,100,295],'K',22)
kpis(audit,[
  ['B','C','分类命中','=COUNTIFS(H8:H15,"一致")'],
  ['D','E','同题命中对数','=COUNTIFS(I8:I15,"双中")/2'],
  ['F','G','引文匹配','=COUNTIFS(\'工单复核\'!H8:H15,"匹配")'],
  ['H','I','补证漏判','=COUNTIFS(J8:J15,"漏判")'],
  ['J','K','有效工单','=COUNTIFS(B8:B15,"<>")']
])
row(audit,7,['工单','同题分组','参考分类',alt,strategy,'对照组结果','交付组结果','同题配对','补证识别','预设分类依据'])
for(const [i,t] of source.entries()) {
  row(audit,i+8,[t.id,t.subject,gold[t.id][0]])
  val(audit,'K'+(i+8),gold[t.id][1])
}
fill(audit,'E',"=VLOOKUP(B8,'工单复核'!$B$8:$L$15,11,FALSE)")
fill(audit,'F','=VLOOKUP(B8,\'工单复核\'!$B$8:$K$15,4,FALSE)')
fill(audit,'G','=IF(E8="未交付","未交付",IF(E8=D8,"一致","不同"))')
fill(audit,'H','=IF(F8=D8,"一致","不同")')
fill(audit,'I','=IF(COUNTIFS($C$8:$C$15,C8,$H$8:$H$15,"一致")=2,"双中","需核对")')
fill(audit,'J','=IF(D8="REVIEW",IF(F8="REVIEW","已识别","漏判"),"")')
native(audit,'B7:K15','CanAudit')
strip(audit,7,'K')
zone(audit,'B8:K15')
range(audit,'B8:K15').format.rowHeightPx=53
range(audit,'D8:J15').format.horizontalAlignment='center'
for(const n of [10,11,14,15])range(audit,'B'+n+':K'+n).format.fill='#F2F7F8'
flag(audit,'G8:H15','=G8="不同"',theme.warn)
flag(audit,'G8:G15','=G8="未交付"')
flag(audit,'I8:I15','=I8="需核对"')
flag(audit,'J8:J15','=J8="漏判"',theme.warn)
range(audit,'A16').format.rowHeightPx=12
row(audit,17,['策略','本机请求数','请求耗时 (秒)','流程耗时 (秒)','可评分数','分类命中','同题命中对','引文匹配','补证漏判','验收说明'])
strip(audit,17,'K')
for(const [i,a] of [other,chosen].entries()) {
  const n=18+i, v=a.checked
  row(audit,n,[i===0?alt:strategy,a.requests,a.requestMs/1000,a.wallMs/1000])
  const reason= a.name==='batch'?'初次整批请求，要求直接返回数组。':'一次一条。引文从自动拆分的原文中选择。'
  val(audit,'K'+n,v?reason:'未交付。详见原始回复和检查记录。')
  if (i===1){
    for(const [col,at] of [['F','K5'],['G','C5'],['H','E5'],['I','G5'],['J','I5']])formula(audit,col+n,'='+at)
  } else if (v) {
    formula(audit,'F18','=COUNTIFS(G8:G15,"<>")')
    formula(audit,'G18','=COUNTIFS(G8:G15,"一致")')
    val(audit,'H18',v.pairsCorrect)
    val(audit,'I18',v.evidenceMatched)
    formula(audit,'J18','=COUNTIFS(D8:D15,"REVIEW",E8:E15,"<>REVIEW")')
  } else {
    val(audit,'F18',0)
    range(audit,'G18:J18').values=[['未评分','未评分','未评分','未评分']]
  }
}
zone(audit,'K18:K19')
range(audit,'B18:K19').format.rowHeightPx=49
range(audit,'C18:J19').format.horizontalAlignment='right'
range(audit,'C18:J19').setNumberFormat('#,##0')
range(audit,'D18:E19').setNumberFormat('0.000')
note(audit,21,'同题命中要求一对工单同时答对。补证漏判指参考分类为 REVIEW、模型却给出其他分类。参考分类由 Codex 在运行前拟定。')
note(audit,22,'每套策略只跑一次。请求耗时为网关往返之和，流程耗时另含请求编排和日志写入，不含启动与工作簿导出。')

top(proof,'从报警截图到人工复核',[101,213,526,326],'E',26)
note(proof,5,'选取 '+example+'。本页记录推理时所见的输入与输出。预设分类在推理完成后单独比对。')
row(proof,7,['步骤','实际组件','运行记录','检查要点'])
strip(proof,7,'E')
const details=[
  ['工单原文',example+'  '+focus.subject,focus.note,'记录仪接在台架上，工单只附报警截图。'],
  ['本机调用','SparkACEHarness 网关','createEdgeModelGateway 通过回环接口访问 '+local.model+'。本次请求耗时 '+(local.elapsedMs/1000).toFixed(3)+' 秒。','模型没有设备、命令行或持久目录访问权。'],
  ['可见回复','Spark-X2.6-1.7B',raw,chosen===single?'保留模型返回的整段 JSON。':'从整批回复中取出 C06。'],
  ['写入检查','StructuredSkillExecutor',JSON.stringify(status.skill.authorization),'只允许在本次目录新建两个固定文件。'],
  ['磁盘验收','artifact 和 delivery gate',JSON.stringify(receipt.gate.published),receipt.gate.accepted?'文件在工作目录内，已通过交付检查。':'需要重新生成文件。'],
  ['回读结果','独立验收器','复核表回读 '+receipt.validatedRows+' 条。'+example+' 引文'+(sample.sourced?'匹配':'未匹配')+'，模型分类 '+sample.label+'，参考分类 '+sample.expected+'。','需要人工核实引文是否足以证明实机中断。']
]
details.forEach((item,i)=>row(proof,8+i,item))
zone(proof,'B8:E13')
range(proof,'B8:E13').format.rowHeightPx=60
range(proof,'A10').format.rowHeightPx=105
for(const n of [9,11,13])range(proof,'B'+n+':E'+n).format.fill='#F2F7F8'
row(proof,15,['运行条件','组件','版本或设置','用途'])
strip(proof,15,'E')
const info=[
  ['权重',setup.model,setup.revision,'Q4_K_M，官方 Apache-2.0 模型。'],
  ['运行时','llama.cpp b13368','CPU，2 条推理线程，4096 上下文，单并发。加载用时 '+(machine.load_ms/1000).toFixed(3)+' 秒。','温度 0，种子 8126，关闭思考。'],
  ['设备',machine.cpu,machine.os,'两次策略使用同一进程和同一份权重。'],
  ['Harness','SparkACEHarness',setup.harness,'只加载网关、结构化技能与交付检查。'],
  ['宿主','Node.js '+setup.node,'Python '+machine.launcher+'，标准库实现工单技能。','同一份验收代码分别检查两轮输出。'],
  ['输入校验','cases.json',setup.hashes['cases.json'],'运行前后对照输入文件的 SHA-256。']
]
info.forEach((item,i)=>row(proof,16+i,item))
zone(proof,'B16:E21')
range(proof,'B16:E21').format.rowHeightPx=47
for(const n of [17,19,21])range(proof,'B'+n+':E'+n).format.fill='#F2F7F8'
row(proof,23,['工单 C03','记录来源','证据原文','需要人工核对的地方'])
strip(proof,23,'E')
for(const [i,a] of [batch,single].entries()){
  const q=a.checked?.report.find(t=>t.id==='C03')
  row(proof,24+i,[i===0?'整批直出':'逐条约束',q?.label??sentinel,q?.quote??'该轮未交付',q?.next??'请查看该轮日志。'])
}
row(proof,26,['人工复核','原工单',source.find(t=>t.id==='C03').note,'这些证据能否确定解码有误？请先核对哪个原始字段能够区分真实零值与软件填零。'])
zone(proof,'B24:E26')
range(proof,'B24:E26').format.rowHeightPx=66
range(proof,'B26:E26').format.fill=theme.input
book.recalculate()
const exportFile=await SpreadsheetFile.exportXlsx(book)
await exportFile.save(file)
const re=await SpreadsheetFile.importXlsx(await FileBlob.load(file))
const saved=re.worksheets.getItem('工单复核')
const scored=re.worksheets.getItem('逐条评分')
const events=re.worksheets.getItem('运行记录')
const checks=[]
for (const [sheet,at] of [[saved,'B5:K15'],[scored,'B5:K19'],[events,'B7:E13']]){
  const report=await re.inspect({kind:'table',sheetId:sheet.name,range:at,include:'values,formulas',tableMaxRows:3,tableMaxCols:10,maxChars:1800})
  checks.push(report.ndjson)
}
const errors=await re.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:30}})
checks.push(errors.ndjson)
await fs.writeFile(path.join(trace,'reopen.ndjson'),checks.join('\n'))
const cell=(s,k)=>range(s,k).values[0][0]
assert.deepEqual([0,1,2].map(n=>re.worksheets.getItemAt(n).name),['工单复核','逐条评分','运行记录'])
for(const [i,t] of source.entries()) {
  const n=i+8, pred=reviewed[i]
  assert.equal(cell(saved,'B'+n),t.id)
  assert.equal(cell(saved,'D'+n),t.note)
  assert.equal(cell(saved,'E'+n),pred.label)
  assert.equal(cell(saved,'F'+n),pred.quote)
  assert.equal(cell(saved,'G'+n),pred.next)
  assert.equal(cell(saved,'H'+n),pred.sourced?'匹配':'待查')
  const prior=other.checked?.report.find(t=>t.id===pred.id)?.label??sentinel
  assert.equal(cell(saved,'L'+n),prior)
  assert.equal(cell(scored,'E'+n),prior)
  assert.equal(cell(saved,'I'+n),!pred.sourced?'核引文':[pred.label,prior].includes('REVIEW')?'补证据':prior!==sentinel&&prior!==pred.label?'核分歧':'核分类')
  assert.equal(cell(scored,'F'+n),pred.label)
  assert.equal(cell(scored,'H'+n),pred.correct?'一致':'不同')
}
const measures=s=>['C5','E5','G5','I5','K5'].map(k=>cell(s,k))
assert.deepEqual(measures(saved),[8,8,0,8-checked.evidenceMatched,0])
assert.deepEqual(measures(scored),[checked.correct,checked.pairsCorrect,checked.evidenceMatched,checked.ambiguousMisses,8])
assert.equal(cell(events,'D10'),raw)
const receiptXlsx=await publish(['review.md','predictions.json','CAN-review.xlsx'])
assert(receiptXlsx.accepted,JSON.stringify(receiptXlsx.findings))
for(const [sheet,area,name] of [
  [saved,'B7:D15','01-cases'],[events,'A1:E10','02-spark'],[events,'B11:E21','03-harness'],
  [saved,'A1:L19','04-review'],[scored,'A1:K22','05-audit'],[events,'A1:E26','06-trace'],[events,'B23:E26','07-C03']
]) {
  const img=await re.render({sheetName:sheet.name,range:area,scale:1.35,format:'png'})
  await fs.writeFile(path.join(preview,name+'.png'),new Uint8Array(await img.arrayBuffer()))
}
const initialScore=measures(scored)
const trials=[]
val(saved,'B2','复核功能测试，模拟输入未保存')
for(const [cellAddress,choice] of [['J13','REVIEW'],['J8',reviewed[0].label==='BUS'?'VIEW':'BUS']]){
  val(saved,cellAddress,choice)
  re.recalculate()
  trials.push({cellAddress,choice,counts:measures(saved)})
  if(cellAddress==='J13'){
    const img=await re.render({sheetName:saved.name,range:'A1:L15',scale:1.20,format:'png'})
    await fs.writeFile(path.join(preview,'08-feedback.png'),new Uint8Array(await img.arrayBuffer()))
  }
}
assert.deepEqual(trials.map(t=>t.counts[1]),[7,6])
assert.equal(trials[1].counts[2],1)
assert.equal(trials[1].counts[4],1)
val(saved,'F8','人为注入的错误引文')
re.recalculate()
assert.equal(cell(saved,'H8'),'待查')
const facts={...receiptXlsx,workbookSha256:sha(await fs.readFile(file)),reopenedRows:reviewed.length,
  score:initialScore,testChangesNotSaved:trials}
await fs.writeFile(path.join(trace,'xlsx-receipt.json'),JSON.stringify(facts,null,2)+'\n')
console.log('XLSX validated',facts.workbookSha256,facts.reopenedRows)
