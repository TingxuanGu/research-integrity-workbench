"""Offline coverage inventory. Referenced does not mean fully checked."""
from pathlib import Path
import os
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from muse_guard import protect

from muse_run import preflight,read,write,ensure,digest

def inventory(current,src,out):
    os.umask(0o077)
    protect(out)
    from muse_sources import verify
    jobs,_,sha=preflight(src)
    sources = verify(src, current=current, expected_packet=sha)
    trace=read(src/'review.json')
    lines=(current/'numbered.txt').read_text().splitlines()
    pages=read(current/'evidence/pages.json')
    words=read(current/'evidence/word_ocr.json')
    references={f'L{i}' for i,t in enumerate(lines,1) if t.partition(' ')[2].strip()}
    references.update('P'+str(i+1) for i in range(len(pages)))
    references.update('W'+re.search(r'image(\d+)\.png',w['path'])[1] for w in words)
    hits={}
    for job in jobs:
        k=job['id']
        t=trace[k]
        tags=['L'+str(i) for i in t['lines']]+[p['source'] for p in t['images']]
        ensure(all(t in references for t in tags))
        for tag in tags:
            hits.setdefault(tag,[]).append(k)
    uncovered=sorted(references-set(hits))
    write(out,dict(input_sha=sha,review_sha=digest((src/'review.json').read_bytes()),
                   sources=sources,referenced=hits,unreferenced=uncovered,
                   note='仅统计行号、PDF 物理页和 Word 内嵌 PNG 引用，局部引用不能证明整页覆盖。'))
    print('Referenced',len(hits),'unreferenced',len(uncovered),'tasks',len(jobs))

if __name__=='__main__':
    try:
        inventory(*map(Path,sys.argv[1:]))
    except Exception as exc:
        raise SystemExit('Coverage not verified. '+type(exc).__name__)
