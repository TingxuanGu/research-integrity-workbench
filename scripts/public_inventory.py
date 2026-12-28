"""Explicit, metadata-only inventory of public paper files (Europe PMC, PMC AWS, BioStudies)."""
import argparse, datetime, json, re, sys, time, urllib.request, urllib.parse, urllib.error, xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

EPMC='https://www.ebi.ac.uk/europepmc/webservices/rest/search'
BIO='https://www.ebi.ac.uk/biostudies/api/v1/studies/'
S3='https://pmc-oa-opendata.s3.amazonaws.com/'
DOI=re.compile(r'10\.\d{4,9}/[^\s"<>]+',re.I)
PMC=re.compile(r'PMC[1-9]\d{0,10}',re.I)
TABLES={'.xlsx','.xls','.xlsm','.xlsb','.csv','.tsv','.tab','.txt','.parquet','.h5ad','.h5','.mtx'}
COMPRESSED={'.gz','.zip','.tgz','.tar','.bz2','.7z'}
HOSTS={'www.ebi.ac.uk','pmc-oa-opendata.s3.amazonaws.com'}

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url=urllib.parse.urlsplit(newurl)
        if url.scheme!='https' or url.hostname not in HOSTS or url.username or url.password or url.port not in (None,443):
            raise ValueError('Unexpected metadata redirect; stopped')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

OPENER=urllib.request.build_opener(SafeRedirect())
def request(url):
    u=urllib.parse.urlsplit(url)
    if u.scheme!='https' or u.hostname not in HOSTS or u.username or u.password or u.port not in (None,443): raise ValueError('Unexpected metadata endpoint')
    req=urllib.request.Request(url,headers={'User-Agent':'PublishedPaperIntegrityPublicInventory/1.0','Accept':'application/json, application/xml'})
    with OPENER.open(req,timeout=25) as response:
        data=response.read(12*1024*1024+1)
        if len(data)>12*1024*1024: raise ValueError('Metadata exceeds 12 MiB limit')
        return data

def get_json(url): return json.loads(request(url))
def ident(s):
    s=s.strip()
    if s.lower().startswith('https://doi.org/'):s=s[16:]
    if PMC.fullmatch(s):return 'pmcid',s.upper()
    if DOI.fullmatch(s) and len(s)<=300:return 'doi',s.lower()
    raise ValueError('Accept exact public DOI or PMCID only')

def classify(path):
    n=PurePosixPath(path).name.lower()
    if re.fullmatch(r'pmc\d+\.\d+\.(txt|xml|json|pdf)',n):return 'article'
    suf=PurePosixPath(n).suffix
    if suf in TABLES:return 'candidate_table_or_matrix'
    if suf in COMPRESSED:return 'archive_uninspected'
    return 'other_file'

def safe_path(path):
    return isinstance(path,str) and bool(path) and not path.startswith('/') and '\\' not in path and all(s not in ('','.','..') for s in path.split('/')) and not any(ord(c)<32 for c in path)

def epmc_resolve(key,value):
    query=('DOI:"'+value+'"') if key=='doi' else 'PMCID:'+value
    url=EPMC+'?'+urllib.parse.urlencode({'query':query,'format':'json','resultType':'core','pageSize':25})
    data=get_json(url)
    exact=[r for r in data.get('resultList',{}).get('result',[]) if str(r.get(key,'')).casefold()==value.casefold()]
    identities={(r.get('doi'),r.get('pmcid')) for r in exact}
    if not exact or len(identities)!=1 or data.get('hitCount',0)>25:
        return {'status':'unresolved_or_ambiguous','query_url':url,'exact_matches':len(exact),'total_hits':data.get('hitCount')}
    r=exact[0]; return {'status':'resolved','query_url':url,**{k:r.get(k) for k in ('doi','pmcid','pmid','title','journalTitle','pubYear','isOpenAccess','hasSuppl','license')}}

def pmc_objects(pmcid):
    files=[]; token=None; prefix=pmcid+'.'; pages=0
    for _ in range(10):
        p={'list-type':'2','prefix':prefix,'max-keys':1000}
        if token:p['continuation-token']=token
        root=ET.fromstring(request(S3+'?'+urllib.parse.urlencode(p)));pages+=1
        for c in root.findall('{*}Contents'):
            k=c.findtext('{*}Key') or ''
            if not safe_path(k) or not re.match(re.escape(pmcid)+r'\.\d+/',k):continue
            files.append({'source':'PMC_AWS','path':k,'version':k.split('/')[0],'size_bytes':int(c.findtext('{*}Size') or 0),'etag':c.findtext('{*}ETag'),'last_modified':c.findtext('{*}LastModified'),'url':S3+urllib.parse.quote(k,safe='/'),'kind':classify(k)})
        if root.findtext('{*}IsTruncated')!='true':return {'status':'listed' if files else 'no_objects','pages':pages,'files':files}
        token=root.findtext('{*}NextContinuationToken')
        if not token:break
    return {'status':'partial_listing_limit','pages':pages,'files':files}

