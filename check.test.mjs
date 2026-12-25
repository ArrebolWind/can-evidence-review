import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {check} from './check.mjs';
const read = file => JSON.parse(readFileSync(new URL(file,import.meta.url),'utf8'));
const gold = read('./gold.json');
const fixture = () => read('./cases.json').map(({id,note}) =>
  ({id,label:gold[id][0],quote:note,next:'人工复核原始片段。'}));
test('Synthetic oracle only, not model output',()=>{
  const r=check(fixture().reverse());
  assert.deepEqual([r.total,r.correct,r.pairsCorrect,r.evidenceMatched,r.ambiguousMisses],[8,8,4,8,0]);
  assert.deepEqual(r.report.filter(x=>x.review).map(x=>x.id),['C03','C06']);
});
test('Unsupported evidence and unjustified certainty must surface',()=>{
  const rows=fixture();
  rows[0].quote='记录仪供电故障';
  rows[2].label='BUS';
  const r=check(rows);
  assert.deepEqual([r.evidenceMatched,r.correct,r.ambiguousMisses,r.pairsCorrect],[7,7,1,3]);
  assert.equal(r.report[0].review,true);
  assert.equal(r.report[2].review,true);
});
test('The delivery gate rejects invalid artifacts',()=>{
  const rows=fixture();
  assert.throws(()=>check(rows.slice(1)),/Missing/);
  assert.throws(()=>check(rows.concat(rows[0])),/duplicate/);
  assert.throws(()=>check(rows.concat({id:'C09'})),/Unknown/);
  rows[0].label='OTHER';
  assert.throws(()=>check(rows),/label/);
});
