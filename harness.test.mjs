import assert from 'node:assert/strict'
import test from 'node:test'
import os from 'node:os'
import path from 'node:path'
import fs from 'node:fs/promises'
import {base, loadJson, delivery, executeReview, quoteChoices, oneSchema} from './harness.mjs'
const cases=await loadJson(path.join(base,'cases.json'))
const fixture=()=>cases.map(c=>({id:c.id,label:'REVIEW',quote:c.note,next:'人工检查。'}))
const scratch=()=>fs.mkdtemp(path.join(os.tmpdir(),'her10-test-'))

test('all candidate quotes are contiguous, including each uncut note',()=>{
  for (const c of cases) {
    const choices=quoteChoices(c.note)
    assert(choices.includes(c.note))
    assert(choices.every(s=>s.length>=4 && c.note.includes(s)))
    assert.deepEqual(oneSchema(c).json_schema.schema.items.properties.quote.enum,choices)
  }
})
test('Harness rejects an empty workbook and accepts its non-empty review table',async()=>{
  const dir=await scratch()
  const inspect=delivery(dir,'请交付一份工单复核表。')
  await fs.writeFile(path.join(dir,'empty.xlsx'),'',{flag:'wx'})
  const res=await inspect(['empty.xlsx'])
  assert.equal(res.accepted,false)
  assert.match(res.findings[0],/empty.xlsx is empty/)
  console.log('Injected control:',res.findings[0])
  const other=await scratch()
  const publish=delivery(other,'请交付一份工单复核表。')
  const rows=fixture()
  rows[2].quote='不存在的引文'
  const data=await executeReview(other,cases,rows,process.env.HER_PYTHON)
  assert.equal(data.matched,7)
  const gate=await publish(['review.md','predictions.json'])
  assert(gate.accepted,JSON.stringify(gate.findings))
  await assert.rejects(executeReview(other,cases,rows,process.env.HER_PYTHON),/new files/)
})
test('Harness preflight blocks incorrect IDs, missing records and unexpected fields',async()=>{
  const rows=fixture()
  for(const bad of [rows.slice(1),rows.concat(rows[2]),rows.concat({id:'C09'}),[{...rows[0],path:'subfolder/test'},...rows.slice(1)]]){
    const dir=await scratch()
    await assert.rejects(executeReview(dir,cases,bad,process.env.HER_PYTHON),/ValueError/)
    assert.deepEqual(await fs.readdir(dir),[])
  }
})
