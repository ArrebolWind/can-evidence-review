import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const read = p => JSON.parse(readFileSync(p, 'utf8').replace(/^\uFEFF/, ''));
const cases = read(new URL('./cases.json', import.meta.url));
const gold = read(new URL('./gold.json', import.meta.url));
const classes = new Set(['BUS','VIEW','DECODE','REVIEW']);

export function check(rows) {
  if (!Array.isArray(rows)) throw Error('Expected a JSON array');
  const allowed = new Set(cases.map(c => c.id));
  const seen = new Map();
  for (const row of rows) {
    if (!allowed.has(row?.id) || seen.has(row.id)) throw Error('Unknown or duplicate ID');
    seen.set(row.id, row);
  }
  if (seen.size !== allowed.size) throw Error('Missing record');
  const report = cases.map(({id,note}) => {
    const {label,quote,next} = seen.get(id);
    if (!classes.has(label)) throw Error(id+' invalid label');
    if (typeof next !== 'string' || !next.trim()) throw Error(id+' missing next step');
    const sourced = typeof quote==='string' && quote.trim().length>=4 && note.includes(quote);
    const correct = label === gold[id][0];
    return {id, label, correct, sourced, review: label==='REVIEW'||!sourced||!correct,
      note, quote, next, expected: gold[id][0], reference: gold[id][1]};
  });
  const ambiguous = report.filter(r => r.expected==='REVIEW');
  const pairs = report.flatMap((r,i)=> i%2===0 ? [r.correct && report[i+1].correct] : []);
  return {total:report.length, correct:report.filter(r=>r.correct).length,
    evidenceMatched:report.filter(r=>r.sourced).length, pairsCorrect:pairs.filter(Boolean).length,
    ambiguousMisses:ambiguous.filter(r=>!r.correct).length, report};
}
if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  console.log(JSON.stringify(check(read(process.argv[2])),null,2));
}
