#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent B44a/B56 numeric replay. MATCH does not imply acceptance."""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
from pathlib import Path
from statistics import median
import sys

ARMS = 'NQGX'
ORDERS = ['NQGX','XGQN','GXNQ','QNXG']*3
ORDER = 'NQGXXGQN'+''.join(ORDERS)
IDS = '1 2 3 11 12 18 20'.split()
RATES = 'mutex sem_w sem_r rw_w rw_r'.split()
METRICS = [s+'_'+q for s in IDS for q in ('p50','p99')]+RATES
PLAN = 'ed757420a559ced6d35f3870ed8b3f4ba372af503535e8ca9372f7c981040542'
PATCH = '617693e41287ff14cc38c13b26eb73e68f0ca86e188396e46a79afd76f552821'


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_table(path, expected):
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows = csv.DictReader(f,strict=True)
        check(rows.fieldnames==list(expected[0]),path.name+' columns')
        for i,(row,want) in enumerate(itertools.zip_longest(rows,expected),1):
            check(row is not None and want is not None and None not in row,path.name+' count')
            for k,v in want.items():
                check(row[k]==('' if v is None else str(v)),f'{path.name} row {i} {k}')


def dual(rows,wait):
    check(len(rows)==1280,'dual size')
    for z,w in zip(rows,wait):
        check(len(z)==11 and 0<=z[0]<z[1]<=z[2] and 0<=z[3]<z[4]<=z[5]
              and max(z[1],z[4])<=w<=z[6] and min(z[7:9])>0 and
              all(0<=v<140 for v in z[9:]),'dual times')
    j=sorted(range(256,1280),key=wait.__getitem__)[1013]
    a,b,c,d,e,f=rows[j][:6]
    measured=rows[256:]
    overlap=[max(0,min(x[1],x[4])-max(x[0],x[3])) for x in measured]
    work=[sorted(x[k+1]-x[k] for x in measured) for k in (0,3)]
    return dict(p99_seq=j,n=1024,overlap=sum(t>0 for t in overlap),overlap_med=median(overlap),
                p99_wait=wait[j],before=min(a,d),span=max(b,e)-min(a,d),tail=wait[j]-max(b,e),
                first_exit=min(c,f)-min(b,e),last_exit=max(c,f)-max(b,e),work0=b-a,work1=e-d,
                both19=sum(x[9]==x[10]==19 for x in measured),
                work_min_p50_p99_max=[[t[k] for k in (0,511,1013,-1)] for t in work],
                completion_p99=sorted(max(x[2],x[5],*x[6:9]) for x in measured)[1013])


