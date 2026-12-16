#!/usr/bin/env python3
"""Read a Max patcher as text, or compare two patchers by what they do.

Usage:  patcher_text.py show FILE           every box and cord, subpatchers and embedded bpatchers indented
        patcher_text.py diff FILE FILE      boxes (text) and cords that only one of them has, per subpatcher;
                                            positions, colours and ids are ignored. Exit status 1 if they differ
        patcher_text.py trace FILE TEXT     what every box with TEXT in it sends on, in the order Max does it: right outlet first,
                                            and from one outlet the box further right (then the lower one) first; a second visit: "..."
        patcher_text.py trace --up FILE TEXT    what leads to these boxes
        patcher_text.py --self-test

Used 2026-12-14 to trace the demo's modulation: /modulate is a changed copy of /control, so the diff shows what the author
changed, and the diff of a package copy with the one before shows exactly what a fix script did. trace (2026-12-16) answered in which
order /modulate computes the position, the levels and the grain. It follows cords only: send/receive, pattr and JavaScript by name are
other boxes (search them with show), and it does not know which outlet a box really uses.
One file for all Max projects (ag.granular.suite-fork scripts/, JamomaCore port-tools/, LitterPower and oldbus tools/, TapTools-Max
scripts/, JamomaMax3 tools/package/): change all copies.
"""
import collections
import json
import sys


def words(t):
    return ' '.join(map(str, t)) if isinstance(t, list) else str(t)


def label(b):
    t = words(b.get('text') or b.get('name') or b['maxclass'])
    return t + (f' args={b["args"]}' if b.get('args') else '')


def load(path):
    with open(path, encoding='utf-8', errors='replace') as f:
        return json.load(f)['patcher']


def cords(p):
    ids = {b['box']['id']: label(b['box']) for b in p.get('boxes', [])}
    for line in p.get('lines', []):
        (a, o), (b, i) = line['patchline']['source'][:2], line['patchline']['destination'][:2]
        if a in ids and b in ids:
            yield a, o, b, i, ids


def show(p, title, depth=0, out=print):
    pad = '   ' * depth
    out(f'{pad}=== {title}')
    for b in (b['box'] for b in p.get('boxes', [])):
        out(f'{pad} {b["id"].replace("obj-", "")} [{b["maxclass"]}] {label(b)!r}')
    for a, o, b, i, ids in cords(p):
        out(f'{pad}    {a.replace("obj-", "")}:{ids[a][:90]} {o} -> {b.replace("obj-", "")}:{ids[b][:90]} {i}')
    for b in (b['box'] for b in p.get('boxes', [])):
        if isinstance(b.get('patcher'), dict):
            show(b['patcher'], label(b)[:90], depth + 1, out)


def collect(p, path='', out=None):
    out = {} if out is None else out
    c = out.setdefault(path, collections.Counter())
    for b in (b['box'] for b in p.get('boxes', [])):
        c['box  ' + label(b)] += 1
        if isinstance(b.get('patcher'), dict):
            collect(b['patcher'], path + '/' + label(b)[:60], out)
    for a, o, b, i, ids in cords(p):
        c[f'cord {ids[a][:120]} [{o}] -> {ids[b][:120]} [{i}]'] += 1
    return out


def diff(a, b):
    a, b, out = collect(a), collect(b), []
    for path in sorted(set(a) | set(b)):
        x, y = a.get(path, collections.Counter()), b.get(path, collections.Counter())
        lines = [f'  - {n} x {t[:400]}' for t, n in sorted((x - y).items())]
        lines += [f'  + {n} x {t[:400]}' for t, n in sorted((y - x).items())]
        if lines:
            out += [f'## {path or "/"}'] + lines
    return out


def patchers(p, path=''):
    yield path or '/', p
    for b in (b['box'] for b in p.get('boxes', [])):
        if isinstance(b.get('patcher'), dict):
            yield from patchers(b['patcher'], f'{path}/{label(b)[:60]}')


