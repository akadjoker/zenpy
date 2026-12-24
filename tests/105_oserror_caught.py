# A file or directory that cannot be opened raises FileNotFoundError / OSError, as in
# Python, so `except OSError as e:` catches it and the run goes on with its variables intact.
import io
import os

class Img:
    def height(self):
        return 5

img = Img()
hits = 0

# open(), missing file
try:
    f = open("/nonexistent_zz/none.txt")
    assert False
except OSError as e:
    hits += 1
    assert str(e) == "[Errno %d] No such file or directory: '/nonexistent_zz/none.txt'" % e.errno  # 2; 44 on wasm
    assert isinstance(e, OSError)
assert img.height() == 5

# the narrower class too
try:
    open("/nonexistent_zz/none.txt")
    assert False
except FileNotFoundError as e:
    hits += 1
assert img.height() == 5

# writing where nothing can be created
try:
    open("/nonexistent_zz/none.txt", "w")
    assert False
except OSError as e:
    hits += 1

# io.* and os.*
for call in [lambda: io.read("/nonexistent_zz/a"), lambda: io.readlines("/nonexistent_zz/a"),
             lambda: os.listdir("/nonexistent_zz"), lambda: os.remove("/nonexistent_zz/a")]:
    try:
        call()
        assert False
    except OSError as e:
        hits += 1
assert hits == 7

# inside a function, with the variable used after the handler
def load(path):
    im = Img()
    try:
        data = open(path).read()
    except OSError as err:
        data = None
    return im.height(), data
assert load("/nonexistent_zz/a") == (5, None) or load("/nonexistent_zz/a") == [5, None]

# an exception that is not an OSError still goes past `except OSError`
try:
    try:
        raise ValueError("v")
    except OSError as e:
        assert False
except ValueError as e2:
    pass
print("ok")
