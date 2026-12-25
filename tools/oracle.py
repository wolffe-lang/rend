#!/usr/bin/env python3
r"""Byte oracle: rend against the pinned gawk, case by case; no stored answers.

Adapted from wolffe-lang/molt 4f5b0daa tools/oracle.py; own code.

    tools/oracle [--bin target/native/rend] [--only GLOB] [--field [--cases DIR]]
    tools/oracle [--bin …] [--only GLOB] --capture-reference FILE | --replay-reference FILE

Each case in tests/cases/*.jsonl (one JSON object a line) names `argv` (after argv[0]),
and may give `stdin` and `files` ({"text": …} or {"base64": …}, each with an optional
"repeat": N for that many copies of it, and for a file an optional "mode"; or
{"kind": "dir"}, {"kind": "symlink", "target": …} or {"kind": "hardlink", "target": an
earlier file}), `env`, `fsize` (a file-size limit in bytes, with SIGXFSZ ignored, so a
write past it fails), `tree: true` to compare the directory after the run, and
`stdin_rest: true` to feed stdin (at most 16 KiB) through a pipe and compare the bytes the
program left unread in it, as a fifth field of the outcome, and `order: "free"` for a case
whose output lines follow an array's iteration order, which POSIX leaves unspecified: its
standard output is compared as sorted lines (CONTRACT.md, M6), and nothing else about it is
relaxed. Both programs run as `awk` (gawk names itself by argv[0]), or as the case's `argv0` when it
gives one, in fresh, identical directories with LC_ALL=C, a scratch HOME, SHELL=/bin/sh
and TERM=dumb.
stdout, stderr, the status and, for `tree` cases, every entry's type, mode, target,
bytes, link count and inode identity are compared: `was P,Q` when the entry is the inode
the paths P and Q named before the run, `new` otherwise. No text is normalised. A name in `argv` or `files` may hold a JSON
surrogate escape (\udc80 to \udcff) for a byte that is not UTF-8. A case whose files the
host cannot make (macOS refuses names that are not UTF-8) runs neither program: it is
setup-refused, never agree; a field run reports it and the gate refuses the run.

tests/divergences.json holds published differences: {name: {rule, case_sha256, gnu, rend}},
each outcome as [stdout hex, stderr text, status, tree]. A case agrees, is reviewed (its
outcomes equal the entry exactly), or differs; a review whose case or outcome moved is
stale. Under the rule gnu-crashes alone, an entry's gnu may be null, where gawk crashes
or prints memory it never wrote: GNU's outcome is then not compared, and rend's must still
equal the entry exactly. A null gnu under any other rule is refused before any case runs. Exit 1 on any difference or stale review. The gate runs in the pinned container
against .oracle/awk, and refuses to compare any case while rend-oracle.toml's
binary_sha256 is empty or .oracle/awk is not that binary. --field compares with a local
gawk (`gawk`, or $REND_FIELD_GAWK) and never gates; only it may read another case
directory (`--cases tests/corpus`, a corpus kept out of the gate).

--capture-reference FILE keeps gawk's outcomes from a gate run: each case's outcome by name,
with the case's digest and rend-oracle.toml's [oracle] table, as gzip with no time in it. Only a
run with nothing differing, no stale review and nothing setup-refused writes it, and any earlier
file is removed first. --replay-reference FILE compares rend against those outcomes and never
runs gawk, nor looks for it: the PAX posture replay (tools/pax-posture), where .oracle/ is
absent. Before any case runs, every selected case must be in the file unchanged, and the file's
pin must be rend-oracle.toml's; otherwise the replay is refused. Both are the gate's alone: no
--field.
"""
import argparse, base64, fnmatch, gzip, hashlib, json, os, pathlib, resource, shutil, signal, stat, subprocess, sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent


class SetupRefused(Exception):
    """A case's files could not be made on this host; neither program runs."""


def refuse(text):
    print('oracle: REFUSED: ' + text, flush=True)
    sys.exit(2)


def data(spec):
    if 'base64' in spec:
        return base64.b64decode(spec['base64']) * spec.get('repeat', 1)
    return spec.get('text', '').encode() * spec.get('repeat', 1)


