"""Locate HR and P value pairs by y-coordinate, return review candidates, never assume CI/test identity."""
import re,json,sys,pdfplumber
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

def match(ws):
 out=[]
 for h in ws:
    if not re.fullmatch('p[-_]?value',h['text'],re.I):continue
    if not any(w['text'].lower()=='hazard' and abs(w['top']-h['top'])<2 and 0<w['x0']-h['x0']<95 for w in ws):continue
    for v in ws:
        m=re.fullmatch(r'(\d+\.\d+)[(](\d+\.\d+)[–−-](\d+\.\d+)[)]',v['text'])
        if not m or not (0<v['top']-h['top']<400 and 0<v['x0']-h['x0']<90):continue
        same=[w for w in ws if abs(w['top']-v['top'])<1.6]
        pv=[w for w in same if abs(w['x0']-h['x0'])<8 and re.fullmatch(r'0\.\d+',w['text'])]
        genes=[w for w in same if 0<h['x0']-w['x0']<52 and re.match(r'[a-zA-Z]',w['text'])]
        if len(pv)!=1 or not genes:continue
        name=max(genes,key=lambda w:w['x1'])['text']
        hr,l,u=map(float,m.groups());p=float(pv[0]['text'])
        out.append(dict(name=name,hr=hr,lower=l,upper=u,p=p,y=round(v['top'],2),review=(l<=1<=u and p<.05) or not l<=hr<=u))
 return out
if __name__=='__main__':
 with pdfplumber.open(sys.argv[1]) as f:
    t=[dict(page=i,**r) for i,p in enumerate(f.pages,1) for r in match(p.extract_words(x_tolerance=1,y_tolerance=1))]
 protect(Path(sys.argv[2]))
 with Path(sys.argv[2]).open('x') as f:json.dump(t,f,indent=1)
 print('rows',len(t),'review',sum(r['review'] for r in t))
