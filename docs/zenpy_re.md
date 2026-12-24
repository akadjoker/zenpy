# Zen `re` Library Reference

Import with: `import re`

Regular expressions with the syntax and the functions of Python's `re`. Patterns are read with CPython's own rules, so
a wrong pattern gives the same `re.error`, with the same message and position.

```python
import re

m = re.search(r"(?P<key>\w+)=(\d+)", "size=42")
print(m.group("key"), m[2], m.span())          # size 42 [0, 7]
print(re.sub(r"(\w+) (\w+)", r"\2 \1", "hello world"))
for m in re.finditer(r"\d+", "7 to 12"):
    print(m.start(), m.group())
```

`match` is a keyword of zenpy, so `re.match(...)` and `pattern.match(...)` do not compile yet. Until they do, write
`getattr(re, "match")(pattern, text)`, or `re.search` with `\A` at the start of the pattern.

## Functions

| Function | Description |
|----------|-------------|
| `compile(pattern, flags=0)` | a `Pattern` |
| `search(pattern, string, flags=0)` | the first match anywhere, or `None` |
| `match(pattern, string, flags=0)` | a match at the start of the string, or `None` |
| `fullmatch(pattern, string, flags=0)` | a match of the whole string, or `None` |
| `findall(pattern, string, flags=0)` | a list: the matches, the group when there is one, or a list per match when there are more |
| `finditer(pattern, string, flags=0)` | a lazy iterator of `Match` objects |
| `split(pattern, string, maxsplit=0, flags=0)` | the pieces, with the text of the groups between them |
| `sub(pattern, repl, string, count=0, flags=0)` | the string with the matches replaced |
| `subn(pattern, repl, string, count=0, flags=0)` | `[new_string, number_of_replacements]` |
| `escape(pattern)` | the text with the special characters escaped |
| `purge()` | empty the cache of compiled patterns |

`repl` is a string, where `\1`, `\g<1>`, `\g<name>` and `\g<0>` stand for groups, or a function that takes the `Match`
and returns a string. The functions keep up to 128 compiled patterns, so calling them in a loop does not compile again.

## Flags

`I`/`IGNORECASE`, `M`/`MULTILINE`, `S`/`DOTALL`, `X`/`VERBOSE`, `A`/`ASCII`, `U`/`UNICODE`, `NOFLAG`. They are plain
integers: join them with `|`. In a pattern: `(?im)` at its start, `(?i:...)` and `(?i-s:...)` for a part of it.

## Pattern

`search`, `match`, `fullmatch`, `findall` and `finditer` take `(string, pos=0, endpos=len(string))`; `split(string,
maxsplit=0)`, `sub(repl, string, count=0)` and `subn(repl, string, count=0)`. Attributes, read only: `pattern`, `flags`,
`groups` (how many), `groupindex` (a dict from name to number).

## Match

| Member | Description |
|--------|-------------|
| `group(*groups)`, `m[g]` | the text of a group by number or name (0: the whole match); a list when several are asked for |
| `groups(default=None)` | a list with all the groups |
| `groupdict(default=None)` | a dict with the named groups |
| `start(group=0)`, `end(group=0)`, `span(group=0)` | byte offsets; -1 when the group took no part |
| `expand(template)` | a `repl` string filled from this match |
| `string`, `re`, `pos`, `endpos`, `lastindex`, `lastgroup` | read only |

A match is always true, so `if m:` works. `re.error` has `msg`, `pattern`, `pos`, `lineno` and `colno`.

## Syntax

- `.` `^` `$` `|` `\A` `\Z` `\b` `\B` `\d` `\D` `\s` `\S` `\w` `\W` `[...]` `[^...]`
- `*` `+` `?` `{m}` `{m,}` `{,n}` `{m,n}`; with `?` after them they take as little as possible, with `+` they never give back
- `(...)` `(?:...)` `(?P<name>...)` `(?>...)` `\1` `(?P=name)` `(?(1)yes|no)` `(?#comment)`
- `(?=...)` `(?!...)`, and `(?<=...)` `(?<!...)` with a fixed width
- `\n` `\t` `\xhh` `\uhhhh` `\Uhhhhhhhh` and octal escapes

## Differences from CPython

- **Tuples are lists**, as everywhere in Zen: `groups()`, `span()`, `subn()` and the rows of `findall`.
- **Positions are byte offsets**: `s[m.start():m.end()]` is the match, and `pos`, `endpos` and `re.error.pos` count
  bytes too. `.` and the negated classes always take a whole UTF-8 character.
- **`\w`, `\d`, `\s`, `\b` and `IGNORECASE` know ASCII only**, as CPython does with `re.ASCII`: `\w+` on `"João"` finds
  `"Jo"` and `"o"`. Write the letters you want: `[\wà-ÿ]+`, or `[^\s,]+`.
- Not supported, each with a clear `re.error`: `\N{NAME}`; groups nested more than about 200 deep; a back-reference or a
  condition inside a lookbehind; a condition on a group that closes later than the condition.
- No `Scanner`, no `Match.regs`, no `bytes` patterns, and `DEBUG` prints nothing.
- **Slow patterns.** A pattern with no back-reference, lookaround, atomic group or repeat of something that may be empty
  runs in time proportional to the text times the pattern: `(a+)+b` is fast here. The others can take exponential time, as
  in CPython.
- **Memory.** One match uses at most 1 GB to backtrack (256 MB on 32-bit, less under a memory limit); past it there is
  a `MemoryError`.
