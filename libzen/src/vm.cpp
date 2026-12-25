#include "vm.h"
#include "compiler.h"
#include "debug.h"
#include "inflate.h"
#include "name_tables.h"
#include "platform_file.h"
#include "text_internal.h"
#include "zenconf.h"
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ct/vector.hpp>

/* Dynamic loading */
#if defined(__linux__) || defined(__APPLE__)
#include <dlfcn.h>
#elif defined(_WIN32)
#include <windows.h>
#endif

namespace zen
{
    /* =========================================================
    ** Default callbacks — standard C stdio
    ** ========================================================= */

    static ZenFile default_io_open(const char *path, const char *mode, void * /*ud*/)
    {
        return (ZenFile)platform_fopen(path, mode);
    }

    static long default_io_read(ZenFile file, void *buf, long size, void * /*ud*/)
    {
        return (long)fread(buf, 1, (size_t)size, (FILE *)file);
    }

    static long default_io_write(ZenFile file, const void *buf, long size, void * /*ud*/)
    {
        return (long)fwrite(buf, 1, (size_t)size, (FILE *)file);
    }

    static int64_t default_io_seek(ZenFile file, int64_t offset, int whence, void * /*ud*/)
    {
        return platform_fseek((FILE *)file, offset, whence);
    }

    static int default_io_close(ZenFile file, void * /*ud*/)
    {
        return fclose((FILE *)file);
    }

    static int default_io_exists(const char *path, void * /*ud*/)
    {
        FILE *f = platform_fopen(path, "rb");
        if (!f)
            return 0;
        fclose(f);
        return 1;
    }

    static void default_print(const char *str, int len, void * /*ud*/)
    {
        zen_write(str, (size_t)len);
    }

    static void default_print_err(const char *str, int len, void * /*ud*/)
    {
        zen_writeerr(str, (size_t)len);
    }

    ZenCallbacks zen_default_callbacks()
    {
        ZenCallbacks cb;
        cb.io.open = default_io_open;
        cb.io.read = default_io_read;
        cb.io.write = default_io_write;
        cb.io.seek = default_io_seek;
        cb.io.close = default_io_close;
        cb.io.exists = default_io_exists;
        cb.print = default_print;
        cb.print_err = default_print_err;
        cb.resolve_path = nullptr;
        cb.userdata = nullptr;
        return cb;
    }

    /* =========================================================
    ** Construtor / Destrutor
    ** ========================================================= */

    /* Host reference table: slots + a free list of released slot indices.
    ** A released slot holds a VAL_PTR pointing at kFreeSlot (an address no
    ** host Value can carry), which is how a second unref() of the same
    ** handle is recognised and ignored instead of pushing the index onto
    ** the free list twice. */
    static const char kFreeSlot = 0;
    struct VM::HostRefs
    {
        ct::Vector<Value> slots;
        ct::Vector<int> free_list;
        int live = 0;
        ct::Vector<ObjFunc *> kept_funcs; /* VM::keep_function */
        ct::Vector<ObjFiber *> guarded; /* generators with a try or a with; weak, each collection takes out the dead ones */
        ct::Vector<ObjFiber *> dropped; /* those nothing held any more while suspended inside it: closed at the next safepoint */

        static bool is_free(const Value &v)
        {
            return v.type == VAL_PTR && v.as.pointer == (void *)&kFreeSlot;
        }
        bool valid(int h) const
        {
            return h >= 0 && (size_t)h < slots.size() && !is_free(slots[(size_t)h]);
        }
    };

    VM::VM() : host_refs_(new HostRefs()), globals_(nullptr), global_names_(nullptr), num_globals_(0), globals_capacity_(0), main_fiber_(nullptr), current_fiber_(nullptr), fiber_depth_(0), run_depth_(0), external_call_stop_depth_(-1), had_error_(false), num_search_paths_(0), num_libs_(0), num_plugins_(0), selectors_(nullptr), num_selectors_(0), selectors_capacity_(0)
    {
        gc_init(&gc_);
        gc_.vm = this;
        gc_.owner = this;

        callbacks_ = zen_default_callbacks();

        /* Globals: dynamic, grow on demand via def_global. */
        globals_capacity_ = kInitGlobalCapacity;
        globals_ = (Value *)calloc(globals_capacity_, sizeof(Value));
        global_names_ = (ObjString **)calloc(globals_capacity_, sizeof(ObjString *));

        memset(search_paths_, 0, sizeof(search_paths_));
        memset(plugin_handles_, 0, sizeof(plugin_handles_));

        /* Allocate initial selector array (dynamic, grows in intern_selector). */
        selectors_capacity_ = kInitSelectorCapacity;
        selectors_ = (ObjString **)calloc(selectors_capacity_, sizeof(ObjString *));

        num_selectors_ = 0;
        init_selector_ = -1;

        init_builtin_selectors();

        /* Criar main fiber */
#ifdef ZEN_GC_SKIP_MAIN_FIBER
        const size_t before = gc_.bytes_allocated;
#endif
        main_fiber_ = new_fiber(nullptr, kMaxFrames * 16);
#ifdef ZEN_GC_SKIP_MAIN_FIBER
        gc_.fixed_bytes = gc_.bytes_allocated - before;
        gc_.next_gc += gc_.fixed_bytes;
#endif
        current_fiber_ = main_fiber_;
    }

    VM::~VM()
    {
        forget_active_vm(this); /* host code between runs would reach a freed VM through it */
#ifndef ZEN_NO_MODULE_NET
        net_close_vm_sockets(this); /* the socket table is per thread: an editor's game VM that goes leaks none */
#endif
        delete host_refs_;
        host_refs_ = nullptr;
        free(bound_types_);
        bound_types_ = nullptr;
        bound_types_n_ = 0;

        /* Close loaded plugins */
#if defined(__linux__) || defined(__APPLE__)
        for (int i = 0; i < num_plugins_; i++)
            if (plugin_handles_[i]) dlclose(plugin_handles_[i]);
#elif defined(_WIN32)
        for (int i = 0; i < num_plugins_; i++)
            if (plugin_handles_[i]) FreeLibrary((HMODULE)plugin_handles_[i]);
#endif

        /* Free search paths */
        for (int i = 0; i < num_search_paths_; i++)
            free(search_paths_[i]);
        for (int i = 0; i < num_mem_modules_; i++)
        {
            free(mem_modules_[i].name);
            free(mem_modules_[i].source);
        }
        free(mem_modules_);

        /* Free selector table (the ObjString* it holds are GC-owned and
        ** will be released by gc_sweep_all below). */
        if (selectors_)
        {
            free(selectors_);
            selectors_ = nullptr;
            selectors_capacity_ = 0;
            num_selectors_ = 0;
        init_selector_ = -1;
        }

        /* Free the per-type builtin method tables (plain uint8_t arrays,
        ** not GC-owned). */
        free(str_method_); str_method_ = nullptr;
        free(arr_method_); arr_method_ = nullptr;
        free(map_method_); map_method_ = nullptr;
        free(set_method_); set_method_ = nullptr;
        free(buf_method_); buf_method_ = nullptr;
        free(vec_method_); vec_method_ = nullptr;
        num_builtin_selectors_ = 0;

        /* Free all objects via GC sweep */
        gc_sweep_all(&gc_);

        /* Destroy pool allocator (frees all chunks) */
        arena_destroy(&gc_.arena);

        free(globals_);
        free(global_names_);
        global_index_.clear();
        selector_index_.clear();
        free(script_module_slots_);
        script_module_slots_ = nullptr;
        script_module_count_ = 0;
        globals_ = nullptr;
        global_names_ = nullptr;
        globals_capacity_ = 0;
        num_globals_ = 0;

        /* Free gray list */
        if (gc_.gray_list)
            free(gc_.gray_list);
        free(gc_.func_attrs);
        /* Free intern table (allocated with calloc, not arena) */
        if (gc_.strings)
        {
            gc_.bytes_allocated -= gc_.string_capacity * sizeof(ObjString *);
            free(gc_.strings);
        }
    }

    /* =========================================================
    ** Fiber management
    ** ========================================================= */

    ObjFiber *VM::new_fiber(ObjClosure *closure, int stack_size, int max_frames)
    {
        /* Suppress GC during fiber construction.
        ** Problem: if zen_alloc triggers GC twice, the first cycle repaints
        ** our BLACK fiber to WHITE, and the second cycle sweeps it because
        ** it's not yet reachable from any root (not in pool_ yet).
        ** Fix: bump the GC threshold so no collection happens until we're done. */
        gc_pause(&gc_);

        ObjFiber *fiber = (ObjFiber *)gc_new_obj(&gc_, sizeof(ObjFiber), OBJ_FIBER);

        /* Initialize ALL fields BEFORE linking to GC list */
        fiber->state = FIBER_READY;
        fiber->stack_capacity = 0;
        fiber->stack = nullptr;
        fiber->stack_top = nullptr;
        fiber->stack_end = nullptr;
        fiber->frame_capacity = 0;
        fiber->frames = nullptr;
        fiber->frame_count = 0;
        fiber->open_upvalues = nullptr;
        fiber->caller = nullptr;
        fiber->transfer_value = val_nil();
        fiber->yield_dest = -1;
        fiber->made_at = nullptr;
        fiber->error = nullptr;


#ifdef ZEN_SMALL_FIBERS
        /* The registers of a call start at least one slot above those of its caller: no more calls than slots. */
        if (max_frames > stack_size + 1)
            max_frames = stack_size + 1;
#endif
        /* Allocate stack and frames (GC suppressed — safe) */
        fiber->stack_capacity = stack_size;
        fiber->stack = (Value *)zen_alloc(&gc_, stack_size * sizeof(Value));
        fiber->stack_top = fiber->stack;
        fiber->stack_end = fiber->stack + stack_size;

        fiber->frame_capacity = max_frames;
        fiber->frames = (CallFrame *)zen_alloc(&gc_, max_frames * sizeof(CallFrame));

        gc_resume(&gc_);

        /* Se tiver closure, prepara o primeiro frame */
        if (closure)
        {
            fiber->frame_count = 1;
            CallFrame *frame = &fiber->frames[0];
            frame->closure = closure;
            frame->constants = closure->func->constants;
            frame->upvalues = closure->upvalues;
            frame->func = closure->func;
            frame->ip = closure->func->code;
            frame->base = fiber->stack;
            frame->ret_reg = 0;
            frame->ret_count = 0;
            fiber->stack_top = fiber->stack + closure->func->num_regs;
            /* The stack comes from the arena uninitialised, and the GC marks
            ** everything below stack_top: a register nobody wrote yet would
            ** be scanned as a stale Value. Callers copy the arguments in
            ** after this returns. (Frames pushed later clear their own
            ** registers on entry.) */
            for (Value *r = fiber->stack; r < fiber->stack_top; r++)
                *r = val_nil();
        }

        return fiber;
    }

    /* =========================================================
    ** Run
    ** ========================================================= */

    void VM::run(ObjFunc *func)
    {
        if (host_call_refused())
            return;
        /* Wrap func num closure trivial (0 upvalues).
           Pause GC: zen_alloc below can trigger a collection which would reset
           func to WHITE (it is not yet a GC root) and sweep it. */
        gc_.pause_depth++;
        ObjClosure *cl = (ObjClosure *)gc_new_obj(&gc_, sizeof(ObjClosure), OBJ_CLOSURE);
        gc_.pause_depth--;
        cl->func = func;
        cl->upvalues = nullptr;
        cl->upvalue_count = 0;

        run(cl);
    }

    /* Um script compilado e corrido de dentro de outro (um native que chama
    ** run(), como um instantiate(prefab) faria) não pode ir para o main_fiber_:
    ** o caminho normal abaixo rebobina-o, o que apagaria as frames de quem
    ** chamou. Mesmo padrão do import_script_module. */
    void VM::run_nested(ObjClosure *closure)
    {
        had_error_ = false;
        pending_exception_ = val_nil();

        ObjFiber *fiber = new_fiber(closure, 256);
        fiber->frame_count = 1;
        CallFrame *frame = &fiber->frames[0];
        frame->closure = closure;
        frame->constants = closure->func->constants;
        frame->upvalues = closure->upvalues;
        frame->func = closure->func;
        frame->ip = closure->func->code;
        frame->base = fiber->stack;
        frame->ret_reg = 0;
        frame->ret_count = 0;
        fiber->stack_top = fiber->stack + closure->func->num_regs;
        fiber->state = FIBER_RUNNING;

        /* `fiber` is not linked to the caller's, so nothing else keeps that one alive meanwhile */
        ObjFiber *saved_fiber = current_fiber_;
        const int saved_ref = ref(val_obj((Obj *)saved_fiber));
        current_fiber_ = fiber;
        run_depth_++;
        const int saved_stop_depth = external_call_stop_depth_; /* the caller's stop depth is for its own fiber */
        external_call_stop_depth_ = -1;
        execute(fiber);
        external_call_stop_depth_ = saved_stop_depth;
        run_depth_--;
        current_fiber_ = saved_fiber;
        unref(saved_ref);
    }

    void VM::run(ObjClosure *closure)
    {
        if (host_call_refused())
            return;
        /* Nested: inside another run(), or inside a script frame the host is
        ** executing through invoke()/call_fn() (a native that loads and runs a
        ** module). Restarting the main fiber here would wipe those frames. */
        if (run_depth_ > 0 || (current_fiber_ && current_fiber_->frame_count > 0))
        {
            run_nested(closure);
            return;
        }

        had_error_ = false;
        pending_exception_ = val_nil();
        fatal_error_ = false;
        /* Setup main fiber com o closure */
        main_fiber_->frame_count = 1;
        CallFrame *frame = &main_fiber_->frames[0];
        frame->closure = closure;
        frame->constants = closure->func->constants;
        frame->upvalues = closure->upvalues;
        frame->func = closure->func;
        frame->ip = closure->func->code;
        frame->base = main_fiber_->stack;
        frame->ret_reg = 0;
        frame->ret_count = 0;
        main_fiber_->stack_top = main_fiber_->stack + closure->func->num_regs;
        /* The GC marks every register below stack_top, the ones the script has not written yet too:
        ** cleared, as new_fiber does. Uncleared they held the arena's uninitialised memory in a new VM (often a
        ** freed block of an earlier VM: dangling pointers) or a previous run's values, swept since */
        for (Value *r = main_fiber_->stack; r < main_fiber_->stack_top; r++)
            *r = val_nil();
        main_fiber_->state = FIBER_RUNNING;
        current_fiber_ = main_fiber_;

        run_depth_++;
        execute(main_fiber_);
        run_depth_--;

        /* Reset fiber state for subsequent C++ API calls */
        main_fiber_->stack_top = main_fiber_->stack;
        main_fiber_->state = FIBER_RUNNING;
    }

    Value *VM::root(Value v)
    {
        ObjFiber *f = current_fiber_;
        if (f->stack_top >= f->stack + f->stack_capacity)
        {
            runtime_error("native root overflow: fiber stack is full");
            return nullptr;
        }
        Value *slot = f->stack_top++;
        *slot = v;
        return slot;
    }

    Value VM::call_native_from_cpp(ObjNative *nat, Value receiver,
                                   Value *args, int nargs, bool has_receiver,
                                   bool check_arity, ObjMap *keywords)
    {
        if (nargs < 0 || (nargs > 0 && !args))
        {
            runtime_error("native call received invalid arguments");
            return val_nil();
        }
        if (nat->generic_arity > 0)
        {
            runtime_error("'%s' is a generic native function/method and cannot be called this way",
                          nat->name ? nat->name->chars : "?");
            return val_nil();
        }

        /* ClassBuilder native methods count self in their registered arity,
        ** while NativeFn receives it at args[-1]. */
        const int expected = has_receiver && nat->arity > 0 ? nat->arity - 1 : nat->arity;
        if (check_arity && nat->arity >= 0 && nargs != expected)
        {
            runtime_error("TypeError: '%s' expected %d args but got %d",
                          nat->name ? nat->name->chars : "?", expected, nargs);
            return val_nil();
        }

        /* A zero-argument native still returns through args[0]. The public
        ** API commonly receives args=nullptr in that case, so reserve a
        ** writable result slot. Methods receive self at args[-1], matching
        ** bytecode invocation exactly. */
        const size_t offset = has_receiver ? 1u : 0u;
        const size_t value_slots = nargs > 0 ? (size_t)nargs : 1u;
        ct::Vector<Value> call_args;
        call_args.resize(offset + value_slots);
        if (has_receiver)
            call_args[0] = receiver;
        for (int i = 0; i < nargs; i++)
            call_args[offset + (size_t)i] = args[i];

        /* This is C++ storage, not a VM root. Even a GC_SAFE native must run
        ** paused through an embedding entry point. */
        gc_pause(&gc_);
        /* Its own keywords, not those of the native that is calling it (`sorted(xs, key=max)`). */
        ObjMap *const outer_kwargs = kwargs_;
        const bool outer_taken = kwargs_taken_;
        kwargs_ = keywords;
        int nret = nat->fn(this, call_args.data() + offset, nargs);
        kwargs_ = outer_kwargs;
        kwargs_taken_ = outer_taken;
        gc_resume(&gc_);
        /* Preserve the long-standing free-function embedding convention:
        ** callers that supplied args also receive the first native result in
        ** args[0]. invoke() historically used a private copy, so methods do
        ** not write back into the host's argument array. */
        if (!has_receiver && nret > 0 && nargs > 0)
            args[0] = call_args[0];
        return nret > 0 ? call_args[offset] : val_nil();
    }

    /* Run a closure from an external C++ entry point. This cannot use
    ** call_closure(): that helper intentionally assumes an active caller
    ** frame in order to calculate ret_reg. A native called directly by C++
    ** may call back into Zen while main_fiber_ has no frames at all. */
    ZEN_NOINLINE bool VM::reentry_stack_error()
    {
        if (!c_stack_low())
            return false;
        runtime_error("RecursionError: maximum recursion depth exceeded (C stack)");
        return true;
    }

    /* A finished generator never runs again: its ~18 KB of stack and frames go now instead of at the next collection
    ** (a generator expression per frame made most of the bytes that triggered collections). */
    ZEN_NOINLINE void VM::release_fiber_stack(ObjFiber *fiber)
    {
        close_upvalues(fiber, fiber->stack);
        zen_free(&gc_, fiber->stack, sizeof(Value) * fiber->stack_capacity);
        zen_free(&gc_, fiber->frames, sizeof(CallFrame) * fiber->frame_capacity);
        fiber->stack = fiber->stack_top = fiber->stack_end = nullptr;
        fiber->stack_capacity = 0;
        fiber->frames = nullptr;
        fiber->frame_capacity = 0;
        fiber->frame_count = 0;
    }

