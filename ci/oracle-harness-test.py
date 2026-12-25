#!/usr/bin/env python3
"""The oracle CLI starts, and its byte harness sends and records the right bytes.
The byte tests call tools/oracle.py's run() with /bin/sh standing in for both
programs, so nothing here needs gawk or rend. Own code."""
import contextlib
import errno
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
ORACLE = ROOT / 'tools/oracle.py'
SH = pathlib.Path('/bin/sh')
ARGV0 = ['-c', 'printf "%s\\n" "$0"']
BYTE_NAMES = ((r'"\udc80"', b'\x80'), (r'"\udcff"', b'\xff'))


def help_pythons():
    # Always check the runner, plus versioned Pythons on PATH new enough for tomllib.
    paths = [pathlib.Path(sys.executable)]
    for directory in os.get_exec_path():
        for path in sorted(pathlib.Path(directory).glob('python3.*')):
            minor = path.suffix[1:]
            if minor.isdecimal() and int(minor) >= 11 and path.is_file() and os.access(path, os.X_OK):
                paths.append(path.absolute())
    seen = set()
    for path in paths:
        real = path.resolve()
        if real not in seen:
            seen.add(real)
            yield path


class Startup(unittest.TestCase):
    def test_help_on_available_pythons(self):
        for python in help_pythons():
            with self.subTest(python=str(python)):
                result = subprocess.run([str(python), '-I', str(ORACLE), '--help'], cwd=ROOT,
                                        capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr.decode(errors='backslashreplace'))
                self.assertEqual(result.stderr, b'')
                self.assertIn(b'--replay-reference', result.stdout)
                print(f'PASS oracle-help {python}', flush=True)


