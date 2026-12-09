"""Build a disposable cycle observer and compare the original and corrected lane schedulers.

Use an empty scratch directory. Only the scheduler sensitivity arm changes modeled behavior.
All source substitutions are restricted to exact matches in a git archive of the evidence commit.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile

REV = '2e66acc75fe64261ed25cd164c0432658b31a84f'
ROOT = Path(__file__).resolve().parents[2]


def replace(path, before, after):
    source = path.read_text()
    if source.count(before) != 1:
        raise RuntimeError(f'Unexpected match count for {before!r}')
    path.write_text(source.replace(before, after))


def counters(stdout):
    return {
        key: int(re.search(r'^\s*' + re.escape(pattern) + r'\s*[:=]\s*(\d+)', stdout, re.M)[1])
        for key, pattern in {
            'cycles': 'cycles', 'instructions': 'instructions',
            'issued': 'Prefetches issued', 'eligible': 'Retry eligible',
            'probe_issued': 'Retry issued',
            'recovered': 'Retry recovered PCs', 'candidates': 'Prefetch candidates'
        }.items()
    }


def profile(scratch, jobs):
    scratch.mkdir(exist_ok=False)
    export = subprocess.Popen(['git', 'archive', REV, 'cbp2025'], cwd=ROOT, stdout=subprocess.PIPE)
    with tarfile.open(fileobj=export.stdout, mode='r|') as tar:
        tar.extractall(scratch, filter='data')
    assert export.wait() == 0
    cbp = scratch / 'cbp2025'
    bf = cbp / 'lib/bfetch.h'
    sched = cbp / 'lib/resource_schedule.cc'
    replace(bf, '++stat_candidates;', '''
        // One observation per candidate, with its modeled generation timestamp.
        fprintf(stderr, "C %lu %lu %d\\n", cycle, load_pc, use_filter && !filter_allows(load_pc));
        ++stat_candidates;''')
    replace(bf, '++stat_probes;', '++stat_probes; fprintf(stderr, "G %lu\\n", cycle);')
    replace(bf, '++stat_queued;', '++stat_queued; fprintf(stderr, "Q %lu\\n", cycle);')
    replace(sched, '#include <assert.h>', '#include <assert.h>\n#include <cstdio>')
    replace(sched, 'assert(depth >= new_depth);', '''
   assert(depth >= new_depth);
   fprintf(stderr, "R %lu %lu %lu %lu\\n", width, base_cycle, old_depth, depth);''')
    originals = {}
    traces = ('int', 'fp')
    for arm in ('original', 'reindexed'):
        if arm == 'reindexed':
            # Keep power-of-two ring sizes; transfer outstanding absolute cycles
            # to slots computed under the new mask. Expired slots have no claims.
            start = '   increments = (new_depth/SCHED_DEPTH_INCREMENT);'
            end = '   delete[] old;'
            source = sched.read_text()
            replace(sched, source[source.index(start):source.index(end)], '''
   while (depth < new_depth) depth *= 2;
   sched = new uint64_t[depth]();
   for (i = base_cycle; i < base_cycle + old_depth; i++)
      sched[MOD_S(i,depth)] = old[MOD_S(i,old_depth)];
   fprintf(stderr, "R %lu %lu %lu %lu\\n", width, base_cycle, old_depth, depth);
''')
        # Explicitly relink after library changes; the original Makefile makes
        # the directory rebuild an order-only dependency of cbp.
        (cbp / 'cbp').unlink(missing_ok=True)
        with (scratch / f'build-{arm}.log').open('w') as build:
            subprocess.run(['make', '-j', str(jobs), 'cbp'], cwd=cbp, check=True,
                           stdout=build, stderr=subprocess.STDOUT)
        binary = cbp / 'cbp'
        print(json.dumps({'build': arm, 'sha256': hashlib.sha256(binary.read_bytes()).hexdigest()}), flush=True)
        for trace in traces:
            tracefile = cbp / f'sample_traces/{trace}/sample_{trace}_trace.gz'
            for bandwidth in (0, 20):
                for period in (0, 64):
                    args = ['-b', '-N', '-B', 'oracle', '-K',
                            f'brtc=4096,mht=2048,width=4,probe={period}']
                    if bandwidth:
                        args += ['-W', str(bandwidth)]
                    args += [str(tracefile)]
                    log = scratch / 'events.log'
                    with log.open('w') as err:
                        proc = subprocess.run([binary, *args], stdout=subprocess.PIPE,
                                              stderr=err, text=True, check=True)
                    key = (trace, bandwidth, period)
                    full = proc.stdout
                    stats = counters(full)
                    assert stats['instructions'] == (997301 if trace == 'int' else 997741)
                    if arm == 'original':
                        originals[key] = stats
                    d = {k: stats[k] - originals[key][k] for k in stats}
                    summary = summarize(log, stats)
                    result = dict(arm=arm, trace=trace, bw=bandwidth, period=period,
                                  counters=stats, delta=d, **summary)
                    print(json.dumps(result, sort_keys=True), flush=True)
                    (scratch / f'{arm}-{trace}-{bandwidth}-{period}.out').write_text(full)
    log.unlink()


def summarize(path, stats):
    counts = {'cycles_with_candidates': 0, 'multi_read_cycles': 0,
              'multi_grant_cycles': 0, 'multi_enqueue_cycles': 0}
    peak = dict(candidates=0, blocked=0, owners=0, grants=0, enqueues=0)
    total = dict(candidates=0, grants=0, enqueues=0, blocked=0)
    changes = []
    owners = set()
    group = {}
    prev_cycle = None

    def flush():
        if not group:
            return
        group['owners'] = len(owners)
        counts['cycles_with_candidates'] += 1
        counts['multi_read_cycles'] += len(owners) > 1
        counts['multi_grant_cycles'] += group['grants'] > 1
        counts['multi_enqueue_cycles'] += group['enqueues'] > 1
        for k, n in group.items():
            peak[k] = max(peak[k], n)
            if k in total:
                total[k] += n

    with path.open() as f:
        for line in f:
            bits = line.split()
            if not bits:
                continue
            if bits[0] == 'R':
                changes.append(list(map(int, bits[1:])))
            if bits[0] not in ('C', 'G', 'Q'):
                continue
            cycle = int(bits[1])
            if cycle != prev_cycle:
                assert prev_cycle is None or cycle > prev_cycle
                flush()
                prev_cycle = cycle
                owners.clear()
                group = dict(candidates=0, grants=0, enqueues=0, blocked=0)
            if bits[0] == 'C':
                owners.add(int(bits[2]))
                group['candidates'] += 1
                group['blocked'] += int(bits[3])
            elif bits[0] == 'G':
                group['grants'] += 1
            else:
                group['enqueues'] += 1
    flush()
    assert total['candidates'] == stats['candidates'] and total['grants'] == stats['eligible']
    return dict(totals=total, maxima=peak, group_counts=counts, resize_events=changes)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scratch', type=Path)
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    profile(args.scratch.resolve(), args.jobs)
