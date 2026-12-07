# expect: out|ValueError|OverflowError|MemoryError
try:
    print(len("%.2000000000f" % 1.5))
except (ValueError, OverflowError, MemoryError) as e:
    print(type(e).__name__)
