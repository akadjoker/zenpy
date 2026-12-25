#ifndef ZEN_VM_H
#define ZEN_VM_H

#include <atomic>
#include "memory.h"
#include "opcodes.h"
#include "module.h"

namespace zen
{

    /* Forward declarations */
    struct NativeStructDef;

    /* =========================================================
    ** ZenIO — platform-abstracted file I/O (like SDL_RWops).
    **
    ** Override to redirect all file I/O for embedded/SDL/WASM.
    ** Default implementations use standard C stdio.
    **
    ** Usage from C++ embedding:
    **   ZenCallbacks cb = zen_default_callbacks();
    **   cb.io.open = my_open;  // e.g. SDL_RWFromFile
    **   cb.io.read = my_read;  // e.g. SDL_RWread
    **   ...
    **   vm.set_callbacks(cb);
    ** ========================================================= */

    /* Opaque file handle returned by open(). */
    typedef void *ZenFile;

    struct OpenFile; /* builtin_file.cpp */
    struct ItemList; /* iter_steps.h */
    struct ZenIO
    {
        /* Open a file. mode: "r", "rb", "w", "wb", "a", "ab".
        ** Returns opaque handle, or nullptr on failure. */
        ZenFile (*open)(const char *path, const char *mode, void *userdata);

        /* Read up to `size` bytes into `buf`. Returns bytes actually read. */
        long (*read)(ZenFile file, void *buf, long size, void *userdata);

        /* Write `size` bytes from `buf`. Returns bytes actually written. When write, seek or close fails, errno says why: the
        ** script gets an OSError with it, and nothing when errno is 0. */
        long (*write)(ZenFile file, const void *buf, long size, void *userdata);

        /* Seek to offset. whence: 0=SET, 1=CUR, 2=END. Returns new position or -1. 64 bits, not long: that has 32
        ** on Windows and in wasm, and a position past 2 GB was cut. */
        int64_t (*seek)(ZenFile file, int64_t offset, int whence, void *userdata);

        /* Close handle. Returns 0 on success. */
        int (*close)(ZenFile file, void *userdata);

        /* Check if file exists (without opening). Returns non-zero if it does. */
        int (*exists)(const char *path, void *userdata);
    };

    /* =========================================================
    ** ZenCallbacks — all platform hooks in one struct.
    ** ========================================================= */
    struct ZenCallbacks
    {
        /* Granular file I/O (open/read/write/seek/close) */
        ZenIO io;

        /* Print output (used by the print statement). */
        void (*print)(const char *str, int len, void *userdata);

        /* Error output (used by runtime errors). */
        void (*print_err)(const char *str, int len, void *userdata);

        /* Optional: the path a module opens or writes (image.open, Image.save). Returns path itself or buf
           (cap bytes) with the host's path; nullptr keeps the path as written. */
        const char *(*resolve_path)(const char *path, char *buf, int cap, void *userdata);

        /* Opaque user pointer passed to all callbacks. */
        void *userdata;
    };

    /* Returns default callbacks using stdio (fopen/fread/fwrite/fclose). */
    ZenCallbacks zen_default_callbacks();

    /*
    ** CallFrame — estado de uma chamada activa.
    ** Igual ao conceito do toy_vm mas com multi-return.
    */
    struct CallFrame
    {
        ObjClosure *closure; /* closure a executar (nullptr = top-level script) */
        ObjFunc *func;       /* func shortcut (== closure->func) */
        Value *constants;    /* == func->constants, cached so LOAD_STATE reads only the frame */
        ObjUpvalue **upvalues; /* == closure->upvalues, same reason */
        Instruction *ip;     /* instruction pointer (ponteiro directo) */
        Value *base;         /* base dos registos deste frame */
        int ret_reg;         /* registo no caller onde começam os resultados */
        int ret_count;       /* quantos resultados o caller espera (-1=all) */
    };

    /* The instruction frame `i` of a fiber is on (an index in its code). The innermost frame holds it, and so does one
    ** whose callee was entered from C++ (a native calling back, an operator method: the callee's registers are above the
    ** caller's); a frame that made a script call holds the instruction after the call. */
    inline int frame_pc(const ObjFiber *fiber, int i)
    {
        const CallFrame &frame = fiber->frames[i];
        const bool made_script_call = i + 1 < fiber->frame_count && fiber->frames[i + 1].ret_reg < frame.func->num_regs;
        return (int)(frame.ip - frame.func->code) - (made_script_call ? 1 : 0);
    }

    /* stack_bounds.cpp: this thread's C stack is nearly used up. */
    bool c_stack_low();

/*
** Dispatch mode — seleccionado em compile-time:
**   -DZEN_COMPUTED_GOTO   → computed goto (GCC/Clang, ~45% mais rápido)
**   default               → switch (portável, MSVC)
**
** Detecção automática se não definido explicitamente:
*/
#ifndef ZEN_DISPATCH_MODE
#if defined(__GNUC__) || defined(__clang__)
#define ZEN_COMPUTED_GOTO
#endif
#endif

    /*
    ** VM — estado completo do interpretador.
    **
    ** Classe em vez de struct+funções livres:
    **   - Encapsulamento natural (internals privados)
    **   - Métodos inline no hot path sem overhead
    **   - Permite herdar/mock para testes se necessário
    **   - this implícito em vez de passar vm* em tudo
    */
    class VM
    {
#ifdef ZEN_COMPUTED_GOTO
        /* execute_plain's table of labels, filled when it first runs. First, so that its address is `this`: the loop keeps
        ** one register for both. */
        static constexpr size_t kMeteredLabels = 256;
        const void *dispatch_[kMeteredLabels + OP_LAST + 1] = {}; /* the second half is for a metered VM: lbl_meter */
#endif

    public:
        VM();
        ~VM();

        /* Não copiável */
        VM(const VM &) = delete;
        VM &operator=(const VM &) = delete;

        /* --- Execução --- */
        void run(ObjFunc *func);
        void run(ObjClosure *closure);
        Value call_global(int idx, Value *args, int nargs);
        Value call_global(const char *name, Value *args, int nargs);
        Value call_fn(Value callee, Value *args, int nargs); /* call any callable from native */
        /* list.sort() and sorted(): arr sorted in place (keyfn nil for none). False with the error set. */
        bool sort_list(ObjArray *arr, Value keyfn, bool reverse);

        /* --- Globals (by index — O(1), used at runtime) --- */
        int def_global(const char *name, Value val); /* returns index */
        Value get_global(int idx) const { return globals_[idx]; }
        void set_global(int idx, Value val) { globals_[idx] = val; }

        /* --- Globals (by name — O(n), used at compile/embed time only) --- */
        int find_global(const char *name) const;
        Value get_global(const char *name) const;
        void set_global(const char *name, Value val);
        int num_globals() const { return num_globals_; }
        /* Trim global table back to `n` — used to undo speculative compilation */
        void shrink_globals(int n) { if (n < num_globals_) num_globals_ = n; }
        const char *global_name(int idx) const { return global_names_[idx] ? global_names_[idx]->chars : nullptr; }

        /* --- Natives --- */
        int def_native(const char *name, NativeFn fn, int arity, int flags = 0);
        /* Keyword arguments of the native call in progress (nullptr when
        ** none): the compiler passes `f(x, key=v)` to a native as a trailing
        ** map, the VM parks it here around the call. */
        ObjMap *kwargs() const { kwargs_taken_ = true; return kwargs_; }
        ObjMap *kwargs_ = nullptr;
        /* native_keywords.cpp: 1 = keywords moved into args, 2 = the callee reads kwargs() itself, 0 = error set */
        int bind_native_keywords(const char *qname, Value *args, int *nargs, ObjMap *kw, const Value *stack_end);
        int bind_method_keywords(Value receiver, const char *mname, Value *args, int *nargs, ObjMap *kw,
                                 const Value *stack_end);
        static const char *builtin_type_prefix(Value receiver);

