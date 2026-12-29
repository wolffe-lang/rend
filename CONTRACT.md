# Contract

What rend will do, in the order it will be done, and what proves each part. A
milestone is finished when every row of it is green against the pinned gawk on
Linux x86-64, its planted controls have been seen red, and the frozen workloads
it unlocks are within their bounds. Nothing here is done unless the README's
status says so.

## The reference

**gawk 5.4.2, default mode, `LC_ALL=C`, byte for byte**: standard output,
standard error, exit status and, where a case asks, the files left behind and
the input left unread.

Why gawk. It is `/usr/bin/awk` on Arch, Fedora and RHEL, so it is the awk many
Linux scripts are written against, and PAX follows Arch. Debian and Ubuntu ship
mawk, Alpine BusyBox, and the BSDs and macOS the one-true-awk; a script that has
to run on those keeps to POSIX, where gawk's default mode seldom differs.

Why the default mode and not `--posix`. `--posix` is not "the POSIX subset of
gawk": it changes answers that scripts depend on. Measured on 5.4.2, with the
awk of macOS (20200816) beside it:

| Program or input | gawk | gawk `--posix` | macOS awk |
| --- | --- | --- | --- |
| field `0x1A`, plus 0 | `0` | `26` | not measured |
| field `nan`, plus 0 | `0` | `+nan` | not measured |
| `system("exit 3")` | `3` | `768` | `3` |
| `FS = ""` on `abc`, `NF` | `3` | `1` | `3` |
| `RS = "x+"` on `axxbxc` | 3 records | 4 records | 3 records |

Where POSIX requires something that gawk's default mode does otherwise, rend
follows gawk, and `docs/DIFFERENCES.md` will say so.

Why not the one-true-awk. It is the BSD answer. rend's users would then get
diagnostics and corner cases that the awk already on their Linux machine does
not have.

Why 5.4.2. It is the current release (2026-11-16). 5.4 replaced gawk's regular
expression matcher with one that follows POSIX's leftmost-longest rule, which is
the rule rend's engine follows. By its manual, the new matcher is also stricter
about odd patterns than the one in older gawks.

**Differences.** A difference is either fixed or published by name in
`tests/divergences.json` with both programs' exact bytes; a review whose case or
outcome moves is stale and fails the gate. No text is normalised. These
differences are decided, and `docs/DIFFERENCES.md` explains each:

| Name | What | Why |
| --- | --- | --- |
| `array-order` | the order of `for (k in a)` over sparse integer keys and string keys | see M6 |
| `random-sequence` | the numbers `rand()` gives | see M5 |
| `lost-field` | a field changed after `$0` is assigned a number | gawk loses the change; POSIX keeps it |
| `nan-sign` | a value that is not a number, printed | gawk prints its sign bit, which wolf cannot read yet |
| `infinite-text` | an infinite number compared with a string, or joined into a record | gawk takes its text to be empty |
| `record-end` | an `RS` that can match nothing, or that ends in `$`; a separator of fields that can match nothing at the start | gawk loses input, or splits where its reads end; rend does what gawk's manual says |
| `last-digit` | the 17th digit of `sin`, `cos`, `exp` and `atan2` | gawk's is the C library's, and differs between systems; rend's is the nearest double on every system |
| `shortest-match` | which text a pattern takes when repeats like `a*?` stand beside or in others: `(a((a?)+){1,2}?)*`, `(a{2}?)+a{0,2}?a`, `(.??)?(.??)*?`, `(a*?){2}(a\|b){2}?`, `(a(.{0,2}){1,2}?)+` ; and what the groups of a match hold when it has such repeats, for 34 patterns of 26,000 | gawk leaves the rule it follows for all others; rend keeps to it, see M10 |
| `own-text` | `--help`, `--version` and the usage lines | rend's own prose |
| `refused-options` | gawk's options for debugging, profiling, loading and `-M` | refused by name |

## The compatibility target

Decided: all of POSIX.1-2024 awk, plus the extensions below. Everything else gawk has is
refused by name, never ignored.

- **With the milestone they belong to**: `**` and `**=`, `func`, `\x` escapes,
  `FS` as a null string, `RS` as a regular expression, `/dev/stdin`,
  `/dev/stdout`, `/dev/stderr` and `systime()`, `strftime()`, `mktime()`. gawk's
  manual lists each as shared with at least one of the other two common awks.
- **After M9, as M10**, the shortest-match operators of POSIX.1-2024 (`a*?` and the
  like); and gawk's own: `gensub()`, `match()`
  with an array, `asort()`, `asorti()`, `PROCINFO["sorted_in"]`, `IGNORECASE`,
  `RT`, `BEGINFILE`, `ENDFILE`, `switch`, the bit functions, `strtonum()`, and
  `--posix` as an option (`-P`, `POSIXLY_CORRECT`). Its operators `\y \B \< \> \w \W \s \S` came with M4,
  since the engine has them.
- **Not planned**: loadable extensions, namespaces, arbitrary precision, the
  debugger and profiler, coprocesses and network files, arrays of arrays.

