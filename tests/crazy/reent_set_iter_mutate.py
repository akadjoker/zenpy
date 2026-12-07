# expect: out|RuntimeError
s = set(range(5))
try:
    for x in s:
        s.add(x + 100)
    print(len(s) > 5)
except RuntimeError:
    print("RuntimeError")
