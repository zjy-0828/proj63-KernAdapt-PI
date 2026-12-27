#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify the public numerical projection of NQ-1227. Exit 0 means intact evidence."""
import argparse
import csv
import hashlib
import json
import lzma
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA = 'measurements.json.xz'
PIN = 'be7852e669fe45fe562bb370e25592f73ef2519f'
SCENES = ('1', '2', '3', '11', '12', '18', '20')
OPS = ('mutex', 'rwsem_w', 'rwsem_r', 'rwlock_w', 'rwlock_r')
ORDERS = {'NQ': 'NQQN' * 7, 'D': '0110', 'dispatch': 'ABBA', 'G': 'ABBA' * 6}
FAIL = {'NQ': [7], 'D': [], 'dispatch': [], 'G': [2, 6, 7, 8, 12, 13, 15, 17, 18, 19, 22]}
LIMIT = 5


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unpack(raw):
    stream = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=32 << 20)
    buf = stream.decompress(raw, max_length=8 << 20)
    check(stream.eof and not stream.unused_data, 'oversize or trailing data')
    return json.loads(buf)


def load():
    expected = {'README.md', 'verify.py', DATA}
    manifest = (HERE / 'SHA256SUMS').read_text('ascii').splitlines()
    check(len(manifest) == len(expected), 'manifest count')
    for row in manifest:
        digest, name = row.split('  ')
        check(name in expected, 'unexpected or duplicate file')
        expected.remove(name)
        with (HERE / name).open('rb') as handle:
            raw = handle.read((2 << 20) + 1)
        check(len(raw) <= 2 << 20 and sha(raw) == digest, 'checksum: ' + name)
        if name == DATA:
            packed = raw
    check(sha(packed) == '62dc2502b9e4056c27435618c13bc64ffb48fcde6eed3d90923c4c032125437a', 'unexpected dataset')
    return unpack(packed)


def compare(data, name, rows, keys=0):
    """Compare reconstructed fields with independent pre-redaction table fingerprints."""
    if keys:
        rows = sorted(rows, key=lambda r: tuple(map(str, r[:keys])))
    normalized = [[f'{x:.5f}' if type(x) in (float, int) else x for x in row] for row in rows]
    check(sha(json.dumps(normalized, separators=(',', ':')).encode()) == data['agreement'][name],
          'table mismatch: ' + name)


def integers(values, n, floor=1):
    check(len(values) == n and all(type(v) is int and floor <= v < 2**63 for v in values),
          'missing or invalid observations')


def span(values):
    return 100 * (max(values) - min(values)) / min(values)


def change(a, b):
    return 100 * (b - a) / a if a else None


def ok_clock(duration, floor):
    return duration // 100 > floor


