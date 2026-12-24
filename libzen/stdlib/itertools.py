# itertools: lazy iterators written as generators. See docs/zenpy_itertools.md.
# Each function calls iter() on its input at once, as Python does, and reads nothing
# until the first item is asked for.

_end = ["<end>"]


def _typename(v):
    t = type(v)
    return t if isString(t) else t.__name__


def _need_int(v):
    if not (isInt(v) or isBool(v)):
        raise TypeError("'%s' object cannot be interpreted as an integer" % _typename(v))


def _count(n, step):
    while True:
        yield n
        n += step


def count(start=0, step=1):
    if not (isNumber(start) or isBool(start)) or not (isNumber(step) or isBool(step)):
        raise TypeError("a number is required")
    return _count(start, step)


def _cycle(it):
    saved = []
    for x in it:
        saved.append(x)
        yield x
    while saved:
        for x in saved:
            yield x


def cycle(iterable):
    return _cycle(iter(iterable))


def _forever(value):
    while True:
        yield value


def _times(value, times):
    i = 0
    while i < times:
        yield value
        i += 1


def repeat(object, times=None):
    if times is None:
        return _forever(object)
    _need_int(times)
    return _times(object, times)


def _chain(iterables):
    for iterable in iterables:
        for x in iterable:
            yield x


class chain:
    # a class, so that chain.from_iterable exists; a "for" walks the generator itself
    def __init__(self, *iterables):
        self._items = _chain(iterables)

    def __iter__(self):
        return self._items

    def __next__(self):
        return next(self._items)

    @staticmethod
    def from_iterable(iterable):
        c = chain()
        c._items = _chain(iter(iterable))
        return c


def _islice(it, start, stop, step):
    seen = 0
    wanted = start
    while True:
        while seen < wanted:
            if next(it, _end) is _end:
                return
            seen += 1
        if stop is not None and seen >= stop:
            return
        x = next(it, _end)
        if x is _end:
            return
        seen += 1
        wanted += step
        if stop is not None and wanted > stop:
            wanted = stop
        yield x


def _bad_index(v):
    return v is not None and (not (isInt(v) or isBool(v)) or v < 0)


def islice(iterable, *args):
    n = len(args)
    if n == 0 or n > 3:
        raise TypeError("islice expected from 2 to 4 arguments, got %d" % (n + 1))
    start = 0
    step = 1
    if n == 1:
        stop = args[0]
        if _bad_index(stop):
            raise ValueError("Stop argument for islice() must be None or an integer: 0 <= x <= sys.maxsize.")
    else:
        stop = args[1]
        if args[0] is not None:
            start = args[0]
        if _bad_index(stop):
            raise ValueError("Stop argument for islice() must be None or an integer: 0 <= x <= sys.maxsize.")
        if _bad_index(start):
            raise ValueError("Indices for islice() must be None or an integer: 0 <= x <= sys.maxsize.")
        if n == 3 and args[2] is not None:
            step = args[2]
            if _bad_index(step) or step == 0:
                raise ValueError("Step for islice() must be a positive integer or None.")
    return _islice(iter(iterable), start, stop, step)


def _accumulate(it, func, total):
    if total is None:
        total = next(it, _end)
        if total is _end:
            return
    yield total
    if func is None:
        for x in it:
            total = total + x
            yield total
    else:
        for x in it:
            total = func(total, x)
            yield total


def accumulate(iterable, func=None, **kw):
    initial = None
    for name, value in kw.items():
        if name != "initial":
            raise TypeError("accumulate() got an unexpected keyword argument '%s'" % name)
        initial = value
    return _accumulate(iter(iterable), func, initial)


def _product(pools):
    n = len(pools)
    for p in pools:
        if len(p) == 0:
            return
    at = [0] * n
    row = [p[0] for p in pools]
    while True:
        yield (*row,)
        i = n - 1
        while i >= 0:
            at[i] += 1
            if at[i] < len(pools[i]):
                row[i] = pools[i][at[i]]
                break
            at[i] = 0
            row[i] = pools[i][0]
            i -= 1
        if i < 0:
            return


def product(*iterables, **kw):
    times = 1
    for name, value in kw.items():
        if name != "repeat":
            raise TypeError("product() got an unexpected keyword argument '%s'" % name)
        times = value
    _need_int(times)
    if times < 0:
        raise ValueError("repeat argument cannot be negative")
    pools = [list(p) for p in iterables]
    return _product(pools * times)


def _permutations(pool, r):
    n = len(pool)
    if r > n:
        return
    order = list(range(n))
    left = [n - i for i in range(r)]
    yield tuple([pool[i] for i in range(r)])
    while True:
        i = r - 1
        while i >= 0:
            left[i] -= 1
            if left[i] == 0:
                # position i has used every value: put them back in order
                moved = order[i]
                for k in range(i, n - 1):
                    order[k] = order[k + 1]
                order[n - 1] = moved
                left[i] = n - i
                i -= 1
            else:
                j = n - left[i]
                held = order[i]
                order[i] = order[j]
                order[j] = held
                yield tuple([pool[order[k]] for k in range(r)])
                break
        if i < 0:
            return


