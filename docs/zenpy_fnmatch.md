# Zen `fnmatch` Library Reference

Import with: `import fnmatch`

| Name | Description |
|------|-------------|
| `fnmatch(name, pat)` | does the name match the pattern? On Windows without looking at case, and `/` is `\` |
| `fnmatchcase(name, pat)` | the same, always looking at case |
| `filter(names, pat)` | the names that match, in a list |

| Pattern | Matches |
|---------|---------|
| `*` | any text, also none |
| `?` | one character |
| `[abc]`, `[a-z]` | one of these characters |
| `[!abc]` | one character that is none of these |

`[[]`, `[*]` and `[?]` match the character itself. `/` and a name that starts with `.` are nothing special here: for paths
use [glob](zenpy_glob.md).

```python
import fnmatch

fnmatch.fnmatch("level_01.png", "level_??.png")          # True
fnmatch.filter(["a.wav", "b.ogg", "c.wav"], "*.wav")     # ['a.wav', 'c.wav']
```

`translate(pattern)` gives the same regular expression as in Python.