def identity(data):
    check(data['revision'] == PIN and data['linux'] ==
          '9106a4605da9e31ff17659d958782b815f9591ab308d03b0ee21aad6c7dced4b', 'baseline')
    paths = ['kernel/patches/stage3/first4.patch', 'tests/proj63/stage3/review/review.patch']
    paths += ['tests/proj63/stage4-scoped/' + s for s in ('latency.py', 'latency-check.py', 'q.config')]
    for path in paths:
        check(sha((ROOT / path).read_bytes()) == data['inputs'][path], 'source: ' + path)
    b = data['build']
    pi = ['MUTEX_PI', 'RWSEM_PI', 'RWSEM_READER_PI', 'RWLOCK_PI', 'RWLOCK_READER_PI']
    check(not b['N']['pi'] and b['N']['route'] == 'native', 'native baseline')
    for k in ('fixture_hash', 'seed', 'comparable_config'):
        check(b['N'][k] == b['Q'][k], 'input drift: ' + k)
    check(b['Q']['seed'] == data['inputs'][paths[-1]], 'seed')
    check(len(set(v['image'] for v in b.values())) == len(b) == 8, 'build identity')
    for key in ('Q', 'Q-release', 'Q-debug', 'D', 'D-dispatch'):
        check(b[key]['pi'] == pi and b[key]['route'] == 'reference', 'Q mode')
        if key != 'Q-debug':
            check(b[key]['config'] == b['Q']['config'], 'Q config')
    check(b['Q-release']['fixture'] == 'none' and not b['Q-release']['review_object']
          and b['Q-debug']['profile'] == 'debug' and b['Q-debug']['fixture'] == 'off', 'fixtures')
    check(b['G-A']['config'] == b['G-B']['config'] and 'GROUP_PI' in b['G-A']['pi'], 'G config')
    trace = data['trace']
    first = trace['initial_rebuild']
    udf = data['function'][2]['kernel']
    check(first[:5] == [b['Q-debug']['image']]*2 + [b['D']['image']]*2 + [udf] and
          first[5] != udf and trace['udf_rebuild'] == [udf]*2, 'rebuild ledger')
    check(len(trace['events']) == 6 and all('trace/'+s in data['sources'] for s in trace['events']),
          'setup and warning ledger')
    serials = []
    for key, order in ORDERS.items():
        boots = data['runs'][key]
        check(len(boots) == len(order), key + ' population')
        for i, (arm, boot) in enumerate(zip(order, boots), 1):
            image = {'NQ': arm, 'D': 'D', 'dispatch': 'D' if arm == 'A' else 'D-dispatch',
                     'G': 'G-' + arm}[key]
            check((boot['index'], boot['arm'], boot['image']) == (i, arm, b[image]['image']), 'arm')
            live, counted, matched, total = boot['guards']
            check(0 < live == counted <= total == matched and boot['exit'] == 0, 'guard counts')
            ok = i not in FAIL[key]
            check(boot['online'] is ok and boot['error'] ==
                  (None if ok else 'RuntimeError: lost vCPU thread'), 'guard failure ledger')
            check(re.fullmatch('[0-9a-f]{64}', boot['qmp']), 'QMP digest')
            serials.append(boot)
    serials.extend(data['function'])
    for field in ('serial', 'receipt'):
        unique = {v[field] for v in serials}
        check(len(unique) == 66 and all(re.fullmatch('[0-9a-f]{64}', x) for x in unique), field)


def functional(data):
    rows = data['function']
    check([r['id'] for r in rows] == ['Q-debug', 'Q-release', 'udf-original', 'udf-fresh',
                                     'udf-clean/original', 'udf-clean/fresh'], 'functional order')
    for r in rows[:2]:
        check(r['image'] == data['build'][r['id']]['image'] and r['exit'] == r['waits'] == 0
              and r['done'] == r['restart'] == 1, 'boot completion')
    census = [[0, 8, i, phase, prio, count, 0] for i in range(6)
              for phase, prio, count in ((0, 120, 8), (1, 98, 1), (2, 49, 1),
                                         (4, 49, 1) if i % 2 else (3, 98, 1), (5, 120, 8))]
    check(rows[0]['census'] == census and rows[0]['census_pass'] == 1 and not rows[1]['census'],
          'CENSUS')
    for i, r in enumerate(rows[2:]):
        check(r['ro'] and r['files'] == r['dirs'] == 256 and r['exit'] == 0, 'UDF media')
        check(r['mode'] == ('generated' if i % 2 else 'original'), 'UDF order')
        if i % 2:
            check(all(rows[i+1][k] == r[k] for k in ('kernel', 'initrd', 'qemu', 'bios'))
                  and r['media'] != rows[i+1]['media'], 'UDF pair')
        else:
            check(r['media'] == rows[2]['media'] and r['media'].startswith('537e737b'), 'original')
        file_hits = '247,1' if i == 3 else '248,0'
        check(r['messages'] == ['KA12_BOOT id=plain dev=/dev/vda ro=1',
              'KA12_PAIR i=1 f=111,222,644 d=111,222,755',
              'KA12_PAIR i=2 f=333,444,640 d=333,444,750', 'KA12_REJECT errno=22',
              'KA12_PAIR i=3 f=333,444,640 d=333,444,750',
              f'KA12_BURST file={file_hits} dir=248,0 mounts=32',
              'KA12_PAIR i=1 f=333,444,640 d=333,444,750',
              'KA_UDF_PASS id=plain unmounts=2', 'KA_GUEST_DONE'], 'UDF markers')