def bio_files(pmcid):
    accession='S-E'+pmcid; url=BIO+accession
    try: data=get_json(url); info=get_json(url+'/info')
    except urllib.error.HTTPError as e:
        if e.code==404:return {'status':'not_found','accession':accession,'files':[]}
        raise
    if data.get('accno')!=accession or info.get('isPublic') is not True:return {'status':'unverified_or_nonpublic','accession':accession,'files':[]}
    base=info.get('httpLink',''); u=urllib.parse.urlsplit(base)
    if u.scheme!='https' or u.hostname!='ftp.ebi.ac.uk' or u.username or u.password or u.port not in (None,443) or not u.path.startswith('/pub/databases/biostudies/') or not u.path.endswith('/'+accession) or u.query or u.fragment:raise ValueError('Unexpected BioStudies file root')
    files=[]; seen=set()
    def walk(x):
        if isinstance(x,list):
            for v in x:walk(v)
        elif isinstance(x,dict):
            if x.get('type')=='file' and safe_path(x.get('path')):
                k=x['path']
                if k not in seen:
                    seen.add(k);files.append({'source':'BioStudies','path':k,'version':info.get('modified'),'size_bytes':x.get('size'),'url':base.rstrip('/')+'/Files/'+urllib.parse.quote(k,safe='/'),'kind':classify(k)})
            else:
                for v in x.values():walk(v)
    walk(data.get('section',{})); expected=info.get('files')
    return {'status':'listed' if isinstance(expected,int) and len(files)==expected else 'partial_or_unverified_count','accession':accession,'reported_files':expected,'files':files}

def inventory(key,value):
    out={'input_type':key,'input':value,'retrieved_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'errors':[],'sources':{}}
    try:out['paper']=epmc_resolve(key,value)
    except Exception as e:out['paper']={'status':'resolver_failed'};out['errors'].append({'stage':'EuropePMC','error':str(e)})
    pmcid=out['paper'].get('pmcid') or (value if key=='pmcid' else None)
    if not pmcid or not PMC.fullmatch(pmcid) or out['paper']['status']!='resolved':
        out['status']='unresolved';return out
    for name,fn in [('PMC_AWS',pmc_objects),('BioStudies',bio_files)]:
        try:out['sources'][name]=fn(pmcid)
        except Exception as e:out['sources'][name]={'status':'failed','files':[]};out['errors'].append({'stage':name,'error':str(e)})
    out['status']='metadata_only_with_gaps' if out['errors'] or any(v['status']!='listed' for v in out['sources'].values()) else 'metadata_only'
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('ids',nargs='+',help='Exact public DOI or PMCID (max 20)');p.add_argument('--out',required=True,type=Path,help='New JSON file in the project results directory');a=p.parse_args()
    if len(a.ids)>20:p.error('max 20 identifiers per run')
    try: ids=list(dict.fromkeys(ident(v) for v in a.ids))
    except ValueError as e:p.error(str(e))
    if a.out.exists() or a.out.is_symlink() or not a.out.parent.is_dir():p.error('output must be a new file in an existing directory')
    records=[]
    for i,(key,value) in enumerate(ids):
        if i:time.sleep(.2)
        records.append(inventory(key,value))
    report={'schema_version':1,'scope':'public_metadata_only','notes':['No original datasets downloaded, parsed, compared, or uploaded.','Listed files may be duplicate mirrors, unavailable, derived, or subject to license/access restrictions. No file-level reuse permission established.','Confirm article version, individual file license and assay meaning before downloading. ETags are not SHA-256. No global fingerprint index.'], 'records':records}
    with a.out.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    for r in records:
        counts={k:sum(x['kind']=='candidate_table_or_matrix' for x in v['files']) for k,v in r['sources'].items()};print(r['input'],r['status'],counts)
    return 0 if all(x['status']=='metadata_only' for x in records) else 2

if __name__=='__main__':sys.exit(main())
