# A 2 GB result: CPython builds it; zen under the runner's 2 GB address limit says MemoryError. Either is right.
try:
    s = "%2000000000d" % 5
    print(len(s) == 2000000000)
except (ValueError, OverflowError, MemoryError) as e:
    print(True)
