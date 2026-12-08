/* The window front-end of tests/manual/game: a zen VM, a zen_plataform GL window and r2d.
** play.py owns the game; this file only gives it drawing, keys and a fixed 60 Hz clock.
**
**   game_gl [--art DIR] [--bot] [--seed N] [--frames N] [--shot out.png] [--scale N]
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

static const int kMaxTextures = 128;
static R2dTexture g_tex[kMaxTextures];
static int g_tex_count = 1;

static UiFont *g_font = nullptr;
static UiCmd g_cmds[4096];
static char g_text[65536];
static UiDrawList g_list;
static int g_fb_w = 0, g_fb_h = 0;

static int tex_load(VM *vm, const char *path)
{
    if (g_tex_count >= kMaxTextures)
    {
        vm->runtime_error("tex_load: more than %d textures", kMaxTextures - 1);
        return 0;
    }
    Framebuffer fb;
    memset(&fb, 0, sizeof fb);
    if (!framebuffer_load_png(&fb, path))
    {
        vm->runtime_error("tex_load: cannot read '%s'", path);
        return 0;
    }
    R2dTexture t = r2d_texture_from_framebuffer(&fb);
    framebuffer_free(&fb);
    glBindTexture(GL_TEXTURE_2D, t.id);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    g_tex[g_tex_count] = t;
    return g_tex_count++;
}

static R2dTexture *tex_get(int id)
{
    return (id > 0 && id < g_tex_count) ? &g_tex[id] : nullptr;
}

static int tex_w(int id) { R2dTexture *t = tex_get(id); return t ? t->w : 0; }
static int tex_h(int id) { R2dTexture *t = tex_get(id); return t ? t->h : 0; }

static void spr(int id, double sx, double sy, double sw, double sh, double dx, double dy, double scale, int flip,
                int64_t tint)
{
    R2dTexture *t = tex_get(id);
    if (!t)
        return;
    r2d_sprite(*t, (float)sx, (float)sy, (float)sw, (float)sh, (float)dx, (float)dy, 0, 0, (float)scale,
               (float)scale, 0, flip, (uint32_t)tint);
}

static void spr_rot(int id, double sx, double sy, double sw, double sh, double dx, double dy, double ox, double oy,
                    double scale, double rot, int64_t tint)
{
    R2dTexture *t = tex_get(id);
    if (!t)
        return;
    r2d_sprite(*t, (float)sx, (float)sy, (float)sw, (float)sh, (float)dx, (float)dy, (float)ox, (float)oy,
               (float)scale, (float)scale, (float)rot, 0, (uint32_t)tint);
}

static void rect(double x, double y, double w, double h, int64_t c)
{
    r2d_rect((float)x, (float)y, (float)w, (float)h, (uint32_t)c);
}

static void rect_line(double x, double y, double w, double h, double t, int64_t c)
{
    r2d_rect_line((float)x, (float)y, (float)w, (float)h, (float)t, (uint32_t)c);
}

static void circle(double x, double y, double r, int64_t c) { r2d_circle((float)x, (float)y, (float)r, (uint32_t)c); }

static void line(double x0, double y0, double x1, double y1, double t, int64_t c)
{
    r2d_line((float)x0, (float)y0, (float)x1, (float)y1, (float)t, (uint32_t)c);
}

static void text(double x, double y, const char *s, int64_t c)
{
    int len = (int)strlen(s);
    if (g_list.count >= (int)(sizeof g_cmds / sizeof g_cmds[0]) || g_list.text_len + len >= (int)sizeof g_text)
        return;
    memcpy(g_text + g_list.text_len, s, (size_t)len);
    UiCmd &cmd = g_cmds[g_list.count++];
    memset(&cmd, 0, sizeof cmd);
    cmd.type = UI_CMD_TEXT;
    cmd.clip = zui_rect(0, 0, g_fb_w, g_fb_h);
    cmd.color = (UiColor)c;
    cmd.u.text.x = (int)x;
    cmd.u.text.y = (int)y;
    cmd.u.text.str = g_text + g_list.text_len;
    cmd.u.text.len = len;
    cmd.u.text.font = g_font;
    g_list.text_len += len;
}

static int text_w(const char *s) { return zui_text_width(g_font, s, -1); }
static int text_h() { return zui_font_height(g_font); }

static bool key_held(int k) { return key_down(g_win, k); }
static bool key_hit(int k) { return key_pressed(g_win, k); }
static int screen_w() { return g_fb_w; }
static int screen_h() { return g_fb_h; }
static void quit() { g_quit = true; }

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
    vm.call_global(fn, args, n);
    return !vm.had_error();
}

struct KeyName { const char *name; int key; };
static const KeyName kKeys[] = {
    { "KEY_LEFT", KEY_LEFT }, { "KEY_RIGHT", KEY_RIGHT }, { "KEY_UP", KEY_UP }, { "KEY_DOWN", KEY_DOWN },
    { "KEY_A", KEY_A }, { "KEY_D", KEY_D }, { "KEY_W", KEY_W }, { "KEY_S", KEY_S }, { "KEY_E", KEY_E },
    { "KEY_H", KEY_H }, { "KEY_J", KEY_J }, { "KEY_B", KEY_B }, { "KEY_SPACE", KEY_SPACE },
    { "KEY_ONE", KEY_ONE }, { "KEY_TWO", KEY_TWO }, { "KEY_THREE", KEY_THREE }, { "KEY_FOUR", KEY_FOUR },
    { "KEY_F5", KEY_F5 }, { "KEY_F9", KEY_F9 }, { "KEY_ESCAPE", KEY_ESCAPE }, { "KEY_ENTER", KEY_ENTER },
};

int main(int argc, char **argv)
{
    const char *here = "tests/manual/game_gl";
    const char *art = "/media/projectos/projects/cpp/kinetix2d-games/packs";
    const char *shot = nullptr;
    int frames = 0, seed = 20261208, scale = 2;
    bool bot = false;
    for (int i = 1; i < argc; i++)
    {
        const char *next = i + 1 < argc ? argv[i + 1] : "";
        if (!strcmp(argv[i], "--art")) art = next, i++;
        else if (!strcmp(argv[i], "--dir")) here = next, i++;
        else if (!strcmp(argv[i], "--shot")) shot = next, i++;
        else if (!strcmp(argv[i], "--frames")) frames = atoi(next), i++;
        else if (!strcmp(argv[i], "--seed")) seed = atoi(next), i++;
        else if (!strcmp(argv[i], "--scale")) scale = atoi(next), i++;
        else if (!strcmp(argv[i], "--bot")) bot = true;
        else
        {
            fprintf(stderr, "usage: %s [--dir DIR] [--art DIR] [--bot] [--seed N] [--frames N] [--shot out.png] "
                            "[--scale N]\n", argv[0]);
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
    cfg.title = "zenpy game";
    cfg.width = 1280;
    cfg.height = 720;
    cfg.x = WINDOW_POS_CENTERED;
    cfg.y = WINDOW_POS_CENTERED;
    cfg.render = RENDER_GL;
    cfg.gl.major = 3;
    cfg.gl.minor = 3;
    cfg.vsync = shot == nullptr;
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
    g_font = zui_font_default(16);
    g_list.cmds = g_cmds;
    g_list.cap = (int)(sizeof g_cmds / sizeof g_cmds[0]);
    g_list.text_arena = g_text;
    g_list.text_cap = (int)sizeof g_text;
    window_get_framebuffer_size(g_win, &g_fb_w, &g_fb_h);

    char game_dir[1024], script[1024];
    snprintf(game_dir, sizeof game_dir, "%s/../game", here);
    snprintf(script, sizeof script, "%s/play.py", here);
    char *source = read_file(script);
    if (!source)
    {
        fprintf(stderr, "cannot read %s (run from the zenpy root or pass --dir)\n", script);
        return 1;
    }

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.register_lib(&zen_lib_math);
    vm.register_lib(&zen_lib_json);
    vm.add_search_path(game_dir);
    vm.add_search_path(here);
    bind::def_fn<&tex_load>(vm, "tex_load");
    bind::def_fn<&tex_w>(vm, "tex_w", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&tex_h>(vm, "tex_h", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&spr>(vm, "spr", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&spr_rot>(vm, "spr_rot", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&rect>(vm, "rect", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&rect_line>(vm, "rect_line", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&circle>(vm, "circle", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&line>(vm, "line", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&text>(vm, "text", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&text_w>(vm, "text_w", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&text_h>(vm, "text_h", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&key_held>(vm, "key_down", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&key_hit>(vm, "key_pressed", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&screen_w>(vm, "screen_w", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&screen_h>(vm, "screen_h", ZEN_NATIVE_GC_SAFE);
    bind::def_fn<&quit>(vm, "quit", ZEN_NATIVE_GC_SAFE);
    for (const KeyName &k : kKeys)
        vm.def_global(k.name, val_int(k.key));
    vm.def_global("ART", val_obj((Obj *)vm.make_string(art)));
    vm.def_global("BOT", val_bool(bot));
    vm.def_global("SEED", val_int(seed));
    vm.def_global("SCALE", val_int(scale));

    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, "play.py");
    free(source);
    if (!fn)
        return 1;
    vm.run(fn);
    if (vm.had_error() || !call(vm, "start", nullptr, 0))
        return 1;

    const double step = 1.0 / 60.0;
    double last = time_seconds(), acc = 0.0;
    int frame = 0, rc = 0;
    while (!window_should_close(g_win) && !g_quit)
    {
        window_begin_frame(g_win);
        window_get_framebuffer_size(g_win, &g_fb_w, &g_fb_h);
        double now = time_seconds();
        acc += now - last;
        last = now;
        if (acc > 0.25)
            acc = 0.25;
        int ticks = 0;
        if (shot)
            ticks = frames;
        else
            while (acc >= step)
                acc -= step, ticks++;
        for (int i = 0; i < ticks && !g_quit; i++)
            if (!call(vm, "update", nullptr, 0))
            {
                rc = 1;
                g_quit = true;
            }
        if (g_quit)
            break;

        glViewport(0, 0, g_fb_w, g_fb_h);
        glClearColor(0.04f, 0.035f, 0.05f, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT);
        g_list.count = 0;
        g_list.text_len = 0;
        r2d_begin(g_fb_w, g_fb_h);
        if (!call(vm, "draw", nullptr, 0))
        {
            rc = 1;
            break;
        }
        r2d_end();
        zui_render_gl(&g_list, g_fb_w, g_fb_h);
        frame++;
        if (shot)
        {
            glFinish();
            if (!save_shot(shot))
            {
                fprintf(stderr, "cannot write %s\n", shot);
                rc = 1;
            }
            break;
        }
        if (!shot && frames > 0 && frame >= frames)
            break;
        window_swap(g_win);
    }

    if (rc == 0 && !call(vm, "finish", nullptr, 0))
        rc = 1;
    r2d_shutdown();
    window_destroy(g_win);
    platform_shutdown();
    return rc;
}
