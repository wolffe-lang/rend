#!/usr/bin/env python3
"""The language, read whole: rend's parser against the pinned gawk's. No stored answers. Own code.

    tools/parse-oracle.py [--bin target/native/rend] [--gnu .oracle/awk] [--field] [--only GLOB] [--every N] [--jobs N]

Each row of tests/parse/*.jsonl is a program. Two things are asked of it.

1. The same programs are taken. gawk reads the text under -o/dev/null, which parses and never
   runs it; rend reads it under --rend-parse. Both take it or both refuse it. A row may carry
   `later`, the name of something gawk takes and rend refuses by name until its milestone, or
   `differs`, why the two disagree for now or by decision: then gawk must take the first and
   rend refuse it with exit 2, and exactly one of them must take the second, so a row that starts
   to agree is stale and fails.
2. It is read the same way. --rend-parse prints the program back with every grouping in
   parentheses. gawk runs the original and the print-back on the same input in fresh
   directories, and standard output, exit status and the files left behind must be equal. And
   rend must print the print-back unchanged. A row with `run` false is only asked to be taken:
   it would not end, or gawk stops at a fault this check is not about.

Standard error is not compared: gawk quotes the program's text there, and the texts differ.
The gate runs in the pinned container against .oracle/awk; --field takes any gawk ($REND_FIELD_GAWK)
and gates nothing. --every N takes one row in N. Exit 1 on any difference.
"""
import argparse, collections, concurrent.futures, fnmatch, hashlib, json, os, pathlib, shutil, subprocess, sys, tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
INPUT = b'1 2 3\nb a 10\n\n0 x 2\n'
FILES = {'f': b'f1\nf2\n', '1': b'one\n'}


def refuse(text):
    print('parse-oracle: REFUSED: ' + text, flush=True)
    sys.exit(2)


def call(binary, argv, cwd, given=b''):
    env = {'PATH': os.defpath, 'HOME': str(cwd), 'LC_ALL': 'C', 'SHELL': '/bin/sh', 'TERM': 'dumb'}
    try:
        r = subprocess.run(['awk'] + argv, executable=str(binary), cwd=cwd, env=env, input=given, capture_output=True,
                           timeout=20)
    except subprocess.TimeoutExpired:
        return None, b'', b'TIMEOUT'
    return r.returncode, r.stdout, r.stderr


TRIES = 5


def ran(gawk, text, work):
    """What a program does: its status, its output and every file it leaves.

    Some rows print into a command that is not there. The shell then ends before or after gawk
    writes, by chance, and about once in 300 runs gawk stops with a broken pipe. Such a run says
    nothing about how the program was read, so it is made again. One that breaks every time counts."""
    for _ in range(TRIES):
        outcome, broke = once(gawk, text, work)
        if not broke:
            break
    return outcome


def once(gawk, text, work):
    work.mkdir(parents=True)
    for name, data in FILES.items():
        (work / name).write_bytes(data)
    status, out, err = call(gawk, [text], work, INPUT)
    left = {str(p.relative_to(work)): p.read_bytes().hex() for p in sorted(work.rglob('*')) if p.is_file()}
    shutil.rmtree(work)
    return (status, out.hex(), left), b'Broken pipe' in err


def check(row, rend, gawk, work):
    """(verdict, why) for one row."""
    work.mkdir(parents=True)
    try:
        text = row['program']
        gnu, _, _ = call(gawk, ['-o/dev/null', text], work)
        ours, printed, said = call(rend, ['--rend-parse', text], work)
        if gnu is None or ours not in (0, 1, 2):
            return 'differ', 'gawk %s, rend %s %s' % (gnu, ours, said[-200:].decode('latin-1'))
        for key, right in (('later', gnu == 0 and ours == 2), ('differs', (gnu == 0) != (ours == 0))):
            if key in row:
                return ('reviewed' if right else 'stale-review'), '%s: gawk %d, rend %d' % (row[key], gnu, ours)
        if (gnu == 0) != (ours == 0):
            return 'differ', 'gawk %s it, rend %s it: %s' % ('takes' if gnu == 0 else 'refuses', 'takes' if ours == 0
                                                             else 'refuses', said.decode('latin-1').strip()[-160:])
        if gnu != 0:
            return 'refused', ''
        text_back = printed.decode('latin-1').encode('latin-1').decode('utf-8', 'surrogateescape')
        again, reprinted, _ = call(rend, ['--rend-parse', text_back], work)
        if again != 0 or reprinted != printed:
            return 'differ', 'the print-back prints otherwise: %r then %r' % (printed, reprinted)
        if not row.get('run', True):
            return 'taken', ''
        first, second = ran(gawk, text, work / 'a'), ran(gawk, text_back, work / 'b')
        if first != second:
            return 'differ', 'read otherwise: %s: %r, not %r' % (printed.decode('latin-1').strip(), second, first)
        return 'agree', ''
    finally:
        shutil.rmtree(work, ignore_errors=True)


def load():
    rows, seen = [], set()
    for path in sorted((ROOT / 'tests' / 'parse').glob('*.jsonl')):
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if row['name'].lower() in seen:
                refuse('two rows share the name ' + row['name'])
            seen.add(row['name'].lower())
            rows.append(row)
    return rows


def pinned():
    if os.environ.get('REND_IN_CONTAINER') != '1':
        refuse('the gate runs in the pinned container (tools/in-container)')
    pin = tomllib.loads((ROOT / 'rend-oracle.toml').read_text())['oracle']['binary_sha256']
    gawk = ROOT / '.oracle' / 'awk'
    if not pin or not gawk.is_file() or hashlib.sha256(gawk.read_bytes()).hexdigest() != pin:
        refuse('.oracle/awk is not the pinned binary')
    return gawk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bin', default='target/native/rend')
    ap.add_argument('--gnu')
    ap.add_argument('--field', action='store_true')
    ap.add_argument('--only')
    ap.add_argument('--every', type=int, default=1)
    ap.add_argument('--jobs', type=int, default=2)
    a = ap.parse_args()
    if a.field:
        gawk = pathlib.Path(a.gnu or os.environ.get('REND_FIELD_GAWK') or shutil.which('gawk') or '')
    elif a.gnu or a.every != 1:
        refuse('--gnu and --every go with --field')
    else:
        gawk = pinned()
    rend = (ROOT / a.bin).resolve()
    for binary in (rend, gawk):
        if not binary.is_file():
            refuse('no program at %s' % binary)
    rows = [r for r in load() if not a.only or fnmatch.fnmatchcase(r['name'], a.only)][::a.every]
    if not rows:
        refuse('no row to ask')
    out = ROOT / 'target' / 'parse'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    counts = collections.Counter()
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        for row, (verdict, why) in zip(rows, pool.map(lambda r: check(r, rend, gawk.resolve(), out / r['name']), rows)):
            counts[verdict] += 1
            if verdict in ('differ', 'stale-review'):
                print('%s %s: %s  <= %r' % (verdict.upper(), row['name'], why, row['program']), flush=True)
    wrong = counts['differ'] + counts['stale-review']
    line = 'parse-oracle: %d programs: %d agree, %d taken, %d refused by both, %d reviewed, %d differ, %d stale reviews%s' % (
        len(rows), counts['agree'], counts['taken'], counts['refused'], counts['reviewed'], counts['differ'],
        counts['stale-review'], ' (field: gates nothing)' if a.field else '')
    print(line, flush=True)
    (out / 'summary.json').write_text(json.dumps(counts, sort_keys=True) + '\n')
    return 1 if wrong and not a.field else 0


if __name__ == '__main__':
    sys.exit(main())
