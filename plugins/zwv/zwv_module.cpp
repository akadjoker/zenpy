/* =========================================================
** zwv_module.cpp — `import zwv`: zenWebView (zenhtml + zenjs) as a
** component of zenpy scripts, over its C API (zwv/zwv.h, libzwv.so).
**
** A plugin (zen_plugin.h): zwv.so exports zen_open_zwv. The functions
** are those of zwv.h with the prefix dropped and the view as the first
** argument (an int handle):
**
**   import zwv
**   v = zwv.create(zwv.OFFSCREEN, 480, 320)
**   zwv.bind(v, "add", def(id, req): return "5")
**   zwv.set_html(v, "<script>add(2, 3).then(r => document.title = r)</script>")
**   while ...: zwv.update(v)
**   zwv.write_png(v, "page.png")
**   zwv.destroy(v)
**
** Callbacks are script functions, kept alive by the module until they are
** replaced or the view is destroyed:
**   bind(v, name, fn)        fn(id, req_json) -> nil, or a JSON text that is
**                            returned to JavaScript at once (zwv_return)
**   eval_async(v, js, fn)    fn(status, json)
**   on_load(v, fn)           fn(event, url, error)   event: LOAD_BEGIN, LOAD_DOM_READY, LOAD_FINISH, LOAD_FAIL
**   on_title(v, fn)          fn(title)
**   on_url(v, fn)            fn(url)
**   on_console(v, fn)        fn(level, message, source, line)
**   on_message(v, fn)        fn(message)             window.zwv.postMessage on the page
**   on_navigation(v, fn)     fn(url, user_gesture) -> False cancels
** ========================================================= */

#include "zen_plugin.h"
#include "memory.h"
#include "object.h"

#include <zwv/zwv.h>

#include <stdio.h>
#include <string.h>

using namespace zen;

namespace
{
    enum Slot
    {
        kLoad,
        kTitle,
        kUrl,
        kConsole,
        kMessage,
        kNavigation,
        kSlots
    };

    /* What the module keeps for the one view a process has (zwv.h). */
    struct State
    {
        VM *vm = nullptr;
        zwv_t view = nullptr;
        int slots[kSlots] = {-1, -1, -1, -1, -1, -1};
        struct Bound
        {
            char name[96];
            int ref;
        } bound[64];
        int boundCount = 0;
    };
    State g;

    zwv_t viewArg(VM *vm, Value *args, int nargs, const char *fn)
    {
        if (nargs < 1 || !is_int(args[0]) || !g.view || (int64_t)(intptr_t)g.view != args[0].as.integer)
        {
            vm->runtime_error("ValueError: zwv.%s: the first argument is not a live view", fn);
            return nullptr;
        }
        return g.view;
    }

    const char *strArg(VM *vm, Value *args, int nargs, int i, const char *fn)
    {
        if (i >= nargs || !is_string(args[i]))
        {
            vm->runtime_error("TypeError: zwv.%s: argument %d must be a string", fn, i + 1);
            return nullptr;
        }
        return as_cstring(args[i]);
    }

    bool numArg(VM *vm, Value *args, int nargs, int i, const char *fn, double *out)
    {
        if (i < nargs && is_int(args[i]))
        {
            *out = (double)args[i].as.integer;
            return true;
        }
        if (i < nargs && is_float(args[i]))
        {
            *out = args[i].as.number;
            return true;
        }
        vm->runtime_error("TypeError: zwv.%s: argument %d must be a number", fn, i + 1);
        return false;
    }

    Value str(const char *s) { return val_obj((Obj *)g.vm->make_string(s ? s : "")); }

    void setSlot(int slot, Value fn)
    {
        if (g.slots[slot] >= 0)
            g.vm->unref(g.slots[slot]);
        g.slots[slot] = is_nil(fn) ? -1 : g.vm->ref(fn);
    }

    Value call(int ref, Value *args, int nargs)
    {
        if (ref < 0 || !g.vm)
            return val_nil();
        return g.vm->call_fn(g.vm->deref(ref), args, nargs);
    }

