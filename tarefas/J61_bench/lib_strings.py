# J61: string methods, % and f-strings
words = "the quick brown fox jumps over the lazy dog while nobody looks".split()
total = 0
for i in range(12000):
    s = " ".join(words)
    s = s.replace("fox", "cat").upper().lower().strip()
    parts = s.split(" ")
    total += s.find("lazy") + s.count("o") + len(parts) + s.startswith("the") + len(s.title())
    total += len("%05d|%-10s|%.3f" % (i, parts[i % 12], i / 7)) + len(f"{i:>8}|{i / 3:.2f}|{parts[2]:^12}")
print(total)
