"""Read only. Validate local panel provenance and keep incomplete jobs out of the findings."""
import base64,json,hashlib,html,sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

def digest(b):return hashlib.sha256(b).hexdigest()
def inspect(source):
 trace=json.loads((source/'review.json').read_text())
 jobs=json.loads((source/'packets.json').read_text())
 if not jobs or len(jobs)!=len(trace) or [x['id'] for x in jobs]!=list(trace):raise ValueError('plan mismatch')
 for j in jobs:
    v=trace[j['id']]
    if j['q']!=v['q'] or len(j.get('images',[]))!=len(v['images']):raise ValueError('inputs changed')
    for pic,meta in zip(j.get('images',[]),v['images']):
        path=(source/meta['file']).resolve()
        if path.parent!=(source/'regions').resolve() or not digest(base64.b64decode(pic,validate=True))==meta['sha']==digest(path.read_bytes()):raise ValueError('region changed')
 return trace,jobs
def parse(x,n):
 if x.get('reason')!='stop' or x.get('images')!=n:raise ValueError('incomplete or wrong image count')
 y=json.loads(x['text'])
 if not isinstance(y,dict) or not all(isinstance(y.get(k),list) and all(isinstance(t,str) for t in y[k]) for k in ('read','issues','uncertain')):raise ValueError('schema')
 return y
def gather(source,logs):
 trace,jobs=inspect(source)
 valid={};fail=[]
 for log in logs:
    for l in log.read_text().splitlines():
        x=json.loads(l)
        if x['event'] not in ('failed','answer'):continue
        k=x['id']
        if k in valid or k not in trace:raise ValueError('unknown id or duplicate after success')
        try:valid[k]=parse(x,len(trace[k]['images']))
        except (ValueError,KeyError):fail.append([log.name,k])
 return trace,valid,fail,[j for j in jobs if j['id'] not in valid]
def main(source,out,*logs):
 trace,valid,fail,missing=gather(source,logs)
 protect(out, directory=True)
 out.mkdir(parents=True,exist_ok=False)
 if missing:(out/'retry.json').write_text(json.dumps(missing,ensure_ascii=False,indent=1))
 res=dict(answers=valid,failed=fail,missing=[j['id'] for j in missing],input_sha=digest((source/'packets.json').read_bytes()),logs=[digest(p.read_bytes()) for p in logs])
 (out/'audited.json').write_text(json.dumps(res,ensure_ascii=False,indent=1))
 import os
 h=html.escape
 page=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>局部读图记录</title><style>body{margin:auto;padding:22px;max-width:1040px;color:#143639;background:#f4f5f2;font:16px/1.6 system-ui}section{padding:20px;background:white;margin:20px auto}img{max-height:270px;max-width:100%;object-fit:contain}summary{cursor:pointer;color:#116269}pre{white-space:pre-wrap;overflow-wrap:anywhere}b{color:#a64e20}</style><h1>Muse 逐题原始记录</h1><p>仅供内部复核。模型可能误读，空结果不代表通过。点击图像可查看原尺寸。</p>''']
 for k,t in trace.items():
    page.append(f'<section id="{h(k)}"><h2>{h(k)}</h2><p>{h(t["q"].splitlines()[0])}</p>')
    for im in t['images']:
        src=h(os.path.relpath(source/im['file'],out))
        page.append(f'<a href="{src}"><img loading="lazy" alt="{h(im["source"])}" src="{src}"></a> ')
    page.append('<details><summary>完整问题与输入文字</summary><pre>'+h(t['q'])+'</pre></details>')
    if k not in valid:page.append('<b>未完成，禁止结案</b>')
    else:
        for key,name in [('read','模型读数'),('issues','候选差异'),('uncertain','未确定')]:
            page.append('<b>'+name+'</b><ul>'+''.join('<li>'+h(v)+'</li>' for v in valid[k][key])+'</ul>')
    page.append('</section>')
 (out/'index.html').write_text('\n'.join(page)+'</html>')
 print(len(valid),'complete',len(missing),'missing',fail)
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
