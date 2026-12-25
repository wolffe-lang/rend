# Programs for the parser

One JSON object a line: `name` and `program`, read by `tools/parse-oracle.py`, whose header
describes the other fields. No verdict of gawk's is stored. `tables.jsonl` is written by hand:
the rows named `t-` go through the grammar form by form, and the rows named `g-` and `d-` run
an expression that could be grouped two ways under values that tell the two apart.
`sequences.jsonl` and `trees.jsonl` are written by `tools/gen-cases` and checked by it.
