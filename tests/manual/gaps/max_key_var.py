xs = ["bb", "aaa"]
f = len
r = max(xs, key=f)
print(r, type(r).__name__)
