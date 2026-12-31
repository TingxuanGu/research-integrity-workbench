"""Offline regressions. Run in the same interpreter as muse_prepare.py."""
from pathlib import Path
import json,tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from muse_review import review,locate
from muse_pack import check
from muse_tables import match
def main():
 t={'id':'Fig1','q':'study\n[L5] set size 17\n[P2] set size 16'}
 z=dict(a='L5',qa='set size 17',b='P2',qb='set size 16',where='1a',issue='mismatch',need='record')
 def make(row,reason='stop'):
    return dict(event='answer',id='Fig1',reason=reason,text=json.dumps([row]))
 assert review([t],[make(z)])['issues'][0]['hits']==[True,True]
 assert review([t],[make(dict(z,a='L25'))])['issues'][0]['hits']==[False,True]
 assert review([t],[make(dict(z,qb='set size 18'))])['issues'][0]['hits']==[True,False]
 assert review([t],[make(z,'length')])['unparsed']
 assert review([t],[])['tasks']['Fig1']=='未完成'
 assert review([t],[make({})])['unparsed']
 for s in ['someone@example.org','/Users/example','Patient ID 1','https://test.invalid']:
    try:check(s)
    except ValueError:continue
    raise ValueError('identifier filter')
 word=lambda t,x,y:dict(text=t,x0=x,x1=x+5,top=y)
 header=[word('Pvalue',32,10),word('Hazard',60,10)]
 row=[word('GENE',12,20),word('0.015',32,20),word('1.100(0.900-1.400)',62,20)]
 assert match(header+row)[0]['review'] and not match(row)
 assert not match(header+row[:2]+[word('1.200(1.100-1.400)',62,20)])[0]['review']
 assert not match(header+row[:2]+[word('1.200(1.100-1.400)',62,26)])
 z.pop('qb')
 d=review([t],[make(z)])['issues'][0]
 assert d['hits']==[True,False] and d['missing']==['qb']
 print('15 offline assertions passed')
if __name__=='__main__':main()
