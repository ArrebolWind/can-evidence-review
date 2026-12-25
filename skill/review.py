"""Fixed, data-only SparkACEHarness structured skill for the eight supplied records."""
from pathlib import Path
import html
import json
import sys

FILES = ['predictions.json', 'review.md']
LABELS = {'BUS', 'VIEW', 'DECODE', 'REVIEW'}

def clean(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value)>limit:
        raise ValueError('invalid text field')
    return value

def inspect_rows(cases,rows):
    if not isinstance(cases,list) or not isinstance(rows,list):
        raise ValueError('expected a JSON array')
    source={c['id']:c for c in cases}
    if len(cases)!=8 or len(source)!=8:
        raise ValueError('expected eight distinct inputs')
    by_id={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'id','label','quote','next'}:
            raise ValueError('expected exactly id, label, quote and next')
        key=row['id']
        if key not in source or key in by_id:
            raise ValueError('unknown or duplicate ID')
        if row['label'] not in LABELS:
            raise ValueError('unknown label')
        clean(row['next'],180)
        clean(row['quote'],320)
        by_id[key]=row
    if set(by_id)!=set(source):
        raise ValueError('missing record')
    return [(c,by_id[k],len(by_id[k]['quote'].strip())>=4 and by_id[k]['quote'] in c['note']) for k,c in source.items()]

def escaped(text):
    s=html.escape(text,quote=False).replace('\n',' ').replace('\r',' ')
    for sign in ['\\','|','[',']','*','_','`']:
        s=s.replace(sign,'\\'+sign)
    return s

def report(tickets):
    lines=['# CAN 台架工单复核','',
           '以下为合成样例。请先对照原文核实引文，再评估分类和建议。缺少实机记录时，保留判断。','',
           'BUS 表示实机目标帧中断。VIEW 表示显示或回放异常。DECODE 表示字段解释不符。REVIEW 表示待补证。','',
           '| 工单 | 模型分类 | 引用核对 | 工单原文 | 模型引文 | 建议复核项 |',
           '| --- | --- | --- | --- | --- | --- |']
    for c,r,quoted in tickets:
        cells=[c['id']+' '+c['subject'],r['label'],'逐字匹配' if quoted else '引文待查',c['note'],r['quote'],r['next']]
        lines.append('| '+' | '.join(escaped(v) for v in cells)+' |')
    return '\n'.join(lines)+'\n'

def main(req):
    if req['operation']!='review' or req.get('authorized_reads') or set(req['parameters'])!={'cases','rows'}:
        raise ValueError('unsupported operation or inputs')
    root=Path.cwd().resolve()
    if root!=Path(req['directory']).resolve():
        raise ValueError('wrong output directory')
    data=req['parameters']
    tickets=inspect_rows(data['cases'],data['rows'])
    paths=[root/n for n in FILES]
    if any(x.exists() or x.is_symlink() for x in paths):
        raise FileExistsError('review outputs must be new files')
    plan={'writes':[str(x) for x in paths],'mutates':[]}
    if req['command']=='prepare':
        return {'prepared':plan}
    if req['command']!='execute' or req.get('prepared')!=plan:
        raise ValueError('execution plan mismatch')
    for target,content in zip(paths,[json.dumps(data['rows'],ensure_ascii=False,indent=2)+'\n',report(tickets)]):
        with target.open('x',encoding='utf8',newline='\n') as out:
            out.write(content)
    return {'result':{'rows':len(tickets),'matched':sum(ok for _,_,ok in tickets),
                      'needs_evidence':[c['id'] for c,r,ok in tickets if not ok or r['label']=='REVIEW'],
                      'files':FILES}}

if __name__=='__main__':
    print(json.dumps(main(json.load(sys.stdin)),ensure_ascii=False))