        /* --- Module registry --- */
        void register_lib(const NativeLib *lib);  /* make available for import */
        void open_lib(const NativeLib *lib);       /* register + put in globals */
        const NativeLib *find_lib(const char *name) const;
        /* Forget the .py modules `import` has cached (each is a global named after the module), so the next
        ** import reads and runs the file again. Native libs stay. For a host that keeps one VM across runs
        ** and lets the files change in between (call it before a run, not during one). Returns how many. */
        int forget_script_modules();
        int open_lib_globals(const NativeLib *lib, bool warn_shadows = false); /* returns base gidx */
        const NativeLib *try_load_plugin(const char *name); /* dlopen fallback */
        /* For scripts the host does not trust. `import name` of a .py file then looks only in the
        ** directories given to add_search_path() (not the working directory, not next to the importing
        ** script), by a name without `..`, an absolute path or a drive. Off by default. */
        void set_import_sandbox(bool on) { import_sandbox_ = on; }
        bool import_sandbox() const { return import_sandbox_; }
        /* Loading native libraries (dlopen of <name>.so for an unknown module name) is on by default;
        ** a host that runs scripts it did not write turns it off. */
        void set_plugins_enabled(bool on) { plugins_enabled_ = on; }
        /* For scripts the host does not trust, call it after the libraries are opened. It takes from the
        ** globals `open`, `input`, `gc_pause`, `gc_resume`, `gc_tune` and `collect`; the compiler then refuses
        ** those names, `eval` and the internal `__name__` helpers in a script. Off by default. */
        void set_sandbox(bool on);
        bool sandbox() const { return sandbox_; }
        /* Turns silent mistakes into errors without taking any name away (so a host that registers
        ** `io`, `os` or `open` can still use it): a global never defined (`print(typo)`) is a NameError. Applies to
        ** scripts compiled after the call. set_sandbox(true) turns it on as well. Off by default. */
        void set_strict(bool on);
        bool strict() const { return strict_ || sandbox_; }
        void resolve_native_globals(); /* fill nil globals from registered libs */

        /* --- Script module import (.py files) --- */
        /* Try to import a .py file as a module. Returns ObjMap* or nullptr. */
        ObjMap *import_script_module(const char *mod_name);
        /* `mod.name` of a .py module: the value its global slot holds now / store into that slot
        ** (false when the name has none: a constant of a native module, a new attribute). */
        bool module_global(ObjMap *module, Value key, Value *out);
        bool module_set_global(ObjMap *module, Value key, Value val);
        /* Called from a lib's init_fn: puts `value` in the module map being built by
        ** `import <lib>`, or in the globals when the lib is opened without a module
        ** (`using`, `from <lib> import *`). */
        void module_define(const char *name, Value value);
        /* True while `import <lib>` is filling a module map: only then does module_define() reach it. */
        bool importing_module() const { return import_module_ != nullptr; }
        /* A call that carries a keyword map (`f(a, k=1)` where the compiler could not see f, or `f(**d)`):
        ** moves the named values into the argument slots of `fn` after the `*nargs` positional ones, tops
        ** up from the defaults, and keeps the names `fn` does not have for its **kw (kw_extras_).
        ** On error the message is raised and false returned. */
        bool bind_keyword_args(ObjFunc *fn, Value *args, int *nargs, ObjMap *kw, const Value *stack_end);
        ObjMap *kw_extras_ = nullptr; /* handed from bind_keyword_args to the OP_KWTAKE that opens the function */
        /* Numbers the hidden variables that hold parameter defaults (see Compiler::param_default). */
        uint32_t next_hidden_serial() { return ++hidden_serial_; }
        /* "module 'json' has no attribute 'dumpz'; it has: parse, stringify, loads, dumps": the text of
        ** the AttributeError for a name a module does not have, in `buf`, cut with "..." when long. */
        void module_missing_attr_text(const ObjMap *module, const char *attr, char *buf, int cap) const;
        const char *module_name_of(const ObjMap *module) const; /* "" when it is not bound to a global */

        /* --- Class builder --- */
        struct ClassBuilder
        {
            ClassBuilder(VM *vm, const char *name);
            ClassBuilder &parent(const char *parent_name);
            ClassBuilder &parent(ObjClass *klass) { klass_->parent = klass; return *this; }
            ClassBuilder &field(const char *name);
            ClassBuilder &method(const char *name, NativeFn fn, int arity, int flags = 0); /* flags: ZEN_NATIVE_GC_SAFE */
            /* entity.get_component<Transform>(): a native method taking
            ** `generic_arity` type arguments ahead of `arity` value
            ** arguments. Variadic value arity (-1, like plain method()) is
            ** not supported for generics yet — arity must be >= 0. */
            ClassBuilder &generic_method(const char *name, GenericNativeFn fn, int generic_arity, int arity);
            /* Native property: `obj.name` calls getter, `obj.name = v` calls setter
            ** (nullptr = read-only: assigning is a runtime error; a null getter
            ** makes it write-only). Registering a name again completes or
            ** replaces it. Same native
            ** convention as method(): self at args[-1]; getter takes no
            ** arguments, leaves the value in args[0] and returns 1; setter gets
            ** the value in args[0] and returns 0. A script subclass inherits it.
            ** Lookup order for `inst.name`: instance field, property, method. */
            ClassBuilder &property(const char *name, NativeFn getter, NativeFn setter = nullptr, int flags = 0);
            ClassBuilder &ctor(NativeClassCtor fn);       /* native constructor (returns void*) */
            ClassBuilder &dtor(NativeClassDtor fn);       /* native destructor */
            ClassBuilder &persistent(bool p = true);      /* instances NOT managed by GC */
            ClassBuilder &constructable(bool c = true);   /* false = script cannot instantiate */
            /* bind_global=false leaves the class out of the globals: a module hands it out itself (module_define). */
            ObjClass *end(bool bind_global = true);

        private:
            VM *vm_;
            ObjClass *klass_;
        };
        ClassBuilder def_class(const char *name);

        /* --- Struct builder (lightweight named tuples) --- */
        struct StructBuilder
        {
            StructBuilder(VM *vm, const char *name);
            StructBuilder &field(const char *name);
            ObjStructDef *end();

        private:
            VM *vm_;
            ObjStructDef *def_;
        };
        StructBuilder def_struct(const char *name);

        /* --- Native struct builder (zero-copy C++ struct binding) --- */
        struct NativeStructBuilder
        {
            NativeStructBuilder(VM *vm, const char *name, uint16_t size,
                                NativeStructCtor ctor, NativeStructDtor dtor);
            NativeStructBuilder &field(const char *name, uint16_t offset,
                                       NativeFieldType type, bool read_only = false);
            /* Convenience shortcuts */
            NativeStructBuilder &i32(const char *name, uint16_t offset, bool ro = false)  { return field(name, offset, FIELD_INT, ro); }
            NativeStructBuilder &u32(const char *name, uint16_t offset, bool ro = false)  { return field(name, offset, FIELD_UINT, ro); }
            NativeStructBuilder &f32(const char *name, uint16_t offset, bool ro = false)  { return field(name, offset, FIELD_FLOAT, ro); }
            NativeStructBuilder &f64(const char *name, uint16_t offset, bool ro = false)  { return field(name, offset, FIELD_DOUBLE, ro); }
            NativeStructBuilder &byte(const char *name, uint16_t offset, bool ro = false) { return field(name, offset, FIELD_BYTE, ro); }
            NativeStructBuilder &boolean(const char *name, uint16_t offset, bool ro = false) { return field(name, offset, FIELD_BOOL, ro); }
            NativeStructBuilder &ptr(const char *name, uint16_t offset, bool ro = false)  { return field(name, offset, FIELD_POINTER, ro); }
            NativeStructDef *end();

        private:
            VM *vm_;
            NativeStructDef *def_;
        };
        NativeStructBuilder register_native_struct(const char *name, uint16_t size,
                                                   NativeStructCtor ctor = nullptr,
                                                   NativeStructDtor dtor = nullptr);

        /* Create a native struct instance from C++ (e.g. inside a NativeFn) */
        Value make_native_struct(NativeStructDef *def, Value *args = nullptr, int nargs = 0);

