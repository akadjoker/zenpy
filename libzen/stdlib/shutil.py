# shutil: copies, moves and removes whole folders. See docs/zenpy_pathlib.md.
import os
from fnmatch import fnmatchcase


class Error(OSError):
    pass


class SameFileError(Error):
    pass


def copyfileobj(source, target, length=65536):
    while True:
        block = source.read(length)
        if not block:
            return
        target.write(block)


def _same(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:                 # one of them is not there
        return False


def copyfile(source, target, follow_symlinks=True):
    if _same(source, target):       # opening the target would empty the source
        raise SameFileError(repr(source) + " and " + repr(target) + " are the same file")
    with open(source, "rb") as reader:
        with open(target, "wb") as writer:
            copyfileobj(reader, writer)
    return target


def copy(source, target, follow_symlinks=True):
    if os.path.isdir(target):
        target = os.path.join(target, os.path.basename(source))
    return copyfile(source, target)


copy2 = copy


def ignore_patterns(*patterns):
    def ignore(folder, names):
        return [name for name in names if any([fnmatchcase(name, pattern) for pattern in patterns])]
    return ignore


def copytree(source, target, symlinks=False, ignore=None, copy_function=copy2, ignore_dangling_symlinks=False,
             dirs_exist_ok=False):
    todo = [[os.fspath(source), os.fspath(target)]]
    while todo:
        here, there = todo.pop()
        names = os.listdir(here)
        skip = ignore(here, names) if ignore is not None else ()
        if os.path.isdir(there) and not dirs_exist_ok:
            raise FileExistsError(17, "File exists", there)
        os.makedirs(there, exist_ok=dirs_exist_ok)
        for name in names:
            if name in skip:
                continue
            one = os.path.join(here, name)
            if os.path.isdir(one):
                todo.append([one, os.path.join(there, name)])
            else:
                copy_function(one, os.path.join(there, name))
    return target


def rmtree(path, ignore_errors=False, onerror=None, onexc=None, dir_fd=None):
    path = os.fspath(path)
    try:
        if os.path.islink(path):
            raise OSError("Cannot call rmtree on a symbolic link")
        todo = [path]
        folders = []
        while todo:
            folder = todo.pop()
            folders.append(folder)
            for name in os.listdir(folder):
                one = os.path.join(folder, name)
                if os.path.isdir(one) and not os.path.islink(one):
                    todo.append(one)
                else:
                    os.remove(one)
        for folder in reversed(folders):
            os.rmdir(folder)
    except OSError as err:
        if onexc is not None:
            onexc(rmtree, path, err)
        elif onerror is not None:
            onerror(rmtree, path, (type(err), err, None))
        elif not ignore_errors:
            raise


def move(source, target, copy_function=copy2):
    source = os.fspath(source).rstrip("/")
    place = target
    if os.path.isdir(place) and not _same(source, place):
        place = os.path.join(place, os.path.basename(source))
        if os.path.exists(place):
            raise Error("Destination path '" + str(place) + "' already exists")
    try:
        os.rename(source, place)
    except OSError:                 # another disk
        if os.path.isdir(source) and not os.path.islink(source):
            if (os.path.realpath(place) + "/").startswith(os.path.realpath(source) + "/"):
                raise Error("Cannot move a directory '" + source + "' into itself '" + str(place) + "'.")
            copytree(source, place, copy_function=copy_function)
            rmtree(source)
        else:
            copy_function(source, place)
            os.remove(source)
    return place


def which(cmd, mode=None, path=None):
    cmd = os.fspath(cmd)
    ends = [""]
    if os.name == "nt":
        ends += os.getenv("PATHEXT", ".EXE;.BAT;.CMD").split(";")
    if os.path.dirname(cmd):
        folders = [""]
    else:
        folders = (os.getenv("PATH", "") if path is None else path).split(os.pathsep)
    for folder in folders:
        for end in ends:
            full = os.path.join(folder, cmd + end)
            if os.path.isfile(full) and (os.name == "nt" or os.stat(full).st_mode & 0o111):
                return full
    return None


class terminal_size:
    def __init__(self, size):
        self.columns, self.lines = size

    def __iter__(self):
        return iter((self.columns, self.lines))

    def __getitem__(self, i):
        return (self.columns, self.lines)[i]

    def __repr__(self):
        return "os.terminal_size(columns=" + str(self.columns) + ", lines=" + str(self.lines) + ")"


def get_terminal_size(fallback=(80, 24)):
    columns = os.getenv("COLUMNS", "")
    lines = os.getenv("LINES", "")
    return terminal_size((int(columns) if columns.isdigit() and int(columns) else fallback[0],
                          int(lines) if lines.isdigit() and int(lines) else fallback[1]))
