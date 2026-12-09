/* Window front-end of the zenpy GUI: a zen VM, a zen_plataform GL window, r2d for shapes and
** the zen_ui font for text. The toolkit (gui/*.py) owns everything; this file only forwards
** input to the script and gives it the drawing calls that gui/window.py's present() makes.
**
**   gui_host [--dir DIR] [--script FILE] [--shot out.png] [--frames N] [--size WxH] [--font builtin|ttf]
**
** Frames are drawn on demand: the loop sleeps in platform_wait_events until input arrives (or
** until the time the script asked for with host_wake_in), and the window is redrawn only when
** the script built a new frame.
*/
#include "platform.h"
#include "zen_2d.h"
#include "zen_ui.h"
#include <glad/gl.h>

#include "vm.h"
#include "compiler.h"
#include "module.h"
#include "memory.h"
#include "zen_bind.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>

using namespace zen;

static PlatformWindow *g_win = nullptr;
static bool g_quit = false;
static bool g_drew = false;

static UiFont *g_font = nullptr;
static UiCmd g_cmds[8192];
static char g_text[1 << 17];
static UiDrawList g_list;
static UiRect g_clip;
static int g_fb_w = 0, g_fb_h = 0;
static unsigned g_segments = 0;

/* Text goes through zen_ui's own GL renderer, shapes through r2d. To keep the order of the
** display list, pending text is drawn as soon as a shape follows it. */
static void flush_text()
{
    if (g_list.count == 0)
        return;
    r2d_end();
    zui_render_gl(&g_list, g_fb_w, g_fb_h);
    g_list.count = 0;
    g_list.text_len = 0;
    r2d_begin(g_fb_w, g_fb_h);
    r2d_clip(g_clip.x, g_clip.y, g_clip.w, g_clip.h);
    g_segments++;
}

static void begin_draw()
{
    g_drew = true;
    g_segments = 0;
    glViewport(0, 0, g_fb_w, g_fb_h);
    glClearColor(0.f, 0.f, 0.f, 1.f);
    glClear(GL_COLOR_BUFFER_BIT);
    g_list.count = 0;
    g_list.text_len = 0;
    g_clip = zui_rect(0, 0, g_fb_w, g_fb_h);
    r2d_begin(g_fb_w, g_fb_h);
}

static void clip(int x, int y, int w, int h)
{
    flush_text();
    g_clip = zui_rect(x, y, w, h);
    r2d_clip(x, y, w, h);
}

static void rect(int x, int y, int w, int h, int64_t c)
{
    flush_text();
    r2d_rect((float)x, (float)y, (float)w, (float)h, (uint32_t)c);
}

static void frame(int x, int y, int w, int h, int t, int64_t c)
{
    flush_text();
    r2d_rect_line((float)x + 0.5f, (float)y + 0.5f, (float)w - 1.f, (float)h - 1.f, (float)t, (uint32_t)c);
}

static void line(int x0, int y0, int x1, int y1, int t, int64_t c)
{
    flush_text();
    r2d_line((float)x0, (float)y0, (float)x1, (float)y1, (float)t, (uint32_t)c);
}

static void gradient(int x, int y, int w, int h, int64_t top, int64_t bottom)
{
    flush_text();
    r2d_rect_gradient_v((float)x, (float)y, (float)w, (float)h, (uint32_t)top, (uint32_t)bottom);
}

static void text(int x, int y, int64_t c, const char *s)
{
    int len = (int)strlen(s);
    if (g_list.count >= g_list.cap || g_list.text_len + len >= g_list.text_cap)
        flush_text();
    if (len >= g_list.text_cap)
        return;
    memcpy(g_text + g_list.text_len, s, (size_t)len);
    UiCmd &cmd = g_cmds[g_list.count++];
    memset(&cmd, 0, sizeof cmd);
    cmd.type = UI_CMD_TEXT;
    cmd.clip = g_clip;
    cmd.color = (UiColor)c;
    cmd.u.text.x = x;
    cmd.u.text.y = y;
    cmd.u.text.str = g_text + g_list.text_len;
    cmd.u.text.len = len;
    cmd.u.text.font = g_font;
    g_list.text_len += len;
}