        /* --- Instance API (for C++ embedding) --- */
        Value make_instance(ObjClass *klass);                    /* creates instance, no init */
        Value make_instance(ObjClass *klass, Value *args, int nargs); /* creates + calls init */
        /* Wraps a host-owned object: new instance of `klass` (or of a script
        ** subclass) with native_data = ptr, WITHOUT running the native
        ** constructor or init. The instance is marked borrowed: neither the GC
        ** nor destroy_instance() ever calls the class's native_dtor on ptr. */
        Value make_instance_borrowed(ObjClass *klass, void *native_data);
        void destroy_instance(Value instance);                   /* destroy persistent instance */
        /* Create a native struct instance from C++ (e.g. inside a NativeFn). */
        Value invoke(Value instance, const char *method, Value *args, int nargs);
        Value invoke(Value instance, int slot, Value *args, int nargs); /* vtable slot, O(1) */
        /* `xs.append` read as a value: a bound method over a small function that makes the same OP_INVOKE.
        ** False when the receiver's type has no builtin method of that name. */
        bool builtin_method_value(Value receiver, ObjString *name, Value *out);
        /* The receiver's builtin type has a method `name` (a vector: assumed). False for a value with no methods. */
        bool builtin_type_has_method(Value receiver, const char *name);
        /* `Cls.method` read as a value: called as f(obj, ...) it is `Cls.method(obj, ...)`. */
        Value unbound_method_value(ObjClass *klass, ObjString *name);
        Value invoke_wrapper(Value receiver, ObjString *name, int sel);
        Value invoke_operator(Value instance, int slot, Value *args, int nargs);

        /* --- Script instances as iterables: __iter__, __next__, __getitem__ --- */
        /* Does the class (or an ancestor) have __iter__ or __getitem__? */
        bool instance_iterable(Value v);
        /* One step over an instance, with `*src` the iterable and `*idx` an int
        ** that starts at 0. 1: an item is in *out. 0: finished. 2: __iter__ gave
        ** something else and *src now holds it (an instance with __next__, then
        ** with *idx = -1; a list or generator otherwise): ask again. -1: an error
        ** is in flight. StopIteration ends a __next__, IndexError a __getitem__;
        ** they are swallowed here. *src and *idx must live where the collector
        ** sees them (registers) or it must be paused. */
        int iter_instance_next(Value *src, Value *idx, Value *out);
        /* One step over any iterable the `for` statement takes (list, tuple, str,
        ** dict keys, set, range, generator, instance), with the same contract and
        ** the same state as iter_instance_next: *idx starts at 0 and belongs to
        ** the loop. `for` itself, iter()/next(), list(), map(), filter() and the
        ** other natives that consume an iterable all step through it. */
        int iter_step(Value *src, Value *idx, Value *out);
        /* iter(x): x itself for a generator or an iterator, what __iter__ gave for
        ** an instance, a new iterator for the rest. False with the error set. */
        bool iter_of(Value x, Value *out);
        /* OP_ZIPNEXT on its slots. 1: dst written; 0: a source ended; -1: the error is set. */
        int zip_next(Value *slots, int cfg, Value *dst);
        /* What iter(), map(), filter(), zip(), enumerate() and reversed() give: instances of native classes, known by a
        ** negative ObjClass::cpp_type_id. The first two fields of `iterator` and `reversed` are the iterable and the
        ** position; of the others, the 3n slots zip_next walks (a hidden list) and n, then the function (of zip: strict). */
        enum IteratorKind { ITER_PLAIN, ITER_MAP, ITER_FILTER, ITER_ZIP, ITER_ENUMERATE, ITER_REVERSED, ITER_KINDS };
        static bool is_iterator(Value v) { return is_instance(v) && as_instance(v)->klass->cpp_type_id < 0; }
        /* One step, as iter_step: 1, 0 or -1. `it` must be where the collector sees it. */
        int iterator_step(ObjInstance *it, Value *out);
        /* Every item that is left. From a native. False with the error set. */
        bool iterator_drain(ObjInstance *it, ItemList &all);
        /* A new one over the n sources: iter() of each now. `at`: the position (reversed) or the first number (enumerate).
        ** From a native, with the collector paused. False with the error set. */
        bool make_iterator(IteratorKind kind, Value fn, const Value *sources, int n, int64_t at, Value *out);
        /* The method `name` of the instance, if it has one. */
        bool find_instance_method(Value instance, const char *name, Value *out);
        /* An instance in `if obj:`: __bool__, else __len__ != 0, else true. False with the error set when
        ** the method fails. Only for a class that has one of the two (instance_has_truth_method). */
        static int stands_for(Value v) { return is_instance(v) ? as_instance(v)->klass->stands_for : STANDS_FOR_NONE; }
        ZEN_FAILURE Value plain_value(Value v);          /* the dict, list... of an instance that stands for one, else v itself */
        ZEN_FAILURE ObjMap *mapping_of(Value v);         /* v as a dict, or nullptr (check had_error()) */
        static bool instance_has_truth_method(Value v)
        {
            const ObjClass *k = as_instance(v)->klass;
            return !is_nil(k->operator_slots[SLOT_BOOL]) || !is_nil(k->operator_slots[SLOT_LEN]);
        }
        bool instance_truth(Value v);

        /* fn called with `self` as its first argument (no bound method made). */
        Value call_method(Value self, Value fn, Value *args, int nargs);

        enum OperatorSlot : int
        {
            SLOT_ADD = 0,
            SLOT_RADD,
            SLOT_SUB,
            SLOT_RSUB,
            SLOT_MUL,
            SLOT_RMUL,
            SLOT_DIV,
            SLOT_RDIV,
            SLOT_MOD,
            SLOT_RMOD,
            SLOT_NEG,
            SLOT_EQ,
            SLOT_LT,
            SLOT_LE,
            SLOT_GT, /* reflected partner of LT: `a < b` may run b.__gt__(a) */
            SLOT_GE, /* reflected partner of LE */
            SLOT_STR,
            SLOT_LEN,
            SLOT_IDIV,
            SLOT_POW,
            SLOT_BOOL,
            SLOT_HASH,
            SLOT_OPERATOR_COUNT = kOperatorSlotCount
        };

              /* --- Fiber API --- */
        ObjFiber *new_fiber(ObjClosure *closure, int stack_size = 256, int max_frames = kMaxFrames);
        Value resume_fiber(ObjFiber *fiber, Value val);
        /* One step of a generator, as next() takes it: true with the
        ** yielded value, false when it has finished or failed (had_error()
        ** tells which). Natives use it to consume a generator. */
        bool generator_next(ObjFiber *gen, Value *out, Value sent = val_nil());
        /* The generators still suspended inside a try or a with are closed: their `finally` runs. The end of a program;
        ** while it runs the collector closes those that nothing holds. */
        void close_generators();
        bool keep_dropped_generators(); /* for gc_collect */
        void close_dropped();           /* the ones it found */
        static ObjFiber *delegated_to(ObjFiber *gen);
        bool at_safepoint() const { return at_safepoint_; }
        /* The call of a function with `yield` in it: a suspended fiber whose first
        ** frame holds `self` (null: a plain function) and the arguments, with
        ** defaults filled and *args packed as for any other call. Every path that
        ** reaches a generator function ends here. nullptr: the arguments do not
        ** fit and the error is raised. The result must be rooted by the caller
        ** before anything else allocates. */
        ObjFiber *make_generator(ObjClosure *cl, const Value *self, const Value *args, int nargs);

        /* --- File I/O (for import) --- */
        void add_search_path(const char *dir);
        /* A module kept in memory: `import name` that finds no .py in the search paths compiles this
        ** text (so folders win, then memory). Works with set_import_sandbox and forget_script_modules.
        ** Errors name it "<name>.py". The text is copied; the same name again replaces it. */
        void add_module_source(const char *name, const char *source);
        /* The same from `length` bytes; a NUL byte among them fails the import. */
        void add_module_source(const char *name, const char *source, size_t length);
        /* The modules in zenpy that come with libzen (zen_script_libs), or a table of the host's own; it stays the
        ** caller's. They are looked for last, after files and add_module_source. Errors name them "<zen>/<name>.py". */
        void set_script_libs(const ScriptLib *table) { script_libs_ = table; }
        const ScriptLib *find_script_lib(const char *name) const;
        char *read_file(const char *path, const char *relative_to, long *out_size,
                        char *resolved_path = nullptr, int resolved_max = 0);

        /* --- Callbacks (platform I/O) --- */
        void set_callbacks(const ZenCallbacks &cb) { callbacks_ = cb; }
        const ZenCallbacks &callbacks() const { return callbacks_; }

        /* --- Strings (para embedding — internadas) --- */
        ObjString *make_string(const char *str, int length = -1);

        /* --- GC --- */
        GC &get_gc() { return gc_; }
        ObjFiber *current_fiber() const { return current_fiber_; }

