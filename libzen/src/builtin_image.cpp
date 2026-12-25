/* =========================================================
** builtin_image.cpp — image module for Zen (optional: -DZEN_MODULE_IMAGE=ON)
**
** Images with no window, over zen_plataform's Framebuffer (platform_image):
** the software raster (draw_*), PNG/BMP files and the image operations (fb_*).
** A script makes and edits assets from the command line:
**
**   import image
**   im = image.new(32, 32)                  # transparent
**   im.circle(16, 16, 10, 0xcc8844)
**   big = im.resize(64, 64)                 # a new image
**   big.save("out.png")
**   tile = image.open("tile.png").crop(0, 0, 16, 16)
**
** Colours: 0xRRGGBB is opaque, anything above is 0xAARRGGBB, also "#rrggbb"
** and "#rrggbbaa"; None is transparent. get() and the palette give colours
** back the same way (None for alpha 0, 0xRRGGBB for alpha 255).
**
** Drawing and the colour operations change the image and return None (or a
** count); crop, resize, flip, rotate90, trim, the filters and copy return a
** new image and leave this one as it was. The same rule as the Image of the
** animator's scripts.
**
** Arguments go by position or by name: im.rect(0, 0, 8, 8, color=0xff0000).
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"

#include <platform.h>

#include <cctype>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>

namespace zen
{
    namespace
    {
        const int kMaxSide = 16384;
        const int64_t kMaxPixels = int64_t(1) << 26; /* one image: 64 Mpx, 256 MB */

        int fail(VM *vm, const char *format, ...)
        {
            char text[512];
            va_list list;
            va_start(list, format);
            vsnprintf(text, sizeof text, format, list);
            va_end(list);
            vm->runtime_error("%s", text);
            return -1;
        }

        /* ---- the Image class ---- */

        void *image_ctor(VM *, int, Value *)
        {
            return calloc(1, sizeof(Framebuffer));
        }

        void image_dtor(VM *, void *data)
        {
            Framebuffer *fb = (Framebuffer *)data;
            if (!fb)
                return;
            framebuffer_free(fb);
            free(fb);
        }

        /* An Image is told apart by its destructor: it holds in every VM. */
        Framebuffer *image_of(Value v)
        {
            if (!is_instance(v))
                return nullptr;
            ObjInstance *inst = as_instance(v);
            for (ObjClass *k = inst->klass; k; k = k->parent)
                if (k->native_dtor == image_dtor)
                    return (Framebuffer *)inst->native_data;
            return nullptr;
        }

        ObjClass *class_of(Value v)
        {
            if (is_instance(v))
                return as_instance(v)->klass;
            if (is_obj_type(v, OBJ_CLASS))
                return (ObjClass *)v.as.obj;
            return nullptr;
        }

        /* The new image takes fb's pixels (fb is emptied); on failure they are freed. */
        Value wrap(VM *vm, ObjClass *klass, Framebuffer &fb)
        {
            Value v = klass ? vm->make_instance(klass) : val_nil();
            Framebuffer *dst = is_nil(v) ? nullptr : image_of(v);
            if (!dst)
            {
                framebuffer_free(&fb);
                if (!vm->had_error())
                    fail(vm, "MemoryError: image: no memory for a new image");
                return val_nil();
            }
            *dst = fb;
            fb = Framebuffer{};
            return v;
        }

        /* ---- arguments by position or by name ---- */

        bool number(Value v, double &out)
        {
            if (!is_int(v) && !is_float(v))
                return false;
            out = to_number(v);
            return std::isfinite(out);
        }

        bool parse_hex(const char *s, uint32_t &out)
        {
            if (*s == '#')
                s++;
            size_t n = strlen(s);
            if (n != 6 && n != 8)
                return false;
            uint32_t v = 0;
            for (size_t i = 0; i < n; i++)
            {
                char c = s[i];
                int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
                if (d < 0)
                    return false;
                v = v << 4 | (uint32_t)d;
            }
            out = n == 6 ? 0xff000000u | v : (v >> 8) | (v << 24); /* #rrggbbaa */
            return true;
        }

        bool to_color(Value v, uint32_t &out)
        {
            if (is_nil(v))
            {
                out = 0;
                return true;
            }
            if (is_int(v))
            {
                int64_t n = v.as.integer;
                if (n < 0 || n > 0xffffffffLL)
                    return false;
                out = n <= 0xffffff ? 0xff000000u | (uint32_t)n : (uint32_t)n;
                return true;
            }
            return is_string(v) && parse_hex(safe_string_chars(v), out);
        }

        Value from_color(uint32_t c)
        {
            if ((c >> 24) == 0)
                return val_nil();
            return val_int((c >> 24) == 255 ? (int64_t)(c & 0xffffffu) : (int64_t)c);
        }

        const char *kColorHelp = "a color is 0xRRGGBB, 0xAARRGGBB, \"#rrggbb\", \"#rrggbbaa\" or None";

        struct Args
        {
            VM *vm;
            const char *what;
            const char *names[16];
            Value values[16];
            bool given[16];
            int count = 0;
            bool ok = false;

            Args(VM *v, const char *w, std::initializer_list<const char *> list, int required, Value *args, int nargs)
                : vm(v), what(w)
            {
                for (const char *n : list)
                {
                    names[count] = n;
                    given[count] = false;
                    values[count++] = val_nil();
                }
                if (nargs > count)
                {
                    fail(vm, "TypeError: %s takes at most %d arguments, got %d", what, count, nargs);
                    return;
                }
                for (int i = 0; i < nargs; i++)
                {
                    values[i] = args[i];
                    given[i] = true;
                }
                ObjMap *kw = vm->kwargs();
                if (kw && map_count(kw) > 0)
                {
                    GC *gc = &vm->get_gc();
                    ObjArray *keys = new_array(gc);
                    Ref keep(*vm, val_obj((Obj *)keys));
                    map_keys(gc, kw, keys);
                    for (int k = 0; k < arr_count(keys); k++)
                    {
                        const char *key = is_string(keys->data[k]) ? safe_string_chars(keys->data[k]) : "?";
                        int found = -1;
                        for (int i = 0; i < count; i++)
                            if (!strcmp(names[i], key))
                                found = i;
                        if (found < 0)
                        {
                            fail(vm, "TypeError: %s: unknown argument '%s'", what, key);
                            return;
                        }
                        if (given[found])
                        {
                            fail(vm, "TypeError: %s: argument '%s' given twice", what, key);
                            return;
                        }
                        bool present = false;
                        values[found] = map_get(kw, keys->data[k], &present);
                        given[found] = true;
                    }
                }
                for (int i = 0; i < required; i++)
                    if (!given[i])
                    {
                        fail(vm, "TypeError: %s: missing argument '%s'", what, names[i]);
                        return;
                    }
                ok = true;
            }

            bool has(int i) const { return given[i] && !is_nil(values[i]); }

            bool integer(int i, int &out, int fallback, int lo = -(1 << 24), int hi = 1 << 24)
            {
                out = fallback;
                if (!has(i))
                    return true;
                double d;
                if (!number(values[i], d))
                    return fail(vm, "TypeError: %s: %s must be a number", what, names[i]) > 0;
                if (d < lo || d > hi)
                    return fail(vm, "ValueError: %s: %s must be from %d to %d", what, names[i], lo, hi) > 0;
                out = (int)std::floor(d);
                return true;
            }

            bool real(int i, double &out, double fallback)
            {
                out = fallback;
                if (!has(i))
                    return true;
                if (!number(values[i], out))
                    return fail(vm, "TypeError: %s: %s must be a number", what, names[i]) > 0;
                return true;
            }

            /* None given by name or position is transparent, not "use the default" */
            bool color(int i, uint32_t &out, uint32_t fallback)
            {
                out = fallback;
                if (!given[i])
                    return true;
                if (!to_color(values[i], out))
                    return fail(vm, "ValueError: %s: %s: %s", what, names[i], kColorHelp) > 0;
                return true;
            }

            bool flag(int i, bool &out, bool fallback)
            {
                out = fallback;
                if (!has(i))
                    return true;
                if (!is_bool(values[i]))
                    return fail(vm, "TypeError: %s: %s must be True or False", what, names[i]) > 0;
                out = values[i].as.boolean;
                return true;
            }

            bool text(int i, const char *&out, const char *fallback)
            {
                out = fallback;
                if (!has(i))
                    return true;
                if (!is_string(values[i]))
                    return fail(vm, "TypeError: %s: %s must be a string", what, names[i]) > 0;
                out = safe_string_chars(values[i]);
                return true;
            }

            bool blend(int i, BlendMode &out, BlendMode fallback)
            {
                const char *s;
                if (!text(i, s, fallback == BLEND_ALPHA ? "alpha" : "none"))
                    return false;
                if (!strcmp(s, "alpha"))
                    out = BLEND_ALPHA;
                else if (!strcmp(s, "none"))
                    out = BLEND_NONE;
                else
                    return fail(vm, "ValueError: %s: blend must be \"alpha\" or \"none\"", what) > 0;
                return true;
            }

            bool scale(int i, ScaleMode &out)
            {
                const char *s;
                if (!text(i, s, "nearest"))
                    return false;
                if (!strcmp(s, "nearest"))
                    out = SCALE_NEAREST;
                else if (!strcmp(s, "bilinear"))
                    out = SCALE_BILINEAR;
                else
                    return fail(vm, "ValueError: %s: scale must be \"nearest\" or \"bilinear\"", what) > 0;
                return true;
            }

            Framebuffer *image(int i)
            {
                Framebuffer *fb = image_of(values[i]);
                if (!fb)
                    fail(vm, "TypeError: %s: %s must be an Image", what, names[i]);
                return fb;
            }
        };

        bool check_size(VM *vm, const char *what, int w, int h)
        {
            if (w < 1 || h < 1 || w > kMaxSide || h > kMaxSide || (int64_t)w * h > kMaxPixels)
                return fail(vm, "ValueError: %s: %d x %d: each side must be from 1 to %d and the image at most %lld pixels",
                            what, w, h, kMaxSide, (long long)kMaxPixels) > 0;
            return true;
        }

        Framebuffer *self_of(VM *vm, Value *args, const char *what)
        {
            Framebuffer *fb = image_of(args[-1]);
            if (!fb)
                fail(vm, "TypeError: %s needs an Image", what);
            else if (!fb->pixels)
            {
                fail(vm, "RuntimeError: %s: the image is empty", what);
                return nullptr;
            }
            return fb;
        }

        const char *host_path(VM *vm, const char *path, char *buf, int cap)
        {
            zen_write_out_files(vm);
            const ZenCallbacks &cb = vm->callbacks();
            if (!cb.resolve_path)
                return path;
            const char *out = cb.resolve_path(path, buf, cap, cb.userdata);
            return out ? out : path;
        }

        bool ends_with(const char *s, const char *ext)
        {
            size_t n = strlen(s), m = strlen(ext);
            if (n < m)
                return false;
            for (size_t i = 0; i < m; i++)
                if (tolower((unsigned char)s[n - m + i]) != ext[i])
                    return false;
            return true;
        }

        /* ---- module functions (bound to the class: args[-1] is the Image class) ---- */

        int img_new(VM *vm, Value *args, int nargs)
        {
            Args a(vm, "image.new", {"width", "height", "color"}, 2, args, nargs);
            int w, h;
            uint32_t c;
            if (!a.ok || !a.integer(0, w, 0) || !a.integer(1, h, 0) || !a.color(2, c, 0) || !check_size(vm, "image.new", w, h))
                return -1;
            Framebuffer fb{};
            if (!framebuffer_alloc(&fb, w, h))
                return fail(vm, "MemoryError: image.new: no memory for %d x %d", w, h);
            if (c)
                draw_clear(&fb, c);
            args[0] = wrap(vm, class_of(args[-1]), fb);
            return vm->had_error() ? -1 : 1;
        }

        int img_open(VM *vm, Value *args, int nargs)
        {
            Args a(vm, "image.open", {"path"}, 1, args, nargs);
            const char *path;
            if (!a.ok || !a.text(0, path, ""))
                return -1;
            char buf[1024];
            path = host_path(vm, path, buf, (int)sizeof(buf));
            Framebuffer fb{};
            if (!framebuffer_load_image(&fb, path))
            {
                const char *why = platform_get_error();
                return fail(vm, "OSError: image.open: cannot read '%s' as PNG or BMP%s%s", path, why && *why ? ": " : "", why ? why : "");
            }
            args[0] = wrap(vm, class_of(args[-1]), fb);
            return vm->had_error() ? -1 : 1;
        }

        int img_rgba(VM *vm, Value *args, int nargs)
        {
            Args a(vm, "image.rgba", {"r", "g", "b", "a"}, 3, args, nargs);
            int c[4];
            for (int i = 0; i < 4; i++)
                if (!a.ok || !a.integer(i, c[i], i == 3 ? 255 : 0, 0, 255))
                    return -1;
            args[0] = from_color((uint32_t)c[3] << 24 | (uint32_t)c[0] << 16 | (uint32_t)c[1] << 8 | (uint32_t)c[2]);
            return 1;
        }

        /* ---- queries ---- */

        int m_width(VM *vm, Value *args, int)
        {
            Framebuffer *fb = self_of(vm, args, "Image.width");
            if (!fb)
                return -1;
            args[0] = val_int(fb->width);
            return 1;
        }

        int m_height(VM *vm, Value *args, int)
        {
            Framebuffer *fb = self_of(vm, args, "Image.height");
            if (!fb)
                return -1;
            args[0] = val_int(fb->height);
            return 1;
        }

        int m_get(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.get");
            Args a(vm, "Image.get", {"x", "y"}, 2, args, nargs);
            int x, y;
            if (!fb || !a.ok || !a.integer(0, x, 0) || !a.integer(1, y, 0))
                return -1;
            args[0] = from_color(draw_get_pixel(fb, x, y));
            return 1;
        }

        int m_set(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.set");
            Args a(vm, "Image.set", {"x", "y", "color", "blend"}, 3, args, nargs);
            int x, y;
            uint32_t c;
            BlendMode b;
            if (!fb || !a.ok || !a.integer(0, x, 0) || !a.integer(1, y, 0) || !a.color(2, c, 0) || !a.blend(3, b, BLEND_NONE))
                return -1;
            draw_pixel(fb, x, y, c, b);
            return 0;
        }

        int m_getdata(VM *vm, Value *args, int)
        {
            Framebuffer *fb = self_of(vm, args, "Image.getdata");
            if (!fb)
                return -1;
            GC *gc = &vm->get_gc();
            ObjArray *list = new_array(gc);
            args[0] = val_obj((Obj *)list); /* rooted in the argument window from here on */
            for (int y = 0; y < fb->height; y++)
                for (int x = 0; x < fb->width; x++)
                    array_push(gc, list, from_color(fb->pixels[(size_t)y * fb->stride + x]));
            return 1;
        }

        int m_putdata(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.putdata");
            Args a(vm, "Image.putdata", {"data"}, 1, args, nargs);
            if (!fb || !a.ok)
                return -1;
            if (!is_array(a.values[0]))
                return fail(vm, "TypeError: Image.putdata: data must be a list of colors, row by row");
            ObjArray *list = as_array(a.values[0]);
            int64_t n = arr_count(list);
            if (n != (int64_t)fb->width * fb->height)
                return fail(vm, "ValueError: Image.putdata: %lld colors for a %d x %d image (%lld)", (long long)n, fb->width,
                            fb->height, (long long)fb->width * fb->height);
            for (int64_t i = 0; i < n; i++)
                if (!to_color(list->data[i], fb->pixels[(size_t)(i / fb->width) * fb->stride + (size_t)(i % fb->width)]))
                    return fail(vm, "ValueError: Image.putdata: item %lld: %s", (long long)i, kColorHelp);
            return 0;
        }

        int m_bbox(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.bbox");
            Args a(vm, "Image.bbox", {"alpha"}, 0, args, nargs);
            int t, x, y, w, h;
            if (!fb || !a.ok || !a.integer(0, t, 0, 0, 255))
                return -1;
            if (!fb_trim_bounds(fb, (uint8_t)t, &x, &y, &w, &h))
            {
                args[0] = val_nil();
                return 1;
            }
            GC *gc = &vm->get_gc();
            ObjArray *list = new_array(gc);
            args[0] = val_obj((Obj *)list);
            array_push(gc, list, val_int(x));
            array_push(gc, list, val_int(y));
            array_push(gc, list, val_int(w));
            array_push(gc, list, val_int(h));
            return 1;
        }

        int m_count_colors(VM *vm, Value *args, int)
        {
            Framebuffer *fb = self_of(vm, args, "Image.count_colors");
            if (!fb)
                return -1;
            size_t n = fb_count_colors(fb, nullptr, 0);
            if (n == 0)
                return fail(vm, "MemoryError: Image.count_colors");
            args[0] = val_int((int64_t)n);
            return 1;
        }

        int m_palette(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.palette");
            Args a(vm, "Image.palette", {"max"}, 0, args, nargs);
            int max;
            if (!fb || !a.ok || !a.integer(0, max, 256, 1, 1 << 24))
                return -1;
            uint32_t *colors = (uint32_t *)malloc(sizeof(uint32_t) * (size_t)max);
            if (!colors)
                return fail(vm, "MemoryError: Image.palette");
            size_t n = fb_count_colors(fb, colors, (size_t)max);
            if (n == 0)
            {
                free(colors);
                return fail(vm, "MemoryError: Image.palette");
            }
            if (n > (size_t)max)
                n = (size_t)max;
            GC *gc = &vm->get_gc();
            ObjArray *list = new_array(gc);
            args[0] = val_obj((Obj *)list);
            for (size_t i = 0; i < n; i++)
                array_push(gc, list, from_color(colors[i]));
            free(colors);
            return 1;
        }

        /* ---- drawing (in place) ---- */

        int m_fill(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.fill");
            Args a(vm, "Image.fill", {"color"}, 0, args, nargs);
            uint32_t c;
            if (!fb || !a.ok || !a.color(0, c, 0))
                return -1;
            draw_clear(fb, c);
            return 0;
        }

        int m_line(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.line");
            Args a(vm, "Image.line", {"x0", "y0", "x1", "y1", "color", "blend"}, 5, args, nargs);
            int p[4];
            uint32_t c;
            BlendMode b;
            if (!fb || !a.ok)
                return -1;
            for (int i = 0; i < 4; i++)
                if (!a.integer(i, p[i], 0))
                    return -1;
            if (!a.color(4, c, 0) || !a.blend(5, b, BLEND_NONE))
                return -1;
            draw_line(fb, p[0], p[1], p[2], p[3], c, b);
            return 0;
        }

        int m_rect(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.rect");
            Args a(vm, "Image.rect", {"x", "y", "w", "h", "color", "fill", "radius", "blend"}, 5, args, nargs);
            int p[4], r;
            uint32_t c;
            bool f;
            BlendMode b;
            if (!fb || !a.ok)
                return -1;
            for (int i = 0; i < 4; i++)
                if (!a.integer(i, p[i], 0))
                    return -1;
            if (!a.color(4, c, 0) || !a.flag(5, f, true) || !a.integer(6, r, 0, 0) || !a.blend(7, b, BLEND_NONE))
                return -1;
            if (f)
                draw_fill_round_rect(fb, p[0], p[1], p[2], p[3], r, c, b);
            else
                draw_round_rect(fb, p[0], p[1], p[2], p[3], r, c, b);
            return 0;
        }

        int m_circle(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.circle");
            Args a(vm, "Image.circle", {"cx", "cy", "radius", "color", "fill", "blend"}, 4, args, nargs);
            int x, y, r;
            uint32_t c;
            bool f;
            BlendMode b;
            if (!fb || !a.ok || !a.integer(0, x, 0) || !a.integer(1, y, 0) || !a.integer(2, r, 0, 0) || !a.color(3, c, 0) ||
                !a.flag(4, f, true) || !a.blend(5, b, BLEND_NONE))
                return -1;
            if (f)
                draw_fill_circle(fb, x, y, r, c, b);
            else
                draw_circle(fb, x, y, r, c, b);
            return 0;
        }

        int m_triangle(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.triangle");
            Args a(vm, "Image.triangle", {"x0", "y0", "x1", "y1", "x2", "y2", "color", "blend"}, 7, args, nargs);
            int p[6];
            uint32_t c;
            BlendMode b;
            if (!fb || !a.ok)
                return -1;
            for (int i = 0; i < 6; i++)
                if (!a.integer(i, p[i], 0))
                    return -1;
            if (!a.color(6, c, 0) || !a.blend(7, b, BLEND_NONE))
                return -1;
            draw_fill_triangle(fb, p[0], p[1], p[2], p[3], p[4], p[5], c, b);
            return 0;
        }

        /* blit(src, x, y, w, h, sx, sy, sw, sh, blend="alpha", scale="nearest"): src's rectangle (all of it by default)
           drawn over this image at x, y, scaled to w x h (its own size by default). */
        int m_blit(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.blit");
            Args a(vm, "Image.blit", {"image", "x", "y", "w", "h", "sx", "sy", "sw", "sh", "blend", "scale"}, 1, args, nargs);
            if (!fb || !a.ok)
                return -1;
            Framebuffer *src = a.image(0);
            if (!src)
                return -1;
            int x, y, w, h, sx, sy, sw, sh;
            BlendMode b;
            ScaleMode s;
            if (!a.integer(5, sx, 0) || !a.integer(6, sy, 0) || !a.integer(7, sw, src->width, 0) || !a.integer(8, sh, src->height, 0) ||
                !a.integer(1, x, 0) || !a.integer(2, y, 0) || !a.integer(3, w, sw, 0) || !a.integer(4, h, sh, 0) ||
                !a.blend(9, b, BLEND_ALPHA) || !a.scale(10, s))
                return -1;
            if (src == fb)
            {
                Framebuffer copy{};
                if (!fb_crop(&copy, fb, 0, 0, fb->width, fb->height))
                    return fail(vm, "MemoryError: Image.blit");
                draw_blit(fb, &copy, sx, sy, sw, sh, x, y, w, h, b, s);
                framebuffer_free(&copy);
            }
            else
                draw_blit(fb, src, sx, sy, sw, sh, x, y, w, h, b, s);
            return 0;
        }

        /* paste(src, x, y, sx, sy, sw, sh): overwrite, no blending, no scaling */
        int m_paste(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.paste");
            Args a(vm, "Image.paste", {"image", "x", "y", "sx", "sy", "sw", "sh"}, 1, args, nargs);
            if (!fb || !a.ok)
                return -1;
            Framebuffer *src = a.image(0);
            int x, y, sx, sy, sw, sh;
            if (!src || !a.integer(1, x, 0) || !a.integer(2, y, 0) || !a.integer(3, sx, 0) || !a.integer(4, sy, 0) ||
                !a.integer(5, sw, src->width, 0) || !a.integer(6, sh, src->height, 0))
                return -1;
            fb_copy_region(fb, src, sx, sy, sw, sh, x, y);
            return 0;
        }

        /* ---- colour (in place) ---- */

        int m_tint(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.tint");
            Args a(vm, "Image.tint", {"color"}, 1, args, nargs);
            uint32_t c;
            if (!fb || !a.ok || !a.color(0, c, 0))
                return -1;
            fb_tint(fb, c);
            return 0;
        }

        int m_replace(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.replace");
            Args a(vm, "Image.replace", {"old", "new", "tolerance"}, 2, args, nargs);
            uint32_t from, to;
            int t;
            if (!fb || !a.ok || !a.color(0, from, 0) || !a.color(1, to, 0) || !a.integer(2, t, 0, 0, 255))
                return -1;
            args[0] = val_int((int64_t)fb_replace_color(fb, from, to, (uint8_t)t));
            return 1;
        }

        int m_color_key(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.color_key");
            Args a(vm, "Image.color_key", {"color", "tolerance"}, 1, args, nargs);
            uint32_t c;
            int t;
            if (!fb || !a.ok || !a.color(0, c, 0) || !a.integer(1, t, 0, 0, 255))
                return -1;
            args[0] = val_int((int64_t)fb_color_key(fb, c, (uint8_t)t));
            return 1;
        }

        int m_fix_alpha_edges(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.fix_alpha_edges");
            Args a(vm, "Image.fix_alpha_edges", {"alpha", "radius"}, 0, args, nargs);
            int t, r;
            if (!fb || !a.ok || !a.integer(0, t, 0, 0, 255) || !a.integer(1, r, 0))
                return -1;
            if (!fb_fix_alpha_edges(fb, (uint8_t)t, r))
                return fail(vm, "MemoryError: Image.fix_alpha_edges");
            return 0;
        }

        int m_outline(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.outline");
            Args a(vm, "Image.outline", {"color", "thickness", "diagonals"}, 1, args, nargs);
            uint32_t c;
            int t;
            bool d;
            if (!fb || !a.ok || !a.color(0, c, 0) || !a.integer(1, t, 1, 0, 4096) || !a.flag(2, d, false))
                return -1;
            if (!fb_outline(fb, c, t, d))
                return fail(vm, "MemoryError: Image.outline");
            return 0;
        }

        /* ---- new images ---- */

        int give(VM *vm, Value *args, Framebuffer &out, bool ok, const char *what)
        {
            if (!ok)
                return fail(vm, "MemoryError: %s: no memory for the new image", what);
            args[0] = wrap(vm, class_of(args[-1]), out);
            return vm->had_error() ? -1 : 1;
        }

        int m_copy(VM *vm, Value *args, int)
        {
            Framebuffer *fb = self_of(vm, args, "Image.copy");
            if (!fb)
                return -1;
            Framebuffer out{};
            return give(vm, args, out, fb_crop(&out, fb, 0, 0, fb->width, fb->height), "Image.copy");
        }

        /* crop(x, y, w, h): the part inside the image; with extend=True exactly w x h, color past the edges */
        int m_crop(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.crop");
            Args a(vm, "Image.crop", {"x", "y", "w", "h", "extend", "color"}, 4, args, nargs);
            int x, y, w, h;
            bool e;
            uint32_t c;
            if (!fb || !a.ok || !a.integer(0, x, 0) || !a.integer(1, y, 0) || !a.integer(2, w, 0) || !a.integer(3, h, 0) ||
                !a.flag(4, e, false) || !a.color(5, c, 0))
                return -1;
            Framebuffer out{};
            if (e)
            {
                if (!check_size(vm, "Image.crop", w, h))
                    return -1;
                return give(vm, args, out, fb_crop_extended(&out, fb, x, y, w, h, c), "Image.crop");
            }
            if (!fb_crop(&out, fb, x, y, w, h))
                return fail(vm, "ValueError: Image.crop: (%d, %d, %d, %d) is outside the %d x %d image", x, y, w, h, fb->width,
                            fb->height);
            return give(vm, args, out, true, "Image.crop");
        }

        /* pad(n, color=None) or pad(left, top, right, bottom, color): grows the canvas */
        int m_pad(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.pad");
            Args a(vm, "Image.pad", {"left", "top", "right", "bottom", "color"}, 1, args, nargs);
            int l, t, r, b;
            uint32_t c;
            if (!fb || !a.ok || !a.integer(0, l, 0, 0, kMaxSide) || !a.integer(1, t, l, 0, kMaxSide) ||
                !a.integer(2, r, l, 0, kMaxSide) || !a.integer(3, b, t, 0, kMaxSide) || !a.color(4, c, 0))
                return -1;
            int w = fb->width + l + r, h = fb->height + t + b;
            if (!check_size(vm, "Image.pad", w, h))
                return -1;
            Framebuffer out{};
            return give(vm, args, out, fb_crop_extended(&out, fb, -l, -t, w, h, c), "Image.pad");
        }

        int m_trim(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.trim");
            Args a(vm, "Image.trim", {"alpha"}, 0, args, nargs);
            int t, x, y, w, h;
            if (!fb || !a.ok || !a.integer(0, t, 0, 0, 255))
                return -1;
            if (!fb_trim_bounds(fb, (uint8_t)t, &x, &y, &w, &h))
            {
                args[0] = val_nil(); /* nothing visible */
                return 1;
            }
            Framebuffer out{};
            return give(vm, args, out, fb_crop(&out, fb, x, y, w, h), "Image.trim");
        }

        int m_resize(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.resize");
            Args a(vm, "Image.resize", {"w", "h", "scale"}, 2, args, nargs);
            int w, h;
            ScaleMode s;
            if (!fb || !a.ok || !a.integer(0, w, 0) || !a.integer(1, h, 0) || !a.scale(2, s) || !check_size(vm, "Image.resize", w, h))
                return -1;
            Framebuffer out{};
            return give(vm, args, out, fb_resize(&out, fb, w, h, s), "Image.resize");
        }

        int m_flip(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.flip");
            Args a(vm, "Image.flip", {"axis"}, 0, args, nargs);
            const char *axis;
            if (!fb || !a.ok || !a.text(0, axis, "h"))
                return -1;
            if (strcmp(axis, "h") && strcmp(axis, "v"))
                return fail(vm, "ValueError: Image.flip: axis must be \"h\" or \"v\"");
            Framebuffer out{};
            if (!fb_crop(&out, fb, 0, 0, fb->width, fb->height))
                return fail(vm, "MemoryError: Image.flip");
            if (*axis == 'h')
                fb_flip_h(&out);
            else
                fb_flip_v(&out);
            return give(vm, args, out, true, "Image.flip");
        }

        int m_rotate90(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.rotate90");
            Args a(vm, "Image.rotate90", {"turns"}, 0, args, nargs);
            int t;
            if (!fb || !a.ok || !a.integer(0, t, 1))
                return -1;
            Framebuffer out{};
            return give(vm, args, out, fb_rotate90(&out, fb, t), "Image.rotate90");
        }

        int m_blur(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.blur");
            Args a(vm, "Image.blur", {"radius"}, 0, args, nargs);
            int r;
            if (!fb || !a.ok || !a.integer(0, r, 1, 0, 4096))
                return -1;
            Framebuffer out{};
            return give(vm, args, out, fb_blur(&out, fb, r), "Image.blur");
        }

        int m_gaussian_blur(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.gaussian_blur");
            Args a(vm, "Image.gaussian_blur", {"sigma"}, 0, args, nargs);
            double s;
            if (!fb || !a.ok || !a.real(0, s, 1.0))
                return -1;
            if (s < 0 || s > 1000)
                return fail(vm, "ValueError: Image.gaussian_blur: sigma must be from 0 to 1000");
            Framebuffer out{};
            return give(vm, args, out, fb_gaussian_blur(&out, fb, (float)s), "Image.gaussian_blur");
        }

        int m_normal_map(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.normal_map");
            Args a(vm, "Image.normal_map", {"strength"}, 0, args, nargs);
            double s;
            if (!fb || !a.ok || !a.real(0, s, 1.0))
                return -1;
            Framebuffer out{};
            return give(vm, args, out, fb_normal_map(&out, fb, (float)s), "Image.normal_map");
        }

        typedef bool (*Filter)(Framebuffer *, const Framebuffer *);

        int filter(VM *vm, Value *args, int nargs, const char *what, Filter f)
        {
            Framebuffer *fb = self_of(vm, args, what);
            if (!fb)
                return -1;
            if (nargs)
                return fail(vm, "TypeError: %s takes no arguments", what);
            Framebuffer out{};
            return give(vm, args, out, f(&out, fb), what);
        }

        int m_sharpen(VM *vm, Value *args, int nargs) { return filter(vm, args, nargs, "Image.sharpen", fb_sharpen); }
        int m_emboss(VM *vm, Value *args, int nargs) { return filter(vm, args, nargs, "Image.emboss", fb_emboss); }
        int m_edge(VM *vm, Value *args, int nargs) { return filter(vm, args, nargs, "Image.edge", fb_edge); }
        int m_heightmap(VM *vm, Value *args, int nargs) { return filter(vm, args, nargs, "Image.heightmap", fb_heightmap); }

        /* ---- files ---- */

        int m_save(VM *vm, Value *args, int nargs)
        {
            Framebuffer *fb = self_of(vm, args, "Image.save");
            Args a(vm, "Image.save", {"path"}, 1, args, nargs);
            const char *path;
            if (!fb || !a.ok || !a.text(0, path, ""))
                return -1;
            char buf[1024];
            path = host_path(vm, path, buf, (int)sizeof(buf));
            bool ok;
            if (ends_with(path, ".png"))
                ok = framebuffer_save_png(fb, path);
            else if (ends_with(path, ".bmp"))
                ok = framebuffer_save_bmp(fb, path);
            else
                return fail(vm, "ValueError: Image.save: '%s': the name must end in .png or .bmp", path);
            if (!ok)
            {
                const char *why = platform_get_error();
                return fail(vm, "OSError: Image.save: cannot write '%s'%s%s", path, why && *why ? ": " : "", why ? why : "");
            }
            return 0;
        }

        struct Method
        {
            const char *name;
            NativeFn fn;
            int arity;
        };

        const Method kMethods[] = {
            {"width", m_width, 0},
            {"height", m_height, 0},
            {"get", m_get, -1},
            {"set", m_set, -1},
            {"getdata", m_getdata, 0},
            {"putdata", m_putdata, -1},
            {"bbox", m_bbox, -1},
            {"count_colors", m_count_colors, 0},
            {"palette", m_palette, -1},
            {"fill", m_fill, -1},
            {"line", m_line, -1},
            {"rect", m_rect, -1},
            {"circle", m_circle, -1},
            {"triangle", m_triangle, -1},
            {"blit", m_blit, -1},
            {"paste", m_paste, -1},
            {"tint", m_tint, -1},
            {"replace", m_replace, -1},
            {"color_key", m_color_key, -1},
            {"fix_alpha_edges", m_fix_alpha_edges, -1},
            {"outline", m_outline, -1},
            {"copy", m_copy, 0},
            {"crop", m_crop, -1},
            {"pad", m_pad, -1},
            {"trim", m_trim, -1},
            {"resize", m_resize, -1},
            {"flip", m_flip, -1},
            {"rotate90", m_rotate90, -1},
            {"blur", m_blur, -1},
            {"gaussian_blur", m_gaussian_blur, -1},
            {"sharpen", m_sharpen, -1},
            {"emboss", m_emboss, -1},
            {"edge", m_edge, -1},
            {"heightmap", m_heightmap, -1},
            {"normal_map", m_normal_map, -1},
            {"save", m_save, -1},
        };

        const Method kFunctions[] = {
            {"new", img_new, -1},
            {"open", img_open, -1},
        };

        void image_lib_init(VM *vm)
        {
            VM::ClassBuilder b(vm, "Image");
            b.ctor(image_ctor).dtor(image_dtor).constructable(false);
            for (const Method &m : kMethods)
                b.method(m.name, m.fn, m.arity);
            ObjClass *klass = b.end(false);
            vm->module_define("Image", val_obj((Obj *)klass));

            /* new and open make Images: bound to the class, which they find at args[-1] (no global state, any VM). */
            GC *gc = &vm->get_gc();
            for (const Method &m : kFunctions)
            {
                const int len = (int)strlen(m.name);
                ObjString *name = intern_string(gc, m.name, len, hash_string(m.name, len));
                Value fn = val_obj((Obj *)new_native(gc, m.fn, m.arity, name, 0));
                vm->module_define(m.name, val_obj((Obj *)new_bound_method(gc, val_obj((Obj *)klass), fn)));
            }
        }

        const NativeReg image_functions[] = {
            {"rgba", img_rgba, -1, 0},
        };
    } /* namespace */

    extern const NativeLib zen_lib_image = {
        "image",
        image_functions,
        1,
        nullptr,
        0,
        image_lib_init,
    };

} /* namespace zen */
