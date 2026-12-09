#!/usr/bin/env python3
"""Materialize an instance-owned public RUNLTS candidate in a new private directory."""
import argparse
import hashlib
from pathlib import Path
from textwrap import indent

from check import FILES, replace_one


def render(source):
    # These line numbers refer to the verified competition member. Move existing
    # declarations and initializers verbatim so geometry, bias patterns and
    # counting logic come from the supplied artifact.
    lines = source.splitlines(keepends=True)
    members = []

    def take(first, last):
        code = ''.join(lines[first - 1:last])
        lines[first - 1:last] = [''] * (last - first + 1)
        return code

    for line, typename, name in [(74, 'RBias_', 'RBias'), (132, 'WR_', 'WR'),
                                 (422, 'wBias', 'bias_components'),
                                 (564, 'IMLI_WeightGroup', 'IMLI_components')]:
        assert lines[line - 1].strip() == f'}} {name};'
        lines[line - 1] = '};\n'
        members.append(f'{typename} {name};\n')
    members += [take(140, 140), take(451, 485)]
    # Old static-storage zero-initialization includes unused slot zero of
    # history geometry (the recurrence actually reads m[0]).
    for line in (591, 592, 629, 640, 641, 652, 655, 656, 657, 658, 662, 686):
        members.append(take(line, line).replace(';', '{};', 1))
    take(596, 596)
    members.append('int8_t FirstH{};\nint8_t SecondH{};\n')
    lines[660] = lines[660].replace('static int', 'static constexpr int')
    members += ['std::unique_ptr<gentry[]> low_storage;\n',
                'std::unique_ptr<gentry[]> high_storage;\n',
                take(664, 684), take(759, 822)]
    lines[876] += indent(''.join(members), '    ')
    # Define host metadata, including fields copied into checkpoints before
    # use, and preserve every explicitly specified in-class prior.
    for line in (690, 691, 692, 693, 720, 721, 722, 724,
                 727, 728, 729, 732, 733, 734, 735, 736, 737, 884):
        lines[line - 1] = lines[line - 1].replace(';', '{};', 1)
    lines[877] = '    int NewlyDecay = 0;\n    int NewlyUseful = 4;\n'
    # Retain all original bank view aliases. Each array has exactly one owner.
    for line, slot, name in [(925, '1', 'low_storage'), (928, 'BORN', 'high_storage')]:
        extent = lines[line - 1].split('new gentry[')[1].split('];')[0]
        lines[line - 1] = (f'        {name} = std::make_unique<gentry[]>({extent});\n'
                           f'        gtable[{slot}] = {name}.get();\n')
    # Optional test access exists only in separately compiled diagnostic units.
    for line in (25, 77):
        lines[line - 1] += '#ifdef PUBLIC_RUNLTS_RESET_TEST\n    friend struct ResetObserver;\n#endif\n'
    lines[876] += '#ifdef PUBLIC_RUNLTS_RESET_TEST\n    friend struct ResetObserver;\n#endif\n'
    lines[1672] = lines[1672].replace('p_impl->terminate()', 'p_impl.reset()')
    rendered = replace_one(''.join(lines), 'threshold_update = [PC]', 'threshold_update = [PC, this]')
    return '#include <memory>\n' + rendered


def create(source, dest):
    for name, expected in FILES.items():
        if hashlib.sha256((source / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'unexpected public input {name}')
    dest.mkdir(parents=True)
    for name in FILES:
        text = (source / name).read_text()
        if name == 'my_cond_branch_predictor.cc':
            text = render(text)
        if name == 'my_cond_branch_predictor.h':
            text = replace_one(text, '    void setup();',
                '#ifdef PUBLIC_RUNLTS_RESET_TEST\n'
                '    const nRUNLTS::RUNLTS* state_for_test() const { return p_impl.get(); }\n'
                '#endif\n    void setup();')
        (dest / name).write_text(text)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('new_private_directory', type=Path)
    args = parser.parse_args()
    create(args.source, args.new_private_directory)