    ZEN_NOINLINE bool VM::reentry_limit(ObjFiber *fiber)
    {
        if (fiber->frame_count >= fiber->frame_capacity)
        {
            runtime_error("RecursionError: maximum recursion depth exceeded (too many frames)");
            return true;
        }
        return reentry_stack_error();
    }

    Value VM::call_closure_from_cpp(ObjClosure *cl, Value *args, int nargs, const Value *self)
    {
        if (host_call_refused() || reentry_too_deep())
            return val_nil();
        ObjFunc *func = cl->func;
        /* A bound method call: the receiver is parameter 0, ahead of the
        ** caller's arguments. Everything below works on the full count. */
        const int so = self ? 1 : 0;
        if (func->arity >= 0)
        {
            int required = func->arity - func->default_count;
            if (nargs < required || nargs > func->arity)
            {
                raise_argument_count(func, nargs);
                return val_nil();
            }
        }
        else if (nargs < (-func->arity) - 1 - func->default_count)
        {
            raise_argument_count(func, nargs);
            return val_nil();
        }

        ObjFiber *fiber = main_fiber_;
        Value *base = fiber->stack;
        if (nargs + so > fiber->stack_capacity || func->num_regs > fiber->stack_capacity)
        {
            runtime_error("stack overflow (data)");
            return val_nil();
        }
        if (self)
            base[0] = *self;
        for (int i = 0; i < nargs; i++)
            base[so + i] = args[i];
        for (int i = so + nargs; i < func->num_regs; i++)
            base[i] = val_nil();

        if (func->arity >= 0 && nargs < func->arity)
        {
            int required = func->arity - func->default_count;
            for (int i = nargs; i < func->arity; i++)
                base[so + i] = func->defaults[i - required];
        }
        else if (func->arity < 0)
        {
            int min_args = (-func->arity) - 1;
            for (int i = nargs; i < min_args && func->default_count > 0; i++)
                base[so + i] = func->defaults[i - (min_args - func->default_count)];
            gc_pause(&gc_);
            ObjArray *packed = new_tuple(&gc_, nargs - min_args);
            if (nargs > min_args)
                array_push_n(&gc_, packed, base + so + min_args, nargs - min_args);
            base[so + min_args] = val_obj((Obj *)packed);
            gc_resume(&gc_);
        }

        fiber->frame_count = 1;
        CallFrame *frame = &fiber->frames[0];
        frame->closure = cl;
        frame->constants = func->constants;
        frame->upvalues = cl->upvalues;
        frame->func = func;
        frame->ip = func->code;
        frame->base = base;
        frame->ret_reg = 0;
        frame->ret_count = 1;
        fiber->stack_top = base + func->num_regs;
        fiber->state = FIBER_RUNNING;
        current_fiber_ = fiber;

        execute(fiber);
        Value result = base[0];
        fiber->stack_top = base;
        fiber->state = FIBER_RUNNING;
        return result;
    }

    Value VM::call_global(int idx, Value *args, int nargs)
    {
        had_error_ = false;
        if (nargs < 0 || (nargs > 0 && !args))
        {
            runtime_error("call_global received invalid arguments");
            return val_nil();
        }
        if (idx < 0 || idx >= num_globals_)
        {
            runtime_error("global index %d is out of range", idx);
            return val_nil();
        }
        Value callee = globals_[idx];
        if (is_native(callee))
        {
            ObjNative *nat = as_native(callee);
            return call_native_from_cpp(nat, val_nil(), args, nargs, false);
        }
        if (is_closure(callee))
        {
            ObjClosure *cl = as_closure(callee);
            /* Same reasoning as the native branch above: a generic script
            ** function called through this C++ embedding entry point must
            ** not silently bind args[0] into the type-parameter register. */
            if (cl->func->generic_arity > 0)
            {
                runtime_error("'%s' is generic and must be called with <...> type arguments",
                              cl->func->name ? cl->func->name->chars : "?");
                return val_nil();
            }
            /* call_fn runs it on frame 0 of the main fiber when nothing is
            ** running, and as a nested call on the current fiber when the
            ** host is inside a script call (a native that calls back). */
            return call_fn(callee, args, nargs);
        }
        runtime_error("global %d is not callable", idx);
        return val_nil();
    }

    Value VM::call_global(const char *name, Value *args, int nargs)
    {
        int idx = find_global(name);
        if (idx < 0)
        {
            runtime_error("undefined global '%s'", name);
            return val_nil();
        }
        return call_global(idx, args, nargs);
    }

    /* Call any callable (closure or native) from within a native function */
    Value VM::call_fn(Value callee, Value *args, int nargs)
    {
        had_error_ = false;
        if (nargs < 0 || (nargs > 0 && !args))
        {
            runtime_error("call_fn received invalid arguments");
            return val_nil();
        }
        /* A bound method (`obj.method` read as a value) is its method with
        ** the receiver prepended as parameter 0 (native: args[-1]). */
        Value bound_self = val_nil();
        const bool bound = is_bound_method(callee);
        if (bound)
        {
            ObjBoundMethod *bm = as_bound_method(callee);
            bound_self = bm->receiver;
            callee = bm->method;
        }
        return call_fn_bound(callee, bound, bound_self, args, nargs);
    }

    /* fn with `self` as its first argument, as OP_INVOKE passes it, without
    ** making a bound method for it. */
    Value VM::call_method(Value self, Value fn, Value *args, int nargs)
    {
        had_error_ = false;
        return call_fn_bound(fn, true, self, args, nargs);
    }

    ZEN_NOINLINE bool VM::refuse_host_call()
    {
        fprintf(stderr, "[zen] RuntimeError: a native destructor called into the VM; ignored (it runs while the "
                        "collector frees objects)\n");
        return true;
    }

    Value VM::call_fn_bound(Value callee, bool bound, Value bound_self, Value *args, int nargs)
    {
        if (host_call_refused())
            return val_nil();
        if (is_native(callee))
        {
            ObjNative *nat = as_native(callee);
            /* A bound native method behaves as it does from script (OP_INVOKE
            ** does not enforce a ClassBuilder method's registered arity, and
            ** those are not registered consistently about counting self), so
            ** do not enforce it here either. */
            return call_native_from_cpp(nat, bound_self, args, nargs, bound, !bound);
        }
        if (is_closure(callee))
        {
            ObjClosure *cl = as_closure(callee);
            if (cl->func->generic_arity > 0)
            {
                runtime_error("'%s' is generic and must be called with <...> type arguments",
                              cl->func->name ? cl->func->name->chars : "?");
                return val_nil();
            }
            ObjFiber *fiber = current_fiber_;
            if (cl->func->is_generator)
            {
                /* a generator function gives its suspended fiber, as OP_CALL does */
                ObjFiber *gen = make_generator(cl, bound ? &bound_self : nullptr, args, nargs);
                if (gen)
                    gen->made_at = nullptr;
                return gen ? val_obj((Obj *)gen) : val_nil();
            }
            if (fiber->frame_count == 0)
                return call_closure_from_cpp(cl, args, nargs, bound ? &bound_self : nullptr);
            const int so = bound ? 1 : 0;
            Value *base = fiber->stack_top;
            int required_slots = nargs + so > cl->func->num_regs ? nargs + so : cl->func->num_regs;
            if (fiber->frame_count >= kStackAskDepth && reentry_limit(fiber))
                return val_nil();
            if (base + required_slots > fiber->stack + fiber->stack_capacity)
            {
                runtime_error("stack overflow while calling function from native");
                return val_nil();
            }
            if (bound)
                base[0] = bound_self;
            for (int i = 0; i < nargs; i++)
                base[so + i] = args[i];
            /* call_closure owns the common script-call contract: arity,
            ** defaults, *args packing and clearing unused registers. */
            fiber->stack_top = base + so + nargs;
            const int depth = fiber->frame_count;
            if (!call_closure(fiber, cl, nargs, 1, so))
            {
                fiber->stack_top = base;
                return val_nil();
            }
            int prev = external_call_stop_depth_;
            external_call_stop_depth_ = fiber->frame_count - 1;
            execute(fiber);
            external_call_stop_depth_ = prev;
            drop_failed_frames(fiber, depth, base);
            Value result = base[0];
            fiber->stack_top = base;
            fiber->state = FIBER_RUNNING;
            return result;
        }
        if (is_class(callee))
            return call_class(as_class(callee), args, nargs);
        return call_other(callee, bound, bound_self, args, nargs);
    }

    /* A class called by a native (`map(P, xs)`, `sorted(xs, key=P)`): a new instance, as OP_CALL makes it. */
    Value VM::call_class(ObjClass *klass, Value *args, int nargs)
    {
        if (!klass->constructable)
        {
            ct::Vector<Value> slot; /* where a call has the class, then the arguments */
            slot.push_back(val_nil());
            for (int i = 0; i < nargs; i++)
                slot.push_back(args[i]);
            return construct_other(klass, slot.data(), nargs) ? slot[0] : val_nil();
        }
        const Value init = (init_selector_ >= 0 && init_selector_ < klass->vtable_size) ? klass->vtable[init_selector_]
                                                                                         : val_nil();
        ObjClass *ctor_src = klass;
        while (ctor_src && !ctor_src->native_ctor)
            ctor_src = ctor_src->parent;
        if (is_nil(init) && !ctor_src && nargs > 0)
        {
            runtime_error("class '%s' has no init() but received %d args", klass->name->chars, nargs);
            return val_nil();
        }
        gc_pause(&gc_); /* the arguments may be only in C++ until __init__ has them in its frame */
        ObjInstance *inst = new_instance(&gc_, klass);
        const Value self = val_obj((Obj *)inst);
        const int alive = ref(self); /* __init__ may collect */
        if (ctor_src && !(is_closure(init) && as_closure(init)->func->calls_super_init))
        {
            ObjMap *const outer_kwargs = kwargs_; /* the caller's keywords (`map`, `sorted`) are not the class's */
            const bool outer_taken = kwargs_taken_;
            kwargs_ = nullptr;
            inst->native_data = ctor_src->native_ctor(this, nargs, args);
            kwargs_ = outer_kwargs;
            kwargs_taken_ = outer_taken;
        }
        gc_resume(&gc_);
        if (!had_error_ && !is_nil(init))
            call_fn_bound(init, true, self, args, nargs);
        unref(alive);
        return had_error_ ? val_nil() : self;
    }

    /* =========================================================
    ** Globals
    ** ========================================================= */

    int VM::NameIndex::find(ObjString *const *names, int count, const char *name, int len, uint32_t hash) const
    {
        if (!slots)
            return -1;
        const uint32_t mask = (uint32_t)capacity - 1;
        for (uint32_t i = hash & mask; slots[i]; i = (i + 1) & mask)
        {
            const int at = slots[i] - 1;
            if (at >= count)
                continue;
            const ObjString *s = names[at];
            if (s && s->obj.hash == hash && s->length == len && memcmp(s->chars, name, (size_t)len) == 0)
                return at;
        }
        return -1;
    }

    bool VM::NameIndex::add(ObjString *const *names, int index)
    {
        if ((used + 1) * 2 > capacity)
        {
            int32_t cap = capacity ? capacity : 1024; /* the same size again when most of it is names since dropped */
            while ((index + 1) * 4 > cap)
                cap *= 2;
            int32_t *grown = (int32_t *)calloc((size_t)cap, sizeof(int32_t));
            if (!grown)
                return false;
            const uint32_t mask = (uint32_t)cap - 1;
            for (int at = 0; at < index; at++) /* in order: the first of two equal names stays the one found */
            {
                if (!names[at])
                    continue;
                uint32_t i = names[at]->obj.hash & mask;
                while (grown[i])
                    i = (i + 1) & mask;
                grown[i] = at + 1;
            }
            free(slots);
            slots = grown;
            capacity = cap;
            used = index;
        }
        const uint32_t mask = (uint32_t)capacity - 1;
        uint32_t i = names[index]->obj.hash & mask;
        while (slots[i])
            i = (i + 1) & mask;
        slots[i] = index + 1;
        used++;
        return true;
    }

    void VM::NameIndex::clear()
    {
        free(slots);
        slots = nullptr;
        capacity = used = 0;
    }

    int VM::find_global(const char *name) const
    {
        const int len = (int)strlen(name);
        return global_index_.find(global_names_, num_globals_, name, len, hash_string(name, len));
    }

    int VM::def_global(const char *name, Value val)
    {
        int existing = find_global(name);
        if (existing >= 0)
        {
            globals_[existing] = val;
            return existing;
        }
        if (!grow_globals(num_globals_ + 1))
            return -1;
        int idx = num_globals_++;
        const int len = (int)strlen(name);
        global_names_[idx] = intern_string(&gc_, name, len, hash_string(name, len));
        if (!global_index_.add(global_names_, idx))
        {
            num_globals_--;
            runtime_error("out of memory growing globals");
            return -1;
        }
        globals_[idx] = val;
        return idx;
    }

    bool VM::grow_globals(int required)
    {
        if (required <= globals_capacity_)
            return true;
        if (required > kMaxGlobalsHard)
        {
            runtime_error("too many globals");
            return false;
        }

        int new_cap = globals_capacity_ > 0 ? globals_capacity_ : kInitGlobalCapacity;
        while (new_cap < required && new_cap < kMaxGlobalsHard)
            new_cap *= 2;
        if (new_cap < required)
            new_cap = kMaxGlobalsHard;

        Value *new_globals = (Value *)realloc(globals_, sizeof(Value) * (size_t)new_cap);
        if (!new_globals)
        {
            runtime_error("out of memory growing globals");
            return false;
        }
        ObjString **new_names = (ObjString **)realloc(global_names_, sizeof(ObjString *) * (size_t)new_cap);
        if (!new_names)
        {
            runtime_error("out of memory growing globals");
            globals_ = new_globals;
            return false;
        }

        for (int i = globals_capacity_; i < new_cap; i++)
        {
            new_globals[i] = val_nil();
            new_names[i] = nullptr;
        }
        globals_ = new_globals;
        global_names_ = new_names;
        globals_capacity_ = new_cap;
        return true;
    }

    Value VM::get_global(const char *name) const
    {
        int idx = find_global(name);
        if (idx < 0)
            return val_nil();
        Value v = globals_[idx];
        /* The embedder now holds a reference the VM cannot see. Mark string
        ** globals shared so the augmented-assign fast path never mutates a
        ** string a C++ caller kept — same rule OP_GETGLOBAL applies. */
        if (is_string(v) && is_obj(v))
            v.as.obj->flags |= OBJ_FLAG_SHARED;
        return v;
    }

    void VM::set_global(const char *name, Value val)
    {
        int idx = find_global(name);
        if (idx >= 0)
            globals_[idx] = val;
    }

    void VM::set_strict(bool on)
    {
        strict_ = on;
    }

    void VM::set_sandbox(bool on)
    {
        sandbox_ = on;
        if (!on)
            return;
        static const char *const removed[] = {"open", "input", "gc_pause", "gc_resume", "gc_tune", "collect"};
        for (const char *name : removed)
            set_global(name, val_nil());
    }

    /* --- Method selector table (vtable slots) --- */

    int VM::find_selector(const char *name, int len) const
    {
        return selector_index_.find(selectors_, num_selectors_, name, len, hash_string(name, len));
    }

    /* The class iter() makes has its two methods in `methods` only: giving them
    ** selectors when the VM starts would number them ahead of every selector a
    ** .zbc file already holds. Each gets its vtable entry the moment something
    ** interns the name (the compiler, or a file's selector table at its own slot). */
    static void bind_iterator_selector(GC *gc, ObjClass *k, ObjString *name, int slot)
    {
        bool found;
        Value m = map_get(k->methods, val_obj((Obj *)name), &found);
        if (!found)
            return;
        class_vtable_set(gc, k, slot, m);
    }

    int VM::intern_selector(const char *name, int len)
    {
        const uint32_t hash = hash_string(name, len);
        int idx = selector_index_.find(selectors_, num_selectors_, name, len, hash);
        if (idx >= 0) return idx;

        /* Grow if full. The pointer array may move; previously-returned
        ** slot indices are integers and remain valid (we never reorder). */
        if (num_selectors_ >= selectors_capacity_)
        {
            int new_cap = selectors_capacity_ ? selectors_capacity_ * 2
                                              : kInitSelectorCapacity;
            ObjString **grown = (ObjString **)realloc(selectors_,
                                  (size_t)new_cap * sizeof(ObjString *));
            if (!grown)
            {
                runtime_error("out of memory growing selector table");
                return -1;
            }
            /* Zero the new tail so any stray reads see nullptr, not garbage. */
            for (int i = selectors_capacity_; i < new_cap; i++)
                grown[i] = nullptr;
            selectors_ = grown;
            selectors_capacity_ = new_cap;
        }

        idx = num_selectors_++;
        selectors_[idx] = intern_string(&gc_, name, len, hash);
        if (!selector_index_.add(selectors_, idx))
        {
            num_selectors_--;
            runtime_error("out of memory growing selector table");
            return -1;
        }
        if (len == 8 && memcmp(name, "__init__", 8) == 0)
            init_selector_ = idx; /* constructors are found through this slot */
        if (len == 8 && iterator_classes_[ITER_PLAIN] &&
            (memcmp(name, "__iter__", 8) == 0 || memcmp(name, "__next__", 8) == 0))
            bind_iterator_selector(&gc_, iterator_classes_[ITER_PLAIN], selectors_[idx], idx);
        return idx;
    }