def dual(wait, u, active):
    order = sorted(range(1024), key=wait.__getitem__)
    k = order[1013]
    s0, e0, s1, e1 = u['bounds']
    start, end = min(s0, s1), max(e0, e1)
    check(0 <= s0 <= e0 <= wait[k] and 0 <= s1 <= e1 <= wait[k] and u['rank'] == k+256,
          'P99 request')
    integers(u['overlap'], 1280, 0)
    integers(u['done'], 1024)
    overlap = u['overlap'][256:]
    check(overlap[k] == max(0, min(e0, e1) - max(s0, s1)) and
          all(t <= w <= d for t, w, d in zip(overlap, wait, u['done'])), 'dual timestamps')
    result = dict(rank=k+256, bounds=u['bounds'], wait_p99=wait[k],
                  before=start, span=end-start, after=wait[k]-end,
                  overlap=sum(t > 0 for t in overlap), warm=sum(t > 0 for t in u['overlap'][:256]),
                  tail_serial=sum(overlap[t] == 0 for t in order[-11:]), prio19=u['prio19'],
                  done_p99=sorted(u['done'])[1013])
    if active is not None:
        cpu = u['cpu']
        integers(cpu, 7, 0)
        check(min(cpu[:5]) > 0 and bool(cpu[6]) == active and
              0 <= u['jobs'] <= 1280 and bool(u['jobs']) == active, 'service accounting')
        result.update(jobs=u['jobs'], writer=cpu[4]/1024, service=cpu[6]/1024,
                      writer_service=(cpu[4]+cpu[6])/1024, workers=sum(cpu)/1024)
    return result


def measure(boot, key):
    ticks, probes = boot['ticks'], boot['clock']
    integers(ticks, 6144)
    check(len(probes) == 12 and boot['pi'] == ('00000' if boot['arm'] == 'N' else '11111'),
          'clock or PI identity')
    for i, p in enumerate(probes):
        block = ticks[512*i:512*i+512]
        check(p[:2] == list(divmod(i, 6)) and p[6:8] == [min(block), max(block)], 'clock probe')
    stable = boot['kvm'] and not boot['throttled'] and all(
        p[2:5] == probes[0][2:5] and p[2] == 5 and p[5] == 1 and p[8:] == [0, 0] for p in probes)
    floor = max(ticks)
    values, passed, cells, details = {}, {}, {}, {}
    for k in SCENES:
        raw = boot['wait'][k]
        integers(raw, 1024)
        v = sorted(raw)
        values[k] = dict(p50=v[511], p99=v[1013])
        passed[k] = stable and ok_clock(v[0], floor)
        cells[k] = [v[0], v[511], v[972], v[1013], v[-1], passed[k]]
        if k in ('12', '20'):
            active = k == '20' and boot['arm'] != '0'
            details[k] = dual(raw, boot['dual'][k], None if key == 'NQ' else active)
    integers(boot['rate'], 15)
    for i, k in enumerate(OPS):
        batch = boot['rate'][3*i:3*i+3]
        values[k] = dict(ops=1e14 / median(batch))
        passed[k] = stable and ok_clock(min(batch), floor)
    check(boot['serial_result'] == ('PASS' if all(passed.values()) else 'HOLD'), 'clock ledger')
    return dict(index=boot['index'], arm=boot['arm'], guards=boot['guards'][0], online=boot['online'],
                floor=floor, failed_clock=[k for k in passed if not passed[k]], values=values,
                cells=cells, dual=details)


