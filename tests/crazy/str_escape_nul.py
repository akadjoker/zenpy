s = "a\x00b"
print(len(s), s.split("\x00"), s.replace("\x00", "-"), repr(s.upper()) == repr("A\x00B"))
print("\x00" in s, s.find("b"), s.endswith("b"))
d = {s: 1, "a": 2}
print(d[s], len(d))
