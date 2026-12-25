"""Independently check the single exploratory trial, using only Python's standard library."""
from pathlib import Path
from hashlib import sha256
import json
import re
import sys

ROOT=Path(__file__).resolve().parent
read=lambda f:json.loads(f.read_bytes())

def verify(run,retry=False):
    assert re.fullmatch('her10-[a-z0-9-]{1,44}',run)
    trial=ROOT/'runs'/run
    status=read(trial/'status.json')
    setup=read(trial/'setup.json')
    for name,digest in setup['hashes'].items():
        f=(ROOT/name).resolve()
        assert f.is_relative_to(ROOT) and sha256(f.read_bytes()).hexdigest()==digest
    base=read(ROOT/'runs/her10-can/batch/all.request.json')
    req=read(trial/'request.json')
    if retry:
        schema=req.pop('response_format')
        assert req==read(ROOT/'runs/her10-evidence/request.json')
        names=['id','label','quote','next']
        assert schema=={'type':'json_schema','json_schema':{'name':'review_rows','strict':True,'schema':{
            'type':'array','minItems':8,'maxItems':8,'items':{'type':'object','additionalProperties':False,
            'properties':{name:{'type':'string'} for name in names},'required':names}}}}
        print('Retry differs only in the response format. No label choices, quotes or IDs were supplied by that schema.')
    msg=req.pop('messages')
    first=base.pop('messages')
    assert len(first)==len(msg)==1 and first[0]['role']==msg[0]['role']=='user'
    assert req==base
    source=read(ROOT/'cases.json')
    prompt,raw=msg[0]['content'].rsplit('\n工单数据\n',1)
    old,identical=first[0]['content'].rsplit('\n工单数据\n',1)
    assert raw==identical and json.loads(raw)==source
    assert prompt==old+'\n'+(ROOT/'evidence.txt').read_bytes().decode('utf8')
    if status['errors']:
        assert 'checked' not in status
        if run=='her10-evidence':
            resp=read(trial/'response.json')
            assert resp['status']==200 and resp['finish']=='stop'
            try:json.loads(resp['content'])
            except json.JSONDecodeError as ex:
                assert ex.colno==801 and resp['content'].endswith('}"]')
                print('Reproduced JSON parse error on line',ex.lineno,'column',ex.colno)
                assert not (trial/'delivery/predictions.json').exists()
            else:raise AssertionError('Malformed response unexpectedly parsed')
        print('Held without a score.',status['errors'])
        return
    resp=read(trial/'response.json')
    assert resp['model']==req['model'] and resp['status']==200 and resp['finish']=='stop'
    if run=='her10-retry':
        old=read(ROOT/'runs/her10-evidence/response.json')['content']
        new=resp['content']
        assert len(old)==len(new)==802
        assert [(i+1,ord(a),ord(b)) for i,(a,b) in enumerate(zip(old,new)) if a!=b]==[(801,34,32)]
        print('Raw response difference: only character 801 changed from U+0022 to U+0020.')
    rows=read(trial/'delivery/predictions.json')
    assert rows==json.loads(resp['content']) and status['gate']['accepted']
    assert len(rows)==len(source)==8
    parsed={r['id']:r for r in rows}
    assert len(parsed)==8
    expected=read(ROOT/'gold.json')
    ids=[c['id'] for c in source]
    hit=[parsed[k]['label']==expected[k][0] for k in ids]
    quote=[parsed[c['id']]['quote'] for c in source]
    matched=[len(q.strip())>=4 and q in c['note'] for c,q in zip(source,quote)]
    res={'total':len(rows),'correct':sum(hit),'pairsCorrect':sum(all(hit[i:i+2]) for i in range(0,8,2)),
         'evidenceMatched':sum(matched),'ambiguousMisses':sum(not hit[i] and expected[k][0]=='REVIEW' for i,k in enumerate(ids))}
    assert all(status['checked'][k]==v for k,v in res.items())
    for record in status['checked']['report']:
        assert all(record[k]==v for k,v in parsed[record['id']].items())
    print('Verified identical settings and tickets plus exploratory prompt.',res)

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without -O')
    verify(sys.argv[1])
