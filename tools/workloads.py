#!/usr/bin/env python3
"""The frozen workloads: rend and the pinned gawk on the same programs and inputs, with each
program's CPU time and peak memory. Own code.

    tools/workloads.py [--bin target/release/rend] [--gnu .oracle/awk] [--output target/workloads.json]
                       [--before-bin PATH] [--rounds 1] [--only NAME] [--field]
    tools/workloads.py --check      the table alone: its frozen digest, and every input's bytes

tests/workloads.json lists every workload with the milestone that first runs it, and the
milestone reached. A workload past that is printed as `not yet`, by name, and never counted.
The table is frozen: FROZEN below is the digest of its programs and inputs, so a row changes
only in a commit that says so here. Inputs are written by this file from its own generator,
and each is refused unless its sha256 is the table's.

Every run's standard output must have the same bytes and status for all programs. CPU time is
user plus system, read with peak resident memory by /usr/bin/time, a small parent, so a
reading starts near nothing. Peak memory is gated: at most the row's `times` x gawk's peak
plus `slack_kib`. Time is printed and recorded. With --before-bin, a second rend, the rounds
interleave rend, before, gawk and gawk again; a row then fails when rend's median CPU time is
over SLOWER x before's, and is void (reported, and failing the run) when the two gawk medians
differ by more than CONTROL: the host moved, so the row says nothing. A row with `timed`
false is too short for that and is held to its memory and output alone. That comparison needs
--rounds 5 or more, a quiet host and a pinned CPU. --field runs outside the pinned container
against any gawk, and gates nothing.
"""
import argparse, hashlib, json, os, pathlib, shutil, statistics, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
TABLE = ROOT / 'tests' / 'workloads.json'
FROZEN = '8aec1118031cdac2756f1a2457005a8c8678abb0c388fe93388279cd99748092'
SLOWER = 1.03
CONTROL = 0.03
# /usr/bin/time prints hundredths of a second, so a reading is allowed one.
TICK = 0.01
WORDS = ('alpha beta gamma delta error errno warn info open close read write seek total user node '
         'left right north south one two three four').split()


