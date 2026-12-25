#!/usr/bin/env python3
"""tools/parse-oracle.py's verdicts, with sh scripts standing in for gawk and rend, so this runs
anywhere. Each way a row can go wrong is seen red. Own code."""
import importlib.util
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('parse_oracle', ROOT / 'tools/parse-oracle.py')
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)
# gawk: takes every program but `bad...`; running one prints it without its parentheses, and `file` makes a file.
# `race` meets a broken pipe the first time it is run, `broken` every time
GAWK = '''#!/bin/sh
if [ "$1" = -o/dev/null ]; then case "$2" in bad*) exit 1 ;; esac; exit 0; fi
case "$1" in
file*) echo x > made ;;
race*) if [ ! -e "$0.raced" ]; then : > "$0.raced"; echo 'fatal: print to "0" failed: Broken pipe' >&2; exit 2; fi ;;
broken*) echo 'fatal: print to "0" failed: Broken pipe' >&2; exit 2 ;;
esac
printf '%s' "$1" | tr -d '()\\n'
'''
# rend: refuses `bad...` and `strict...` (1) and `late...` (2); otherwise prints the program in parentheses once
REND = '''#!/bin/sh
case "$2" in
bad*|strict*) exit 1 ;;
late*) echo later >&2; exit 2 ;;
other*) echo '(another)' ;;
unstable*) echo "$2 x" ;;
crash*) kill -9 $$ ;;
\\(*) printf '%s' "$2" ;;
*) printf '(%s)\\n' "$2" ;;
esac
'''


class Verdicts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name)
        for name, text in (('gawk', GAWK), ('rend', REND)):
            (self.dir / name).write_text(text)
            (self.dir / name).chmod(0o755)

    def ask(self, program, **more):
        row = dict(name='r', program=program, **more)
        return tool.check(row, self.dir / 'rend', self.dir / 'gawk', self.dir / 'work')

    def test_the_same_reading_agrees(self):
        self.assertEqual(self.ask('a')[0], 'agree')
        self.assertEqual(self.ask('file')[0], 'differ', 'a file one of them leaves is compared')

    def test_a_pipe_that_breaks_once_is_run_again(self):
        self.assertEqual(self.ask('race')[0], 'agree')

    def test_a_pipe_that_breaks_every_time_still_differs(self):
        self.assertEqual(self.ask('broken')[0], 'differ')

    def test_a_refusal_by_both_is_counted_apart(self):
        self.assertEqual(self.ask('bad')[0], 'refused')

    def test_a_refusal_by_one_differs(self):
        verdict, why = self.ask('strict')
        self.assertEqual(verdict, 'differ')
        self.assertIn('gawk takes it, rend refuses it', why)

    def test_another_reading_differs(self):
        verdict, why = self.ask('other')
        self.assertEqual(verdict, 'differ')
        self.assertIn('read otherwise', why)

    def test_a_print_back_that_changes_when_read_again_differs(self):
        self.assertIn('prints otherwise', self.ask('unstable')[1])

    def test_a_crash_differs(self):
        self.assertEqual(self.ask('crash')[0], 'differ')

    def test_a_row_not_to_run_is_only_taken(self):
        self.assertEqual(self.ask('unstable', run=False)[0], 'differ', 'its print-back is still read again')
        self.assertEqual(self.ask('a', run=False)[0], 'taken')

    def test_a_later_row_holds_while_gawk_takes_it_and_rend_names_it(self):
        self.assertEqual(self.ask('late', later='x')[0], 'reviewed')
        for program in ('a', 'bad', 'strict'):
            self.assertEqual(self.ask(program, later='x')[0], 'stale-review', program)

    def test_a_decided_difference_holds_only_while_it_is_one(self):
        self.assertEqual(self.ask('strict', differs='x')[0], 'reviewed')
        for program in ('a', 'bad'):
            self.assertEqual(self.ask(program, differs='x')[0], 'stale-review', program)


class Rows(unittest.TestCase):
    def test_the_tables_hold_their_floor_and_no_verdict(self):
        rows = tool.load()
        by_hand = [r for r in rows if r['name'][:2] in ('t-', 'd-', 'g-')]
        self.assertGreaterEqual(len(by_hand), 1468)
        self.assertLessEqual({k for r in rows for k in r}, {'name', 'program', 'run', 'later', 'differs'})


if __name__ == '__main__':
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (Verdicts, Rows)])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(('PASS' if result.wasSuccessful() else 'FAIL') + ' parse-oracle')
    raise SystemExit(not result.wasSuccessful())
