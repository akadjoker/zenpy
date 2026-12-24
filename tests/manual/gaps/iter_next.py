it = iter([1, 2, 3])
print(next(it))
for x in it:
    print(x)
    break
print(list(it), next(it, -1))
