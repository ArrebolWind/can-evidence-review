"""Inspect a verified model's header and local CPU runtime. Never map the tensors."""
import collections
import hashlib
import json
from pathlib import Path
import struct
import subprocess

BASE=Path(__file__).resolve().parent
def header(stream):
    magic,version,count,nkv=struct.unpack('<4sIQQ',stream.read(24))
    if (magic,version)!=(b'GGUF',3) or count>5000 or nkv>5000:raise ValueError('unsupported header')
    def take(fmt):
        return struct.unpack('<'+fmt,stream.read(struct.calcsize('<'+fmt)))[0]
    def string():
        n=take('Q')
        if n>1024000:raise ValueError('oversized metadata')
        return stream.read(n).decode('utf8','replace')
    formats=['B','b','H','h','I','i','f','?',None,None,'Q','q','d']
    selected={'general.architecture','general.file_type','general.quantization_version','general.name',
              'general.size_label','spark2_5.block_count','spark2_5.context_length'}
    metadata={}
    for _ in range(nkv):
        name=string()
        kind=take('I')
        if kind==9:
            subtype=take('I')
            n=take('Q')
            if n>900000:raise ValueError('oversized array')
            if subtype==8:
                for _ in range(n):stream.seek(take('Q'),1)
            else:
                stream.seek(n*struct.calcsize('<'+formats[subtype]),1)
            continue
        value=string() if kind==8 else take(formats[kind])
        if name in selected:metadata[name]=value
    tally=collections.Counter()
    for _ in range(count):
        string()
        dims=take('I')
        if dims>9:raise ValueError('unexpected dimensions')
        stream.seek(8*dims,1)
        tally[take('I')]+=1
        stream.seek(8,1)
    return {'gguf_version':version,'tensor_count':count,'tensor_types':dict(tally),'metadata':metadata}

if __name__=='__main__':
    asset=BASE/'models/Spark-X2.6-1.7B-Q4_K_M.gguf'
    with asset.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!='7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7':
            raise ValueError('incorrect weights')
        f.seek(0)
        info=header(f)
    if info['metadata']['general.file_type']!=15 or info['metadata']['general.architecture']!='spark2_5':
        raise ValueError('unexpected model type')
    original=subprocess.run([BASE/'vendor/llama/llama-server.exe','--version'],capture_output=True,timeout=15,check=True,
                            creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    info['runtime']=(original.stdout+original.stderr).decode('utf8','replace').strip().splitlines()
    info['mapping']='https://github.com/ggml-org/llama.cpp/blob/b13368/include/llama.h'
    print(json.dumps(info,ensure_ascii=False,indent=2))
