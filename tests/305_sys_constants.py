# J62 C: sys.maxsize, platform, version_info and stdin.
import sys

assert sys.maxsize == 2 ** 62 - 1 + 2 ** 62
assert sys.platform in ("linux", "win32", "darwin", "emscripten", "freebsd", "wasi")
assert sys.platform.startswith(("linux", "win", "darwin", "emscripten", "freebsd", "wasi"))
assert sys.version_info >= (3, 8)
assert sys.version_info[0] == 3
assert sys.byteorder in ("little", "big")
assert sys.version.startswith("3.")
assert hasattr(sys.stdin, "readline")

best = sys.maxsize
for n in [5, 3, 9]:
    if n < best:
        best = n
print(best)