def nq(data):
    rows = [measure(b, 'NQ') for b in data['runs']['NQ']]
    compare(data, 'boots', [[r['index'], r['arm'], r['guards'], r['online'],
                             not r['failed_clock'], r['floor']] for r in rows])
    compare(data, 'cells', [[r['index'], int(k), *v] for r in rows for k, v in r['cells'].items()])
    compare(data, 'dual', [[r['index'], int(k), u['overlap'], u['prio19'], u['rank'],
                            u['before'], u['span'], u['after'], u['done_p99']]
                           for r in rows for k, u in r['dual'].items()])
    pairs, effects, repeat, gates, values = [], [], [], {}, {}
    hosts = sum(r['online'] for r in rows)
    clocks = sum(not r['failed_clock'] for r in rows)
    both = sum(r['online'] and not r['failed_clock'] for r in rows)
    check((hosts, clocks, both) == (27, 25, 24), 'NQ checks')
    for k in SCENES + OPS:
        eligible = hosts == 28 and all(k not in r['failed_clock'] for r in rows)
        pre, full = {}, {}
        values[k] = {}
        for metric in rows[0]['values'][k]:
            by_arm = {}
            for arm in 'NQ':
                chosen = [r for r in rows if r['arm'] == arm]
                points = [r['values'][k][metric] for r in chosen]
                sample = points[2:]
                by_arm[arm] = sample
                a, b = span(points[:2]), span(sample)
                pre[arm] = max(a, pre.get(arm, 0))
                full[arm] = max(b, full.get(arm, 0))
                repeat.append([k, metric, arm, a, b] + [span(sample[j:j+2]) for j in range(0, 12, 2)])
            deltas = []
            for i in range(12):
                block = rows[4+i*2:6+i*2]
                n, q = sorted(block, key=lambda r: r['arm'])
                x, y = n['values'][k][metric], q['values'][k][metric]
                delta = change(x, y) * (1 if metric == 'ops' else -1)
                deltas.append(delta)
                pairs.append([k, metric, i+1, n['index'], q['index'], x, y, delta])
            lo, hi = median(sorted(deltas)[:6]), median(sorted(deltas)[6:])
            row = dict(N=median(by_arm['N']), Q=median(by_arm['Q']), median=median(deltas),
                       q1=lo, q3=hi, iqr=hi-lo, worst=min(deltas), best=max(deltas),
                       positive=sum(x > 0 for x in deltas), NQ=median(deltas[::2]), QN=median(deltas[1::2]))
            effects.append([k, metric, *row.values()])
            values[k][metric] = row
        pre_ok = max(pre.values()) <= LIMIT
        passed = eligible and pre_ok
        gates[k] = dict(pre=pre, formal=full, pre_ok=pre_ok, passed=passed,
                        clocks=sum(k not in r['failed_clock'] for r in rows),
                        stable=passed and max(full.values()) <= LIMIT)
    compare(data, 'pairs', pairs, 3)
    compare(data, 'effects', effects, 2)
    compare(data, 'repeat', repeat, 3)
    check(not any(v['passed'] or v['stable'] for v in gates.values()) and
          [k for k in gates if gates[k]['pre_ok']] == ['mutex', 'rwlock_w'], 'expected HOLD')
    timeline = {}
    for arm in 'NQ':
        for k in ('12', '20'):
            series = [r['dual'][k] for r in rows[4:] if r['arm'] == arm]
            timeline[arm+k] = {m: (sum if m in ('overlap', 'prio19') else median)(x[m] for x in series)
                               for m in ('overlap', 'prio19', 'before', 'span', 'after', 'done_p99')}
    check(timeline['N20']['overlap'] == 12288 and timeline['Q20']['overlap'] == 0 and
          values['20']['p99']['positive'] == 0, 'dual-reader result')
    return dict(boots=rows, pairs=pairs, effects=values, repeat=repeat, gates=gates, timeline=timeline,
                host=hosts, clock=clocks, both=both, status='HOLD', stability='HOLD')


