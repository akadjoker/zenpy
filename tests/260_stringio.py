# io.StringIO, alone and under csv, print(file=) and with
import csv
import io

out = []


def show(*parts):
    out.append(" ".join(str(p) for p in parts))


b = io.StringIO()
show(b.write("hello\n"), b.write("two\nthree"), b.tell(), repr(b.getvalue()))
b.seek(0)
show(repr(b.readline()), repr(b.read(2)), b.tell(), repr(b.read()), repr(b.read()), repr(b.readline()))
b.seek(1)
b.write("EY")
show(repr(b.getvalue()), b.tell())
b.seek(0, 2)
print("end", 1, 2.5, sep="-", file=b)
show(repr(b.getvalue()))
b.seek(0)
show([line for line in b])
b.seek(0)
show(b.readlines(), b.readlines())
b.seek(4)
show(b.truncate(), repr(b.getvalue()))
b.seek(6)
b.write("!")
show(repr(b.getvalue()))
b.writelines(["a\n", "b\n"])
b.writelines(str(n) for n in range(3))
show(repr(b.getvalue()), b.closed)
b.close()
show(b.closed)
try:
    b.write("x")
except ValueError as e:
    show("ValueError", e)
try:
    io.StringIO().write(3)
except TypeError as e:
    show("TypeError", e)
try:
    io.StringIO(5)
except TypeError as e:
    show("TypeError", e)

with io.StringIO("k1=v1\nk2=v2\n") as src:
    pairs = dict(line.strip().split("=") for line in src)
show(pairs, src.closed)

rows = [{"name": "ana", "age": 30, "note": 'says "hi", twice'}, {"name": "bob", "age": 4, "note": ""}]
buffer = io.StringIO(newline="")
w = csv.DictWriter(buffer, fieldnames=["name", "age", "note"], lineterminator="\n")
w.writeheader()
w.writerows(rows)
show(repr(buffer.getvalue()))
back = list(csv.DictReader(io.StringIO(buffer.getvalue())))
show([dict(r) for r in back])
show(list(csv.reader(io.StringIO("a,b\n1,2\n"))))


class Tee(io.StringIO):
    def shout(self, text):
        self.write(text.upper())
        return self


t = Tee()
show(t.shout("a").shout("b").getvalue())
many = [io.StringIO("x" * n) for n in range(2000)]
show(sum(len(m.read()) for m in many))
assert out == [
    "6 9 15 'hello\\ntwo\\nthree'",
    "'hello\\n' 'tw' 8 'o\\nthree' '' ''",
    "'hEYlo\\ntwo\\nthree' 3",
    "'hEYlo\\ntwo\\nthreeend-1-2.5\\n'",
    "['hEYlo\\n', 'two\\n', 'threeend-1-2.5\\n']",
    "['hEYlo\\n', 'two\\n', 'threeend-1-2.5\\n'] []",
    "4 'hEYl'",
    "'hEYl\\x00\\x00!'",
    "'hEYl\\x00\\x00!a\\nb\\n012' False",
    'True',
    'ValueError I/O operation on closed file',
    "TypeError string argument expected, got 'int'",
    'TypeError initial_value must be str or None, not int',
    "{'k1': 'v1', 'k2': 'v2'} True",
    '\'name,age,note\\nana,30,"says ""hi"", twice"\\nbob,4,\\n\'',
    '[{\'name\': \'ana\', \'age\': \'30\', \'note\': \'says "hi", twice\'}, {\'name\': \'bob\', \'age\': \'4\', \'note\': \'\'}]',
    "[['a', 'b'], ['1', '2']]",
    'AB',
    '1999000',
]
print("ok")
