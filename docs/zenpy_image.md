# Zen `image` Library Reference

`import image` draws, loads, edits and saves PNG and BMP images, with no window. It is a thin
layer over the `Framebuffer` of [zen_plataform](https://github.com/akadjoker/zen_plataform)
(`platform_image`: the software raster, PNG and the image operations, all in C).

It is **off by default**, because it needs zen_plataform's sources:

```sh
cmake -B build -DZEN_MODULE_IMAGE=ON -DZEN_PLATFORM_DIR=/path/to/zen_plataform
cmake --build build --target zen
./bin/zen tests/modules/image_module.py out
```

`ZEN_PLATFORM_DIR` defaults to `../zen_plataform` next to this repository. A host that already
adds zen_plataform (its static `platform` links the same `platform_image`) gets it from there.
The `zen` command line registers the module when it is built in; another host calls
`vm.register_lib(&zen_lib_image)`.

```python
import image

im = image.new(32, 32)                       # transparent
im.circle(16, 16, 10, 0xcc8844)
im.outline(0x221100)
big = im.resize(128, 128)                    # a new image; im is unchanged
big.save("ball.png")

sheet = image.open("tiles.png")
grass = sheet.crop(0, 0, 16, 16)
print(sheet.palette(max=16))
```

## Colours

| Written as | Means |
|------------|-------|
| `0xRRGGBB` (up to `0xffffff`) | opaque |
| `0xAARRGGBB` (above `0xffffff`) | with alpha |
| `"#rrggbb"`, `"#rrggbbaa"` | the same as text |
| `None` | transparent |

Colours come back the same way: `None` for alpha 0, `0xRRGGBB` for alpha 255, `0xAARRGGBB`
otherwise. So `0x00ff0000` is opaque red (it is not above `0xffffff`); write transparent as
`None` and half-transparent red as `0x80ff0000`. `image.rgba(r, g, b, a=255)` builds one.

## Module

| Function | Notes |
|----------|-------|
| `new(width, height, color=None)` | each side 1..16384, at most 64 Mpx |
| `open(path)` | PNG (any bit depth or colour type) or BMP, by the file's bytes; `OSError` if it cannot |
| `rgba(r, g, b, a=255)` | a colour as above |
| `Image` | the class; images come only from `new`, `open` and the methods below |

## Image methods

Arguments go by position or by name (`im.rect(0, 0, 8, 8, color=0xff0000, fill=False)`).
Coordinates are pixels, `x` to the right and `y` down; drawing past the edges is clipped.

**Read**

| Method | Returns |
|--------|---------|
| `width()`, `height()` | |
| `get(x, y)` | the colour, `None` outside |
| `getdata()` | every pixel, row by row, as a list of colours |
| `bbox(alpha=0)` | `[x, y, w, h]` of the pixels with alpha above `alpha`, `None` if none |
| `count_colors()` | distinct colours (all transparent pixels count as one) |
| `palette(max=256)` | the colours in order of first sight, rows top to bottom |

**Draw and edit in place** (return `None` unless noted). `blend` is `"none"` (overwrite, the
default) or `"alpha"` (source-over in straight alpha: an opaque destination stays opaque, a
transparent one takes the source as it is, so a sprite drawn on `image.new(w, h)` keeps its
transparent background).

| Method | Notes |
|--------|-------|
| `set(x, y, color, blend="none")` | |
| `putdata(colors)` | a list of `width * height` colours, row by row |
| `fill(color=None)` | the whole image |
| `line(x0, y0, x1, y1, color, blend)` | |
| `rect(x, y, w, h, color, fill=True, radius=0, blend)` | `radius` rounds the corners |
| `circle(cx, cy, radius, color, fill=True, blend)` | |
| `triangle(x0, y0, x1, y1, x2, y2, color, blend)` | filled |
| `blit(image, x=0, y=0, w, h, sx=0, sy=0, sw, sh, blend="alpha", scale="nearest")` | draws `image`'s rectangle `sx, sy, sw, sh` (all of it by default) at `x, y`, scaled to `w x h` (its own size by default); `scale` is `"nearest"` or `"bilinear"` |
| `paste(image, x=0, y=0, sx=0, sy=0, sw, sh)` | copies pixels over, transparent ones too, no scaling |
| `tint(color)` | multiplies every channel by the colour's |
| `replace(old, new, tolerance=0)` | returns how many; alpha is compared too |
| `color_key(color, tolerance=0)` | visible pixels of that RGB become transparent; returns how many |
| `outline(color, thickness=1, diagonals=False)` | paints the transparent pixels next to visible ones; the image does not grow, `pad` it first |
| `fix_alpha_edges(alpha=0, radius=0)` | gives transparent pixels the colour of the nearest visible one (alpha untouched), so scaling and blurring do not make dark fringes; `radius=0` is the whole image |

A tolerance is the largest difference allowed in any one channel, 0..255.

**New images** (the image itself does not change)

| Method | Notes |
|--------|-------|
| `copy()` | |
| `crop(x, y, w, h, extend=False, color=None)` | the part inside the image (`ValueError` if none); `extend=True` gives exactly `w x h`, `color` outside |
| `pad(left, top=left, right=left, bottom=top, color=None)` | a bigger canvas; `pad(1)` adds one pixel all round |
| `trim(alpha=0)` | cropped to `bbox(alpha)`; `None` if nothing is visible |
| `resize(w, h, scale="nearest")` | `"bilinear"` mixes in premultiplied alpha |
| `flip(axis="h")` | `"h"` mirrors left-right, `"v"` top-bottom |
| `rotate90(turns=1)` | quarter turns clockwise, negative counter-clockwise |
| `blur(radius=1)` | box blur |
| `gaussian_blur(sigma=1.0)` | sigma as Pillow's `GaussianBlur` radius |
| `sharpen()`, `emboss()` | 3x3 on the colour, alpha kept |
| `heightmap()` | luma times alpha, opaque grey |
| `edge()` | Sobel magnitude of that height |
| `normal_map(strength=1.0)` | OpenGL convention (green up, flat is `0x8080ff`) |

**Files**

| Method | Notes |
|--------|-------|
| `save(path)` | `.png` (RGBA, compressed) or `.bmp`, by the name; `OSError` if it cannot write |

## Errors

Wrong arguments raise `TypeError` (wrong type, unknown or missing keyword) or `ValueError`
(out of range, bad colour, unknown mode); files raise `OSError`; all can be caught with `except`.

## Limits

The pixels live outside the script heap, so `set_memory_limit` does not count them: one image
is at most 64 Mpx (256 MB). Pixel loops in a script are slow next to the C operations: prefer
`fill`, `rect`, `blit`, `paste`, `replace` and `putdata` over `set` in a double loop when the
image is large.
