"""Render only approved page regions for inspection. Coordinates in reference canvas units."""
import json,zipfile,io,sys,base64,hashlib,re
from pathlib import Path
from PIL import Image
import pypdfium2
sys.path.insert(0,str(Path(__file__).resolve().parent))
from muse_guard import protect

from muse_pack import check
def pack(doc,pdf,txt,plan,out):
 from muse_sources import snapshot, bind
 sources = snapshot(doc, pdf, txt, plan)
 lines=txt.read_text().splitlines()
 protect(out, directory=True)
 out.mkdir(parents=True,exist_ok=False)
 imdir=out/'regions';imdir.mkdir()
 f=pypdfium2.PdfDocument(pdf)
 jobs=[];trace={};seen=set()
 for job in json.loads(plan.read_text()):
    k=job['id']
    if not k.isalnum() or k in seen:raise ValueError(k)
    seen.add(k);imgs=[];labels=[];records=[]
    for j,(key,box,desc) in enumerate(job['regions'],1):
        ix=int(key[1:]);x,y,a,b=box
        if ix<1 or not(0<=x<a and 0<=y<b):raise ValueError(box)
        if key[0]=='P':
            page=f[ix-1];w,h=page.get_size();scale=max(w,h)/600
            if a*scale>w+1 or b*scale>h+1:raise ValueError(box)
            crop=(x*scale,max(0,h-b*scale),max(0,w-a*scale),y*scale)
            im=page.render(scale=min(4,1240/max(a-x,b-y)/scale),crop=crop).to_pil().convert('RGB')
        elif key[0]=='W':
            with zipfile.ZipFile(doc) as z:
                src=Image.open(io.BytesIO(z.read(f'word/media/image{ix}.png')))
                if a>src.width or b>src.height:raise ValueError(box)
                im=src.crop(box).convert('RGB')
        else:raise ValueError(key)
        im.info.clear()
        p=imdir/f'{k}-{j}.png';im.save(p)
        raw=p.read_bytes();imgs.append(base64.b64encode(raw).decode())
        labels.append(f'图像{j} [{key}] {desc}')
        records.append(dict(file=str(p.relative_to(out)),source=key,box=box,sha=hashlib.sha256(raw).hexdigest(),size=im.size))
    citations=[]
    for n in job['lines']:
        if n<1 or not lines[n-1].startswith(f'L{n} '):raise ValueError(n)
        line=lines[n-1]
        if str(n) in job.get('excerpts',{}):
            bits=job['excerpts'][str(n)]
            if not bits or not all(part and part in line for part in bits):raise ValueError('not verbatim')
            line=f'L{n} 摘录 '+' … '.join(bits)
        if re.search('Ethics Committee|University|Professor|Hospital|Institute|ORCID|@|https?://',line,re.I):raise ValueError(n)
        citations.append(line)
    q='\n'.join([job['focus']]+labels+citations);check(q)
    trace[k]=dict(q=q,images=records,lines=job['lines'])
    t=dict(id=k,q=q)
    if imgs:t['images']=imgs
    jobs.append(t)
 for name,obj in [('review.json',trace),('packets.json',jobs)]:
    (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=1))
 if sources != snapshot(doc, pdf, txt, plan):
    raise ValueError('Source changed during rendering')
 bind(out, sources)
 print(len(jobs),hashlib.sha256((out/'packets.json').read_bytes()).hexdigest())
if __name__=='__main__':pack(*map(Path,sys.argv[1:]))
