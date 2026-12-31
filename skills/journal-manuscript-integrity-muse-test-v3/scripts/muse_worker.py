import concurrent.futures as cf,os,socket,time,json,threading,tempfile,subprocess as sp,sys,signal,urllib.request as url,urllib.error,re
from pathlib import Path
from time import monotonic as now
index,n,k,binary,models,mode,cache,hostname=sys.argv[1:]
n=int(n);ctx=int(k)*1024
os.umask(0o077)
if not __debug__ or os.uname().nodename != hostname or not index.isdecimal():
    raise SystemExit('Unexpected host or runtime')
model='muse-glimmer-1.5:30b-gguf-bf16'
def smi(fields):
    return sp.check_output(['nvidia-smi','-i',index,'--query-gpu='+fields,'--format=csv,noheader,nounits'],text=True).strip().split(', ')
def device_ready(total_mib):
    return float(total_mib) >= 70 * 1024
def stats():return list(map(float,smi('memory.used,memory.free,temperature.gpu,power.draw,utilization.gpu')))
out_lock=threading.Lock()
def emit(event,**v):
    with out_lock:print(json.dumps(dict(event=event,device=index,n=n,k=k,cache=cache,**v),separators=(',',':')),flush=True)
def req(port,path,body=None,timeout=480):
    r=url.Request('http://127.0.0.1:%d/%s'%(port,path),None if body==None else json.dumps(body).encode(),{'Content-Type':'application/json'})
    class LocalOnly(url.HTTPRedirectHandler):
        def redirect_request(self,*args):raise ValueError("no redirect")
    return url.build_opener(url.ProxyHandler({}),LocalOnly()).open(r,timeout=timeout)
def fetch(port,path,body=None,timeout=8):
    with req(port,path,body,timeout) as r:return json.load(r)
def require(condition, reason):
    if not condition:
        emit("unavailable", reason=reason)
        raise SystemExit(1)


def precheck():
    require(sys.platform.startswith("linux"), "platform")
    require(Path(binary).is_file() and os.access(binary, os.X_OK), "binary")
    require(Path(models).is_dir() and os.access(models, os.R_OK | os.X_OK), "models")
    require(os.access("/dev/shm", os.W_OK | os.X_OK), "shm")
    try:
        device = smi("uuid,name,memory.total,driver_version")
        current = stats()
    except (OSError, ValueError, sp.CalledProcessError):
        require(False, "device")
    require(len(device) == 4 and device_ready(device[2]), "capacity")
    require(current[0] < 500, "busy")
    if mode == "doctor":
        require(current[2] < 53, "temperature")
    try:
        require(not fetch(11434, "api/ps")["models"], "resident")
    except urllib.error.URLError as exc:
        # A standalone installation can have no resident service.
        require(isinstance(exc.reason, ConnectionRefusedError), "service")
    except (KeyError, ValueError, OSError):
        require(False, "service")
    return device


uuid,desc,mem,driver = precheck()
if mode == "doctor":
    emit("available")
    raise SystemExit(0)


def stop(p):
    if p.poll()==None:
        try:os.killpg(p.pid,signal.SIGTERM)
        except ProcessLookupError:return
        try:p.wait(timeout=20)
        except sp.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL);p.wait()
