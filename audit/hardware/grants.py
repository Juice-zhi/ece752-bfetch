"""Check a grouped hardware grant computation against the scalar N=64 rule.

Each of 12 logical register records has one permission and up to 11 candidates
in the generator's original order. The fixed seed makes tie-breaking reproducible.
"""
import random


def serial(phase, group):
    grants = []
    for r, (width, blocked) in enumerate(group):
        for lane in range(width):
            if blocked:
                phase = (phase + 1) % 64
                if phase == 0:
                    grants.append((r, lane))
    return grants, phase


def grouped(phase, group):
    prefix = 0
    grants = []
    for r, (width, blocked) in enumerate(group):
        count = width if blocked else 0
        first = 63 - ((phase + prefix) % 64)
        if first < count:
            grants.append((r, first))  # width <= 11, hence at most one per record
        prefix += count
    return grants, (phase + prefix) % 64


# Agreement for every single record is compositional because both functions
# pass the same six-bit phase to the next ordered record.
for initial in range(64):
    for width in range(12):
        for blocked in (False, True):
            record = [(width, blocked)]
            assert serial(initial, record) == grouped(initial, record)
print('1536 single-record transitions matched exhaustively')
rng = random.Random(752)
groups = [[(11, True)] * 12, [(0, True)] * 12, [(11, False)] * 12]
groups += [[(rng.randrange(12), rng.choice((True, False))) for _ in range(12)]
           for _ in range(256)]
peak = 0
for phase in range(64):
    for group in groups:
        reference = serial(phase, group)
        assert grouped(phase, group) == reference
        peak = max(peak, len(reference[0]))
print(f'{64 * len(groups)} ordered lane groups matched; peak {peak} grants')
print('pre-phase 63, all 132 blocked:', grouped(63, groups[0]))
