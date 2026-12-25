#!/usr/bin/env python3
"""tools/workloads.py's own logic: the frozen table, and the verdict on hand-made readings.
Nothing is timed here. Own code."""
import copy
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('workloads', ROOT / 'tools/workloads.py')
workloads = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(workloads)
ROW = {'name': 'r', 'times': 2, 'slack_kib': 100, 'timed': True}


def reading(cpu, kib, answer=(3, 'aa', 0)):
    return {'cpu': cpu, 'peak_kib': kib, 'answer': answer}


class Table(unittest.TestCase):
    def test_the_table_is_the_frozen_one(self):
        self.assertEqual(workloads.frozen_digest(workloads.load()), workloads.FROZEN)

    def test_a_changed_program_or_input_is_another_table(self):
        table = workloads.load()
        for change in (lambda t: t['workloads'][1]['argv'].append('x'), lambda t: t['workloads'].pop(),
                       lambda t: t['inputs'].update(lines='0' * 64)):
            other = copy.deepcopy(table)
            change(other)
            self.assertNotEqual(workloads.frozen_digest(other), workloads.FROZEN)

    def test_reaching_a_milestone_keeps_the_table(self):
        table = workloads.load()
        table['reached'] = 9
        self.assertEqual(workloads.frozen_digest(table), workloads.FROZEN)

    def test_the_names_are_unique_and_every_input_is_made(self):
        table = workloads.load()
        names = [r['name'] for r in table['workloads']]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(set(table['inputs']), set(workloads.INPUTS))
        self.assertLessEqual({r['input'] for r in table['workloads']}, set(workloads.INPUTS))

    def test_some_workload_runs_at_the_milestone_reached(self):
        table = workloads.load()
        self.assertTrue([r for r in table['workloads'] if r['milestone'] <= table['reached']])


class Judge(unittest.TestCase):
    def test_a_row_within_its_bound_passes(self):
        self.assertEqual(workloads.judge(ROW, {'rend': reading(9, 300), 'gnu': reading(1, 100)}), [])

    def test_a_row_over_its_memory_bound_fails(self):
        said = workloads.judge(ROW, {'rend': reading(1, 301), 'gnu': reading(1, 100)})
        self.assertEqual(said, ['r: rend peaks at 301 KiB, over 300'])

    def test_a_different_answer_fails(self):
        said = workloads.judge(ROW, {'rend': reading(1, 1, (3, 'bb', 0)), 'gnu': reading(1, 100)})
        self.assertEqual(said, ['r: the programs give different output or status'])

    def test_a_failed_program_and_a_missing_peak_fail(self):
        bad = (0, 'aa', 2)
        self.assertIn('exit status 2', workloads.judge(ROW, {'rend': reading(1, 1, bad), 'gnu': reading(1, 1, bad)})[0])
        self.assertIn('no peak', workloads.judge(ROW, {'rend': reading(1, 0), 'gnu': reading(1, 1)})[0])

    def compare(self, rend, before, again=1.0):
        return workloads.judge(ROW, {'rend': reading(rend, 1), 'before': reading(before, 1), 'gnu': reading(1.0, 100),
                                     'gnu-again': reading(again, 100)})

    def test_a_slower_build_fails_and_an_equal_one_passes(self):
        self.assertEqual(self.compare(2.05, 2.0), [])
        self.assertIn('r: slower', self.compare(2.08, 2.0)[0])

    def test_an_untimed_row_is_never_judged_slower(self):
        self.assertEqual(workloads.judge(dict(ROW, timed=False), {
            'rend': reading(9, 1), 'before': reading(1, 1), 'gnu': reading(0, 100), 'gnu-again': reading(0, 100)}), [])

    def test_a_host_that_moved_voids_the_row(self):
        self.assertIn('r: VOID', self.compare(2.0, 2.0, again=1.05)[0])


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(
        __import__('__main__')))
    print(('PASS' if result.wasSuccessful() else 'FAIL') + ' workloads')
    raise SystemExit(not result.wasSuccessful())
