#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read-only replay of B's compact projections. Python 3.8+.
Exit 0 means the replay succeeded, including legitimate performance HOLDs.
Exit 2 means invalid input, missing files or an incomplete run without --partial.
An optional SHA256SUMS binds compressed bytes, not the original serial/QMP.
"""
import argparse
import gzip
import hashlib
import io
import itertools
import json
import re
import sys
from pathlib import Path
from statistics import median

ARMS = 'NQGX'
PRE = ['NQGX', 'XGQN']
FORMAL = (PRE + ['GXNQ', 'QNXG']) * 3
ORDER = ''.join(PRE + FORMAL)
SCENES = '1 2 3 11 12 18 20'.split()
RATES = 'mutex sem_w sem_r rw_w rw_r'.split()
METRICS = [k + s for k in SCENES for s in ('_p50', '_p99')] + RATES
PLAN = 'raw/main/plan.json'
PLAN_SHA = 'ed757420a559ced6d35f3870ed8b3f4ba372af503535e8ca9372f7c981040542'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(items):
    d = dict(items)
    require(len(d) == len(items), 'duplicate JSON key')
    return d


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def inputs(root, partial):
    blob = (root / PLAN).read_bytes()
    require(digest(blob) == PLAN_SHA, 'plan SHA256')
    p = json.loads(blob, object_pairs_hook=unique)
    require(p['pre'] == PRE and p['formal'] == FORMAL and p['order'] == ORDER
            and p['repeat_limit'] == .05 and p['cpus'] == [2, 4, 6, 8, 10, 12]
            and p['control'] == 0, 'plan mismatch')
    images = p['images']
    require(set(images) == set(ARMS) and len({x['image'] for x in images.values()}) == 4,
            'image identity')
    for key in ('seed', 'fixture', 'comparable_config'):
        require(len({x[key] for x in images.values()}) == 1, key)
    names = ['projection/%02d-%s.json.gz' % (i, a) for i, a in enumerate(ORDER, 1)]
    found = {'projection/' + z.name for z in (root / 'projection').iterdir()
             if z.name.endswith('.gz')}
    require(found and found == set(names[:len(found)]), 'missing, extra or misordered projection')
    require(partial or len(found) == 56, 'expected 56 boots, found %d' % len(found))
    manifest = root / 'SHA256SUMS'
    hashes = {}
    if manifest.exists():
        for line in manifest.read_text(encoding='utf-8-sig').splitlines():
            if not line.strip():
                continue
            m = re.fullmatch(r'([0-9a-fA-F]{64})\s+\*?(.+)', line)
            require(m, 'invalid SHA256SUMS line')
            key = m[2].replace('\\', '/')
            if key.startswith('./'):
                key = key[2:]
            require(key not in hashes, 'duplicate manifest path')
            hashes[key] = m[1].lower()
        require({s for s in hashes if s.startswith('projection/') and s.endswith('.gz')}
                == found, 'manifest projection set')
        require(hashes.get(PLAN, PLAN_SHA) == PLAN_SHA, 'manifest plan SHA256')
    return images, names[:len(found)], hashes


def vector(v, n, low=1):
    require(type(v) is list and len(v) == n and
            all(type(x) is int and low <= x < 2**63 for x in v), 'invalid array of %s' % n)


def dual_stats(rows, w):
    require(type(rows) is list and len(rows) == 1280, 'dual count')
    for z, t in zip(rows, w):
        vector(z, 11, 0)
        require(z[0] < z[1] <= z[2] and z[3] < z[4] <= z[5]
                and max(z[1], z[4]) <= t <= z[6] and min(z[7:9]) > 0 and max(z[9:]) < 140, 'dual timing')
    seq = sorted(range(256, 1280), key=w.__getitem__)[1013]
    v = rows[seq]
    r = rows[256:]
    start, end = min(v[0], v[3]), max(v[1], v[4])
    ov = [max(0, min(x[1], x[4]) - max(x[0], x[3])) for x in r]
    done = sorted(max(x[6], x[2], x[5], x[7], x[8]) for x in r)
    work = [sorted(x[i+1] - x[i] for x in r) for i in (0, 3)]
    return dict(p99_seq=seq, n=1024, overlap=sum(t > 0 for t in ov), overlap_med=median(ov),
                p99_wait=w[seq], before=start, span=end-start, tail=w[seq]-end,
                first_exit=min(v[2], v[5])-min(v[1], v[4]), last_exit=max(v[2], v[5])-end,
                work0=v[1]-v[0], work1=v[4]-v[3], both19=sum(x[9] == x[10] == 19 for x in r),
                work_min_p50_p99_max=[[x[j] for j in (0, 511, 1013, -1)] for x in work],
                completion_p99=done[1013])


def read_boot(blob, i, arm, image, prev, seen):
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:
        raw = stream.read(2**21)
    require(len(raw) < 2**21, 'oversized projection')
    b = json.loads(raw, object_pairs_hook=unique)
    require(type(b['index']) is int and b['index'] == i and b['arm'] == arm
            and b['image'] == image, 'boot identity')
    vector(b['times'], 2)
    require(prev < b['times'][0] < b['times'][1], 'boot chronology')
    require(len(b['utc']) == 2 and all(isinstance(t, str) and t for t in b['utc']), 'utc')
    for k in ('receipt', 'serial', 'qmp'):
        h = b[k]
        require(re.fullmatch('[0-9a-f]{64}', h) and h not in seen, 'invalid or reused ' + k)
        seen.add(h)
    require(b['structural'] is True, 'invalid source structure')
    require(all(type(b[k]) is bool for k in ('guard', 'stable', 'throttled'))
            and type(b['samples']) is int and b['samples'] >= 0, 'invalid flags')
    guard = b['guard'] and b['samples'] > 0 and not b['error']
    vector(b['ticks'], 6144)
    floor = max(b['ticks'])
    elapsed = b['duration']
    vector(elapsed, 15)
    require(set(b['wait']) == set(SCENES) and set(b['dual']) == {'12', '20'}, 'scene set')
    metrics, bad = {}, []
    for k in SCENES:
        w = b['wait'][k]
        vector(w, 1280)
        ranked = sorted(w[256:])
        metrics[k+'_p50'], metrics[k+'_p99'] = ranked[511], ranked[1013]
        if not b['stable'] or b['throttled'] or min(ranked) // 100 <= floor:
            bad.append(k)
    for j, t in enumerate(elapsed):
        if not b['stable'] or b['throttled'] or t // 100 <= floor:
            bad.append('%s.%d' % (RATES[j//3], j%3))
    for j, name in enumerate(RATES):
        metrics[name] = median(100000000000000 / t for t in elapsed[3*j:3*j+3])
    clock = b['stable'] and not b['throttled'] and not bad
    require(b['status'] in ('PASS', 'HOLD') and clock == (b['status'] == 'PASS'),
            'source status disagrees with recomputed clock')
    return dict(boot=i, arm=arm, block=(i-1)//4-1, guard=guard, clock=clock,
                floor=floor, failed_clock=bad, stable=b['stable'], throttled=b['throttled'],
                batch_ns={name:median(elapsed[3*j:3*j+3]) for j,name in enumerate(RATES)},
                times=b['times'], guard_samples=b['samples'], error=b['error'], values=metrics,
                dual={k: dual_stats(v, b['wait'][k]) for k, v in b['dual'].items()})


def md(v):
    return median(v) if v else None


def spread(v):
    return (max(v)-min(v))*100/min(v) if len(v) >= 2 else None


def summary(boots):
    count = len(boots)//4
    n = max(0, count-2)
    groups = [{b['arm']: b for b in boots[i:i+4]} for i in range(0, count*4, 4)]
    values, pairs, effects, adjacent = {}, [], [], []
    for m in METRICS:
        values[m] = {}
        for a in ARMS:
            seq = [g[a]['values'][m] for g in groups]
            # For a fixed iteration count the relative range of rates divided
            # by the slowest rate equals the range of durations / shortest time.
            # Use integer ns for all cutoff tests, including exactly five percent.
            rng = [g[a]['batch_ns'][m] for g in groups] if m in RATES else seq
            p, v = rng[:2], rng[2:]
            values[m][a] = dict(pre_n=len(p), pre_spread=spread(p), n=n,
                                median=md(seq[2:]), span=spread(v))
            for j in range(0, n-1, 2):
                adjacent.append(dict(metric=m, arm=a, pair1=j+1, pair2=j+2,
                                     n=2, spread=spread(v[j:j+2])))
        for a, b in itertools.combinations(ARMS, 2):
            fwd, rev = [], []
            for j, g in enumerate(groups[2:]):
                x, y = g[a]['values'][m], g[b]['values'][m]
                d = 100*(y-x)/x if m in RATES else 100*(x-y)/x
                order = FORMAL[j]
                (fwd if order.index(a) < order.index(b) else rev).append(d)
                pairs.append(dict(metric=m, block=j+1, order=order, ref=a, test=b,
                                  ref_value=x, test_value=y, effect=d))
            if n:
                s = sorted(fwd + rev)
                effects.append(dict(metric=m, ref=a, test=b, n=n, median=median(s),
                                    iqr=median(s[6:])-median(s[:6]) if n == 12 else None,
                                    worst=s[0], best=s[-1], improved=sum(x > 0 for x in s),
                                    forward=md(fwd), reverse=md(rev),
                                    forward_n=len(fwd), reverse_n=len(rev)))
    gates = {}
    for arms in [*ARMS, 'NQ', 'NG', 'NX', 'QG', 'QX', 'GX', ARMS]:
        for key, ready in [('pre_spread', count >= 2), ('span', n == 12)]:
            def ok(metric):
                return ready and all(values[metric][a][key] <= 5 for a in arms)
            w = [k for k in SCENES if ok(k+'_p50') and ok(k+'_p99')]
            t = [k for k in RATES if ok(k)]
            gates[arms+'_'+key] = dict(complete=ready, wait=w, rate=t,
                                        wait_n=len(w), rate_n=len(t))
    dual = {}
    for a in ARMS:
        dual[a] = {}
        for k in ('12', '20'):
            v = [g[a]['dual'][k] for g in groups[2:]]
            stats = {m: sum(x[m] for x in v) for m in ('n', 'overlap', 'both19')}
            for m in ('p99_wait', 'before', 'span', 'tail', 'first_exit', 'last_exit',
                      'completion_p99', 'overlap_med', 'work0', 'work1'):
                stats[m] = md([x[m] for x in v])
            dual[a][k] = stats
    require(len(pairs) == 114*n, 'pair count')
    return dict(pre_blocks=min(count, 2), formal_blocks=n,
                unpaired=[x['boot'] for x in boots[4*count:]], values=values,
                repeat=gates, dual=dual, effects=effects, pairs=pairs, adjacent=adjacent)


def replay(root, partial):
    images, names, hashes = inputs(root, partial)
    boots, seen, prev = [], set(), 0
    for i, path in enumerate(names, 1):
        try:
            blob = (root / path).read_bytes()
            if hashes:
                require(hashes[path] == digest(blob), 'SHA256 mismatch')
            a = ORDER[i-1]
            b = read_boot(blob, i, a, images[a]['image'], prev, seen)
            prev = b['times'][1]
            boots.append(b)
        except Exception as error:
            raise ValueError('%s: %s' % (path, error)) from error
    stats = summary(boots)
    guards = [x['boot'] for x in boots if not x['guard']]
    timing = [x['boot'] for x in boots if not x['clock']]
    reasons = ['physical_exclusivity_unverified']
    if len(boots) < 56:
        reasons.append('incomplete')
    if guards:
        reasons.append('guard')
    if timing:
        reasons.append('clock')
    for key in ('NQGX_pre_spread', 'NQGX_span'):
        g = stats['repeat'][key]
        if g['complete'] and g['wait_n'] + g['rate_n'] != 12:
            reasons.append(key)
    return dict(status='HOLD', reasons=reasons, physical_exclusive=False,
                replay_ok=True, manifest_checked=bool(hashes), plan_sha256=PLAN_SHA,
                scope='compact numeric replay only; source flags trusted',
                boots=len(boots), expected=56, complete=len(boots) == 56, records=boots,
                guard_failures=guards, timing_failures=timing, **stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--partial', action='store_true', help='allow a nonempty strict prefix')
    args = parser.parse_args()
    try:
        print(json.dumps(replay(args.root, args.partial), allow_nan=False, separators=(',', ':')))
    except Exception as error:
        print(json.dumps(dict(status='HOLD', replay_ok=False, error=str(error))))
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
