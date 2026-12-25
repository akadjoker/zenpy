# pathlib: Path. See docs/zenpy_pathlib.md. Its text always has "/" between the parts, on Windows too.
import os
from fnmatch import fnmatchcase

_open = open
_windows = os.name == "nt"


def _clean(text):
    # `text` without its empty and "." parts
    if _windows:
        text = text.replace("\\", "/")
    root = "/" if text[:1] == "/" else ""
    if _windows and text[1:2] == ":":
        root = text[:3]
        text = text[len(root):]
    elif text[:2] == "//" and text[:3] != "///":
        root = "//"
    return root + "/".join([part for part in text.split("/") if part and part != "."])


def _is_absolute(text):
    return text[:1] == "/" or (_windows and text[1:3] == ":/")


def _join(folder, text):
    if not folder or _is_absolute(text):
        return text
    if not text:
        return folder
    return folder + text if folder[-1] == "/" else folder + "/" + text


def _text_of(part):
    if isinstance(part, str):
        return _clean(part)
    if not hasattr(part, "__fspath__"):
        raise TypeError("argument should be a str or an os.PathLike object where __fspath__ returns a str, not "
                        + repr(type(part).__name__))
    return _clean(part.__fspath__())


def _made(text):
    path = Path()
    path._path = text
    return path


