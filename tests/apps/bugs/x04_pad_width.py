# memory safety: width 2**32+5 must not silently become 5; huge widths must error, not crash
s = "ab"
print(len(s.pad_left(4294967301)))
