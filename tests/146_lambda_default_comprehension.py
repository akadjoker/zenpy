# A callback built in a comprehension keeps its own value (`lambda i=i:`).
def make_adders():
    return [lambda x, i=i: x + i for i in range(3)]

def make_scaled():
    return [lambda k=i * 2: k for i in range(3)]

def make_names(names):
    return {n: (lambda greeting="hi", who=n: greeting + " " + who) for n in names}

def make_loop():
    fs = []
    for i in range(3):
        fs.append(lambda i=i: i * 10)
    return fs

print([f(10) for f in make_adders()])
print([f() for f in make_scaled()])
handlers = make_names(["a", "b"])
print(handlers["a"](), handlers["b"]("yo"))
print([f() for f in make_loop()])

top = [lambda x, j=j: x * j for j in range(4)]
print([f(2) for f in top])
pairs = [(lambda a=a, b=b: a + b) for a in range(2) for b in range(2)]
print([p() for p in pairs])
late = [lambda: m for m in range(3)]
print([f() for f in late])
gen = list(lambda v=v: v for v in "xyz")
print([g() for g in gen])
