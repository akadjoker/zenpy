d = {1: 1}
d.update(d)
print(d)
xs = [1, 2]
xs.extend(xs)
print(xs)
xs += xs
print(xs)
s = {1, 2}
s |= s
print(s)