def diagnostic(data, key):
    boots = data['runs'][key]
    rows = [measure(b, key) for b in boots]
    original = []
    for b, r in zip(boots, rows):
        original.extend(r['cells'].values())
        original.append(b['rate'])
        for k, u in r['dual'].items():
            original.append([u['jobs'], u['overlap'], 11-u['tail_serial'], u['done_p99'],
                             *b['dual'][k]['cpu']])
    compare(data, key, original)
    check([r['index'] for r in rows if r['failed_clock']] == ([1, 3, 4] if key == 'D' else []),
          'diagnostic clock failures')

    def metrics(r):
        v = {k + '.' + m: x for k, t in r['values'].items() for m, x in t.items()}
        for k, u in r['dual'].items():
            for m in ('writer', 'service', 'writer_service', 'workers', 'done_p99'):
                v[k + '.' + m] = u[m]
        return v

    positions = [(0, 1), (3, 2)]
    left, right = ([metrics(rows[i]) for i in ids] for ids in zip(*positions))
    delta = [{m: change(a[m], b[m]) for m in a} for a, b in zip(left, right)]
    gaps = {label: {m: span([a[m], b[m]]) if min(a[m], b[m]) else None for m in a}
            for label, (a, b) in zip(ORDERS[key][:2], (left, right))}
    check(any(gap and gap > LIMIT for arm in gaps.values() for gap in arm.values()), 'repeat')
    return dict(boots=rows, repeat=gaps, delta=delta, status='HOLD')


def group(data):
    """All 24 guests, regardless of online guard. No full clock probe exists for this matrix."""
    matrix = {}
    for b in data['runs']['G']:
        check(b['serial_result'] == 'PASS', 'G serial')
        for api in ('Q', 'GROUP'):
            for n in (1, 2):
                for steps in (512, 4096, 32768):
                    cell = b['tasks'][f'{api}.{n}.{steps}']
                    wait = cell['wait']
                    integers(wait, 192)
                    integers(cell['writer'], 6)
                    order = sorted(range(192), key=wait.__getitem__)
                    check(cell['rank'] == order[190] and sum(cell['parts']) == wait[order[190]], 'G rank')
                    metrics = dict(p50=wait[order[95]], p99=wait[order[190]],
                                   writer_cpu=sum(cell['writer']) / 192, switches=cell['switches'])
                    metrics.update(zip(('start_at_p99', 'span_at_p99', 'exit_at_p99'), cell['parts']))
                    for field, value in metrics.items():
                        matrix.setdefault((api, n, steps, field), []).append(value)
            for op in ('read', 'write'):
                batches = b['solo'][api + '.' + op]
                check(len(batches) == 6, 'G batches')
                wall, cpu = zip(*batches)
                integers(wall, 6)
                integers(cpu, 6)
                matrix.setdefault((api, 0, 0, op+'_ops_per_sec'), []).append(1e9 / (sum(wall) / 24576))
                matrix.setdefault((api, 0, 0, op+'_cpu'), []).append(sum(cpu) / 24576)
    pairs, summary, lower = [], [], []
    for key, v in matrix.items():
        x, y = ([t for t, arm in zip(v, ORDERS['G']) if arm == target] for target in 'AB')
        pct = [change(a, b) for a, b in zip(x, y)]
        for i, (a, b, delta) in enumerate(zip(x, y, pct), 1):
            pairs.append([*key, i, a, b, delta])
        valid = min(v) > 0
        extra = [median(pct), sum(t < 0 for t in pct), span(x), span(y),
                 median(pct[::2]), median(pct[1::2])] if valid else [None] * 6
        summary.append([*key, median(x), median(y), *extra])
        if key[:3] == ('GROUP', 2, 512) and key[3] in ('p99', 'writer_cpu'):
            lower.append({i for i, p in enumerate(pct) if p < 0})
    compare(data, 'all-group-pairs', pairs, 5)
    compare(data, 'all-group-summary', summary, 4)
    together = len(lower[0] & lower[1])
    check(len(pairs) == 1104 and together == 4, 'G population or joint reductions')
    return dict(summary=summary, pairs=pairs, joint=together, failed=FAIL['G'], status='HOLD')


