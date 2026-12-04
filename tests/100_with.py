# with: __enter__ / __exit__, files from open(), return, break, continue and exceptions in the block
import os

class M:
    def __init__(self, name, log):
        self.name = name
        self.log = log
    def __enter__(self):
        self.log.append('enter ' + self.name)
        return self
    def __exit__(self, a, b, c):
        self.log.append('exit ' + self.name)

log = []
with M('a', log) as m:
    log.append('body ' + m.name)
assert log == ['enter a', 'body a', 'exit a']
assert m.name == 'a'                      # the name stays after the block, as in Python

log = []
with M('b', log):                          # no `as`
    log.append('body')
assert log == ['enter b', 'body', 'exit b']

# return inside the block runs __exit__ first
def g(log):
    with M('c', log) as m:
        return m.name + '!'
log = []
assert g(log) == 'c!' and log == ['enter c', 'exit c']

# an exception runs __exit__ and goes on
log = []
try:
    with M('d', log):
        raise ValueError("boom")
    assert False, "must not get here"
except ValueError as e:
    assert str(e) == "boom"
assert log == ['enter d', 'exit d']

# break and continue
log = []
for i in range(3):
    with M('e%d' % i, log):
        if i == 1:
            continue
        if i == 2:
            break
assert log == ['enter e0', 'exit e0', 'enter e1', 'exit e1', 'enter e2', 'exit e2']

# several items: left to right in, right to left out
log = []
with M('x', log) as x, M('y', log) as y:
    log.append('in ' + x.name + y.name)
assert log == ['enter x', 'enter y', 'in xy', 'exit y', 'exit x']

# nested, and in a function with a local name
def nested(log):
    with M('p', log) as p:
        with M('q', log) as q:
            log.append(p.name + q.name)
    return p.name
log = []
assert nested(log) == 'p' and log == ['enter p', 'enter q', 'pq', 'exit q', 'exit p']

# the case of the report: a file written under `with`, closed at the end
path = os.getcwd() + '/tmp_with_test.txt'
with open(path, 'w') as f:
    f.write('hello')
closed = False
try:
    f.write('more')
except Exception:
    closed = True
assert closed, "the file must be closed after the with"
with open(path) as r:
    assert r.read() == 'hello'
os.remove(path)

def write_in_function(p):
    with open(p, 'w') as fh:
        fh.write('x')
    return fh
write_in_function(path)
os.remove(path)

# the methods are also there to call by hand
assert callable(open(path, 'w').__enter__)
os.remove(path)
print("with OK")
