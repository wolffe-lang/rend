# rend

`awk` in [wolf](https://github.com/wolffe-lang/wolf-lang), to be compared byte
for byte with gawk 5.4.2.

## Status

**Experimental.** rend is an awk for the C locale, not a complete POSIX or GNU
awk replacement. It reads the language and runs many common programs:
`BEGIN`, `END`, patterns and ranges; tests and loops, `next` and `exit`; regular
expressions, with `~` and `!~`; the functions on texts and numbers, and `split`;
arrays, with `in` and `delete`; `print`, `printf` and `sprintf`; files and commands,
written and read, with `getline`, `close`, `fflush` and `system`; functions of the
program's own; records and fields, read, changed and put together again, with `FS`,
`RS`, `OFS`, `ORS`, `NF`, `NR` and `FNR`; variables, concatenation, arithmetic, comparison, `!`, `&&`,
`||` and `?:`, with numbers written by `OFMT` and `CONVFMT`.

```sh
rend -F: '{ n[$7]++ } END { for (shell in n) print n[shell], shell }' < /etc/passwd
```

The options are POSIX's: `-F`, `-v` and `-f`, more than once each. Operands are files, or
`name=value` to set a variable when its turn comes. `--posix`, or `-P`, leaves out what gawk
adds to POSIX, as gawk does. A repeat with `?` after it, `a*?` and the like, matches as little as it can. Of
gawk's own functions there are `gensub`, `match` with an array for the groups, `asort` and
`asorti`, `strtonum`, `strftime`, `mktime`, `systime`, and those on bits.
`PROCINFO["sorted_in"]` orders loops, `IGNORECASE` makes case not matter, `RT` is what ended
a record, and `BEGINFILE` and `ENDFILE` run before and after each file. `switch` is there too.

It takes and refuses the same programs as gawk on every case it is checked
against, and shows how it reads one, every operator in parentheses:

```sh
$ rend --rend-parse '{ print a b -1 > "f" }'
{ print (a (b - 1)) > "f"; }
```

A program that is wrong is told of in gawk's words, with a caret under the place:

```sh
$ awk '{ print $1 ) }'
awk: cmd. line:1: { print $1 ) }
awk: cmd. line:1:            ^ syntax error
```

Unsupported gawk options are refused by name. This release does not include
`--posix`, `strftime`, `mktime` or `systime`, or UTF-8 locale support.
[CONTRACT.md](CONTRACT.md) lists the remaining work.

## Install

From the [releases page](https://github.com/wolffe-lang/rend/releases), download
and verify the archive and SHA-256 file for GNU/Linux x86-64 or macOS arm64.
Extract the archive and put the `rend` executable in a directory you control on
`PATH`, such as `~/.local/bin`. The GNU/Linux archive uses the system glibc.
Neither archive installs an `awk` alias or replaces your system `awk`. The
static x86-64 build for PAX is built and checked separately.

## How it is checked

The oracle is gawk 5.4.2 in its default mode, built from GNU's release tarball by
`configure` and `make` only, in a pinned Ubuntu 24.04 image whose packages come
from one dated snapshot (`ci/oracle.Containerfile`). The tarball is accepted on
its sha256, and on its signature at the signer's fingerprint
(`rend-oracle.toml`). `tools/oracle` runs every case in `tests/cases/` through
both programs, as `awk`, with `LC_ALL=C`, and compares standard output, standard
error, the exit status and, where a case asks, the files left behind. No answer
is stored. A difference is either fixed or published by name in
`tests/divergences.json` with its exact bytes. All of them, and those
decided for later, are explained in
[docs/DIFFERENCES.md](docs/DIFFERENCES.md).

`tools/parse-oracle.py` asks the same gawk about the 5,422 programs in
`tests/parse/`: whether it takes each one, and whether a program and rend's fully
parenthesised copy of it do the same thing.

Nineteen workloads are frozen in `tests/workloads.json`, with bounds on memory
beside gawk's. All of them run.

## Clean room

rend is written from POSIX.1-2024's `awk`, gawk's manual, `NEWS` and `--help`,
and black-box runs of the pinned build. No awk implementation's source is read.
[docs/SOURCES.md](docs/SOURCES.md) is the record.

The regular expression engine in `src/re/` is
[scent](https://github.com/wolffe-lang/scent)'s, this organisation's own `grep`,
carried byte for byte and checked by `tools/check-vendor`. Rend uses it for
regular-expression matching.

## Build and test

```sh
tools/fetch-toolchain                 # the pinned wolf and lupin, by digest
tools/build --all                     # target/native/rend, target/release/rend
tools/check-test                      # unit tests: checked, native and lupin
tools/in-container tools/gate         # everything, against the pinned gawk
```

The gate needs podman or docker (`REND_ENGINE=docker`) on Linux x86-64. On any
machine with a gawk, `tools/oracle --field` compares against that one and gates
nothing.

The pin is wolf **0.2.48**, lupin **0.1.64** and the wolf-std that wolf bundles
(`wolf-toolchain.toml`).

| Platform | What is checked |
| --- | --- |
| Linux x86-64 | everything |
| macOS arm64 | both builds and the unit tests |
| PAX | the static Linux build, replayed with no network and no locale data |

## Licence

GPL-3.0-or-later, with the wolf Training Data Permission
(`LICENSE-TRAINING-DATA`).
