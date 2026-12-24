# J60: the module re is in the build. Runs the same under python3. tests/manual/modapps has the long comparisons.
import copy
import re

m = re.search(r"(?P<key>\w+)\s*=\s*(\d+)", "  size = 42;")
print(m.group("key"), m[2], m.start(), m.end(), m.lastindex, m.lastgroup)
print(m.groupdict())
print(re.findall(r"\d+", "7 to 12, then 300"))
print(re.sub(r"(\w+) (\w+)", r"\2 \1", "hello world"), re.sub("a", lambda x: x.group().upper(), "banana", count=2))
print(re.split(r"\s*[,;]\s*", "a, b ;c"), re.escape("a.b*c"))
print([x.start() for x in re.finditer("ab", "ab abab")])

p = re.compile(r"^(\w+):\s*(.*)$", re.M | re.I)
for x in p.finditer("Name: zen\nKind: VM\nnothing"):
    print(x.group(1).lower(), "->", x.group(2))
print(p.pattern, p.groups, p.search("nothing"))
assert re.fullmatch("[a-c]+", "abcabc") and not re.fullmatch("[a-c]+", "abcd")

# immutable: a copy is the same object
assert copy.copy(p) is p and copy.deepcopy(p) is p
assert copy.copy(m) is m and copy.deepcopy([m])[0] is m

for bad in ("(a", "a**", "[z-a]", "(?P<n>a)(?P<n>b)"):
    try:
        re.compile(bad)
    except re.error as e:
        print(e)
