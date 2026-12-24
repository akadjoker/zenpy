# Zen `textwrap` Library Reference

Import with: `import textwrap`

Written in zen (`libzen/stdlib/textwrap.py`).

| Name | Description |
|------|-------------|
| `wrap(text, width=70, **options)` | list of lines |
| `fill(text, width=70, **options)` | the same, joined with newlines |
| `shorten(text, width, **options)` | one line, cut at a word and ended with the placeholder |
| `dedent(text)` | remove the margin common to all lines |
| `indent(text, prefix, predicate=None)` | add a prefix to lines (by default to non-blank ones) |
| `TextWrapper(width=70, ...)` | object with `wrap` and `fill` |

Options: `initial_indent`, `subsequent_indent`, `expand_tabs`, `replace_whitespace`, `break_long_words`,
`drop_whitespace`, `break_on_hyphens`, `tabsize`, `max_lines`, `placeholder`.

Widths count characters, not bytes. Differences: for `break_on_hyphens`, a character past ASCII counts as a letter
unless it is a common punctuation mark or symbol; `strip` removes ASCII blanks only.

Not implemented: `fix_sentence_endings` (`NotImplementedError` when true).
