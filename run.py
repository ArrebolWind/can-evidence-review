"""Windows CPU-only reproduction driver. The model runs in a local, temporary server."""
import argparse
import contextlib
import ctypes
import datetime as dt
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import re
import secrets
import socket
import subprocess as sp
import sys
import time

ROOT=Path(__file__).resolve().parent
GGUF='Spark-X2.6-1.7B-Q4_K_M.gguf'
SHA='7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7'
LLAMA='llama-b13368-bin-win-cpu-x64.zip'
LLAMA_SHA='6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f'
FLAGS=['--offline','--no-webui','--no-mmproj','--no-slots','--alias',GGUF.removesuffix('.gguf'),
       '-t','2','-tb','2','-c','4096','-b','128','-ub','128','-ngl','0','--no-op-offload',
       '--no-kv-offload','--parallel','1','--threads-http','1','--cache-ram','0','--no-cache-prompt',
       '--poll','0','--poll-batch','0','--prio','-1','--reasoning','off','--reasoning-budget','0',
       '--no-context-shift','--jinja']

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def free_gib():
    class Memory(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[
            (x,ctypes.c_ulonglong) for x in ('total','available','swap','free_swap','virtual','free_virtual','extended')]
    m=Memory()
    m.length=ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):raise OSError('RAM check failed')
    return round(m.available/2**30,2)

def low_priority(handle):
    k=ctypes.windll.kernel32
    me=ctypes.c_void_p(handle)
    cpus=ctypes.c_size_t()
    system=ctypes.c_size_t()
    if not k.GetProcessAffinityMask(me,ctypes.byref(cpus),ctypes.byref(system)): raise OSError('cannot read affinity')
    bits=[1<<i for i in range(cpus.value.bit_length()) if (1<<i)&cpus.value][-2:]
    if not bits or not k.SetProcessAffinityMask(me,ctypes.c_size_t(sum(bits))): raise OSError('cannot restrict CPU')
    if not k.SetPriorityClass(me,sp.BELOW_NORMAL_PRIORITY_CLASS): raise OSError('cannot lower priority')
    return [v.bit_length()-1 for v in bits]

def request(port,path,key):
    client=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
    try:
        client.request('GET',path,headers={'Authorization':'Bearer '+key})
        res=client.getresponse()
        return res.status,res.read()
    finally: client.close()

