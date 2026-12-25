#!/usr/bin/env python3
"""tools/check-vendor seen red: it passes on this tree and refuses each way the carried engine
could drift from its record. Runs on a scratch copy; nothing is fetched. Own code."""
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Carry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        (self.root / 'tools').mkdir()
        shutil.copy2(ROOT / 'tools/check-vendor', self.root / 'tools')
        shutil.copy2(ROOT / 'vendor.toml', self.root)
        shutil.copytree(ROOT / 'src/re', self.root / 'src/re')
        self.re = self.root / 'src/re'

    def failed(self):
        p = subprocess.run(['python3', '-I', str(self.root / 'tools/check-vendor')], capture_output=True, text=True)
        rows = [line.split()[2] for line in p.stdout.splitlines() if line.startswith('FAIL ')]
        self.assertEqual(p.returncode, 1 if rows else 0, p.stdout + p.stderr)
        return rows

    def test_this_tree_passes(self):
        self.assertEqual(self.failed(), [])

    def test_one_changed_byte_is_refused_by_name(self):
        path = self.re / 'linear.lu'
        path.write_bytes(path.read_bytes() + b'\n')
        self.assertEqual(self.failed(), ['linear.lu'])

    def test_a_changed_notice_is_refused(self):
        path = self.re / 'dfa.lu'
        path.write_text(path.read_text().replace('Vendored', 'Taken', 1))
        self.assertEqual(self.failed(), ['dfa.lu'])

    def test_a_missing_copy_is_refused(self):
        (self.re / 'parse.lu').unlink()
        self.assertEqual(self.failed(), ['parse.lu'])

    def test_an_unrecorded_file_is_refused_and_rends_own_is_not(self):
        (self.re / 'extra.lu').write_text('')
        (self.re / 'awk_extra.lu').write_text('')
        self.assertEqual(self.failed(), ['extra.lu'])

    def test_an_excluded_file_is_refused(self):
        (self.re / 'driver.lu').write_text('')
        self.assertIn('driver.lu', self.failed())


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Carry))
    print(('PASS' if result.wasSuccessful() else 'FAIL') + ' check-vendor')
    raise SystemExit(not result.wasSuccessful())