def prepare(work, case):
    work.mkdir(parents=True)
    for name, spec in case.get('files', {}).items():
        try:
            make(work, name, spec)
        except OSError as e:
            raise SetupRefused('%s: %s' % (name.encode('utf-8', 'surrogateescape').decode('latin-1'), e.strerror))


def make(work, name, spec):
    dest = work / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    kind = spec.get('kind')
    if kind == 'dir':
        dest.mkdir(exist_ok=True)
    elif kind == 'symlink':
        dest.symlink_to(spec['target'])
        return
    elif kind == 'hardlink':
        os.link(work / spec['target'], dest)
        return
    else:
        dest.write_bytes(data(spec))
    dest.chmod(spec.get('mode', 0o755 if kind == 'dir' else 0o644))


def inodes(work):
    """{(device, inode): [the paths that name it]} before the run."""
    seen = {}
    for path in sorted(work.rglob('*')):
        st = path.lstat()
        seen.setdefault((st.st_dev, st.st_ino), []).append(str(path.relative_to(work)))
    return seen


def tree(work, before):
    out = []
    for path in sorted(work.rglob('*')):
        st = path.lstat()
        entry = [str(path.relative_to(work)), oct(stat.S_IMODE(st.st_mode))]
        if stat.S_ISLNK(st.st_mode):
            entry += ['symlink', os.readlink(path)]
        elif stat.S_ISDIR(st.st_mode):
            entry += ['dir', '']
        else:
            try:
                entry += ['file', path.read_bytes().hex()]
            except OSError as e:
                entry += ['file', 'unreadable: ' + e.strerror]
        names = before.get((st.st_dev, st.st_ino))
        entry += [st.st_nlink, 'was ' + ','.join(names) if names else 'new']
        out.append(entry)
    return out


def unlock(work):
    for path in [work] + [p for p in work.rglob('*') if p.is_dir() and not p.is_symlink()]:
        path.chmod(0o755)


def limit(fsize):
    """The child's file-size limit, with SIGXFSZ ignored so the write fails with EFBIG."""
    def apply():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (fsize, fsize))
    return apply


PIPE_HOLDS = 16384


def stdin_pipe(given):
    """A pipe holding the given bytes, its write end closed: the read end for a program's stdin. A pipe
    holds at least 16 KiB on Linux and macOS, so a case may give no more."""
    if len(given) > PIPE_HOLDS:
        refuse('stdin_rest takes at most %d bytes of stdin' % PIPE_HOLDS)
    read_end, write_end = os.pipe()
    os.write(write_end, given)
    os.close(write_end)
    return read_end


def drain(fd):
    """What is left in a pipe whose write end is closed."""
    rest = b''
    while chunk := os.read(fd, 65536):
        rest += chunk
    os.close(fd)
    return rest


def free_order(out):
    """Standard output as sorted lines, for a case whose lines follow an array's iteration order."""
    return b''.join(sorted(out.splitlines(keepends=True)))


def run(binary, case, work):
    prepare(work, case)
    before = inodes(work)
    env = {'PATH': os.defpath, 'HOME': str(work.parent), 'LC_ALL': 'C', 'SHELL': '/bin/sh', 'TERM': 'dumb'}
    env.update(case.get('env', {}))
    given = data(case.get('stdin', {}))
    feed = dict(stdin=stdin_pipe(given)) if case.get('stdin_rest') else dict(input=given)
    try:
        r = subprocess.run([case.get('argv0', 'awk')] + case['argv'], executable=str(binary), cwd=work, env=env,
                           capture_output=True, timeout=case.get('timeout', 10),
                           preexec_fn=limit(case['fsize']) if 'fsize' in case else None, **feed)
        stdout = free_order(r.stdout) if case.get('order') == 'free' else r.stdout
        outcome = [stdout.hex(), r.stderr.decode('latin-1'), r.returncode]
    except subprocess.TimeoutExpired:
        outcome = ['', 'HARNESS TIMEOUT', 124]
    outcome.append(tree(work, before) if case.get('tree') else None)
    if 'stdin' in feed:
        outcome.append(drain(feed['stdin']).hex())
    unlock(work)
    return outcome


def oracle_pin():
    return tomllib.loads((ROOT / 'rend-oracle.toml').read_text())['oracle']


