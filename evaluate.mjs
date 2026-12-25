import assert from 'node:assert/strict'
import fs from 'node:fs/promises'
import path from 'node:path'
import {check} from './check.mjs'
import {base,delivery,loadJson,runLocations,saveJson,sha} from './harness.mjs'

const {trace,output}=runLocations(process.argv[2])
const before=await loadJson(path.join(trace,'setup.json'))
for(const [name,digest] of Object.entries(before.hashes)) {
  assert.match(name,/^[a-z0-9/.]+$/)
  assert(!name.includes('..'))
  assert.equal(sha(await fs.readFile(path.join(base,name))),digest,name+' changed since launch')
}
const cases=await loadJson(path.join(base,'cases.json'))
const launch=await loadJson(path.join(trace,'machine.json'))
const summary=await loadJson(path.join(trace,'inference.json'))
const data=[]
for(const arm of summary.arms) {
  assert(['batch','bounded'].includes(arm.name))
  const dir=path.join(trace,arm.name)
  const keys=arm.name==='batch'?['all']:cases.map(v=>v.id)
  const responses=[]
  for(const key of keys) {
    const raw=await loadJson(path.join(dir,key+'.response.json'))
    const req=await loadJson(path.join(dir,key+'.request.json'))
    const sent=JSON.parse(req.messages[0].content.split('\n工单数据\n').at(-1))
    assert.deepEqual(sent,key==='all'?cases:cases.filter(c=>c.id===key))
    assert.equal(raw.name,key)
    if(raw.status===200)assert.equal(raw.model,before.parameters.model)
    responses.push(raw)
  }
  const ms=responses.reduce((sum,r)=>sum+r.elapsedMs,0)
  const result={name:arm.name,requests:arm.requests,requestMs:ms,wallMs:arm.inferenceWallMs,errors:arm.errors}
  if(arm.gate?.accepted && !arm.errors.length) {
    const rows=await loadJson(path.join(dir,'delivery/predictions.json'))
    assert.deepEqual(rows,responses.flatMap(r=>JSON.parse(r.content)),'skill must not rewrite predictions')
    const checked=check(rows)
    assert.equal(checked.evidenceMatched,arm.skill.matched)
    result.checked=checked
    result.metTriageGoal=checked.total===8 && checked.evidenceMatched===8 && checked.ambiguousMisses===0 && checked.correct>=6
  }
  data.push(result)
}
await saveJson(path.join(trace,'evaluation.json'),data)
for(const arm of data) {
  const c=arm.checked
  console.log(arm.name,arm.requests,'requests',arm.requestMs,'ms',c?
    JSON.stringify({total:c.total,correct:c.correct,quotes:c.evidenceMatched,pairs:c.pairsCorrect,misses:c.ambiguousMisses}):
    'HELD '+JSON.stringify(arm.errors))
}
const final=data.find(r=>r.name==='bounded'&&r.checked)??data.find(r=>r.checked)
if(!final)throw Error('No deliverable passed the structured skill. Preserve the raw run and investigate.')
await fs.mkdir(path.dirname(output),{recursive:true})
await fs.mkdir(output)
const publish=delivery(output,'交付合成工单记录与本地复核表。')
const files=['predictions.json','review.md']
for(const file of files) {
  const from=path.join(trace,final.name,'delivery',file)
  await fs.copyFile(from,path.join(output,file),fs.constants.COPYFILE_EXCL)
  assert.equal(sha(await fs.readFile(path.join(output,file))),sha(await fs.readFile(from)))
}
const report=await fs.readFile(path.join(output,'review.md'),'utf8')
assert.equal(report.split('\n').filter(l=>l.startsWith('| C0')).length,cases.length)
const gate=await publish(files)
assert(gate.accepted,JSON.stringify(gate.findings))
await saveJson(path.join(trace,'review-receipt.json'),{arm:final.name,gate,sha256:sha(Buffer.from(report)),
  humanReviewed:false,validatedRows:cases.length,loadMs:launch.load_ms})
console.log('Reopened',final.name,gate.published)