def interrupt(*args):raise SystemExit('interrupted')
for sig in (signal.SIGTERM,signal.SIGHUP):signal.signal(sig,interrupt)
def test(root):
    assert mode in ("low","high") and __debug__
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    for _ in range(150):
        v=stats()
        if v[0]<500 and v[2]<53:break
        if v[0]>=500:raise RuntimeError('GPU in use '+str(v))
        time.sleep(1)
    else:raise RuntimeError('GPU not cool')
    env=dict({k:v for k,v in os.environ.items() if k in ("PATH","LANG","LD_LIBRARY_PATH")},HOME=str(root),CUDA_CACHE_PATH=str(root/'cuda-cache'),CUDA_VISIBLE_DEVICES=uuid,OLLAMA_MODELS=models,OLLAMA_HOST='127.0.0.1:'+str(port),OLLAMA_NUM_PARALLEL=str(n),OLLAMA_MAX_LOADED_MODELS='1',OLLAMA_NOPRUNE='1',OLLAMA_NO_CLOUD='1',OLLAMA_FLASH_ATTENTION='1',OLLAMA_KV_CACHE_DISK_SIZE='0',OLLAMA_KV_CACHE_TYPE=cache)
    log=root/'ollama.log'
    t0=now()
    with log.open('w') as f:p=sp.Popen([binary,'serve'],env=env,stdout=f,stderr=f,start_new_session=True)
    done=threading.Event()
    therm=[]
    # Only the temporary server's private process group can be paused. Keep thermal exit.
    pauses=[]
    def monitor():
        paused=None
        def resume():
            nonlocal paused
            if paused is not None:
                try:os.killpg(p.pid, signal.SIGCONT)
                except ProcessLookupError:pass
                end=now()
                pauses.append((paused,end))
                emit('cool-end',seconds=end-paused)
                paused=None
        try:
            while not done.wait(.80):
                if p.poll()!=None:return
                s=stats();therm.append([now()]+s)
                if s[2]>=80:
                    resume();emit('thermal-stop',sensor=s);stop(p);return
                if paused is None and s[2]>=77:
                    if os.getpgid(p.pid)!=p.pid or os.getsid(p.pid)!=p.pid:raise RuntimeError('group')
                    os.killpg(p.pid,signal.SIGSTOP)
                    paused=now()
                    emit('cool',temperature=s[2])
                elif paused is not None:
                    if s[2]<=65:resume()
                    elif now()-paused>120:raise RuntimeError('cooling timeout')
        except Exception as exc:
            resume();emit('safety-stop',reason=type(exc).__name__);stop(p);return
        finally:resume()
    def held(start):
        return sum(max(0,y-max(start,x)) for x,y in pauses)
    th=threading.Thread(target=monitor,daemon=True);th.start()
    try:
        emit('start',gpu=desc,mem=mem,driver=driver,time=time.strftime('%F %T'),state=v)
        for _ in range(140):
            if p.poll()!=None:raise RuntimeError('server quit')
            try:ver=fetch(port,'api/version');break
            except OSError:time.sleep(.2)
        else:raise TimeoutError('no server')
        meta=next(x for x in fetch(port,'api/tags')['models'] if x['name']==model)
        assert meta['details']['quantization_level']=='BF16';emit('tag',digest=meta['digest'],model=model,precision=meta['details']['quantization_level']);assert meta['digest'].split(':')[-1]=='f768d50e1b7aac766d3e24d18ed785e0ab74a9938c1305cc002bd62dc4c5040c'
        body=dict(model=model,messages=[dict(role='user',content='只回答数字，5+6等于几？')],think=mode,options=dict(num_ctx=ctx,num_batch=512,num_predict=256,temperature=0,seed=42),stream=True,keep_alive='5m')
        with req(port,'api/chat',body) as f:
            for l in f:
                x=json.loads(l)
                if 'error' in x: raise RuntimeError(x['error'])
        logtext=log.read_text()
        actual=re.findall(r'n_slots = (\d+), n_ctx_slot = (\d+)',logtext)[-1]
        runner=int(re.findall(r'listening on http://(?:localhost|127\.0\.0\.1):(\d+)',logtext)[-1])

        backend=re.findall(r'offloaded (\d+/\d+) layers to GPU',logtext)
        emit('loaded',batch=re.findall(r'n_batch + = (\d+)',logtext)[:2],seconds=now()-t0,version=ver,tag=meta['digest'],state=stats(),slots=actual,layers=backend,vision=re.findall(r'mtmd_backends: using (\S+)',logtext),device_name=re.findall(r'CUDA0\s*:\s*(NVIDIA [^(]+)',logtext)[:2],kv=re.findall(r'K \((\w+)\):',logtext)[:4])
        assert tuple(map(int,actual))==(n,ctx)
        assert backend[-2:]==['53/53','6/6'],'CPU offload'
        assert re.findall(r'mtmd_backends: using (\S+)',logtext)==['CUDA0']
        emit("ready",level=mode)
        probe=json.loads(input())
        if probe:
            body=dict(model=model,messages=[dict(role="user",content="只转录图片中的五位数字，不加说明。",images=[probe])],think="low",options=dict(num_ctx=ctx,num_batch=512,num_predict=1024,temperature=0,seed=42),stream=False,keep_alive='5m')
            result=fetch(port,"api/chat",body,timeout=300)
            assert result["model"]==model and result["done_reason"]=="stop"
            assert result["message"]["content"].strip()=="58247"
        emit("checked",level=mode,visual=bool(probe))
        packet=json.loads(input());assert packet["jobs"]
        def lane(job):
            msg=dict(role='user',content=job['q'])
            if 'images' in job:
                assert 1<=len(job['images'])<=4
                msg['images']=job['images']
            assert set(job)-{'images'}=={'id','q','level'}
            assert job['level']==mode
            start=now()
            payload=dict(model=model,messages=[dict(role='system',content=packet['sys']),msg],think=job['level'],options=dict(num_ctx=ctx,num_batch=512,num_predict=(2350 if mode=='low' else 10240),seed=42,temperature=0),stream=False,keep_alive='5m')
            try:
                out=fetch(port,'api/chat',payload,timeout=1500)
                assert out['model']==model and payload['think']==mode;emit('answer',level=payload['think'],cap=payload['options']['num_predict'],model=out['model'],id=job['id'],images=len(msg.get('images',[])),text=out['message']['content'],generated=out['eval_count'],prompt=out['prompt_eval_count'],reason=out.get('done_reason'),elapsed=now()-start,held=held(start))
            except Exception as e:emit('failed',id=job['id'],error=type(e).__name__)
        for phase in ('images','text'):
            items=[i for i in packet["jobs"] if ('images' in i)==(phase=='images')]
            if not items:continue
            t=now()
            active=0
            step=min(3,n)
            for start in range(0,len(items),step):
                if (start or phase=='text') and p.poll()==None:
                    temp=stats()[2]
                    if temp>=61:
                        emit('pause',temperature=temp)
                        for _ in range(165):
                            time.sleep(1.5)
                            if stats()[2]<=54:break
                        else:raise RuntimeError('cooling timeout')
                if p.poll()!=None:raise RuntimeError('interrupted')
                tic=now()
                with cf.ThreadPoolExecutor(n) as pool:list(pool.map(lane,items[start:start+step]))
                active+=now()-tic
                emit('batch',phase=phase,active=now()-tic,held=held(tic),temperature=stats()[2])
                if p.poll()!=None:raise RuntimeError('stopped')
            emit('phase',phase=phase,seconds=now()-t,active=active)
    except Exception as e:
        msg=type(e).__name__
        emit('error',message=msg,exception=type(e).__name__)
        raise
    finally:
        done.set();th.join(timeout=4);stop(p)
        emit('stopped',elapsed=now()-t0,sensors=therm)
with tempfile.TemporaryDirectory(prefix='muse-private-',dir='/dev/shm') as td:test(Path(td))