def invoke(node,run,probe=False,evidence=False,retry=False):
    if sys.platform!='win32':raise SystemExit('This launcher expects Windows x64')
    if not re.fullmatch('her10-[a-z0-9-]{1,44}',run):raise SystemExit('use a new run ID beginning her10-')
    mask=low_priority(-1)
    tmp=ROOT/'.temp'
    tmp.mkdir(exist_ok=True)
    env={k:v for k,v in os.environ.items() if k.upper() in {'SYSTEMROOT','WINDIR','LANG'}}
    env.update({'TEMP':str(tmp),'TMP':str(tmp),'USERPROFILE':str(tmp),'HOME':str(tmp),
                'APPDATA':str(tmp),'LOCALAPPDATA':str(tmp),'CUDA_VISIBLE_DEVICES':'-1',
                'OMP_NUM_THREADS':'2','OPENBLAS_NUM_THREADS':'2','MKL_NUM_THREADS':'2','DO_NOT_TRACK':'1'})
    subprocess_flags=sp.CREATE_NO_WINDOW|sp.BELOW_NORMAL_PRIORITY_CLASS
    server=ROOT/'vendor/llama/llama-server.exe'
    if not server.is_file() or not node.is_file(): raise SystemExit('Missing Node or CPU runtime')
    if digest(ROOT/'provenance'/LLAMA)!=LLAMA_SHA:raise SystemExit('runtime archive checksum differs')
    if probe:
        check=sp.run([server,*FLAGS,'--version'],capture_output=True,cwd=ROOT,env=env,creationflags=subprocess_flags,timeout=20)
        print((check.stdout+check.stderr).decode('utf8','replace')[:500],mask,free_gib())
        raise SystemExit(check.returncode)
    if free_gib()<4.5:raise SystemExit('Needs at least 4.5 GiB available before model loading')
    weights=ROOT/'models'/GGUF
    if weights.stat().st_size!=1768720512 or digest(weights)!=SHA:raise SystemExit('model checksum differs')
    trace=ROOT/'runs'/run
    trace.mkdir(parents=True)
    metadata={'model_file':GGUF,'sha256':SHA,'runtime':LLAMA,'runtime_sha256':LLAMA_SHA,
              'launcher':platform.python_version(),'os':platform.platform(),'cpu_threads':2,'affinity':mask,
              'priority':'BelowNormal','flags':FLAGS,'free_gib_before':free_gib(),
              'started':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
    if os.name=='nt':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
            metadata['cpu']=winreg.QueryValueEx(k,'ProcessorNameString')[0].strip()
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    key=secrets.token_hex(32)
    cmd=[server,'--host','127.0.0.1','--port',str(port),'-m','models/'+GGUF,*FLAGS]
    t=time.perf_counter()
    with (trace/'server.private.log').open('xb') as out:
        proc=sp.Popen(cmd,cwd=ROOT,env={**env,'LLAMA_API_KEY':key},stdout=out,stderr=sp.STDOUT,
                      stdin=sp.DEVNULL,creationflags=subprocess_flags)
        try:
            metadata['affinity']=low_priority(proc._handle)
            while True:
                if proc.poll() is not None:raise RuntimeError('local server did not start, see private log')
                if time.perf_counter()-t>180:raise TimeoutError('model load took more than 180s')
                if free_gib()<1.6:raise MemoryError('low free RAM')
                with contextlib.suppress(OSError,http.client.HTTPException):
                    status,_=request(port,'/health',key)
                    if status==200:break
                time.sleep(.25)
            metadata['load_ms']=round(1000*(time.perf_counter()-t))
            status,info=request(port,'/v1/models',key)
            if status!=200:raise RuntimeError('no local model')
            metadata['served_models']=[i['id'] for i in json.loads(info)['data']]
            if GGUF.removesuffix('.gguf') not in metadata['served_models']:raise RuntimeError('unexpected local model')
            metadata['free_gib_loaded']=free_gib()
            print('Loaded in',metadata['load_ms'],'ms,',metadata['free_gib_loaded'],'GiB available',flush=True)
            with (trace/'client.log').open('xb') as logs:
                entry='retry.mjs' if retry else 'explore.mjs' if evidence else 'infer.mjs'
                host=sp.Popen([node,entry,run],cwd=ROOT,stdin=sp.DEVNULL,stdout=logs,stderr=sp.STDOUT,
                              creationflags=subprocess_flags,env={**env,'HER_LOCAL':f'http://127.0.0.1:{port}/v1',
                              'HER_KEY':key,'HER_PYTHON':sys.executable})
                try:
                    low_priority(host._handle)
                    while host.poll() is None:
                        if time.perf_counter()-t>4200:raise TimeoutError('local run time limit')
                        if free_gib()<1.6:raise MemoryError('low free RAM')
                        time.sleep(1)
                finally:
                    if host.poll() is None:host.terminate()
                    host.wait(timeout=10)
                metadata['host_exit']=host.returncode
                if host.returncode:raise RuntimeError('local workflow failed, see client log')
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=15)
            metadata['free_gib_after']=free_gib()
            metadata['finished']=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
            (trace/'machine.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf8')
    print((trace/'client.log').read_text(encoding='utf8')[-900:])

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--node',type=Path,required=True)
    args.add_argument('--run',default='her10-can')
    args.add_argument('--probe',action='store_true')
    group=args.add_mutually_exclusive_group()
    group.add_argument('--evidence',action='store_true',help='run a separate post-hoc prompt trial')
    group.add_argument('--retry-structure',action='store_true',help='one schema retry of the recorded exploratory JSON failure')
    options=args.parse_args()
    invoke(options.node.resolve(),options.run,options.probe,options.evidence,options.retry_structure)
