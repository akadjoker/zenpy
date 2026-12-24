# glob: the paths that match a shell pattern. The walk is that of CPython's Lib/glob.py.

import os
import fnmatch

try:
    import sys
    _windows = getattr(sys, "platform", "") == "win32"
except ImportError:  # a host without sys
    _windows = False


def has_magic(s):
    return "*" in s or "?" in s or "[" in s


def escape(pathname):
    out = pathname.replace("[", "[[]")
    return out.replace("*", "[*]").replace("?", "[?]")


# os.path.split
def _split(path):
    cut = path.rfind("/")
    if _windows:
        cut = max(cut, path.rfind("\\"))
    head = path[:cut + 1]
    bare = head.rstrip("/\\") if _windows else head.rstrip("/")
    return [bare or head, path[cut + 1:]]


def _join(folder, name):
    if not folder or not name:
        return folder or name
    return _path(folder, name)


def _path(folder, name):
    if folder.endswith("/") or (_windows and folder.endswith("\\")):
        return folder + name
    return folder + "/" + name


def _listdir(folder, only_folders):
    try:
        names = os.listdir(folder or ".")
    except OSError:
        return []
    if only_folders:
        return [name for name in names if os.path.isdir(_join(folder, name))]
    return names


# In one folder: the names that match a pattern, one plain name, or everything under it (`**`).
def _matching(folder, pattern, only_folders, hidden):
    names = _listdir(folder, only_folders)
    if not hidden and not pattern.startswith("."):
        names = [name for name in names if not name.startswith(".")]
    return fnmatch.filter(names, pattern)


def _plain(folder, name, only_folders, hidden):
    if name:
        if os.path.exists(_join(folder, name)):
            return [name]
    elif os.path.isdir(folder):  # a pattern that ends in "/" takes only folders
        return [name]
    return []


def _everything(folder, pattern, only_folders, hidden):
    if not folder or os.path.isdir(folder):
        yield ""
    levels = [["", _listdir(folder, only_folders), 0]]  # the path so far, its names, the next one
    while levels:
        level = levels[-1]
        if level[2] >= len(level[1]):
            levels.pop()
            continue
        name = level[1][level[2]]
        level[2] += 1
        if hidden or not name.startswith("."):
            path = _join(level[0], name)
            yield path
            inside = _join(folder, path)
            if only_folders or os.path.isdir(inside):
                levels.append([path, _listdir(inside, only_folders), 0])


def _walk(pathname, root, recursive, only_folders, hidden):
    folder, name = _split(pathname)
    if not has_magic(pathname):
        if name:
            if os.path.exists(_join(root, pathname)):
                yield pathname
        elif os.path.isdir(_join(root, folder)):
            yield pathname
        return
    if not has_magic(name):
        inside = _plain
    elif recursive and name == "**":
        inside = _everything
    else:
        inside = _matching
    if not folder:
        for found in inside(root, name, only_folders, hidden):
            yield found
        return
    if folder != pathname and has_magic(folder):
        folders = _walk(folder, root, recursive, True, hidden)
    else:
        folders = [folder]
    for one in folders:
        for found in inside(_join(root, one), name, only_folders, hidden):
            yield _path(one, found) if one else found


def _without_first_empty(paths):
    first = True
    for path in paths:
        if path or not first:
            yield path
        first = False


def iglob(pathname, root_dir=None, recursive=False, include_hidden=False):
    paths = _walk(pathname, root_dir or "", recursive, False, include_hidden)
    if not pathname or (recursive and pathname[:2] == "**"):
        return _without_first_empty(paths)
    return paths


def glob(pathname, root_dir=None, recursive=False, include_hidden=False):
    return list(iglob(pathname, root_dir, recursive, include_hidden))