static int text_w(const char *s) { return zui_text_width(g_font, s, -1); }
static int text_h() { return zui_font_height(g_font); }
static void quit() { g_quit = true; }
static void set_title(const char *s) { window_set_title(g_win, s); }

/* Timers and clipboard for the toolkit: the script's clock (Application.now), and how long
** the loop may sleep before gui_frame has to run again (tooltips). */
static int g_wake_ms = -1;
static int time_ms() { return (int)(time_seconds() * 1000.0); }
static void wake_in(int ms) { g_wake_ms = ms; }
static const char *clip_get() { return clipboard_get(); }
static void clip_set(const char *s) { clipboard_set(s); }

static bool save_shot(const char *path)
{
    Framebuffer fb;
    memset(&fb, 0, sizeof fb);
    if (!framebuffer_alloc(&fb, g_fb_w, g_fb_h))
        return false;
    uint8_t *rgba = (uint8_t *)malloc((size_t)g_fb_w * g_fb_h * 4);
    glReadPixels(0, 0, g_fb_w, g_fb_h, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
    for (int y = 0; y < g_fb_h; y++)
    {
        const uint8_t *src = rgba + (size_t)(g_fb_h - 1 - y) * g_fb_w * 4;
        uint32_t *dst = fb.pixels + (size_t)y * fb.stride;
        for (int x = 0; x < g_fb_w; x++, src += 4)
            dst[x] = 0xFF000000u | ((uint32_t)src[0] << 16) | ((uint32_t)src[1] << 8) | src[2];
    }
    free(rgba);
    bool ok = framebuffer_save_png(&fb, path);
    framebuffer_free(&fb);
    return ok;
}

static char *read_file(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f)
        return nullptr;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *buf = (char *)malloc((size_t)n + 1);
    size_t got = fread(buf, 1, (size_t)n, f);
    fclose(f);
    buf[got] = '\0';
    return buf;
}

static bool call(VM &vm, const char *fn, Value *args, int n)
{
    if (g_quit)
        return false;
    vm.call_global(fn, args, n);
    if (vm.had_error())
        g_quit = true;
    return !g_quit;
}

/* Platform keys -> the toolkit's key codes (gui/core.py). */
static int map_key(int k)
{
    switch (k)
    {
    case KEY_BACKSPACE: return 8;
    case KEY_TAB: return 9;
    case KEY_ENTER: case KEY_KP_ENTER: return 13;
    case KEY_ESCAPE: return 27;
    case KEY_SPACE: return 32;
    case KEY_DELETE: return 127;
    case KEY_LEFT: return 1001;
    case KEY_RIGHT: return 1002;
    case KEY_UP: return 1003;
    case KEY_DOWN: return 1004;
    case KEY_HOME: return 1005;
    case KEY_END: return 1006;
    case KEY_PAGE_UP: return 1007;
    case KEY_PAGE_DOWN: return 1008;
    case KEY_F1: case KEY_F2: case KEY_F3: case KEY_F4: case KEY_F5: case KEY_F6:
    case KEY_F7: case KEY_F8: case KEY_F9: case KEY_F10: case KEY_F11: case KEY_F12:
        return 1101 + (k - KEY_F1);
    default: return 0;
    }
}

