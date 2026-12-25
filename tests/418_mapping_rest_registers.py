# `**rest` takes out the keys of the pattern and nothing else: a local first named in an earlier case may have its register among them.
def f(d):
    try:
        try:
            match d:
                case None:
                    d(d(d(lambda *a, q={}: 0)))
                    late = 0
                case {'k': a, **b}:
                    print('case', a, b)
        except TypeError as e: print(e)
    finally:
        pass
f({'k': 'z'})
f({'k': 1, 'm': 2, 'n': [3]})
def g(d):
    for i in range(2):
        match d:
            case [x]: u = v = w = x
            case {'a': [p, *q], 'b': {'c': r, **s}, **t}: n = p; print(p, q, r, s, t, n)
g({'a': [1, 2, 3], 'b': {'c': 4, 'd': 5}, 'e': 6})
