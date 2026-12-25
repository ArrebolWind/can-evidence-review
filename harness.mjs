import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import fs from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { StructuredSkillExecutor } from './vendor/spark-ace-harness/packages/core/src/skills/structured-executor.js'
import { registerArtifactTool } from './vendor/spark-ace-harness/packages/core/src/extension/artifact-tool.js'
import { registerDeliveryGate } from './vendor/spark-ace-harness/packages/core/src/extension/delivery-gate.js'

export const base = fileURLToPath(new URL('.', import.meta.url))
export const loadJson = async file => JSON.parse(await fs.readFile(file, 'utf8'))
export const sha = bytes => createHash('sha256').update(bytes).digest('hex')
export const saveJson = async (file,x) => fs.writeFile(file,JSON.stringify(x,null,2)+'\n',{flag:'wx'})
export const runLocations = id => {
  assert.match(id,/^her10-[a-z0-9-]{1,44}$/)
  const root=id.startsWith('her10-fixture')?path.join(base,'.temp'):base
  return {trace:path.resolve(root,'runs',id), output:path.resolve(root,'outputs',id)}
}
export function quoteChoices(note) {
  const choices = note.split(/[，。；、！？;!?]/u).map(s=>s.trim()).filter(s=>s.length>=4)
  return [...new Set([...choices,note])]
}
export function oneSchema(ticket) {
  return {
    type:'json_schema',json_schema:{name:'review_row',strict:true,schema:{
      type:'array',minItems:1,maxItems:1,items:{
        type:'object',additionalProperties:false,
        properties:{
          id:{type:'string',enum:[ticket.id]},
          label:{type:'string',enum:['BUS','VIEW','DECODE','REVIEW']},
          quote:{type:'string',enum:quoteChoices(ticket.note)},
          next:{type:'string',minLength:4,maxLength:64}
        },required:['id','label','quote','next']
      }
    }}
  }
}
export async function executeReview(directory,cases,rows,python) {
  const root=await fs.realpath(directory)
  const skillRoot=path.join(base,'skill')
  const skill={id:'can-ticket-review',executor:'contract.json'}
  const executor=new StructuredSkillExecutor({directory:skillRoot})
  const authorization=[]
  const expected=['predictions.json','review.md']
  const {result}=await executor.execute({
    skill,baseDirectory:skillRoot,directory:root,operation:'review',parameters:{cases,rows},
    python,signal:AbortSignal.timeout(40000),
    environment:{
      ...Object.fromEntries(['SystemRoot','WINDIR','TEMP','TMP','TMPDIR','LANG'].filter(k=>process.env[k]).map(k=>[k,process.env[k]])),
      PYTHONNOUSERSITE:'1',OMP_NUM_THREADS:'2',CUDA_VISIBLE_DEVICES:'-1'
    },
    authorize:async event=>{
      // The model has no command channel. Only two fresh, fixed file paths may be written.
      assert.equal(event.tool,'write')
      assert.deepEqual(event.targets,expected.map(name=>path.join(root,name)))
      authorization.push({tool:event.tool,targets:expected})
    }
  })
  assert.deepEqual(result.files,expected)
  assert.deepEqual(await loadJson(path.join(root,'predictions.json')),rows)
  return {module:'StructuredSkillExecutor',operation:'review',authorization,...result}
}

// Minimal event host for the two stock extensions, with no shell, editor or agent tools.
export function delivery(directory,request) {
  const handlers = new Map()
  let artifact
  const kernel={
    on(name,fn) { assert(!handlers.has(name));handlers.set(name,fn) },
    registerTool(tool) { assert.equal(tool.name,'artifact');artifact=tool },
    getActiveTools() { return ['artifact'] }
  }
  const config={cwd:()=>directory}
  registerArtifactTool(kernel,config)
  registerDeliveryGate(kernel,config)
  handlers.get('input')({source:'user',text:request})
  return async paths=>{
    const call={toolName:artifact.name,toolCallId:'deliver-review',args:{paths}}
    handlers.get('tool_execution_start')(call)
    const result=await artifact.execute(call.toolCallId,call.args)
    handlers.get('tool_execution_end')({...call,isError:false,result})
    const correction=await handlers.get('agent_before_settle')({entries:[],outcome:'completed'})
    return {module:'registerArtifactTool + registerDeliveryGate',published:result.details.published,
      accepted:!correction?.continue,findings:correction?.entries?.map(e=>e.content)??[]}
  }
}
