"""Build a private, reviewable list of source-located evidence packets without sending anything."""
import re,json,sys,subprocess,hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

class IdentifierFound(ValueError):
    """A possible identifier was found. Never echo the matching material."""


def check(s):
 import unicodedata
 s = unicodedata.normalize("NFKC", s)
 s = re.sub(r"(?<=[一-鿿])\s+(?=[一-鿿])", "", s)
 if re.search(r'(?:作者|署名|姓名|工作单位|作者单位|所属单位|所属机构)\s*[:：]|出生(?:日期|年月)|'
              r'(?:受试者|受试人|研究对象|参与者|志愿者|病人|患者|样本)(?:编[号码]|代码|ID)|'
              r'(?:大学|附属医院|人民医院)|\b(?:full[ _-]*name|date[ _-]*of[ _-]*birth|DOB|'
              r'(?:participant|subject|patient|case)[ _-]*(?:id|code|name|number|no\.?))\b', s, re.I):
    raise IdentifierFound('Potential identifier: redact locally and rebuild')
 if re.search(r'病案号|住院号|门诊号|身份证|患者编号|病例号|患者姓名|联系电话|通讯作者|电子邮箱|(?:^|[^0-9])(?:1[3-9][0-9]{9}|[0-9]{17}[0-9xX])(?:$|[^0-9])|[a-z]+://|www\.|/home/|/Volumes/|[^\s@]+@[^\s@]+',s,re.I):
    raise IdentifierFound('Potential identifier: review the packet locally')
 if re.search(r'[\w.+-]+@[\w.-]+|https?://|/Users/|\b(?:Dr\.|Professor|University|Hospital|Institute|ORCID|patient\s*ID|MRN)\b',s,re.I):
    raise IdentifierFound('Potential identifier: review the packet locally')
def build(base,pdf,plan):
 lines=(base/'base/manuscript.txt').read_text().splitlines()
 ocr={int(re.search(r'image(\d+)',e['path'])[1]):e['text'] for e in json.loads((base/'evidence/word_ocr.json').read_text())}
 pages=subprocess.check_output(['pdftotext','-layout',str(pdf),'-']).decode().rstrip('\f').split('\f')
 def clean(s):
    s=re.sub(r'[^.]*?(?:Ethics Committee|University|Hospital|Professor|Institute)[^.]*\.',' [institution removed].',s,flags=re.I)
    return re.sub(r'\s+',' ',s).strip()
 def compact(s):
    return '\n'.join(re.sub(r' {2,}',' | ',line.strip()) for line in s.splitlines() if line.strip())
 jobs=[]
 for t in plan:
    src={}
    for n in t['lines']:
        assert 1<=n<=len(lines)
        src['L'+str(n)]=clean(lines[n-1])
    for n in t['pages']:
        assert 1<=n<=len(pages)
        v=compact(pages[n-1])
        src['P'+str(n)]=v if len(v)<=5200 else v[:2600]+'\n[中段省略]\n'+v[-2600:]
    for n in t['word']:src['W'+str(n)]=compact(ocr[n])
    q=t['focus']+'\n'+'\n'.join('['+k+'] '+v for k,v in src.items())
    check(q)
    assert len(q)<35000
    jobs.append(dict(id=t['id'],q=q))
 assert len(set(j['id'] for j in jobs))==len(jobs)
 return jobs
if __name__=='__main__':
 base,pdf,plan,out=map(Path,sys.argv[1:])
 jobs=build(base,pdf,json.loads(plan.read_text()))
 protect(out)
 with out.open('x') as f:json.dump(jobs,f,ensure_ascii=False,indent=1)
 print(len(jobs),max(len(j['q']) for j in jobs),hashlib.sha256(out.read_bytes()).hexdigest())
