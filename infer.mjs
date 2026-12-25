import fs from 'node:fs/promises'
import path from 'node:path'
import assert from 'node:assert/strict'
import { createEdgeModelGateway, upstreamRequest, samplingOverrides } from './vendor/spark-ace-harness/packages/core/src/model/edge-model-gateway.js'
import { base, loadJson, saveJson, sha, runLocations, executeReview, delivery, quoteChoices, oneSchema } from './harness.mjs'

const {trace}=runLocations(process.argv[2])
const endpoint = process.env.HER_LOCAL
assert.match(endpoint,/^http:\/\/127\.0\.0\.1:\d{1,5}\/v1$/)
const input = await loadJson(path.join(base,'cases.json'))
const prompt = await fs.readFile(path.join(base,'prompt.txt'),'utf8')
const model='Spark-X2.6-1.7B-Q4_K_M'
const sampling={temperature:0,topP:1,topK:1,presencePenalty:0}
const parameters={model,max_tokens:1600,seed:8126,stream:false,cache_prompt:false,
  reasoning_effort:'none',chat_template_kwargs:{enable_thinking:false}}
const hashes={}
for(const name of ['cases.json','prompt.txt','check.mjs','gold.json','protocol.md','skill/review.py','infer.mjs','harness.mjs']) {
  hashes[name]=sha(await fs.readFile(path.join(base,name)))
}
const slot=await createEdgeModelGateway({
  profile:{baseUrl:endpoint},key:process.env.HER_KEY,sampling,signal:AbortSignal.timeout(70*60*1000)
})
const start=Date.now()
await saveJson(path.join(trace,'setup.json'),{
  node:process.version,harness:'241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6',
  model:'XHToken/Spark-X2.6-1.7B-GGUF',revision:'547ea7e236a6021ff027eab8e393f1bc38b6de81',
  gateway:'createEdgeModelGateway',routing:'loopback only',sampling,parameters,hashes,started:new Date(start).toISOString()
})
async function predict(folder,name,tickets,structured) {
  const extra = structured ?
    '\n本次只有一条工单。只返回一项数组。请从以下候选原文中选择最能支持分类的一个片段作为 quote。\n'+
    JSON.stringify(quoteChoices(tickets[0].note))+'\n' : ''
  const request={
    ...parameters,messages:[{role:'user',content:prompt+extra+'\n工单数据\n'+JSON.stringify(tickets)}],
    ...(structured?{response_format:oneSchema(tickets[0])}:{})
  }
  const sent=upstreamRequest(request,samplingOverrides(sampling))
  await saveJson(path.join(folder,name+'.request.json'),sent)
  const then=performance.now()
  const response=await fetch(slot.profile.baseUrl+'/chat/completions',{
    method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+slot.providerKey},
    body:JSON.stringify(request),signal:AbortSignal.timeout(15*60*1000),redirect:'error'
  })
  const data=await response.json()
  const elapsedMs=Math.round(performance.now()-then)
  const choice=data.choices?.[0]
  const record={name,status:response.status,model:data.model,finish:choice?.finish_reason,
    usage:data.usage,timings:data.timings,elapsedMs,content:choice?.message?.content,
    ...(response.ok ? {} : {error:data.error?.message??'inference failed'})}
  if (choice?.message?.reasoning_content) record.reasoningOmitted=true
  await saveJson(path.join(folder,name+'.response.json'),record)
  console.log(name,record.status,record.finish,record.usage?.completion_tokens,elapsedMs+' ms')
  if (!response.ok) throw Error('HTTP '+response.status+': '+String(record.error).slice(0,130))
  if (record.finish!=='stop' || typeof record.content!=='string') throw Error('no completed visible answer')
  const rows=JSON.parse(record.content)
  assert(Array.isArray(rows),'expected a JSON array')
  if (structured) {
    assert(rows.length===1 && rows[0].id===tickets[0].id,'wrote the wrong ticket')
    assert(quoteChoices(tickets[0].note).includes(rows[0].quote),'quote outside source choices')
  }
  return rows
}
async function runArm(name,structured) {
  const folder=path.join(trace,name),output=path.join(folder,'delivery')
  await fs.mkdir(folder)
  await fs.mkdir(output)
  const publish=delivery(output,prompt)
  const rows=[],errors=[]
  const before=performance.now()
  const chunks=structured?input.map(t=>[t]):[input]
  for (const chunk of chunks) {
    const key=structured?chunk[0].id:'all'
    try {rows.push(...await predict(folder,key,chunk,structured))}
    catch(error) {
      errors.push({request:key,message:error.message.slice(0,180)})
      console.log('Rejected',key,errors.at(-1).message)
    }
  }
  const report={name,requests:chunks.length,inferenceWallMs:Math.round(performance.now()-before),errors}
  if (!errors.length) {
    try {
      report.skill=await executeReview(output,input,rows,process.env.HER_PYTHON)
      report.gate=await publish(['review.md','predictions.json'])
      if (!report.gate.accepted) throw Error('delivery gate requested changes')
    } catch(e) {
      errors.push({request:'structured-skill',message:e.message.trim().split('\n').at(-1).slice(0,180)})
    }
  }
  await saveJson(path.join(folder,'status.json'),report)
  console.log(name,errors.length?'HELD':'DELIVERED',report.inferenceWallMs+' ms',JSON.stringify(errors))
  return report
}
try {
  const first=await runArm('batch',false)
  const second=await runArm('bounded',true)
  await saveJson(path.join(trace,'inference.json'),{durationMs:Date.now()-start,arms:[first,second]})
} finally { await slot.close() }