int main(int argc, char **argv)
{
    const char *dir = "gui";
    const char *script_name = "window.py";
    const char *shot = nullptr;
    const char *font = "ttf";
    int frames = 0, width = 640, height = 480;
    for (int i = 1; i < argc; i++)
    {
        const char *next = i + 1 < argc ? argv[i + 1] : "";
        if (!strcmp(argv[i], "--dir")) dir = next, i++;
        else if (!strcmp(argv[i], "--script")) script_name = next, i++;
        else if (!strcmp(argv[i], "--shot")) shot = next, i++;
        else if (!strcmp(argv[i], "--frames")) frames = atoi(next), i++;
        else if (!strcmp(argv[i], "--font")) font = next, i++;
        else if (!strcmp(argv[i], "--size")) { sscanf(next, "%dx%d", &width, &height); i++; }
        else
        {
            fprintf(stderr, "usage: %s [--dir DIR] [--script FILE] [--shot out.png] [--frames N] [--size WxH] "
                            "[--font builtin|ttf]\n", argv[0]);
            return 2;
        }
    }

    if (!platform_init())
    {
        fprintf(stderr, "platform_init failed: %s\n", platform_get_error());
        return 1;
    }
    WindowConfig cfg;
    memset(&cfg, 0, sizeof cfg);
    cfg.title = "zenpy gui";
    cfg.width = width;
    cfg.height = height;
    cfg.x = WINDOW_POS_CENTERED;
    cfg.y = WINDOW_POS_CENTERED;
    cfg.render = RENDER_GL;
    cfg.gl.major = 3;
    cfg.gl.minor = 3;
    cfg.vsync = shot == nullptr;
    cfg.resizable = true;
    g_win = window_create(&cfg);
    if (!g_win)
    {
        fprintf(stderr, "window_create failed: %s\n", platform_get_error());
        platform_shutdown();
        return 1;
    }
    window_make_current(g_win);
    if (!r2d_init())
    {
        fprintf(stderr, "r2d_init failed\n");
        return 1;
    }
    g_font = strcmp(font, "builtin") == 0 ? zui_font_builtin(2) : zui_font_default(15);
    g_list.cmds = g_cmds;
    g_list.cap = (int)(sizeof g_cmds / sizeof g_cmds[0]);
    g_list.text_arena = g_text;
    g_list.text_cap = (int)sizeof g_text;
    window_get_framebuffer_size(g_win, &g_fb_w, &g_fb_h);

    char script[1024];
    snprintf(script, sizeof script, "%s/%s", dir, script_name);
    char *source = read_file(script);
    if (!source)
    {
        fprintf(stderr, "cannot read %s (run from the zenpy root or pass --dir)\n", script);
        return 1;
    }

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.register_lib(&zen_lib_math);
    vm.add_search_path(dir);
    bind::def_fn<&begin_draw>(vm, "host_begin", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&clip>(vm, "host_clip", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&rect>(vm, "host_rect", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&frame>(vm, "host_frame", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&line>(vm, "host_line", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&gradient>(vm, "host_gradient", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&text>(vm, "host_text", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&text_w>(vm, "host_text_w", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&text_h>(vm, "host_text_h", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&quit>(vm, "host_quit", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&set_title>(vm, "host_title", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&time_ms>(vm, "host_time_ms", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&wake_in>(vm, "host_wake_in", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&clip_get>(vm, "host_clip_get");
    bind::def_fn<&clip_set>(vm, "host_clip_set", ZEN_NATIVE_GC_SAFE);

    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, script_name);
    free(source);
    if (!fn)
        return 1;
    vm.run(fn);
    if (vm.had_error())
        return 1;
    Value size[2] = { val_int(g_fb_w), val_int(g_fb_h) };
    if (!call(vm, "gui_start", size, 2))
        return 1;

    int frame_no = 0, rc = 0;
    while (!window_should_close(g_win) && !g_quit)
    {
        if (!shot)
            platform_wait_events(g_wake_ms < 0 ? -1.0 : g_wake_ms / 1000.0);
        window_begin_frame(g_win);
        int w, h;
        window_get_framebuffer_size(g_win, &w, &h);
        if (w != g_fb_w || h != g_fb_h)
        {
            g_fb_w = w;
            g_fb_h = h;
            Value a[2] = { val_int(w), val_int(h) };
            call(vm, "gui_resize", a, 2);
        }
        Event ev;
        while (!g_quit && poll_event(g_win, &ev))
        {
            if (ev.type == EVENT_MOUSE_MOVE)
            {
                Value a[2] = { val_int(ev.data.mouse.x), val_int(ev.data.mouse.y) };
                call(vm, "gui_mouse_move", a, 2);
            }
            else if (ev.type == EVENT_MOUSE_BUTTON)
            {
                /* the mouse event has no modifiers: read the ones held now (Shift+click) */
                int km = key_mods(g_win);
                int mods = ((km & KEYMOD_SHIFT) ? 1 : 0) | ((km & KEYMOD_CTRL) ? 2 : 0);
                Value a[5] = { val_int(ev.data.mouse.x), val_int(ev.data.mouse.y), val_int(ev.data.mouse.button + 1),
                               val_bool(ev.data.mouse.down), val_int(mods) };
                call(vm, "gui_mouse_button", a, 5);
            }
            else if (ev.type == EVENT_MOUSE_WHEEL)
            {
                int mx, my;
                mouse_position(g_win, &mx, &my);
                int d = ev.data.wheel.y > 0 ? 1 : (ev.data.wheel.y < 0 ? -1 : 0);
                Value a[3] = { val_int(mx), val_int(my), val_int(d) };
                call(vm, "gui_wheel", a, 3);
            }
            else if (ev.type == EVENT_KEY && ev.data.key.down)
            {
                int k = map_key(ev.data.key.key);
                if (k == 32)
                    continue; /* space arrives as EVENT_CHAR */
                int mods = 0;
                if (ev.data.key.mods & KEYMOD_SHIFT) mods |= 1;
                if (ev.data.key.mods & KEYMOD_CTRL) mods |= 2;
                int pk = ev.data.key.key;
                /* letters and digits with Ctrl are shortcuts: no EVENT_CHAR comes for them */
                if (k == 0 && (mods & 2) && ((pk >= KEY_A && pk <= KEY_Z) || (pk >= KEY_ZERO && pk <= KEY_ZERO + 9)))
                    k = pk >= KEY_A ? 'a' + (pk - KEY_A) : '0' + (pk - KEY_ZERO);
                if (k != 0)
                {
                    /* Escape goes to the script first: it closes menus and dialogs, and quits
                    ** the window only when nothing used it (gui/window.py) */
                    Value a[3] = { val_int(k), val_obj((Obj *)vm.make_string("")), val_int(mods) };
                    call(vm, "gui_key", a, 3);
                }
            }
            else if (ev.type == EVENT_CHAR)
            {
                uint32_t cp = ev.data.codepoint;
                if (cp >= 32 && cp < 127) /* the toolkit counts bytes: ASCII only for now */
                {
                    char s[2] = { (char)cp, 0 };
                    Value a[3] = { val_int((int)cp), val_obj((Obj *)vm.make_string(s)), val_int(0) };
                    call(vm, "gui_key", a, 3);
                }
            }
        }
        if (g_quit)
            break;

        g_drew = false;
        g_wake_ms = -1;
        if (!call(vm, "gui_frame", nullptr, 0))
        {
            rc = 1;
            break;
        }
        if (g_drew)
        {
            r2d_end();
            if (g_list.count > 0)
                zui_render_gl(&g_list, g_fb_w, g_fb_h);
            frame_no++;
            if (shot && frame_no >= (frames > 0 ? frames : 1))
            {
                glFinish();
                if (!save_shot(shot))
                {
                    fprintf(stderr, "cannot write %s\n", shot);
                    rc = 1;
                }
                break;
            }
            window_swap(g_win);
        }
        if (!shot && frames > 0 && frame_no >= frames)
            break;
    }
    if (vm.had_error())
        rc = 1;
    r2d_shutdown();
    window_destroy(g_win);
    platform_shutdown();
    return rc;
}