    /* One intern_selector() call per builtin method name, run once at
    ** construction. See BuiltinSelectors in vm.h and
    ** docs/plano-selector-dispatch-builtins.md. */
    void VM::init_builtin_selectors()
    {
#define SEL(field, name) bsel_.field = intern_selector(name, (int)(sizeof(name) - 1))
        SEL(str_len, "len");
        SEL(str_sub, "sub");
        SEL(str_find, "find");
        SEL(str_upper, "upper");
        SEL(str_lower, "lower");
        SEL(str_split, "split");
        SEL(str_trim, "trim");
        SEL(str_strip, "strip");
        SEL(str_replace, "replace");
        SEL(str_starts_with, "starts_with");
        SEL(str_startswith, "startswith");
        SEL(str_ends_with, "ends_with");
        SEL(str_endswith, "endswith");
        SEL(str_char_at, "char_at");
        SEL(str_byte_at, "byte_at");
        SEL(str_repeat, "repeat");
        SEL(str_count, "count");
        SEL(str_pad_left, "pad_left");
        SEL(str_pad_right, "pad_right");
        SEL(str_contains, "contains");
        SEL(str_reverse, "reverse");
        SEL(str_join, "join");
        SEL(str_lstrip, "lstrip");
        SEL(str_rstrip, "rstrip");
        SEL(str_title, "title");
        SEL(str_capitalize, "capitalize");
        SEL(str_swapcase, "swapcase");
        SEL(str_isalpha, "isalpha");
        SEL(str_isdigit, "isdigit");
        SEL(str_isalnum, "isalnum");
        SEL(str_isspace, "isspace");
        SEL(str_isupper, "isupper");
        SEL(str_islower, "islower");
        SEL(str_index, "index");
        SEL(str_rfind, "rfind");
        SEL(str_rindex, "rindex");
        SEL(str_center, "center");
        SEL(str_ljust, "ljust");
        SEL(str_rjust, "rjust");
        SEL(str_zfill, "zfill");
        SEL(str_splitlines, "splitlines");
        SEL(str_rsplit, "rsplit");
        SEL(str_partition, "partition");
        SEL(str_rpartition, "rpartition");
        SEL(str_format, "format");

        SEL(arr_push, "push");
        SEL(arr_append, "append");
        SEL(arr_pop, "pop");
        SEL(arr_len, "len");
        SEL(arr_remove, "remove");
        SEL(arr_insert, "insert");
        SEL(arr_slice, "slice");
        SEL(arr_reverse, "reverse");
        SEL(arr_clear, "clear");
        SEL(arr_contains, "contains");
        SEL(arr_join, "join");
        SEL(arr_sort, "sort");
        SEL(arr_index_of, "index_of");
        SEL(arr_index, "index");
        SEL(arr_dump, "dump");
        SEL(arr_count, "count");
        SEL(arr_extend, "extend");
        SEL(arr_copy, "copy");

        SEL(map_set, "set");
        SEL(map_get, "get");
        SEL(map_has, "has");
        SEL(map_delete, "delete");
        SEL(map_keys, "keys");
        SEL(map_values, "values");
        SEL(map_items, "items");
        SEL(map_size, "size");
        SEL(map_clear, "clear");
        SEL(map_dump, "dump");
        SEL(map_update, "update");
        SEL(map_setdefault, "setdefault");
        SEL(map_pop, "pop");
        SEL(map_copy, "copy");

        SEL(set_add, "add");
        SEL(set_has, "has");
        SEL(set_delete, "delete");
        SEL(set_size, "size");
        SEL(set_clear, "clear");
        SEL(set_values, "values");
        SEL(set_dump, "dump");
        SEL(set_discard, "discard");
        SEL(set_remove, "remove");
        SEL(set_issubset, "issubset");
        SEL(set_issuperset, "issuperset");
        SEL(set_isdisjoint, "isdisjoint");
        SEL(set_union, "union");
        SEL(set_intersection, "intersection");
        SEL(set_difference, "difference");
        SEL(set_symmetric_difference, "symmetric_difference");
        SEL(set_copy, "copy");

        SEL(buf_len, "len");
        SEL(buf_fill, "fill");
        SEL(buf_byte_len, "byte_len");
        SEL(buf_tolist, "tolist");
        SEL(buf_copy, "copy");
        SEL(buf_slice, "slice");
        SEL(buf_type_name, "type_name");

        SEL(vec_length, "length");
        SEL(vec_length_sq, "length_sq");
        SEL(vec_normalized, "normalized");
        SEL(vec_dot, "dot");
        SEL(vec_cross, "cross");
        SEL(vec_distance, "distance");
        SEL(vec_distance_sq, "distance_sq");
        SEL(vec_lerp, "lerp");
        SEL(vec_abs, "abs");
        SEL(vec_with_x, "with_x");
        SEL(vec_with_y, "with_y");
        SEL(vec_with_z, "with_z");
        SEL(vec_to_list, "to_list");
#undef SEL

        init_builtin_method_tables();
    }

    /* Build the per-type sel_slot -> dense id tables.
    **
    ** Runs straight after init_builtin_selectors(), so num_selectors_ is
    ** exactly the builtin count: every slot below it names a builtin method
    ** of at least one receiver type, and every slot above it is a
    ** user-defined name interned later. One table per type because a shared
    ** name interns once — `len` is a single slot that must mean STR_LEN when
    ** the receiver is a string and ARR_LEN when it is an array. */
    void VM::init_builtin_method_tables()
    {
        num_builtin_selectors_ = num_selectors_;
        const size_t n = (size_t)num_builtin_selectors_;

        str_method_ = (uint8_t *)calloc(n, 1);
        arr_method_ = (uint8_t *)calloc(n, 1);
        map_method_ = (uint8_t *)calloc(n, 1);
        set_method_ = (uint8_t *)calloc(n, 1);
        buf_method_ = (uint8_t *)calloc(n, 1);
        vec_method_ = (uint8_t *)calloc(n, 1);
        if (!str_method_ || !arr_method_ || !map_method_ || !set_method_ || !buf_method_ || !vec_method_)
        {
            /* Leave the bound at zero so every *_method() lookup returns
            ** *_NONE instead of indexing a table that was never allocated —
            ** the bound is what the accessors check, and a partial
            ** allocation here would otherwise be a null dereference on the
            ** first builtin method call. Dispatch then falls through to the
            ** "no method" error, which is survivable; a crash is not. */
            num_builtin_selectors_ = 0;
            free(str_method_); str_method_ = nullptr;
            free(arr_method_); arr_method_ = nullptr;
            free(map_method_); map_method_ = nullptr;
            free(set_method_); set_method_ = nullptr;
            free(buf_method_); buf_method_ = nullptr;
            free(vec_method_); vec_method_ = nullptr;
            runtime_error("out of memory building builtin method tables");
            return;
        }

        /* A method added to BuiltinSelectors and init_builtin_selectors() but
        ** forgotten here would silently stop dispatching — the table entry
        ** would stay 0 (*_NONE) and the call would report "no method". These
        ** pin each enum's last id, so inserting a method in the middle — which
        ** renumbers every id after it and silently remaps existing entries —
        ** is a compile error. Appending at the end does NOT trip them: bump
        ** the expected value here and add the matching MAP_METHOD line.
        ** tests/67_builtin_methods.py calls every method, so a forgotten
        ** entry fails the suite rather than shipping. */
        static_assert(STR_RPARTITION == 44, "string method enum changed: update init_builtin_method_tables()");
        static_assert(ARR_COPY == 18, "array method enum changed: update init_builtin_method_tables()");
        static_assert(MAP_COPY == 14, "map method enum changed: update init_builtin_method_tables()");
        static_assert(SET_COPY == 17, "set method enum changed: update init_builtin_method_tables()");
        static_assert(BUF_TYPE_NAME == 7, "buffer method enum changed: update init_builtin_method_tables()");
        static_assert(VEC_TO_LIST == 13, "vec method enum changed: update init_builtin_method_tables()");

#define MAP_METHOD(table, field, id) table[bsel_.field] = (uint8_t)(id)
        MAP_METHOD(str_method_, str_len, STR_LEN);
        MAP_METHOD(str_method_, str_sub, STR_SUB);
        MAP_METHOD(str_method_, str_find, STR_FIND);
        MAP_METHOD(str_method_, str_upper, STR_UPPER);
        MAP_METHOD(str_method_, str_lower, STR_LOWER);
        MAP_METHOD(str_method_, str_split, STR_SPLIT);
        MAP_METHOD(str_method_, str_trim, STR_TRIM);
        MAP_METHOD(str_method_, str_strip, STR_STRIP);
        MAP_METHOD(str_method_, str_replace, STR_REPLACE);
        MAP_METHOD(str_method_, str_starts_with, STR_STARTS_WITH);
        MAP_METHOD(str_method_, str_startswith, STR_STARTSWITH);
        MAP_METHOD(str_method_, str_ends_with, STR_ENDS_WITH);
        MAP_METHOD(str_method_, str_endswith, STR_ENDSWITH);
        MAP_METHOD(str_method_, str_char_at, STR_CHAR_AT);
        MAP_METHOD(str_method_, str_byte_at, STR_BYTE_AT);
        MAP_METHOD(str_method_, str_repeat, STR_REPEAT);
        MAP_METHOD(str_method_, str_count, STR_COUNT);
        MAP_METHOD(str_method_, str_pad_left, STR_PAD_LEFT);
        MAP_METHOD(str_method_, str_pad_right, STR_PAD_RIGHT);
        MAP_METHOD(str_method_, str_contains, STR_CONTAINS);
        MAP_METHOD(str_method_, str_reverse, STR_REVERSE);
        MAP_METHOD(str_method_, str_join, STR_JOIN);
        MAP_METHOD(str_method_, str_lstrip, STR_LSTRIP);
        MAP_METHOD(str_method_, str_rstrip, STR_RSTRIP);
        MAP_METHOD(str_method_, str_title, STR_TITLE);
        MAP_METHOD(str_method_, str_capitalize, STR_CAPITALIZE);
        MAP_METHOD(str_method_, str_swapcase, STR_SWAPCASE);
        MAP_METHOD(str_method_, str_isalpha, STR_ISALPHA);
        MAP_METHOD(str_method_, str_isdigit, STR_ISDIGIT);
        MAP_METHOD(str_method_, str_isalnum, STR_ISALNUM);
        MAP_METHOD(str_method_, str_isspace, STR_ISSPACE);
        MAP_METHOD(str_method_, str_isupper, STR_ISUPPER);
        MAP_METHOD(str_method_, str_islower, STR_ISLOWER);
        MAP_METHOD(str_method_, str_index, STR_INDEX);
        MAP_METHOD(str_method_, str_rfind, STR_RFIND);
        MAP_METHOD(str_method_, str_rindex, STR_RINDEX);
        MAP_METHOD(str_method_, str_center, STR_CENTER);
        MAP_METHOD(str_method_, str_ljust, STR_LJUST);
        MAP_METHOD(str_method_, str_rjust, STR_RJUST);
        MAP_METHOD(str_method_, str_zfill, STR_ZFILL);
        MAP_METHOD(str_method_, str_splitlines, STR_SPLITLINES);
        MAP_METHOD(str_method_, str_rsplit, STR_RSPLIT);
        MAP_METHOD(str_method_, str_partition, STR_PARTITION);
        MAP_METHOD(str_method_, str_rpartition, STR_RPARTITION);
        MAP_METHOD(str_method_, str_format, STR_FORMAT);

        MAP_METHOD(arr_method_, arr_push, ARR_PUSH);
        MAP_METHOD(arr_method_, arr_append, ARR_APPEND);
        MAP_METHOD(arr_method_, arr_pop, ARR_POP);
        MAP_METHOD(arr_method_, arr_len, ARR_LEN);
        MAP_METHOD(arr_method_, arr_remove, ARR_REMOVE);
        MAP_METHOD(arr_method_, arr_insert, ARR_INSERT);
        MAP_METHOD(arr_method_, arr_slice, ARR_SLICE);
        MAP_METHOD(arr_method_, arr_reverse, ARR_REVERSE);
        MAP_METHOD(arr_method_, arr_clear, ARR_CLEAR);
        MAP_METHOD(arr_method_, arr_contains, ARR_CONTAINS);
        MAP_METHOD(arr_method_, arr_join, ARR_JOIN);
        MAP_METHOD(arr_method_, arr_sort, ARR_SORT);
        MAP_METHOD(arr_method_, arr_index_of, ARR_INDEX_OF);
        MAP_METHOD(arr_method_, arr_index, ARR_INDEX);
        MAP_METHOD(arr_method_, arr_dump, ARR_DUMP);
        MAP_METHOD(arr_method_, arr_count, ARR_COUNT);
        MAP_METHOD(arr_method_, arr_extend, ARR_EXTEND);
        MAP_METHOD(arr_method_, arr_copy, ARR_COPY);

        MAP_METHOD(map_method_, map_set, MAP_SET);
        MAP_METHOD(map_method_, map_get, MAP_GET);
        MAP_METHOD(map_method_, map_has, MAP_HAS);
        MAP_METHOD(map_method_, map_delete, MAP_DELETE);
        MAP_METHOD(map_method_, map_keys, MAP_KEYS);
        MAP_METHOD(map_method_, map_values, MAP_VALUES);
        MAP_METHOD(map_method_, map_items, MAP_ITEMS);
        MAP_METHOD(map_method_, map_size, MAP_SIZE);
        MAP_METHOD(map_method_, map_clear, MAP_CLEAR);
        MAP_METHOD(map_method_, map_dump, MAP_DUMP);
        MAP_METHOD(map_method_, map_update, MAP_UPDATE);
        MAP_METHOD(map_method_, map_setdefault, MAP_SETDEFAULT);
        MAP_METHOD(map_method_, map_pop, MAP_POP);
        MAP_METHOD(map_method_, map_copy, MAP_COPY);

        MAP_METHOD(set_method_, set_add, SET_ADD);
        MAP_METHOD(set_method_, set_has, SET_HAS);
        MAP_METHOD(set_method_, set_delete, SET_DELETE);
        MAP_METHOD(set_method_, set_size, SET_SIZE);
        MAP_METHOD(set_method_, set_clear, SET_CLEAR);
        MAP_METHOD(set_method_, set_values, SET_VALUES);
        MAP_METHOD(set_method_, set_dump, SET_DUMP);
        MAP_METHOD(set_method_, set_discard, SET_DISCARD);
        MAP_METHOD(set_method_, set_remove, SET_REMOVE);
        MAP_METHOD(set_method_, set_issubset, SET_ISSUBSET);
        MAP_METHOD(set_method_, set_issuperset, SET_ISSUPERSET);
        MAP_METHOD(set_method_, set_isdisjoint, SET_ISDISJOINT);
        MAP_METHOD(set_method_, set_union, SET_UNION);
        MAP_METHOD(set_method_, set_intersection, SET_INTERSECTION);
        MAP_METHOD(set_method_, set_difference, SET_DIFFERENCE);
        MAP_METHOD(set_method_, set_symmetric_difference, SET_SYMMETRIC_DIFFERENCE);
        MAP_METHOD(set_method_, set_copy, SET_COPY);

        MAP_METHOD(buf_method_, buf_len, BUF_LEN);
        MAP_METHOD(buf_method_, buf_fill, BUF_FILL);
        MAP_METHOD(buf_method_, buf_byte_len, BUF_BYTE_LEN);
        MAP_METHOD(buf_method_, buf_tolist, BUF_TOLIST);
        MAP_METHOD(buf_method_, buf_copy, BUF_COPY);
        MAP_METHOD(buf_method_, buf_slice, BUF_SLICE);
        MAP_METHOD(buf_method_, buf_type_name, BUF_TYPE_NAME);

        MAP_METHOD(vec_method_, vec_length, VEC_LENGTH);
        MAP_METHOD(vec_method_, vec_length_sq, VEC_LENGTH_SQ);
        MAP_METHOD(vec_method_, vec_normalized, VEC_NORMALIZED);
        MAP_METHOD(vec_method_, vec_dot, VEC_DOT);
        MAP_METHOD(vec_method_, vec_cross, VEC_CROSS);
        MAP_METHOD(vec_method_, vec_distance, VEC_DISTANCE);
        MAP_METHOD(vec_method_, vec_distance_sq, VEC_DISTANCE_SQ);
        MAP_METHOD(vec_method_, vec_lerp, VEC_LERP);
        MAP_METHOD(vec_method_, vec_abs, VEC_ABS);
        MAP_METHOD(vec_method_, vec_with_x, VEC_WITH_X);
        MAP_METHOD(vec_method_, vec_with_y, VEC_WITH_Y);
        MAP_METHOD(vec_method_, vec_with_z, VEC_WITH_Z);
        MAP_METHOD(vec_method_, vec_to_list, VEC_TO_LIST);
#undef MAP_METHOD
    }

    int VM::def_native(const char *name, NativeFn fn, int arity, int flags)
    {
        ObjString *s = intern_string(&gc_, name, (int)strlen(name),
                                     hash_string(name, (int)strlen(name)));
        ObjNative *nat = new_native(&gc_, fn, arity, s, flags);
        return def_global(name, val_obj((Obj *)nat));
    }

    /* =========================================================
    ** Module registry
    ** ========================================================= */

    void VM::register_lib(const NativeLib *lib)
    {
        if (num_libs_ < MAX_LIBS)
            libs_[num_libs_++] = lib;
    }

    const NativeLib *VM::find_lib(const char *name) const
    {
        for (int i = 0; i < num_libs_; i++)
            if (strcmp(libs_[i]->name, name) == 0)
                return libs_[i];
        return nullptr;
    }

    int VM::open_lib_globals(const NativeLib *lib, bool warn_shadows)
    {
        /* Pause GC during lib registration — multiple allocations happen
           (classes, maps, natives) and intermediate objects may not yet
           be reachable from any root. */
        gc_pause(&gc_);

        /* Run init_fn FIRST (it may register helper globals like classes).
           base is then set to the index where module functions start, so
           that compiler dot-access (module.fn → base + f) is correct. */
        if (lib->init_fn)
            lib->init_fn(this);
        int base = num_globals_;
        bool is_base = (strcmp(lib->name, "base") == 0);
        for (int i = 0; i < lib->num_functions; i++)
        {
            /* Always force-allocate a new slot, even if a global with this name
               already exists (e.g. a built-in called "error" or "warn").
               The compiler accesses module functions via explicit index (base + f),
               so each function MUST occupy exactly slot base + f. */
            const char *fname = lib->functions[i].name;

            /* For non-base modules, store qualified name ("math.sin") so that
               bytecode round-trip doesn't collide with homonymous globals. */
            char qbuf[256];
            const char *global_name = fname;
            int nlen;
            if (!is_base)
            {
                snprintf(qbuf, sizeof(qbuf), "%s.%s", lib->name, fname);
                global_name = qbuf;
            }
            nlen = (int)strlen(global_name);

            if (warn_shadows && find_global(global_name) >= 0)
                fprintf(stderr, "[zen warning] module '%s': function '%s' shadows an existing global\n",
                        lib->name, fname);
            if (!grow_globals(num_globals_ + 1))
                return base;
            int idx = num_globals_++;
            ObjString *s = intern_string(&gc_, global_name, nlen, hash_string(global_name, nlen));
            int nat_flags = lib->functions[i].flags;
            if (is_base && (nat_flags >> 8) == 0 && lib->functions[i].arity >= 0)
                nat_flags |= ZEN_NATIVE_MAX(lib->functions[i].arity);
            ObjNative *nat = new_native(&gc_, lib->functions[i].fn, lib->functions[i].arity, s, nat_flags);
            global_names_[idx] = s;
            globals_[idx] = val_obj((Obj *)nat);
            if (!global_index_.add(global_names_, idx))
            {
                num_globals_--;
                runtime_error("out of memory growing globals");
                return base;
            }
        }
        for (int i = 0; i < lib->num_constants; i++)
        {
            if (!is_base)
            {
                char qbuf[256];
                snprintf(qbuf, sizeof(qbuf), "%s.%s", lib->name, lib->constants[i].name);
                def_global(qbuf, lib->constants[i].value);
            }
            else
            {
                def_global(lib->constants[i].name, lib->constants[i].value);
            }
        }
        gc_resume(&gc_);
        return base;
    }