class Path:
    def __init__(self, *parts):
        text = ""
        for part in parts:
            text = _join(text, _text_of(part))
        self._path = text

    @classmethod
    def cwd(cls):
        return cls(os.getcwd())

    @classmethod
    def home(cls):
        return cls(os.path.expanduser("~"))

    def __fspath__(self):
        return self._path or "."

    def __str__(self):
        return self._path or "."

    def __repr__(self):
        return ("WindowsPath(" if _windows else "PosixPath(") + repr(self._path or ".") + ")"

    def as_posix(self):
        return self._path or "."

    def as_uri(self):
        if not self.is_absolute():
            raise ValueError("relative path can't be expressed as a file URI")
        return ("file:///" if _windows else "file://") + self._path

    def __hash__(self):
        return hash(self._path)

    def __eq__(self, other):
        return isinstance(other, Path) and self._path == other._path

    def __lt__(self, other):
        return self.parts < other.parts

    def __le__(self, other):
        return self.parts <= other.parts

    def __gt__(self, other):
        return self.parts > other.parts

    def __ge__(self, other):
        return self.parts >= other.parts

    def __truediv__(self, other):
        if not isinstance(other, str) and not hasattr(other, "__fspath__"):
            return NotImplemented
        return _made(_join(self._path, _text_of(other)))

    def __rtruediv__(self, other):
        if not isinstance(other, str):
            return NotImplemented
        return Path(other, self)

    def joinpath(self, *others):
        return Path(self, *others)

    # --- the parts of the text

    @property
    def anchor(self):
        text = self._path
        if text[:1] == "/":
            return "//" if text[:2] == "//" else "/"
        return text[:3] if _windows and text[1:2] == ":" else ""

    @property
    def root(self):
        return self.anchor.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz:")

    @property
    def drive(self):
        return self.anchor.rstrip("/")

    @property
    def parts(self):
        anchor = self.anchor
        rest = self._path[len(anchor):]
        names = rest.split("/") if rest else []
        return tuple([anchor] + names if anchor else names)

    @property
    def name(self):
        return self._path[len(self.anchor):].split("/")[-1]

    @property
    def suffix(self):
        name = self.name
        dot = name.rfind(".")
        return name[dot:] if 0 < dot < len(name) - 1 else ""

    @property
    def suffixes(self):
        name = self.name
        if name.endswith("."):
            return []
        return ["." + end for end in name.lstrip(".").split(".")[1:]]

    @property
    def stem(self):
        name = self.name
        return name[:len(name) - len(self.suffix)]

    @property
    def parent(self):
        anchor = self.anchor
        cut = self._path.rfind("/")
        return _made(self._path[:cut] if cut >= len(anchor) else anchor)

    @property
    def parents(self):
        above = []
        path = self
        while path._path != path.anchor:
            path = path.parent
            above.append(path)
        return tuple(above)

    def with_name(self, name):
        if not self.name:
            raise ValueError(repr(self) + " has an empty name")
        if not name or "/" in name or name == ".":
            raise ValueError("Invalid name " + repr(name))
        return self.parent / name

    def with_stem(self, stem):
        return self.with_name(stem + self.suffix)

    def with_suffix(self, suffix):
        if (suffix and suffix[0] != ".") or suffix == "." or "/" in suffix:
            raise ValueError("Invalid suffix " + repr(suffix))
        return self.with_name(self.stem + suffix)

    def is_absolute(self):
        return _is_absolute(self._path)

    def is_relative_to(self, *other):
        base = Path(*other).parts
        return self.parts[:len(base)] == base

    def relative_to(self, *other, walk_up=False):
        base = Path(*other)
        if self.is_relative_to(base):
            return Path(*self.parts[len(base.parts):])
        if not walk_up or self.anchor != base.anchor:
            raise ValueError(repr(str(self)) + (" and " + repr(str(base)) + " have different anchors" if walk_up
                             else " is not in the subpath of " + repr(str(base))))
        ups = 0
        while not self.is_relative_to(base):
            if base.name == "..":
                raise ValueError("'..' segment in " + repr(str(Path(*other))) + " cannot be walked")
            base = base.parent
            ups += 1
        return Path(*([".."] * ups), *self.parts[len(base.parts):])

    def match(self, pattern):
        wanted = Path(pattern).parts
        if not wanted:
            raise ValueError("empty pattern")
        mine = self.parts
        if len(wanted) > len(mine) or (Path(pattern).is_absolute() and len(wanted) != len(mine)):
            return False
        mine = mine[len(mine) - len(wanted):]
        return all([fnmatchcase(mine[i], wanted[i]) for i in range(len(wanted))])

    # --- the file system

    def absolute(self):
        return self if self.is_absolute() else Path(os.getcwd(), self)

    def resolve(self, strict=False):
        if strict:
            self.stat()
        return Path(os.path.realpath(self))

    def expanduser(self):
        return Path(os.path.expanduser(self))

    def exists(self):
        return os.path.exists(self)

    def is_file(self):
        return os.path.isfile(self)

    def is_dir(self):
        return os.path.isdir(self)

    def is_symlink(self):
        return os.path.islink(self)

    def stat(self):
        return os.stat(self)

    def lstat(self):
        return os.lstat(self)

    def samefile(self, other):
        return self.resolve() == Path(other).resolve()

    def open(self, mode="r", buffering=-1, encoding=None, errors=None, newline=None):
        return _open(self._path or ".", mode, encoding=encoding, errors=errors, newline=newline)

    def read_text(self, encoding=None, errors=None):
        with _open(self._path or ".") as file:
            return file.read()

    def read_bytes(self):
        with _open(self._path or ".", "rb") as file:
            return file.read()

    def write_text(self, data, encoding=None, errors=None, newline=None):
        if not isinstance(data, str):
            raise TypeError("data must be str, not " + type(data).__name__)
        with _open(self._path or ".", "w", newline=newline) as file:
            file.write(data)
        return len(data)

    def write_bytes(self, data):
        with _open(self._path or ".", "wb") as file:
            file.write(data)
        return len(data)

    def touch(self, mode=438, exist_ok=True):
        _open(self._path or ".", "a" if exist_ok else "x").close()

    def mkdir(self, mode=511, parents=False, exist_ok=False):
        if exist_ok and self.is_dir():
            return
        if parents:
            os.makedirs(self)
        else:
            os.mkdir(self, mode)

    def rmdir(self):
        os.rmdir(self)

    def unlink(self, missing_ok=False):
        if missing_ok and not os.path.lexists(self):
            return
        if self.is_dir() and not self.is_symlink():
            raise IsADirectoryError(21, "Is a directory", str(self))
        os.remove(self)

    def rename(self, target):
        os.rename(self, target)
        return Path(target)

    def replace(self, target):
        os.replace(self, target)
        return Path(target)

    def iterdir(self):
        return iter([self / name for name in os.listdir(self)])

    def glob(self, pattern):
        if not pattern:
            raise ValueError("Unacceptable pattern: ''")
        if _is_absolute(pattern):
            raise NotImplementedError("Non-relative patterns are unsupported")
        found = [self]
        parts = Path(pattern).parts
        for i, part in enumerate(parts):
            more = []
            last = i == len(parts) - 1
            for path in found:
                if part == "**":
                    more.extend(path._folders())
                elif "*" in part or "?" in part or "[" in part:
                    if path.is_dir():
                        names = [name for name in _names(path) if fnmatchcase(name, part)]
                        more.extend([path / name for name in names if last or os.path.isdir(path / name)])
                elif (path / part).exists():
                    more.append(path / part)
            found = more
        if parts.count("**") > 1:       # a folder can be reached in two ways
            found = list(dict.fromkeys(found))
        if pattern.endswith("/"):
            found = [path for path in found if path.is_dir()]
        return iter(found)

    def rglob(self, pattern):
        return self.glob("**/" + pattern)

    def _folders(self):
        # this folder and all under it, each before what it holds; links are not followed
        out = []
        todo = [self]
        while todo:
            path = todo.pop()
            if path.is_dir():
                out.append(path)
                inside = [path / name for name in _names(path)]
                todo.extend([p for p in reversed(inside) if p.is_dir() and not p.is_symlink()])
        return out

    def walk(self, top_down=True, on_error=None, follow_symlinks=False):
        for folder, folders, files in os.walk(self, top_down, None, follow_symlinks):
            yield Path(folder), folders, files


def _names(folder):
    try:
        return os.listdir(folder)
    except OSError:
        return []


PosixPath = Path
WindowsPath = Path
PurePath = Path
PurePosixPath = Path
