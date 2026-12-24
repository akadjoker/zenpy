f = lambda *a, k=1, **kw: (len(a), k, len(kw))
print(f(1, 2, k=3, z=4))