    void VM::open_lib(const NativeLib *lib)
    {
        register_lib(lib);
        open_lib_globals(lib);
    }

    void VM::resolve_native_globals()
    {
        /* For each global that is nil, try to find a matching native function
           or constant in the registered libraries and install it.
           This is needed after loading bytecode: imports are resolved at compile
           time (open_lib_globals), but bytecode doesn't serialize native values. */

        /* Ensure all lib init functions have run (they may lazily initialize
           constant tables, e.g. math_constants). */
        for (int li = 0; li < num_libs_; li++)
            if (libs_[li]->init_fn)
                libs_[li]->init_fn(this);

        for (int i = 0; i < num_globals_; i++)
        {
            if (!is_nil(globals_[i]))
                continue;
            if (!global_names_[i])
                continue;
            const char *name = global_names_[i]->chars;
            int name_len = global_names_[i]->length;

            /* Check for qualified name: "module.func" */
            const char *dot = strchr(name, '.');
            if (dot)
            {
                /* Qualified: search only the lib whose name matches the prefix */
                int lib_name_len = (int)(dot - name);
                const char *func_name = dot + 1;

                for (int li = 0; li < num_libs_; li++)
                {
                    const NativeLib *lib = libs_[li];
                    if ((int)strlen(lib->name) != lib_name_len ||
                        strncmp(lib->name, name, lib_name_len) != 0)
                        continue;

                    bool found = false;
                    for (int fi = 0; fi < lib->num_functions; fi++)
                    {
                        if (strcmp(lib->functions[fi].name, func_name) == 0)
                        {
                            ObjString *s = intern_string(&gc_, name, name_len,
                                                         hash_string(name, name_len));
                            ObjNative *nat = new_native(&gc_, lib->functions[fi].fn,
                                                        lib->functions[fi].arity, s,
                                                        lib->functions[fi].flags);
                            globals_[i] = val_obj((Obj *)nat);
                            found = true;
                            break;
                        }
                    }
                    if (found) break;

                    if (lib->constants)
                    {
                        for (int ci = 0; ci < lib->num_constants; ci++)
                        {
                            if (strcmp(lib->constants[ci].name, func_name) == 0)
                            {
                                globals_[i] = lib->constants[ci].value;
                                found = true;
                                break;
                            }
                        }
                    }
                    break; /* only one lib can match the prefix */
                }
            }
            else
            {
                /* Unqualified: linear search all libs (base lib behavior) */
                for (int li = 0; li < num_libs_; li++)
                {
                    const NativeLib *lib = libs_[li];
                    bool found = false;

                    for (int fi = 0; fi < lib->num_functions; fi++)
                    {
                        if (strcmp(lib->functions[fi].name, name) == 0)
                        {
                            ObjString *s = intern_string(&gc_, name, name_len,
                                                         hash_string(name, name_len));
                            ObjNative *nat = new_native(&gc_, lib->functions[fi].fn,
                                                        lib->functions[fi].arity, s,
                                                        lib->functions[fi].flags);
                            globals_[i] = val_obj((Obj *)nat);
                            found = true;
                            break;
                        }
                    }
                    if (found) break;

                    if (lib->constants)
                    {
                        for (int ci = 0; ci < lib->num_constants; ci++)
                        {
                            if (strcmp(lib->constants[ci].name, name) == 0)
                            {
                                globals_[i] = lib->constants[ci].value;
                                found = true;
                                break;
                            }
                        }
                    }
                    if (found) break;
                }
            }
        }
    }

    /* =========================================================
    ** try_load_plugin — fallback when find_lib fails.
    **
    ** Searches for <name>.so (Linux), <name>.dylib (macOS),
    ** or <name>.dll (Windows) in search paths and CWD.
    **
    ** The shared library must export:
    **   extern "C" const NativeLib* zen_open_<name>(void);
    **
    ** Returns the NativeLib* on success (already registered),
    ** or nullptr on failure (no error raised — caller handles it).
    ** ========================================================= */
    const NativeLib *VM::try_load_plugin(const char *name)
    {
        if (!plugins_enabled_)
            return nullptr;
#if defined(__linux__) || defined(__APPLE__) || defined(_WIN32)
        if (num_plugins_ >= MAX_PLUGINS)
            return nullptr;

        /* Determine extension */
#if defined(__APPLE__)
        const char *ext = ".dylib";
#elif defined(_WIN32)
        const char *ext = ".dll";
#else
        const char *ext = ".so";
#endif

        /* Build symbol name: zen_open_<name> */
        char sym_name[80];
        snprintf(sym_name, sizeof(sym_name), "zen_open_%s", name);

        /* Try paths: CWD first, then search_paths_ */
        char path[512];
        void *handle = nullptr;

        /* Try: ./<name>.so */
        snprintf(path, sizeof(path), "./%s%s", name, ext);
#if defined(_WIN32)
        handle = (void *)LoadLibraryA(path);
#else
        handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
#endif

        /* Try search paths */
        if (!handle)
        {
            for (int i = 0; i < num_search_paths_ && !handle; i++)
            {
                int dlen = (int)strlen(search_paths_[i]);
                if (dlen > 0 && search_paths_[i][dlen - 1] == '/')
                    snprintf(path, sizeof(path), "%s%s%s", search_paths_[i], name, ext);
                else
                    snprintf(path, sizeof(path), "%s/%s%s", search_paths_[i], name, ext);
#if defined(_WIN32)
                handle = (void *)LoadLibraryA(path);
#else
                handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
#endif
            }
        }

        if (!handle)
        {
#if !defined(_WIN32)
            /* A plugin file that is there but does not load (a missing library, no room for its static TLS) is told,
            ** not hidden behind "No module named". */
            const char *why = dlerror();
            if (why && !strstr(why, "No such file"))
                fprintf(stderr, "zen: plugin '%s' did not load: %s\n", name, why);
#endif
            return nullptr;
        }

        /* Find the opener symbol */
        typedef const NativeLib *(*OpenFn)(void);
        OpenFn opener;
#if defined(_WIN32)
        opener = (OpenFn)GetProcAddress((HMODULE)handle, sym_name);
#else
        opener = (OpenFn)dlsym(handle, sym_name);
#endif

        if (!opener)
        {
            /* Symbol not found — close handle */
#if defined(_WIN32)
            FreeLibrary((HMODULE)handle);
#else
            dlclose(handle);
#endif
            return nullptr;
        }

        /* Call opener to get NativeLib */
        const NativeLib *lib = opener();
        if (!lib)
        {
#if defined(_WIN32)
            FreeLibrary((HMODULE)handle);
#else
            dlclose(handle);
#endif
            return nullptr;
        }

        /* Register plugin handle and library */
        plugin_handles_[num_plugins_++] = handle;
        register_lib(lib);
        return lib;

#else
        /* WASM/other — no dynamic loading */
        (void)name;
        return nullptr;
#endif
    }

    /* =========================================================
    ** Strings
    ** ========================================================= */

    bool VM::set_debug_hook(DebugHook hook, void *user)
    {
#if !ZEN_DEBUG_HOOK
        if (hook)
            return false;
#endif
        debug_hook_ = hook;
        debug_user_ = user;
        debug_func_ = nullptr;
        debug_line_ = -1;
        debug_depth_ = -1;
        return true;
    }

    void VM::debug_step(ObjFiber *fiber)
    {
        if (!debug_hook_ || in_debug_hook_ || !fiber || fiber->frame_count <= 0)
            return;
        const CallFrame &frame = fiber->frames[fiber->frame_count - 1];
        ObjFunc *fn = frame.func;
        if (!fn || !fn->lines || frame.ip < fn->code || frame.ip >= fn->code + fn->code_count)
            return;
        const int line = fn->lines[frame.ip - fn->code];
        if (line == debug_line_ && fn == debug_func_ && fiber->frame_count == debug_depth_)
            return;
        debug_line_ = line;
        debug_func_ = fn;
        debug_depth_ = fiber->frame_count;
        in_debug_hook_ = true;
        debug_hook_(this, debug_user_);
        in_debug_hook_ = false;
    }

    const CallFrame *VM::debug_frame(int depth) const
    {
        const ObjFiber *fiber = current_fiber_;
        if (!fiber || depth < 0 || depth >= fiber->frame_count)
            return nullptr;
        return &fiber->frames[fiber->frame_count - 1 - depth];
    }

    int VM::debug_frame_count() const
    {
        return current_fiber_ ? current_fiber_->frame_count : 0;
    }

    ObjFunc *VM::debug_frame_function(int depth) const
    {
        const CallFrame *frame = debug_frame(depth);
        return frame ? frame->func : nullptr;
    }

    int VM::debug_frame_line(int depth) const
    {
        const CallFrame *frame = debug_frame(depth);
        const ObjFunc *fn = frame ? frame->func : nullptr;
        if (!fn || !fn->lines || fn->code_count <= 0)
            return 0;
        long pc = frame_pc(current_fiber_, current_fiber_->frame_count - 1 - depth);
        pc = pc < 0 ? 0 : (pc >= fn->code_count ? fn->code_count - 1 : pc);
        return fn->lines[pc];
    }

    const LocVar *VM::debug_local(int depth, int index) const
    {
        const CallFrame *frame = debug_frame(depth);
        const ObjFunc *fn = frame ? frame->func : nullptr;
        if (!fn || index < 0)
            return nullptr;
        const long pc = frame_pc(current_fiber_, current_fiber_->frame_count - 1 - depth);
        for (int i = 0; i < fn->locvar_count; i++)
        {
            const LocVar &var = fn->locvars[i];
            if (pc >= var.start_pc && pc < var.end_pc && index-- == 0)
                return &var;
        }
        return nullptr;
    }

    int VM::debug_local_count(int depth) const
    {
        int count = 0;
        while (debug_local(depth, count))
            ++count;
        return count;
    }

    const char *VM::debug_local_name(int depth, int index) const
    {
        const LocVar *var = debug_local(depth, index);
        return var && var->name ? var->name->chars : "";
    }

    Value VM::debug_local_value(int depth, int index) const
    {
        const LocVar *var = debug_local(depth, index);
        const CallFrame *frame = debug_frame(depth);
        return var && frame ? frame->base[var->reg] : val_nil();
    }

    bool VM::debug_set_local(int depth, int index, Value v)
    {
        const LocVar *var = debug_local(depth, index);
        const CallFrame *frame = debug_frame(depth);
        if (!var || !frame)
            return false;
        if (is_string(v))
            v.as.obj->flags |= OBJ_FLAG_SHARED; /* the host may hold it too: `s += x` must not change it in place */
        frame->base[var->reg] = v; /* an open upvalue points at the register */
        return true;
    }

    ObjString *VM::make_string(const char *str, int length)
    {
        if (length < 0)
            length = (int)strlen(str);
        return new_string(&gc_, str, length);
    }

    /* =========================================================
    ** GC
    ** ========================================================= */

    void VM::collect()
    {
        gc_collect(this);
    }

    /* `collect()` in a script. One pause is that call's own; more means a native further out (map, sort, a
    ** __hash__ inside a dict) holds objects only in C++ variables, which a collection would free under it: the
    ** collection waits for the first safe point after the pauses end. */
    void VM::collect_from_script()
    {
        if (gc_.pause_depth > 1)
            gc_.pause_saved_next_gc = 0;
        else
            gc_collect(this);
    }

    void VM::set_gc_tuning(size_t min_threshold_bytes, float grow_factor)
    {
        if (min_threshold_bytes < kGCFloorThreshold)
            min_threshold_bytes = kGCFloorThreshold;
        /* also catches NaN */
        if (!(grow_factor >= 1.0f))
            grow_factor = 1.0f;
        if (grow_factor > 1024.0f)
            grow_factor = 1024.0f;

        size_t old_min = gc_.min_threshold;
        gc_.min_threshold = min_threshold_bytes;
        gc_.grow_factor = grow_factor;

        /* The pending threshold lives in next_gc, or in the saved slot while
        ** the collector is paused (next_gc is then the "never" sentinel). */
        size_t &pending = gc_.pause_depth > 0 ? gc_.pause_saved_next_gc : gc_.next_gc;
        if (min_threshold_bytes > old_min && pending < min_threshold_bytes)
            pending = min_threshold_bytes;
    }

    void VM::gc_tuning(size_t *min_out, float *factor_out) const
    {
        if (min_out)
            *min_out = gc_.min_threshold;
        if (factor_out)
            *factor_out = gc_.grow_factor;
    }

    void VM::keep_function(ObjFunc *func)
    {
        host_refs_->kept_funcs.push_back(func);
    }

    void VM::release_function(ObjFunc *func)
    {
        ct::Vector<ObjFunc *> &kept = host_refs_->kept_funcs;
        for (size_t i = kept.size(); i-- > 0;)
        {
            if (kept[i] != func)
                continue;
            kept[i] = kept[kept.size() - 1];
            kept.pop_back();
            if (debug_func_ == func)
                debug_func_ = nullptr; /* its address can be reused */
            return;
        }
    }

    int VM::kept_function_count() const
    {
        return (int)host_refs_->kept_funcs.size();
    }

    int VM::ref(Value v)
    {
        HostRefs &r = *host_refs_;
        r.live++;
        if (r.free_list.size() > 0)
        {
            int h = r.free_list[r.free_list.size() - 1];
            r.free_list.pop_back();
            r.slots[(size_t)h] = v;
            return h;
        }
        r.slots.push_back(v);
        return (int)r.slots.size() - 1;
    }

    Value VM::deref(int h) const
    {
        return host_refs_->valid(h) ? host_refs_->slots[(size_t)h] : val_nil();
    }

    void VM::unref(int h)
    {
        HostRefs &r = *host_refs_;
        if (!r.valid(h))
            return; /* already released or never issued: ignore */
        r.slots[(size_t)h] = val_ptr((void *)&kFreeSlot);
        r.free_list.push_back(h);
        r.live--;
    }

    int VM::ref_count() const
    {
        return host_refs_->live;
    }

    void VM::set_bound_class(int type_id, ObjClass *klass)
    {
        if (type_id <= 0)
            return;
        if (type_id >= bound_types_n_)
        {
            const int32_t n = type_id + 8;
            ObjClass **grown = (ObjClass **)realloc(bound_types_, sizeof(ObjClass *) * (size_t)n);
            if (!grown)
            {
                runtime_error("MemoryError: cannot record a bound class");
                return;
            }
            for (int32_t i = bound_types_n_; i < n; i++)
                grown[i] = nullptr;
            bound_types_ = grown;
            bound_types_n_ = n;
        }
        bound_types_[type_id] = klass;
        if (klass)
            klass->cpp_type_id = type_id;
    }

    void VM::gc_mark_roots()
    {
        GC *gc = &gc_;

        /* 0. Host references (vm.ref). Freed slots hold a VAL_PTR, which
        ** gc_mark_value ignores. */
        for (size_t i = 0; i < host_refs_->slots.size(); i++)
            gc_mark_value(gc, host_refs_->slots[i]);
        for (size_t i = 0; i < host_refs_->kept_funcs.size(); i++)
            gc_mark_obj(gc, (Obj *)host_refs_->kept_funcs[i]);
        /* the classes zen_bind bound in this VM: wrap() hands them out even if the script drops the name */
        for (int32_t i = 0; i < bound_types_n_; i++)
            if (bound_types_[i])
                gc_mark_obj(gc, (Obj *)bound_types_[i]);

        if (kw_extras_)
            gc_mark_obj(gc, (Obj *)kw_extras_);
        gc_mark_value(gc, pending_exception_);
        if (sort_hold_)
            gc_mark_obj(gc, (Obj *)sort_hold_);
        for (size_t i = 0; i < host_refs_->dropped.size(); i++)
            gc_mark_obj(gc, (Obj *)host_refs_->dropped[i]);
        for (int i = 0; i < EXC_COUNT; i++)
            if (exception_classes_[i])
                gc_mark_obj(gc, (Obj *)exception_classes_[i]);
        for (ObjClass *k : iterator_classes_)
            if (k)
                gc_mark_obj(gc, (Obj *)k);
        mark_late_builtins();

        /* 1. Mark globals (values and names) */
        for (int i = 0; i < num_globals_; i++)
        {
            gc_mark_value(gc, globals_[i]);
            if (global_names_[i])
                gc_mark_obj(gc, (Obj *)global_names_[i]);
        }

        /* 1b. Method selector names: interned strings that only selectors_
        ** refers to (the builtin method names, for one). Unmarked they would
        ** be swept and find_selector() would read freed memory. */
        for (int i = 0; i < num_selectors_; i++)
            if (selectors_[i])
                gc_mark_obj(gc, (Obj *)selectors_[i]);

        for (int i = 0; i < 256; i++)
            if (gc->char_strings[i])
                gc_mark_obj(gc, (Obj *)gc->char_strings[i]);

        /* 2. Mark all fibers (main + current + any others reachable from them) */
        if (main_fiber_)
            gc_mark_obj(gc, (Obj *)main_fiber_);
        if (current_fiber_ && current_fiber_ != main_fiber_)
            gc_mark_obj(gc, (Obj *)current_fiber_);
    }

