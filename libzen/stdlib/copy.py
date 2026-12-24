# copy: shallow and deep copies. See docs/zenpy_copy.md.
#
# zen keys a dict by the value of a list, so a list cannot be looked up by identity.
# While a deepcopy runs, each source list carries its copy in a mark at its end; the
# marks are taken off before the call returns, and around every __deepcopy__ hook.


class Error(Exception):
    pass


error = Error


class _Mark:
    def __init__(self, copy):
        self.copy = copy


class _Memo:
    def __init__(self):
        self.lists = []         # source lists seen
        self.marks = []         # their marks, in the same order
        self.seen = {}          # dicts, sets and instances, by identity
        self.compared = []      # [source, copy] of instances with __eq__ or __hash__
        self.on = False

    def mark(self):
        lists = self.lists
        marks = self.marks
        for i in range(len(lists)):
            lists[i].append(marks[i])
        self.on = True

    def unmark(self):
        if self.on:
            self.on = False
            for a in self.lists:
                a.pop()


def _typename(x):
    t = type(x)
    return t if isString(t) else t.__name__


def _walk_list(x, memo):
    if x:
        last = x[-1]
        if isinstance(last, _Mark):
            return last.copy
    new = x[:]
    mark = _Mark(new)
    x.append(mark)
    memo.lists.append(x)
    memo.marks.append(mark)
    i = 0
    for v in new:
        if not (isNumber(v) or isString(v) or v is None):
            new[i] = _walk(v, memo)
        i += 1
    return new


def _walk_dict(x, memo):
    new = memo.seen.get(x)
    if new is not None:
        return new
    new = {}
    memo.seen[x] = new
    for k, v in x.items():
        if not (isString(k) or isNumber(k)):
            k = _walk(k, memo)
        if not (isNumber(v) or isString(v) or v is None):
            v = _walk(v, memo)
        new[k] = v
    return new


def _walk_set(x, memo):
    new = memo.seen.get(x)
    if new is not None:
        return new
    new = set()
    memo.seen[x] = new
    for v in x:
        if not (isNumber(v) or isString(v) or v is None):
            v = _walk(v, memo)
        new.add(v)
    return new


def _fields(x, cls):
    names = []
    for name in dir(x):
        if hasattr(cls, name) and isFunction(getattr(cls, name)):
            continue            # a method
        names.append(name)
    return names


def _blank(x, cls):
    # Python does not call __init__ to copy. zen can only build an instance by calling the
    # class, which is safe for a class without __init__ only.
    if hasattr(cls, "__init__"):
        raise TypeError("cannot copy '%s' object: zen cannot build one without calling __init__, "
                        "define __copy__ / __deepcopy__" % cls.__name__)
    names = _fields(x, cls)
    if not names:
        raise TypeError("cannot copy '%s' object" % cls.__name__)
    return [cls(), names]


def _walk_instance(x, memo):
    cls = type(x)
    by_value = hasattr(cls, "__eq__") or hasattr(cls, "__hash__")
    if by_value:
        for pair in memo.compared:
            if pair[0] is x:
                return pair[1]
    else:
        new = memo.seen.get(x)
        if new is not None:
            return new
    if hasattr(x, "__deepcopy__"):
        memo.unmark()           # user code must see its lists as they are
        new = x.__deepcopy__(memo)
        memo.mark()
        if by_value:
            memo.compared.append([x, new])
        else:
            memo.seen[x] = new
        return new
    made = _blank(x, cls)
    new = made[0]
    if by_value:
        memo.compared.append([x, new])
    else:
        memo.seen[x] = new
    for name in made[1]:
        v = getattr(x, name)
        if not (isNumber(v) or isString(v) or v is None):
            # a class variable that was never assigned stays shared, as in Python
            if not (hasattr(cls, name) and getattr(cls, name) is v):
                v = _walk(v, memo)
        setattr(new, name, v)
    return new


def _walk(x, memo):
    if isArray(x):
        return _walk_list(x, memo)
    if isMap(x):
        return _walk_dict(x, memo)
    if isNumber(x) or isString(x) or isBool(x) or x is None or isFunction(x):
        return x
    if isinstance(x, set):
        return _walk_set(x, memo)
    t = type(x)
    if not isString(t):
        return _walk_instance(x, memo)
    if t == "type" or t == "function" or t == "range" or t == "Vec2" or t == "Vec3":
        return x
    raise TypeError("cannot pickle '%s' object" % t)


def deepcopy(x, memo=None):
    if isNumber(x) or isString(x) or x is None:
        return x
    if type(memo) is not _Memo:
        memo = _Memo()
    was_on = memo.on
    if not was_on:
        memo.mark()
    try:
        result = _walk(x, memo)
    finally:
        if not was_on:
            memo.unmark()
    return result


def copy(x):
    if isArray(x):
        return x[:]
    if isMap(x):
        return dict(x)
    if isNumber(x) or isString(x) or isBool(x) or x is None or isFunction(x):
        return x
    if isinstance(x, set):
        return set(x)
    t = type(x)
    if isString(t):
        if t == "type" or t == "function" or t == "range" or t == "Vec2" or t == "Vec3":
            return x
        raise TypeError("cannot pickle '%s' object" % t)
    if hasattr(x, "__copy__"):
        return x.__copy__()
    made = _blank(x, t)
    new = made[0]
    for name in made[1]:
        setattr(new, name, getattr(x, name))
    return new
