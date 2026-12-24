t = (1,)
u = t
t += (2,)
a = []
t2 = tuple([1])
u2 = t2
t2 += tuple([2])
print(len(u), len(u2))
