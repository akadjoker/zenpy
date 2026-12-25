# `import a.b.c` binds a, with b and c reachable in it; `as` binds the module itself. A folder without __init__.py works too.
import modules.folder404.leaf

print(modules.folder404.leaf.value, modules.folder404.state)

import modules.folder404.inner.bottom, collections.abc

print(modules.folder404.inner.bottom.deep, modules.folder404.leaf.value)
print(isinstance([1], collections.abc.Sequence), isinstance(3, collections.abc.Iterable))
print(collections.Counter("abca")["a"])

import collections.abc as names
import modules.folder404.leaf as leaf

print(isinstance({}, names.Mapping), leaf.value, leaf is modules.folder404.leaf)


def inside():
    import os.path
    import modules.folder404.leaf as again
    return os.path.join("a", "b"), again.value


print(inside())
try:
    import modules.folder404.absent
except ModuleNotFoundError as error:
    print("not there:", error)
try:
    leaf404
except NameError as error:
    print(error)
print(modules.folder404.leaf.value)
