# The image module (zen built with -DZEN_MODULE_IMAGE=ON). Not in run_tests.sh:
# the plain zen has no image module. Run: zen tests/modules/image_module.py [out_dir]
import image
import os

out = args[0] if len(args) > 0 else "tmp"
if not os.isdir(out):
    os.mkdir(out)

checks = 0


def check(cond, what):
    global checks
    checks += 1
    if not cond:
        print("FAIL:", what)
        os.exit(1)


def raises(kind, fn, what):
    try:
        fn()
    except kind:
        check(True, what)
        return
    check(False, what + " (no error)")


# ---- colours: 0xRRGGBB opaque, 0xAARRGGBB, "#rrggbb", "#rrggbbaa", None transparent ----
im = image.new(4, 3)
check(im.width() == 4 and im.height() == 3, "size")
check(im.get(0, 0) == None, "new is transparent")
im.fill(0x112233)
check(im.get(3, 2) == 0x112233, "fill opaque comes back as 0xRRGGBB")
im.set(1, 1, "#ff000080")
check(im.get(1, 1) == 0x80ff0000, "#rrggbbaa")
im.set(2, 1, "#00ff00")
check(im.get(2, 1) == 0x00ff00, "#rrggbb")
im.set(3, 1, None)
check(im.get(3, 1) == None, "None is transparent")
check(im.get(-1, 0) == None and im.get(4, 0) == None, "outside reads None")
check(image.rgba(1, 2, 3) == 0x010203, "rgba opaque")
check(image.rgba(1, 2, 3, 0) == None, "rgba alpha 0")
check(image.rgba(1, 2, 3, 128) == 0x80010203, "rgba alpha")
check(image.new(2, 2, 0xabcdef).get(1, 1) == 0xabcdef, "new with color")
check(image.new(width=2, height=5).height() == 5, "keywords")

# ---- drawing ----
im = image.new(10, 10)
im.rect(1, 1, 3, 2, 0xff0000)
check(im.get(1, 1) == 0xff0000 and im.get(3, 2) == 0xff0000 and im.get(4, 2) == None and im.get(1, 3) == None, "rect fill")
im.rect(5, 5, 4, 4, color=0x00ff00, fill=False)
check(im.get(5, 5) == 0x00ff00 and im.get(8, 8) == 0x00ff00 and im.get(6, 6) == None, "rect outline")
im.line(0, 9, 9, 9, 0x0000ff)
check(im.get(0, 9) == 0x0000ff and im.get(9, 9) == 0x0000ff, "line")
c = image.new(9, 9)
c.circle(4, 4, 3, 0xffffff)
check(c.get(4, 4) == 0xffffff and c.get(4, 1) == 0xffffff and c.get(0, 0) == None, "circle")
c.triangle(0, 0, 8, 0, 0, 8, color=0x123456)
check(c.get(1, 1) == 0x123456 and c.get(8, 8) == None, "triangle")

# alpha blend onto an opaque pixel
b = image.new(1, 1, 0x0000ff)
b.set(0, 0, 0x80ff0000, blend="alpha")
p = b.get(0, 0)
check(p >= 0 and p <= 0xffffff, "blend onto opaque stays opaque")
check(abs(((p >> 16) & 255) - 128) <= 1 and abs((p & 255) - 127) <= 1, "blend 50%")
# onto a transparent image the background stays transparent (it used to come out opaque, darkened)
t = image.new(2, 1)
t.set(0, 0, 0x80ff0000, blend="alpha")
check(t.get(0, 0) == 0x80ff0000 and t.get(1, 0) == None, "blend onto transparent keeps the alpha")
t.set(0, 0, 0x80ff0000, blend="alpha")
check(t.get(0, 0) == 0xc0ff0000, "blend onto translucent: alpha a + b*(1-a)")
sprite = image.new(2, 2, 0x80ffffff)
canvas = image.new(4, 4)
canvas.blit(sprite, 1, 1)
check(canvas.get(1, 1) == 0x80ffffff and canvas.get(0, 0) == None, "blit onto transparent keeps the alpha")

# ---- blit and paste ----
src = image.new(2, 2)
src.set(0, 0, 0xff0000)
src.set(1, 1, 0x00ff00)
dst = image.new(4, 4, 0xffffff)
dst.blit(src, 1, 1)
check(dst.get(1, 1) == 0xff0000 and dst.get(2, 1) == 0xffffff and dst.get(2, 2) == 0x00ff00, "blit keeps what is under transparent")
big = image.new(4, 4)
big.blit(src, 0, 0, w=4, h=4)
check(big.get(1, 1) == 0xff0000 and big.get(2, 2) == 0x00ff00 and big.get(3, 0) == None, "blit scaled nearest")
dst.paste(src, 1, 1)
check(dst.get(2, 1) == None, "paste overwrites with transparent")
part = image.new(3, 3, 0x111111)
part.blit(part, 1, 1)
check(part.get(2, 2) == 0x111111, "blit onto itself")

