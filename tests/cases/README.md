# Oracle cases

One JSON object a line; the fields are described in the header of `tools/oracle.py`.
No answer is stored: each case is run through the pinned gawk and rend, and the two
outcomes are compared. `hello.jsonl` is the first row. Files named `*-generated.jsonl` are
written by `tools/gen-cases` and checked by it; every other file is written by hand.