def load_oracle():
    spec = importlib.util.spec_from_file_location('oracle', ORACLE)
    oracle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(oracle)
    return oracle


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.count = 0

    def run_case(self, case):
        self.count += 1
        return oracle.run(SH, case, pathlib.Path(self.tmp.name) / str(self.count))

    def entries(self, outcome):
        return {entry[0]: entry for entry in outcome[3]}

    def test_argv0_is_awk_by_default(self):
        self.assertEqual(bytes.fromhex(self.run_case({'argv': ARGV0})[0]), b'awk\n')

    def test_argv0_is_the_cases_when_it_names_one(self):
        for name in ('rend', '/bin/awk'):
            out = self.run_case({'argv0': name, 'argv': ARGV0})
            self.assertEqual(bytes.fromhex(out[0]), name.encode() + b'\n')

    def test_a_free_order_case_compares_sorted_lines_and_only_those(self):
        shuffled = {'argv': ['-c', 'printf "b\\na\\n"; echo z >&2; exit 3']}
        self.assertEqual(self.run_case(shuffled)[0], b'b\na\n'.hex())
        self.assertEqual(self.run_case(dict(shuffled, order='free'))[:3], [b'a\nb\n'.hex(), 'z\n', 3])

    def test_a_hard_link_shares_its_targets_inode(self):
        out = self.run_case({'argv': ['-c', ':'], 'tree': True,
                             'files': {'f': {'text': 'a\n'}, 'h': {'kind': 'hardlink', 'target': 'f'}}})
        f, h = self.entries(out)['f'], self.entries(out)['h']
        self.assertEqual(f[2:], h[2:], 'the same bytes, link count and inode')
        self.assertEqual(f[4], 2, 'two links')

    def test_the_tree_tells_a_kept_inode_from_a_new_one(self):
        files = {'f': {'text': 'a\n'}, 'h': {'kind': 'hardlink', 'target': 'f'}}
        kept = self.entries(self.run_case({'argv': ['-c', ':'], 'tree': True, 'files': files}))
        self.assertEqual(kept['f'][5], 'was f,h')
        renamed = self.entries(self.run_case({'argv': ['-c', 'cp f t && mv t f'], 'tree': True, 'files': files}))
        self.assertEqual(renamed['f'][5], 'new', 'a rename over the name is a new inode')
        self.assertEqual(renamed['f'][4], 1)
        self.assertEqual(renamed['h'][5], 'was f,h', 'the other name keeps the old inode')
        moved = self.entries(self.run_case({'argv': ['-c', 'mv f g'], 'tree': True, 'files': {'f': {'text': 'a\n'}}}))
        self.assertEqual(moved['g'][5], 'was f')

    def test_a_file_size_limit_cuts_writes_without_a_signal(self):
        # through cat: a shell's own printf may flush what it could not write to its stdout instead
        out = self.run_case({'fsize': 10, 'tree': True,
                             'argv': ['-c', 'printf 0123456789abcdef | cat > f; echo "rc=$?"']})
        self.assertEqual(out[2], 0, 'SIGXFSZ is ignored, so the write fails and the shell goes on')
        self.assertEqual(bytes.fromhex(out[0]), b'rc=1\n')
        self.assertEqual(self.entries(out)['f'][3], b'0123456789'.hex())

    def test_stdin_rest_is_what_the_program_left_unread(self):
        # sh's read takes one line from a pipe and no more
        out = self.run_case({'argv': ['-c', 'IFS= read -r x; printf "%s" "$x"'], 'stdin': {'text': 'a\nb\nc\n'},
                             'stdin_rest': True})
        self.assertEqual(bytes.fromhex(out[0]), b'a')
        self.assertEqual(len(out), 5, 'a fifth field: the unread bytes')
        self.assertEqual(bytes.fromhex(out[4]), b'b\nc\n')

    def test_stdin_rest_is_empty_when_the_program_reads_it_all(self):
        out = self.run_case({'argv': ['-c', 'cat >/dev/null'], 'stdin': {'text': 'a\nb\n'}, 'stdin_rest': True})
        self.assertEqual(out[4], '')

    def test_a_case_without_stdin_rest_keeps_four_fields(self):
        self.assertEqual(len(self.run_case({'argv': ['-c', 'cat'], 'stdin': {'text': 'a\n'}})), 4)

    def test_stdin_rest_refuses_more_than_a_pipe_holds(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            self.run_case({'argv': ['-c', ':'], 'stdin': {'text': 'a' * 16385}, 'stdin_rest': True})

    def test_a_case_whose_files_cannot_be_made_is_refused_not_run(self):
        # macOS refuses a file name that is not UTF-8; a file under a regular file fails on every host
        marker = pathlib.Path(self.tmp.name) / 'ran'
        with self.assertRaises(oracle.SetupRefused) as refused:
            self.run_case({'argv': ['-c', 'touch "%s"' % marker],
                           'files': {'f': {'text': 'a\n'}, 'f/g': {'text': 'b\n'}}})
        self.assertIn('f/g', str(refused.exception))
        self.assertFalse(marker.exists(), 'the program never runs')

    def test_a_non_utf8_name_reaches_the_program_as_its_bytes(self):
        for escape, byte in BYTE_NAMES:
            with self.subTest(escape=escape):
                out = self.run_case({'argv': ['-c', 'printf "%s" "$1"', 'x', json.loads(escape)]})
                self.assertEqual(out, [byte.hex(), '', 0, None])

    def test_a_non_utf8_file_name_is_kept_or_setup_is_refused(self):
        tmp = pathlib.Path(self.tmp.name)
        for escape, byte in BYTE_NAMES:
            with self.subTest(escape=escape):
                name = json.loads(escape)
                marker = 'ran-' + byte.hex()
                case = {'argv': ['-c', 'touch "$HOME/$2" && cat "./$1"', 'x', name, marker],
                        'files': {name: {'text': 'chosen\n'}, '?': {'text': 'decoy\n'}}, 'tree': True}
                # Probe the same filesystem with raw bytes, independently of the harness.
                try:
                    with open(os.fsencode(tmp) + b'/probe-' + byte, 'xb'):
                        pass
                except OSError as error:
                    if error.errno not in (errno.EILSEQ, errno.EINVAL):
                        raise
                    with self.assertRaises(oracle.SetupRefused) as refused:
                        self.run_case(case)
                    self.assertEqual(str(refused.exception), byte.decode('latin-1') + ': ' + error.strerror)
                    self.assertFalse((tmp / marker).exists(), 'the program never runs')
                else:
                    out = self.run_case(case)
                    self.assertEqual(out[:3], [b'chosen\n'.hex(), '', 0])
                    self.assertEqual(self.entries(out), {
                        name: [name, '0o644', 'file', b'chosen\n'.hex(), 1, 'was ' + name],
                        '?': ['?', '0o644', 'file', b'decoy\n'.hex(), 1, 'was ?'],
                    })

    def test_a_repeat_gives_the_text_that_many_times(self):
        out = self.run_case({'argv': ['-c', 'wc -c < f; head -c 6 f'], 'files': {'f': {'text': 'ab', 'repeat': 5000}},
                             'stdin': {'text': 'x', 'repeat': 3}})
        self.assertEqual(bytes.fromhex(out[0]).split(), [b'10000', b'ababab'])


class Cases(unittest.TestCase):
    def pick(self, field, directory):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                return oracle.cases_dir(field, directory), out.getvalue()
            except SystemExit as e:
                return e.code, out.getvalue()

    def test_the_gate_reads_tests_cases(self):
        self.assertEqual(self.pick(False, None)[0], ROOT / 'tests' / 'cases')

    def test_a_field_run_may_read_another_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.pick(True, tmp)[0], pathlib.Path(tmp))

    def test_the_gate_refuses_another_directory(self):
        code, out = self.pick(False, 'tests/corpus')
        self.assertEqual(code, 2)
        self.assertIn('oracle: REFUSED: --cases goes with --field: the gate reads tests/cases only', out)

    def test_a_missing_directory_is_refused(self):
        code, out = self.pick(True, 'tests/nowhere')
        self.assertEqual(code, 2)
        self.assertIn('oracle: REFUSED: no case directory tests/nowhere', out)


