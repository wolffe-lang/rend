# Sources

Clean-room record for rend. rend is written from a standard, from a manual and
from what a pinned program does when it is run. No awk implementation's source
is read: not gawk's, not the one-true-awk's (also called BWK awk or nawk), not
mawk's, not BusyBox's, not goawk's or any other's, nor gnulib's, MinRX's or a C
library's regular expression code. If someone has read such source for the part
they are about to write, they say so and do not write it.

## Normative

POSIX.1-2024 (The Open Group Base Specifications, Issue 8). Read as web pages on
2026-12-25 (UTC); the digests name the exact bytes that were read. The pages
are The Open Group's and are not kept in this repository.

| Page | SHA-256 |
| --- | --- |
| [`awk`](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/awk.html) | `6df7d0776af4b28dbc3ec667a02a18e51ccd5066ea45a22166214e7e3832f898` |
| [XBD 9, Regular Expressions](https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap09.html) | `2f5f60e9fe2954fe09dc0991f5c03b7c1de771b0ae2104e4a8a5745187c64e24` |
| [XBD 5, File Format Notation](https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap05.html) | `1c95630ee5668d0cfe2349369043ec1960112ef9c53bf0c085a8119705289707` |
| [XCU 1, Introduction](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap01.html) | `9c010fcd7ff607111752fa6539357ba07b3799b80f47fc1cca5f91eb0b84b5b5` |

XBD 5 defines the conversions `printf` takes; XCU 1.1.2 the arithmetic that awk
borrows from ISO C.

## The reference program

gawk 5.4.2, in its default mode, built from GNU's release tarball by `configure`
and `make` only (`rend-oracle.toml`, `tools/fetch-oracle.py`). The tarball is
accepted on its digest and on its signature at the signer's fingerprint. The
tree is unpacked, built and deleted by tools; no one opens a file of it, and the
logs are deleted unread. Only these texts are taken from it:

- the manual, `doc/gawk.info`, sha256
  `d0c0234bd460de04e6fd7f2087c7b67b0e4f85ff148c288645a531873eb0c2ed`;
- `NEWS`, sha256
  `89856d04fd104ad2bc67fe10d3353a3b46a3119123a12a8f3ded4108f54ea923`;
- `--help` and `--version`, printed by the program itself.

The manual prints awk programs, and shows some of gawk's own library functions
written in awk. Those are examples of the language; none is copied here.

Everything else about gawk is measured: a case is run through the pinned build
and through rend, and the outputs are compared. The build's tests are not read
or run. Where the manual and the program disagree, the program is what rend
matches, and the case that shows it is kept.

Why this program, this mode and this version is in `CONTRACT.md`.

## What a second implementation is used for

The one-true-awk that macOS ships is sometimes run beside gawk to see whether a
behaviour is common or gawk's alone. It decides nothing, and no case depends on
it.

## Code carried from other projects

- `src/re/` holds the regular expression engine of
  [scent](https://github.com/wolffe-lang/scent), this organisation's own `grep`,
  byte for byte at the commit in `vendor.toml`. `tools/check-vendor` proves it.
  Its own clean-room record is in scent's `docs/RE.md`. Files named `awk_*.lu`
  there are rend's.
- The build, fetch, harness, planner and workflow files come from
  [molt](https://github.com/wolffe-lang/molt), this organisation's own `sed`, at
  `4f5b0daa`, under the same licence, and name it where they were adapted. No
  code of molt's that runs sed scripts is copied.