# ---- new images: crop, pad, trim, resize, flip, rotate ----
im = image.new(6, 4)
im.set(2, 1, 0xff0000)
im.set(4, 2, 0x00ff00)
check(im.bbox() == [2, 1, 3, 2], "bbox")
t = im.trim()
check(t.width() == 3 and t.height() == 2 and t.get(0, 0) == 0xff0000 and t.get(2, 1) == 0x00ff00, "trim")
check(image.new(3, 3).trim() == None and image.new(3, 3).bbox() == None, "trim of nothing")
cr = im.crop(4, 2, 10, 10)
check(cr.width() == 2 and cr.height() == 2 and cr.get(0, 0) == 0x00ff00, "crop clips to the image")
ex = im.crop(4, 2, 4, 4, extend=True, color=0x0000ff)
check(ex.width() == 4 and ex.get(0, 0) == 0x00ff00 and ex.get(3, 3) == 0x0000ff, "crop extend")
raises(ValueError, lambda: im.crop(10, 10, 2, 2), "crop outside")
pd = im.pad(1)
check(pd.width() == 8 and pd.height() == 6 and pd.get(3, 2) == 0xff0000, "pad")
pd = im.pad(1, 2, 3, 4, 0x000001)
check(pd.width() == 10 and pd.height() == 10 and pd.get(0, 0) == 0x000001 and pd.get(3, 3) == 0xff0000, "pad sides")
check(im.width() == 6 and im.get(2, 1) == 0xff0000, "the source does not change")

r = im.resize(12, 8)
check(r.width() == 12 and r.get(4, 2) == 0xff0000 and r.get(5, 3) == 0xff0000 and r.get(6, 2) == None, "resize nearest")
r = im.resize(3, 2, scale="bilinear")
check(r.width() == 3 and r.height() == 2, "resize bilinear")
raises(ValueError, lambda: im.resize(4, 4, scale="cubic"), "resize unknown scale")
fh = im.flip()
check(fh.get(3, 1) == 0xff0000, "flip h")
fv = im.flip("v")
check(fv.get(2, 2) == 0xff0000, "flip v")
q = image.new(3, 2)
q.set(0, 0, 0xff0000)
r1 = q.rotate90()
check(r1.width() == 2 and r1.height() == 3 and r1.get(1, 0) == 0xff0000, "rotate90 clockwise")
r3 = q.rotate90(-1)
check(r3.get(0, 2) == 0xff0000, "rotate90 counter-clockwise")
check(q.copy().get(0, 0) == 0xff0000, "copy")

# ---- colour in place ----
im = image.new(4, 1)
im.putdata([0xff0000, 0xff0000, 0x00ff00, None])
check(im.getdata() == [0xff0000, 0xff0000, 0x00ff00, None], "getdata / putdata")
raises(ValueError, lambda: im.putdata([1, 2]), "putdata wrong length")
check(im.count_colors() == 3, "count_colors")
check(im.palette() == [0xff0000, 0x00ff00, None], "palette in order of first sight")
check(im.palette(max=1) == [0xff0000], "palette max")
check(im.replace(0xff0000, 0x0000ff) == 2 and im.get(1, 0) == 0x0000ff, "replace")
check(im.replace(0x0000fe, 0x111111, tolerance=1) == 2, "replace with tolerance")
check(im.color_key(0x00ff00) == 1 and im.get(2, 0) == None, "color_key")
im = image.new(2, 1, 0xffffff)
im.tint(0x80ff8000)
check(im.get(0, 0) == 0x80ff8000, "tint")
o = image.new(5, 5)
o.set(2, 2, 0xffffff)
o.outline(0x000000)
check(o.get(2, 1) == 0x000000 and o.get(1, 1) == None, "outline")
o.outline(0x000001, thickness=1, diagonals=True)
check(o.get(1, 1) == 0x000001, "outline diagonals")
fa = image.new(3, 1)
fa.set(0, 0, 0xff0000)
fa.fix_alpha_edges()
check(fa.getdata()[2] == None, "fix_alpha_edges keeps alpha")

# ---- filters: new images, same size ----
flat = image.new(4, 4, 0x808080)
for name, f in [("blur", flat.blur(1)), ("gaussian_blur", flat.gaussian_blur(1.5)), ("sharpen", flat.sharpen()),
                ("emboss", flat.emboss()), ("edge", flat.edge()), ("heightmap", flat.heightmap()),
                ("normal_map", flat.normal_map(2.0))]:
    check(f.width() == 4 and f.height() == 4, name + " size")
check(flat.blur(2).get(1, 1) == 0x808080, "blur of flat is flat")
check(flat.normal_map().get(1, 1) == 0x8080ff, "normal map of flat points up")
check(flat.edge().get(1, 1) == 0x000000, "edge of flat is black")

# ---- files ----
im = image.new(5, 3)
im.set(0, 0, 0xff0000)
im.set(4, 2, 0x8000ff00)
im.set(2, 1, "#01020304")
path = out + "/round.png"
im.save(path)
back = image.open(path)
check(back.getdata() == im.getdata(), "png round trip keeps every pixel")
opaque = image.new(3, 2, 0x336699)
opaque.save(out + "/round.bmp")
check(image.open(out + "/round.bmp").getdata() == opaque.getdata(), "bmp round trip")
raises(ValueError, lambda: im.save(out + "/x.jpg"), "save: unknown extension")
raises(OSError, lambda: image.open(out + "/missing.png"), "open: missing file")
raises(OSError, lambda: im.save(out + "/no/such/dir/x.png"), "save: no such directory")

# ---- argument errors ----
raises(ValueError, lambda: image.new(0, 4), "new: zero size")
raises(ValueError, lambda: image.new(20000, 4), "new: too wide")
raises(TypeError, lambda: im.rect(0, 0, 1, 1, colour=1), "unknown keyword")
raises(TypeError, lambda: im.rect(0, 0, 1), "missing argument")
raises(ValueError, lambda: im.fill("#12"), "bad color")
raises(ValueError, lambda: im.fill(-1), "negative color")
raises(TypeError, lambda: im.blit(3), "blit needs an Image")
raises(ValueError, lambda: im.set(0, 0, 1, blend="add"), "unknown blend")
raises(Exception, lambda: image.Image(), "Image is made by new and open only")

print("image module:", checks, "checks passed")