    /* =========================================================
    ** Upvalues
    ** ========================================================= */

    ObjUpvalue *VM::capture_upvalue(ObjFiber *fiber, Value *local)
    {
        /* Procura upvalue aberto que já aponta para este slot */
        ObjUpvalue *prev = nullptr;
        ObjUpvalue *upval = fiber->open_upvalues;

        while (upval && upval->location > local)
        {
            prev = upval;
            upval = upval->next;
        }

        if (upval && upval->location == local)
        {
            return upval; /* Já existe — reutiliza */
        }

        /* Cria novo upvalue */
        ObjUpvalue *created = (ObjUpvalue *)gc_new_obj(&gc_, sizeof(ObjUpvalue), OBJ_UPVALUE);
        created->location = local;
        created->closed = val_nil();
        created->next = upval;

        /* Insere na lista ordenada por location (desc) */
        if (prev)
        {
            prev->next = created;
        }
        else
        {
            fiber->open_upvalues = created;
        }

        return created;
    }

    void VM::close_upvalues(ObjFiber *fiber, Value *last)
    {
        while (fiber->open_upvalues && fiber->open_upvalues->location >= last)
        {
            ObjUpvalue *upval = fiber->open_upvalues;
            upval->closed = *upval->location;
            upval->location = &upval->closed;
            fiber->open_upvalues = upval->next;
        }
    }

    /* =========================================================
    ** Call helpers
    ** ========================================================= */

    bool VM::call_closure(ObjFiber *fiber, ObjClosure *closure, int nargs, int nresults, int so)
    {
        if (fiber->frame_count >= fiber->frame_capacity)
        {
            runtime_error("stack overflow (too many frames)");
            return false;
        }

        ObjFunc *func = closure->func;
        /* Verificar arity: negative = variadic def f(a, *args) -> arity=-(a+1) */
        if (func->arity >= 0)
        {
            int required = func->arity - func->default_count;
            if (nargs < required || nargs > func->arity)
            {
                raise_argument_count(func, nargs);
                return false;
            }
        }
        else
        {
            /* variadic: minimum required = (-arity - 1) */
            int min_args = (-func->arity) - 1 - func->default_count;
            if (nargs < min_args)
            {
                raise_argument_count(func, nargs);
                return false;
            }
        }

        CallFrame *frame = &fiber->frames[fiber->frame_count++];
        frame->closure = closure;
        frame->constants = closure->func->constants;
        frame->upvalues = closure->upvalues;
        frame->func = func;
        frame->ip = func->code;
        /* Args já estão no stack — base aponta para o início */
        frame->base = fiber->stack_top - nargs - so;
        frame->ret_reg = (int)(frame->base - fiber->frames[fiber->frame_count - 2].base);
        frame->ret_count = nresults;

        /* Expandir stack_top para cobrir registos da nova func */
        fiber->stack_top = frame->base + func->num_regs;

        /* Apply defaults for missing trailing args (stack already expanded above) */
        if (func->arity >= 0 && nargs < func->arity)
        {
            int required = func->arity - func->default_count;
            for (int di = nargs; di < func->arity; di++)
                frame->base[so + di] = func->defaults[di - required];
        }

        /* Pack *args: collect excess args into ObjArray at last param slot */
        if (func->arity < 0)
        {
            int min_args = (-func->arity) - 1; /* regular params before *args */
            int extra    = nargs - min_args;    /* number of values to pack */
            for (int i = nargs; i < min_args && func->default_count > 0; i++)
                frame->base[so + i] = func->defaults[i - (min_args - func->default_count)];
            gc_pause(&gc_);
            ObjArray *arr = new_tuple(&gc_, extra);
            if (extra > 0)
                array_push_n(&gc_, arr, frame->base + so + min_args, extra);
            frame->base[so + min_args] = val_obj((Obj *)arr);
            gc_resume(&gc_);
        }

        /* Clear unused regs so GC never sees stale Values */
        {
            int used = so + (func->arity < 0 ? ((-func->arity - 1) + 1) : func->arity);
            for (int i = used; i < func->num_regs; i++)
                frame->base[i] = val_nil();
        }

        return true;
    }

    bool VM::call_value(ObjFiber *fiber, Value callee, int nargs, int nresults)
    {
        if (is_obj(callee))
        {
            switch (callee.as.obj->type)
            {
            case OBJ_CLOSURE:
                return call_closure(fiber, as_closure(callee), nargs, nresults);
            case OBJ_NATIVE:
            {
                ObjNative *nat = as_native(callee);
                if (nat->generic_arity > 0)
                {
                    runtime_error("'%s' is a generic native function and cannot be called this way",
                                  nat->name ? nat->name->chars : "?");
                    return false;
                }
                Value *args = fiber->stack_top - nargs;
                /* GC-safe natives run with the collector live — anything they
                ** vm->root() sits above stack_top and gets marked. Everyone
                ** else keeps the pause. Either way the top is restored, so
                ** roots die with the call. */
                Value *saved_top = fiber->stack_top;
                const bool paused = !(nat->flags & ZEN_NATIVE_GC_SAFE);
                if (paused)
                    gc_pause(&gc_);
                int nret = nat->fn(this, args, nargs);
                if (paused)
                    gc_resume(&gc_);
                fiber->stack_top = saved_top;
                /* Coloca resultado onde estava o callable */
                fiber->stack_top -= nargs;
                *(fiber->stack_top - 1) = (nret > 0) ? args[0] : val_nil();
                return true;
            }
            default:
                break;
            }
        }
        runtime_error("value is not callable");
        return false;
    }

    /* =========================================================
    ** Fiber resume/yield
    ** ========================================================= */

    Value VM::resume_fiber(ObjFiber *fiber, Value val)
    {
        if (host_call_refused())
            return val_nil();
        had_error_ = false;
        if (fiber->state == FIBER_DONE || fiber->state == FIBER_ERROR)
        {
            runtime_error("cannot resume finished fiber");
            return val_nil();
        }

        ObjFiber *caller = current_fiber_;
        fiber->caller = caller;
        fiber->transfer_value = val;
        fiber->state = FIBER_RUNNING;
        current_fiber_ = fiber;

        const int saved_stop_depth = external_call_stop_depth_; /* the caller's stop depth is for its own fiber */
        external_call_stop_depth_ = -1;
        execute(fiber);
        external_call_stop_depth_ = saved_stop_depth;

        /* Restore whichever fiber was running before this call — the same
        ** hand-back OP_RESUME/OP_AWAIT do for the in-script equivalent.
        ** Without it current_fiber_ is left pointing at a finished/errored
        ** fiber, so the next runtime_error() from the host's own fiber
        ** would attach its message and stack trace to the wrong one. */
        current_fiber_ = caller;
        if (caller)
            caller->state = FIBER_RUNNING;

        if (had_error_ || fiber->state == FIBER_ERROR)
        {
            /* The error was already reported — via runtime_error(), from
            ** inside execute() — at the point it happened. transfer_value
            ** was never produced by a normal return/yield, so handing it
            ** back would let the host read stale or garbage data instead
            ** of seeing the failure. */
            had_error_ = true;
            return val_nil();
        }

        return fiber->transfer_value;
    }

    /* The arity rules and the layout are call_closure's (so = 1 when `self` sits
    ** in front of the parameters); the fiber is what OP_CALL has always made for a
    ** generator function. */
    ObjFiber *VM::make_generator(ObjClosure *cl, const Value *self, const Value *args, int nargs)
    {
        ObjFunc *func = cl->func;
        const int so = self ? 1 : 0;
        if (func->arity >= 0)
        {
            const int required = func->arity - func->default_count;
            if (nargs < required || nargs > func->arity)
            {
                raise_argument_count(func, nargs);
                return nullptr;
            }
        }
        else if (nargs < (-func->arity) - 1 - func->default_count)
        {
            raise_argument_count(func, nargs);
            return nullptr;
        }

        int stack = func->num_regs < 256 ? 256 : func->num_regs;
        if (stack < so + nargs + 1)
            stack = so + nargs + 1;
        /* No more frames than stack slots: 2000 frames (112 KB) a generator ran 20000 live generators out of
        ** address space. */
        ObjFiber *gen = new_fiber(cl, stack, stack < kMaxFrames ? stack : kMaxFrames);
        gen->obj.flags |= OBJ_FLAG_RELEASE_DONE;
        if (func->handler_count > 0)
            host_refs_->guarded.push_back(gen); /* its `finally` has to run when nothing holds it any more */
        Value *base = gen->frames[0].base;
        if (self)
            base[0] = *self;
        for (int i = 0; i < nargs; i++)
            base[so + i] = args[i];

        if (func->arity >= 0)
        {
            const int required = func->arity - func->default_count;
            for (int di = nargs; di < func->arity; di++)
                base[so + di] = func->defaults[di - required];
        }
        else
        {
            const int min_args = (-func->arity) - 1;
            for (int i = nargs; i < min_args && func->default_count > 0; i++)
                base[so + i] = func->defaults[i - (min_args - func->default_count)];
            const int extra = nargs - min_args;
            gc_pause(&gc_);
            ObjArray *rest = new_tuple(&gc_, extra);
            if (extra > 0)
                array_push_n(&gc_, rest, base + so + min_args, extra);
            base[so + min_args] = val_obj((Obj *)rest);
            gc_resume(&gc_);
        }
        if (kw_extras_ && func->has_kwargs) /* the first instruction is OP_KWTAKE: left where it would put them */
        {
            base[ZEN_A(func->code[0])] = val_obj((Obj *)kw_extras_);
            kw_extras_ = nullptr;
        }
        gen->state = FIBER_SUSPENDED;
        if (current_fiber_ && current_fiber_->frame_count > 0)
            gen->made_at = current_fiber_->frames[current_fiber_->frame_count - 1].ip + 1;
        return gen;
    }

    /* The generator a suspended one gets its items from: `yield from` compiles to COLD_DELEGATE, a jump, the yield. */
    ObjFiber *VM::delegated_to(ObjFiber *gen)
    {
        if (gen->state != FIBER_SUSPENDED || gen->yield_dest < 0 || gen->frame_count <= 0)
            return nullptr;
        const CallFrame &frame = gen->frames[gen->frame_count - 1];
        if (frame.ip - frame.func->code < 3 || ZEN_OP(frame.ip[-1]) != OP_YIELD)
            return nullptr;
        const int from = (int)ZEN_A(frame.ip[-1]) - 2;
        if (from < 0 || frame.ip[-3] != ZEN_ENCODE(OP_COLD, from + 4, from, COLD_DELEGATE) || !is_fiber(frame.base[from]))
            return nullptr;
        return as_fiber(frame.base[from]);
    }

    /* Suspended at a yield with a `finally`, a `with` or an `except` around it: closing it runs script. */
    static bool waits_in_try(ObjFiber *gen)
    {
        if (gen->state != FIBER_SUSPENDED || gen->yield_dest < 0 || gen->frame_count <= 0)
            return false;
        if (ObjFiber *inner = VM::delegated_to(gen); inner && waits_in_try(inner))
            return true;
        const CallFrame &frame = gen->frames[gen->frame_count - 1];
        const int pc = (int)(frame.ip - frame.func->code) - 1; /* the yield */
        for (int h = 0; h < frame.func->handler_count; h++)
            if (pc >= frame.func->handlers[h].start && pc <= frame.func->handlers[h].end && frame.func->handlers[h].target >= 0)
                return true;
        return false;
    }

    /* After the marking: a generator that nothing reaches and that waits inside a try lives on until it was closed. */
    bool VM::keep_dropped_generators()
    {
        ct::Vector<ObjFiber *> &all = host_refs_->guarded;
        size_t kept = 0;
        bool found = false;
        for (size_t i = 0; i < all.size(); i++)
        {
            ObjFiber *gen = all[i];
            if (gen->state == FIBER_DONE || gen->state == FIBER_ERROR)
                continue;
            if (gen->obj.color != gc_.white_val)
                all[kept++] = gen;
            else if (waits_in_try(gen))
            {
                gc_mark_obj(&gc_, (Obj *)gen);
                host_refs_->dropped.push_back(gen);
                found = true;
            }
        }
        while (all.size() > kept)
            all.pop_back();
        return found;
    }

    /* gen.close() where no script asked for it: an error in there is told and forgotten, as CPython does. */
    void VM::close_quietly(ObjFiber *gen)
    {
        const int alive = ref(val_obj((Obj *)gen));
        Value *const base = current_fiber_->stack_top;
        const int frames = current_fiber_->frame_count;
        const FiberState state = current_fiber_->state;
        ++exception_probe_;
        const bool closed = generator_close(gen);
        --exception_probe_;
        if (!closed && !fatal_error_)
        {
            const Value exc = pending_exception_;
            const int held = ref(exc);
            discard_error();
            emit_error_text("Exception ignored in a generator:\n", 34);
            write_uncaught(exc);
            unref(held);
            current_fiber_->frame_count = frames;
            current_fiber_->stack_top = base;
        }
        current_fiber_->state = state;
        unref(alive);
    }

    void VM::gc_safepoint()
    {
        at_safepoint_ = true;
        gc_poll();
        at_safepoint_ = false;
        close_dropped();
    }

    void VM::close_dropped()
    {
        if (host_refs_->dropped.size() == 0 || closing_generators_ || had_error_ || !is_nil(pending_exception_))
            return;
        closing_generators_ = true;
        ObjMap *const extras = kw_extras_; /* a call that has just begun reads them in its first instruction */
        const int held = ref(extras ? val_obj((Obj *)extras) : val_nil());
        kw_extras_ = nullptr;
        while (host_refs_->dropped.size() > 0 && !fatal_error_)
        {
            ObjFiber *gen = host_refs_->dropped[host_refs_->dropped.size() - 1];
            host_refs_->dropped.pop_back();
            close_quietly(gen);
        }
        kw_extras_ = extras;
        unref(held);
        closing_generators_ = false;
    }

    void VM::close_generators()
    {
        if (fatal_error_ || host_refs_->guarded.size() == 0)
            return;
        discard_error();
        if (!current_fiber_)
            current_fiber_ = main_fiber_;
        closing_generators_ = true;
        for (size_t i = 0; i < host_refs_->guarded.size(); i++)
            if (waits_in_try(host_refs_->guarded[i]))
                host_refs_->dropped.push_back(host_refs_->guarded[i]); /* a root; `guarded` changes while a finally runs */
        for (size_t i = 0; i < host_refs_->dropped.size() && !fatal_error_; i++)
            close_quietly(host_refs_->dropped[i]);
        host_refs_->dropped.clear();
        closing_generators_ = false;
    }

    /* The end of a loop over a generator that its own call made: nothing else can hold it. Any other waits for the
    ** collector, which knows whether something does. */
    void VM::drop_iterator(Value iterable, int reg)
    {
        if (!is_fiber(iterable) || !waits_in_try(as_fiber(iterable)))
            return;
        ObjFiber *gen = as_fiber(iterable);
        const ObjFunc *fn = current_fiber_->frames[current_fiber_->frame_count - 1].func;
        const uint32_t *at = gen->made_at, *const end = fn->code + fn->code_count;
        if (at < fn->code || at >= end)
            return;
        /* the loop's own start follows the call, which may give its result one register above: LOADI writes over that */
        if (ZEN_OP(*at) == OP_MOVE && (int)ZEN_A(*at) == reg && (int)ZEN_B(*at) == reg + 1)
            at++;
        if (at < end && *at == ZEN_ENCODE_SBX(OP_LOADI, reg + 1, 0))
            close_quietly(gen);
    }

    bool VM::generator_next(ObjFiber *gen, Value *out, Value sent)
    {
        if (gen->state == FIBER_DONE || gen->state == FIBER_ERROR)
            return false;
        if (gen->state == FIBER_RUNNING)
        {
            runtime_error("ValueError: generator already executing");
            return false;
        }
        if (fiber_depth_ >= kStackAskDepth && c_stack_low())
        {
            runtime_error("RecursionError: maximum recursion depth exceeded (generators inside generators)");
            return false;
        }

        ObjFiber *caller = current_fiber_;
        gen->transfer_value = val_nil();
        gen->caller = caller;
        gen->state = FIBER_RUNNING;
        current_fiber_ = gen;
        if (gen->yield_dest >= 0)
        {
            CallFrame &tf = gen->frames[gen->frame_count - 1];
            tf.base[gen->yield_dest] = sent;
            gen->yield_dest = -1;
        }

        ++fiber_depth_;
        /* the native call's stop depth belongs to its own fiber, not to this one */
        const int saved_stop_depth = external_call_stop_depth_;
        external_call_stop_depth_ = -1;
        execute(gen);
        external_call_stop_depth_ = saved_stop_depth;
        --fiber_depth_;

        current_fiber_ = caller;
        if (caller)
            caller->state = FIBER_RUNNING;
        if (had_error_ || gen->state == FIBER_ERROR)
        {
            gen->state = FIBER_DONE; /* a generator that raised is finished */
            had_error_ = true;
            return false;
        }
        if (gen->state == FIBER_DONE)
            return false;
        *out = gen->transfer_value;
        return true;
    }

    /* =========================================================
    ** Error
    ** ========================================================= */

    /* =========================================================
    ** Builders (stub — implementar quando tiver classes a funcionar)
    ** ========================================================= */

    VM::ClassBuilder VM::def_class(const char *name)
    {
        return ClassBuilder(this, name);
    }

    VM::ClassBuilder::ClassBuilder(VM *vm, const char *name) : vm_(vm)
    {
        gc_pause(&vm->gc_);
        ObjString *s = intern_string(&vm->gc_, name, (int)strlen(name),
                                     hash_string(name, (int)strlen(name)));
        klass_ = new_class(&vm->gc_, s, nullptr);
    }

    VM::ClassBuilder &VM::ClassBuilder::parent(const char *parent_name)
    {
        int idx = vm_->find_global(parent_name);
        if (idx >= 0 && is_class(vm_->globals_[idx]))
        {
            klass_->parent = as_class(vm_->globals_[idx]);
        }
        return *this;
    }

