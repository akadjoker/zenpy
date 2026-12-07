# expect: out|MemoryError|OverflowError
s = "a" * 1000000
try:
    t = s.replace("a", "bb" * 1000)
    print(len(t))
except (MemoryError, OverflowError) as e:
    print(type(e).__name__)
