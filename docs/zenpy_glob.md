# Zen `glob` Library Reference

Import with: `import glob`

| Name | Description |
|------|-------------|
| `glob(pathname, root_dir=None, recursive=False, include_hidden=False)` | the paths that match, in a list |
| `iglob(...)` | the same, one at a time |
| `escape(pathname)` | the text with `*`, `?` and `[` made ordinary |

The patterns are those of [fnmatch](zenpy_fnmatch.md), folder by folder: `*` does not cross a `/`. With `recursive=True`,
`**` is any number of folders. A pattern that ends in `/` takes only folders. Names that start with `.` need a pattern that
starts with `.`, or `include_hidden=True`. With `root_dir` the search starts there and the paths are relative to it.

The order is that of the disk, as in Python: use `sorted` when it matters.

```python
import glob

for path in sorted(glob.glob("assets/**/*.png", recursive=True)):
    print(path)
```

Different from Python:

- On Windows the parts that `glob` joins get a `/`, not a `\`.
- A link whose target is gone is not found by its plain name.
- `dir_fd` and `glob0`, `glob1` are not here.