class Seeded:
    """splitmix64: the same numbers on every platform and Python."""

    def __init__(self, seed):
        self.state = seed

    def below(self, n):
        self.state = (self.state + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
        return (z ^ (z >> 31)) % n


def lines_text(times):
    """20,000 log-like lines, seven blank-separated fields, repeated `times` times."""
    rng = Seeded(1)
    word = lambda: WORDS[rng.below(len(WORDS))]
    out = []
    for i in range(20000):
        out.append('%d %s %d.%02d %s %s%d %s %s\n' % (i, word(), rng.below(1000), rng.below(100), word(), word(),
                                                     rng.below(50), word(), word()))
    return ''.join(out).encode() * times


def colons_text(times):
    """20,000 lines of six colon-separated fields, repeated `times` times."""
    rng = Seeded(2)
    word = lambda: WORDS[rng.below(len(WORDS))]
    return ''.join('%s:x:%d:%d:%s %s:/home/%s\n' % (word(), rng.below(9999), rng.below(99), word(), word(), word())
                   for _ in range(20000)).encode() * times


def keys_text():
    """200,000 distinct keys, one a line."""
    rng = Seeded(3)
    return ''.join('k%d-%d\n' % (rng.below(1 << 30), i) for i in range(200000)).encode()


def long_text():
    """One line of 8 MiB."""
    return b'abcdefg ' * (1 << 20) + b'\n'


# The long inputs give a cheap program about half a second of gawk's time; the short ones are for
# programs that spend much more on each line.
INPUTS = {'lines': lambda: lines_text(128), 'lines-short': lambda: lines_text(16),
          'colons': lambda: colons_text(128), 'colons-short': lambda: colons_text(16),
          'keys': keys_text, 'long': long_text, 'none': lambda: b''}


def frozen_digest(table):
    """The digest of what is frozen: each row's name, milestone, program, input and whether it is timed, and the inputs."""
    rows = [[r['name'], r['milestone'], r['argv'], r['input'], r['timed']] for r in table['workloads']]
    return hashlib.sha256(json.dumps([rows, table['inputs']], sort_keys=True).encode()).hexdigest()


def refuse(text):
    print('workloads: REFUSED: ' + text, flush=True)
    sys.exit(2)


def load():
    table = json.loads(TABLE.read_text())
    seen = frozen_digest(table)
    if seen != FROZEN:
        refuse('tests/workloads.json is not the frozen table: digest %s' % seen)
    return table


def make_inputs(table, names, work):
    made = {}
    for name in names:
        data = INPUTS[name]()
        if hashlib.sha256(data).hexdigest() != table['inputs'][name]:
            refuse('input %s: sha256 %s is not the table\'s' % (name, hashlib.sha256(data).hexdigest()))
        made[name] = work / name
        made[name].write_bytes(data)
    return made


def measured(binary, argv, path, work):
    """One run: CPU seconds, peak KiB, and the output's size, sha256 and the status."""
    report = work / 'time'
    mac = sys.platform == 'darwin'
    how = ['/usr/bin/time', '-l' if mac else '-f%U %S %M', '-o', str(report)]
    env = {'PATH': os.defpath, 'LC_ALL': 'C', 'HOME': str(work)}
    with open(path, 'rb') as given:
        child = subprocess.Popen(how + [str(binary)] + argv, cwd=work, env=env, stdin=given,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        h, size = hashlib.sha256(), 0
        while chunk := child.stdout.read(65536):
            h.update(chunk)
            size += len(chunk)
        status = child.wait()
    text = report.read_text()
    if mac:
        first = text.split()
        cpu = float(first[first.index('user') - 1]) + float(first[first.index('sys') - 1])
        kib = next(int(s.split()[0]) for s in text.splitlines() if 'maximum resident set size' in s) // 1024
    else:
        user, system, peak = text.strip().splitlines()[-1].split()
        cpu, kib = float(user) + float(system), int(peak)
    return cpu, kib, (size, h.hexdigest(), status)


def judge(row, reading):
    """Every failure of one row, as a sentence."""
    name, out = row['name'], []
    answers = {p: r['answer'] for p, r in reading.items()}
    if any(a != answers['gnu'] for a in answers.values()):
        return ['%s: the programs give different output or status' % name]
    if answers['gnu'][2] != 0:
        return ['%s: exit status %d' % (name, answers['gnu'][2])]
    if min(r['peak_kib'] for r in reading.values()) <= 0:
        return ['%s: no peak was read' % name]
    bound = row['times'] * reading['gnu']['peak_kib'] + row['slack_kib']
    if reading['rend']['peak_kib'] > bound:
        out.append('%s: rend peaks at %d KiB, over %d' % (name, reading['rend']['peak_kib'], bound))
    if 'before' in reading and row['timed']:
        gnu, again = reading['gnu']['cpu'], reading['gnu-again']['cpu']
        if gnu <= 0 or abs(again - gnu) > CONTROL * gnu + TICK:
            out.append('%s: VOID: gawk took %.3f s and then %.3f s' % (name, gnu, again))
        elif reading['rend']['cpu'] > SLOWER * reading['before']['cpu'] + TICK:
            out.append('%s: slower: %.3f s, before %.3f s' % (name, reading['rend']['cpu'], reading['before']['cpu']))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bin', default='target/release/rend')
    ap.add_argument('--gnu', default='.oracle/awk')
    ap.add_argument('--before-bin')
    ap.add_argument('--output', default='target/workloads.json')
    ap.add_argument('--rounds', type=int, default=1)
    ap.add_argument('--only')
    ap.add_argument('--field', action='store_true')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    table = load()
    (ROOT / 'target').mkdir(exist_ok=True)
    if a.check:
        with tempfile.TemporaryDirectory(prefix='workloads-', dir=ROOT / 'target') as tmp:
            make_inputs(table, sorted(INPUTS), pathlib.Path(tmp))
        print('workloads: PASS the table is frozen: %d workloads, %d inputs' % (len(table['workloads']), len(INPUTS)))
        return 0
    if not a.field and os.environ.get('REND_IN_CONTAINER') != '1':
        refuse('the gate runs in the pinned container (tools/in-container)')
    if a.before_bin and a.rounds < 5:
        refuse('a comparison with --before-bin needs --rounds 5 or more')
    programs = {'rend': a.bin}
    if a.before_bin:
        programs['before'] = a.before_bin
    programs['gnu'] = a.gnu
    if a.before_bin:
        programs['gnu-again'] = a.gnu
    programs = {k: (ROOT / v).resolve() for k, v in programs.items()}
    for name, path in programs.items():
        if not path.is_file():
            refuse('no %s at %s' % (name, path))
    ready = [r for r in table['workloads'] if r['milestone'] <= table['reached'] and a.only in (None, r['name'])]
    if not ready:
        refuse('no workload to run')
    record, failures = [], []
    with tempfile.TemporaryDirectory(prefix='workloads-', dir=ROOT / 'target') as tmp:
        work = pathlib.Path(tmp)
        inputs = make_inputs(table, sorted({r['input'] for r in ready}), work)
        for row in ready:
            runs = {p: [] for p in programs}
            for _ in range(a.rounds):
                for p, binary in programs.items():
                    runs[p].append(measured(binary, row['argv'], inputs[row['input']], work))
            reading = {}
            for p, rs in runs.items():
                if len({r[2] for r in rs}) != 1:
                    refuse('%s: %s gave different output from run to run' % (row['name'], p))
                reading[p] = {'cpu': statistics.median(r[0] for r in rs), 'cpu_runs': [r[0] for r in rs],
                              'peak_kib': max(r[1] for r in rs), 'answer': rs[0][2]}
            said = judge(row, reading)
            failures += said
            record.append(dict(name=row['name'], readings=reading, failures=said))
            print('workload %s: %s' % (row['name'], '; '.join('%s %.2f s %d KiB' % (p, r['cpu'], r['peak_kib'])
                                                              for p, r in reading.items())), flush=True)
    for r in table['workloads']:
        if r['milestone'] > table['reached']:
            print('workload %s: not yet (M%d)' % (r['name'], r['milestone']))
    digests = {p: hashlib.sha256(b.read_bytes()).hexdigest() for p, b in programs.items()}
    (ROOT / a.output).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / a.output).write_text(json.dumps(dict(binaries=digests, rows=record, failures=failures), indent=1) + '\n')
    for f in failures:
        print('FAIL ' + f)
    print('workloads: %d run, %d not yet, %d failures%s' % (len(ready), sum(
        r['milestone'] > table['reached'] for r in table['workloads']), len(failures), ' (field: gates nothing)' if a.field else ''))
    return 1 if failures and not a.field else 0


if __name__ == '__main__':
    sys.exit(main())