    void forgetAll()
    {
        for (int i = 0; i < kSlots; ++i)
            if (g.slots[i] >= 0)
            {
                g.vm->unref(g.slots[i]);
                g.slots[i] = -1;
            }
        for (int i = 0; i < g.boundCount; ++i)
            g.vm->unref(g.bound[i].ref);
        g.boundCount = 0;
    }

    /* ---- the C callbacks, into the script ---- */

    void onLoad(void *, zwv_t, zwv_load_event_t event, const char *url, const char *error)
    {
        Value a[3] = {val_int(event), str(url), str(error)};
        call(g.slots[kLoad], a, 3);
    }
    void onTitle(void *, zwv_t, const char *title)
    {
        Value a[1] = {str(title)};
        call(g.slots[kTitle], a, 1);
    }
    void onUrl(void *, zwv_t, const char *url)
    {
        Value a[1] = {str(url)};
        call(g.slots[kUrl], a, 1);
    }
    void onConsole(void *, zwv_t, int level, const char *message, const char *source, unsigned line)
    {
        Value a[4] = {val_int(level), str(message), str(source), val_int(line)};
        call(g.slots[kConsole], a, 4);
    }
    void onMessage(void *, zwv_t, const char *message)
    {
        Value a[1] = {str(message)};
        call(g.slots[kMessage], a, 1);
    }
    int onNavigation(void *, zwv_t, const char *url, int gesture)
    {
        Value a[2] = {str(url), val_bool(gesture != 0)};
        Value r = call(g.slots[kNavigation], a, 2);
        return is_bool(r) && !r.as.boolean ? 0 : 1;
    }
    void onBound(const char *id, const char *req, void *arg)
    {
        const int index = (int)(intptr_t)arg;
        if (index < 0 || index >= g.boundCount)
            return;
        Value a[2] = {str(id), str(req)};
        Value r = call(g.bound[index].ref, a, 2);
        if (is_string(r))
            zwv_return(g.view, id, 0, as_cstring(r));
    }
    void onEval(void *user, zwv_t, int status, const char *json)
    {
        const int ref = (int)(intptr_t)user;
        Value a[2] = {val_int(status), str(json)};
        call(ref, a, 2);
        g.vm->unref(ref);
    }

    /* ---- the module's functions ---- */

    /* create(mode=WINDOW, width=800, height=600, title="zwv", scale=1.0, gpu=1, debug=0) -> view */
    int nat_create(VM *vm, Value *args, int nargs)
    {
        if (g.view)
        {
            vm->runtime_error("RuntimeError: zwv.create: a view already exists (one per process)");
            return -1;
        }
        zwv_options_t o;
        zwv_options_init(&o);
        double d;
        if (nargs > 0 && numArg(vm, args, nargs, 0, "create", &d))
            o.mode = (int)d;
        if (nargs > 1 && numArg(vm, args, nargs, 1, "create", &d))
            o.width = (int)d;
        if (nargs > 2 && numArg(vm, args, nargs, 2, "create", &d))
            o.height = (int)d;
        if (nargs > 3 && is_string(args[3]))
            o.title = as_cstring(args[3]);
        if (nargs > 4 && numArg(vm, args, nargs, 4, "create", &d))
            o.device_scale = d;
        if (nargs > 5 && numArg(vm, args, nargs, 5, "create", &d))
            o.gpu = (int)d;
        if (nargs > 6 && numArg(vm, args, nargs, 6, "create", &d))
            o.debug = (int)d;
        g.vm = vm;
        g.view = zwv_create(&o);
        if (!g.view)
        {
            vm->runtime_error("RuntimeError: zwv.create: no window or surface (is DISPLAY set?)");
            return -1;
        }
        zwv_set_load_callback(g.view, onLoad, nullptr);
        zwv_set_title_callback(g.view, onTitle, nullptr);
        zwv_set_url_callback(g.view, onUrl, nullptr);
        zwv_set_console_callback(g.view, onConsole, nullptr);
        zwv_set_message_callback(g.view, onMessage, nullptr);
        zwv_set_navigation_callback(g.view, onNavigation, nullptr);
        args[0] = val_int((int64_t)(intptr_t)g.view);
        return 1;
    }