        /* --- Debugging ---
        ** With a hook set, the VM calls it before an instruction whose source
        ** line, function or call depth differs from the last one it reported:
        ** once a line, so a host can stop at a breakpoint or a step and read
        ** the frames meanwhile. The hook is not called again while it runs.
        ** Without one the dispatch is as it always was. Frame 0 is the
        ** innermost; a local is one of the frame's named ones in scope at its
        ** instruction.
        ** The dispatch only has the hook in a build with ZEN_DEBUG_HOOK=1; in
        ** any other set_debug_hook returns false and the VM runs exactly as it
        ** would with no debugger. */
        typedef void (*DebugHook)(VM *vm, void *user);
        bool set_debug_hook(DebugHook hook, void *user);
        bool debugging() const { return debug_hook_ != nullptr; }
        int debug_frame_count() const;
        ObjFunc *debug_frame_function(int depth) const;
        int debug_frame_line(int depth) const;
        int debug_local_count(int depth) const;
        const char *debug_local_name(int depth, int index) const;
        Value debug_local_value(int depth, int index) const;
        /* Changes the variable the two above show; closures that hold it see the change. False: no such variable. */
        bool debug_set_local(int depth, int index, Value v);
        /* The value as repr() writes it, cut to fit capacity (with its
        ** terminator); the length written. */
        int debug_value_text(Value value, char *out, int capacity);

        /* --- GC root for natives (Lua-style) ---
        ** Copies v into the slot at the current fiber's stack_top and bumps
        ** it. The GC marks the fiber stack up to stack_top, so the value
        ** survives any collection a later allocation triggers. The VM resets
        ** stack_top when the native returns — roots live exactly as long as
        ** the call, no cleanup in the native. Only meaningful inside a
        ** ZEN_NATIVE_GC_SAFE native; under the default paused-GC convention
        ** it is harmless and does nothing useful. Returns the slot, or NULL
        ** (with a runtime error raised) if the fiber stack is full. */
        Value *root(Value v);
        void collect();
        void collect_from_script(); /* the script's collect(): waits when a native further out is running */

        /* --- Collector tuning ---
        ** min_threshold_bytes: the heap size below which no collection runs
        ** (the first cycle fires there). grow_factor: after a cycle the next
        ** one is scheduled at live_bytes * grow_factor (never below the
        ** minimum). Out-of-range values are clamped, not rejected: the
        ** minimum to >= 64 KB, the factor to >= 1.0. Raising the minimum
        ** above the current heap size moves the pending threshold up at
        ** once; while the GC is paused the saved threshold is updated. */
        void set_gc_tuning(size_t min_threshold_bytes, float grow_factor);
        void gc_tuning(size_t *min_out, float *factor_out) const;

        void gc_mark_roots(); /* mark all VM roots for GC */

        /* --- Host references: GC roots owned by C++ ---
        ** A Value kept only in C++ memory (a stored callback, a script
        ** component instance, a cached handle) is invisible to the
        ** collector, which runs at any script call or loop back edge: it
        ** would be freed under the host. ref() keeps v alive until unref().
        **
        **   int h = vm.ref(callback);   // handle, valid until unref(h)
        **   ... any amount of script execution / collections ...
        **   Value cb = vm.deref(h);     // the same object, still alive
        **   vm.call_fn(cb, args, n);
        **   vm.unref(h);
        **
        ** Handles are indices into a table with a free list, so they are
        ** cheap, reusable and stable (never invalidated by other refs).
        ** unref() of an already-released (or never-issued) handle is
        ** ignored -- a double release cannot corrupt the free list; deref()
        ** of such a handle returns nil. Prefer the zen::Ref RAII wrapper
        ** (below) so the release cannot be forgotten. */
        int ref(Value v);
        Value deref(int h) const;
        void unref(int h);
        int ref_count() const; /* live references (for tests / leak checks) */

        /* A compiled function handed to the host: a GC root until the VM dies
        ** or release_function, so the host may run it later, and more than once.
        ** Compiler::compile and load_bytecode_buffer call this; eval and import do not. */
        void keep_function(ObjFunc *func);
        /* Drops one keep. Release once the host will not pass the pointer to run
        ** again; what the script defined stays alive. Not kept: does nothing. */
        void release_function(ObjFunc *func);
        int kept_function_count() const; /* for tests / leak checks */

        /* --- Error reporting (for native functions) ---
        ** The message may start "ValueError: " (or any builtin exception name) to pick the
        ** exception class a `try` sees; otherwise the class is read from the text. */
        ZEN_FAILURE void runtime_error(const char *fmt, ...);

        /* --- Exceptions: try / except / finally / raise ---
        ** The builtin classes are opened with the base lib. */
        enum ExcKind : uint8_t
        {
            EXC_BASE, EXC_EXCEPTION, EXC_ARITHMETIC, EXC_ZERODIV, EXC_OVERFLOW, EXC_ASSERTION,
            EXC_ATTRIBUTE, EXC_EOF, EXC_IMPORT, EXC_MODULE_NOT_FOUND, EXC_LOOKUP, EXC_INDEX, EXC_KEY,
            EXC_MEMORY, EXC_NAME, EXC_UNBOUND_LOCAL, EXC_OS, EXC_FILE_NOT_FOUND, EXC_PERMISSION, EXC_FILE_EXISTS,
            EXC_IS_A_DIRECTORY, EXC_NOT_A_DIRECTORY, EXC_TIMEOUT, EXC_RUNTIME,
            EXC_NOT_IMPLEMENTED, EXC_RECURSION, EXC_STOP_ITERATION, EXC_SYNTAX, EXC_TYPE, EXC_VALUE,
            EXC_KEYBOARD_INTERRUPT, EXC_SYSTEM_EXIT, EXC_GENERATOR_EXIT, EXC_COUNT
        };
        void define_exceptions();
        /* The class of the objects iter() makes over a list, string, dict, set or range. */
        void define_iterator();
        ObjClass *slice_class(); /* the class of slice(1, 5): what __getitem__ gets for obj[1:5] */
        /* The builtin names made when a script first reads them (slice, object, Ellipsis, NotImplemented, and iter and
        ** next as values); undefined for any other name. */
        Value late_builtin(const char *name);
        Value handled_exception(int *below);
        ObjMap *script_names(const char *file, bool module);
        bool import_packages(Value *module, ObjString *path, bool link);
        bool import_from(Value *module, ObjString *path);
        bool as_index(Value *v);
        ZEN_FAILURE bool range_arguments(Value *v);
        void note_script_globals() { if (first_script_global_ < 0) first_script_global_ = num_globals_; }
        bool prints_elsewhere() const { return !is_nil(print_to_); }
        bool print_piece(const char *text, int len);
        bool is_late_builtin(Value v) const; /* iter, next, print: the compiler does their calls itself */
        bool is_not_implemented(Value v) const { return is_obj(v) && is_obj(not_implemented_) && v.as.obj == not_implemented_.as.obj; }
        bool is_callable(Value v);
        ObjClass *exception_class(ExcKind kind) const { return exception_classes_[kind]; }
        /* With it on, an uncaught SystemExit (sys.exit, raise SystemExit) ends the run as in CPython: no traceback, a
        ** code that is not a number written to stderr, exit_requested() true, and exit_status() what the process
        ** should return. The VM never ends the process. Off (the default), it is reported as any uncaught exception. */
        void set_exit_handling(bool on) { handle_exit_ = on; }
        bool exit_requested() const { return exit_requested_; } /* a SystemExit ended the run */
        int exit_status() const { return exit_status_; }
        bool is_exception_instance(Value v) const;
        bool exception_matches(Value exc, Value types) const;
        /* A new exception instance of `kind` with `message` as its only argument. */
        Value make_exception(ExcKind kind, const char *message);
        /* `raise value`: an instance, or a class that is instantiated. Starts the unwinding. */
        void raise_value(Value value, bool reraise);
        /* KeyError with the key itself as its argument, so str(e) is repr(key). */
        ZEN_FAILURE void raise_key_error(Value key);
        ZEN_FAILURE void raise_argument_count(const ObjFunc *fn, int nargs); /* more or fewer than its parameters */
        ZEN_FAILURE void raise_missing_arguments(const ObjFunc *fn, ObjString *const *names, int count);
        ZEN_FAILURE void raise_stop_iteration(Value returned); /* e.value: what the generator returned */
        /* next(it) after iter_step gave 0: the StopIteration a __next__ raised, or a new one with `returned` */
        ZEN_FAILURE void raise_iteration_end(Value it, Value returned);

