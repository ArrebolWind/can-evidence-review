// Single recovery trial. Reuse the exact messages. Only the response format may differ.
import assert from 'node:assert/strict'
import fs from 'node:fs/promises'
import path from 'node:path'
import { createEdgeModelGateway, upstreamRequest, samplingOverrides } from './vendor/spark-ace-harness/packages/core/src/model/edge-model-gateway.js'
import { base,loadJson,saveJson,sha,runLocations,executeReview,delivery } from './harness.mjs'
const {trace}=runLocations(process.argv[2])
const endpoint=process.env.HER_LOCAL
assert.match(endpoint,/^http:\/\/127\.0\.0\.1:\d{1,5}\/v1$/)
const readFile=p=>fs.readFile(path.join(base,p),'utf8')
const before=p=>loadJson(path.join(base,'runs/her10-evidence',p+'.json'))
const status=await before('status')
const failed=await before('response')
assert.equal(failed.status,200)
assert.equal(failed.finish,'stop')
assert.equal(status.errors.length,1)
assert.match(status.errors[0],/JSON/)
assert.throws(()=>JSON.parse(failed.content),SyntaxError)
const input=await loadJson(path.join(base,'cases.json'))
const prompt=await readFile('prompt.txt')+'\n'+await readFile('evidence.txt')
const prev=await before('request')
const sampling={temperature:0,topP:1,topK:1,presencePenalty:0}
const plain={model:'Spark-X2.6-1.7B-Q4_K_M',max_tokens:1600,seed:8126,stream:false,cache_prompt:false,
  reasoning_effort:'none',chat_template_kwargs:{enable_thinking:false},
  messages:[{role:'user',content:prompt+'\n工单数据\n'+JSON.stringify(input)}]}
assert.deepEqual(upstreamRequest(plain,samplingOverrides(sampling)),prev)
const required=['id','label','quote','next']
const properties=Object.fromEntries(required.map(k=>[k,{type:'string'}]))
const response_format={type:'json_schema',json_schema:{name:'review_rows',strict:true,schema:{
  type:'array',minItems:input.length,maxItems:input.length,
  items:{type:'object',additionalProperties:false,properties,required}}}}
const request={...plain,response_format}
const sent=upstreamRequest(request,samplingOverrides(sampling))
assert.deepEqual(sent,{...prev,response_format})
const save=(name,r)=>saveJson(path.join(trace,name+'.json'),r)
const hashes={}
for(const file of ['retry.mjs','retry.md','cases.json','check.mjs','harness.mjs','gold.json','skill/review.py',
  'runs/her10-evidence/request.json','runs/her10-evidence/response.json','runs/her10-evidence/status.json']){
  hashes[file]=sha(await fs.readFile(path.join(base,file)))
}
await save('setup',{started:new Date().toISOString(),purpose:'single post-hoc schema retry',node:process.version,hashes})
await save('request',sent)
const output=path.join(trace,'delivery')
await fs.mkdir(output)
const publish=delivery(output,prompt)
const report={errors:[]}
const slot=await createEdgeModelGateway({profile:{baseUrl:endpoint},key:process.env.HER_KEY,sampling,
  signal:AbortSignal.timeout(16*60*1000)})
try{
  const then=performance.now()
  const resp=await fetch(slot.profile.baseUrl+'/chat/completions',{method:'POST',
    headers:{'Content-Type':'application/json',Authorization:'Bearer '+slot.providerKey},body:JSON.stringify(request),
    signal:AbortSignal.timeout(15*60*1000),redirect:'error'})
  const data=await resp.json()
  const elapsedMs=Math.round(performance.now()-then)
  const pick=data.choices?.[0],visible=pick?.message?.content
  await save('response',{status:resp.status,model:data.model,elapsedMs,usage:data.usage,timings:data.timings,
    finish:pick?.finish_reason,content:visible,...(resp.ok?{}:{error:data.error?.message})})
  console.log('retry',resp.status,pick?.finish_reason,data.usage?.completion_tokens,elapsedMs+' ms')
  assert(resp.ok&&data.model===request.model&&pick?.finish_reason==='stop','incomplete response')
  const rows=JSON.parse(visible)
  assert(Array.isArray(rows),'expected an array')
  report.skill=await executeReview(output,input,rows,process.env.HER_PYTHON)
  report.gate=await publish(['review.md','predictions.json'])
  assert(report.gate.accepted,'held by delivery gate')
  assert.deepEqual(await loadJson(path.join(output,'predictions.json')),rows)
  const {check}=await import('./check.mjs')
  report.checked=check(rows)
}catch(error){
  report.errors.push(error.message.trim().split('\n').at(-1).slice(0,180))
}finally{
  await slot.close()
  await save('status',report)
}
console.log(report.errors.length?'HELD':'DELIVERED',report.checked?.correct,JSON.stringify(report.errors))
