"""Read-only cross-check of the original source, direct responses and released worksheet."""
from pathlib import Path
from xml.etree import ElementTree as ET
import hashlib
import json
import re
import sys
import zipfile

ROOT=Path(__file__).resolve().parent
NS='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
read=lambda f: json.loads(f.read_bytes())
digest=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()

def values(sheet,strings):
    result={}
    for c in sheet.iter(NS+'c'):
        assert c.get('t')!='e', c.get('r')
        text=c.findtext(NS+'v','')
        if c.get('t')=='s': text=strings[int(text)]
        if c.get('t')=='inlineStr':text=''.join(c.itertext())
        result[c.get('r')]=text
    return result

def verify(run):
    assert re.fullmatch('her10-[a-z0-9-]{1,44}',run)
    root=ROOT/'.temp' if run.startswith('her10-fixture') else ROOT
    trace=root/'runs'/run
    out=root/'outputs'/run
    source=read(ROOT/'cases.json')
    gold=read(ROOT/'gold.json')
    for f,h in read(trace/'setup.json')['hashes'].items():
        assert (ROOT/f).resolve().is_relative_to(ROOT) and digest(ROOT/f)==h
    if run=='her10-can':
        for f,h in read(ROOT/'provenance/preflight.json')['sha256'].items():
            assert (ROOT/f).resolve().is_relative_to(ROOT) and digest(ROOT/f)==h
    report=read(trace/'review-receipt.json')
    assert digest(out/'review.md')==report['sha256']
    assert report['gate']['accepted'] and report['validatedRows']==len(source)
    alternatives={}
    for a in read(trace/'evaluation.json'):
        assert a['name'] in ('bounded','batch')
        if not a.get('checked'):
            continue
        directory=trace/a['name']
        responses=[read(f) for f in sorted(directory.glob('*.response.json'))]
        assert all(r['status']==200 and r['finish']=='stop' for r in responses)
        assert sum(r['elapsedMs'] for r in responses)==a['requestMs']
        originals=[r for response in responses for r in json.loads(response['content'])]
        assert originals==read(directory/'delivery/predictions.json')
        rows={v['id']:v for v in originals}
        assert len(rows)==len(originals)==8
        ids=[item['id'] for item in source]
        correct=[rows[k]['label']==gold[k][0] for k in ids]
        match=[rows[c['id']]['quote'] in c['note'] and len(rows[c['id']]['quote'].strip())>=4 for c in source]
        missed=sum(gold[k][0]=='REVIEW' and not correct[j] for j,k in enumerate(ids))
        pairs=sum(all(correct[j:j+2]) for j in range(0,8,2))
        scores=[a['checked'][k] for k in ['total','correct','pairsCorrect','evidenceMatched','ambiguousMisses']]
        assert scores==[8,sum(correct),pairs,sum(match),missed]
        assert a['metTriageGoal']==(all(match) and not missed and sum(correct)>=6)
        print(a['name'],'rows, hits, pairs, quotes, missed reviews',scores)
        for row in a['checked']['report']:
            assert all(row[k]==v for k,v in rows[row['id']].items())
        if a['name']!=report['arm']:
            alternatives={k:v['label'] for k,v in rows.items()}
    raw=[]
    ids=[c['id'] for c in source]
    arm=report['arm']
    assert arm in ('bounded','batch')
    for key in ids if arm=='bounded' else ['all']:
        response=read(trace/arm/(key+'.response.json'))
        request=read(trace/arm/(key+'.request.json'))
        assert response['status']==200 and response['finish']=='stop'
        seen=json.loads(request['messages'][0]['content'].split('\n工单数据\n')[-1])
        assert seen==([v for v in source if v['id']==key] if arm=='bounded' else source)
        raw.extend(json.loads(response['content']))
    assert raw==read(out/'predictions.json')
    pred={r['id']:r for r in raw}
    assert len(pred)==len(raw)==len(ids)==8 and set(ids)==set(pred)
    ok=[gold[k][0]==pred[k]['label'] for k in ids]
    matched=[(pred[c['id']]['quote'] in c['note'] and len(pred[c['id']]['quote'].strip())>=4) for c in source]
    misses=sum(gold[k][0]=='REVIEW' and pred[k]['label']!='REVIEW' for k in ids)
    pairs=sum(all(ok[j:j+2]) for j in range(0,len(ids),2))
    score=[sum(ok),pairs,sum(matched),misses,8]
    print('Independent score',score)
    path=out/'CAN-review.xlsx'
    if not path.exists():
        print('Portable report verified, optional workbook not present.')
        return
    receipt=read(trace/'xlsx-receipt.json')
    assert receipt['accepted'] and receipt['workbookSha256']==digest(path)
    assert receipt['score']==score
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        assert not any('vbaProject' in n or 'externalLinks' in n for n in z.namelist())
        xml=lambda name:ET.fromstring(z.read('xl/'+name+'.xml'))
        book=xml('workbook')
        names=[x.attrib['name'] for x in book.iter(NS+'sheet')]
        assert names==['工单复核','逐条评分','运行记录']
        active=book.find('.//'+NS+'workbookView')
        assert active is None or active.get('activeTab','0')=='0'
        strings=[''.join(x.itertext()) for x in xml('sharedStrings').iter(NS+'si')] if 'xl/sharedStrings.xml' in z.namelist() else []
        tabs=[xml('worksheets/sheet'+str(i)) for i in range(1,4)]
        for sheet in tabs:
            order=[e.tag.removeprefix(NS) for e in sheet]
            native=['hyperlinks','printOptions','pageMargins','pageSetup','drawing']
            present=[v for v in native if v in order]
            assert all(order.count(tag)==1 for tag in present)
            assert [tag for tag in order if tag in native]==present
            assert all(len(v.findall(NS+'pane'))<=1 for v in sheet.iter(NS+'sheetView'))
            assert all('#REF!' not in (f.text or '') for f in sheet.iter(NS+'f'))
        dropdown=[v for v in tabs[0].iter(NS+'dataValidation') if v.get('sqref')=='J8:J15']
        assert len(dropdown)==1 and 'REVIEW' in dropdown[0].findtext(NS+'formula1','')
        tables=[ET.fromstring(z.read(name)) for name in z.namelist() if re.fullmatch('xl/tables/table[0-9]+.xml',name)]
        assert len(tables)==2 and all(tab.find(NS+'autoFilter') is not None for tab in tables)
        cells=values(tabs[0],strings)
        scored=values(tabs[1],strings)
        assert [int(float(scored[k])) for k in ['C5','E5','G5','I5','K5']]==score
        for j,c in enumerate(source):
            n=str(j+8)
            r=pred[c['id']]
            expected=[c['id'],c['subject'],c['note'],r['label'],r['quote'],r['next']]
            assert [cells[k+n] for k in 'BCDEFG']==expected
            assert cells['H'+n]==('匹配' if matched[j] else '待查')
            assert cells.get('J'+n,'')=='' and cells['K'+n]=='待复核'
            other=alternatives.get(c['id'],'未交付')
            assert cells['L'+n]==scored['E'+n]==other
            action=('核引文' if not matched[j] else '补证据' if 'REVIEW' in (r['label'],other)
                    else '核分歧' if other not in ('未交付',r['label']) else '核分类')
            assert cells['I'+n]==action
            assert scored['D'+n]==gold[c['id']][0]
            assert scored['F'+n]==r['label']
            assert scored['H'+n]==('一致' if ok[j] else '不同')
    print('8/8 worksheet rows match the input and model. 3 sheets, 2 filtered tables, editable decisions, no cached errors.')

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without -O so checks execute')
    verify(sys.argv[1])