def in_container():
    if os.environ.get('REND_IN_CONTAINER') != '1':
        refuse('the gate runs in the pinned container (tools/in-container)')


def pinned_reference():
    pin = oracle_pin()
    reference = ROOT / '.oracle' / 'awk'
    in_container()
    if not pin['binary_sha256']:
        refuse('rend-oracle.toml binary_sha256 is empty: the oracle is not pinned yet')
    if not reference.is_file():
        refuse('no oracle at .oracle/awk (tools/fetch-oracle stages it)')
    with open(reference, 'rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != pin['binary_sha256']:
            refuse('.oracle/awk is not the pinned binary')
    libc = subprocess.check_output(['ldd', '--version']).splitlines()[0].decode()
    if libc != pin['glibc_line']:
        refuse('libc identity: ' + libc)
    return reference


def case_digest(case):
    """A case's identity, as its review and the reference capture name it."""
    return hashlib.sha256(json.dumps(case, sort_keys=True).encode()).hexdigest()


def write_reference(path, pin, captured, counts):
    """gawk's outcomes from a run with nothing wrong: gzip with mtime 0, so the same run gives the same bytes."""
    if counts['differ'] or counts['stale-review'] or counts['setup-refused']:
        refuse('only a run with 0 differ, 0 stale reviews and 0 setup-refused may capture a reference')
    body = json.dumps({'oracle': pin, 'cases': captured}, sort_keys=True, separators=(',', ':')).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(body, mtime=0))


def load_reference(path, pin):
    """The captured cases, refused when the file cannot be read or was captured against another pin."""
    try:
        reference = json.loads(gzip.decompress(path.read_bytes()))
        cases = reference['cases']
    except (OSError, EOFError, ValueError, KeyError, TypeError) as e:
        refuse('the reference %s cannot be read: %s' % (path, e))
    if reference.get('oracle') != pin:
        refuse("the reference %s was captured against another oracle pin than rend-oracle.toml's" % path)
    return cases


def replayed(cases, name, case_sha):
    """gawk's captured outcome for a case, refused when the case is not there or has changed since."""
    saved = cases.get(name)
    if saved is None:
        refuse('%s has no outcome in the reference: capture again' % name)
    if saved.get('case_sha256') != case_sha:
        refuse('%s changed since the reference was captured: capture again' % name)
    return saved['gnu']


def load_cases(*directories):
    """Every case in each directory's *.jsonl, by directory, file name, then line. A case's name
    names its scratch directory and its diff file, so two names that differ only in case are
    refused too: macOS folds them into one path."""
    cases = [json.loads(line) for directory in directories for path in sorted(directory.glob('*.jsonl'))
             for line in path.read_text().splitlines() if line.strip()]
    seen = {}
    for c in cases:
        folded = c['name'].lower()
        if folded in seen:
            how = '' if seen[folded] == c['name'] else ', ignoring case'
            refuse('two cases share the name %s%s' % (seen[folded], how))
        seen[folded] = c['name']
    return cases


def check_reviews(reviews):
    """Refuse a review that leaves GNU's side uncompared under any rule but gnu-crashes."""
    for name, review in reviews.items():
        if 'gnu' in review and review['gnu'] is None and review.get('rule') != 'gnu-crashes':
            refuse("the review of %s leaves GNU's side uncompared under %s; only gnu-crashes may"
                   % (name, review.get('rule')))


def verdict(review, case_sha, gnu, rend):
    """agree, reviewed, differ or stale-review, for one case's two outcomes and its review."""
    if gnu == rend:
        return 'stale-review' if review else 'agree'
    if (review and review.get('case_sha256') == case_sha and 'gnu' in review
            and (review['gnu'] is None or review['gnu'] == gnu) and review.get('rend') == rend):
        return 'reviewed'
    return 'stale-review' if review else 'differ'


