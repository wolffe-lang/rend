#!/usr/bin/env python3
"""Every workflow file is one GitHub can take: it parses, its jobs and steps have the shape a
workflow needs, and every script it runs is in this tree. Needs only the standard library, since
neither the runner nor the oracle image promises a YAML module: the parser below reads the part of
YAML these files use and refuses the rest by line, so an unusual file fails here instead of
passing unread. Each check is seen red on a planted break first. Own code."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github' / 'workflows'
KEY = re.compile(r'([A-Za-z_][\w-]*):(?: +(.*))?$')
EVENTS = {'pull_request', 'push', 'schedule', 'workflow_dispatch', 'workflow_call', 'release'}
TOP = {'name', 'run-name', 'on', 'permissions', 'env', 'defaults', 'concurrency', 'jobs'}


class Refused(Exception):
    """The line that cannot be read, and why."""


def scalar(text, at):
    text = text.strip()
    if text[:1] in ('"', "'"):
        m = re.fullmatch(r"'((?:[^']|'')*)'" if text[0] == "'" else r'"([^"\\]*)"', re.sub(r' +#.*$', '', text)
                         if re.fullmatch(r"('(?:[^']|'')*'|\"[^\"\\]*\") +#.*", text) else text)
        if not m:
            raise Refused('line %d: a quoted value that does not end' % at)
        return m[1].replace("''", "'") if text[0] == "'" else m[1]
    text = re.sub(r' +#.*$', '', text)
    if text.startswith('['):
        if not text.endswith(']'):
            raise Refused('line %d: a list that does not end' % at)
        return [scalar(x, at) for x in text[1:-1].split(',') if x.strip()]
    if text[:1] in tuple('{}&*!%@`|>]'):
        raise Refused('line %d: YAML this check does not read: %s' % (at, text))
    if ': ' in text or text.endswith(':'):
        raise Refused('line %d: an unquoted value holding a colon: %s' % (at, text))
    return text


class Reader:
    """Block mappings, block lists, literal blocks, flow lists of scalars, and scalars as text."""

    def __init__(self, text):
        self.raw = text.split('\n')
        self.rows = []
        for at, line in enumerate(self.raw, 1):
            if '\t' in line or '\r' in line or not line.isascii():
                raise Refused('line %d: a tab, a carriage return or a byte past ASCII' % at)
            if line.strip() and not line.lstrip().startswith('#'):
                self.rows.append((at, len(line) - len(line.lstrip()), line.strip()))
        self.i = 0

    def read(self):
        value = self.block(0)
        if self.i < len(self.rows):
            raise Refused('line %d: indented under nothing' % self.rows[self.i][0])
        return value

    def literal(self, indent, at):
        """A `|` block: every line deeper than its key, comments and blank lines included."""
        lines, last = [], at
        for line in self.raw[at:]:
            if line.strip() and len(line) - len(line.lstrip()) <= indent:
                break
            last += 1
            lines.append(line)
        while self.i < len(self.rows) and self.rows[self.i][0] <= last:
            self.i += 1
        body = [x for x in lines if x.strip()]
        if not body:
            raise Refused('line %d: an empty block' % at)
        deep = len(body[0]) - len(body[0].lstrip())
        if any(len(x) - len(x.lstrip()) < deep for x in body):
            raise Refused('line %d: a block whose lines step back' % at)
        return '\n'.join(x[deep:] for x in lines).rstrip('\n') + '\n'

    def value(self, text, indent, at):
        if text == '|':
            return self.literal(indent, at)
        if text:
            return scalar(text, at)
        if self.i < len(self.rows) and (self.rows[self.i][1] > indent or (
                self.rows[self.i][1] == indent and self.rows[self.i][2].startswith('- '))):
            return self.block(self.rows[self.i][1])
        return None

    def block(self, indent):
        return self.items(indent) if self.rows[self.i][2].startswith('- ') else self.mapping(indent)

    def items(self, indent):
        out = []
        while self.i < len(self.rows) and self.rows[self.i][1] == indent and self.rows[self.i][2].startswith('- '):
            at, _, text = self.rows[self.i]
            inner = text[2:].lstrip()
            deep = indent + len(text) - len(inner)
            if KEY.match(inner):
                self.rows[self.i] = (at, deep, inner)
                out.append(self.mapping(deep))
            else:
                self.i += 1
                out.append(scalar(inner, at))
        self.end(indent)
        return out

    def mapping(self, indent):
        out = {}
        while self.i < len(self.rows) and self.rows[self.i][1] == indent and not self.rows[self.i][2].startswith('- '):
            at, _, text = self.rows[self.i]
            m = KEY.match(text)
            if not m:
                raise Refused('line %d: not a key: %s' % (at, text))
            if m[1] in out:
                raise Refused('line %d: the key %s twice' % (at, m[1]))
            self.i += 1
            out[m[1]] = self.value(m[2] or '', indent, at)
        self.end(indent)
        return out

    def end(self, indent):
        if self.i < len(self.rows) and self.rows[self.i][1] > indent:
            raise Refused('line %d: deeper than what it follows' % self.rows[self.i][0])


def texts(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from texts(v)
    elif isinstance(value, list):
        for v in value:
            yield from texts(v)
    elif value is not None:
        yield value


def faults(text, exists=lambda path: (ROOT / path).is_file()):
    """What is wrong with one workflow file, as sentences; none for a file GitHub can take."""
    try:
        flow = Reader(text).read()
    except Refused as e:
        return [str(e)]
    out = ['the top-level key %s is none of a workflow\'s' % k for k in flow if k not in TOP]
    for key in ('name', 'on', 'jobs'):
        if not flow.get(key):
            out.append('no %s' % key)
    if out:
        return out
    on = flow['on']
    events = [on] if isinstance(on, str) else list(on)
    out += ['no event is called %s' % e for e in events if e not in EVENTS]
    for name, job in flow['jobs'].items():
        if not isinstance(job, dict):
            out.append('the job %s is empty' % name)
            continue
        needs = job.get('needs') or []
        for n in [needs] if isinstance(needs, str) else needs:
            if n not in flow['jobs']:
                out.append('%s needs %s, which is no job here' % (name, n))
        if 'uses' in job:
            continue
        if not job.get('runs-on'):
            out.append('%s names no runner' % name)
        steps = job.get('steps')
        if not isinstance(steps, list) or not steps:
            out.append('%s has no steps' % name)
            continue
        for k, step in enumerate(steps, 1):
            if not isinstance(step, dict) or ('run' in step) == ('uses' in step):
                out.append('%s, step %d: exactly one of run and uses' % (name, k))
                continue
            for path in re.findall(r'(?<![\w./-])((?:ci|tools)/[\w.-]+)', step.get('run') or ''):
                if not exists(path):
                    out.append('%s, step %d runs %s, which is not in the tree' % (name, k, path))
    for t in texts(flow):
        if t.count('${{') != t.count('}}'):
            out.append('an expression that does not end: %s' % t.strip()[:60])
    return out


GOOD = '''# a comment
name: x
on:
  push:
    branches: [trunk, main]
jobs:
  one:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - name: two
        # why
        run: |
          echo "${{ github.sha }}"
            # kept: part of the script
          tools/there
  two:
    needs:
      - one
    runs-on: ubuntu-24.04
    steps:
      - run: echo done
'''


class Plants(unittest.TestCase):
    """Each break is one edit to a good file, and is refused for its own reason."""

    def said(self, old, new):
        self.assertEqual(GOOD.count(old), 1, old)
        return faults(GOOD.replace(old, new), exists=lambda p: p == 'tools/there')

    def test_the_good_file_has_no_fault(self):
        self.assertEqual(faults(GOOD, exists=lambda p: p == 'tools/there'), [])

    def test_text_that_does_not_parse(self):
        for old, new, why in (('name: two', '\tname: two', 'a tab'), ('[trunk, main]', '[trunk, main', 'does not end'),
                              ('- name: two', '- name: "two', 'does not end'), ('name: x', 'name: x: y', 'a colon'),
                              ('  two:\n', '  one:\n', 'the key one twice'), ('        run: |', '       run: |', 'line 13'),
                              ('  one:\n', '  one\n', 'not a key'), ('name: x', 'name: \u2014', 'past ASCII')):
            said = self.said(old, new)
            self.assertEqual(len(said), 1, (new, said))
            self.assertIn(why, said[0])

    def test_a_shape_github_refuses(self):
        for old, new, why in (('jobs:', 'job:', 'the top-level key job'), ('  push:', '  pushed:', 'no event is called pushed'),
                              ('      - one', '      - three', 'three, which is no job here'),
                              ('- run: echo done', '- name: nothing', 'exactly one of run and uses'),
                              ('github.sha }}', 'github.sha }', 'does not end'),
                              ('tools/there', 'tools/gone', 'tools/gone, which is not in the tree')):
            self.assertIn(why, ' '.join(self.said(old, new)))


class Tree(unittest.TestCase):
    def test_every_workflow_file_is_taken(self):
        paths = sorted(p for p in WORKFLOWS.iterdir() if p.is_file())
        self.assertIn('ci.yml', [p.name for p in paths])
        for path in paths:
            self.assertIn(path.suffix, ('.yml', '.yaml'), path.name)
            self.assertEqual(faults(path.read_text(encoding='utf-8')), [], path.name)
            print('PASS workflow-parses %s' % path.name, flush=True)


if __name__ == '__main__':
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (Plants, Tree)])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(('PASS' if result.wasSuccessful() else 'FAIL') + ' workflows')
    raise SystemExit(not result.wasSuccessful())