    VM::ClassBuilder &VM::ClassBuilder::field(const char *name)
    {
        int idx = klass_->num_fields++;
        /* Grow field_names array */
        klass_->field_names = (ObjString **)zen_realloc(
            &vm_->gc_, klass_->field_names,
            sizeof(ObjString *) * idx,
            sizeof(ObjString *) * (idx + 1));
        /* "__position" is for the C++ code alone. A field is found by the address of its name, and a script only has
        ** interned names: with a string of its own no script reaches it, and no store has anything to test. */
        const int len = (int)strlen(name);
        const bool hidden = len > 4 && !memcmp(name, "__", 2) && memcmp(name + len - 2, "__", 2) != 0;
        klass_->field_names[idx] = hidden ? create_string(&vm_->gc_, name, len) : intern_string(&vm_->gc_, name, len);
        return *this;
    }

    VM::ClassBuilder &VM::ClassBuilder::generic_method(const char *name, GenericNativeFn fn, int generic_arity, int arity)
    {
        ObjString *s = intern_string(&vm_->gc_, name, (int)strlen(name),
                                     hash_string(name, (int)strlen(name)));
        ObjNative *nat = new_native_generic(&vm_->gc_, fn, generic_arity, arity, s);
        map_set(&vm_->gc_, klass_->methods, val_obj((Obj *)s), val_obj((Obj *)nat));

        /* Generic methods skip operator-slot registration on purpose: an
        ** overload like __add__<T> has no calling convention (OP_ADD_OBJ
        ** never carries type arguments) — only OP_INVOKE_GENERIC's plain
        ** name+vtable path applies here. */
        int name_len = (int)strlen(name);
        int slot = vm_->intern_selector(name, name_len);
        class_vtable_set(&vm_->gc_, klass_, slot, val_obj((Obj *)nat));
        return *this;
    }

    VM::ClassBuilder &VM::ClassBuilder::method(const char *name, NativeFn fn, int arity, int flags)
    {
        const int name_len = (int)strlen(name);
        ObjString *s = intern_string(&vm_->gc_, name, name_len, hash_string(name, name_len));
        ObjNative *nat = new_native(&vm_->gc_, fn, arity, s);
        nat->flags = flags;
        map_set(&vm_->gc_, klass_->methods, val_obj((Obj *)s), val_obj((Obj *)nat));

        const int op_slot = name[0] == '_' ? operator_slot_for_name(name, name_len) : -1;
        if (op_slot >= 0)
            klass_->operator_slots[op_slot] = val_obj((Obj *)nat);

        /* Also register in vtable: `e.__str__()` and `super().__str__()` call it by name */
        const int slot = vm_->intern_selector(name, name_len);
        if (slot >= klass_->vtable_size)
            class_vtable_grow(&vm_->gc_, klass_, slot + 12); /* the next methods are new names too: one copy for them all */
        class_vtable_set(&vm_->gc_, klass_, slot, val_obj((Obj *)nat));
        return *this;
    }

    VM::ClassBuilder &VM::ClassBuilder::property(const char *name, NativeFn getter, NativeFn setter, int flags)
    {
        if (!getter && !setter)
            return *this;
        const int len = (int)strlen(name);
        ObjString *s = intern_string(&vm_->gc_, name, len, hash_string(name, len));
        /* Registering the same name again completes it (getter first, then
        ** setter, as zen_bind's getter<>/setter<> do) or replaces a half. */
        int32_t idx = -1;
        for (int32_t i = 0; i < klass_->num_props; i++)
            if (klass_->props[i].name == s)
                idx = i;
        if (idx < 0)
        {
            idx = klass_->num_props;
            klass_->props = (NativeProperty *)zen_realloc(&vm_->gc_, klass_->props,
                                                          sizeof(NativeProperty) * idx,
                                                          sizeof(NativeProperty) * (idx + 1));
            klass_->props[idx].name = s;
            klass_->props[idx].getter = nullptr;
            klass_->props[idx].setter = nullptr;
            klass_->num_props = idx + 1; /* marked through the class from here on */
        }
        NativeProperty &p = klass_->props[idx];
        if (getter)
        {
            p.getter = (Obj *)new_native(&vm_->gc_, getter, 0, s, flags);
        }
        if (setter)
        {
            p.setter = (Obj *)new_native(&vm_->gc_, setter, 1, s, flags);
        }
        return *this;
    }

    VM::ClassBuilder &VM::ClassBuilder::ctor(NativeClassCtor fn)
    {
        klass_->native_ctor = fn;
        return *this;
    }

    VM::ClassBuilder &VM::ClassBuilder::dtor(NativeClassDtor fn)
    {
        klass_->native_dtor = fn;
        return *this;
    }

    VM::ClassBuilder &VM::ClassBuilder::persistent(bool p)
    {
        klass_->persistent = p;
        return *this;
    }

    VM::ClassBuilder &VM::ClassBuilder::constructable(bool c)
    {
        klass_->constructable = c;
        return *this;
    }

    ObjClass *VM::ClassBuilder::end(bool bind_global)
    {
        /* Flatten parent vtable if parent exists */
        if (klass_->parent && klass_->parent->vtable_size > 0)
        {
            class_vtable_inherit(&vm_->gc_, klass_, klass_->parent);
        }
        if (klass_->parent)
        {
            for (int i = 0; i < SLOT_OPERATOR_COUNT; i++)
            {
                if (is_nil(klass_->operator_slots[i]))
                    klass_->operator_slots[i] = klass_->parent->operator_slots[i];
            }
        }
        if (bind_global)
            vm_->def_global(klass_->name->chars, val_obj((Obj *)klass_));
        klass_->sealed = true;
        gc_resume(&vm_->gc_);
        return klass_;
    }

    VM::StructBuilder VM::def_struct(const char *name)
    {
        return StructBuilder(this, name);
    }

    VM::StructBuilder::StructBuilder(VM *vm, const char *name) : vm_(vm)
    {
        def_ = (ObjStructDef *)gc_new_obj(&vm_->gc_, sizeof(ObjStructDef), OBJ_STRUCT_DEF);
        def_->name = vm_->make_string(name);
        def_->num_fields = 0;
        def_->field_names = nullptr;
    }

    VM::StructBuilder &VM::StructBuilder::field(const char *name)
    {
        int n = def_->num_fields + 1;
        ObjString **new_names = (ObjString **)zen_realloc(
            &vm_->gc_, def_->field_names,
            sizeof(ObjString *) * def_->num_fields,
            sizeof(ObjString *) * n);
        new_names[def_->num_fields] = vm_->make_string(name);
        def_->field_names = new_names;
        def_->num_fields = n;
        return *this;
    }

    ObjStructDef *VM::StructBuilder::end()
    {
        vm_->def_global(def_->name->chars, val_obj((Obj *)def_));
        return def_;
    }

    /* =========================================================
    ** NativeStructBuilder — zero-copy C++ struct binding
    ** ========================================================= */

    VM::NativeStructBuilder VM::register_native_struct(const char *name, uint16_t size,
                                                       NativeStructCtor ctor, NativeStructDtor dtor)
    {
        return NativeStructBuilder(this, name, size, ctor, dtor);
    }

    VM::NativeStructBuilder::NativeStructBuilder(VM *vm, const char *name, uint16_t size,
                                                  NativeStructCtor ctor, NativeStructDtor dtor)
        : vm_(vm)
    {
        gc_pause(&vm->gc_);
        def_ = (NativeStructDef *)gc_new_obj(&vm->gc_, sizeof(NativeStructDef), OBJ_NATIVE_STRUCT_DEF);
        def_->name = intern_string(&vm->gc_, name, (int)strlen(name),
                                   hash_string(name, (int)strlen(name)));
        def_->struct_size = size;
        def_->num_fields = 0;
        def_->fields = nullptr;
        def_->ctor = ctor;
        def_->dtor = dtor;
    }

    VM::NativeStructBuilder &VM::NativeStructBuilder::field(const char *name, uint16_t offset,
                                                             NativeFieldType type, bool read_only)
    {
        int idx = def_->num_fields++;
        def_->fields = (NativeFieldDef *)zen_realloc(
            &vm_->gc_, def_->fields,
            sizeof(NativeFieldDef) * idx,
            sizeof(NativeFieldDef) * (idx + 1));
        def_->fields[idx].name = intern_string(&vm_->gc_, name, (int)strlen(name),
                                               hash_string(name, (int)strlen(name)));
        def_->fields[idx].offset = offset;
        def_->fields[idx].type = type;
        def_->fields[idx].read_only = read_only;
        return *this;
    }

    NativeStructDef *VM::NativeStructBuilder::end()
    {
        vm_->def_global(def_->name->chars, val_obj((Obj *)def_));
        gc_resume(&vm_->gc_);
        return def_;
    }

    Value VM::make_native_struct(NativeStructDef *def, Value *args, int nargs)
    {
        ObjNativeStruct *ns = (ObjNativeStruct *)gc_new_obj(&gc_, sizeof(ObjNativeStruct), OBJ_NATIVE_STRUCT);
        ns->def = def;
        ns->data = zen_alloc_now(&gc_, def->struct_size);
        memset(ns->data, 0, def->struct_size);
        if (def->ctor)
            def->ctor(this, ns->data, nargs, args);
        return val_obj((Obj *)ns);
    }

    /* --- Instance API (C++ embedding) --- */

    

    Value VM::make_instance(ObjClass *klass)
    {
        gc_pause(&gc_);
        ObjInstance *inst = new_instance(&gc_, klass);
        /* Call native constructor — walk parent chain */
        ObjClass *ctor_src = klass;
        while (ctor_src && !ctor_src->native_ctor)
            ctor_src = ctor_src->parent;
        if (ctor_src && ctor_src->native_ctor)
        {
            inst->native_data = ctor_src->native_ctor(this, 0, nullptr);
            if (had_error_)
            {
                gc_resume(&gc_);
                return val_nil();
            }
        }
        gc_resume(&gc_);
        return val_obj((Obj *)inst);
    }

    Value VM::make_instance_borrowed(ObjClass *klass, void *native_data)
    {
        if (!klass)
            return val_nil();
        ObjInstance *inst = new_instance(&gc_, klass);
        inst->native_data = native_data;
        inst->borrowed = true;
        return val_obj((Obj *)inst);
    }

    Value VM::make_instance(ObjClass *klass, Value *args, int nargs)
    {
        if (reentry_too_deep())
            return val_nil();
        gc_pause(&gc_);
        ObjInstance *inst = new_instance(&gc_, klass);
        Value self = val_obj((Obj *)inst);

        /* Call native constructor — walk parent chain */
        ObjClass *ctor_src = klass;
        while (ctor_src && !ctor_src->native_ctor)
            ctor_src = ctor_src->parent;
        if (ctor_src && ctor_src->native_ctor)
        {
            inst->native_data = ctor_src->native_ctor(this, nargs, args);
            if (had_error_)
            {
                gc_resume(&gc_);
                return val_nil();
            }
        }

        /* Call init if exists */
        /* the slot of __init__, as a call of the class finds it ("init" was an old name: bug 175) */
        int init_slot = init_selector_;
        if (init_slot >= 0 && init_slot < klass->vtable_size && !is_nil(klass->vtable[init_slot]))
        {
            Value method = klass->vtable[init_slot];
            if (is_native(method))
            {
                ObjNative *nat = as_native(method);
                if (nat->generic_arity > 0)
                {
                    runtime_error("'%s.init' is a generic native method and cannot be constructed this way",
                                  klass->name ? klass->name->chars : "?");
                    gc_resume(&gc_);
                    return self;
                }
                /* self below the arguments, as every native method gets it (never ran before bug 175) */
                call_native_from_cpp(nat, self, args, nargs, true);
            }
            else if (is_closure(method))
            {
                ObjClosure *cl = as_closure(method);
                /* Same reasoning as every other closure-call site: a
                ** generic init<T> constructed via this C++ embedding entry
                ** point must not silently bind a value arg into T's slot. */
                if (cl->func->generic_arity > 0)
                {
                    runtime_error("'%s.init' is generic and must be constructed with <...> type arguments",
                                  klass->name ? klass->name->chars : "?");
                    gc_resume(&gc_);
                    return self;
                }
                /* as a call from script: any number of arguments, defaults, *args, and the arity error */
                call_fn_bound(method, true, self, args, nargs);
            }
        }
        gc_resume(&gc_);
        return self;
    }

    void VM::destroy_instance(Value instance)
    {
        if (!is_instance(instance)) return;
        ObjInstance *inst = as_instance(instance);
        zen::destroy_instance(&gc_, inst);
    }

    /* A method of a builtin type, for a value or for the type's own function (str.lower). */
    bool VM::builtin_type_has_method(Value receiver, const char *name)
    {
        if (is_vec(receiver))
            return true;
        if (is_fiber(receiver))
            return !strcmp(name, "send") || !strcmp(name, "throw") || !strcmp(name, "close") || !strcmp(name, "__next__");
        const int sel = find_selector(name, (int)strlen(name));
        if (sel >= 0)
        {
            const char *type = is_native(receiver) && as_native(receiver)->name ? as_native(receiver)->name->chars : "";
            if (is_array(receiver) || !strcmp(type, "list") || !strcmp(type, "tuple"))
            {
                if (arr_method(sel))
                    return true;
            }
            else if (is_string(receiver) || !strcmp(type, "str"))
            {
                if (str_method(sel))
                    return true;
            }
            else if (is_map(receiver) || !strcmp(type, "dict"))
            {
                if (map_method(sel))
                    return true;
            }
            else if (is_set(receiver) || !strcmp(type, "set") || !strcmp(type, "frozenset"))
            {
                if (set_method(sel))
                    return true;
            }
            else if (is_buffer(receiver) && buf_method(sel))
                return true;
        }
        return zen_has_extra_method(receiver, name);
    }

    bool VM::builtin_method_value(Value receiver, ObjString *name, Value *out)
    {
        if (function_attr(receiver, name, out))
            return true;
        if (is_vec(receiver) || is_instance(receiver) || !builtin_type_has_method(receiver, name->chars))
            return false;
        /* the name keeps its own selector: another's would send the call to a method that is not this one */
        const int sel = intern_selector(name->chars, name->length);
        if (sel < 0)
            return false;
        *out = invoke_wrapper(receiver, name, sel);
        return true;
    }

    Value VM::unbound_method_value(ObjClass *klass, ObjString *name)
    {
        const int sel = intern_selector(name->chars, name->length);
        return invoke_wrapper(val_obj((Obj *)klass), name, sel < 0 ? 0 : sel);
    }

    /* A bound method {receiver, f} where f(*args) is `receiver.name(*args)`. */
    Value VM::invoke_wrapper(Value receiver, ObjString *name, int sel)
    {
        gc_pause(&gc_);
        ObjFunc *fn = new_func(&gc_);
        fn->arity = -1; /* (self, *args) */
        fn->num_regs = 8;
        fn->name = name;
        fn->code_count = 4;
        fn->code = (Instruction *)zen_alloc_now(&gc_, sizeof(Instruction) * 4);
        fn->code[0] = ZEN_ENCODE(OP_INVOKE, 0, 0x81, 1);
        fn->code[1] = ((uint32_t)sel << 16);
        fn->code[2] = ZEN_ENCODE(OP_RETURN, 0, 1, 0);
        fn->code[3] = ZEN_ENCODE(OP_HALT, 0, 0, 0);
        fn->lines = (int32_t *)zen_alloc_now(&gc_, sizeof(int32_t) * 4);
        for (int k = 0; k < 4; k++)
            fn->lines[k] = 0;
        fn->const_count = 1;
        fn->constants = (Value *)zen_alloc_now(&gc_, sizeof(Value));
        fn->constants[0] = val_obj((Obj *)name);

        ObjClosure *cl = (ObjClosure *)gc_new_obj(&gc_, sizeof(ObjClosure), OBJ_CLOSURE);
        cl->func = fn;
        cl->upvalues = nullptr;
        cl->upvalue_count = 0;
        const Value bound = val_obj((Obj *)new_bound_method(&gc_, receiver, val_obj((Obj *)cl)));
        gc_resume(&gc_);
        return bound;
    }

    Value VM::invoke(Value instance, const char *method_name, Value *args, int nargs)
    {
        if (host_call_refused())
            return val_nil();
        had_error_ = false;
        if (nargs < 0 || (nargs > 0 && !args))
        {
            runtime_error("invoke received invalid arguments");
            return val_nil();
        }
        if (!is_instance(instance))
        {
            runtime_error("cannot invoke a method on a non-instance");
            return val_nil();
        }
        if (!method_name)
        {
            runtime_error("method name is null");
            return val_nil();
        }
        int name_len = (int)strlen(method_name);
        int op_slot = operator_slot_for_name(method_name, name_len);
        if (op_slot >= 0)
            return invoke_operator(instance, op_slot, args, nargs);

        /* Try vtable slot first (fast path) */
        int slot = find_selector(method_name, name_len);
        if (slot >= 0)
            return invoke(instance, slot, args, nargs);

        /* Fallback: look up method by name in class methods map */
        if (is_instance(instance))
        {
            ObjInstance *inst = as_instance(instance);
            ObjClass *klass = inst->klass;
            ObjString *key = intern_string(&gc_, method_name, name_len,
                                           hash_string(method_name, name_len));
            bool found = false;
            Value method = map_get(klass->methods, val_obj((Obj *)key), &found);
            if (found)
            {
                /* Call the method directly */
                if (is_closure(method))
                {
                    ObjClosure *cl = as_closure(method);
                    if (cl->func->generic_arity > 0)
                    {
                        runtime_error("'%s' is generic and must be invoked with <...> type arguments",
                                      method_name);
                        return val_nil();
                    }
                    if (cl->func->is_generator)
                    {
                        ObjFiber *gen = make_generator(cl, &instance, args, nargs);
                        return gen ? val_obj((Obj *)gen) : val_nil();
                    }
                    ObjFiber *fiber = current_fiber_;
                    if (fiber->frame_count >= kStackAskDepth && reentry_limit(fiber))
                        return val_nil();
                    Value *base = fiber->stack_top;
                    base[0] = instance; /* self */
                    for (int i = 0; i < nargs; i++)
                        base[i + 1] = args[i];

                    fiber->stack_top = base + cl->func->num_regs;
                    for (int i = 1 + nargs; i < cl->func->num_regs; i++)
                        base[i] = val_nil(); /* bug 174 */

                    int saved_frame_count = fiber->frame_count; /* save before push */
                    CallFrame *frame = &fiber->frames[fiber->frame_count++];
                    frame->closure = cl;
                    frame->constants = cl->func->constants;
                    frame->upvalues = cl->upvalues;
                    frame->func = cl->func;
                    frame->ip = cl->func->code;
                    frame->base = base;
                    frame->ret_reg = (fiber->frame_count >= 2)
                        ? (int)(base - fiber->frames[fiber->frame_count - 2].base)
                        : 0;
                    frame->ret_count = 1;
                    int prev_stop_depth = external_call_stop_depth_;
                    external_call_stop_depth_ = fiber->frame_count - 1;

                    execute(fiber);

                    external_call_stop_depth_ = prev_stop_depth;
                    Value result = base[0];
                    drop_failed_frames(fiber, saved_frame_count, base); /* a failed callee leaves its frames (bug 171) */
                    fiber->stack_top = base;
                    fiber->state = FIBER_RUNNING;
                    return result;
                }
                if (is_native(method))
                {
                    ObjNative *nat = as_native(method);
                    return call_native_from_cpp(nat, instance, args, nargs, true, false); /* bug 183, as the slot path */
                }
            }
        }

        runtime_error("method '%s' not found", method_name);
        return val_nil();
    }