## Milestones

Case counts are floors: once a slice exists it is never smaller without a commit
that says so. "Tables" are written by hand from the POSIX text, at least one case
a rule. "Generated" cases come from `tools/gen-cases`, exhaustively over small
alphabets or from its seeded generator. A generated program may not grow without
bound: a loop runs at most 100 turns, a string doubles at most 10 times,
recursion goes at most 50 deep, and every generator states its bound. No answer
is ever stored.

A **planted control** is a branch that puts one bug back and must turn exactly
the named rows red.

### M0, the first row

`BEGIN { print "hello" }`: a real lexer, parser and runner for `BEGIN` actions
that print string constants. 1 case by hand, 160 generated.
Control: no separator between the items of a `print` list.

### M1, the language read whole

Every statement and expression form is parsed, and `--rend-parse`, an option of
rend's own, prints it back with every operator in parentheses. The proof is in
two parts (`tools/parse-oracle.py`). Rend and gawk accept and refuse the same
programs: gawk is given the text under `-o/dev/null`, where it is parsed and
never executed. And the printed-back program, run by gawk, gives the same output,
status and files as the original, so it was grouped the same way. The messages
for what is refused come in M9.

- Lexer: numbers, strings and every escape, regular expression constants against
  division, reserved words, newline rules, `\` continuation, semicolons,
  comments, a function name joined to its `(`.
- Grammar: every production of POSIX's grammar; the `getline` forms; `in` with
  grouping; the unparenthesised `>` in `print`; concatenation against unary
  minus.

Cases: 1,468 tables (844 programs through the grammar form by form, 624 that run
a doubtful grouping under values that tell the readings apart), 3,954 generated
(every sequence of 1 to 3 of 14 tokens as a `print` list, 2,954; 1,000 seeded
expressions).
Controls: `^` made left-associative; `!x ~ y` grouped the other way; a newline
after `&&` refused.

### M2, fields and records

`FS` as a blank, one character and a tab (as a regular expression in M4); `RS`
as one character and as the empty string; `NF`, `$0` and field assignment, the
rebuild with `OFS`, fields past `NF`; `ORS`; `FS` taking effect at the next
record; `$expr` with every kind of index.
Cases: 245 tables, 2,400 generated (10 separators x 24 inputs x 10 edits).
Controls: `$0` rebuilt with a later `OFS`; `NF = n` that does not cut the
fields; a paragraph-mode record that keeps its leading newlines.

### M3, values

Numbers, strings and numeric strings; which comparisons are numeric;
uninitialised values; `CONVFMT` and `OFMT`; integers printed as integers however
large; number to string and back, infinities and not-a-number as gawk prints
them; every operator, `%` and `^` on negatives; division by zero. `%g` has to
give gawk's digits exactly: written here, in `src/digits`, and held to 20,000
values. A number format that is not one of a double comes with `printf`, M7.
Cases: 302 tables, 3,352 generated (28 values in 784 ordered pairs, each once
through arithmetic, comparison and concatenation, 2,352; 1,000 seeded
expressions), and 20,000 seeded numbers through eight formats, 500 a case, 40.
Controls: a field compared as a string; an integral value past 2^53 put through
`CONVFMT`; an uninitialised value unequal to 0.

### M4, patterns and regular expressions

`BEGIN`, `END`, expression patterns, ranges, no pattern, no action; `~` and `!~`
with constants and with strings read as patterns, whose escapes are read twice;
`$0` in `END`; `FS` and `RS` as regular expressions. The engine is described
below.
Cases: 296 tables, 8,920 generated (every pattern of 1 to 3 of 20 symbols, each
through `match()` on six strings, 8,220 without the 200 that ask for a shortest
match; 700 seeded range and pattern programs).
gawk 5.4.2 also takes the shortest-match operators of the 2024 standard, `a*?` and
the like. How they combine with the longest match round them is not to be learnt
from its manual; they come with M10, where the rule is.
A repeat may ask for up to 32,767, `a{32767}`. gawk takes that limit from the C
library: the reference is built on Linux, where the library's own is 32,767, and a gawk
built on macOS stops at 255. So `p-wrong-12` and `p-repeat-1` go one way on Linux and
the other against a gawk built on macOS, and Linux decides.
A known slow case: a very long repeat costs the square of its length. On a line of
10,000 bytes `a{256}` takes 0.03 s and `a{10000}` 1.1 s; `a{32767}` on a line of 32,767
takes 14 s. The cost is in the carried engine, and the answers are right.
Controls: a range that starts again on the record that closed it; the shortest
match instead of the longest; a `.` that refuses a newline.

### M5, control flow and functions

`if`, `while`, `do`, `for`, `break`, `continue`, `next`, `nextfile`, `exit` with
and without a value and inside `END`; `length`, `substr` with fractional and
out-of-range arguments, `index`, `match` with `RSTART` and `RLENGTH`, `sub` and
`gsub` with `&`, backslashes and empty matches, `tolower`, `toupper`, and the
arithmetic functions. `split` comes with arrays, M6, and `sprintf` with `printf`, M7.

It is decided that `sin`, `cos`, `exp` and `atan2` give the double nearest to the
true value on every system, the named difference `last-digit`. A case that prints one
of the four prints at most fifteen digits, and `src/num_test.lu` holds rend's own
seventeen. A known gap: `sin` and `cos` of a number of 1e27 or more are refused with a
message.

A number too large for `exp` is warned of, as gawk warns when its C library says so.
Linux's does and macOS's does not, so the cases `c-math-2`, `c-math-7` and
`c-math-far-2` differ from a gawk built on macOS, and Linux decides.

`rand()`: gawk's sequence cannot be derived from its documentation, so the
sequence is a named difference. What is checked is what POSIX promises: a value
in [0, 1), the same sequence for the same seed, and `srand`'s return values.

Cases: 141 tables, 4,285 generated (`substr` over 9 x 9 x 5 arguments, 405;
`gsub` over 30 patterns x 12 replacements x 8 strings, 2,880; 1,000 seeded
control-flow programs).
Controls: a `gsub` that also takes the empty match right after a match; a
`substr` that rounds instead of truncating, as gawk 5.4.2 does; an `exit` in
`BEGIN` that skips `END`; and a loop that frees its memory sixty-four times
less often, which the workloads have to refuse. (With none freed at all, `integer-loop`
would need some 12 GB.)

### M6, arrays

Elements made by reference and not by `in`; `delete` of an element and of an
array; `SUBSEP`; `split` into an array; keys made from numbers.

Iteration order. POSIX leaves it unspecified and gawk's manual says it cannot be
relied on. Measured on 5.4.2: the keys 1 to n, added in order, come back ascending,
to 100,000 at least; added out of order they do up to 1,024, and no longer at 5,000.
Sparse integer keys and string keys come in an order of gawk's own (`x`, `y`, `z`,
`here`, `is` come back as `here x y z is`). Scripts do lean on the first of these,
after `split`. So rend gives string keys in the order they were made, then
non-negative integer keys ascending. Exact cases hold it to gawk on dense integers;
for the rest rend's order is stable and documented. A case whose output follows any
other order says `"order": "free"` and is compared as sorted lines.

A loop goes through the keys the array had when it began, one deleted since too, as
gawk's does. A name is an array or a scalar for good from its first use, and reading
one that was never assigned makes it a scalar; the messages are gawk's.

A table is flat lists, so nothing a turn makes is in one: entries in the order they
were made, a deleted one marked until the table next grows. Text added to the end of
an element, `a[k] = a[k] "," x`, is added where it lies when the subscripts and the
added part only read.

Cases: 361 by hand, 2,000 generated, all seeded.
Controls: an `in` that creates its element; integer keys in insertion order.

### M7, output, pipes and input

`printf` with every conversion, flag, width, precision and `*`; `>`, `>>`, `|`,
`close` and its values, `fflush`, `system` and the flush before it; `getline` in
all its forms and what each one sets.

What waits and what does not is measured, and rend does the same. Output is held until
its buffer is full, or `fflush`, `close` or the end of the run. `system` and
`print | command` write everything held first; `command | getline` writes nothing. At the
end the stream opened last is closed first, each command is waited for, and standard
output is written after them all. `close` and `fflush` take a name to mean the stream
of that name opened last. A command a signal ends gives 256 and the signal's number.

A format's text that is no conversion stays as it is written: `%z` and `%lld` are text,
`%ld` is `%d`. `OFMT` and `CONVFMT` take any format `printf` does. `count$` is refused by
name, being gawk's own.

Not asked, since gawk's answer is the machine's or the C library's: `%c` of a number
below 0 or past 64 bits, `%x` of exactly 2^64, `%a` with a precision, `%a` of a
number too small to have a leading 1, and the sign of infinity less infinity. rend
rounds `%a` to the even digit. With `CONVFMT = "%s"` gawk 5.4.2 crashes; rend writes the number by `%.6g`. A name or a
command that is not UTF-8 is refused.

Cases: 380 by hand (`printf` 95, streams 285), 3,000 generated (`printf` over 14 conversions
x 12 forms x 12 values, 2,016; 984 seeded redirection programs, whose files are compared
too).
Controls: a `getline < file` that counts `NR`; a `close` that loses the command's status;
a `system` that does not flush first. The second was to be a `close` that does not wait,
but what that changes is a race, red in other rows each time.

### M8, functions

Definitions and calls, recursion, missing and extra arguments, scalars by value
and arrays by reference, an unset argument that becomes an array in the callee,
parameters that share a global's name.

What was measured on gawk 5.4.2 and is held to: a variable never used may become an array
in the function it is given to, and is a scalar for good once the function so much as
assigns to its parameter; arguments past the declared ones are worked out and warned of
at every call; a function that is not there is fatal only when it is called; `next`,
`nextfile` and `exit` leave through any number of calls; and what a function prints
comes before the line of the `print` that called it.

Not asked: an element passed to be made an array, which is an array of arrays.
Cases: 271 by hand, 600 generated from a seed.
Controls: an array passed by copy; a local that keeps its value between calls.

### M8b, call depth

Recursion is bounded by memory, as gawk's is. A call does not take the system's stack: it
is a place to come back to, in a list the machine keeps.

- A function's body, and a rule that calls a function, becomes a flat list of steps
  before it runs (`src/steps/steps.lu`): run a statement, work something out, bind an
  argument, call, return, go on elsewhere, go on elsewhere when a condition holds, take
  the next key. One loop runs them. Everything without a call runs as it did.
- A step's nodes hold no call. Where one stood is a hidden local variable, which the call
  has left its answer in; what stands before a call in the same expression is worked out
  before it, and kept in a hidden variable too. So what an operator does is written once.
- A hidden variable keeps a value and its kind, never its text. gawk reads `x` in
  `x f() x` before the call and makes text of it after, and in `x += f()` it reads `x`
  after the call. Forty-five rows hold the order things are worked out in.
- The loop has one turn at a time ("Memory while a program runs") and begins the next
  between steps, so nothing that a call keeps lies in a turn's region.
- Whether a variable that nothing has used is a scalar or an array is known in one place,
  the first of the variables it was given on from, so passing it on a million times costs
  no more each time.
- The program's own text may be as deep as gawk takes it. Measured on gawk 5.4.2: its
  parser gives up at about 9,980 nested parentheses, 4,990 nested subscripts, calls,
  assignments or blocks, and 1,980 nested `if`; a chain of joins or of sums has no limit.
  An expression is read by a loop with a list of what is left to do, and a chain is
  walked by a loop when it runs. M8b still ran a nest by calling itself, and stopped short
  of gawk for signs, `$` and built-in functions; M9 ends that. An expression that nests
  deeper than 100 is cut into pieces the way a call cuts one, and what makes the steps
  goes round a loop too, so nothing about a program's depth rests on the system's stack.
  Every kind of nest is held at just under gawk's own limit.
- What is asked of everything under a node is answered from one pass over the nodes, for a
  node is made after all that is under it. Before, each of 40,000 joins looked through the
  chain below it again, for 21 seconds in all.

- `t = t f(x)` adds to `t` in place when nothing `f` can reach changes `t`; else `t` is
  kept first, as gawk does. Before M9 it was always kept, and copied each time.

Cases: 13 by hand, and 26 nests with M9. Seven are recursions: three shapes at 100,000 and at 1,000,000 calls
deep, for which gawk takes 445 to 593 MiB, and a variable nothing has used, given on
100,000 times. Four nest in the program's text to just
under gawk's limit, and two are chains of 40,000. All pass in both builds.
Speed: the rule for the frozen workloads holds. Three more are frozen before the change:
`call-loop`, `call-text`, and `call-deep`, the recursion 1,000,000 deep, which may take
no more than twice gawk's memory.
Control: a call run as one of the evaluator's own again, which fails the seven recursions,
and the workload `call-deep`, and nothing else.

### M9, the command line and errors

`-F` (with `t` and escapes), `-v`, `-f` more than once and `-f -`, `--`, assignments among
the operands, `ARGV` and `ARGC` changed by the program, `ENVIRON`, `FILENAME`, exit status
0, 1 and 2; and the messages gawk 5.4.2 gives for syntax errors, run-time errors and
warnings, with their positions. Messages name the program by argv[0], as gawk's do.

What was measured, for the manual does not say it:

- An operand that is not there is fatal, with status 2, at the time it is reached; a
  directory is a warning, and passed over. Changes to `ENVIRON` reach the commands a
  program runs.
- A run that is stopped writes what it printed, then says why, and only then closes its
  files and commands. That a function is not there is told of when it is called, after its
  arguments are worked out, and whether one of them is an array does not matter.
- A message names its source: `cmd. line`, or the file `-f` names, each with lines of its
  own. A rule or a function is whole in one source.
- Reading stops at the first syntax error, with the line and a caret under the token that
  is wrong. Before it come the errors that do not stop the reading: a name used as a
  function and as a variable, `next` in `BEGIN`, `break` outside a loop.
- After `&&`, `||` and `?` a line may end. When one of them is what is wrong, the line told
  of is the one the text goes on at, and at the end of the text that it is not whole.
- A pattern where a value is wanted is warned of in three places: on the left of `~`, as an
  argument of a function of the program's own, with its number, and as the first argument of
  `match`, which is told of once and without a line. One in parentheses is not. The strange
  escapes in a pattern are all told of before what is wrong with it.
- What is missing at the end is told of in one of two ways, by whether the text is a
  file, whether that ends with a newline, and what its last token was.
- `src/fault/fault.lu` holds all of these words; the lexer and the parser say only what
  is wrong and where.

Cases: 913 tables, 175 on the command line and 738 programs that are not ones, many both
as an argument and as a file; 1,500 generated (accepted programs with one token taken
out).
Controls: an assignment operand applied before `BEGIN`; the caret one column off.

### M10, what gawk has beyond the rest

First the shortest-match repeats of POSIX.1-2024, `a*?`, `a+?`, `a??` and `a{2,}?`.
Neither POSIX nor gawk's manual says which match is meant when a pattern has both kinds.
This is what gawk 5.4.2 does, found by asking it 15,000 patterns:

- The match starts as far left as any does, short repeats or not.
- Each way through the pattern costs the bytes it takes inside short repeats, those in a
  repeat within a repeat once. Of the ways to one end the cheapest counts.
- The ends are gone through from the nearest on. A match is given up for a longer one
  unless that costs more than one held before. A way that meets no short repeat has no
  cost, and is neither dearer nor cheaper.

So `src/short/short.lu` goes along the text with a set of states, each with its least
cost. The engine still finds where a match starts, and answers whether there is one.
Five of the 15,000 answers do not follow the rule, and rend gives the rule's: they are
the reviewed difference `shortest-match`, named in the table above.
Cases: 60 by hand, five of them reviewed, and 1,500 generated from a seed.

Then the groups of a match, for `match(s, r, a)` and `gensub(r, s, h, t)`. Which text a
group gets when there is a choice is written nowhere either. This is what gawk 5.4.2 does,
found by asking it 18,000 patterns without short repeats, all of which follow it:

- Of parts in a row the last starts as late as it can, then the one before it. So the first
  parts together take the most, and not, as POSIX has it for `regexec`, the first alone:
  `(a|ab)(c|bcd)(d*)` on `abcd` gives `a`, `bcd` and nothing.
- A repeat is a row of as few turns as will do. A group in it keeps what the last turn gave,
  and is unset when that turn did not come by it.
- Of alternatives for the same text it is the first.
- In a repeat that is to be short there are as few turns as will do, each as short as can
  be, the first one first. Here the rule gives gawk's match and groups for all but 34 of 26,000
  patterns, which are the reviewed difference `shortest-match`; eight of them are rows.

`src/short/short.lu` takes the pattern apart from the outside in, for the match is known by
then from its start to its end. `gensub` with a number counts an empty match right behind
another, which `g` passes over.
Cases: 50 by hand, 1,500 generated from a seed.

Then sorting, the bit functions and `strtonum`.

- `asort`, `asorti`, and loops by `PROCINFO["sorted_in"]`, by any of gawk's ten names or by
  a function of the program's. Each name that goes down is the exact reverse of the one that
  goes up. What is the same goes by the next thing: a number by its text, a text by its key.
  gawk leaves two equal numbers under `@val_type_asc` to the C library's `qsort`, so no case
  asks that. Nor does one ask how two elements with the same value and whole numbers for keys
  are ordered. gawk's manual says by their keys as text, but gawk 5.4.2 takes the two as equal,
  so that their order there is unspecified. rend does as the manual says; that is rend's
  choice and not what gawk does.
- A comparison is a call that a sort begins and that comes back to it. It is run by steps as
  any other, so it may go as deep, call others and sort arrays itself. It may not `exit`,
  as in gawk.
- Of `PROCINFO` only `sorted_in` is kept, and `strftime`, for times. A program that names another entry, or loops over
  it, is refused.
- `and`, `or`, `xor`, `compl`, `lshift` and `rshift` work on 64 bits. A double has room for 53
  of them, and gawk keeps those from the lowest that is set, not the highest:
  `or(2 ^ 60, 1)` is 1. A number of 2^64 or more has none of its bits set. C leaves this to the
  processor: gawk on x86-64, the reference, sets none and gawk on ARM sets them all. What is
  no number has the highest bit set on x86-64, and none on ARM. rend
  gives the x86-64 answer on every machine, so on ARM it differs from the gawk beside it.
- `strtonum` reads `011` as octal in a text, and as 11 in input that looks like a number.

Cases: 151 by hand, 109 of them written before the code.

Then `IGNORECASE`.

- It is on when its value is true, as in a condition: `"0"` given as a string turns it on.
- With it patterns, `==`, `<` and the like, `index` and sorts take a letter for either of its
  cases. Only the letters of ASCII have two. Subscripts, and `FS`, `RS` and a separator of
  `split` that are one letter, keep to the case they are in.
- It counts from the next match, comparison or record on. A record that was read before is
  split as it would have been.
- A comparison goes by small letters. A sort does so only as far as the shorter text goes, and
  then by the bytes, so that `Ac` comes before `a`. With that rule some texts go round in a
  ring, `a`, `aa`, `Ab` and `a` again; no case sorts such texts.

Cases: 72 by hand and 800 generated from a seed, written before the code. After it those that
asked for an order gawk leaves open were changed.

Then `RT`, `ERRNO`, `BEGINFILE` and `ENDFILE`.

- `RT` is what ended the last record read, by the main input or by a `getline`: the byte `RS`
  is, what its pattern matched, all the newlines after a paragraph, or nothing at the end of
  the input. When there is no record it stays as it was.
- `ERRNO` is the host's message for a file or a command that could not be opened or read, and
  gawk's own for `close` of what is not open. It is emptied before each file of the command
  line. `PROCINFO["errno"]` is not kept.
- A file's rules run wherever its first or its last record is wanted: between two records, or
  in the middle of an expression with a `getline` in it. What they print comes before the line
  that was being printed. An `exit` in them leaves everything that was going on, and `END`
  still runs.
- `$0` is empty before each `BEGINFILE` rule, not only before the first. An `ENDFILE` rule finds
  the last record.
- `BEGINFILE` runs for a file that cannot be opened, and for a directory. `nextfile` there goes
  on without a word and without `ENDFILE`.
- A message about a file has the line of the last rule looked at, as gawk's has.
- The words gawk adds to POSIX, these two, `switch`, `case`, `default` and its own functions,
  may be names of parameters, and are only that in the function. gawk 5.4.2 takes the first
  word after the function so too, past newlines and a semicolon, and so does rend: a
  `BEGINFILE` rule right behind a function with a parameter `BEGINFILE` is a pattern.

Cases: 166 by hand and 500 generated from a seed. They were written before the code, but for
37 about lines and `$0`, which came after its first run.

Then `switch`.

- What it is about is worked out once and compared with each `case` in turn, by `==` for a
  number or a string and by `~` for a pattern. The first that fits is where it goes on, and
  `default`, wherever it stands, is only for when none does.
- A part goes on into the next one until a `break`. `continue` is the loop's around it.
- Two constants that are the same as text are an error, whatever their kinds: `1` and `"1"`,
  or `16` and `0x10`. Patterns are never the same.
- A switch is run as steps, as calls are, so it may be about a call and have calls in it.
- gawk 5.4.2 stops with an internal error on `case +2`. rend reads it as 2, and no case asks.
  `case @/a/` is refused, as `@/a/` is elsewhere.

With it came the order of what is said of a program with several things wrong: that of the
text, up to the first pattern that is wrong.

Cases: 258 by hand and 600 generated from a seed, written before the code, and 29 on that
order.

Then `--posix`, also `-P`, and `POSIXLY_CORRECT` in the environment, whatever it holds. It is
gawk's reading of POSIX, not POSIX awk itself, and this is what gawk 5.4.2 does with it:

- The words and functions gawk adds are plain names, and so are its variables: `RT`,
  `IGNORECASE` and the rest are unset and do nothing. There is no `**`, no array in an array,
  no third argument of `match`, no second one of `close`, and no fourth of `split`, which is
  told of when it runs. `delete a`, `nextfile`, `fflush` and `length` of an array stay.
- No newline after `?`, or beside `:`; no newline in a string, after a backslash or in what
  `-v` sets; and no parameter with the name of a function. When several functions have one,
  gawk tells of them in the order of a table of its own, and rend in the program's.
- A constant is decimal: `011` is 11, and `0x11` is 0 beside the variable `x11`. But input and
  strings are read as C's library reads a number: `0x1F`, `0x1p4`, `inf`, `nan` and `nan(1)`.
- `\x` and `\u` are the letters `x` and `u`. In a pattern `\y \B \< \> \w \W \s \S` and
  `` \` `` and `\'` are plain, with a warning. The shortest-match repeats stay.
- In the text `sub` and `gsub` put in, a backslash makes a backslash or an ampersand after it
  plain, wherever they stand.
- `RS` is its first byte. An empty `FS` leaves a record one field, where `split` with an empty
  separator still gives each byte; with an empty `RS` a newline still ends a field.
- `printf` alone writes nothing. A format with `h`, `l`, `L`, `j`, `z`, `t` or `$` is fatal.
- `system` gives the status as the host has it, 768 for `exit 3`, and `close` of a command 0.
  Changes to `ENVIRON` do not reach commands. A directory among the operands is fatal.
- `/dev/stdout`, `/dev/stderr` and `/dev/fd/1` are files like any other, opened by name and
  with a buffer of their own.

A call by a name, `@f()`, is refused as it is elsewhere; gawk says it is an extension.

Cases: 589 by hand, 268 of them rows of the other tables with `--posix` before them, and 1,500
of the generated rows, chosen by a seed. They were written before the code, but for 136 by
hand, which came after its first run.

Then the time: `systime`, `strftime` and `mktime`, with `PROCINFO["strftime"]` for the format
when none is given. gawk has them from the C library; what is here is what they give with
glibc 2.39 on x86-64, found with 2,704 programs.

- `TZ` is looked up in `ENVIRON` at each call, so a program may change it. A zone is read by
  wolf's own library: rules that are written out, or a file of the host's by its name. One that
  cannot be read is UTC under the letters it begins with.
- A zone whose rules are written out, such as `EST5EDT,M3.2.0,M11.1.0`, has no summer or winter
  before 1970. It stays as it is at the start of that year: New York in winter time, Sydney in
  summer time. POSIX does not say what such a rule means there. wolf's library goes by the rule
  in every year; glibc does not, and rend does as gawk does.
- `%_d`, `%-d`, `%05d`, `%^a` and `%#Z`, and `%E` and `%O` before the letters that may have them,
  as glibc has them. What is no conversion is written as it is, in its width. A NUL ends the
  format. A width past 65,535 gives nothing, as gawk's does at 99,999.
- A time too far off, or that is no number, gives nothing.
- `mktime` keeps 32 bits of a field, as C does, but of the year all. An hour that comes twice
  is the first of the two unless a flag says which. gawk's answer without the flag depends on
  what `mktime` was asked before, and no case asks.
- `EST5EDT,0/0,J365/25`, summer time all year, and offsets past 24 hours are not as gawk's.

No case asks the host's clock but by what must be so of it, or names a zone's file: `TZ` is
written out in each, and the times are in the program.

Cases: 282 by hand and 300 generated from a seed. The generated ones and 36 by hand were
written before the code. The rest are from the 2,704 programs: after its first form, and before
the one that is here.

#### `\u` in the C locale

- `\u` and up to eight digits names a character. The C locale has none past 7F, so one there
  gives a plain `?`, in a string, a pattern, `-v` and `-F`, and a warning. In a pattern it is
  the letter `?`, not the operator; in brackets it may end a range as `?` does.
- That warning, and the one for a `\x` or `\u` without digits, comes each time the escape is
  read. The warnings of other odd escapes come once a letter, for strings and for patterns
  apart, and the texts of `-v` and `-F` count among the strings.
- A pattern in the program is read once, and once more when `IGNORECASE` is first on where it
  is used. One made from a string is read again at a place when its text is not the last one
  there, or when `IGNORECASE` is first on or off since that text came.
- `FS` and `RS` are read twice when their text changes, and `FS` twice more when `RS` changes.
- What `-v` and `-F` say is done before the program is read, so their warnings, and an error
  in them, come before the program's.
- With `--posix` `\u` is a `u`.

Cases: 347, written before the code. 27 of them name a character from 80 to FF. gawk on macOS
gives a byte for those and on Linux a `?`, so only the pinned gawk judges them.

UTF-8 is a milestone of its own after M10: `length`, `substr`, `index`, `%c`,
case mapping and the engine's UTF-8 half, against the same gawk with
`LC_ALL=C.UTF-8`.

In all, M0 to M9 hold 4,447 table cases and 30,211 generated ones.

## The regular expression engine

awk's extended regular expressions fit the engine scent wrote and molt carries.
rend carries the same files (`src/re/`), and `src/re_fit_test.lu` pins what they
already answer: leftmost-longest spans, intervals, classes, and `^` and `$` at
the ends of the string only. Between awk and the engine stand four things, which
are in rend's own `src/pattern/pattern.lu`:

1. **Newlines.** The engine never lets a match cross its line terminator; awk's
   `.` and `[^x]` match a newline. A pattern is compiled with NUL as its
   terminator; when a text holds a NUL, a stand-in with another byte, one that
   neither the pattern nor the text holds, serves that text and those after it.
   When the text holds every byte there is, the run stops with a message.
2. **Empty matches.** The engine reports nonempty spans only. `gsub` and `match`
   need the empty ones placed. Whether a pattern can match nothing at a place
   depends only on whether that is the start, the end, after a word's byte or
   before one, so it is worked out once, as sixteen bits.
3. **Strictness.** gawk refuses a repeat with nothing before it (`/+a/`), which
   the engine, like grep, accepts. A check runs before the compile, with gawk's
   messages.
4. **Escapes.** awk reads `\1` as an octal escape and has no back-references, so
   patterns are translated first. The engine's backtracking path, the only one
   that can take exponential time, is then never reached.

The carry is kept honest in three ways. `vendor.toml` records the upstream commit
and each file's digest, and `tools/check-vendor` refuses a copy that differs by a
byte, an unrecorded file, or a missing one; `ci/check-vendor-test.py` sees each
of those red. CI compares the copies with the upstream commit itself. And the
engine is never edited here: a fix goes to scent with its case, and comes back as
a new commit in `vendor.toml`.

## Speed and memory

Nineteen workloads are frozen, each before the code that runs it: sixteen at the start
and three for M8b (`tests/workloads.json`, `tools/workloads.py`): the programs, the inputs
by digest, and the milestone that first runs each. A milestone that can run a row
turns it on in the same change, with gawk's numbers beside rend's.

- **Memory** is gated on every run: at most 2 to 4 times gawk's peak, by row,
  plus a fixed allowance (2 MiB on the first row, 8 MiB on the rest).
- **Speed** is recorded on every run, and compared with the build before the
  change: **no change makes a frozen workload more than 3% slower.** The two rend
  builds and gawk run interleaved on a quiet, pinned machine, at least five
  rounds. gawk runs twice as the control, and a row whose control moves is void,
  not passed. Four rows are too short to time and are held to memory and output
  alone. A change that has to break the rule changes the table, in a commit that
  says why.
- **The target** is gawk's own time. A row more than twice gawk's when its
  milestone closes is a named open item in the README.

gawk 5.4.2's numbers, from the pinned build in the pinned image on one Linux
x86-64 machine (2026-12-25): the median CPU time and highest peak memory of five
runs. They are for scale. A gate compares programs run side by side in the same
run, never against this table.

| Workload | First run | gawk CPU | gawk peak |
| --- | --- | --- | --- |
| `hello` | M0 | not timed | 2.6 MiB |
| `count-lines` | M2 | not timed | 2.7 MiB |
| `print-fields` | M2 | 0.46 s | 2.7 MiB |
| `colon-fields` | M2 | 0.47 s | 2.8 MiB |
| `rebuild` | M2 | 0.55 s | 2.7 MiB |
| `long-line` | M2 | not timed | 163.1 MiB |
| `field-sum` | M3 | 0.38 s | 2.7 MiB |
| `regex-filter` | M4 | 0.37 s | 2.8 MiB |
| `regex-fields` | M4 | 0.39 s | 2.7 MiB |
| `integer-loop` | M5 | 0.92 s | 2.8 MiB |
| `substitute` | M5 | 0.44 s | 2.6 MiB |
| `string-build` | M5 | 0.29 s | 5.3 MiB |
| `word-count` | M6 | 2.26 s | 14.2 MiB |
| `distinct-keys` | M6 | not timed | 67.2 MiB |
| `printf` | M7 | 1.79 s | 2.8 MiB |
| `recursion` | M8 | 0.80 s | 2.8 MiB |

Design rules that follow. The first two come from open compiler issues.

- **A list has no bulk append**
  ([wolf-lang#1223](https://github.com/wolffe-lang/wolf-lang/issues/1223)), so a
  string built by appending costs a push a byte. A field is therefore a pair of
  offsets into the record until something needs its bytes; `print` of a long
  string writes the bytes where they are; and a chain of concatenations is
  sized once and filled once.
- **A struct passed by value from a `mut` binding is copied whole**
  ([wolf-lang#1235](https://github.com/wolffe-lang/wolf-lang/issues/1235)). Run
  state is only ever passed as `mut`. What a call merely reads, the program and
  the compiled patterns, is bound without `mut` and is never inside the run
  state.
- The program is parsed into a flat pool of small nodes that name each other by
  index; no subtree is owned or copied.
- Two execution engines share the same machine state and must agree byte for
  byte on output, warnings, errors, line numbers, and exit status:
  - The **bytecode machine** (`src/run/vm.lu`) compiles eligible rules,
    functions, and larger or looping `BEGIN`/`END`/`BEGINFILE`/`ENDFILE` blocks
    into compact register bytecode once before running, chaining all rules into
    one record loop when every rule compiles and using a chunk-level prefilter
    for a sole `/regex/ { action }` rule when `NR`/`FNR` and record state allow
    it.
  - The **node walker** (`src/run/run.lu`, reading the flat node pool in place,
    with `stepwise` for deeply nested calls) runs everything the machine leaves
    out: small one-shot `BEGIN`/`END`/`BEGINFILE`/`ENDFILE` blocks without
    loops or calls, range patterns, functions with array parameters or
    untranslated calls, `switch`, trees deeper than 80 levels or pools past
    65,000 entries, and individual statements or expressions that the bytecode
    machine hands back through its AST escape opcodes (redirected `print`,
    dynamic `printf` formats, dynamic regular expressions, `for (k in a)`,
    `getline` variants, time functions, and bitwise operations).
- Names become slots when the program is parsed: no variable is looked up by name
  while running.
- A record is split only when a field or `NF` is asked for, and `$0` is rebuilt
  only when something reads it.
- A value keeps the number it was converted to, so a numeric string is read once.

### Memory while a program runs

What a run makes and drops is freed by turns. A turn is a region that holds
everything its records made: copies of values, texts being joined, search
buffers. It ends after 1,024 records or 4 MiB of joined text, whichever is first.
What lasts longer, the variables, the record and the output, is kept in buffers of
the machine's own, emptied and filled in place, so nothing in a turn's region is
wanted when it goes. The compiler checks that.

Loops, M5, follow the same rule, or `BEGIN { while (1) ... }` would never free
anything, since no record ends there:

- A loop runs its iterations in turns of its own, inside the turn it was started
  in: a region for so many iterations or bytes, then the next. A loop inside a
  loop does the same, so what an outer iteration holds is only what it made
  itself.
- `break`, `continue`, `next`, `exit` and `return` leave a turn as a code that the
  statement returns, never as a value from its region. A returned value goes into
  a place the machine keeps for it.
- The arguments and locals of a function, M8, live in one stack that the machine
  keeps, so a call inside a loop needs no region of its own. Calls outside any loop
  hold what they make until it is 4 MiB; then the steps that are left run in turns of
  their own (M8b).
- The test is a workload that only loops in `BEGIN`: `integer-loop`, and
  `string-build` for text. Its peak has to stay within the bound in
  `tests/workloads.json`, and a control that makes a loop's turns sixty-four times
  longer has to break it.
