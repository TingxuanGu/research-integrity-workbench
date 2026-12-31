"""Given curator-defined experiment groups, place references in one job without guessing identities."""
from pathlib import Path
import json,sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from muse_guard import protect

def sources(j):
 return set(['L'+str(n) for n in j['lines']]+[v[0]+'@'+v[2] for v in j['regions']])
def bind(plan,groups):
 by_id={j['id']:j for j in plan}
 if len(by_id)!=len(plan):raise ValueError('nonunique id')
 reports={}
 for k,need in groups.items():
    if not need or k not in by_id:raise ValueError('unknown group')
    job=by_id[k];add=[]
    for name in need:
        if name in sources(job):continue
        loc=[j for j in plan if name in sources(j)]
        if not loc:raise ValueError('source not available '+name)
        if name.startswith('L'):
            n=int(name[1:])
            if any(str(n) in j.get('excerpts',{}) for j in loc):raise ValueError('place excerpts manually')
            job['lines'].append(n)
        else:
            matches=[v for j in loc for v in j['regions'] if v[0]+'@'+v[2]==name]
            if any(v!=matches[0] for v in matches):raise ValueError('ambiguous region')
            job['regions'].append(matches[0])
        add.append(name)
    if len(job['regions'])>4:raise ValueError('split into linked comparisons')
    reports[k]=dict(required=need,added=add,joined=set(need)<=sources(job))
 return plan,reports
if __name__=='__main__':
 plan,groups,out=map(Path,sys.argv[1:])
 result,report=bind(json.loads(plan.read_text()),json.loads(groups.read_text()))
 protect(out, directory=True)
 out.mkdir(exist_ok=False,parents=True)
 for n,v in [('plan',result),('coverage',report)]:
    (out/(n+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=1))
 print(len(report),'groups prepared. Review every new packet before use.')