def historical():
    """Separate 42 N-to-F eligible P99 rows from the six selected historical F/L rows."""
    root = HERE.parent / '2026-12-16-latency/acceptance'

    def read(name):
        with (root / name).open(encoding='utf-8-sig', newline='') as src:
            return list(csv.DictReader(src))

    def pairs(row):
        v = list(map(float, row['each_pct'].split()))
        check(len(v) == int(row['blocks']) == 12 and median(v) == float(row['median_pct'])
              and sum(x > 0 for x in v) == int(row['improved']), 'historical pair values')
        return v

    eligible, all_rows = [], []
    rows = [r for r in read('effects.csv') if (r['base'], r['test'], r['metric']) == ('N', 'F', 'p99')]
    for study in ('brief', 'final', 'extra', 'stress', 'readerorder', 'mutexowner', 'accept'):
        levels = {(r['id'], r['loops'], r['arm']): float(r['p99']) for r in read(f'../{study}/levels.csv')}
        timing = {(r['id'], r['loops']): r for r in read(f'../{study}/timing.csv')
                  if r['base'] == 'N' and r['test'] == 'F'}
        for r in rows:
            if r['study'] != study or r['lock'] == 'rt_mutex':
                continue
            key = r['id'], r['loops']
            check(levels[key + ('N',)] == float(r['base_median_ns']) and
                  levels[key + ('F',)] == float(r['test_median_ns']), 'historical levels')
            check(all(timing[key][k] == r[k] for k in
                      ('bad_gap', 'bad_pre_clock', 'bad_run_clock', 'timing_pass')), 'historical gates')
            entry = [study, r['lock'], r['id'], int(r['loops']), median(pairs(r))]
            passed = r['timing_pass'] == 'True'
            all_rows.append([*entry, passed])
            if passed:
                eligible.append(entry)
    check(len(rows) == 184 and len(all_rows) == 174, 'historical population')
    counts = Counter((t[1], t[-1] > 0) for t in eligible)
    check(len(eligible) == 42 and counts == {(k, ok): n for k, pos, neg in
          [('mutex', 6, 2), ('rwsem', 17, 3), ('rwlock', 4, 10)] for ok, n in [(True, pos), (False, neg)]}
          and all(t[-1] for t in eligible), '42 historical effects')
    old20 = [t[-1] for t in eligible if t[0] == 'accept' and t[2:4] == ['20', 4800000]]
    check(len(old20) == 1 and round(old20[0], 2) == -95.91, 'historical F regression')
    cases = read('showcase.csv')
    six = read('six/six-p99.csv')
    check([r['id'] for r in cases] == list(SCENES[:6]), 'historical six')
    boots = read('six/six-boots.csv')
    selected = {}
    for r, arm in zip(cases, 'FFFFFL'):
        match = [z for z in six if all(z[k] == r[k] for k in ('study', 'id', 'loops')) and
                 (z['base'], z['test'], z['metric'], z['timing_pass']) == ('N', arm, 'p99', 'True')]
        check(len(match) == 1 and r['target'] == arm and r['NT_pass'] == 'True', 'F/L attribution')
        v = pairs(match[0])
        check(v == list(map(float, r['block_pct'].split())) and median(v) == float(r['NT_p99_pct']),
              'historical showcase')
        raw = {(z['boot'][:2], z['arm']): int(z['p99']) for z in boots
               if z['stage'] == 'run' and all(z[k] == r[k] for k in ('study', 'id', 'loops'))}
        for i, expected in enumerate(v, 1):
            a, b = (raw[f'{i:02}', who] for who in ('N', arm))
            check(abs(-change(a, b) - expected) < 1e-10, 'historical showcase boots')
        selected[arm + r['id']] = median(v)
    return dict(NF=all_rows, qualified=len(eligible), showcase=selected)


