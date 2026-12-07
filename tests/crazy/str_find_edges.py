s = "abcabc"
print(s.find(""), s.find("", 6), s.find("", 7), s.rfind(""), s.find("c", -1), s.find("a", -100), s.find("a", 100))
print(s.count(""), "".count(""), s.split("c"), s.rsplit("b", 1))
print(s[2**62:], s[-2**62:], s[:-2**62], s[::2**62], s[::-2**62])
