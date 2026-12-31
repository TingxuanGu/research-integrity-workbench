"""Offline tests of assignment, fail-closed evidence checks and arithmetic."""
import sys,copy,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from muse_metrics import subseq,sums
from muse_join import bind
from muse_collect import parse
def rejects(fn):
 try:fn()
 except ValueError:return True
 return False
def test():
 a=json.loads((Path(__file__).parents[1]/'assets/panels-example.json').read_text())
 p,r=bind(copy.deepcopy(a['seed']),a['groups'])
 assert p[0]['lines']==[12,26] and r['Pair']['added']==['L26']
 assert rejects(lambda:bind(p,{'Pair':['L86']}))
 assert rejects(lambda:bind(p,{'bad':['P3']}))
 assert rejects(lambda:bind([p[0],p[0]],{}))
 b=copy.deepcopy(a['seed']);b[1]['excerpts']={'26':['local']}
 assert rejects(lambda:bind(b,a['groups']))
 assert sums({'x':5,'y':3,'z':9},[['x','y'],['z']])['difference']==-1
 assert sums({'x':0},[['x'],['missing']])=={'check':'incomplete'}
 assert sums({'x':0,'y':0},[['x'],['y']])['difference']==0
 assert len(subseq([1,1],[1],.1))==1
 assert len(subseq([1,2],[0,1.05,2.05],.1))==2
 assert len(subseq([1,2],[2,1],.1))==1
 q=dict(text='{"read":["a"],"issues":[],"uncertain":[]}',reason='stop',images=1)
 assert parse(q,1)['read']==['a']
 assert rejects(lambda:parse(q,0))
 assert rejects(lambda:parse(dict(q,reason='length'),1))
 assert rejects(lambda:parse(dict(q,text='{}'),1))
 print('15 v2 assertions passed')
if __name__=='__main__':test()
