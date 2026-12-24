# expect: line 6, in key
# Through a native: sorted() calls key, and key fails.
def key(v):
    if v == 1:
        return v
    return v.missing


print("start")
sorted([1, 2], key=key)