    private:
        /* --- Dispatch (hot path) — implementado em vm_dispatch.cpp --- */
        void execute(ObjFiber *fiber);
        /* A native calling back into scripts (an operator, __eq__, __repr__, a sort key) nests execute() on the C
        ** stack, and kMaxFrames does not bound that on a 1 MB thread stack or under ASAN: once the fiber is deep, the
        ** stack itself is asked. True with RecursionError set. */
        bool reentry_too_deep()
        {
            return current_fiber_ && current_fiber_->frame_count >= kStackAskDepth && reentry_stack_error();
        }
        bool reentry_stack_error();
        /* A native destructor that calls script: it runs while the collector frees objects, so the call is
        ** refused (a message on stderr, nil returned) and nothing in the VM is touched. */
        bool host_call_refused() { return __builtin_expect(gc_.in_destructor != 0, 0) && refuse_host_call(); }
        bool refuse_host_call();
        bool reentry_limit(ObjFiber *fiber); /* past kStackAskDepth frames: the frame table, then the C stack */
        void execute_plain(ObjFiber *fiber);   /* the interpreter loop */
        void execute_metered(ObjFiber *fiber); /* the same, counting instructions, where one loop cannot do both (vm_execute.inl) */
        bool metered_ = false;
        bool budget_enabled_ = false;
        bool stop_enabled_ = false;
        int64_t budget_left_ = 0;
        int64_t meter_chunk_ = 0;
        int64_t meter_left_ = 0;
        size_t meter_labels_ = 256; /* kMeteredLabels */
        std::atomic<bool> stop_requested_{false};
        bool meter_refill();

        /* --- Helpers internos --- */
        ObjUpvalue *capture_upvalue(ObjFiber *fiber, Value *local);
        void close_upvalues(ObjFiber *fiber, Value *last);
        /* A callee that fails stops the loop where it is, its frames still on the fiber. A host call that ran it
        ** from inside a native (call_fn, make_instance's __init__, an operator) takes them off again, or a host that
        ** clears the error and goes on would return into the callee's frame instead of its own (bug 171). */
        void drop_failed_frames(ObjFiber *fiber, int depth, Value *base)
        {
            if (fiber->frame_count > depth)
            {
                close_upvalues(fiber, base);
                fiber->frame_count = depth;
            }
        }
        void release_fiber_stack(ObjFiber *fiber);
        bool call_value(ObjFiber *fiber, Value callee, int nargs, int nresults);
        /* self_slots = 1: the receiver already sits on the stack just below
        ** the nargs arguments (a bound-method call); arity counts the
        ** arguments only, as for OP_INVOKE. */
        bool call_closure(ObjFiber *fiber, ObjClosure *closure, int nargs, int nresults,
                          int self_slots = 0);
        /* C++ entry points do not put their arguments on a GC-marked VM
        ** stack. Keep the public native-call convention in one place. */
        Value call_native_from_cpp(ObjNative *native, Value receiver,
                                   Value *args, int nargs, bool has_receiver,
                                   bool check_arity = true, ObjMap *keywords = nullptr);
        /* `self` != nullptr: a bound-method call, *self becomes parameter 0. */
        Value call_closure_from_cpp(ObjClosure *closure, Value *args, int nargs,
                                    const Value *self = nullptr);
        void run_nested(ObjClosure *closure);
        char *try_read_cb(const char *path, long *out_size); /* read file via callbacks */

        /* find_global moved to public */

        /* --- Estado --- */
        GC gc_;

        /* Host reference table (ref/deref/unref). Opaque here so this public
        ** header does not pull in the ct containers; defined in vm.cpp. */
        struct HostRefs;
        HostRefs *host_refs_;
        friend struct OpenFile;
        OpenFile *unwritten_files_ = nullptr; /* open files of the script written to since their last flush (builtin_file.cpp) */
        ObjClass **bound_types_ = nullptr; /* indexed by ClassOf<T>::id(); marked as roots */
        int32_t bound_types_n_ = 0;

        /* Globals — dynamic. Grows on demand via def_global up to
        ** kMaxGlobalsHard (65536, dictated by OP_GETGLOBAL Bx encoding).
        ** Same safety argument as selectors_: callers only hold integer
        ** indices, never raw pointers into the array, so realloc is safe. */
        Value *globals_;
        uint32_t hidden_serial_ = 0;
        bool import_sandbox_ = false;
        bool plugins_enabled_ = true;
        bool sandbox_ = false;
        bool strict_ = false;
        ObjMap *build_module_map(int saved_globals, int post_compile_globals, const Value *snapshot, const char *file,
                                 const char *name);
        /* `mod.name` the module does not have: `__name__`, else the AttributeError (false). */
        bool module_missing_attr(ObjMap *module, ObjString *name, Value *out);
        bool reads_from_import() const;
        char *read_import_file(const char *path, long *out_size, char *resolved_path, int resolved_max);
        bool import_error_reported_ = false; /* the module was found but failed: its own error was already printed */
        ObjMap *import_module_ = nullptr; /* the module map OP_IMPORT is filling while init_fn runs */
        int *script_module_slots_ = nullptr; /* the globals OP_IMPORT cached a .py module in */
        int script_module_count_ = 0;
        int script_module_capacity_ = 0;
        int module_slot(const char *name) const; /* its global, which may hold no module any more; -1: never imported */
        int find_module(const char *name) const; /* the same, -1 too when it holds none */
        int keep_module(const char *name, Value module);
        void remember_script_module(int gidx);
        ObjString **global_names_;
        /* Where a name is in a table of names that only grows: open addressing, slot = index + 1. A name in the table
        ** twice is found at its first place. */
        struct NameIndex
        {
            int32_t *slots = nullptr;
            int32_t capacity = 0; /* a power of two */
            int32_t used = 0;
            int find(ObjString *const *names, int count, const char *name, int len, uint32_t hash) const;
            bool add(ObjString *const *names, int index);
            void clear();
        };
        int num_globals_;
        int globals_capacity_;
        bool grow_globals(int required); /* internal — returns false on hard cap */