class Verdict(unittest.TestCase):
    GNU = ['', '', -11, None]
    REND = ['0a', '', 0, None]

    def test_an_exact_review_is_reviewed(self):
        review = dict(rule='r', case_sha256='c', gnu=self.GNU, rend=self.REND)
        self.assertEqual(oracle.verdict(review, 'c', self.GNU, self.REND), 'reviewed')

    def test_a_null_gnu_side_compares_rend_alone(self):
        review = dict(rule='r', case_sha256='c', gnu=None, rend=self.REND)
        self.assertEqual(oracle.verdict(review, 'c', ['ff', 'x', 0, None], self.REND), 'reviewed')

    def test_a_null_gnu_side_still_holds_rend_exactly(self):
        review = dict(rule='r', case_sha256='c', gnu=None, rend=self.REND)
        self.assertEqual(oracle.verdict(review, 'c', self.GNU, ['0b', '', 0, None]), 'stale-review')

    def test_a_missing_gnu_side_is_stale(self):
        review = dict(rule='r', case_sha256='c', rend=self.REND)
        self.assertEqual(oracle.verdict(review, 'c', self.GNU, self.REND), 'stale-review')

    def test_no_review_and_a_difference_differs(self):
        self.assertEqual(oracle.verdict(None, 'c', self.GNU, self.REND), 'differ')


class Reviews(unittest.TestCase):
    def check(self, reviews):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                return oracle.check_reviews(reviews), out.getvalue()
            except SystemExit as e:
                return e.code, out.getvalue()

    def test_a_null_gnu_side_is_allowed_under_gnu_crashes(self):
        code, _ = self.check({'c': dict(rule='gnu-crashes', case_sha256='s', gnu=None, rend=['', '', 0, None])})
        self.assertIsNone(code)

    def test_a_null_gnu_side_is_refused_under_any_other_rule(self):
        code, out = self.check({'c': dict(rule='usage-body', case_sha256='s', gnu=None, rend=['', '', 0, None])})
        self.assertEqual(code, 2)
        self.assertIn("oracle: REFUSED: the review of c leaves GNU's side uncompared under usage-body; only gnu-crashes may", out)

    def test_exact_reviews_pass_under_any_rule(self):
        code, _ = self.check({'c': dict(rule='usage-body', case_sha256='s', gnu=['', '', 1, None], rend=['', '', 0, None])})
        self.assertIsNone(code)


