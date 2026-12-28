# Where rend differs from gawk

rend is held to gawk 5.4.2 in its default mode, byte for byte. This page names
every difference that is meant. Any other difference is a bug.

Most were decided before the code they concern was written, and only `array-order`,
`random-sequence`, `lost-field`, `nan-sign`, `infinite-text`, `record-end`, `last-digit`,
`shortest-match` and `own-text` can be seen yet. When a difference becomes real, its exact cases, with both programs' bytes, go
in `tests/divergences.json` under the name used here. A case that only needs its
output lines compared in any order says so in the case itself.

## `array-order`

`for (k in a)` visits string keys in the order they were first added, then
non-negative integer keys in ascending order.

gawk 5.4.2 gives the keys 1 to n in ascending order too when they were added in order,
as `split` adds them, and rend is held to that. Added out of order, gawk still gives a
thousand so, and not five thousand. For sparse integer keys and for string keys gawk uses an order of
its own, which its manual says not to rely on. In all of these the two differ. POSIX
leaves the order unspecified. A script that needs an order should sort.

## `random-sequence`

`rand()` gives a different sequence of numbers from gawk's, for the same seed.
gawk's sequence is not documented, and rend's authors do not read its source.
What POSIX promises holds: every value is at least 0 and less than 1, and the
same seed gives the same sequence. `srand()` returns the previous seed, as in
gawk.

## `lost-field`

After a number, or an unset variable, is assigned to `$0`, gawk 5.4.2 can lose the
next change to a field. In `{ $0 = 5; $3 = "x"; print $3 }` it prints an empty
line. rend keeps the change, as POSIX requires, and prints `x`, as macOS's awk
does. gawk keeps it too when `$0` is assigned a string, or when the whole record
is read before any field. The cases are in `tests/divergences.json`.

## `nan-sign`

rend writes every value that is not a number as `+nan`. gawk writes `+nan` or
`-nan`, by the sign bit of the value. For the result of an operation, such as
infinity less infinity, that bit is the processor's choice, so gawk itself prints
different signs on different machines. Such a value compares as gawk's does.

This is a present limit of the language, not a choice: wolf's library reads a
double's bits by arithmetic, which cannot see the sign of a not-a-number
([wolf-std#103](https://github.com/wolffe-lang/wolf-std/issues/103)). When it can,
rend will print the sign and this entry will go.

## `infinite-text`

When a number is infinite, gawk 5.4.2 takes its text to be empty in two places:
when it is compared with a string, and when it is a field of a record put
together again. So `x = 1e400; print (x == "+inf")` prints 0, though
`print (x "" == "+inf")` prints 1, and `{ $1 = 1e400; print }` loses the field and
writes four NUL bytes at the end. The same happens to a value that is not a
number. rend uses the text that `print` shows, `+inf`, everywhere. The cases in
`tests/divergences.json` are the comparisons.

## `record-end`

Some regular expressions that end a record or a field go wrong in gawk 5.4.2, and rend
does what gawk's manual says instead.

- One in `RS` that can match nothing. Its manual says that record splitting does not let a
  regular expression match the empty string. With `RS = "x*"`, gawk reads `axxbxc`
  as four empty records and `c`, and the `a` and `b` are lost. rend reads `a`, `b`
  and `c`.
- One in `RS` that ends in `$`. Its manual says that the input counts as one long string,
  so `$` can only match at its end. gawk also matches it wherever one of its reads
  happens to end, so a long input is split at places that depend on the size of the
  reads. rend matches it at the end of the input alone.

- One between fields, in `FS` or given to `split`, that can match nothing at the start of
  the text, as `^b*` can. Its manual says that `FS` is not allowed to match the null
  string, and must match at least one character. gawk takes no separator there and yet
  drops the text's first character: `split("axb", q, /^b*/)` gives one piece, `xb`.
  rend gives `axb`. Where the match at the start is not
  empty, as in `bab`, the two agree.

The cases in `tests/divergences.json` are one of the first kind and two of the third.

## `last-digit`

`sin`, `cos`, `exp` and `atan2` can differ from gawk's in the last of 17 digits.
gawk takes them from the C library of the machine it runs on, so its own last digit
changes from one system to another. rend works them out itself and gives the double
nearest to the true value, the same on every system. Of 2,400 values compared on
macOS, 39 differed, and rend's was the nearer one each time. No case pins that digit,
since the reference itself is not steady there; the cases print fifteen.

## `own-text`

`--help`, `--version` and the usage lines are rend's own words.

## `shortest-match`

Neither POSIX nor gawk's manual says how repeats that match as little as they can, `a*?`
and the like, combine with those that match as much as they can. One rule, written down
in CONTRACT.md under M10, gives the match gawk 5.4.2 gives for 14,995 of 15,000 patterns
it was asked. These are the other five, where rend keeps to the rule:

| pattern | text | gawk matches | rend matches |
| --- | --- | --- | --- |
| `(a((a?)+){1,2}?)*` | `aa` | `a` | `aa` |
| `(a{2}?)+a{0,2}?a` | `baaaa` | `aaaa` | `aaa` |
| `(.??)?(.??)*?` | `a` | `a` | nothing, at the start |
| `(a*?){2}(a\|b){2}?` | `aaba` | `aaba` | `aa` |
| `(a(.{0,2}){1,2}?)+` | `baaaa` | `a` | `aaaa` |

Each has several repeats side by side or one in another, and gawk goes past the rule in
some and stops short of it in others. No second rule was found that explains them, so
rend does not copy five answers that a sixth pattern might not follow. All five are in
`tests/divergences.json`.

The same goes for what the groups of such a match hold, for `match` with an array and for
`gensub`. The rule for groups, in CONTRACT.md too, gives all that gawk gives for 18,000
patterns without such repeats. Of 26,000 patterns with them 34 differ, the five above among
them. In most of the others the match is the same and one group is not; in two the match
itself ends elsewhere. rend keeps to the rule for all of them. Three are in
`tests/divergences.json` as well:

| pattern | text | gawk | rend |
| --- | --- | --- | --- |
| `(.*?){2}?b` | `aabaa` | group 1 is empty, after `aa` | group 1 is `aa` |
| `((aa)??\|.)*?b` | `aaaab` | group 1 is the last `a` | group 1 is the last `aa` |
| `(((ab\|aa)+)*?)(b*)(bb\|b)(a*)` | `abaabaa` | the match is `abaab` | the match is `abaabaa` |

## `refused-options`

gawk's options for debugging, profiling, loading extensions and arbitrary
precision are refused by name.

## Extensions

rend runs many POSIX awk programs and selected gawk extensions, including
`gensub`, `asort`, `PROCINFO["sorted_in"]` and `IGNORECASE`. `--posix`, the clock
functions and UTF-8 locale support are not in this release. `CONTRACT.md` lists
the compatibility target and what is not planned. An unsupported option is
refused by name, not silently ignored.