        /* Main fiber (script top-level corre aqui) */
        ObjFiber *main_fiber_;
        ObjFiber *current_fiber_; /* fiber actualmente a executar */
        int fiber_depth_;         /* current nested execute() depth */
        int run_depth_;           /* nested VM::run() depth — see run_nested */
        int external_call_stop_depth_; /* return to C++ when nested script call unwinds here */
        bool had_error_;          /* runtime error occurred */
        /* An exception in flight: raised, and a handler somewhere will take it. Nil
        ** otherwise. When no handler exists the error is printed at once, as always. */
        Value pending_exception_ = val_nil();
        Value cold_value_ = val_nil();       /* what missing_field_value() found, read at once */
        Value iteration_end_ = val_nil(); /* what the last __next__ ended with: read at once by raise_iteration_end, not a root */
        ObjClass *exception_classes_[EXC_COUNT] = {};
        ObjClass *iterator_classes_[ITER_KINDS] = {}; /* by kind; the first is made at the start, the others when needed */
        int iterator_depth_ = 0;                      /* iterators inside iterators that are in a step now */
        ObjClass *iterator_class(IteratorKind kind);
        int iterator_walk(ObjInstance *it, int kind, Value *out, ItemList *all);
        /* In the position of `for ... in d.values()`, `d.items()` and `d.keys()`, above the size of the dict */
        static constexpr uint32_t LOOP_VALUES = 1u << 30, LOOP_ITEMS = 2u << 30, LOOP_KEYS = 3u << 30, LOOP_WHAT = 3u << 30;
        static int loop_over_dict(const Instruction *ip, Value *reg, Value dict, int base, uint32_t what);
        int loop_table_step(const Value &table, Value &position, Value &out);
        int iterator_walk_inside(ObjInstance *it, int kind, Value *out, ItemList *all);
        int iter_script_next(Value *src, Value *idx, Value *out);
        int zip_step(Value *slots, int n, int cfg, Value *dst);
        ZEN_FAILURE int zip_strict_end(Value *slots, int n, int ended);
        Value call_iteration(Value self, Value fn, bool method, Value *args, int nargs, ExcKind stop, bool *ended);
        /* While a script method runs for the iteration protocol, an exception it
        ** raises must come out as a value even without a try around: the caller
        ** looks at it (StopIteration ends the loop) before deciding to report. */
        int exception_probe_ = 0;
        bool take_exception(ExcKind a, ExcKind b);
        Value call_fn_bound(Value callee, bool bound, Value bound_self, Value *args, int nargs);
        Value call_class(ObjClass *klass, Value *args, int nargs);
        /* vm_cold.inl */
        Value call_other(Value callee, bool bound, Value self, const Value *args, int nargs);
        bool prepare_call(Value callee, const Value *self, Value *slot, int nargs, ObjMap *kw, const Value *stack_end, int *count);
        int encode_call(Value *args, int nargs, ObjMap *kw);
        ZEN_FAILURE bool wide_result();
        ZEN_FAILURE int relay_call(Value callee, bool has_self, Value *slot, int a, int nargs, int nresults, ObjMap *kw, const char *method);
        ZEN_FAILURE bool relay_field_call(ObjString *name, Value *slot, int a, int nargs, int nresults, ObjMap *kw);
        ZEN_FAILURE bool construct_native_kw(ObjClass *klass, Value *slot, int nargs, ObjMap *kw);
        int relay_a_ = 0, relay_nargs_ = 0, relay_nresults_ = 0; /* the call relay_call laid out, for call_relaid */
        ZEN_FAILURE bool index_other(Value container, Value key, Value *out);
        ZEN_FAILURE bool set_index_other(Value container, Value key, Value val);
        int index_of(Value container, Value *key);
        bool match_attr(Value v, Value *a);
        ZEN_FAILURE bool del_index_other(Value container, Value key);
        bool other_method(Value *slot, const char *name, int nargs);
        bool builtin_dunder(Value *slot, const char *name, int nargs);
        ZEN_FAILURE Value free_method_value(Value receiver, Value marker);
        bool cold_op(int kind, Value *a, Value *b);
        ZEN_FAILURE bool seal_class(ObjClass *klass, ObjMap *keywords);
        bool finish_enum(ObjClass *klass);
        ObjMap *enum_members(Value v);
        bool enum_list(Value v, Value *out);
        ZEN_FAILURE bool construct_other(ObjClass *klass, Value *slot, int nargs);
        ZEN_FAILURE bool construct_by_new(ObjClass *klass, Value method, Value *slot, int nargs);
        ZEN_FAILURE int object_method(const char *name, Value *slot, int nargs); /* super().name(...) that only object has */
        ZEN_FAILURE int iter_other(Value *src, Value *idx);
        ZEN_FAILURE bool len_other(Value v, Value *out);
        ZEN_FAILURE int contains_other(Value haystack, Value needle);
        int generator_throw(ObjFiber *gen, Value exc, Value *out);
        bool generator_close(ObjFiber *gen);
        int generator_method(ObjFiber *gen, const char *name, const Value *args, int nargs, Value *out);
        void generator_stop_error(ObjFiber *fiber);
        ZEN_FAILURE bool get_slice(Value container, const Value *bounds, Value *out);
        ZEN_FAILURE int get_by_slice(Value container, Value key, Value *out);
        void mark_late_builtins();
        ObjClass *slice_class_ = nullptr, *object_class_ = nullptr;
        Value ellipsis_ = val_nil(), not_implemented_ = val_nil();
        static const int kLateNatives = 10; /* iter, next, print, property, exit, quit, ascii, globals, sys.exc_info, __collect__ */
        Value late_natives_[kLateNatives] = {val_nil(), val_nil(), val_nil(), val_nil(), val_nil(),
                                             val_nil(), val_nil(), val_nil(), val_nil(), val_nil()};
        Value print_to_ = val_nil(); /* sys.stdout when a script changed it, else None */
        int first_script_global_ = -1; /* the globals below are the VM's own and the host's; -1: no script yet */
        bool module_extra(ObjMap *module, const char *name, Value *out);
        ZEN_FAILURE bool set_library_attr(Value receiver, ObjString *name, Value val);
        ZEN_FAILURE bool print_elsewhere(Value v, int kind, bool newline);
        static const int kLateExceptions = 30;
        ObjClass *late_exceptions_[kLateExceptions] = {}; /* the classes of CPython that the VM never raises */
        ObjClass *late_exception(const char *name);
        void exception_defaults(ObjClass *klass);
        bool fatal_error_ = false; /* the error in flight cannot be caught (instruction budget, stop request) */
        bool handler_in_reach();
        bool unwind_to_handler(ObjFiber *fiber);
        void report_uncaught(Value exc);
        void take_exit(Value exc); /* an uncaught SystemExit, with set_exit_handling */
        void write_uncaught(Value exc); /* the text of report_uncaught, without touching the fiber state */
        /* Forget the error in flight without a word: it was consumed on purpose (take_exception). */
        void discard_error() { had_error_ = false; key_error_ = false; pending_exception_ = val_nil(); fatal_error_ = false; }
        void emit_error_text(const char *text, int len);

        DebugHook debug_hook_ = nullptr;
        void *debug_user_ = nullptr;
        bool in_debug_hook_ = false;
        ObjFunc *debug_func_ = nullptr;
        int debug_line_ = -1;
        int debug_depth_ = -1;
        void debug_step(ObjFiber *fiber);
        const CallFrame *debug_frame(int depth) const;
        const LocVar *debug_local(int depth, int index) const;

        /* Search paths for include/import */
        static const int MAX_SEARCH_PATHS = 16;
        char *search_paths_[MAX_SEARCH_PATHS];
        int num_search_paths_;
        struct MemModule { char *name; char *source; size_t length; };
        MemModule *mem_modules_ = nullptr;
        int num_mem_modules_ = 0;
        int mem_modules_capacity_ = 0;
        const ScriptLib *script_libs_ = nullptr;

        /* Platform I/O callbacks */
        ZenCallbacks callbacks_;

        /* Module registry */
        static const int MAX_LIBS = 32;
        const NativeLib *libs_[MAX_LIBS];
        int num_libs_;

        /* Loaded plugin handles (for cleanup) */
        static const int MAX_PLUGINS = 16;
        void *plugin_handles_[MAX_PLUGINS];
        int num_plugins_;

        /* Method selector table (for vtable dispatch).
        ** Dynamic: grows on demand via intern_selector().
        ** The array of pointers may move on realloc, but:
        **   - Slot indices (int) returned to callers stay valid forever
        **     (we only append, never reorder).
        **   - The ObjString* objects themselves are GC-allocated and never
        **     move when this array reallocates.
        ** So no caller is at risk of dangling references after a grow. */
        static const int kInitSelectorCapacity = 32;
        ObjString **selectors_;       /* interned method names (heap-allocated) */
        int num_selectors_;
        int selectors_capacity_;
        int init_selector_; /* vtable slot of "__init__": -1 until that name is interned */

        /* Builtin-method selector slots — resolved once at construction so
        ** invoke_string.inl (and friends) can dispatch via switch(sel_slot)
        ** instead of the memcmp chain OP_INVOKE otherwise falls back to for
        ** non-instance receivers. See docs/plano-selector-dispatch-builtins.md. */
        struct BuiltinSelectors
        {
            int str_len, str_sub, str_find, str_upper, str_lower, str_split,
                str_trim, str_strip, str_replace, str_starts_with, str_startswith,
                str_ends_with, str_endswith, str_char_at, str_byte_at, str_repeat,
                str_count, str_pad_left, str_pad_right, str_contains, str_reverse,
                str_join, str_lstrip, str_rstrip, str_title, str_capitalize,
                str_swapcase, str_isalpha, str_isdigit, str_isalnum, str_isspace,
                str_isupper, str_islower, str_index, str_rfind, str_rindex,
                str_center, str_ljust, str_rjust, str_zfill, str_splitlines,
                str_rsplit, str_partition, str_rpartition, str_format;

            int arr_push, arr_append, arr_pop, arr_len, arr_remove, arr_insert,
                arr_slice, arr_reverse, arr_clear, arr_contains, arr_join,
                arr_sort, arr_index_of, arr_index, arr_dump, arr_count,
                arr_extend, arr_copy;

            int map_set, map_get, map_has, map_delete, map_keys, map_values,
                map_items, map_size, map_clear, map_dump, map_update,
                map_setdefault, map_pop, map_copy;

