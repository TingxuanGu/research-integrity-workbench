"""Collect all model suggestions separately from the signed ledger. Never infer closure."""
import json,html,sys,re,hashlib,unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

def normalize(s):
 return re.sub(r'[\s|]+','',unicodedata.normalize('NFKC',s)).casefold()
def locate(tag,q,sources):
 if not tag in sources or not isinstance(q,str) or len(normalize(q))<3:return False
 return normalize(q) in normalize(sources[tag])
def review(packet,logs):
 plans={x['id']:x['q'] for x in packet}
 if len(plans)!=len(packet):raise ValueError('duplicate job ids')
 tasks={k:'未完成' for k in plans}; rows=[];bad={}
 for r in logs:
    if r['event'] not in ('answer','failed'):continue
    k=r['id']
    if k not in plans or tasks[k]!='未完成':raise ValueError('unexpected or repeated job')
    a=re.split(r'(?m)^\[([LPW]\d+)\] ',plans[k])
    src=dict(zip(a[1::2],a[2::2]))
    try:
        if r.get('reason')!='stop':raise ValueError('未正常结束')
        data=json.loads(re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$','',r['text']))
        if not isinstance(data,list) or not all(isinstance(x,dict) and all(isinstance(x.get(l),str) and x[l].strip() for l in ('where','a','b','issue','need')) for x in data):raise ValueError('字段不全')
    except (ValueError,KeyError) as e:
        tasks[k]='须重查';bad[k]=r.get('text',r.get('error',''));continue
    tasks[k]=str(len(data))+' 条建议' if data else '模型无建议，未经放行'
    for i,v in enumerate(data,1):
        missing=[q for q in ('qa','qb') if not isinstance(v.get(q),str) or not v[q].strip()]
        for q in missing:v[q]=''
        hits=[locate(v[x],v['q'+x],src) for x in 'ab']
        status='引文均定位' if all(hits) else '须回查引文'
        if missing:status+='，缺少引文 '+','.join(missing)
        if v['a'].startswith('W') or v['b'].startswith('W'):status+='，含OCR'
        rows.append(dict(id=f'{k}.{i}',**{s:v[s] for s in ('where','a','qa','b','qb','issue','need')},hits=hits,missing=missing,status=status))
 return dict(tasks=tasks,issues=rows,unparsed=bad)
def main():
 packet,log,out=map(Path,sys.argv[1:])
 x=review(json.loads(packet.read_text()),[json.loads(l) for l in log.read_text().splitlines()])
 x['inputs']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (packet,log)}
 protect(out, directory=True)
 out.mkdir(parents=True,exist_ok=False)
 (out/'proposals.json').write_text(json.dumps(x,ensure_ascii=False,indent=2))
 h=html.escape
 p=['''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 核对建议</title><style>body{margin:3% auto;max-width:980px;padding:15px;color:#163943;background:#f3f6f6;font:16px/1.65 system-ui}article{padding:16px;background:white;margin:12px 0;border-left:4px solid #377967}article.warn{border-color:#bc5b22}small{color:#5a6c71}blockquote{margin:8px;border-left:1px solid #ccc;padding:6px;overflow-wrap:anywhere}summary{cursor:pointer}</style>
<h1>Muse 原始核对建议</h1><p>模型草稿包含误报及重复项，不得直接转交作者。引文定位只核对输入片段，忽略大小写、空白和分隔线。L 是正文提取行号，P 是 PDF 物理页，W 是 Word 嵌图 OCR。定位成功仍需核实样本、分组和图板位置。</p>''']
 p.append(f'<p>{len(x["tasks"])} 个任务 · {len(x["issues"])} 条候选 · {sum(all(v["hits"]) for v in x["issues"])} 条双引文定位</p>')
 p.append('<details><summary>任务覆盖与异常</summary>'+''.join(f'<p>{h(k)}　{h(v)}</p>' for k,v in x['tasks'].items())+'</details>')
 for v in x['issues']:
    y={k:h(q) for k,q in v.items() if type(q)==str}
    p.append(('<article id="'+y['id']+('">' if all(v['hits']) else '" class="warn">'))+'''<small>{id} · {status}</small><br><b>{where}</b><p>{issue}</p><blockquote>{a}　{qa}<br>{b}　{qb}</blockquote>拟调取材料　{need}</article>'''.format(**y))
 (out/'index.html').write_text(''.join(p)+'</html>')
 print(x['tasks'],len(x['issues']),sum(all(v['hits']) for v in x['issues']))
if __name__=='__main__':main()
