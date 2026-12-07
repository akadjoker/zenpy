# expect: out|ValueError|OverflowError|MemoryError
try:
    s = f"{5:99999999999999999999}"
    print(len(s))
except (ValueError, OverflowError, MemoryError) as e:
    print(type(e).__name__)
