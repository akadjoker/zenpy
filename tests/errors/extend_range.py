# expect: for a range or another iterable use xs.extend(list(it))
xs = [1]
xs.extend(range(2))
