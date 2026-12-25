# Zen `pathlib`, `shutil` and `tempfile` Library Reference

Written in zen (`libzen/stdlib/`), as Python's. `open`, `os` and `os.path` take a `Path` wherever they take a string.

## pathlib

`Path(*parts)`, `Path.cwd()`, `Path.home()`, `a / "b"`, comparison, `hash`, `str`.

| Kind | Names |
|------|-------|
| parts | `parts`, `name`, `stem`, `suffix`, `suffixes`, `parent`, `parents`, `anchor`, `root`, `drive` |
| other paths | `joinpath`, `with_name`, `with_stem`, `with_suffix`, `relative_to`, `is_relative_to`, `absolute`, `resolve`, `expanduser`, `as_posix`, `as_uri` |
| questions | `exists`, `is_file`, `is_dir`, `is_symlink`, `is_absolute`, `match`, `samefile`, `stat`, `lstat` |
| files | `open`, `read_text`, `write_text`, `read_bytes`, `write_bytes`, `touch`, `unlink`, `rename`, `replace` |
| folders | `mkdir`, `rmdir`, `iterdir`, `glob`, `rglob`, `walk` |

Differences: there is one class (`PurePath`, `PosixPath` and `WindowsPath` are names of `Path`); the text has `/` on Windows
too; `resolve` does not follow links; `touch` does not change the time of a file that is there; `write_text` gives the length
in bytes.

## shutil

`copyfile`, `copy`, `copy2` (which is `copy`: times are not kept), `copyfileobj`, `copytree`, `ignore_patterns`, `rmtree`, `move`,
`which`, `get_terminal_size`, `Error`, `SameFileError`. Permissions are not copied.

## tempfile

`TemporaryDirectory`, `mkdtemp`, `NamedTemporaryFile`, `TemporaryFile`, `mktemp`, `gettempdir`. A `TemporaryDirectory` is removed at
the end of its `with` or by `cleanup()`, not when the object is dropped. There is no `mkstemp`: zen has no file descriptors.
