"""Shared definitions for the single registered historical pass. Paths supplied by the owner."""
import gzip
import hashlib
import json
import math
import os
import resource
import time
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent
NATIVE = Path(os.environ['NATIVE_RESULTS'])
BOARDS = Path(os.environ['BOARD_CACHE'])
H2 = Path(os.environ['H2_ARCHIVE'])
S = ('0', '0.5', '1')
WEEKS = (9, 10, 11, 12)
PIN = '07afdb8db45b99516ad19744671663015822ae7b'
CATS = ('pass_yd','pass_td','pass_cmp','pass_att','pass_int','rush_yd','rush_att','rec','rec_yd','rush_rec_yd')
KEY = ('origin','g','p','k','pos','team','opp','book','line','period','classification')
H2_METHODS = ('C-M3-v1.1::rec::M3-0::base::LAW','C-ALL12-LAW-THRESHOLD-v2.1::rec::H-MULTI::P3_HGB::E0_OP::LAW',
              'B::B-SIM-pass_cmp-R3_FTN_LEAF::PRIMARY','B::B-SIM-pass_cmp-DIRECT_GLM::PRIMARY')
H2_INPUTS = [('raw_grades.json.gz','26adf3fce929643cee13bad5908d394cf1c7225ab0d3f8da719a172e090d5c6f'),
             ('follow-through-v1/B_raw_grades.json.gz','6a001ab5a0dd758ddfbb45bc7e114c33270a0f3795a4d373421086f395cd9cd5')]

def utc():
    return datetime.now(timezone.utc).isoformat()

def stamp(s):
    return datetime.fromisoformat(s.replace('Z','+00:00'))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    with (gzip.open(path,'rt') if path.suffix=='.gz' else path.open()) as f:
        return json.load(f)

def save(name, obj):
    data=json.dumps(obj,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode()+b'\n'
    path=OUT/name
    if path.suffix=='.gz':
        data=gzip.compress(data,compresslevel=6,mtime=0)
    with path.open('xb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    assert digest(path)==hashlib.sha256(data).hexdigest()
    return {'bytes':len(data),'sha256':digest(path)}

def bound(name):
    p=NATIVE/('w-'+name)
    assert digest(p)==read(NATIVE/'w-BINDINGS.json')['files'][name]['sha256'],name
    return read(p)

def common(row):
    return row['lane']=='COMMON' and row['tier']=='ORIGINAL_INPUT'

def key(row):
    return tuple(row[k] for k in KEY)

def offered(r):
    return r['book'] in ('dk','sleeper') and type(r['line']) in (int,float)

def measure(stage,fn):
    # Disjoint hard stage limits keep 60 CPU and 180 wall available for closeout.
    import signal
    limits={'fixture':(12,35),'freeze':(45,100),'grade':(75,240)}
    cpu,wall=limits[stage]
    resource.setrlimit(resource.RLIMIT_CPU,(cpu,cpu))
    resource.setrlimit(resource.RLIMIT_AS,(1024*2**20,1024*2**20))
    signal.alarm(wall)
    assert stamp(utc())<stamp('2026-12-09T14:06:00Z')
    save(stage+'-claim.json',{'stage':stage,'UTC':utc(),'registration':PIN})
    start=time.monotonic()
    state='FAILED'
    try:
        fn(); state='COMPLETE'
    finally:
        usage=resource.getrusage(resource.RUSAGE_SELF)
        save(stage+'-meter.json',dict(state=state,CPU=usage.ru_utime+usage.ru_stime,
            controlled_wall=time.monotonic()-start,peak_RSS_KiB=usage.ru_maxrss,closed=utc()))

