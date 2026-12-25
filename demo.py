"""Render and validate a standalone illustration, without a browser or a network request."""
import base64
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
TRACE=ROOT/'runs/her10-can'
RELEASE=ROOT/'release'
read=lambda f:json.loads(f.read_bytes())
esc=lambda v:html.escape(str(v),quote=True)
checksum=lambda data:hashlib.sha256(data).hexdigest()
source=read(ROOT/'cases.json')
fixture={r['id']:r['note'] for r in source}
batch,single=read(TRACE/'evaluation.json')
receipt=read(TRACE/'xlsx-receipt.json')
assert single['name']=='bounded' and receipt['accepted']
check=single['checked']
rows={r['id']:r for r in check['report']}
params=read(TRACE/'setup.json')
machine=read(TRACE/'machine.json')
c06=read(TRACE/'bounded/C06.response.json')
c03=read(TRACE/'bounded/C03.response.json')
human=(ROOT/'provenance/C03-human-review.md').read_text(encoding='utf8').split('**参赛者本人原话**\n\n> ')[1].split('\n')[0]
assert receipt['testChangesNotSaved'][0]['counts']==[8,7,1,0,0]
assert rows['C03']['label']=='DECODE' and rows['C06']['label']=='REVIEW'
images={}

def shot(name,caption):
    data=(TRACE/'walkthrough'/(name+'.png')).read_bytes()
    assert data.startswith(b'\x89PNG\r\n\x1a\n')
    images[name]=checksum(data)
    w,h=[int.from_bytes(data[i:i+4],'big') for i in (16,20)]
    fmt='max-width:'+str(w)+'px;aspect-ratio:'+str(w)+'/'+str(h)
    url='data:image/png;base64,'+base64.b64encode(data).decode('ascii')
    return (f'<figure><div class="viewer"><img id="{name}" style="{fmt}" src="{url}" alt="{esc(caption)}"></div>'
            f'<figcaption>{esc(caption)}</figcaption></figure>')

def result(arm,caption):
    c=arm['checked']
    vals=[caption,arm['requests'],f"{arm['requestMs']/1000:.3f}",str(c['correct'])+'/8',
          str(c['pairsCorrect'])+'/4',str(c['evidenceMatched'])+'/8',str(c['ambiguousMisses'])+'/2']
    return '<tr>'+''.join('<td>'+esc(v)+'</td>' for v in vals)+'</tr>'

def trial():
    if '--include-trial' not in sys.argv:return ''
    fragment=(ROOT/'WALKTHROUGH.md').read_text(encoding='utf8').split('## 事后补测\n\n')[1].split('\n\n[')[0]
    return '<section><h2>看到错误后，再试一次</h2>'+''.join('<p>'+esc(v)+'</p>' for v in fragment.strip().split('\n\n'))+'</section>'