def verify(root,patch):
    path=root/'raw/main/plan.json'
    check(digest(path)==PLAN and digest(patch)==PATCH,'plan or patch digest')
    plan=json.loads(path.read_bytes())
    stats=root/'stats'
    s=json.loads((stats/'summary.json').read_bytes())
    files=sorted((root/'projection').glob('*.gz'))
    n=len(files)
    check(n in (44,56) and plan['order']==ORDER and plan['repeat_limit']==.05,'B44a or B56 required')
    count=(n-8)//4
    boots=[]; details=[]; seen=set(); prev=0
    for i,(file,arm) in enumerate(zip(files,ORDER),1):
        check(file.name==f'{i:02}-{arm}.json.gz','order')
        with gzip.open(file,'rb') as f:
            raw=f.read(2**21)
        check(len(raw)<2**21,'projection size')
        z=json.loads(raw)
        check(z['index']==i and z['arm']==arm and z['image']==plan['images'][arm]['image']
              and z['structural'] is True and prev<z['times'][0]<z['times'][1],file.name)
        prev=z['times'][1]
        for tag in ('receipt','serial','qmp'):
            h=z[tag]
            check(len(h)==64 and set(h)<=set('0123456789abcdef') and h not in seen,tag)
            seen.add(h)
        check(len(z['duration'])==15 and len(z['ticks'])==6144 and set(z['wait'])==set(IDS)
              and set(z['dual'])=={'12','20'},'population')
        floor=max(z['ticks'])
        check(min(z['ticks'])>0 and min(z['duration'])>0,'duration')
        bad=[]; metrics={}; batch={}
        def interval(name,d):
            if not z['stable'] or z['throttled'] or d//100<=floor:
                bad.append(name)
        block=(i-1)//4-1
        for scene in IDS:
            w=z['wait'][scene]
            check(len(w)==1280 and min(w)>0,'wait count')
            ranked=sorted(w[256:])
            metrics[scene+'_p50']=ranked[511]
            metrics[scene+'_p99']=ranked[1013]
            interval(scene,ranked[0])
            if scene in ('12','20'):
                details.append(dict(boot=i,arm=arm,block=block,scene=scene,**dual(z['dual'][scene],w)))
        for j,key in enumerate(RATES):
            reps=z['duration'][3*j:3*j+3]
            for k,d in enumerate(reps):
                interval(key+'.'+str(k),d)
            batch[key]=sorted(reps)[1]
            metrics[key]=10**14/batch[key]
        check(z['status']==('HOLD' if bad else 'PASS'),'clock status')
        boots.append(dict(boot=i,arm=arm,block=block,guard=bool(z['guard'] and z['samples']>0 and not z['error']),
                          clock=not bad,floor=floor,failed_clock=bad,stable=z['stable'],throttled=z['throttled'],
                          batch_ns=batch,times=z['times'],guard_samples=z['samples'],error=z['error'],**metrics))
    read_table(stats/'boots.csv',boots)
    read_table(stats/'dual.csv',details)
    guards=[b['boot'] for b in boots if not b['guard']]
    clocks=[b['boot'] for b in boots if not b['clock']]
    for key,value in dict(boots=n,expected=56,complete=n==56,pre_blocks=2,formal_blocks=count,
                          unpaired=[],guard_failures=guards,timing_failures=clocks,
                          physical_exclusive=False,replay_ok=True,status='HOLD',plan_sha256=PLAN).items():
        check(s[key]==value,key)
    for a in ARMS:
        for scene in ('12','20'):
            rows=[r for r in details if r['arm']==a and r['scene']==scene and r['block']>0]
            for key,val in s['dual'][a][scene].items():
                fn=sum if key in ('n','overlap','both19') else median
                check(val==fn(r[key] for r in rows),'dual '+key)
    by_arm={a:[b for b in boots if b['arm']==a] for a in ARMS}
    pairs=[]; effects=[]; passed={}
    def spread(v):
        return 100*(max(v)-min(v))/min(v)
    for m in METRICS:
        for a,rows in by_arm.items():
            ds=[b['batch_ns'][m] if m in RATES else b[m] for b in rows]
            for key,v in [('pre_spread',ds[:2]),('span',ds[2:])]:
                passed[a,key,m]=20*(max(v)-min(v))<=min(v)
            check(s['values'][m][a]==dict(pre_n=2,pre_spread=spread(ds[:2]),n=count,
                median=median(b[m] for b in rows[2:]),span=spread(ds[2:])),a+' '+m)
        for a,b in itertools.combinations(ARMS,2):
            fwd=[]; rev=[]
            for j,order in enumerate(ORDERS[:count],1):
                u,v=[by_arm[arm][j+1][m] for arm in (a,b)]
                delta=100*((v-u) if m in RATES else (u-v))/u
                (fwd if order.index(a)<order.index(b) else rev).append(delta)
                pairs.append(dict(metric=m,block=j,order=order,ref=a,test=b,ref_value=u,test_value=v,effect=delta))
            z=sorted(fwd+rev)
            effects.append(dict(metric=m,ref=a,test=b,n=count,median=median(z),
                iqr=median(z[6:])-median(z[:6]) if count==12 else None,
                worst=z[0],best=z[-1],improved=sum(t>0 for t in z),forward=median(fwd),
                reverse=median(rev),forward_n=len(fwd),reverse_n=len(rev)))
    read_table(stats/'pairs.csv',pairs)
    read_table(stats/'effects.csv',effects)
    check(effects==s['effects'],'effects summary')
    gates={}
    for arms in [*ARMS,'NQ','NG','NX','QG','QX','GX',ARMS]:
        for key in ('pre_spread','span'):
            ready=key=='pre_spread' or n==56
            def ok(m):
                return ready and all(passed[a,key,m] for a in arms)
            wait=[k for k in IDS if ok(k+'_p50') and ok(k+'_p99')]
            rate=[k for k in RATES if ok(k)]
            gates[arms+'_'+key]=dict(complete=ready,wait=wait,rate=rate,wait_n=len(wait),rate_n=len(rate))
    check(gates==s['repeat'],'5% gates')
    read_table(stats/'gates.csv',[dict(check=k,**v) for k,v in gates.items()])
    reasons=['physical_exclusivity_unverified']
    if n<56:
        reasons.append('incomplete')
    if guards:
        reasons.append('guard')
    if clocks:
        reasons.append('clock')
    for key in ('NQGX_pre_spread','NQGX_span'):
        g=gates[key]
        if g['complete'] and g['wait_n']+g['rate_n']!=12:
            reasons.append(key)
    check(s['reasons']==reasons,'HOLD reasons')
    print(f'MATCH | HOLD | boots {n}/56 | formal blocks {count}/12 | {len(pairs)} paired metrics')
    print('Guard failures',len(guards),guards,'| clock failures',len(clocks),clocks,
          '| both passed',n-len(set(guards+clocks)))
    for e in effects:
        if e['ref']=='N' and e['test']=='X' and not e['metric'].endswith('_p50'):
            print(f"{e['metric']:9s} N->X {e['median']:+.2f}%  improved {e['improved']}/{count}"
                  f"  N first {e['forward']:+.2f}%  X first {e['reverse']:+.2f}%")
    print('Numeric consistency only. Projected identity and guard flags trusted; no raw serial replay.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument('--patch',type=Path)
    args=parser.parse_args()
    try:
        root=args.root.resolve()
        patch=args.patch or root.parents[2]/'kernel/patches/stage5-solo/0008-solo-owner.patch'
        verify(root,patch)
    except (OSError,EOFError,KeyError,IndexError,TypeError,ValueError,csv.Error) as exc:
        print('INVALID:',exc,file=sys.stderr)
        sys.exit(2)