    int nat_destroy(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "destroy");
        if (!v)
            return -1;
        zwv_destroy(v);
        g.view = nullptr;
        forgetAll();
        return 0;
    }

#define ZWV_VOID(name, call_)                                   \
    int nat_##name(VM *vm, Value *args, int nargs)              \
    {                                                           \
        zwv_t v = viewArg(vm, args, nargs, #name);              \
        if (!v)                                                 \
            return -1;                                          \
        args[0] = val_int(call_(v));                            \
        return 1;                                               \
    }
    ZWV_VOID(run, zwv_run)
    ZWV_VOID(terminate, zwv_terminate)
    ZWV_VOID(update, zwv_update)
    ZWV_VOID(next_update_ms, zwv_next_update_ms)
    ZWV_VOID(reload, zwv_reload)
    ZWV_VOID(stop, zwv_stop)
    ZWV_VOID(back, zwv_go_back)
    ZWV_VOID(forward, zwv_go_forward)
    ZWV_VOID(is_loading, zwv_is_loading)
    ZWV_VOID(cursor, zwv_get_cursor)

#define ZWV_STR(name, call_)                                    \
    int nat_##name(VM *vm, Value *args, int nargs)              \
    {                                                           \
        zwv_t v = viewArg(vm, args, nargs, #name);              \
        const char *s = v ? strArg(vm, args, nargs, 1, #name) : nullptr; \
        if (!s)                                                 \
            return -1;                                          \
        args[0] = val_int(call_(v, s));                         \
        return 1;                                               \
    }
    ZWV_STR(set_title, zwv_set_title)
    ZWV_STR(navigate, zwv_navigate)
    ZWV_STR(set_html, zwv_set_html)
    ZWV_STR(load_file, zwv_load_file)
    ZWV_STR(init, zwv_init)
    ZWV_STR(eval, zwv_eval)
    ZWV_STR(unbind, zwv_unbind)
    ZWV_STR(post_message, zwv_post_message)

    int nat_url(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "url");
        if (!v)
            return -1;
        args[0] = str(zwv_get_url(v));
        return 1;
    }

    int nat_title(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "title");
        if (!v)
            return -1;
        args[0] = str(zwv_get_title(v));
        return 1;
    }

    int nat_set_size(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "set_size");
        double w, h;
        if (!v || !numArg(vm, args, nargs, 1, "set_size", &w) || !numArg(vm, args, nargs, 2, "set_size", &h))
            return -1;
        args[0] = val_int(zwv_set_size(v, (int)w, (int)h, ZWV_HINT_NONE));
        return 1;
    }

    int nat_set_scale(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "set_scale");
        double s;
        if (!v || !numArg(vm, args, nargs, 1, "set_scale", &s))
            return -1;
        args[0] = val_int(zwv_set_device_scale(v, s));
        return 1;
    }

    int nat_bind(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "bind");
        const char *name = v ? strArg(vm, args, nargs, 1, "bind") : nullptr;
        if (!name)
            return -1;
        if (nargs < 3 || is_nil(args[2]) || g.boundCount >= 64 || strlen(name) >= sizeof g.bound[0].name)
        {
            vm->runtime_error("ValueError: zwv.bind: a name and a function (at most 64 bindings)");
            return -1;
        }
        const int index = g.boundCount;
        snprintf(g.bound[index].name, sizeof g.bound[index].name, "%s", name);
        g.bound[index].ref = vm->ref(args[2]);
        const zwv_error_t e = zwv_bind(v, name, onBound, (void *)(intptr_t)index);
        if (e == ZWV_ERROR_OK)
            ++g.boundCount;
        else
            vm->unref(g.bound[index].ref);
        args[0] = val_int(e);
        return 1;
    }

    /* ret(v, id, status, json): zwv_return (`return` is a keyword) */
    int nat_ret(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "ret");
        const char *id = v ? strArg(vm, args, nargs, 1, "ret") : nullptr;
        double status;
        if (!id || !numArg(vm, args, nargs, 2, "ret", &status))
            return -1;
        const char *json = nargs > 3 && is_string(args[3]) ? as_cstring(args[3]) : "";
        args[0] = val_int(zwv_return(v, id, (int)status, json));
        return 1;
    }

    int nat_eval_async(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "eval_async");
        const char *js = v ? strArg(vm, args, nargs, 1, "eval_async") : nullptr;
        if (!js)
            return -1;
        if (nargs < 3 || is_nil(args[2]))
        {
            vm->runtime_error("TypeError: zwv.eval_async: a function to call with (status, json)");
            return -1;
        }
        const int ref = vm->ref(args[2]);
        args[0] = val_int(zwv_eval_async(v, js, onEval, (void *)(intptr_t)ref));
        return 1;
    }

