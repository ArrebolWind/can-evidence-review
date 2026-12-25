"""Acquire the pinned public CPU runtime and Harness components in this directory."""
from pathlib import Path
import argparse
import base64
import hashlib
import io
import re
import tarfile
import time
import urllib.request
import zipfile

BASE=Path(__file__).resolve().parent
CACHE=BASE/'provenance'
VENDOR=BASE/'vendor'
REV='241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6'
SDK='ddd67f3efaed03ce55b81c9d9ebc81d057d1dfcc5baeb823dd86996bed6413fc'
CPU='llama-b13368-bin-win-cpu-x64.zip'
DIGEST='6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f'
INTEGRITY='tbZNuJrLwGUp3zshBtdy4W+ORxZuIh8a5ilyIEQDC5rY1f3U20JMry0Ll3WBzU58EZKsEuJFXhb5gwv8CsPvgA=='

def retrieve(name,url,size,checksum,download):
    target=CACHE/name
    if not target.exists():
        if not download:raise SystemExit('Missing '+name+'. Use --download-runtime after reviewing the sizes in README.')
        tmp=target.with_suffix(target.suffix+'.part')
        with urllib.request.urlopen(url,timeout=60) as r,tmp.open('wb') as out:
            while out.tell()<=size:
                chunk=r.read(112*1024)
                if not chunk:break
                out.write(chunk)
                time.sleep(1/16)
        if tmp.stat().st_size!=size or not checksum(tmp.read_bytes()):raise ValueError('archive mismatch '+name)
        tmp.replace(target)
    data=target.read_bytes()
    if len(data)!=size or not checksum(data):raise ValueError('archive mismatch '+name)
    print('validated',name,len(data))
    return data

def write(root,name,data):
    target=root/name
    if ('..' in name or ':' in name or '\\' in name or not target.resolve().is_relative_to(root.resolve())
        or not target.resolve().is_relative_to(BASE)):
        raise ValueError('unexpected archive path')
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        if target.read_bytes()!=data:raise ValueError('file differs from verified source '+name)
        return
    with target.open('xb') as stream:stream.write(data)

def main(download):
    CACHE.mkdir(exist_ok=True)
    sdk=retrieve('harness.zip','https://codeload.github.com/XHToken/spark-ace-harness/zip/'+REV,
                 4640125,lambda b:hashlib.sha256(b).hexdigest()==SDK,download)
    target=VENDOR/'spark-ace-harness'
    with zipfile.ZipFile(io.BytesIO(sdk)) as z:
        for item in z.infolist():
            if item.is_dir():continue
            name=item.filename.split('/',1)[1]
            if name.startswith('packages/core/src/') or name in ['LICENSE','NOTICE','pnpm-lock.yaml','packages/core/package.json']:
                write(target,name,z.read(item))
    lock=(target/'pnpm-lock.yaml').read_text(encoding='utf8')
    if not re.search(r'(?m)^  fflate@0\.8\.3:\s*resolution: \{integrity: sha512-'+re.escape(INTEGRITY),lock):
        raise ValueError('unexpected fflate integrity in upstream lock')
    dep=retrieve('fflate-0.8.3.tgz','https://registry.npmjs.org/fflate/-/fflate-0.8.3.tgz',
                 173034,lambda b:hashlib.sha512(b).digest()==base64.b64decode(INTEGRITY),download)
    with tarfile.open(fileobj=io.BytesIO(dep),mode='r:gz') as t:
        for member in t:
            if not member.isfile():continue
            name=member.name.removeprefix('package/')
            if name.endswith(('.js','.cjs','.mjs','LICENSE','package.json')):
                write(target/'packages/core/node_modules/fflate',name,t.extractfile(member).read())
    cpu=retrieve(CPU,'https://github.com/ggml-org/llama.cpp/releases/download/b13368/'+CPU,
                 27446602,lambda b:hashlib.sha256(b).hexdigest()==DIGEST,download)
    with zipfile.ZipFile(io.BytesIO(cpu)) as z:
        for item in z.infolist():
            name=item.filename.split('/')[-1]
            if item.is_dir():continue
            if name.lower().endswith('.dll') or name=='llama-server.exe' or name.startswith('LICENSE'):
                write(VENDOR/'llama',name,z.read(item))
    print('CPU and Harness components ready. No model was downloaded in this step.')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description='Check or fetch 32,259,761 bytes of fixed public runtime dependencies')
    ap.add_argument('--download-runtime',action='store_true')
    main(ap.parse_args().download_runtime)
