"""Local test entry. Never submits requests to a model."""
from pathlib import Path
import json,sys,subprocess as sp,argparse,os
sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

def main():
 os.umask(0o077)
 p=argparse.ArgumentParser()
 for name in ('manuscript','figures','out'):p.add_argument(name,type=Path)
 a=p.parse_args()
 doc,pdf,out=[x.resolve() for x in (a.manuscript,a.figures,a.out)]
 if doc.suffix.lower()!='.docx' or pdf.suffix.lower()!='.pdf' or not all(f.is_file() for f in (doc,pdf)):p.error('DOCX and PDF required')
 protect(out, directory=True)
 out.mkdir(parents=True,exist_ok=False)
 def run(name,*params):sp.run([sys.executable,'-B',str(Path(__file__).with_name(name+'.py')),*map(str,params)],check=True,stdout=sp.DEVNULL)
 from muse_sources import hashes, checksum
 originals = dict(docx=doc, pdf=pdf)
 before = hashes(originals)
 mode='screen' if os.environ.get('PAPER_FRAUD_AUDITOR_ROOT') else 'off'
 run('prepare_case',doc,'--out-dir',out/'base','--integrity',mode)
 run('muse_evidence',doc,pdf,out/'evidence')
 run('muse_tables',pdf,out/'hr.json')
 lines=(out/'base/manuscript.txt').read_text().splitlines()
 (out/'numbered.txt').write_text('\n'.join(f'L{i}  {s}' for i,s in enumerate(lines,1)))
 if before != hashes(originals):
    raise ValueError("Source changed during preparation")
 before["text"] = checksum(out/"numbered.txt")
 (out/"inputs.json").write_text(json.dumps(before))
 print('Local stage complete. Confirm each mapping against the source. No model request sent.')
if __name__=='__main__':main()
