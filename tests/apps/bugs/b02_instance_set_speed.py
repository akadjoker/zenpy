import time
class A:
    pass
t = time.time()
s = set()
for i in range(20000):
    s.add(A())
print(len(s), "fast" if time.time() - t < 0.5 else "SLOW")
