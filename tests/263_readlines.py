# readlines() keeps the "\n" of each line; "\r\n" and "\r" are one too in a file opened as text
import os

path = "_zen_test_263.txt"  # beside the test run: Windows has no /tmp


def lines(text, mode="r"):
    with open(path, "w", newline="") as f:
        f.write(text)
    with open(path, mode) as f:
        first = f.readlines()
        assert f.readlines() == []
    return first


assert lines("a\nb\n") == ["a\n", "b\n"] and lines("a\n\nb") == ["a\n", "\n", "b"] and lines("") == [] and lines("x") == ["x"]
assert lines("a\r\nb\rc\r\r\nd\n\re") == ["a\n", "b\n", "c\n", "\n", "d\n", "\n", "e"]
assert lines("n\n" * 5000) == ["n\n"] * 5000
with open(path) as f:
    f.readline()
    assert len(f.readlines()) == 4999
with open(path) as f:
    assert "".join(f.readlines()) == "n\n" * 5000
os.remove(path)
print("ok")
