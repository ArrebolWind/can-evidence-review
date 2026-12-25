"""Fetch only the public HF artifact approved for this benchmark, with resume."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
ID = 'XHToken/Spark-X2.6-1.7B-GGUF'
REV = '547ea7e236a6021ff027eab8e393f1bc38b6de81'
NAME = 'Spark-X2.6-1.7B-Q4_K_M.gguf'
EXPECTED = '7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7'
SIZE = 1_768_720_512
RATE = 1800 * 1024
BASE = 'https://huggingface.co'
DEST = HERE / 'models' / NAME
META = HERE / 'provenance'
PART = DEST.with_suffix('.gguf.part')

def log(message):
    print(dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), message, flush=True)

def sanity():
    m = json.loads((META/'metadata.json').read_bytes())
    data = next(f for f in m['siblings'] if f['rfilename']==NAME)
    if (m['id'],m['sha'],m['cardData']['license'],m['private'],m['gated']) != (ID, REV,'apache-2.0',False,False):
        raise ValueError('public official model metadata mismatch')
    if (data['lfs']['sha256'],data['lfs']['size'],data['size']) != (EXPECTED,SIZE,SIZE):
        raise ValueError('model checksum metadata mismatch')
    for file,local in [('README.md','card.md'),('LICENSE','model-LICENSE')]:
        payload=(META/local).read_bytes()
        digest=hashlib.sha1(b'blob '+str(len(payload)).encode()+b'\x00'+payload).hexdigest()
        if digest != next(f['blobId'] for f in m['siblings'] if f['rfilename']==file):
            raise ValueError(file+' metadata mismatch')
    log(f'validated source={ID}@{REV} file={NAME} bytes={SIZE} max_rate={RATE}B/s license=Apache-2.0')

def pull():
    start_at = PART.stat().st_size if PART.exists() else 0
    if start_at >= SIZE:
        return
    if shutil.disk_usage(HERE).free < SIZE - start_at + 1_000_000_000:
        raise RuntimeError('insufficient local disk space')
    log(f'start byte={start_at}')
    headers = {'Accept-Encoding':'identity','User-Agent':'HER10-public-repro/1.0'}
    if start_at:
        headers['Range']=f'bytes={start_at}-'
    request=urllib.request.Request(f'{BASE}/{ID}/resolve/{REV}/{NAME}',headers=headers)
    with urllib.request.urlopen(request,timeout=75) as r:
        if not r.url.startswith('https://'):
            raise ValueError('secure download required')
        if start_at and (r.status!=206 or not r.getheader('Content-Range','').startswith(f'bytes {start_at}-')):
            raise ValueError('server cannot resume at requested offset')
        if r.getheader('Content-Length') and int(r.getheader('Content-Length')) != SIZE-start_at:
            raise ValueError('unexpected response length')
        total=start_at
        previous=time.monotonic()
        with PART.open('ab') as f:
            while total<SIZE:
                before=time.monotonic()
                block=r.read(min(128*1024,SIZE-total))
                if not block:
                    raise EOFError('premature EOF')
                if not total and block[:4]!=b'GGUF':
                    raise ValueError('unexpected format')
                f.write(block)
                total+=len(block)
                time.sleep(max(0,before+len(block)/RATE-time.monotonic()))
                if time.monotonic()-previous >= 45:
                    f.flush()
                    log(f'{total}/{SIZE} ({100*total/SIZE:.2f}%)')
                    previous=time.monotonic()

def main():
    sanity()
    DEST.parent.mkdir(exist_ok=True)
    if not DEST.exists():
        for attempt in range(6):
            try:
                pull()
                break
            except (OSError,EOFError) as exc:
                log(f'interrupted type={type(exc).__name__} status={getattr(exc,"code",None)}')
                if attempt==5: raise SystemExit(2)
                time.sleep(3*(attempt+1))
    target = DEST if DEST.exists() else PART
    if target.stat().st_size != SIZE:
        raise ValueError('model size mismatch')
    with target.open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
    if digest != EXPECTED: raise ValueError('model hash mismatch')
    if target==PART:
        os.replace(PART,DEST)
    log(f'verified bytes={SIZE} sha256={digest}')

if __name__=='__main__':
    main()
