# J24, Images freed by the GC (zen built with -DZEN_MODULE_IMAGE=ON). Not in
# run_tests.sh: the plain zen has no image module.
# Run: zen tests/modules/image_gc.py [out_dir]
import image
import os

out = args[0] if len(args) > 0 else "tmp"
if not os.isdir(out):
    os.mkdir(out)
PNG = out + "/gc.png"
BMP = out + "/gc.bmp"


class Holder:
    cache = None

    def __init__(self, im):
        self.im = im


def maker(i):
    im = image.new(8, 8, 0x010101 * (i % 200))
    def pixel():
        return im.get(0, 0)
    return pixel


kept = []
table = {}
for i in range(1500):
    f = maker(i)
    h = Holder(image.new(4, 4, i + 1))
    Holder.cache = h
    tmp = image.new(16, 16).resize(32, 32).crop(0, 0, 8, 8).copy().rotate90()
    if i % 50 == 0:
        kept.append([i, f])
        table[i] = h
    if i % 300 == 299:
        kept.pop(len(kept) // 2)
        del table[i - 299]

assert len(kept) == 25 and len(table) == 25
for i, f in kept:
    assert (f() or 0) == 0x010101 * (i % 200)
for i in table:
    assert table[i].im.get(3, 3) == i + 1

for i in range(100):
    im = image.new(5, 5, 0xff0000 + i)
    im.save(PNG)
    im.save(BMP)
    assert image.open(PNG).get(0, 0) == 0xff0000 + i
    assert image.open(BMP).get(4, 4) == 0xff0000 + i

bad = 0
for i in range(200):
    try:
        image.open(out + "/not_there.png")
    except OSError:
        bad += 1
assert bad == 200

os.remove(PNG)
os.remove(BMP)
kept = None
table = None
Holder.cache = None
collect()
print("image gc: ok")