    Value VM::invoke(Value instance, int slot, Value *args, int nargs)
    {
        if (host_call_refused())
            return val_nil();
        had_error_ = false;
        if (!is_instance(instance))
        {
            runtime_error("cannot invoke a method on a non-instance");
            return val_nil();
        }
        ObjInstance *inst = as_instance(instance);
        ObjClass *klass = inst->klass;

        if (slot >= klass->vtable_size || is_nil(klass->vtable[slot]))
        {
            runtime_error("vtable slot %d is nil", slot);
            return val_nil();
        }

        Value method = klass->vtable[slot];

        /* Set up call args: [self, arg0, arg1, ...] */
        if (is_native(method))
        {
            /* Bug 183: no arity check, as call_fn_bound and OP_INVOKE (a ClassBuilder method's registered arity does
            ** not count self consistently): `invoke(file, "write", &s, 1)` was "expected 0 args but got 1". */
            ObjNative *nat = as_native(method);
            return call_native_from_cpp(nat, instance, args, nargs, true, false);
        }
        else if (is_closure(method))
        {
            ObjClosure *cl = as_closure(method);
            if (cl->func->generic_arity > 0)
            {
                runtime_error("'%s' is generic and must be invoked with <...> type arguments",
                              cl->func->name ? cl->func->name->chars : "?");
                return val_nil();
            }
            if (cl->func->is_generator)
            {
                ObjFiber *gen = make_generator(cl, &instance, args, nargs);
                return gen ? val_obj((Obj *)gen) : val_nil();
            }
            ObjFiber *fiber = current_fiber_;
            if (fiber->frame_count >= kStackAskDepth && reentry_limit(fiber))
                return val_nil();
            Value *base = fiber->stack_top;
            base[0] = instance; /* self */
            for (int i = 0; i < nargs; i++)
                base[i + 1] = args[i];

            fiber->stack_top = base + cl->func->num_regs;
            for (int i = 1 + nargs; i < cl->func->num_regs; i++)
                base[i] = val_nil(); /* bug 174 */

            int saved_frame_count = fiber->frame_count; /* save before push */
            CallFrame *frame = &fiber->frames[fiber->frame_count++];
            frame->closure = cl;
            frame->constants = cl->func->constants;
            frame->upvalues = cl->upvalues;
            frame->func = cl->func;
            frame->ip = cl->func->code;
            frame->base = base;
            frame->ret_reg = (fiber->frame_count >= 2)
                ? (int)(base - fiber->frames[fiber->frame_count - 2].base)
                : 0;
            frame->ret_count = 1;
            int prev_stop_depth = external_call_stop_depth_;
            external_call_stop_depth_ = fiber->frame_count - 1;
            execute(fiber);
            external_call_stop_depth_ = prev_stop_depth;

            Value result = base[0];
            drop_failed_frames(fiber, saved_frame_count, base); /* a failed callee leaves its frames (bug 171) */
            fiber->stack_top = base; /* restore stack */
            fiber->state = FIBER_RUNNING; /* reset after FIBER_DONE */
            return result;
        }
        return val_nil();
    }

    Value VM::invoke_operator(Value instance, int slot, Value *args, int nargs)
    {
        had_error_ = false;
        if (!is_instance(instance))
        {
            runtime_error("cannot invoke an operator on a non-instance");
            return val_nil();
        }
        ObjInstance *inst = as_instance(instance);
        ObjClass *klass = inst->klass;

        if (slot < 0 || slot >= SLOT_OPERATOR_COUNT || is_nil(klass->operator_slots[slot]))
        {
            runtime_error("operator slot %d is nil", slot);
            return val_nil();
        }

        Value method = klass->operator_slots[slot];

        if (is_native(method))
        {
            ObjNative *nat = as_native(method);
            return call_native_from_cpp(nat, instance, args, nargs, true);
        }

        if (is_closure(method))
        {
            ObjClosure *cl = as_closure(method);
            /* A generic dunder (def __add__<T>(self, other): ...) is
            ** reachable via plain infix syntax (a + b) with no <...>
            ** opt-in possible at the call site at all — must reject, not
            ** silently bind `other` into T's register. */
            if (cl->func->generic_arity > 0)
            {
                runtime_error("'%s' is a generic operator method and cannot be invoked this way",
                              cl->func->name ? cl->func->name->chars : "?");
                return val_nil();
            }
            ObjFiber *fiber = current_fiber_;
            Value *base = fiber->stack_top;

            if (fiber->frame_count >= kStackAskDepth && reentry_limit(fiber))
                return val_nil();
            if (base + cl->func->num_regs > fiber->stack + fiber->stack_capacity)
            {
                runtime_error("stack overflow (data)");
                return val_nil();
            }

            base[0] = instance;
            for (int i = 0; i < nargs; i++)
                base[i + 1] = args[i];

            fiber->stack_top = base + cl->func->num_regs;

            /* Clear unused regs so GC never sees stale Values */
            for (int i = 1 + nargs; i < cl->func->num_regs; i++)
                base[i] = val_nil();

            const int depth = fiber->frame_count;
            CallFrame *frame = &fiber->frames[fiber->frame_count++];
            frame->closure = cl;
            frame->constants = cl->func->constants;
            frame->upvalues = cl->upvalues;
            frame->func = cl->func;
            frame->ip = cl->func->code;
            frame->base = base;
            frame->ret_reg = (int)(base - fiber->frames[fiber->frame_count - 2].base);
            frame->ret_count = 1;
            int prev_stop_depth = external_call_stop_depth_;
            external_call_stop_depth_ = fiber->frame_count - 1;
            execute(fiber);
            external_call_stop_depth_ = prev_stop_depth;
            drop_failed_frames(fiber, depth, base);

            Value result = base[0];
            fiber->stack_top = base;
            fiber->state = FIBER_RUNNING;
            return result;
        }

        return call_other(method, true, instance, args, nargs); /* a decorated __add__ and friends */
    }
 

    /* =========================================================
    ** File I/O — used by compiler for include/import
    ** ========================================================= */

    void VM::add_search_path(const char *dir)
    {
        if (num_search_paths_ >= MAX_SEARCH_PATHS)
            return;
        int len = 0;
        while (dir[len])
            len++;
        /* Strip trailing slash */
        while (len > 1 && dir[len - 1] == '/')
            len--;
        char *copy = (char *)malloc((size_t)len + 1);
        memcpy(copy, dir, (size_t)len);
        copy[len] = '\0';
        search_paths_[num_search_paths_++] = copy;
    }

    void VM::add_module_source(const char *name, const char *source)
    {
        if (source)
            add_module_source(name, source, strlen(source));
    }

    void VM::add_module_source(const char *name, const char *source, size_t length)
    {
        if (!name || !source)
            return;
        char *text = (char *)malloc(length + 1);
        if (!text)
            return;
        memcpy(text, source, length);
        text[length] = '\0';
        for (int i = 0; i < num_mem_modules_; i++)
            if (strcmp(mem_modules_[i].name, name) == 0)
            {
                free(mem_modules_[i].source);
                mem_modules_[i].source = text;
                mem_modules_[i].length = length;
                return;
            }
        if (num_mem_modules_ == mem_modules_capacity_)
        {
            const int capacity = mem_modules_capacity_ ? mem_modules_capacity_ * 2 : 8;
            MemModule *grown = (MemModule *)realloc(mem_modules_, (size_t)capacity * sizeof(MemModule));
            if (!grown)
            {
                free(text);
                return;
            }
            mem_modules_ = grown;
            mem_modules_capacity_ = capacity;
        }
        char *key = strdup(name);
        if (!key)
        {
            free(text);
            return;
        }
        mem_modules_[num_mem_modules_].name = key;
        mem_modules_[num_mem_modules_].source = text;
        mem_modules_[num_mem_modules_].length = length;
        num_mem_modules_++;
    }

    const ScriptLib *VM::find_script_lib(const char *name) const
    {
        for (const ScriptLib *lib = script_libs_; lib && lib->name; lib++)
            if (strcmp(lib->name, name) == 0)
                return lib;
        return nullptr;
    }

    /* Try to open and read a file via I/O callbacks. Returns malloc'd buffer or nullptr. */
    char *VM::try_read_cb(const char *path, long *out_size)
    {
        void *ud = callbacks_.userdata;
        zen_write_out_files(this);
        ZenFile f = callbacks_.io.open(path, "rb", ud);
        if (!f)
            return nullptr;

        /* Get file size via seek */
        callbacks_.io.seek(f, 0, 2 /*SEEK_END*/, ud);
        const long size = (long)callbacks_.io.seek(f, 0, 1 /*SEEK_CUR*/, ud);
        callbacks_.io.seek(f, 0, 0 /*SEEK_SET*/, ud);

        char *buf = (char *)malloc((size_t)size + 1);
        if (!buf)
        {
            callbacks_.io.close(f, ud);
            return nullptr;
        }
        long actual = callbacks_.io.read(f, buf, size, ud);
        buf[actual] = '\0';
        callbacks_.io.close(f, ud);

        if (out_size)
            *out_size = actual;
        return buf;
    }

    /* The import of a sandboxed VM: a module is found only in a directory the host added
    ** (add_search_path), by a name that cannot leave it. */
    char *VM::read_import_file(const char *path, long *out_size, char *resolved_path, int resolved_max)
    {
        if (path[0] == '/' || strchr(path, '\\') || strchr(path, ':'))
            return nullptr;
        for (const char *p = path; *p; p++)
            if (p[0] == '.' && p[1] == '.' && (p == path || p[-1] == '/') && (p[2] == '/' || p[2] == 0))
                return nullptr;
        char fullpath[1024];
        for (int i = 0; i < num_search_paths_; i++)
        {
            const int dlen = (int)strlen(search_paths_[i]);
            const int plen = (int)strlen(path);
            if (dlen + 1 + plen >= (int)sizeof(fullpath))
                continue;
            memcpy(fullpath, search_paths_[i], (size_t)dlen);
            fullpath[dlen] = '/';
            memcpy(fullpath + dlen + 1, path, (size_t)plen + 1);
            char *result = try_read_cb(fullpath, out_size);
            if (result)
            {
                if (resolved_path && resolved_max > 0)
                {
                    snprintf(resolved_path, (size_t)resolved_max, "%s", fullpath);
                }
                return result;
            }
        }
        return nullptr;
    }

    char *VM::read_file(const char *path, const char *relative_to, long *out_size,
                        char *resolved_path, int resolved_max)
    {
        char fullpath[1024];

        /* Helper: copy resolved path if requested */
        auto store_resolved = [&](const char *p)
        {
            if (resolved_path && resolved_max > 0)
            {
                int len = 0;
                while (p[len])
                    len++;
                if (len >= resolved_max)
                    len = resolved_max - 1;
                memcpy(resolved_path, p, (size_t)len);
                resolved_path[len] = '\0';
            }
        };

        /* 1. If absolute path, try directly */
        if (path[0] == '/')
        {
            char *result = try_read_cb(path, out_size);
            if (result)
                store_resolved(path);
            return result;
        }

        /* 1b. Try relative path from current working directory */
        {
            char *result = try_read_cb(path, out_size);
            if (result)
            {
                store_resolved(path);
                return result;
            }
        }

        /* 2. Try relative to the requesting file's directory */
        if (relative_to)
        {
            int dir_len = 0;
            for (int i = 0; relative_to[i]; i++)
                if (relative_to[i] == '/')
                    dir_len = i + 1;
            int path_len = 0;
            while (path[path_len])
                path_len++;
            if (dir_len + path_len < (int)sizeof(fullpath))
            {
                memcpy(fullpath, relative_to, (size_t)dir_len);
                memcpy(fullpath + dir_len, path, (size_t)path_len);
                fullpath[dir_len + path_len] = '\0';
                char *result = try_read_cb(fullpath, out_size);
                if (result)
                {
                    store_resolved(fullpath);
                    return result;
                }
            }
        }

        /* 3. Try each search path */
        for (int i = 0; i < num_search_paths_; i++)
        {
            int dlen = 0;
            while (search_paths_[i][dlen])
                dlen++;
            int plen = 0;
            while (path[plen])
                plen++;
            if (dlen + 1 + plen < (int)sizeof(fullpath))
            {
                memcpy(fullpath, search_paths_[i], (size_t)dlen);
                fullpath[dlen] = '/';
                memcpy(fullpath + dlen + 1, path, (size_t)plen);
                fullpath[dlen + 1 + plen] = '\0';
                char *result = try_read_cb(fullpath, out_size);
                if (result)
                {
                    store_resolved(fullpath);
                    return result;
                }
            }
        }

        return nullptr;
    }

    /* =========================================================
    ** Script module import — load a .py file as a module.
    **
    ** 1. Convert dots to '/' and append ".py" (e.g. "foo.bar" → "foo/bar.py")
    ** 2. Find the file using read_file() (search paths, relative, etc.)
    ** 3. Compile the source
    ** 4. Execute in an isolated scope (save/restore globals)
    ** 5. Collect all new globals into an ObjMap
    ** 6. Return the map (caller caches it)
    ** ========================================================= */

    /* 'a' / 'a' and 'b' / 'a', 'b', and 'c' */
    void VM::raise_missing_arguments(const ObjFunc *fn, ObjString *const *names, int count)
    {
        char list[600];
        int n = 0;
        list[0] = '\0';
        for (int i = 0; names && i < count && n < (int)sizeof(list); i++)
            n += snprintf(list + n, sizeof(list) - (size_t)n, "%s'%s'",
                          i == 0 ? ": " : i + 1 < count ? ", " : count == 2 ? " and " : ", and ", names[i]->chars);
        runtime_error("TypeError: %s() missing %d required positional argument%s%s", fn->name ? fn->name->chars : "function", count,
                      count == 1 ? "" : "s", list);
    }

    void VM::raise_argument_count(const ObjFunc *fn, int nargs)
    {
        const char *fname = fn->name ? fn->name->chars : "function";
        const int most = fn->arity >= 0 ? fn->arity : (-fn->arity) - 1;
        const int required = most - fn->default_count;
        if (nargs < required)
        {
            raise_missing_arguments(fn, fn->param_name_count >= required ? fn->param_names + nargs : nullptr, required - nargs);
            return;
        }
        /* Python counts the receiver of a method too; it is no parameter here. */
        const int self = strchr(fname, '.') && fn->method_kind != 1 ? 1 : 0;
        const int given = nargs + self;
        char range[64];
        if (fn->default_count > 0)
            snprintf(range, sizeof(range), "from %d to %d", required + self, most + self);
        else
            snprintf(range, sizeof(range), "%d", most + self);
        runtime_error("TypeError: %s() takes %s positional argument%s but %d %s given", fname, range,
                      fn->default_count == 0 && most + self == 1 ? "" : "s", given, given == 1 ? "was" : "were");
    }

    bool VM::bind_keyword_args(ObjFunc *fn, Value *args, int *nargs_io, ObjMap *kw, const Value *stack_end)
    {
        const char *fname = fn->name ? fn->name->chars : "function";
        const int np = *nargs_io;
        const int P = fn->arity >= 0 ? fn->arity : (-fn->arity) - 1;
        if (fn->param_name_count < P)
        {
            runtime_error("TypeError: %s() was compiled without parameter names, keyword arguments cannot be matched", fname);
            return false;
        }
        if (args + P + 1 > stack_end)
        {
            runtime_error("stack overflow (data)");
            return false;
        }
        const int required = P - fn->default_count; /* the same with *args: the defaults belong to the last positional ones */
        int used = 0;
        ObjString *missing[64];
        int missing_count = 0; /* told last: a keyword that is no parameter comes first */
        for (int i = 0; i < P; i++)
        {
            bool found = false;
            Value v = map_get(kw, val_obj((Obj *)fn->param_names[i]), &found);
            if (i < np)
            {
                if (found)
                {
                    runtime_error("TypeError: %s() got multiple values for argument '%s'", fname, fn->param_names[i]->chars);
                    return false;
                }
                continue;
            }
            if (found)
            {
                args[i] = v;
                used++;
            }
            else if (i >= required && fn->defaults)
                args[i] = fn->defaults[i - required];
            else if (missing_count < 64)
                missing[missing_count++] = fn->param_names[i];
        }
        if (used < kw->count)
        {
            ObjMap *extras = nullptr;
            for (int32_t mi = 0; mi < kw->capacity; mi++)
            {
                if (kw->nodes[mi].hash == 0xFFFFFFFFu)
                    continue;
                Value key = kw->nodes[mi].key;
                bool is_param = false;
                if (is_string(key))
                {
                    for (int i = 0; i < P; i++)
                    {
                        ObjString *pn = fn->param_names[i];
                        if (pn->length == as_string(key)->length && memcmp(pn->chars, as_string(key)->chars, (size_t)pn->length) == 0)
                        {
                            is_param = true;
                            break;
                        }
                    }
                }
                if (is_param)
                    continue;
                if (!fn->has_kwargs)
                {
                    runtime_error("TypeError: %s() got an unexpected keyword argument '%s'", fname,
                                  is_string(key) ? as_string(key)->chars : "?");
                    return false;
                }
                if (!extras)
                {
                    gc_pause(&gc_);
                    extras = new_map(&gc_);
                    kw_extras_ = extras;
                    gc_resume(&gc_);
                }
                map_set(&gc_, extras, key, kw->nodes[mi].value);
            }
        }
        if (missing_count > 0)
        {
            raise_missing_arguments(fn, missing, missing_count);
            return false;
        }
        if (np < P)
            *nargs_io = P;
        return true;
    }

