# A module that imports a module that imports a module: a collection at the bottom must not free the fibers of the
# modules still running above it (heap use after free, a segfault in release).
import mod179_a

assert mod179_a.total == 200
assert mod179_a.kept[:2] == ["0a", "1a"]
assert mod179_a.mod179_b.kept[-1] == "49b"
assert __name__ == "__main__"
print("ok")
