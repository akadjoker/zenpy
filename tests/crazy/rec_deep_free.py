# expect: out|MemoryError
# A million nested lists and dicts, then dropped: under ASAN the memory cap of the runner can come first.
# stress-every: 20000
x = []
for i in range(1000000):
    x = [x]
x = None
d = None
for i in range(1000000):
    d = {"k": d}
d = None
print("freed")
