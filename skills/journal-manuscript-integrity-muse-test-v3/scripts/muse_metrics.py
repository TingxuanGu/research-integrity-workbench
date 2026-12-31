"""Local, source-linked diagnostics. A path is not a case. Coordinate boxes on long edge 600."""
from pathlib import Path
import json,sys,io,subprocess,re,random,hashlib
import pdfplumber
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

def subseq(a,b,eps):
 start=0;hits=[]
 for i,t in enumerate(a):
    for j in range(start,len(b)):
        if abs(t-b[j])<=eps:
            hits.append([i+1,j+1,round(abs(t-b[j]),4)])
            start=j+1;break
 return hits
def vector(page,t):
 s=max(page.width,page.height)/600
 def val(o,k):return o[k]/s
 def inside(o,b):return b[0]<val(o,'x0')<b[2] and b[1]<val(o,'top')<b[3]
 def ink(o):
    c=o['stroking_color']
    return isinstance(c,(tuple,list)) and len(c)==3 and max(c)-min(c)>.1
 if t['type']=='curves':
    colors=lambda region,width:sorted({tuple(z['stroking_color']) for z in page.lines+page.curves if z.get('stroke') and inside(z,region) and ink(z) and val(z,'width')>=width})
    paths=colors(t['plot'],10);key=colors(t['legend'],3)
    if not paths or not key:raise ValueError('insufficient paths')
    return dict(key=key,paths=paths,missing_colors=sorted(set(key)-set(paths)))
 pts=[(o['bottom']+o['top'])/(2*s) for o in page.objects[t['shape']] if inside(o,t['points']) and .3<val(o,'width')<3 and .3<val(o,'height')<3 and o['fill'] and not o['stroke']]
 if not pts:raise ValueError('empty marker set')
 if t['type']=='marks':
    txt=''.join(o['text'] for o in page.chars if inside(o,t['label']))
    return dict(markers=len(pts),positions=pts,label=txt)
 def axis(spec):
    x,box=spec
    cand=[z for z in page.lines if abs(val(z,'x0')-x)<.15 and box[1]<val(z,'top')<box[3] and val(z,'height')>30 and val(z,'width')<.1]
    if len(cand)!=1:raise ValueError('axis ambiguity')
    return [val(cand[0],k) for k in ('top','bottom')]
 (u,v),(m,n)=map(axis,zip(t['axis'],(t['line'],t['points'])))
 ends=[sorted(o['pts'])[t['end']][1]/s for o in page.lines if inside(o,t['line']) and abs(val(o,'width')-t['width'])<1]
 if not ends:raise ValueError('empty line set')
 aligned=[m+(y-u)*(n-m)/(v-u) for y in ends]
 pairs=subseq(aligned,pts,.5)
 rng=random.Random(42);perm=[]
 for _ in range(100):
    shuffled=pts.copy();rng.shuffle(shuffled);perm.append(len(subseq(aligned,shuffled,.5)))
 return dict(lines=len(ends),points=len(pts),axes=[[u,v],[m,n]],matched=len(pairs),pairs=pairs,aligned=aligned,positions=pts,tolerance=.5,shuffled_max=max(perm),tight=len(subseq(aligned,pts,.30)))
def digit(path,box):
 im=Image.open(path)
 x,y,a,b=box
 if not(0<=x<a<=im.width and 0<=y<b<=im.height):raise ValueError('outside')
 buf=io.BytesIO();im.crop(box).save(buf,format='PNG')
 out=subprocess.run(['tesseract','stdin','stdout','--psm','7','-c','tessedit_char_whitelist=0123456789'],input=buf.getvalue(),capture_output=True,check=True).stdout.decode().strip()
 return int(out) if out.isdecimal() else None
def sums(data,groups):
 if not all(data.get(x)!=None for g in groups for x in g):return {'check':'incomplete'}
 a,b=[sum(data[x] for x in g) for g in groups]
 return dict(left=a,right=b,difference=a-b)
def run(pdf,txt,regions,settings,out):
 protect(out)
 from muse_sources import verify
 verify(regions.parent, pdf=pdf, text=txt)
 cfg=json.loads(settings.read_text());r={'status':'MANUAL_REVIEW','configSHA256':hashlib.sha256(settings.read_bytes()).hexdigest()}
 with pdfplumber.open(pdf) as f:
    r['vectors']={t['name']:vector(f.pages[t['page']-1],t) for t in cfg.get('vectors',[])}
 r['ocr']={v['name']:digit(regions/Path(v['file']).name,v['box']) for v in cfg.get('ocr',[])}
 if 'sum' in cfg:r['sum']=sums(r['ocr'],cfg['sum'])
 lines=txt.read_text().splitlines();r['names']=[]
 for g in cfg.get('names',[]):
    d={n:[w for w in g['terms'] if re.search(r'(?<!\w)'+re.escape(w)+r'(?!\w)',lines[n-1],re.I)] for n in g['lines'] if g['entity'] in lines[n-1]}
    r['names'].append(dict(entity=g['entity'],by_line=d,compare=len({tuple(v) for v in d.values() if v})>1))
 with out.open('x') as f:json.dump(r,f,ensure_ascii=False,indent=1)
 print('Metrics saved for local review.')
if __name__=='__main__':run(*map(Path,sys.argv[1:]))
