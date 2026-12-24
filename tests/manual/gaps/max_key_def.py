def k(s): return len(s)
print(max(["bb", "aaa"], key=k), min("abc", key=k))
