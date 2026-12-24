from functools import partial, reduce
print(reduce(lambda a, b: a + b, [1, 2]), partial(max, 5)(3))