def permutations(iterable, r=None):
    pool = list(iterable)
    if r is None:
        r = len(pool)
    _need_int(r)
    if r < 0:
        raise ValueError("r must be non-negative")
    return _permutations(pool, r)


def _combinations(pool, r):
    n = len(pool)
    if r > n:
        return
    at = list(range(r))
    while True:
        yield tuple([pool[i] for i in at])
        i = r - 1
        while i >= 0 and at[i] == i + n - r:
            i -= 1
        if i < 0:
            return
        at[i] += 1
        for j in range(i + 1, r):
            at[j] = at[j - 1] + 1


def combinations(iterable, r):
    pool = list(iterable)
    _need_int(r)
    if r < 0:
        raise ValueError("r must be non-negative")
    return _combinations(pool, r)


def _with_replacement(pool, r):
    n = len(pool)
    if n == 0 and r > 0:
        return
    at = [0] * r
    while True:
        yield tuple([pool[i] for i in at])
        i = r - 1
        while i >= 0 and at[i] == n - 1:
            i -= 1
        if i < 0:
            return
        v = at[i] + 1
        for j in range(i, r):
            at[j] = v


def combinations_with_replacement(iterable, r):
    pool = list(iterable)
    _need_int(r)
    if r < 0:
        raise ValueError("r must be non-negative")
    return _with_replacement(pool, r)


class _Groups:
    def __init__(self, it, keyfunc):
        self.it = it
        self.keyfunc = keyfunc
        self.value = _end       # read but not yet given out
        self.current = _end     # its key
        self.group = 0          # number of the live group

    def step(self):
        v = next(self.it, _end)
        if v is _end:
            return False
        f = self.keyfunc
        self.current = v if f is None else f(v)
        self.value = v
        return True


def _group(state, key, number):
    while state.group == number:
        if state.value is _end:
            if not state.step():
                return
        if not (state.current is key or state.current == key):
            return
        v = state.value
        state.value = _end
        yield v


def _groupby(state):
    last = _end
    while True:
        state.group += 1        # the previous group is over
        while state.current is _end or (last is not _end and (state.current is last or state.current == last)):
            if not state.step():
                return
        last = state.current
        yield (last, _group(state, last, state.group))


def groupby(iterable, key=None):
    return _groupby(_Groups(iter(iterable), key))


def _zip_longest(its, fill):
    n = len(its)
    alive = n
    while alive:
        row = []
        for i in range(n):
            it = its[i]
            if it is None:
                v = fill
            else:
                v = next(it, _end)
                if v is _end:
                    alive -= 1
                    if alive == 0:
                        return
                    its[i] = None
                    v = fill
            row.append(v)
        yield (*row,)


def zip_longest(*iterables, **kw):
    fill = None
    for name, value in kw.items():
        if name != "fillvalue":
            raise TypeError("zip_longest() got an unexpected keyword argument '%s'" % name)
        fill = value
    return _zip_longest([iter(x) for x in iterables], fill)


def _starmap(function, it):
    for args in it:
        if not isArray(args):
            args = list(args)
        yield function(*args)


def starmap(function, iterable):
    return _starmap(function, iter(iterable))


def _takewhile(predicate, it):
    for x in it:
        if not predicate(x):
            return
        yield x


def takewhile(predicate, iterable):
    return _takewhile(predicate, iter(iterable))


def _dropwhile(predicate, it):
    dropping = True
    for x in it:
        if dropping:
            if predicate(x):
                continue
            dropping = False
        yield x


def dropwhile(predicate, iterable):
    return _dropwhile(predicate, iter(iterable))


def _filterfalse(function, it):
    for x in it:
        if function is None:
            if not x:
                yield x
        elif not function(x):
            yield x


def filterfalse(function, iterable):
    return _filterfalse(function, iter(iterable))


def _pairwise(it):
    a = next(it, _end)
    if a is _end:
        return
    for b in it:
        yield (a, b)
        a = b


def pairwise(iterable):
    return _pairwise(iter(iterable))


def _batched(it, n):
    while True:
        batch = []
        for x in it:
            batch.append(x)
            if len(batch) == n:
                break
        size = len(batch)
        if size == 0:
            return
        yield (*batch,)
        if size < n:
            return


def batched(iterable, n):
    _need_int(n)
    if n < 1:
        raise ValueError("n must be at least one")
    return _batched(iter(iterable), n)


def _tee(it, node):
    # node is [filled, value, next node], shared by the branches
    while True:
        if not node[0]:
            v = next(it, _end)
            if v is _end:
                return
            if not node[0]:
                node[1] = v
                node[2] = [False, None, None]
                node[0] = True
        yield node[1]
        node = node[2]


def tee(iterable, n=2):
    _need_int(n)
    if n < 0:
        raise ValueError("n must be >= 0")
    it = iter(iterable)
    first = [False, None, None]
    return [_tee(it, first) for i in range(n)]


def _compress(data, selectors):
    while True:
        d = next(data, _end)
        if d is _end:
            return
        s = next(selectors, _end)
        if s is _end:
            return
        if s:
            yield d


def compress(data, selectors):
    return _compress(iter(data), iter(selectors))