def follow(p, start, up=False):
    """Lines of what START sends on (or, with up, what leads to it), depth first as Max sends."""
    by = {b['box']['id']: b['box'] for b in p.get('boxes', [])}
    links = [(tuple(l['patchline']['source'][:2]), tuple(l['patchline']['destination'][:2])) for l in p.get('lines', [])]
    links = [(a, b) for a, b in links if a[0] in by and b[0] in by]

    def place(i):
        x, y = (list(by[i].get('patching_rect') or []) + [0, 0])[:2]
        return -x, -y
    out, seen, todo = [], set(), [(0, start, '')]
    while todo:
        depth, i, how = todo.pop()
        again = i in seen
        out.append(f'{"   " * depth}{how}{label(by[i])[:300]}{" ..." if again else ""}')
        if again:
            continue
        seen.add(i)
        if up:
            nxt = sorted(((b[1], a[1], a[0]) for a, b in links if b[0] == i))
            nxt = [(depth + 1, a, f'[inlet {n} <- outlet {o}] ') for n, o, a in nxt]
        else:
            nxt = sorted(((a[1], b) for a, b in links if a[0] == i), key=lambda t: (-t[0], place(t[1][0]), -t[1][1]))
            nxt = [(depth + 1, b[0], f'[{o} -> {b[1]}] ') for o, b in nxt]
        todo += reversed(nxt)
    return out


def trace(p, what, up=False):
    out = []
    for path, q in patchers(p):
        for b in (b['box'] for b in q.get('boxes', [])):
            if what in label(b):
                out += [f'## {path}'] + follow(q, b['id'], up)
    return out


def self_test():
    def patch(text, outlet, x=0):
        sub = {'boxes': [{'box': {'id': 'obj-1', 'maxclass': 'ftm.mess', 'text': [text]}}], 'lines': []}
        return {'boxes': [{'box': {'id': 'obj-1', 'maxclass': 'newobj', 'text': 'p a', 'patcher': sub, 'patching_rect': [x]}},
                          {'box': {'id': 'obj-2', 'maxclass': 'button'}}],
                'lines': [{'patchline': {'source': ['obj-1', outlet], 'destination': ['obj-2', 0]}}]}
    lines = []
    show(patch('_($a = 1)', 0), 'test', out=lines.append)
    ok = [not diff(patch('x', 0), patch('x', 0, x=9)), any('_b' in d for d in diff(patch('_a', 0), patch('_b', 0))),
          len(diff(patch('x', 0), patch('x', 1))) == 3, any('_($a = 1)' in t for t in lines)]
    # trace: t b b sends its right outlet first; from one outlet the right box first; a loop ends
    def box(i, x, y=0):
        return {'box': {'id': i, 'maxclass': 'newobj', 'text': i, 'patching_rect': [x, y, 20, 20]}}

    def cord(a, o, b, i=0):
        return {'patchline': {'source': [a, o], 'destination': [b, i]}}
    t = {'boxes': [box('tbb', 0), box('left', 0), box('right', 90), box('low', 90, 50), box('last', 0)],
         'lines': [cord('tbb', 0, 'last'), cord('tbb', 1, 'left'), cord('tbb', 1, 'right', 1), cord('tbb', 1, 'low'), cord('last', 0, 'tbb')]}
    ok += [trace(t, 'tbb') == ['## /', 'tbb', '   [1 -> 0] low', '   [1 -> 1] right', '   [1 -> 0] left', '   [0 -> 0] last',
                               '      [0 -> 0] tbb ...'],
           trace(t, 'right', up=True)[:3] == ['## /', 'right', '   [inlet 1 <- outlet 1] tbb'],
           trace({'boxes': [{'box': {'id': 'a', 'maxclass': 'newobj', 'text': 'p x', 'patcher': t}}]}, 'low')[0] == '## /p x',
           trace(t, 'nothing') == []]
    print(f'self-test: {ok.count(False)} failed')
    return 0 if all(ok) else 1


def main(argv):
    if argv == ['--self-test']:
        return self_test()
    if argv[:1] == ['trace']:
        up = argv[1:2] == ['--up']
        args = argv[2:] if up else argv[1:]
        if len(args) != 2 or args[0].startswith('-'):
            sys.exit(__doc__)
        out = trace(load(args[0]), args[1], up)
        print('\n'.join(out) if out else 'no box with this text')
        return 0 if out else 1
    if any(a.startswith('-') for a in argv) or [argv[:1], len(argv)] not in ([['show'], 2], [['diff'], 3]):
        sys.exit(__doc__)
    if argv[0] == 'show':
        show(load(argv[1]), argv[1])
        return 0
    out = diff(load(argv[1]), load(argv[2]))
    print('\n'.join(out) if out else 'no difference')
    return 1 if out else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(errors='replace')   # Windows console: names with ≈
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:
        sys.exit(0)