#define ZWV_ON(name, slot)                                      \
    int nat_##name(VM *vm, Value *args, int nargs)              \
    {                                                           \
        if (!viewArg(vm, args, nargs, #name))                   \
            return -1;                                          \
        setSlot(slot, nargs > 1 ? args[1] : val_nil());         \
        return 0;                                               \
    }
    ZWV_ON(on_load, kLoad)
    ZWV_ON(on_title, kTitle)
    ZWV_ON(on_url, kUrl)
    ZWV_ON(on_console, kConsole)
    ZWV_ON(on_message, kMessage)
    ZWV_ON(on_navigation, kNavigation)

    /* mouse(v, type, x, y, button=BUTTON_NONE) */
    int nat_mouse(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "mouse");
        double type, x, y, button = 0;
        if (!v || !numArg(vm, args, nargs, 1, "mouse", &type) || !numArg(vm, args, nargs, 2, "mouse", &x) ||
            !numArg(vm, args, nargs, 3, "mouse", &y) || (nargs > 4 && !numArg(vm, args, nargs, 4, "mouse", &button)))
            return -1;
        args[0] = val_int(zwv_fire_mouse_event(v, (zwv_mouse_event_t)(int)type, (int)x, (int)y, (zwv_mouse_button_t)(int)button));
        return 1;
    }

    /* click(v, x, y): move, press and release the left button */
    int nat_click(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "click");
        double x, y;
        if (!v || !numArg(vm, args, nargs, 1, "click", &x) || !numArg(vm, args, nargs, 2, "click", &y))
            return -1;
        zwv_fire_mouse_event(v, ZWV_MOUSE_MOVED, (int)x, (int)y, ZWV_BUTTON_NONE);
        zwv_fire_mouse_event(v, ZWV_MOUSE_DOWN, (int)x, (int)y, ZWV_BUTTON_LEFT);
        args[0] = val_int(zwv_fire_mouse_event(v, ZWV_MOUSE_UP, (int)x, (int)y, ZWV_BUTTON_LEFT));
        return 1;
    }

    /* scroll(v, dx, dy, by_page=False) */
    int nat_scroll(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "scroll");
        double dx, dy;
        if (!v || !numArg(vm, args, nargs, 1, "scroll", &dx) || !numArg(vm, args, nargs, 2, "scroll", &dy))
            return -1;
        const bool page = nargs > 3 && is_bool(args[3]) && args[3].as.boolean;
        args[0] = val_int(zwv_fire_scroll_event(v, page ? ZWV_SCROLL_BY_PAGE : ZWV_SCROLL_BY_PIXEL, (int)dx, (int)dy));
        return 1;
    }

    /* key(v, type, key, mods=0) for KEY_EVENT_RAW_DOWN / KEY_EVENT_UP; type(v, text) for typed text */
    int nat_key(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "key");
        double type, key, mods = 0;
        if (!v || !numArg(vm, args, nargs, 1, "key", &type) || !numArg(vm, args, nargs, 2, "key", &key) ||
            (nargs > 3 && !numArg(vm, args, nargs, 3, "key", &mods)))
            return -1;
        args[0] = val_int(zwv_fire_key_event(v, (zwv_key_event_t)(int)type, (unsigned)mods, (int)key, nullptr));
        return 1;
    }

    int nat_type(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "type");
        const char *text = v ? strArg(vm, args, nargs, 1, "type") : nullptr;
        if (!text)
            return -1;
        args[0] = val_int(zwv_fire_key_event(v, ZWV_KEY_EVENT_CHAR, 0, 0, text));
        return 1;
    }

    /* surface_size(v) -> [width, height] in device pixels ([0, 0] before the first frame) */
    int nat_surface_size(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "surface_size");
        if (!v)
            return -1;
        int w = 0, h = 0, stride = 0;
        zwv_surface_lock_pixels(v, &w, &h, &stride);
        zwv_surface_unlock_pixels(v);
        ObjArray *list = new_array(&vm->get_gc());
        array_push(&vm->get_gc(), list, val_int(w));
        array_push(&vm->get_gc(), list, val_int(h));
        args[0] = val_obj((Obj *)list);
        return 1;
    }

    /* pixel(v, x, y) -> 0xRRGGBB at device pixel (x, y), -1 outside */
    int nat_pixel(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "pixel");
        double x, y;
        if (!v || !numArg(vm, args, nargs, 1, "pixel", &x) || !numArg(vm, args, nargs, 2, "pixel", &y))
            return -1;
        int w = 0, h = 0, stride = 0;
        const uint8_t *p = zwv_surface_lock_pixels(v, &w, &h, &stride);
        int64_t rgb = -1;
        if (p && x >= 0 && y >= 0 && x < w && y < h)
        {
            const uint8_t *q = p + (size_t)y * stride + (size_t)x * 4;
            rgb = ((int64_t)q[0] << 16) | ((int64_t)q[1] << 8) | q[2];
        }
        zwv_surface_unlock_pixels(v);
        args[0] = val_int(rgb);
        return 1;
    }

    /* dirty(v) -> [left, top, right, bottom], or nil when nothing changed since clear_dirty */
    int nat_dirty(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "dirty");
        if (!v)
            return -1;
        zwv_rect_t r;
        if (!zwv_surface_get_dirty_bounds(v, &r))
        {
            args[0] = val_nil();
            return 1;
        }
        ObjArray *list = new_array(&vm->get_gc());
        const int values[4] = {r.left, r.top, r.right, r.bottom};
        for (int i = 0; i < 4; ++i)
            array_push(&vm->get_gc(), list, val_int(values[i]));
        args[0] = val_obj((Obj *)list);
        return 1;
    }

    int nat_clear_dirty(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "clear_dirty");
        if (!v)
            return -1;
        zwv_surface_clear_dirty_bounds(v);
        return 0;
    }

    int nat_write_png(VM *vm, Value *args, int nargs)
    {
        zwv_t v = viewArg(vm, args, nargs, "write_png");
        const char *path = v ? strArg(vm, args, nargs, 1, "write_png") : nullptr;
        if (!path)
            return -1;
        args[0] = val_int(zwv_surface_write_png(v, path));
        return 1;
    }

    int nat_version(VM *, Value *args, int)
    {
        args[0] = str(zwv_version_string());
        return 1;
    }

    const NativeReg functions[] = {
        {"create", nat_create, -1},
        {"destroy", nat_destroy, 1},
        {"run", nat_run, 1},
        {"terminate", nat_terminate, 1},
        {"update", nat_update, 1},
        {"next_update_ms", nat_next_update_ms, 1},
        {"set_title", nat_set_title, 2},
        {"set_size", nat_set_size, 3},
        {"set_scale", nat_set_scale, 2},
        {"navigate", nat_navigate, 2},
        {"set_html", nat_set_html, 2},
        {"load_file", nat_load_file, 2},
        {"reload", nat_reload, 1},
        {"stop", nat_stop, 1},
        {"back", nat_back, 1},
        {"forward", nat_forward, 1},
        {"is_loading", nat_is_loading, 1},
        {"url", nat_url, 1},
        {"title", nat_title, 1},
        {"init", nat_init, 2},
        {"eval", nat_eval, 2},
        {"eval_async", nat_eval_async, 3},
        {"bind", nat_bind, 3},
        {"unbind", nat_unbind, 2},
        {"ret", nat_ret, -1},
        {"post_message", nat_post_message, 2},
        {"on_load", nat_on_load, 2},
        {"on_title", nat_on_title, 2},
        {"on_url", nat_on_url, 2},
        {"on_console", nat_on_console, 2},
        {"on_message", nat_on_message, 2},
        {"on_navigation", nat_on_navigation, 2},
        {"mouse", nat_mouse, -1},
        {"click", nat_click, 3},
        {"scroll", nat_scroll, -1},
        {"key", nat_key, -1},
        {"type", nat_type, 2},
        {"cursor", nat_cursor, 1},
        {"surface_size", nat_surface_size, 1},
        {"pixel", nat_pixel, 3},
        {"dirty", nat_dirty, 1},
        {"clear_dirty", nat_clear_dirty, 1},
        {"write_png", nat_write_png, 2},
        {"version", nat_version, 0},
    };

    NativeConst constants[] = {
        {"WINDOW", val_int(ZWV_MODE_WINDOW)},
        {"OFFSCREEN", val_int(ZWV_MODE_OFFSCREEN)},
        {"LOAD_BEGIN", val_int(ZWV_LOAD_BEGIN)},
        {"LOAD_DOM_READY", val_int(ZWV_LOAD_DOM_READY)},
        {"LOAD_FINISH", val_int(ZWV_LOAD_FINISH)},
        {"LOAD_FAIL", val_int(ZWV_LOAD_FAIL)},
        {"MOUSE_MOVED", val_int(ZWV_MOUSE_MOVED)},
        {"MOUSE_DOWN", val_int(ZWV_MOUSE_DOWN)},
        {"MOUSE_UP", val_int(ZWV_MOUSE_UP)},
        {"BUTTON_NONE", val_int(ZWV_BUTTON_NONE)},
        {"BUTTON_LEFT", val_int(ZWV_BUTTON_LEFT)},
        {"BUTTON_MIDDLE", val_int(ZWV_BUTTON_MIDDLE)},
        {"BUTTON_RIGHT", val_int(ZWV_BUTTON_RIGHT)},
        {"KEY_EVENT_RAW_DOWN", val_int(ZWV_KEY_EVENT_RAW_DOWN)},
        {"KEY_EVENT_UP", val_int(ZWV_KEY_EVENT_UP)},
        {"MOD_SHIFT", val_int(ZWV_MOD_SHIFT)},
        {"MOD_CTRL", val_int(ZWV_MOD_CTRL)},
        {"MOD_ALT", val_int(ZWV_MOD_ALT)},
        {"KEY_ENTER", val_int(ZWV_KEY_ENTER)},
        {"KEY_TAB", val_int(ZWV_KEY_TAB)},
        {"KEY_BACKSPACE", val_int(ZWV_KEY_BACKSPACE)},
        {"KEY_ESCAPE", val_int(ZWV_KEY_ESCAPE)},
        {"KEY_LEFT", val_int(ZWV_KEY_LEFT)},
        {"KEY_RIGHT", val_int(ZWV_KEY_RIGHT)},
        {"KEY_UP", val_int(ZWV_KEY_UP)},
        {"KEY_DOWN", val_int(ZWV_KEY_DOWN)},
    };

    const NativeLib lib = {
        "zwv",
        functions,
        (int)(sizeof functions / sizeof functions[0]),
        constants,
        (int)(sizeof constants / sizeof constants[0]),
        nullptr,
    };
}

ZEN_EXPORT const NativeLib *zen_open_zwv(void)
{
    return &lib;
}
