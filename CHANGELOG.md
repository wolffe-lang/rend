# Changelog

## Unreleased

- The scaffold: the pinned toolchain (wolf 0.2.48, lupin 0.1.64) and oracle
  (gawk 5.4.2), the byte harness, the frozen workloads, scent's regex engine
  carried with its identity check, and CI.
- The first row: `BEGIN` actions that print string constants.
- The whole language is read, and `--rend-parse` prints a program back with every
  operator in parentheses. 5,422 programs are compared with gawk's own reading.