def cases_dir(field, directory):
    """The case directory: tests/cases, or for a field run the one --cases names."""
    if directory is None:
        return ROOT / 'tests' / 'cases'
    if not field:
        refuse('--cases goes with --field: the gate reads tests/cases only')
    path = ROOT / directory
    if not path.is_dir():
        refuse('no case directory %s' % directory)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bin', default='target/native/rend')
    ap.add_argument('--only')
    ap.add_argument('--field', action='store_true')
    ap.add_argument('--cases')
    ap.add_argument('--capture-reference')
    ap.add_argument('--replay-reference')
    a = ap.parse_args()
    if a.capture_reference and a.replay_reference:
        refuse('--capture-reference and --replay-reference are exclusive')
    if (a.capture_reference or a.replay_reference) and a.field:
        refuse('a reference is captured and replayed by the gate alone: no --field')
    capture = ROOT / a.capture_reference if a.capture_reference else None
    if capture is not None:
        capture.unlink(missing_ok=True)
    cases = load_cases(cases_dir(a.field, a.cases))
    selected = [c for c in cases if not a.only or fnmatch.fnmatchcase(c['name'], a.only)]
    replay = None
    if a.replay_reference:
        # Every case is checked against the file before any runs.
        in_container()
        saved = load_reference(ROOT / a.replay_reference, oracle_pin())
        replay = {c['name']: replayed(saved, c['name'], case_digest(c)) for c in selected}
    out = ROOT / 'target' / 'oracle'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    counts = {'agree': 0, 'reviewed': 0, 'differ': 0, 'stale-review': 0, 'setup-refused': 0}
    if not selected:
        print('oracle: 0 cases: nothing to compare', flush=True)
        (out / 'summary.json').write_text(json.dumps(dict(counts, cases=0), sort_keys=True) + '\n')
        return 0
    ours = (ROOT / a.bin).resolve()
    if not ours.is_file():
        refuse('no rend at ' + a.bin)
    if a.field:
        reference = pathlib.Path(os.environ.get('REND_FIELD_GAWK') or shutil.which('gawk') or '')
        if not reference.is_file():
            refuse('no local gawk for the field leg (gawk, or REND_FIELD_GAWK)')
    elif replay is not None:
        reference = ROOT / a.replay_reference
    else:
        reference = pinned_reference()
    reviews = json.loads((ROOT / 'tests' / 'divergences.json').read_text())
    check_reviews(reviews)
    mode = ('FIELD (non-gating)' if a.field else "REPLAY (gawk never runs: its outcomes from the reference)" if replay is not None
            else "GATE, capturing gawk's outcomes" if capture is not None else 'GATE')
    print('oracle: %s %s against %s, %d cases' % (mode, ours, reference, len(selected)), flush=True)
    captured = {}
    scratch = out / 'work'
    for case in selected:
        name = case['name']
        work = scratch / name
        case_sha = case_digest(case)
        try:
            gnu = replay[name] if replay is not None else run(reference, case, work / 'gnu')
            rend = run(ours, case, work / 'rend')
        except SetupRefused as e:
            counts['setup-refused'] += 1
            unlock(work)
            print('SETUP-REFUSED %s: %s' % (name, e), flush=True)
            continue
        if capture is not None:
            captured[name] = {'case_sha256': case_sha, 'gnu': gnu}
        outcome = verdict(reviews.get(name), case_sha, gnu, rend)
        counts[outcome] += 1
        if outcome != 'agree':
            (out / 'diffs').mkdir(exist_ok=True)
            (out / 'diffs' / (name + '.json')).write_text(json.dumps(
                dict(name=name, verdict=outcome, case_sha256=case_sha, gnu=gnu, rend=rend), indent=1) + '\n')
            print('%s %s' % (outcome.upper(), name), flush=True)
    summary = dict(counts, cases=len(selected))
    (out / 'summary.json').write_text(json.dumps(summary, sort_keys=True) + '\n')
    print('oracle: %d cases: %d agree, %d reviewed, %d differ, %d stale reviews%s' % (
        len(selected), counts['agree'], counts['reviewed'], counts['differ'], counts['stale-review'],
        ', %d setup-refused' % counts['setup-refused'] if counts['setup-refused'] else ''), flush=True)
    if capture is not None:
        write_reference(capture, oracle_pin(), captured, counts)
        print("oracle: gawk's outcomes for %d cases captured to %s" % (len(captured), a.capture_reference),
              flush=True)
    if a.field:
        return 0
    if counts['setup-refused']:
        refuse('%d cases could not be set up on this host' % counts['setup-refused'])
    return 1 if counts['differ'] or counts['stale-review'] else 0


if __name__ == '__main__':
    sys.exit(main())