    void VM::module_define(const char *name, Value value)
    {
        if (!import_module_)
        {
            def_global(name, value);
            return;
        }
        const int len = (int)strlen(name);
        ObjString *key = intern_string(&gc_, name, len, hash_string(name, len));
        map_set(&gc_, import_module_, val_obj((Obj *)key), value);
    }

    bool VM::module_missing_attr(ObjMap *module, ObjString *name, Value *out)
    {
        if (name->length == 8 && memcmp(name->chars, "__name__", 8) == 0 && module_name_of(module)[0])
        {
            const char *own = module_name_of(module);
            *out = val_obj((Obj *)make_string(own));
            return true;
        }
        if (module_extra(module, name->chars, out))
            return true;
        char text[900];
        module_missing_attr_text(module, name->chars, text, (int)sizeof(text));
        if (reads_from_import())
            runtime_error("ImportError: cannot import name '%s' from '%s'%s", name->chars, module_name_of(module),
                          strstr(text, "; it has:") ? strstr(text, "; it has:") : "");
        else
            runtime_error("%s", text);
        return false;
    }

    const char *VM::module_name_of(const ObjMap *module) const
    {
        if (module->slots)
        {
            bool found = false;
            const Value own = map_get(module->slots, val_int(-1), &found);
            if (found && is_string(own))
                return as_string(own)->chars;
        }
        for (int gi = 0; gi < num_globals_; gi++)
        {
            if (is_map(globals_[gi]) && as_map(globals_[gi]) == module && global_names_[gi])
                return global_names_[gi]->chars;
        }
        return "";
    }

    void VM::module_missing_attr_text(const ObjMap *module, const char *attr, char *buf, int cap) const
    {
        const char *owner = module_name_of(module);
        int n = owner[0] ? snprintf(buf, (size_t)cap, "module '%s' has no attribute '%s'; it has:", owner, attr)
                         : snprintf(buf, (size_t)cap, "module has no attribute '%s'; it has:", attr);
        if (n < 0 || n >= cap)
            return;
        bool first = true;
        bool cut = false;
        for (int32_t i = 0; i < module->capacity && !cut; i++)
        {
            if (module->nodes[i].hash == 0xFFFFFFFFu || !is_string(module->nodes[i].key))
                continue;
            const char *name = as_string(module->nodes[i].key)->chars;
            const int need = (int)strlen(name) + 2 + 5; /* ", " + name + room for ", ..." */
            if (n + need >= cap)
            {
                cut = true;
                break;
            }
            n += snprintf(buf + n, (size_t)(cap - n), first ? " %s" : ", %s", name);
            first = false;
        }
        if (cut)
            snprintf(buf + n, (size_t)(cap - n), ", ...");
        else if (first)
            snprintf(buf + n, (size_t)(cap - n), " nothing");
    }

    bool VM::module_global(ObjMap *module, Value key, Value *out)
    {
        if (!module->slots)
            return false;
        bool found;
        const Value slot = map_get(module->slots, key, &found);
        if (!found || slot.as.integer < 0 || slot.as.integer >= num_globals_)
            return false;
        const Value v = globals_[slot.as.integer];
        if (is_undefined_global(v))
            return false;
        *out = v;
        return true;
    }

    bool VM::module_set_global(ObjMap *module, Value key, Value val)
    {
        if (!module->slots)
            return false;
        bool found;
        const Value slot = map_get(module->slots, key, &found);
        if (!found || slot.as.integer < 0 || slot.as.integer >= num_globals_)
            return false;
        globals_[slot.as.integer] = val;
        return true;
    }

    ObjMap *VM::build_module_map(int saved_globals, int post_compile_globals, const Value *snapshot,
                                 const char *file, const char *name)
    {
        /* Build ObjMap with module exports.
        ** Export any global that was:
        **   1. Newly created by the module compile (index >= saved_globals), OR
        **   2. Existed before but was MODIFIED by the module execution: the
        **      slot was pre-allocated by the caller's compiler, or the module
        **      had already run once and defines its functions again (a second
        **      import, or a host that compiled the file before). */
        /* The module's own names are "<file>:<name>" (Compiler::set_module_namespace): all of them are
        ** exported, without the prefix; another module's are not. */
        const int file_len = (int)strlen(file) < 240 ? (int)strlen(file) : 240;
        ObjMap *mod = new_map(&gc_);
        mod->is_module = true;
        mod->slots = new_map(&gc_);
        gc_write_barrier(&gc_, (Obj *)mod, (Obj *)mod->slots);
        for (int gi = 0; gi < num_globals_; gi++)
        {
            const char *gname = global_name(gi);
            if (!gname)
                continue;
            if (strchr(gname, ':'))
            {
                if (strncmp(gname, file, (size_t)file_len) != 0 || gname[file_len] != ':')
                    continue;
                gname += file_len + 1;
                if (is_undefined_global(globals_[gi]))
                    continue;
                if (gname[0] == '_')
                {
                    /* `mod._helper` works by name; `import *` and the list of names in an error leave it out */
                    const int len = (int)strlen(gname);
                    map_set(&gc_, mod->slots, val_obj((Obj *)intern_string(&gc_, gname, len, hash_string(gname, len))),
                            val_int(gi));
                    continue;
                }
            }
            else
            {
                /* Skip private names (start with _) and the ones the compiler makes (\x01) */
                if (gname[0] == '_' || gname[0] == '\x01')
                    continue;

                bool is_new = (gi >= saved_globals);
                bool was_modified = (gi < post_compile_globals && !values_equal(snapshot[gi], globals_[gi]));

                if (!is_new && !was_modified)
                    continue;
                /* A name some code only mentions has a slot and no value; and one the module has of its own is that one,
                ** whatever another module made of the shared one meanwhile. */
                if (is_undefined_global(globals_[gi]))
                    continue;
                char own[512];
                snprintf(own, sizeof(own), "%.240s:%.255s", file, gname);
                const int at = find_global(own);
                if (at >= 0 && !is_undefined_global(globals_[at]))
                    continue;
            }

            int glen = (int)strlen(gname);
            ObjString *key = intern_string(&gc_, gname, glen, hash_string(gname, glen));
            map_set(&gc_, mod, val_obj((Obj *)key), globals_[gi]);
            map_set(&gc_, mod->slots, val_obj((Obj *)key), val_int(gi));
        }
        /* the module's name, under a key no name can be (module_name_of) */
        const int name_len = (int)strlen(name);
        map_set(&gc_, mod->slots, val_int(-1), val_obj((Obj *)intern_string(&gc_, name, name_len, hash_string(name, name_len))));
        return mod;
    }

    namespace
    {
        /* Modules whose code is running now, to answer a module that imports itself (or one that is
        ** importing it) with what it has defined so far, as CPython does. */
        /* Per thread, so each frame names its VM: a VM run from inside a native of another (an editor that has the
        ** game VM run code) can import a module the other is in the middle of importing; that VM runs its own copy
        ** (bug 180). */
        struct ImportFrame
        {
            const VM *vm;
            char name[256];
            int saved_globals;
            int post_compile_globals;
            const Value *snapshot;
            const char *file;
        };
        constexpr int kMaxImportDepth = 64;
        thread_local ImportFrame import_frames[kMaxImportDepth];
        thread_local int import_depth = 0;

        struct ImportPop
        {
            bool pushed = false;
            ~ImportPop() { if (pushed) import_depth--; }
        };
    }

    ObjString *VM::caller_file(bool *importing) const
    {
        const ObjFiber *f = current_fiber_;
        const ObjFunc *fn = f && f->frame_count > 0 ? f->frames[f->frame_count - 1].func : nullptr;
        ObjString *file = fn ? fn->source : nullptr;
        for (int i = import_depth - 1; importing && file && i >= 0 && !*importing; i--)
            *importing = import_frames[i].vm == this && strcmp(import_frames[i].file, file->chars) == 0;
        return file;
    }

    /* An imported module is kept in a global no source can name, "\x01@<module>": under its own name it would be the
    ** program's variable of that name (`from shape import shape`). */
    int VM::module_slot(const char *name) const
    {
        char slot[1100];
        snprintf(slot, sizeof(slot), "\x01@%s", name);
        const int at = find_global(slot);
        if (at >= 0)
            return at;
        const int host = find_global(name); /* one the host defined itself, before any script */
        return host >= 0 && host < first_script_global_ && is_map(globals_[host]) ? host : -1;
    }

    int VM::find_module(const char *name) const
    {
        const int at = module_slot(name);
        return at >= 0 && is_map(globals_[at]) ? at : -1;
    }

    int VM::keep_module(const char *name, Value module)
    {
        char slot[1100];
        snprintf(slot, sizeof(slot), "\x01@%s", name);
        return def_global(slot, module);
    }

    void VM::remember_script_module(int gidx)
    {
        if (gidx < 0)
            return;
        for (int i = 0; i < script_module_count_; i++)
            if (script_module_slots_[i] == gidx)
                return;
        if (script_module_count_ == script_module_capacity_)
        {
            const int capacity = script_module_capacity_ ? script_module_capacity_ * 2 : 16;
            int *slots = (int *)realloc(script_module_slots_, (size_t)capacity * sizeof(int));
            if (!slots)
                return; /* not remembered: that module just stays cached */
            script_module_slots_ = slots;
            script_module_capacity_ = capacity;
        }
        script_module_slots_[script_module_count_++] = gidx;
    }

    int VM::forget_script_modules()
    {
        int forgotten = 0;
        for (int i = 0; i < script_module_count_; i++)
        {
            const int gidx = script_module_slots_[i];
            /* only if the slot still holds a module: a script may have put something else there since */
            if (gidx < num_globals_ && is_map(globals_[gidx]) && as_map(globals_[gidx])->is_module)
            {
                globals_[gidx] = val_nil();
                forgotten++;
            }
        }
        script_module_count_ = 0;
        return forgotten;
    }

    ObjMap *VM::import_script_module(const char *mod_name)
    {
        if (mod_name[0] == '.') /* Compiler::from_import_statement() found no package around the file */
        {
            runtime_error("ImportError: attempted relative import with no known parent package");
            return nullptr;
        }
        for (int i = import_depth - 1; i >= 0; i--)
            if (import_frames[i].vm == this && strcmp(import_frames[i].name, mod_name) == 0)
                return build_module_map(import_frames[i].saved_globals, import_frames[i].post_compile_globals,
                                        import_frames[i].snapshot, import_frames[i].file, import_frames[i].name);
        if (import_depth >= kMaxImportDepth)
        {
            runtime_error("ImportError: imports nested too deeply");
            return nullptr;
        }
        /* Build filename: dots → '/', append ".py" */
        char filename[512];
        int fi = 0;
        for (int i = 0; mod_name[i] && fi < 500; i++)
        {
            if (mod_name[i] == '.')
                filename[fi++] = '/';
            else
                filename[fi++] = mod_name[i];
        }
        filename[fi] = '\0';

        /* Try "modname.py" first, then "modname/__init__.py" */
        char filepath[512];
        int written = snprintf(filepath, sizeof(filepath), "%s.py", filename);
        if (written < 0 || written >= (int)sizeof(filepath))
            return nullptr;

        char resolved[1024];
        long src_size = 0;
        const char *relative_to = nullptr;

        /* If we have a currently executing function, use its source for relative resolution */
        if (current_fiber_ && current_fiber_->frame_count > 0)
        {
            CallFrame *cf = &current_fiber_->frames[current_fiber_->frame_count - 1];
            if (cf->func && cf->func->source)
                relative_to = cf->func->source->chars;
        }

        auto read_module = [&](const char *path) -> char *
        {
            return import_sandbox_ ? read_import_file(path, &src_size, resolved, (int)sizeof(resolved))
                                   : read_file(path, relative_to, &src_size, resolved, sizeof(resolved));
        };
        const auto read_either = [&]() -> char *
        {
            char *text = read_module(filepath);
            char package[540];
            snprintf(package, sizeof(package), "%s/__init__.py", filename);
            return text ? text : read_module(package);
        };
        char *source = read_either();
        /* A module of a package names the others from the outside in, `import pk.other`: beside the file that brought the
        ** package in, which is the program or a module still being imported. */
        if (!source && relative_to && !import_sandbox_)
        {
            for (int i = import_depth - 1; i >= 0 && !source; i--)
                if (import_frames[i].vm == this)
                {
                    relative_to = import_frames[i].file;
                    source = read_either();
                }
            const ObjFunc *program = main_fiber_->frame_count > 0 ? main_fiber_->frames[0].func : nullptr;
            if (!source && program && program->source)
            {
                relative_to = program->source->chars;
                source = read_either();
            }
        }
        if (!source)
        {
            for (int i = 0; i < num_mem_modules_; i++)
                if (strcmp(mem_modules_[i].name, mod_name) == 0)
                {
                    src_size = (long)mem_modules_[i].length;
                    source = (char *)malloc(mem_modules_[i].length + 1);
                    if (source)
                        memcpy(source, mem_modules_[i].source, mem_modules_[i].length + 1);
                    snprintf(resolved, sizeof(resolved), "%s.py", mod_name);
                    break;
                }
        }
        const char *text = source;
        if (!text)
        {
            const ScriptLib *lib = find_script_lib(mod_name);
            if (!lib || !lib->source)
            {
                const int host = find_global(mod_name); /* the host defined it after the first script */
                return host >= 0 && is_map(globals_[host]) ? as_map(globals_[host]) : nullptr;
            }
            src_size = (long)lib->length;
            source = (char *)malloc(lib->length + 1); /* the lexer wants a '\0' after the text */
            InflateOutput out = {source, 0, lib->length, false, 0};
            const char *wrong = !source ? "out of memory" : nullptr;
            if (!wrong && lib->packed)
            {
                wrong = inflate((const unsigned char *)lib->source, lib->packed, out, nullptr);
                if (!wrong && out.size != lib->length)
                    wrong = kInflateShort;
            }
            else if (!wrong)
                memcpy(source, lib->source, lib->length);
            if (wrong)
            {
                free(source);
                runtime_error("ImportError: the text of module '%s' is damaged: %s", mod_name, wrong);
                return nullptr;
            }
            source[lib->length] = '\0';
            text = source;
            /* not a path: what it imports is not looked for, or refused as a wrong name, beside the program */
            snprintf(resolved, sizeof(resolved), "<zen>/%s.py", mod_name);
        }

        /* Save global count BEFORE compilation (compile creates global slots).
        ** Also snapshot values of ALL existing globals so we can detect which ones
        ** the module wrote to (some slots may be reused from the caller). */
        int saved_globals = num_globals_;

        /* Compile the module source */
        Compiler compiler;
        compiler.set_module_namespace(true);
        compiler.set_module_name(mod_name);
        ObjFunc *mod_func = compiler.compile_unkept(&gc_, this, text, resolved, (size_t)src_size);
        free(source);

        if (!mod_func)
        {
            /* Compilation failed — rollback NEW globals only */
            num_globals_ = saved_globals;
            import_error_reported_ = true;
            return nullptr;
        }

        /* Snapshot all global values AFTER compile but BEFORE execution.
        ** The compiler creates slots with val_nil() for module's defs. */
        int post_compile_globals = num_globals_;
        Value *snapshot = (Value *)malloc(post_compile_globals * sizeof(Value));
        for (int si = 0; si < post_compile_globals; si++)
            snapshot[si] = globals_[si];

        /* Execute module in a separate fiber so we don't clobber the caller's state.
        ** We wrap mod_func in a closure, create a new fiber, and execute it. */
        gc_.pause_depth++;
        ObjClosure *mod_cl = (ObjClosure *)gc_new_obj(&gc_, sizeof(ObjClosure), OBJ_CLOSURE);
        gc_.pause_depth--;
        mod_cl->func = mod_func;
        mod_cl->upvalues = nullptr;
        mod_cl->upvalue_count = 0;

        ObjFiber *mod_fiber = new_fiber(mod_cl, 256);
        mod_fiber->frame_count = 1;
        CallFrame *mf = &mod_fiber->frames[0];
        mf->closure = mod_cl;
        mf->constants = mod_cl->func->constants;
        mf->upvalues = mod_cl->upvalues;
        mf->func = mod_func;
        mf->ip = mod_func->code;
        mf->base = mod_fiber->stack;
        mf->ret_reg = 0;
        mf->ret_count = 0;
        mod_fiber->stack_top = mod_fiber->stack + mod_func->num_regs;
        mod_fiber->state = FIBER_RUNNING;

        /* Switch before anything else allocates: the GC reaches `mod_fiber` as the current one, and the
        ** importer's fiber, which it is not linked to, through a host reference. */
        ObjFiber *saved_fiber = current_fiber_;
        const int saved_fiber_ref = ref(val_obj((Obj *)saved_fiber));
        current_fiber_ = mod_fiber;

        /* __name__ is the module's own while it runs; the importer's comes
        ** back after (globals are shared, so the old value is held by a
        ** host reference meanwhile). */
        const int name_slot = find_global("__name__");
        int saved_name_ref = -1;
        if (name_slot >= 0)
        {
            saved_name_ref = ref(globals_[name_slot]);
            globals_[name_slot] = val_obj((Obj *)make_string(mod_name));
        }

        ImportPop import_pop;
        {
            ImportFrame &fr = import_frames[import_depth++];
            import_pop.pushed = true;
            fr.vm = this;
            snprintf(fr.name, sizeof(fr.name), "%s", mod_name);
            fr.saved_globals = saved_globals;
            fr.post_compile_globals = post_compile_globals;
            fr.snapshot = snapshot;
            fr.file = resolved;
        }

        execute(mod_fiber);
        current_fiber_ = saved_fiber;
        unref(saved_fiber_ref);

        if (name_slot >= 0)
        {
            globals_[name_slot] = deref(saved_name_ref);
            unref(saved_name_ref);
        }

        if (had_error_)
        {
            /* Module had a runtime error — rollback globals */
            free(snapshot);
            num_globals_ = saved_globals;
            if (!is_nil(pending_exception_))
                return nullptr; /* an exception the importer will catch: it goes on from here */
            had_error_ = false;
            import_error_reported_ = true;
            return nullptr;
        }

        ObjMap *mod = build_module_map(saved_globals, post_compile_globals, snapshot, resolved, mod_name);
        free(snapshot);
        return mod;
    }

} /* namespace zen */
