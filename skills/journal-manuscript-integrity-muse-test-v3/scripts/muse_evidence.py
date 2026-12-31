"""Read locally prepared manuscript text, PDF text layer and Word label OCR. No network."""
from pathlib import Path
import subprocess,zipfile,re,sys,json,hashlib,os,concurrent.futures as cf
from lxml import etree
sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

def ocr(entry):
 n,png=entry
 env=dict(os.environ,OMP_THREAD_LIMIT='1')
 r=subprocess.run(['tesseract','stdin','stdout','-l','eng','--psm','11'],input=png,capture_output=True,env=env,timeout=90,check=True)
 return dict(path=n,sha256=hashlib.sha256(png).hexdigest(),text=r.stdout.decode().strip())
def extract(doc,pdf,out):
 protect(out, directory=True)
 out.mkdir(parents=True,exist_ok=False)
 with zipfile.ZipFile(doc) as z:
    files=[(p,z.read(p)) for p in z.namelist() if re.fullmatch(r'word/media/image\d+\.png',p)]
    if any(len(v)>20000000 for p,v in files):raise ValueError('image too large')
    rel=etree.fromstring(z.read('word/_rels/document.xml.rels'),etree.XMLParser(resolve_entities=False,no_network=True))
    links={e.get('Id'):e.get('Target') for e in rel}
    ps=etree.fromstring(z.read('word/document.xml'),etree.XMLParser(resolve_entities=False,no_network=True)).findall('.//{*}p')
    order=[]
    for j,p in enumerate(ps):
        for x in p.findall('.//{*}blip'):
            rid=next((v for k,v in x.attrib.items() if k.endswith('}embed')),None)
            order.append([j,links.get(rid),[''.join(t.text or '' for t in y.findall('.//{*}t'))[:70] for y in ps[j+1:j+6]]])
    (out/'order.json').write_text(json.dumps(order,ensure_ascii=False))
 pages=subprocess.check_output(['pdftotext','-raw',str(pdf),'-']).decode().rstrip('\f').split('\f')
 (out/'pages.json').write_text(json.dumps(pages,ensure_ascii=False))
 with cf.ThreadPoolExecutor(3) as pool:
    (out/'word_ocr.json').write_text(json.dumps(list(pool.map(ocr,files)),ensure_ascii=False))
if __name__=='__main__':extract(*map(Path,sys.argv[1:]))
