# Changelog

## 0.1.0 — 2026-12-28

The first experimental release of Rend, an awk for the C locale. Install `rend`
without replacing your system `awk`. Archives are available for GNU/Linux
x86-64 and macOS arm64. The static PAX build is separate.

Rend is checked against gawk 5.4.2 in its default mode on Linux x86-64. It is
not a complete POSIX or GNU awk replacement. This release does not include
`--posix`, `strftime`, `mktime` or `systime`, the change to how bit functions
convert NaN, or UTF-8 locale support. See [the known differences](docs/DIFFERENCES.md).

- The scaffold: the pinned toolchain (wolf 0.2.48, lupin 0.1.64) and oracle
  (gawk 5.4.2), the byte harness, the frozen workloads, scent's regex engine
  carried with its identity check, and CI.
- The first row: `BEGIN` actions that print string constants.
- The whole language is read, and `--rend-parse` prints a program back with every
  operator in parentheses. 5,422 programs are compared with gawk's own reading.
- Records and fields: `$0`, `$n` and `NF` read and changed, `FS` and `RS` as one
  character, a blank or empty, `OFS`, `ORS`, `NR`, `FNR`, and `-F`. Rules without a
  pattern and `END` run.
- Values: numbers, strings, and input that looks like a number; every operator but
  `~`, `!~` and `in`; `OFMT` and `CONVFMT`; octal and hexadecimal constants; numbers
  written with gawk's digits, checked on 20,000.
- Patterns: expressions and ranges choose records; regular expressions, constant or
  made while running, with `~`, `!~` and `match`; `FS` and `RS` as regular
  expressions. Shortest-match repeats came later, as noted below.
- Statements and functions: `if`, `while`, `do`, `for`, `break`, `continue`, `next`,
  `nextfile` and `exit`; `length`, `substr`, `index`, `match`, `sub`, `gsub`,
  `tolower`, `toupper` and the arithmetic functions. A loop frees what it makes as it
  goes, and a string that grows is added to in place.
- Functions of the program's own, with recursion, arrays by reference and scalars by
  value. Calls go as deep as memory lets them, a million and more.
- The command line: `-F`, `-v`, `-f` and `--`, files and assignments as operands, `ARGV`,
  `ARGC`, `ENVIRON` and `FILENAME`; and gawk's words for a program that is wrong, with the
  line and a caret under the place.
- An expression may nest as deep as gawk takes it, whatever it is made of, and a text
  that grows through a function call is added to in place.
- Repeats that match as little as they can, `a*?`, `a+?`, `a??` and `a{2,}?`.
- Putting something before a long text, `t = "x" t`, moves the text as one block.
- `gensub`, and `match` with an array: what each group of a match matched.
- `asort` and `asorti`, loops in the order `PROCINFO["sorted_in"]` names, `and`, `or`, `xor`,
  `compl`, `lshift`, `rshift` and `strtonum`.
- `IGNORECASE`, for patterns, comparisons, `index`, sorts, `FS` and `RS`.
- `RT`, `ERRNO`, `BEGINFILE` and `ENDFILE`.
- `switch`; and several errors in one program are told of in their order.
- A run that is stopped says why before its commands are closed, and a call of a function
  that is not there is told of as that when it is given an array.
- A wrong `&&`, `||` or `?` at the end of a line is told of by the line gawk names.
- Warnings, as gawk gives them, of a pattern on the left of `~`, as an argument of a
  function, and as the first argument of `match`.
- `--posix`, `-P` and `POSIXLY_CORRECT`: awk as gawk reads POSIX, without what gawk adds.
- `systime`, `strftime` and `mktime`, as gawk has them with glibc.
- `and`, `or` and the others on what is no number, as gawk on x86-64.
- `\u` for a character the C locale has not is a `?` with a warning, in strings and patterns.
  Warnings about what `-v` and `-F` say come before the program's.
- A register bytecode machine (`src/run/vm.lu`), specialized fast paths for common
  regular expressions and `FS` patterns, direct `$0` rebuild and `printf`/`%d`/`%f`
  formatting, zero-copy slice array lookups with dense integer keys, lazy `ENVIRON`,
  and chunk-level prefiltering for single-pattern rules; the node walker stays as the
  fallback and both engines agree across the oracle corpus.