            int set_add, set_has, set_delete, set_size, set_clear, set_values,
                set_dump, set_discard, set_remove, set_issubset, set_issuperset,
                set_isdisjoint, set_union, set_intersection, set_difference,
                set_symmetric_difference, set_copy;

            int buf_len, buf_fill, buf_byte_len, buf_tolist, buf_copy,
                buf_slice, buf_type_name;

            int vec_length, vec_length_sq, vec_normalized, vec_dot, vec_cross,
                vec_distance, vec_distance_sq, vec_lerp, vec_abs, vec_with_x,
                vec_with_y, vec_with_z, vec_to_list;
        };
        BuiltinSelectors bsel_;
        void init_builtin_selectors();

        /* Rare branches pulled out of execute(). Keeping them inline made the
        ** interpreter body large enough that ip/R/K/frame could not all stay
        ** in machine registers, so every opcode paid reload traffic. */
        bool call_make_struct(Value *R, int a, int nargs, Value callee);
        void call_make_native_struct(Value *R, int a, int nargs, Value callee);
        ObjFunc *compile_eval_source(const char *source);
    public:
        /* The file of the script code running now (null without one), and whether it is a module still being imported. */
        ObjString *caller_file(bool *importing = nullptr) const;
    private:
        /* Innermost list.sort() in progress; slot 0 links to the one around it. */
        ObjArray *sort_hold_ = nullptr;

        /* Dense method ids, per receiver type.
        **
        ** bsel_ turned each builtin method name into a selector slot, which
        ** removed the memcmp chain but left a linear scan of int comparisons
        ** (44 of them for the last string method). These tables collapse that
        ** scan into one array read: sel_slot indexes straight into a dense
        ** id, and the invoke_*.inl files switch() on that id — case labels
        ** are enum constants, so the compiler builds a real jump table on
        ** every target, MSVC's switch-dispatch mode included.
        **
        ** Per type, not global: `len`, `copy`, `count` and 13 other names are
        ** shared between receivers and intern to the SAME slot (101 fields,
        ** 79 distinct slots), so one global table could not tell
        ** string.len from array.len. */
        enum StrMethod : uint8_t { STR_NONE = 0, STR_LEN, STR_SUB, STR_FIND,
            STR_UPPER, STR_LOWER, STR_SPLIT, STR_TRIM, STR_STRIP, STR_REPLACE,
            STR_STARTS_WITH, STR_STARTSWITH, STR_ENDS_WITH, STR_ENDSWITH,
            STR_CHAR_AT, STR_BYTE_AT, STR_REPEAT, STR_COUNT, STR_PAD_LEFT,
            STR_PAD_RIGHT, STR_CONTAINS, STR_REVERSE, STR_JOIN, STR_LSTRIP,
            STR_RSTRIP, STR_TITLE, STR_CAPITALIZE, STR_SWAPCASE, STR_ISALPHA,
            STR_ISDIGIT, STR_ISALNUM, STR_ISSPACE, STR_ISUPPER, STR_ISLOWER,
            STR_INDEX, STR_RFIND, STR_RINDEX, STR_CENTER, STR_LJUST, STR_RJUST,
            STR_ZFILL, STR_SPLITLINES, STR_RSPLIT, STR_PARTITION,
            STR_RPARTITION, STR_FORMAT };
        enum ArrMethod : uint8_t { ARR_NONE = 0, ARR_PUSH, ARR_APPEND, ARR_POP,
            ARR_LEN, ARR_REMOVE, ARR_INSERT, ARR_SLICE, ARR_REVERSE, ARR_CLEAR,
            ARR_CONTAINS, ARR_JOIN, ARR_SORT, ARR_INDEX_OF, ARR_INDEX, ARR_DUMP,
            ARR_COUNT, ARR_EXTEND, ARR_COPY };
        enum MapMethod : uint8_t { MAP_NONE = 0, MAP_SET, MAP_GET, MAP_HAS,
            MAP_DELETE, MAP_KEYS, MAP_VALUES, MAP_ITEMS, MAP_SIZE, MAP_CLEAR,
            MAP_DUMP, MAP_UPDATE, MAP_SETDEFAULT, MAP_POP, MAP_COPY };
        enum SetMethod : uint8_t { SET_NONE = 0, SET_ADD, SET_HAS, SET_DELETE,
            SET_SIZE, SET_CLEAR, SET_VALUES, SET_DUMP, SET_DISCARD, SET_REMOVE,
            SET_ISSUBSET, SET_ISSUPERSET, SET_ISDISJOINT, SET_UNION,
            SET_INTERSECTION, SET_DIFFERENCE, SET_SYMMETRIC_DIFFERENCE,
            SET_COPY };
        enum BufMethod : uint8_t { BUF_NONE = 0, BUF_LEN, BUF_FILL,
            BUF_BYTE_LEN, BUF_TOLIST, BUF_COPY, BUF_SLICE, BUF_TYPE_NAME };
        enum VecMethod : uint8_t { VEC_NONE = 0, VEC_LENGTH, VEC_LENGTH_SQ,
            VEC_NORMALIZED, VEC_DOT, VEC_CROSS, VEC_DISTANCE, VEC_DISTANCE_SQ,
            VEC_LERP, VEC_ABS, VEC_WITH_X, VEC_WITH_Y, VEC_WITH_Z, VEC_TO_LIST };

        /* Sized to the builtin selectors, which are interned first and so
        ** occupy slots [0, num_builtin_selectors_). A sel_slot at or past
        ** that bound is a user-defined method name and cannot name a builtin
        ** — the bound check below is what keeps the lookup in range. */
        int num_builtin_selectors_ = 0;
        /* OP_CALLMOD: where a module function was last found, by name. Checked against the node on
        ** every use, so a map that changed or went away just misses. */
        struct ModCallSlot
        {
            const ObjMap *map;
            int32_t node;
        };
        ModCallSlot modcall_cache_[64] = {};
        uint8_t *str_method_ = nullptr;
        uint8_t *arr_method_ = nullptr;
        uint8_t *map_method_ = nullptr;
        uint8_t *set_method_ = nullptr;
        uint8_t *buf_method_ = nullptr;
        uint8_t *vec_method_ = nullptr;
        void init_builtin_method_tables();

        /* One array read, bounds-checked. Returns *_NONE for anything that is
        ** not a builtin method of that receiver type. */
        inline uint8_t str_method(int sel) const
        { return (unsigned)sel < (unsigned)num_builtin_selectors_ ? str_method_[sel] : 0; }
        inline uint8_t arr_method(int sel) const
        { return (unsigned)sel < (unsigned)num_builtin_selectors_ ? arr_method_[sel] : 0; }
        inline uint8_t map_method(int sel) const
        { return (unsigned)sel < (unsigned)num_builtin_selectors_ ? map_method_[sel] : 0; }
        inline uint8_t set_method(int sel) const
        { return (unsigned)sel < (unsigned)num_builtin_selectors_ ? set_method_[sel] : 0; }
        inline uint8_t buf_method(int sel) const
        { return (unsigned)sel < (unsigned)num_builtin_selectors_ ? buf_method_[sel] : 0; }
        inline uint8_t vec_method(int sel) const
        { return (unsigned)sel < (unsigned)num_builtin_selectors_ ? vec_method_[sel] : 0; }

    public:
        bool had_error() const { return had_error_; }

        /* --- Running untrusted scripts ---
        ** A VM that never calls these runs the plain interpreter loop, with no counting and
        ** no check in it. After set_instruction_budget() or enable_stop_requests() it runs the
        ** metered loop: one decrement per instruction, and the budget and the stop request
        ** looked at every few thousand. */
        /* The script is stopped with a RuntimeError nothing in the script can catch once it has run n
        ** instructions (counted from here, across every run and call). 0 lifts the limit. */
        void set_instruction_budget(int64_t n);
        int64_t instruction_budget_left() const { return budget_enabled_ ? budget_left_ : 0; }
        /* The most bytes of heap the script may hold, 0 for no limit. Checked when the collector runs (a heap that
        ** reaches the limit is collected, and one still over it afterwards is the end of the script: a MemoryError
        ** nothing can catch) and by check_alloc() before the operations that allocate a lot at once. */
        void set_memory_limit(size_t bytes) { gc_.limit = bytes; if (bytes && gc_.next_gc > bytes && gc_.pause_depth == 0) gc_.next_gc = bytes; }
        size_t memory_limit() const { return gc_.limit; }
        void memory_exceeded();
        /* False, with the MemoryError raised, when `bytes` more would pass the limit. */
        bool check_alloc(size_t bytes);
        /* Lets request_stop() work: it stops the script the same way a spent budget does. */
        void enable_stop_requests(bool on = true);
        /* May be called from any thread. False (and nothing happens) when stop requests are not enabled. */
        bool request_stop();
        /* For a native that waits (time.sleep): true, with the error set as when the interpreter finds the
        ** request, when request_stop() was called and the native must return -1 at once. */
        bool poll_stop();
        void clear_stop_request() { stop_requested_.store(false, std::memory_order_release); }
        /* zen_bind: the class this VM bound for a C++ type id (ClassOf<T>::id()), or nullptr when the type was not
        ** bound in this VM. One slot per type per VM: two VMs that bind the same type each keep their own (bug 177). */
        ObjClass *bound_class(int type_id) const
        {
            return type_id > 0 && type_id < bound_types_n_ ? bound_types_[type_id] : nullptr;
        }
        void set_bound_class(int type_id, ObjClass *klass);

