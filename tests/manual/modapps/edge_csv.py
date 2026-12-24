import csv
from csv import excel


class Sink:
    def __init__(self):
        self.parts = []

    def write(self, text):
        self.parts.append(text)
        return len(text)

    def text(self):
        return "".join(self.parts)


class Semi(excel):
    delimiter = ";"


def written(rows, **options):
    sink = Sink()
    try:
        csv.writer(sink, **options).writerows(rows)
    except csv.Error as e:
        return "Error: " + str(e)
    except TypeError as e:
        return "TypeError: " + str(e)
    return repr(sink.text())


def read(lines, **options):
    try:
        reader = csv.reader(lines, **options)
        rows = []
        for row in reader:
            rows.append(row)
        return repr(rows) + " " + str(reader.line_num)
    except csv.Error as e:
        return "Error: " + str(e)
    except TypeError as e:
        return "TypeError: " + str(e)
    except ValueError:
        return "ValueError"


row = ["plain", "com,ma", 'qu"ote', "new\nline", "cr\r", "", None, 3, 2.5, True, "ação"]
for quoting in [csv.QUOTE_MINIMAL, csv.QUOTE_ALL, csv.QUOTE_NONNUMERIC, csv.QUOTE_NONE]:
    print(quoting, written([row], quoting=quoting, escapechar="\\"))
print(written([row], quoting=csv.QUOTE_NONE))
print(written([[""]]), written([[None]]), written([[]]), written([["", ""]]))
print(written([[""]], quoting=csv.QUOTE_NONE))
print(written([['a"b', "c\\d"]], escapechar="\\", doublequote=False))
print(written([['a"b']], doublequote=False))
print(written([["a;b", "c"]], dialect=Semi), written([["a\tb"]], dialect="excel-tab"))
print(written([["x y", ""]], delimiter=" ", skipinitialspace=True))
print(written([["a|b", "c"]], delimiter="§", quotechar="|", lineterminator="\n"))
print(written([["a"]], dialect="nope"), written([["a"]], delimiter=""), written([["a"]], quoting=9))
print(written([["a"]], quotechar=None, quoting=csv.QUOTE_ALL), written([5]))

text = 'a,b,c\r\n"1,5","say ""hi""","two\r\nlines"\n\n,,\n"x"y,z\n'
print(read(text.splitlines(True)))
print(read(["a, \"b, c\"", "d"], skipinitialspace=True))
print(read(["a,\"b", "c\",d"]))
print(read(['"a'], strict=True), read(['"a']))
print(read(['"a"b'], strict=True))
print(read(["a\rb"]))
print(read(["a\\,b,c\\", "d"], escapechar="\\"))
print(read(['1.5,"2",,-3'], quoting=csv.QUOTE_NONNUMERIC), read(["x"], quoting=csv.QUOTE_NONNUMERIC))
print(read(['a,"b"'], quoting=csv.QUOTE_NONE))
print(read(["a§b§'c§d'"], delimiter="§", quotechar="'"))
print(read([5]), read([""]), read([]))

with open("edge.csv", "w", newline="", encoding="utf-8") as f:
    out = csv.DictWriter(f, ["id", "nome", "nota"], restval="-", extrasaction="ignore")
    out.writeheader()
    out.writerow({"id": 1, "nome": "Inês", "nota": "a,b", "extra": 1})
    out.writerow({"id": 2})
    f.write("3\r\n4,x,y,z,w\r\n\r\n")
with open("edge.csv", newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f, restkey="rest", restval="?"):
        print(r)
with open("edge.csv", newline="", encoding="utf-8") as f:
    reader = csv.reader(f)
    print(next(reader))
    print(next(reader))
    print(reader.line_num, len(list(reader)))
with open("edge.csv", newline="", encoding="utf-8") as f:
    r = csv.DictReader(f, fieldnames=["a", "b"])
    print(next(r), r.fieldnames)
print(list(csv.DictReader([])))
try:
    csv.DictWriter(Sink(), ["a"]).writerow({"a": 1, "b": 2})
except ValueError as e:
    print(e)
try:
    csv.DictWriter(Sink(), ["a"], extrasaction="x")
except ValueError as e:
    print(e)
csv.register_dialect("pipes", delimiter="|", lineterminator="\n")
print(read(["a|b"], dialect="pipes"), written([["a|b", "c"]], dialect="pipes"))
csv.unregister_dialect("pipes")
print(read(["a|b"], dialect="pipes"))
old = csv.field_size_limit(5)
print(old, read(["abcdef"]), read(['"abcdef"']), read(["abc,def"]))
csv.field_size_limit(old)