class Load(unittest.TestCase):
    def test_the_oracle_docstring_encodes_as_utf8(self):
        # Older interpreters can load an ill-formed docstring; the gate still catches it.
        try:
            oracle.__doc__.encode('utf-8')
        except UnicodeEncodeError as error:
            self.fail(str(error))

    def load(self, *directories):
        with contextlib.ExitStack() as stack:
            paths = []
            for files in directories:
                tmp = pathlib.Path(stack.enter_context(tempfile.TemporaryDirectory()))
                for name, lines in files.items():
                    (tmp / name).write_text(''.join(json.dumps(c) + '\n' for c in lines))
                paths.append(tmp)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                try:
                    return oracle.load_cases(*paths), out.getvalue()
                except SystemExit as e:
                    return e.code, out.getvalue()

    def test_cases_load_in_file_order(self):
        cases, _ = self.load({'b.jsonl': [{'name': 'b-1', 'argv': []}], 'a.jsonl': [{'name': 'a-1', 'argv': []}]})
        self.assertEqual([c['name'] for c in cases], ['a-1', 'b-1'])

    def test_a_name_twice_is_refused(self):
        code, out = self.load({'a.jsonl': [{'name': 'a-1', 'argv': []}], 'b.jsonl': [{'name': 'a-1', 'argv': []}]})
        self.assertEqual(code, 2)
        self.assertIn('oracle: REFUSED: two cases share the name a-1', out)

    def test_a_name_in_both_directories_is_refused(self):
        code, out = self.load({'a.jsonl': [{'name': 'owner-a', 'argv': []}]}, {'b.jsonl': [{'name': 'owner-a', 'argv': []}]})
        self.assertEqual(code, 2)
        self.assertIn('oracle: REFUSED: two cases share the name owner-a', out)

    def test_names_that_differ_only_in_case_are_refused(self):
        # each case's scratch directory and diff file is named by the case; macOS folds case
        code, out = self.load({'a.jsonl': [{'name': 'word-b', 'argv': []}, {'name': 'word-B', 'argv': []}]})
        self.assertEqual(code, 2)
        self.assertIn('oracle: REFUSED: two cases share the name word-b, ignoring case', out)


class Evidence(unittest.TestCase):
    """CI's Linux job uploads the harness's summary and diffs, not the scratch tree each
    case leaves under target/oracle/work: a case may leave a file no one can read there
    (inplace-unreadable's, mode 0), and one unreadable file fails the whole upload."""
    def upload_paths(self):
        text = (ROOT / '.github/workflows/ci.yml').read_text()
        linux = text.split('\n  linux:\n', 1)[1].split('\n  macos:\n', 1)[0]
        block = linux[linux.index('uses: actions/upload-artifact@v4'):].split('path: |\n', 1)[1]
        paths = []
        for line in block.splitlines():
            if not line.startswith(' ' * 12):
                break
            paths.append(line.strip())
        return paths

    def test_the_upload_names_the_summary_and_the_diffs(self):
        paths = self.upload_paths()
        self.assertIn('target/oracle/summary.json', paths)
        self.assertIn('target/oracle/diffs', paths)

    def test_the_upload_leaves_out_the_cases_scratch_trees(self):
        work = 'target/oracle/work'
        for path in self.upload_paths():
            path = path.rstrip('/')
            self.assertFalse(path == work or work.startswith(path + '/') or path.startswith(work + '/'),
                             'the upload takes in %s through %s' % (work, path))


if __name__ == '__main__':
    runner = unittest.TextTestRunner(verbosity=2)
    # A broken docstring can break import too. Report the CLI row before importing it.
    if not runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(Startup)).wasSuccessful():
        print('FAIL oracle-harness')
        raise SystemExit(1)
    oracle = load_oracle()
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(Run),
                                unittest.defaultTestLoader.loadTestsFromTestCase(Load),
                                unittest.defaultTestLoader.loadTestsFromTestCase(Cases),
                                unittest.defaultTestLoader.loadTestsFromTestCase(Verdict),
                                unittest.defaultTestLoader.loadTestsFromTestCase(Reviews),
                                unittest.defaultTestLoader.loadTestsFromTestCase(Evidence)])
    result = runner.run(suite)
    print(('PASS' if result.wasSuccessful() else 'FAIL') + ' oracle-harness')
    raise SystemExit(not result.wasSuccessful())