        /* A host that goes on after a failed load or call puts the flag back here. An error is only silent
        ** when it reaches an except: one held for a try above the native (not yet written) is written here
        ** as uncaught, with the text it would have had without the try, before it is dropped. */
        void clear_error();

        /* `obj.name` read as a value, for natives such as getattr/hasattr:
        ** instance field, then native property (its getter runs), then a
        ** method (a bound method) — the order OP_GETFIELD uses. Returns 1 and
        ** sets *out when found, 0 when the instance has no such attribute and
        ** -1 when a getter raised a runtime error. instance_has_attr is the
        ** same lookup without calling a getter. */
        int instance_attr(Value receiver, ObjString *name, Value *out);
        int class_attr(ObjClass *klass, ObjString *name, Value *out);
        int class_own_attr(ObjClass *klass, const ObjString *name, Value *out);
        /* What every instance has: __dict__ (a copy), __class__, __doc__. 0: not one of them. */
        int instance_own_attr(Value receiver, const ObjString *name, Value *out);
        /* What a script function (or a method read as a value) has: what the script gave it, __name__, __doc__. */
        bool function_attr(Value f, const ObjString *name, Value *out);
        bool function_set_attr(Value f, ObjString *name, Value val);
        /* f.name(...) on a function that holds something callable there */
        ZEN_FAILURE bool relay_function_call(ObjString *name, Value *slot, int a, int nargs, int nresults, ObjMap *kw);
        /* `Cls.name = val`. False: a class variable that is only the starting value of a field, or a method. */
        bool class_set_shared(ObjClass *klass, ObjString *name, Value val);
        bool instance_has_attr(Value receiver, ObjString *name);
        /* As instance_attr, but an AttributeError raised on the way (a getter, __getattr__) is 0 as well. */
        ZEN_FAILURE int find_attr(Value receiver, ObjString *name, Value *out);
        /* The value of a field read by index that nothing assigned: the class's, or what __getattr__ gives. nullptr: the
        ** AttributeError is set. */
        ZEN_FAILURE const Value *missing_field_value(ObjInstance *inst, int32_t field);
        /* `obj.name = val` on an instance, as OP_SETFIELD stores it: an
        ** existing field, else a native property's setter, else a new field.
        ** 1 when stored, 0 when the receiver is not an instance, -1 on a
        ** runtime error (read-only property, setter failure). */
        /* delattr(): 1 deleted, 0 the instance has no such field, -1 with the error set. */
        int instance_delete_attr(Value receiver, ObjString *name);
        bool delete_field(Value receiver, ObjString *name); /* `del obj.name`: raises as CPython */
        int instance_set_attr(Value receiver, ObjString *name, Value val);
        bool stores_back(ObjClass *klass, ObjString *name, Value val);
        /* Why the arithmetic instruction at frame->ip cannot take its operands. True: it was xs += iterable, now done. */
        ZEN_FAILURE bool operand_error();

        /* Intern a method name → slot index (0..255). Same name → same slot. */
        int intern_selector(const char *name, int len);
        int find_selector(const char *name, int len) const;
        int num_selectors() const { return num_selectors_; }
        const char *selector_name(int idx) const { return (idx >= 0 && idx < num_selectors_ && selectors_[idx]) ? selectors_[idx]->chars : nullptr; }
        /* The interned ObjString behind a selector slot, hash already
        ** computed — module dispatch needs the key, not just the chars. */
        ObjString *selector_obj(int idx) const { return (idx >= 0 && idx < num_selectors_) ? selectors_[idx] : nullptr; }

        /* Last in the class, so the offsets of the fields the interpreter loop reads do not move. */
        mutable bool kwargs_taken_ = false; /* a native looked at kwargs(): the keywords were not ignored */
        bool key_error_ = false;            /* a __hash__ or __eq__ failed inside a dict or set operation: the opcode raises it */
        bool handle_exit_ = false;
        bool exit_requested_ = false;
        int exit_status_ = 0;

        ZEN_COLD_CALL void gc_poll();
        ZEN_COLD_CALL void gc_safepoint(); /* gc_poll() between two instructions of a script: the dropped generators are closed */
        void close_quietly(ObjFiber *gen);
        void drop_iterator(Value iterable, int reg);
        bool closing_generators_ = false;
        bool at_safepoint_ = false;

        NameIndex global_index_, selector_index_;
    };

    /* =========================================================
    ** Ref -- RAII owner of one VM::ref() handle.
    **
    ** Hosts hold Values across frames (button callbacks, signal listeners,
    ** script component instances). The collector runs at any call or loop
    ** back edge, so a Value only a C++ member refers to is not safe; this
    ** keeps it rooted for exactly as long as the Ref lives. Move-only:
    ** moving transfers the single handle, the moved-from Ref is empty, and
    ** the handle is released once. Must not outlive the VM.
    **
    **   zen::Ref cb(vm, args[0]);          // in a native: on_click(fn)
    **   ...
    **   vm.call_fn(cb.get(), a, 1);        // later, any number of frames on
    ** ========================================================= */
    struct Ref
    {
        VM *vm = nullptr;
        int h = -1;

        Ref() = default;
        Ref(VM &v, Value value) : vm(&v), h(v.ref(value)) {}
        ~Ref() { reset(); }
        Ref(Ref &&o) noexcept : vm(o.vm), h(o.h) { o.vm = nullptr; o.h = -1; }
        Ref &operator=(Ref &&o) noexcept
        {
            if (this != &o)
            {
                reset();
                vm = o.vm;
                h = o.h;
                o.vm = nullptr;
                o.h = -1;
            }
            return *this;
        }
        Ref(const Ref &) = delete;
        Ref &operator=(const Ref &) = delete;

        Value get() const { return vm && h >= 0 ? vm->deref(h) : val_nil(); }
        void reset()
        {
            if (vm && h >= 0)
                vm->unref(h);
            vm = nullptr;
            h = -1;
        }
        explicit operator bool() const { return vm != nullptr && h >= 0; }
    };

    /* builtin_base.cpp: printf-style "fmt" % rhs (rhs: one value or an array of them) */
    Value zen_percent_format(VM *vm, Value fmt, Value rhs);
    /* format_spec.cpp: the string for `format(v, spec)` / f"{v:spec}"; nil with the error set when the spec is bad */
    Value zen_format_value(VM *vm, Value v, const char *spec, int spec_len);
    /* format_spec.cpp: "{}".format(...) — the template, the positional arguments, the keyword map or null */
    Value zen_str_format(VM *vm, ObjString *tmpl, Value *args, int nargs, ObjMap *kw);
    /* vm_dispatch.cpp: a < b (<= with or_equal) as the operators give it; -1 with the error set */
    /* greater: the source says `b > a` (or `b >= a`), which __gt__ and the text of an error follow. */
    int zen_order(VM *vm, Value a, Value b, bool or_equal, bool greater = false);

    /* builtin_base.cpp: unpack an iterable into count slots (star = index of the starred target or -1); false with the error set */
    bool zen_unpack_values(VM *vm, Value seq, Value *dst, int count, int star);
    /* `f(*xs)`: any iterable into a new list in *out; false with the error set */
    bool zen_spread_to_array(VM *vm, Value v, Value *out);

} /* namespace zen */

#endif /* ZEN_VM_H */