def self_test(data):
    """Bypass the file checksum to exercise the semantic checks on in-memory copies."""
    check(LIMIT == 5 and span([100, 105]) <= LIMIT < span([10000, 10501]), '5% boundary')
    check(not ok_clock(1099, 10) and ok_clock(1100, 10), 'clock boundary')
    tests = 0

    def reject(test, obj, key, replacement):
        nonlocal tests
        original = obj[key]
        try:
            obj[key] = replacement
            test(data)
        except ValueError:
            tests += 1
        else:
            raise ValueError('negative control unexpectedly accepted')
        finally:
            obj[key] = original

    runs = data['runs']
    boots = runs['NQ']
    reject(identity, runs, 'NQ', boots[:-1])
    reject(identity, boots[6], 'online', True)
    reject(identity, boots[1], 'serial', boots[0]['serial'])
    reject(nq, boots[0]['wait'], '20', boots[0]['wait']['20'][1:])
    reject(nq, boots[0]['ticks'], 0, 0)
    reject(nq, boots[4]['dual']['20'], 'rank', 598)
    reject(nq, boots[4], 'rate', [100000] * 15)
    reject(nq, data['agreement'], 'pairs', '0' * 64)
    reject(identity, runs['G'][1], 'error', None)
    reject(functional, data['function'][-1], 'ro', False)
    reject(lambda x: diagnostic(x, 'D'), runs['D'][1]['dual']['20'], 'jobs', 0)
    reject(lambda x: diagnostic(x, 'dispatch'), runs['dispatch'][0]['dual']['20'], 'jobs', 1)
    return tests


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--details', action='store_true', help='emit reconstructed tables as JSON')
    cli.add_argument('--self-test', action='store_true', help='also test invalid inputs in memory')
    args = cli.parse_args()
    data = load()
    identity(data)
    functional(data)
    result = dict(evidence='PASS', performance='HOLD', boots=66, NQ=nq(data),
                  D=diagnostic(data, 'D'), dispatch=diagnostic(data, 'dispatch'), G=group(data),
                  historical=historical(), function=data['function'], trace=data['trace'])
    if args.self_test:
        result['rejected_mutations'] = self_test(data)
    if args.details:
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
        return
    main_run = result['NQ']
    print('Q-1227 evidence PASS | 66 boots | performance HOLD | stability HOLD | limit 5%')
    print(f"NQ: 28 boots, host {main_run['host']}/28, clock {main_run['clock']}/28, "
          f"both {main_run['both']}/28 | precheck wait 0/7, ops 2/5")
    print(f"{len(main_run['pairs'])} pairs, {len(main_run['repeat'])} spreads, 19 effects | "
          "failed clock boots 5,13,19 | failed guard 7")
    for k, metrics in main_run['effects'].items():
        label = 'p99' if k in SCENES else 'ops'
        m = metrics[label]
        print(f"{k:9s} {label} {m['median']:+7.2f}%   improved {m['positive']:2d}/12")
    print('20 overlap N 12288/12288, Q 0/12288 | D clock 1/4 | dispatch clock 4/4')
    print('G guard 13/24, 1104 pairs, joint decrease 4/12 | CENSUS 30 | UDF 4 boots')
    print('Historical N/F 42/174 | 27 shorter, 15 longer | six showcase cases F/F/F/F/F/L')
    if args.self_test:
        print('Rejected mutations:', result['rejected_mutations'], '| boundary tests PASS')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError, lzma.LZMAError) as exc:
        sys.exit('Evidence INVALID: ' + str(exc))