css="""
:root{font:17px/1.72 'Segoe UI','Microsoft YaHei',sans-serif;color:#153649;background:#f2f6f6}
body{margin:0} main{margin:auto;max-width:1100px;padding:3.5rem clamp(1rem,4vw,4rem) 2rem;background:white}
header{border-bottom:3px solid #116e65;padding-bottom:1em} h1,h2{line-height:1.32;margin:0 0 .65rem}
h1{font-size:clamp(1.7rem,4vw,2.6rem);letter-spacing:-.02em} h2{font-size:1.42rem}
small,figcaption{color:#425d69;font-size:.86rem} header small{display:block;color:#046761;font-weight:700;letter-spacing:.085em;margin-bottom:1.1rem}
section{padding:2rem 0 1rem;border-bottom:1px solid #d7e3e6}p{max-width:52rem;margin:.7rem 0}
blockquote{border-left:4px solid #087b6e;background:#eef8f6;margin:1rem 0;padding:1rem 1.2rem}
strong{color:#02635b}.fault{color:#923a27}.viewer,.scroll{overflow:auto}figure{margin:1.2rem 0}
img{width:100%;min-width:800px;display:block;height:auto;border:1px solid #d7e3e6;box-sizing:border-box}
figcaption{margin-top:.55rem}details{margin:.9rem 0}summary{cursor:pointer;font-weight:650;color:#02635b}
summary:focus-visible{outline:3px solid #d39814;outline-offset:3px}
table{border-collapse:collapse;min-width:700px;width:100%;font-variant-numeric:tabular-nums;font-size:.95rem}
td,th{padding:.7rem .65rem;text-align:right;border-bottom:1px solid #d7e3e6}th{background:#d9efeb}
td:first-child,th:first-child{text-align:left}code{overflow-wrap:anywhere;font-size:.94em}
footer{margin-top:1.5rem;color:#425d69;font-size:.87rem}
@media print{main{padding:0}img{min-width:0}section{break-inside:auto}figure,blockquote{break-inside:avoid}summary{display:none}}
"""
doc=f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>同题不同因 · CAN 台架工单复核</title><style>{css}</style></head>
<body><main>
<header><small>HER Hack-Astron #10　/　Spark × SparkACEHarness</small>
<h1>同样写着 CAN 超时，哪一单还缺证据？</h1>
<p>台架值班员要从两份同名的告警里找出还需补查原始记录的那一份。工作簿把原始记录、模型引文和待办放在同一行，让人逐条复核。</p></header>
<section><h2>先看两份同名工单</h2>
<blockquote><strong>C05</strong>　{esc(fixture['C05'])}<br><strong>C06</strong>　{esc(fixture['C06'])}</blockquote>
<p>C05 有前后对照，C06 尚未导出抓包文件。整批共有 8 条合成记录，按同标题配成 4 对。标题里的催促语不能当作故障证据。</p>
{shot('01-cases','图 1　复核表中的原始记录。八条工单均为本作品合成，不含车主或真实设备资料。')}</section>
<section><h2>本地 Spark 怎样处理 C06</h2>
<p>模型通过 SparkACEHarness 的本地网关取得合成工单。逐条请求还会给出从工单中拆出的引文候选。C06 的往返耗时 {c06['elapsedMs']/1000:.3f} 秒，模型给出 <strong>REVIEW</strong>，将判断交回人工。</p>
{shot('02-spark','图 2　工作簿记录了模型收到的工单、推理环境、请求耗时和原始可见回复。')}
<p>固定的工单技能只在本次目录新建预测文件和复核表。Harness 检查交付内容，宿主回读并比对。模型没有执行设备控制或任意命令的接口。</p>
{shot('03-harness','图 3　StructuredSkillExecutor 核实写入范围，artifact 与 delivery gate 验收文件。')}</section>
<section><h2>把证据与人工判断放在一起</h2>
<p>E 列保留逐条判断，L 列显示整批判断。原始引文在 F 列，I 列提示优先核对的内容。值班员在黄色的 J 列记录独立意见。</p>
{shot('04-review','图 4　重新打开交付原件后的画面。人工结论尚未填写。')}
<details><summary>查看 C06 标为待补证后的计数变化</summary>
<p>将内存副本里的 J13 设为 REVIEW，待复核由 8 条降为 7 条，要求补证由 0 条增至 1 条。这是功能测试，交付原件仍保留空白人工列。</p>
{shot('08-feedback','图 5　内存中的操作测试，模拟选择未保存。')}</details></section>
<section><h2>两轮都漏掉了 C03</h2>
<blockquote>{esc(fixture['C03'])}</blockquote>
<p>从本地网关发出 C03 的逐条请求到收到可见回复，用时 {c03['elapsedMs']/1000:.3f} 秒。Harness 将这条记录与其余七条一起交付。工作簿第 10 行 D 到 G 列可逐格对照。</p>
<details><summary>展开 C03 的完整可见回复</summary><p><code>{esc(c03['content'])}</code></p></details>
<p>两轮都给出 <b class="fault">DECODE</b>，但软件缺省填零与原始数据为零还无法区分。引文确实出自工单，仍不足以支持分类。两轮都错时，只看分歧就会漏掉这条。</p>
{shot('07-C03','图 6　对照两轮模型引文与原始记录。需由人核实原始报文、采集状态或应用填值逻辑。')}
<blockquote><strong>参赛者本人复核 C03</strong><br>{esc(human)}</blockquote>
<p>这条人工意见单独保存，未回填原始工作簿。其余七条未经本人逐条复核，自动评分使用运行前由 Codex 拟定的参考标签。</p></section>
<section><h2>交齐记录，分类未达标</h2>
<p>运行前约定交齐 8 条、逐字匹配全部引文、两条缺证工单都识别正确，另外六条至少答对四条。同题双中要求一对记录同时答对。</p>
<div class="scroll"><table><thead><tr>{''.join('<th scope="col">'+v+'</th>' for v in ['方式','请求数','合计秒数','分类命中','同题双中','引文匹配','补证漏判'])}</tr></thead>
<tbody>{result(batch,'整批直出')}{result(single,'逐条约束')}</tbody></table></div>
<p>每种方式各跑一次。时间为各请求经本地网关往返之和，不含启动的 {machine['load_ms']/1000:.3f} 秒。逐条方式同时改变了请求分组和输出约束，无法单独归因。运行前的交付脚本优先采用通过文件检查的逐条结果，保留两轮的真实差异。</p>
{shot('05-audit','图 7　两轮逐条对照预设分类。C01、C05 出现分歧，C02、C03、C08 两轮都判错。')}</section>
{trial()}
<section><h2>如何复核</h2>
<p>复现包里保留工作簿、原始请求、可见回复、运行脚本和文件校验值。请在解压目录执行 <code>python -I -B -X utf8 verify.py her10-can</code>。单独核验本次原始交付无需联网或重新下载权重。</p>
<p>{esc(params['model'])}　Q4_K_M<br>模型版本 <code>{esc(params['revision'])}</code><br>Harness <code>{esc(params['harness'])}</code></p>
<p>{esc(machine['cpu'])}，{esc(machine['os'])}，llama.cpp b13368，CPU 两线程，4096 上下文，温度 0，种子 8126，关闭思考和提示缓存。模型首次从 Hugging Face 官方仓库下载，推理在本机完成。</p>
<p>交付工作簿 SHA-256　<code>{receipt['workbookSha256']}</code></p></section>
<footer>OpenAI Codex 协助制作合成数据、预设标签、代码、演示和测试。模型判断均来自本机 Spark。画面由重新打开的实际工作簿离线渲染。未连接实车，结果仅适用于这批样本。</footer></main></body></html>'''

class Inspect(HTMLParser):
    found={}
    def handle_starttag(self,tag,attrs):
        assert tag not in ['script','link','iframe','form','object','embed']
        prop=dict(attrs)
        assert not any(k.startswith('on') for k in prop)
        if tag=='img':
            data=prop['src'].removeprefix('data:image/png;base64,')
            self.found[prop['id']]=checksum(base64.b64decode(data,validate=True))
        elif 'src' in prop or 'href' in prop:raise AssertionError(tag)

assert 'REPLACE_' not in doc and 'url(' not in css
reader=Inspect()
reader.feed(doc)
reader.close()
assert reader.found==images and len(images)==7
out=RELEASE/'CAN-demo.html'
RELEASE.mkdir(exist_ok=True)
out.write_text(doc,encoding='utf8',newline='\n')
print(out.name,len(images),'verified inline images,',out.stat().st_size,'bytes')
