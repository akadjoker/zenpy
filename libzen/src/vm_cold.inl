/*
** vm_cold.inl — the rare work of the VM: OP_COLD, callables that are not functions, properties and decorated methods of
** script classes, slices as values, and the builtin names made on first use. Included once by vm_dispatch.cpp, before
** the interpreter loops. Nothing here is on a path that works without it: the opcodes come after their own cases failed.
*/

    /* ---- slices ---- */

    /* start:stop:step on a sequence of len items, as CPython adjusts them. False with the error set. */
    static bool slice_bounds(VM *vm, int64_t len, Value vstart, Value vstop, Value vstep, int64_t *start, int64_t *stop,
                             int64_t *step)
    {
        for (Value *v : {&vstart, &vstop, &vstep})
            if (!is_nil(*v) && v->type != VAL_INT && v->type != VAL_BOOL && !vm->as_index(v))
                return false;
        *step = is_nil(vstep) ? 1 : to_integer(vstep);
        if (*step == 0)
        {
            vm->runtime_error("ValueError: slice step cannot be zero");
            return false;
        }
        if (*step < -INT64_MAX) /* its negative must fit */
            *step = -INT64_MAX;
        const int64_t low = *step < 0 ? -1 : 0, high = *step < 0 ? len - 1 : len;
        const auto adjust = [&](Value v, int64_t missing) -> int64_t {
            if (is_nil(v))
                return missing;
            int64_t i = to_integer(v);
            if (i < 0)
            {
                i += len;
                return i < 0 ? low : i;
            }
            return i >= len ? high : i;
        };
        *start = adjust(vstart, *step < 0 ? len - 1 : 0);
        *stop = adjust(vstop, *step < 0 ? -1 : len);
        return true;
    }

    static int64_t slice_length(int64_t start, int64_t stop, int64_t step)
    {
        if (step < 0)
            return stop < start ? (start - stop - 1) / -step + 1 : 0;
        return start < stop ? (stop - start - 1) / step + 1 : 0;
    }

    /* container[a:b:c] for a list, a str or a range. */
    static bool slice_value(VM *vm, Value container, Value a, Value b, Value c, Value *out)
    {
        GC *gc = &vm->get_gc();
        int64_t start, stop, step;
        if (is_array(container))
        {
            ObjArray *src = as_array(container);
            if (!slice_bounds(vm, arr_count(src), a, b, c, &start, &stop, &step))
                return false;
            const int64_t n = slice_length(start, stop, step);
            gc_pause(gc);
            ObjArray *r = new_array(gc);
            array_same_kind(r, src);
            for (int64_t k = 0; k < n; k++)
                array_push(gc, r, src->data[start + k * step]);
            *out = val_obj((Obj *)r);
            gc_resume(gc);
            return true;
        }
        if (is_string(container))
        {
            const ObjString *src = as_string(container);
            if (!slice_bounds(vm, src->length, a, b, c, &start, &stop, &step))
                return false;
            const int64_t n = slice_length(start, stop, step);
            ct::String text;
            text.resize((size_t)n);
            for (int64_t k = 0; k < n; k++)
                text[(size_t)k] = src->chars[start + k * step];
            *out = val_obj((Obj *)create_string(gc, n > 0 ? text.data() : "", (int)n));
            return true;
        }
        if (is_range(container))
        {
            const ObjRange *r = as_range(container);
            const uint64_t count = range_count(r);
            int64_t new_step;
            if (count > (uint64_t)INT64_MAX || !slice_bounds(vm, (int64_t)count, a, b, c, &start, &stop, &step))
            {
                if (!vm->had_error())
                    vm->runtime_error("OverflowError: the range is too long to slice");
                return false;
            }
            if (mul_overflow_i64(r->step, step, &new_step))
            {
                vm->runtime_error("OverflowError: the step of the slice does not fit in a 64-bit integer");
                return false;
            }
            /* wraps like the items of the range do: start and stop are positions inside it or one past an end */
            const auto at = [&](int64_t pos) { return (int64_t)((uint64_t)r->start + (uint64_t)pos * (uint64_t)r->step); };
            *out = val_obj((Obj *)new_range(gc, at(start), at(stop), new_step));
            return true;
        }
        vm->runtime_error("TypeError: '%s' object is not subscriptable", zen_type_name(container));
        return false;
    }

    ZEN_SMALL_BEGIN
    /* slice(stop) and slice(start, stop[, step]) */
    static int slice_init(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || nargs > 3)
        {
            vm->runtime_error("TypeError: slice expected 1 to 3 arguments, got %d", nargs);
            return -1;
        }
        ObjInstance *self = as_instance(args[-1]);
        self->fields[0] = nargs > 1 ? args[0] : val_nil();
        self->fields[1] = nargs > 1 ? args[1] : args[0];
        self->fields[2] = nargs > 2 ? args[2] : val_nil();
        return 0;
    }

    /* s.indices(len): (start, stop, step) for a sequence of that length */
    static int slice_indices(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_int(args[0]) || args[0].as.integer < 0)
        {
            vm->runtime_error("TypeError: indices() takes a length");
            return -1;
        }
        const ObjInstance *self = as_instance(args[-1]);
        int64_t v[3];
        if (!slice_bounds(vm, args[0].as.integer, self->fields[0], self->fields[1], self->fields[2], &v[0], &v[1], &v[2]))
            return -1;
        GC *gc = &vm->get_gc();
        ObjArray *r = new_tuple(gc, 3);
        for (const int64_t x : v)
            array_push_int(gc, r, (int32_t)x);
        for (int i = 0; i < 3; i++)
            r->data[i] = val_int(v[i]);
        args[0] = val_obj((Obj *)r);
        return 1;
    }

    static int slice_eq(VM *vm, Value *args, int n)
    {
        const ObjInstance *a = as_instance(args[-1]), *b = n > 0 && is_instance(args[0]) ? as_instance(args[0]) : nullptr;
        bool same = b && b->klass == a->klass;
        for (int i = 0; i < 3 && same; i++)
            same = values_deep_equal(a->fields[i], b->fields[i]);
        args[0] = val_bool(same);
        return vm->had_error() ? -1 : 1;
    }

    static int slice_str(VM *vm, Value *args, int)
    {
        const ObjInstance *self = as_instance(args[-1]);
        ct::String text = "slice(";
        for (int i = 0; i < 3; i++)
        {
            if (i)
                text += ", ";
            zen_append_value(vm, text, self->fields[i], true);
        }
        text += ')';
        args[0] = val_obj((Obj *)vm->make_string(text.c_str(), (int)text.size()));
        return 1;
    }

    static int ellipsis_str(VM *vm, Value *args, int)
    {
        args[0] = val_obj((Obj *)vm->make_string("Ellipsis"));
        return 1;
    }

    static int not_implemented_str(VM *vm, Value *args, int)
    {
        args[0] = val_obj((Obj *)vm->make_string("NotImplemented"));
        return 1;
    }

    static int late_iter(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1)
        {
            vm->runtime_error("TypeError: iter(call, sentinel) has to be written as a call of iter, not of another name for it");
            return -1;
        }
        Value it;
        if (!vm->iter_of(args[0], &it))
            return -1;
        args[0] = it;
        return 1;
    }

    static int late_next(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || nargs > 2)
        {
            vm->runtime_error("TypeError: next expected 1 or 2 arguments, got %d", nargs);
            return -1;
        }
        Value it = args[0], pos = val_int(-1), item;
        const ObjFiber *ending = is_fiber(it) && as_fiber(it)->state != FIBER_DONE ? as_fiber(it) : nullptr;
        if (!is_fiber(it) && !is_instance(it))
        {
            vm->runtime_error("TypeError: '%s' object is not an iterator", zen_type_name(it));
            return -1;
        }
        const int step = vm->iter_step(&it, &pos, &item);
        if (step < 0)
            return -1;
        if (step == 0)
        {
            if (nargs < 2)
            {
                vm->raise_iteration_end(it, ending ? ending->transfer_value : val_nil());
                return -1;
            }
            item = args[1];
        }
        args[0] = item;
        return 1;
    }

    /* print as a value: `log = print`, `for_each(print, xs)`, `cb or print`. A plain print(...) statement is OP_PRINT. */
    static int late_print(VM *vm, Value *args, int nargs)
    {
        ct::String sep = " ", end = "\n";
        Value file = val_nil();
        if (const ObjMap *kw = vm->kwargs())
            for (int32_t i = 0; i < kw->capacity; i++)
            {
                if (kw->nodes[i].hash == 0xFFFFFFFFu)
                    continue;
                const char *name = as_string(kw->nodes[i].key)->chars;
                const Value v = kw->nodes[i].value;
                const bool is_sep = !strcmp(name, "sep");
                if (!strcmp(name, "file"))
                    file = v;
                else if ((is_sep || !strcmp(name, "end")) && !is_nil(v))
                {
                    if (!is_string(v))
                    {
                        vm->runtime_error("TypeError: %s must be None or a string, not %s", name, zen_type_name(v));
                        return -1;
                    }
                    (is_sep ? sep : end) = as_string(v)->chars;
                }
            }
        ct::String text;
        for (int i = 0; i < nargs; i++)
        {
            if (i)
                text += sep;
            zen_append_value(vm, text, args[i], false);
            if (vm->had_error())
                return -1;
        }
        text += end;
        if (is_nil(file) && vm->prints_elsewhere())
            return vm->print_piece(text.c_str(), (int)text.size()) ? 0 : -1;
        if (is_nil(file))
        {
            zen_write(text.c_str(), text.size());
            return 0;
        }
        Value out[2] = {val_obj((Obj *)vm->make_string(text.c_str(), (int)text.size())), file};
        vm->call_fn(vm->get_global(vm->find_global("__print_to__")), out, 2);
        return vm->had_error() ? -1 : 0;
    }

    /* sys.exc_info(): (type, value, traceback) of the except clause that is running. The third is what e.__traceback__
    ** gives, the frames from the raise on, without those below the function that caught it. */
    static int late_exc_info(VM *vm, Value *args, int)
    {
        GC *gc = &vm->get_gc();
        int below;
        const Value exc = vm->handled_exception(&below);
        gc_pause(gc);
        ObjArray *info = new_tuple(gc, 3);
        Value trace = val_nil();
        if (is_instance(exc))
        {
            vm->instance_attr(exc, vm->make_string("__traceback__"), &trace);
            if (is_array(trace) && arr_count(as_array(trace)) > 3 * below)
            {
                ObjArray *near = new_array(gc);
                for (int i = 0; i < arr_count(as_array(trace)) - 3 * below; i++)
                    array_push(gc, near, as_array(trace)->data[i]);
                trace = val_obj((Obj *)near);
            }
        }
        array_push(gc, info, is_instance(exc) ? val_obj((Obj *)as_instance(exc)->klass) : val_nil());
        array_push(gc, info, exc);
        array_push(gc, info, trace);
        gc_resume(gc);
        args[0] = val_obj((Obj *)info);
        return 1;
    }

    /* gc.collect(): what could not be reached and waits in a `finally` runs it here. */
    static int late_collect(VM *vm, Value *args, int)
    {
        vm->collect_from_script();
        vm->close_dropped();
        if (vm->had_error())
            return -1;
        args[0] = val_int(0);
        return 1;
    }

    /* globals(): the names of the script (or of the module whose function asks) and what they hold now. A copy. */
    static int late_globals(VM *vm, Value *args, int nargs)
    {
        if (nargs != 0)
        {
            vm->runtime_error("TypeError: globals() takes no arguments (%d given)", nargs);
            return -1;
        }
        const ObjFiber *fiber = vm->current_fiber();
        const ObjString *source = fiber && fiber->frame_count ? fiber->frames[fiber->frame_count - 1].func->source : nullptr;
        args[0] = val_obj((Obj *)vm->script_names(source ? source->chars : "", false));
        return 1;
    }

    static int late_property(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !vm->is_callable(args[0]))
        {
            vm->runtime_error("TypeError: property() takes one function here: write @property and @name.setter in the class");
            return -1;
        }
        GC *gc = &vm->get_gc();
        gc_pause(gc);
        const Value getter = val_obj((Obj *)new_bound_method(gc, val_ptr((void *)&kFreeMethodTag[0]), args[0]));
        args[0] = val_obj((Obj *)new_bound_method(gc, val_ptr((void *)&kFreeMethodTag[3]), getter));
        gc_resume(gc);
        return 1;
    }

    /* repr() with what is not ASCII escaped */
    static int late_ascii(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1)
        {
            vm->runtime_error("TypeError: ascii() takes exactly one argument (%d given)", nargs);
            return -1;
        }
        ct::String text, out;
        zen_append_value(vm, text, args[0], true);
        if (vm->had_error())
            return -1;
        const unsigned char *s = (const unsigned char *)text.c_str(), *const end = s + text.size();
        while (s < end)
        {
            const int more = *s < 0xC0 ? 0 : *s < 0xE0 ? 1 : *s < 0xF0 ? 2 : 3;
            if (*s < 0x80 || more == 0 || end - s <= more)
            {
                out.push_back((char)*s++);
                continue;
            }
            uint32_t c = *s++ & (0x3Fu >> more);
            for (int i = 0; i < more; i++)
                c = c << 6 | (*s++ & 0x3Fu);
            char buf[16];
            snprintf(buf, sizeof buf, c < 0x100 ? "\\x%02x" : c < 0x10000 ? "\\u%04x" : "\\U%08x", (unsigned)c);
            out += buf;
        }
        args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
        return 1;
    }

    static void add_object_methods(VM *vm, ObjClass *object);

    static int late_exit(VM *vm, Value *args, int nargs)
    {
        const Value exc = vm->make_instance(vm->exception_class(VM::EXC_SYSTEM_EXIT), args, nargs);
        if (!vm->had_error())
            vm->raise_value(exc, false);
        return -1;
    }

    /* A native method put in a class by hand: interning a selector for it would move the slots a .zbc file numbers. */
    static void add_hidden_method(VM *vm, ObjClass *k, const char *name, NativeFn fn, int arity, bool operators = true)
    {
        GC *gc = &vm->get_gc();
        const int len = (int)strlen(name);
        gc_pause(gc);
        ObjString *s = intern_string(gc, name, len, hash_string(name, len));
        const Value nat = val_obj((Obj *)new_native(gc, fn, arity, s));
        map_set(gc, k->methods, val_obj((Obj *)s), nat);
        const int slot = operator_slot_for_name(name, len);
        if (slot >= 0 && operators)
            k->operator_slots[slot] = nat;
        gc_resume(gc);
    }

    ObjClass *VM::slice_class()
    {
        if (!slice_class_)
        {
            slice_class_ = def_class("slice").field("start").field("stop").field("step").method("__init__", slice_init, -1).end(false);
            add_hidden_method(this, slice_class_, "indices", slice_indices, 1);
            add_hidden_method(this, slice_class_, "__str__", slice_str, 0);
            add_hidden_method(this, slice_class_, "__repr__", slice_str, 0);
            add_hidden_method(this, slice_class_, "__eq__", slice_eq, -1);
        }
        return slice_class_;
    }

    /* Builtin names that are not globals until a script reads them: a native takes a global slot, and the slots a .zbc
    ** file holds are numbered. Undefined for any other name. */
    Value VM::late_builtin(const char *name)
    {
        const auto singleton = [&](Value *held, const char *type, NativeFn text) {
            if (is_nil(*held))
            {
                ObjClass *k = def_class(type).constructable(false).end(false);
                add_hidden_method(this, k, "__str__", text, 0);
                *held = val_obj((Obj *)new_instance(&gc_, k));
            }
            return *held;
        };
        if (!strcmp(name, "slice"))
            return val_obj((Obj *)slice_class());
        if (!strcmp(name, "object"))
        {
            if (!object_class_)
            {
                object_class_ = def_class("object").end(false);
                /* not in the operator slots: object() == x and hash(object()) stay the VM's own */
                add_object_methods(this, object_class_);
            }
            return val_obj((Obj *)object_class_);
        }
        if (!strcmp(name, "Ellipsis"))
            return singleton(&ellipsis_, "ellipsis", ellipsis_str);
        if (!strcmp(name, "NotImplemented"))
            return singleton(&not_implemented_, "NotImplementedType", not_implemented_str);
        static const struct { const char *name; NativeFn fn; } kNatives[kLateNatives] = {
            {"iter", late_iter}, {"next", late_next}, {"print", late_print}, {"property", late_property},
            {"exit", late_exit}, {"quit", late_exit}, {"ascii", late_ascii}, {"globals", late_globals},
            {"sys.exc_info", late_exc_info}, {"__collect__", late_collect}};
        for (int i = 0; i < kLateNatives; i++)
        {
            if (strcmp(name, kNatives[i].name) != 0)
                continue;
            Value &held = late_natives_[i];
            if (is_nil(held))
            {
                const int len = (int)strlen(name);
                held = val_obj((Obj *)new_native(&gc_, kNatives[i].fn, -1,
                                                 intern_string(&gc_, name, len, hash_string(name, len))));
            }
            return held;
        }
        if (ObjClass *exception = late_exception(name))
            return val_obj((Obj *)exception);
        return val_undefined_global();
    }

    /* `import a.b.c` binds a, with b and c reachable in it. Before the module runs, a and a.b do (a folder without
    ** __init__.py has nothing to run); after it, each one gets the next as an attribute. */
    bool VM::import_packages(Value *module, ObjString *path, bool link)
    {
        char name[256];
        const int length = path->length < 255 ? path->length : 255;
        memcpy(name, path->chars, (size_t)length);
        name[length] = '\0';
        if (!link)
        {
            for (int i = 0; i < length; i++)
            {
                if (name[i] != '.')
                    continue;
                name[i] = '\0';
                int slot = find_module(name);
                if (slot < 0 && !find_lib(name))
                {
                    ObjMap *package = import_script_module(name);
                    if (package)
                    {
                        slot = keep_module(name, val_obj((Obj *)package));
                        remember_script_module(slot);
                    }
                    else if (import_error_reported_)
                    {
                        import_error_reported_ = false;
                        runtime_error("ImportError: cannot import module '%s' (its own error is shown above)", name);
                        return false;
                    }
                    else if (had_error_ || !is_nil(pending_exception_))
                        return false;
                }
                name[i] = '.';
            }
            return true;
        }
        gc_pause(&gc_);
        for (int i = length - 1; i > 0; i--)
        {
            if (name[i] != '.')
                continue;
            name[i] = '\0';
            int slot = find_module(name);
            if (slot < 0)
            {
                ObjMap *folder = new_map(&gc_);
                folder->is_module = true;
                slot = keep_module(name, val_obj((Obj *)folder));
                remember_script_module(slot);
            }
            if (slot < 0)
                break;
            map_set(&gc_, as_map(globals_[slot]), val_obj((Obj *)make_string(name + i + 1)), *module);
            *module = globals_[slot];
        }
        gc_resume(&gc_);
        return !had_error_;
    }

    /* Is the attribute read at ip one of `from m import a, b`? The names follow the import of m, with nothing between them
    ** but what stores them. Read back from the code: only an error asks. */
    bool VM::reads_from_import() const
    {
        const CallFrame &frame = current_fiber_->frames[current_fiber_->frame_count - 1];
        if (!frame.func || ZEN_OP(*frame.ip) != OP_GETFIELD)
            return false;
        const int module = ZEN_B(*frame.ip);
        for (const uint32_t *ip = frame.ip - 1; ip >= frame.func->code; ip--)
            switch (ZEN_OP(*ip))
            {
            case OP_IMPORT:
                return (int)ZEN_A(*ip) == module;
            case OP_GETFIELD:
                if ((int)ZEN_B(*ip) != module)
                    return false;
                break;
            case OP_COLD:
                if (ZEN_C(*ip) != COLD_IMPORT_FROM)
                    return false;
                break;
            case OP_SETGLOBAL: case OP_SETUPVAL: case OP_MOVE: case OP_LOADK: case OP_LOADNAME:
                break;
            default:
                return false;
            }
        return false;
    }

    /* `from pk import x` before pk itself is read: x may be a module in the folder pk, that no one has imported yet.
    ** Nothing found is not an error here: the import that follows says what is missing. */
    bool VM::import_from(Value *module, ObjString *path)
    {
        if (!import_packages(module, path, false))
            return false;
        char package[256];
        const char *const dot = strrchr(path->chars, '.');
        const int length = dot ? (int)(dot - path->chars) : 0;
        if (length <= 0 || length >= (int)sizeof(package))
            return true;
        memcpy(package, path->chars, (size_t)length);
        package[length] = '\0';
        const int outer = find_module(package);
        bool there = false;
        if (outer >= 0)
            map_get(as_map(globals_[outer]), val_obj((Obj *)make_string(dot + 1)), &there);
        if (there || find_lib(package))
            return true;
        int slot = find_module(path->chars);
        if (slot < 0)
        {
            ObjMap *own = import_script_module(path->chars);
            if (!own)
            {
                if (!import_error_reported_)
                    return !had_error_ && is_nil(pending_exception_);
                import_error_reported_ = false;
                runtime_error("ImportError: cannot import module '%s' (its own error is shown above)", path->chars);
                return false;
            }
            slot = keep_module(path->chars, val_obj((Obj *)own));
            remember_script_module(slot);
        }
        *module = globals_[slot];
        return import_packages(module, path, true);
    }

    /* *dest = the module `mod_name`, kept for the next import (find_module). *dest is a register: what is being made is
    ** safe from the collector there. */
    bool VM::import_module(Value *dest, ObjString *mod_name)
    {
        /* Already imported, or defined by the host */
        int gidx = find_module(mod_name->chars);
        if (gidx >= 0)
        {
            *dest = globals_[gidx];
            return true;
        }

        /* Find lib in registry */
        const NativeLib *lib = find_lib(mod_name->chars);
        if (!lib)
        {
            /* Try loading as a .py script module */
            ObjMap *script_mod = import_script_module(mod_name->chars);
            if (script_mod)
            {
                *dest = val_obj((Obj *)script_mod);
                remember_script_module(keep_module(mod_name->chars, *dest));
                return true;
            }
            /* No script of that name: a plugin, <name>.so in the working folder or a search path
            ** (what `using` and `from <name> import *` already load). */
            if (is_nil(pending_exception_) && !import_error_reported_)
                lib = try_load_plugin(mod_name->chars);
        }
        if (!lib)
        {
            if (!is_nil(pending_exception_))
                return false;
            const int host = import_error_reported_ ? -1 : find_global(mod_name->chars);
            if (host >= 0 && is_map(globals_[host])) /* the host defined it after the first script */
            {
                *dest = globals_[host];
                return true;
            }
            if (import_error_reported_)
            {
                import_error_reported_ = false;
                runtime_error("ImportError: cannot import module '%s' (its own error is shown above)", mod_name->chars);
                return false;
            }
            runtime_error("ModuleNotFoundError: No module named '%s'%s", mod_name->chars,
                     find_script_lib(mod_name->chars) ? " (left out of this build)" : missing_module_hint(mod_name->chars));
            return false;
        }

        /* Build ObjMap: name_string → Value(native) */
        ObjMap *mod = new_map(&gc_);
        mod->is_module = true;
        /* Temporarily root it so GC doesn't collect it during construction */
        *dest = val_obj((Obj *)mod);

        /* Run init_fn first (may populate constants array) */
        if (lib->init_fn)
        {
            gc_pause(&gc_);
            import_module_ = as_map(*dest);
            lib->init_fn(this);
            import_module_ = nullptr;
            gc_resume(&gc_);
        }

        gc_pause(&gc_);
        for (int fi = 0; fi < lib->num_functions; fi++)
        {
            const char *fname = lib->functions[fi].name;
            int flen = (int)strlen(fname);
            ObjString *key = intern_string(&gc_, fname, flen, hash_string(fname, flen));
            ObjNative *nat = new_native(&gc_, lib->functions[fi].fn,
                                        lib->functions[fi].arity, key,
                                        lib->functions[fi].flags);
            map_set(&gc_, as_map(*dest), val_obj((Obj *)key), val_obj((Obj *)nat));
        }
        for (int ci = 0; ci < lib->num_constants; ci++)
        {
            const char *cname = lib->constants[ci].name;
            int clen = (int)strlen(cname);
            ObjString *key = intern_string(&gc_, cname, clen, hash_string(cname, clen));
            map_set(&gc_, as_map(*dest), val_obj((Obj *)key), lib->constants[ci].value);
        }
        gc_resume(&gc_);

        keep_module(mod_name->chars, *dest);
        return true;
    }

    /* The global names of a file and their values. An imported module's are called "<file>:<name>". module: as a
    ** module object, that reads and writes the names themselves. */
    ObjMap *VM::script_names(const char *file, bool module)
    {
        const size_t len = strlen(file) < 240 ? strlen(file) : 240;
        bool imported = false;
        for (int gi = first_script_global_ > 0 ? first_script_global_ : 0; gi < num_globals_ && !imported && len; gi++)
            imported = !strncmp(global_names_[gi]->chars, file, len) && global_names_[gi]->chars[len] == ':';
        gc_pause(&gc_);
        ObjMap *names = new_map(&gc_);
        names->is_module = module;
        if (module)
        {
            names->slots = new_map(&gc_);
            gc_write_barrier(&gc_, (Obj *)names, (Obj *)names->slots);
            map_set(&gc_, names->slots, val_int(-1), val_obj((Obj *)make_string("__main__")));
        }
        for (int gi = 0; gi < num_globals_; gi++)
        {
            const char *name = global_names_[gi]->chars;
            const Value v = globals_[gi];
            const bool own_name = !imported && !strcmp(name, "__name__"); /* it is the main script's */
            if (is_undefined_global(v) || name[0] == '\x01' ||
                (gi < first_script_global_ && !own_name && !is_closure(v) && !is_instance(v)))
                continue;
            if (imported)
            {
                if (strncmp(name, file, len) || name[len] != ':')
                    continue;
                name += len + 1;
            }
            else if (strpbrk(name, ":."))
                continue;
            const Value key = val_obj((Obj *)make_string(name));
            map_set(&gc_, names, key, v);
            if (module)
                map_set(&gc_, names->slots, key, val_int(gi));
        }
        gc_resume(&gc_);
        return names;
    }

    /* What a module of the library has beside its table, made when a script asks: sys.exc_info, sys.modules. */
    bool VM::module_extra(ObjMap *module, const char *name, Value *out)
    {
        bool sys;
        map_get(module, val_obj((Obj *)make_string("setrecursionlimit")), &sys);
        if (!sys || module->slots)
            return false;
        if (!strcmp(name, "exc_info"))
            *out = late_builtin("sys.exc_info");
        else if (!strcmp(name, "modules")) /* a new dict each time: what is put in it changes nothing */
        {
            gc_pause(&gc_);
            ObjMap *all = new_map(&gc_);
            *out = val_obj((Obj *)all);
            for (int gi = 0; gi < num_globals_; gi++)
            {
                const char *kept = global_names_[gi]->chars;
                if (!strncmp(kept, "\x01@", 2) && is_map(globals_[gi]) && (find_lib(kept + 2) || as_map(globals_[gi])->slots))
                    map_set(&gc_, all, val_obj((Obj *)make_string(kept + 2)), globals_[gi]);
            }
            map_set(&gc_, all, val_obj((Obj *)make_string("__main__")), val_obj((Obj *)script_names("", true)));
            gc_resume(&gc_);
        }
        else
            return false;
        return true;
    }

    /* `sys.stdout = out`, or another name of a module of the library: the module's own functions do not look at it, but
    ** print() writes to the new sys.stdout, until it is the first one again. False: not such a module. */
    bool VM::set_library_attr(Value receiver, ObjString *name, Value val)
    {
        if (!is_map(receiver) || !as_map(receiver)->is_module || as_map(receiver)->slots)
            return false;
        ObjMap *module = as_map(receiver);
        if (is_string(val))
            val.as.obj->flags |= OBJ_FLAG_SHARED;
        gc_pause(&gc_);
        map_set(&gc_, module, val_obj((Obj *)intern_string(&gc_, name->chars, name->length)), val);
        gc_resume(&gc_);
        bool sys;
        map_get(module, val_obj((Obj *)make_string("setrecursionlimit")), &sys);
        if (sys && !strcmp(name->chars, "stdout"))
            print_to_ = is_instance(val) && !strcmp(as_instance(val)->klass->name->chars, "StdoutStream") ? val_nil() : val;
        return true;
    }

    /* print() while sys.stdout is an object of the script. */
    bool VM::print_piece(const char *text, int len)
    {
        Value write;
        const Value out = print_to_;
        gc_pause(&gc_);
        const int found = instance_attr(out, make_string("write"), &write);
        Value piece = val_obj((Obj *)make_string(text, len));
        gc_resume(&gc_);
        if (found == 0)
            runtime_error("AttributeError: '%s' object has no attribute 'write'", zen_type_name(out));
        if (found > 0)
            call_fn(write, &piece, 1);
        return !had_error_;
    }

    /* OP_PRINT then: kind as its C, newline as its B. */
    bool VM::print_elsewhere(Value v, int kind, bool newline)
    {
        if (kind != 1)
        {
            ct::String text;
            zen_append_value(this, text, v, false);
            if (had_error_ || !print_piece(text.c_str(), (int)text.size()))
                return false;
        }
        return kind == 2 || print_piece(newline ? "\n" : " ", 1);
    }

    bool VM::is_late_builtin(Value v) const
    {
        for (const Value &held : late_natives_)
            if (is_obj(v) && is_obj(held) && v.as.obj == held.as.obj)
                return true;
        return false;
    }

    void VM::mark_late_builtins()
    {
        if (slice_class_)
            gc_mark_obj(&gc_, (Obj *)slice_class_);
        if (object_class_)
            gc_mark_obj(&gc_, (Obj *)object_class_);
        gc_mark_value(&gc_, ellipsis_);
        gc_mark_value(&gc_, not_implemented_);
        gc_mark_value(&gc_, print_to_);
        for (const Value &v : late_natives_)
            gc_mark_value(&gc_, v);
        for (ObjClass *k : late_exceptions_)
            if (k)
                gc_mark_obj(&gc_, (Obj *)k);
    }

    ZEN_SMALL_END

    static Value make_slice(VM *vm, Value a, Value b, Value c)
    {
        ObjInstance *s = new_instance(&vm->get_gc(), vm->slice_class());
        s->fields[0] = a;
        s->fields[1] = b;
        s->fields[2] = c;
        return val_obj((Obj *)s);
    }

    /* A value that must be an int and is not: what its __index__() gives. False: the error is set. */
    bool VM::as_index(Value *v)
    {
        Value fn;
        const Value given = *v;
        if (!find_instance_method(given, "__index__", &fn))
        {
            runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(given));
            return false;
        }
        *v = call_method(given, fn, nullptr, 0);
        if (had_error_)
            return false;
        if (is_int(*v) || is_bool(*v))
            return true;
        runtime_error("TypeError: __index__ returned non-int (type %s)", zen_type_name(*v));
        return false;
    }

    /* The three of range() in a `for`, where they stay ints. */
    bool VM::range_arguments(Value *v)
    {
        for (int k = 0; k < 3; k++)
        {
            Value n = v[k];
            if (n.type != VAL_INT && n.type != VAL_BOOL && !as_index(&n))
                return false;
            v[k] = val_int(to_integer(n));
        }
        return true;
    }

    /* `container[key]` where key is no index: a slice object, as a __getitem__ that hands its argument on gives. 0: the
    ** key is something else; -1: the error is set. */
    int VM::get_by_slice(Value container, Value key, Value *out)
    {
        if (!slice_class_ || !is_instance(key) || as_instance(key)->klass != slice_class_)
            return 0;
        const ObjInstance *s = as_instance(key);
        return slice_value(this, container, s->fields[0], s->fields[1], s->fields[2], out) ? 1 : -1;
    }

    /* An instance as an index of a list, str, range or buffer: 1 when its __index__() gave one, put in *key counted from
    ** the start (past the end when it is out of range); 0 without __index__; -1 with the error set. */
    int VM::index_of(Value container, Value *key)
    {
        int64_t n;
        if (is_array(container))
            n = arr_count(as_array(container));
        else if (is_string(container))
            n = as_string(container)->length;
        else if (is_buffer(container))
            n = as_buffer(container)->count;
        else if (is_range(container))
            n = (int64_t)range_count(as_range(container));
        else
            return 0;
        Value fn;
        if (!find_instance_method(*key, "__index__", &fn))
            return 0;
        const Value at = call_method(*key, fn, nullptr, 0);
        if (had_error_)
            return -1;
        if (!is_int(at))
        {
            runtime_error("TypeError: __index__ returned non-int (type %s)", zen_type_name(at));
            return -1;
        }
        int64_t i = at.as.integer < 0 ? at.as.integer + n : at.as.integer;
        if (i < 0 || i > INT32_MAX)
            i = INT32_MAX;
        *key = val_int(i);
        return 1;
    }

    /* container[key] for a key that is no int: True and False are 1 and 0, a slice object, a type between the brackets of
    ** a type. False: the error is set. */
    bool VM::index_other(Value container, Value key, Value *out)
    {
        if (is_type_value(container) && is_type_argument(key))
        {
            *out = container; /* list[int], Stack[str]: only annotations tell it from the type */
            return true;
        }
        const int own = is_instance(key) ? index_of(container, &key) : 0;
        if (own < 0)
            return false;
        if (key.type == VAL_BOOL || own)
        {
            const int32_t at = own ? (int32_t)key.as.integer : key.as.boolean;
            if (is_array(container) && at < arr_count(as_array(container)))
            {
                *out = as_array(container)->data[at];
                return true;
            }
            if (is_string(container) && at < as_string(container)->length)
            {
                *out = val_obj((Obj *)char_string(&gc_, (uint8_t)as_string(container)->chars[at]));
                return true;
            }
            int64_t item;
            if (is_range(container) && range_item(as_range(container), (uint64_t)at, &item))
            {
                *out = val_int(item);
                return true;
            }
            if (is_buffer(container) && at < as_buffer(container)->count)
            {
                ObjBuffer *buf = as_buffer(container);
                const double v = buffer_get(buf, at);
                *out = buf->btype >= BUF_FLOAT32 ? val_float(v) : val_int((int64_t)v);
                return true;
            }
            if (is_array(container) || is_string(container) || is_range(container) || is_buffer(container))
            {
                runtime_error("IndexError: %s index out of range", is_string(container) ? "string" : zen_type_name(container));
                return false;
            }
        }
        const int sliced = get_by_slice(container, key, out);
        if (sliced != 0)
            return sliced > 0;
        if (ObjMap *members = enum_members(container)) /* Color["RED"] */
        {
            bool found = false;
            if (is_string(key))
                *out = map_get(members, key, &found);
            if (!found)
                raise_key_error(key);
            return found;
        }
        if (is_class(container)) /* Stack[int]() of a Generic, Callable[[int], str]: types say nothing at run time */
        {
            Value hook;
            *out = container;
            if (find_method_in_chain(as_class(container), intern_string(&gc_, "__class_getitem__", 17), &hook))
            {
                Value arg = key;
                *out = call_fn_bound(is_free_method(hook) ? as_bound_method(hook)->method : hook, true, container, &arg, 1);
            }
            return !had_error_;
        }
        if (is_array(container))
            runtime_error("list indices must be integers or slices, not %s", zen_type_name(key));
        else if (is_string(container))
            runtime_error("string indices must be integers, not '%s'", zen_type_name(key));
        else if (is_range(container))
            runtime_error("TypeError: range indices must be integers or slices, not %s", zen_type_name(key));
        else if (is_buffer(container))
            runtime_error("buffer index must be integer");
        else
            runtime_error("'%s' object is not subscriptable", zen_type_name(container));
        return false;
    }

    static bool store_slice(VM *vm, Value container, const Value *bounds, const Value *values);

    /* container[key] = val for the same keys, a list or a buffer. */
    bool VM::set_index_other(Value container, Value key, Value val)
    {
        if (is_array(container) && slice_class_ && is_instance(key) && as_instance(key)->klass == slice_class_)
            return store_slice(this, container, as_instance(key)->fields, &val);
        const int own = is_instance(key) ? index_of(container, &key) : 0;
        if (own < 0)
            return false;
        if (key.type != VAL_BOOL && !own)
        {
            if (is_array(container))
                runtime_error("list indices must be integers or slices, not %s", zen_type_name(key));
            else
                runtime_error("buffer index must be integer");
            return false;
        }
        const int32_t at = own ? (int32_t)key.as.integer : key.as.boolean;
        if (at >= (is_array(container) ? arr_count(as_array(container)) : as_buffer(container)->count))
        {
            runtime_error("IndexError: %s index out of range", is_array(container) ? "list assignment" : "buffer");
            return false;
        }
        if (is_array(container))
            as_array(container)->data[at] = val;
        else if (is_int(val) || is_float(val))
            buffer_set(as_buffer(container), at, is_int(val) ? (double)val.as.integer : val.as.number);
        else
        {
            runtime_error("buffer only accepts numbers");
            return false;
        }
        return true;
    }

    /* del container[key] for the same keys of a list, or through __delitem__. */
    bool VM::del_index_other(Value container, Value key)
    {
        if (is_array(container))
        {
            if (slice_class_ && is_instance(key) && as_instance(key)->klass == slice_class_)
                return store_slice(this, container, as_instance(key)->fields, nullptr);
            if (key.type == VAL_BOOL && (int32_t)key.as.boolean < arr_count(as_array(container)))
            {
                array_remove(as_array(container), (int32_t)key.as.boolean);
                return true;
            }
            if (key.type == VAL_BOOL)
                runtime_error("IndexError: list assignment index out of range");
            else
                runtime_error("list indices must be integers or slices, not %s", zen_type_name(key));
            return false;
        }
        Value fn;
        if (!find_instance_method(container, "__delitem__", &fn))
        {
            runtime_error("TypeError: '%s' object doesn't support item deletion", zen_type_name(container));
            return false;
        }
        call_method(container, fn, &key, 1);
        return !had_error_;
    }

    /* n.__str__(), xs.__len__() on a value of a builtin type is str(n), len(xs). False: no such name here. */
    bool VM::builtin_dunder(Value *slot, const char *name, int nargs)
    {
        const Value v = slot[0];
        const int len = (int)strlen(name) - 4;
        if (len < 3 || len > 6 || memcmp(name, "__", 2) || strcmp(name + 2 + len, "__") ||
            is_native(v) || is_class(v) || is_closure(v) || is_instance(v))
            return false;
        const ct::String plain(name + 2, (size_t)len);
        if (!strstr(" str repr len hash bool int float abs round divmod format iter ", (" " + plain + " ").c_str()))
            return false;
        const int at = find_global(plain.c_str());
        Value fn = at >= 0 ? get_global(at) : late_builtin(plain.c_str());
        if (is_undefined_global(fn))
            fn = late_builtin(plain.c_str());
        slot[0] = call_fn(fn, slot, nargs + 1);
        return true;
    }

    /* slot[0].name(slot[1..]) for a method outside the tables of the opcode (or a form they do not take): the result
    ** goes to slot[0]. False: the error is set. */
    bool VM::other_method(Value *slot, const char *name, int nargs)
    {
        const Value receiver = slot[0];
        Value out;
        if (is_map(receiver) && as_map(receiver)->is_module)
        {
            if (!module_missing_attr(as_map(receiver), make_string(name), &out))
                return false;
            slot[0] = call_fn(out, slot + 1, nargs);
            return !had_error_;
        }
        const int done = is_fiber(receiver) ? generator_method(as_fiber(receiver), name, slot + 1, nargs, &out)
                                            : zen_extra_method(this, receiver, name, slot + 1, nargs, &out);
        if (done == 0 && builtin_dunder(slot, name, nargs))
            return !had_error_;
        if (done == 0 && !is_closure(receiver)) /* a function may hold it: relay_function_call */
            runtime_error("AttributeError: '%s' object has no attribute '%s'", zen_type_name(receiver), name);
        if (done <= 0)
            return false;
        slot[0] = out;
        return true;
    }

    /* OP_GETSLICE on what is neither a list nor a str: a range, or an instance through __getitem__(slice(a, b, c)). */
    bool VM::get_slice(Value container, const Value *bounds, Value *out)
    {
        Value fn;
        if (find_instance_method(container, "__getitem__", &fn))
        {
            Value key = make_slice(this, bounds[0], bounds[1], bounds[2]);
            *out = call_method(container, fn, &key, 1);
            return !had_error_;
        }
        return slice_value(this, container, bounds[0], bounds[1], bounds[2], out);
    }

    /* xs[a:b:c] = values, or del with values null. The registers hold every value while script code runs. */
    static bool store_slice(VM *vm, Value container, const Value *bounds, const Value *values)
    {
        GC *gc = &vm->get_gc();
        if (is_instance(container))
        {
            Value fn;
            const char *hook = values ? "__setitem__" : "__delitem__";
            if (!vm->find_instance_method(container, hook, &fn))
            {
                vm->runtime_error("TypeError: '%s' object does not support item %s", zen_type_name(container),
                                  values ? "assignment" : "deletion");
                return false;
            }
            Value args[2] = {make_slice(vm, bounds[0], bounds[1], bounds[2]), values ? *values : val_nil()};
            vm->call_method(container, fn, args, values ? 2 : 1);
            return !vm->had_error();
        }
        if (!is_array(container))
        {
            vm->runtime_error("TypeError: '%s' object does not support slice %s", zen_type_name(container),
                              values ? "assignment" : "deletion");
            return false;
        }
        ct::Vector<Value> items;
        if (values)
        {
            Value list = *values;
            if (!is_array(list) && !(is_string(list) || is_map(list) || is_set(list) || is_range(list) || is_fiber(list) ||
                                     is_instance(list)))
            {
                vm->runtime_error("TypeError: can only assign an iterable");
                return false;
            }
            if (!is_array(list) && !zen_spread_to_array(vm, list, &list))
                return false;
            const ObjArray *from = as_array(list);
            for (int32_t i = 0; i < arr_count(from); i++)
                items.push_back(from->data[i]);
        }
        /* measured after the values ran: a generator may have changed the list */
        ObjArray *xs = as_array(container);
        const int64_t len = arr_count(xs);
        int64_t start, stop, step;
        if (!slice_bounds(vm, len, bounds[0], bounds[1], bounds[2], &start, &stop, &step))
            return false;
        if (values && step != 1)
        {
            const int64_t n = slice_length(start, stop, step);
            if ((int64_t)items.size() != n)
            {
                vm->runtime_error("ValueError: attempt to assign sequence of size %lld to extended slice of size %lld",
                                  (long long)items.size(), (long long)n);
                return false;
            }
            for (int64_t k = 0; k < n; k++)
                xs->data[start + k * step] = items[(size_t)k];
            return true;
        }
        if (step == 1)
        {
            if (stop < start)
                stop = start;
            const int64_t removed = stop - start, added = (int64_t)items.size(), tail = len - stop;
            if (len - removed + added > 0x7FFFFFFF)
            {
                vm->runtime_error("MemoryError: list too large");
                return false;
            }
            gc_pause(gc); /* the items may be only in C++ until they are in the list */
            if (added > removed)
                array_reserve(gc, xs, (int32_t)(len - removed + added));
            if (tail > 0 && added != removed)
                memmove(xs->data + start + added, xs->data + stop, sizeof(Value) * (size_t)tail);
            for (int64_t k = 0; k < added; k++)
                xs->data[start + k] = items[(size_t)k];
            xs->end = xs->data + (len - removed + added);
            gc_resume(gc);
            return true;
        }
        /* del xs[a:b:c]: what stays moves down over what goes */
        const int64_t n = slice_length(start, stop, step);
        if (n == 0)
            return true;
        const int64_t first = step > 0 ? start : start + (n - 1) * step, stride = step > 0 ? step : -step;
        int64_t next = first, gone = 0, to = first;
        for (int64_t i = first; i < len; i++)
        {
            if (gone < n && i == next)
            {
                gone++;
                next += gone < n ? stride : 0;
                continue;
            }
            xs->data[to++] = xs->data[i];
        }
        xs->end = xs->data + to;
        return true;
    }

    /* ---- arithmetic past 64 bits, and its errors ---- */

    /* 128 bits, two's complement: only what the end of `(a * b + c) % m` needs. */
    struct Wide
    {
        uint64_t hi, lo;
    };

    static Wide wide_of(int64_t v) { return {v < 0 ? ~0ull : 0ull, (uint64_t)v}; }
    static bool wide_negative(Wide v) { return (v.hi >> 63) != 0; }
    static bool wide_fits(Wide v) { return v.hi == ((v.lo >> 63) ? ~0ull : 0ull); }
    static Wide wide_neg(Wide v) { return {~v.hi + (v.lo == 0), ~v.lo + 1}; }
    static Wide wide_add(Wide a, Wide b)
    {
        const uint64_t lo = a.lo + b.lo;
        return {a.hi + b.hi + (lo < a.lo), lo};
    }

    static Wide wide_mul64(uint64_t a, uint64_t b)
    {
        const uint64_t a0 = (uint32_t)a, a1 = a >> 32, b0 = (uint32_t)b, b1 = b >> 32;
        const uint64_t low = a0 * b0, m1 = a1 * b0 + (low >> 32), m2 = a0 * b1 + (uint32_t)m1;
        return {a1 * b1 + (m1 >> 32) + (m2 >> 32), (m2 << 32) | (uint32_t)low};
    }

    static uint64_t magnitude(int64_t v) { return v < 0 ? 0 - (uint64_t)v : (uint64_t)v; }

    /* a * k; false past 127 bits */
    static bool wide_mul(Wide a, int64_t k, Wide *out)
    {
        const bool negative = wide_negative(a) != (k < 0);
        if (wide_negative(a))
            a = wide_neg(a);
        Wide r = wide_mul64(a.lo, magnitude(k));
        const Wide top = wide_mul64(a.hi, magnitude(k));
        r.hi += top.lo;
        if (top.hi != 0 || r.hi < top.lo || (r.hi >> 63))
            return false;
        *out = negative ? wide_neg(r) : r;
        return true;
    }

    /* a // m and a % m as Python rounds them; m is not 0 */
    static void wide_divmod(Wide a, int64_t m, Wide *quotient, int64_t *rest)
    {
        const bool negative = wide_negative(a) != (m < 0);
        if (wide_negative(a))
            a = wide_neg(a);
        const uint64_t d = magnitude(m);
        uint64_t r = a.hi % d;
        Wide q = {a.hi / d, 0};
        for (int bit = 63; bit >= 0; bit--)
        {
            const bool carry = (r >> 63) != 0;
            r = (r << 1) | ((a.lo >> bit) & 1);
            if (carry || r >= d)
            {
                r -= d;
                q.lo |= 1ull << bit;
            }
        }
        if (negative)
        {
            if (r != 0) /* rounds down */
            {
                q = wide_add(q, {0, 1});
                r = d - r;
            }
            q = wide_neg(q);
        }
        *quotient = q;
        *rest = m < 0 ? (int64_t)(0 - r) : (int64_t)r;
    }

    static Wide wide_shr(Wide a, int64_t n)
    {
        const uint64_t sign = wide_negative(a) ? ~0ull : 0ull;
        if (n >= 128)
            return {sign, sign};
        if (n >= 64)
            return {sign, n == 64 ? a.hi : (a.hi >> (n - 64)) | (sign << (128 - n))};
        return n == 0 ? a : Wide{(a.hi >> n) | (sign << (64 - n)), (a.lo >> n) | (a.hi << (64 - n))};
    }

    /* How an arithmetic instruction is written, for its errors. */
    static const char *arithmetic_sign(int op, bool *in_place)
    {
        switch (op)
        {
        case OP_ADD_AUG: case OP_ADDI_AUG: *in_place = true; return "+";
        case OP_SUB_AUG: case OP_SUBI_AUG: *in_place = true; return "-";
        case OP_MUL_AUG: *in_place = true; return "*";
        case OP_DIV_AUG: *in_place = true; return "/";
        case OP_IDIV_AUG: *in_place = true; return "//";
        case OP_MOD_AUG: *in_place = true; return "%";
        case OP_POW_AUG: *in_place = true; return "**";
        case OP_MUL: case OP_MUL_OBJ: case OP_MULI: case OP_MULK: return "*";
        case OP_SUB: case OP_SUB_OBJ: case OP_SUBI: case OP_SUBK: case OP_RSUBK: case OP_NEG: case OP_NEG_OBJ: return "-";
        case OP_DIV: case OP_DIV_OBJ: return "/";
        case OP_IDIV: return "//";
        case OP_MOD: case OP_MOD_OBJ: return "%";
        case OP_POW: return "** or pow()";
        default: return "+";
        }
    }

    bool VM::operand_error()
    {
        const CallFrame *frame = &current_fiber_->frames[current_fiber_->frame_count - 1];
        const uint32_t w = *frame->ip;
        const int op = ZEN_OP(w);
        const bool small = op == OP_ADDI || op == OP_ADDI_AUG || op == OP_SUBI || op == OP_SUBI_AUG;
        const Value a = frame->base[ZEN_B(w)], b = small ? val_int((int8_t)ZEN_C(w)) : frame->base[ZEN_C(w)];
        bool in_place = false;
        const char *const sign = arithmetic_sign(op, &in_place);
        if (op == OP_MUL_AUG && is_array(a) && !is_tuple(a) && (is_int(b) || is_bool(b))) /* xs *= n: every name of the list sees it */
        {
            ObjArray *const list = as_array(a);
            const int64_t n = is_bool(b) ? b.as.boolean : b.as.integer;
            const int32_t count = arr_count(list);
            int64_t total = 0;
            if (n <= 0)
                list->end = list->data;
            else if (mul_overflow_i64((int64_t)count, n, &total) || total > 0x7FFFFFFF)
                runtime_error("MemoryError: list repetition too large");
            else if (count > 0 && check_alloc((size_t)total * sizeof(Value)))
            {
                array_reserve(&gc_, list, (int32_t)total); /* it is read while it grows */
                for (int64_t k = 1; k < n; k++)
                    array_push_n(&gc_, list, list->data, count);
            }
            if (had_error_)
                return false;
            frame->base[ZEN_A(w)] = a;
            return true;
        }
        if (op == OP_ADD_AUG && is_array(a) && !is_tuple(a))
        {
            Value items = b;
            if (is_fiber(b) || is_range(b) || is_set(b) || is_map(b) || (is_instance(b) && instance_iterable(b)))
            {
                if (!zen_spread_to_array(this, b, &items))
                    return false;
                list_extend(&gc_, as_array(a), items);
                frame->base[ZEN_A(w)] = a;
                return true;
            }
            runtime_error("TypeError: '%s' object is not iterable", zen_type_name(b));
            return false;
        }
        if (is_numeric_like(b) && (is_numeric_like(a) || (is_vec(a) && *sign == '/' && !sign[1])))
        {
            const bool real = is_float(a) || is_float(b);
            if (sign[0] == '*')
                runtime_error(to_number(a) == 0.0 ? "ZeroDivisionError: 0.0 cannot be raised to a negative power"
                                                  : "OverflowError: (34, 'Numerical result out of range')");
            else if (to_number(b) != 0.0)
                runtime_error("OverflowError: integer division result too large for a 64-bit integer");
            else if (sign[0] == '%')
                runtime_error(real ? "float modulo by zero" : "integer modulo by zero");
            else if (sign[1])
                runtime_error(real ? "float floor division by zero" : "integer division or modulo by zero");
            else
                runtime_error(real ? "float division by zero" : "division by zero");
        }
        else if (sign[0] == '+' && (is_string(a) || is_array(a)))
        {
            const char *const type = zen_type_name(a);
            runtime_error("TypeError: can only concatenate %s (not \"%s\") to %s", type, zen_type_name(b), type);
        }
        else
            runtime_error("TypeError: unsupported operand type(s) for %s%s: '%s' and '%s'", sign, in_place ? "=" : "",
                          zen_type_name(a), zen_type_name(b));
        return false;
    }

    /* The instruction at frame->ip has two ints and a result that does not fit in one. In CPython it is a longer int, and
    ** most programs cut it at once: `(a * b + c) % m`, `(h + x) & mask`. The instructions that follow are read here with 128 bits until the value fits again; frame->ip is
    ** then the one after. Nothing is stored before that, so an OverflowError leaves the registers as they were: the value
    ** does not come back to 64 bits, or something else needs it first. */
    /* The nearest double, rounded once. */
    static double wide_double(Wide a)
    {
        const bool negative = wide_negative(a);
        if (negative)
            a = wide_neg(a);
        int shift = 0;
        for (; a.hi != 0; shift++)
            a = {a.hi >> 1, (a.lo >> 1) | (a.hi << 63) | (a.lo & 1)}; /* what falls off stays seen in the last bit */
        const double value = ldexp((double)a.lo, shift);
        return negative ? -value : value;
    }

    /* x ** y % m, y >= 0. m is not 0 or INT64_MIN. */
    static int64_t wide_pow_mod(int64_t x, int64_t y, int64_t m)
    {
        const int64_t size = m < 0 ? -m : m;
        int64_t base = x % size, result = 1 % size;
        if (base < 0)
            base += size;
        Wide unused;
        for (; y > 0; y >>= 1)
        {
            if (y & 1)
                wide_divmod(wide_mul64((uint64_t)result, (uint64_t)base), size, &unused, &result);
            wide_divmod(wide_mul64((uint64_t)base, (uint64_t)base), size, &unused, &base);
        }
        return m < 0 && result != 0 ? result - size : result;
    }

    bool VM::wide_result()
    {
        CallFrame *frame = &current_fiber_->frames[current_fiber_->frame_count - 1];
        const ObjFunc *fn = frame->func;
        const Value *K = frame->constants;
        Value *R = frame->base;
        const uint32_t *ip = frame->ip;
        const auto two_words = [](uint32_t w) {
            const int op = ZEN_OP(w);
            return op == OP_MULI || op == OP_MULK || op == OP_ADDK || op == OP_SUBK || op == OP_RSUBK || op == OP_MODI ||
                   op == OP_MODK || op == OP_IDIVI || op == OP_IDIVK || op == OP_DIVK;
        };
        const int first = ZEN_OP(*ip);
        int64_t x = to_integer(R[ZEN_B(*ip)]), y;
        switch (first)
        {
        case OP_ADDI: case OP_ADDI_AUG: case OP_SUBI: case OP_SUBI_AUG: case OP_MULI: y = (int8_t)ZEN_C(*ip); break;
        case OP_ADDK: case OP_SUBK: case OP_MULK: y = K[ZEN_C(*ip)].as.integer; break;
        case OP_RSUBK: y = x; x = K[ZEN_C(*ip)].as.integer; break;
        case OP_NEG: case OP_NEG_OBJ: y = x; x = 0; break;
        default: y = to_integer(R[ZEN_C(*ip)]); break;
        }
        bool in_place = false;
        const char *const sign = arithmetic_sign(first, &in_place);
        Wide wide;
        bool power = first == OP_POW || first == OP_POW_AUG; /* the value is still x ** y itself */
        bool huge = false; /* and it does not fit in 127 bits: only `% m`, or a float beside it, can use it */
        if (power)
        {
            wide = wide_of(1);
            for (int64_t i = 0; i < y && !huge; i++) /* 127 turns at most: x is not 0, 1 or -1 */
                huge = !wide_mul(wide, x, &wide);
        }
        else if (*sign == '*')
        {
            wide = wide_mul64(magnitude(x), magnitude(y));
            if ((x < 0) != (y < 0))
                wide = wide_neg(wide);
        }
        else
            wide = wide_add(wide_of(x), *sign == '+' ? wide_of(y) : wide_neg(wide_of(y)));
        int at = ZEN_A(*ip); /* the register that would hold it */
        ip += two_words(*ip) ? 2 : 1;

        struct { int reg; int64_t value; } held[4]; /* registers the instructions between fill */
        int held_count = 0;
        int real_reg = -1; /* and one that a float constant fills, as in 2 ** 70 / 2.0 */
        double real = 0.0;
        const auto read = [&](int reg, int64_t *out) {
            if (reg == real_reg)
                return false;
            for (int i = held_count - 1; i >= 0; i--)
                if (held[i].reg == reg)
                {
                    *out = held[i].value;
                    return true;
                }
            *out = is_int(R[reg]) ? R[reg].as.integer : 0;
            return reg != at && is_int(R[reg]);
        };
        /* a variable of the program: it needs the value even when a later instruction does too */
        const auto is_variable = [&](int reg) {
            const int32_t pc = (int32_t)(ip - fn->code);
            for (int i = 0; i < fn->locvar_count; i++)
                if (fn->locvars[i].reg == reg && fn->locvars[i].start_pc <= pc && (fn->locvars[i].end_pc < 0 || pc <= fn->locvars[i].end_pc))
                    return true;
            return fn->locvar_count == 0 && reg < fn->arity;
        };

        for (int step = 0; step < 24; step++)
        {
            const uint32_t w = *ip;
            const int op = ZEN_OP(w), a = ZEN_A(w), b = ZEN_B(w), c = ZEN_C(w);
            int64_t k = 0, l = 0;
            /* first what does not touch the wide value: the other operands of the operations to come */
            if (op == OP_GETGLOBAL || op == OP_GETUPVAL || op == OP_GETFIELD_IDX)
            {
                if (op == OP_GETFIELD_IDX && (b == at || !is_instance(R[b]) || c >= as_instance(R[b])->num_fields))
                    break;
                const Value v = op == OP_GETGLOBAL ? globals_[ZEN_BX(w)]
                                : op == OP_GETUPVAL ? *frame->upvalues[b]->location
                                                    : as_instance(R[b])->fields[c];
                if (!is_int(v) || a == at || a == real_reg || held_count == 4 || is_variable(a))
                    break;
                held[held_count++] = {a, v.as.integer};
                ip++;
                continue;
            }
            if (op == OP_LOADI || op == OP_LOADK || op == OP_MOVE ||
                ((op == OP_SHL || op == OP_POW || op == OP_SUBI || op == OP_ADDI) && b != at && c != at))
            {
                if (op == OP_LOADK && is_float(K[ZEN_BX(w)]) && a != at && real_reg < 0 && !is_variable(a))
                {
                    real_reg = a;
                    real = K[ZEN_BX(w)].as.number;
                    ip++;
                    continue;
                }
                if (a == real_reg)
                    break;
                if (op == OP_LOADI)
                    k = ZEN_SBX(w);
                else if (op == OP_LOADK && is_int(K[ZEN_BX(w)]))
                    k = K[ZEN_BX(w)].as.integer;
                else if (op == OP_LOADK || !read(b, &k))
                    break;
                if (op == OP_SHL)
                {
                    const int64_t from = k;
                    if (!read(c, &l) || l < 0 || l > 62 || from > (INT64_MAX >> l) || from < 0)
                        break;
                    k = from << l;
                }
                else if (op == OP_POW)
                {
                    const int64_t from = k;
                    if (!read(c, &l) || l < 0 || l > 62)
                        break;
                    k = 1;
                    while (l > 0 && !mul_overflow_i64(k, from, &k))
                        l--;
                    if (l > 0)
                        break;
                }
                else if (op == OP_ADDI || op == OP_SUBI)
                {
                    if (op == OP_ADDI ? add_overflow_i64(k, (int8_t)c, &k) : sub_overflow_i64(k, (int8_t)c, &k))
                        break;
                }
                if (a == at || held_count == 4 || is_variable(a))
                    break;
                held[held_count++] = {a, k};
                ip++;
                continue;
            }

            const bool left = b == at;
            bool ok = false;
            Wide rest = wide;
            int64_t small;
            const bool with_k = op == OP_ADDK || op == OP_SUBK || op == OP_RSUBK || op == OP_MULK || op == OP_DIVK;
            const bool divides = op == OP_DIV || op == OP_DIV_AUG || op == OP_DIVK;
            if (power && huge && left && (op == OP_MODI || op == OP_MODK || op == OP_MOD || op == OP_MOD_AUG))
            {
                if (op == OP_MODI)
                    k = (int8_t)c;
                else if (op == OP_MODK ? !is_int(K[c]) : !read(c, &k))
                    break;
                else if (op == OP_MODK)
                    k = K[c].as.integer;
                if (k == 0 || k == INT64_MIN || (a != at && is_variable(at)))
                    break;
                R[a] = val_int(wide_pow_mod(x, y, k));
                frame->ip = const_cast<uint32_t *>(ip + (two_words(w) ? 2 : 1));
                return true;
            }
            if (divides || with_k || op == OP_ADD || op == OP_ADD_AUG || op == OP_SUB || op == OP_SUB_AUG || op == OP_MUL || op == OP_MUL_AUG)
            {
                /* 1 / 2 ** 64, random() * 2 ** 64: the result is a float */
                const int other = left ? c : b;
                const bool whole = with_k ? is_int(K[c]) : read(other, &k); /* read() knows what the registers will hold */
                const Value beside = with_k ? K[c] : other == real_reg ? val_float(real) : R[other];
                if ((whole ? divides : is_float(beside)) && (with_k ? left : (left || c == at) && b != c))
                {
                    const double v = power ? pow((double)x, (double)y) : wide_double(wide);
                    const double o = !whole ? beside.as.number : with_k ? (double)beside.as.integer : (double)k;
                    if (std::isinf(v) || (a != at && is_variable(at)) || (divides && left && o == 0.0))
                        break;
                    const bool swapped = !left || op == OP_RSUBK;
                    const double p = swapped ? o : v, q = swapped ? v : o;
                    R[a] = val_float(divides ? p / q : op == OP_ADDK || op == OP_ADD || op == OP_ADD_AUG ? p + q
                                     : op == OP_MULK || op == OP_MUL || op == OP_MUL_AUG ? p * q : p - q);
                    frame->ip = const_cast<uint32_t *>(ip + (two_words(w) ? 2 : 1));
                    return true;
                }
            }
            if (huge)
                break;
            power = false;
            switch (op)
            {
            case OP_NEG: case OP_NEG_OBJ: ok = left; rest = wide_neg(wide); break;
            case OP_ADDI: case OP_ADDI_AUG: ok = left; rest = wide_add(wide, wide_of((int8_t)c)); break;
            case OP_SUBI: case OP_SUBI_AUG: ok = left; rest = wide_add(wide, wide_of(-(int64_t)(int8_t)c)); break;
            case OP_MULI: ok = left && wide_mul(wide, (int8_t)c, &rest); break;
            case OP_MODI:
                if ((ok = left && c != 0))
                {
                    wide_divmod(wide, (int8_t)c, &rest, &small);
                    rest = wide_of(small);
                }
                break;
            case OP_IDIVI:
                if ((ok = left && c != 0))
                    wide_divmod(wide, (int8_t)c, &rest, &small);
                break;
            case OP_ADDK: case OP_SUBK: case OP_RSUBK: case OP_MULK: case OP_MODK: case OP_IDIVK:
                if (!left || !is_int(K[c]))
                    break;
                k = K[c].as.integer;
                ok = true;
                if (op == OP_ADDK) rest = wide_add(wide, wide_of(k));
                else if (op == OP_SUBK) rest = wide_add(wide, wide_neg(wide_of(k)));
                else if (op == OP_RSUBK) rest = wide_add(wide_of(k), wide_neg(wide));
                else if (op == OP_MULK) ok = wide_mul(wide, k, &rest);
                else if ((ok = k != 0))
                {
                    wide_divmod(wide, k, &rest, &small);
                    if (op == OP_MODK)
                        rest = wide_of(small);
                }
                break;
            case OP_ADD: case OP_ADD_AUG: case OP_SUB: case OP_SUB_AUG: case OP_MUL: case OP_MUL_AUG: case OP_MOD:
            case OP_MOD_AUG: case OP_IDIV: case OP_IDIV_AUG: case OP_BAND: case OP_BAND_AUG: case OP_BOR: case OP_BOR_AUG:
            case OP_BXOR: case OP_BXOR_AUG: case OP_SHR: case OP_SHR_AUG:
                if ((!left && c != at) || !read(left ? c : b, &k))
                    break;
                ok = true;
                switch (op)
                {
                case OP_ADD: case OP_ADD_AUG: rest = wide_add(wide, wide_of(k)); break;
                case OP_SUB: case OP_SUB_AUG:
                    rest = left ? wide_add(wide, wide_neg(wide_of(k))) : wide_add(wide_of(k), wide_neg(wide));
                    break;
                case OP_MUL: case OP_MUL_AUG: ok = wide_mul(wide, k, &rest); break;
                case OP_BAND: case OP_BAND_AUG: rest = {wide.hi & wide_of(k).hi, wide.lo & (uint64_t)k}; break;
                case OP_BOR: case OP_BOR_AUG: rest = {wide.hi | wide_of(k).hi, wide.lo | (uint64_t)k}; break;
                case OP_BXOR: case OP_BXOR_AUG: rest = {wide.hi ^ wide_of(k).hi, wide.lo ^ (uint64_t)k}; break;
                case OP_SHR: case OP_SHR_AUG:
                    if ((ok = left && k >= 0))
                        rest = wide_shr(wide, k);
                    break;
                default:
                    if (!(ok = left && k != 0))
                        break;
                    wide_divmod(wide, k, &rest, &small);
                    if (op == OP_MOD || op == OP_MOD_AUG)
                        rest = wide_of(small);
                }
                break;
            default: break;
            }
            if (!ok || (a != at && is_variable(at)))
                break;
            wide = rest;
            at = a;
            ip += two_words(w) ? 2 : 1;
            if (wide_fits(wide))
            {
                R[at] = val_int((int64_t)wide.lo);
                frame->ip = const_cast<uint32_t *>(ip);
                return true;
            }
            if (((wide.hi >> 62) & 1) != (wide.hi >> 63)) /* the next sum could pass 127 bits */
                break;
        }
        if (first == OP_NEG || first == OP_NEG_OBJ)
            runtime_error("OverflowError: -(%lld) does not fit in a 64-bit integer", (long long)y);
        else
            runtime_error("OverflowError: %lld %.2s %lld does not fit in a 64-bit integer", (long long)x, sign, (long long)y);
        return false;
    }

    /* ---- callables that are not functions ---- */

    const char kFreeMethodTag[4] = {0, 0, 0, 0};

    /* The class builds its instances with a native __init__ or, without any __init__, a native constructor: both read
    ** their keyword arguments themselves. */
    static Value class_init(const ObjClass *k, int init_slot)
    {
        return init_slot >= 0 && init_slot < k->vtable_size ? k->vtable[init_slot] : val_nil();
    }

    static bool class_is_native_made(const ObjClass *k, int init_slot)
    {
        const Value init = class_init(k, init_slot);
        if (!is_nil(init))
            return is_native(init);
        while (k && !k->native_ctor)
            k = k->parent;
        return k != nullptr;
    }

    /* What `obj.m` or `Cls.m` gives for a method a decorator made. */
    Value VM::free_method_value(Value receiver, Value marker)
    {
        if (!is_free_method(marker))
            return marker;
        const int kind = free_method_kind(marker);
        if (kind == 1 || (kind == 0 && is_class(receiver)))
            return as_bound_method(marker)->method;
        return val_obj((Obj *)new_bound_method(&gc_, receiver, marker));
    }

    /* Lays out the call of a callee no call path takes as it is: an instance with __call__, a method a decorator made.
    ** slot[0] takes the callable, slot[1..] hold nargs arguments and are followed by the keyword map if there is one;
    ** *count is the B operand of OP_CALL for the result. self: the receiver, for a decorated method found in its class.
    ** False without an error: not callable, or a callable that gains nothing here. */
    ZEN_NOINLINE bool VM::prepare_call(Value callee, const Value *self_in, Value *slot, int nargs, ObjMap *kw,
                                       const Value *stack_end, int *count)
    {
        Value self = self_in ? *self_in : val_nil();
        bool has_self = self_in != nullptr, moved = false;
        for (int hop = 0; hop < 32; hop++)
        {
            if (is_free_method(callee))
            {
                const int kind = free_method_kind(callee);
                if (has_self && kind != 1)
                {
                    if (slot + nargs + 3 > stack_end)
                    {
                        runtime_error("stack overflow (data)");
                        return false;
                    }
                    for (int k = nargs; k > 0; k--)
                        slot[k + 1] = slot[k];
                    slot[1] = kind == 2 && is_instance(self) ? val_obj((Obj *)as_instance(self)->klass) : self;
                    nargs++;
                }
                callee = as_bound_method(callee)->method;
                has_self = false;
                moved = true;
                continue;
            }
            if (is_bound_method(callee))
            {
                ObjBoundMethod *bm = as_bound_method(callee);
                if (is_closure(bm->method) || is_native(bm->method))
                    break;
                self = bm->receiver;
                has_self = true;
                callee = bm->method;
                moved = true;
                continue;
            }
            if (is_instance(callee))
            {
                Value fn;
                if (!find_instance_method(callee, "__call__", &fn))
                    return false;
                callee = val_obj((Obj *)new_bound_method(&gc_, callee, fn));
                has_self = false;
                moved = true;
                continue;
            }
            break;
        }
        if (!moved || !(is_closure(callee) || is_native(callee) || is_class(callee) || is_bound_method(callee) ||
                        is_struct_def(callee) || is_native_struct_def(callee)))
            return false;
        slot[0] = callee;
        *count = encode_call(&slot[1], nargs, kw);
        return true;
    }

    /* The B operand for nargs arguments at args and a keyword map: past what the operand can count they go in one list,
    ** as `f(*xs)` passes them. */
    int VM::encode_call(Value *args, int nargs, ObjMap *kw)
    {
        int count = nargs;
        if (nargs > 0x3E)
        {
            args[0] = pack_results(&gc_, args, nargs);
            nargs = 1;
            count = 0x81;
        }
        if (!kw)
            return count;
        args[nargs] = val_obj((Obj *)kw);
        return (count & 0x80) | 0x40 | (nargs + 1);
    }

    /* Cls(..., k=v) of a class whose __init__ or constructor is native: both read the keywords themselves and push no
    ** frame. The instance goes to slot[0]. */
    bool VM::construct_native_kw(ObjClass *klass, Value *slot, int nargs, ObjMap *kw)
    {
        if (!klass->constructable)
            return construct_other(klass, slot, nargs);
        ObjInstance *inst = new_instance(&gc_, klass);
        slot[0] = val_obj((Obj *)inst);
        const Value init = init_selector_ >= 0 && init_selector_ < klass->vtable_size ? klass->vtable[init_selector_]
                                                                                      : val_nil_bare();
        const ObjClass *made = klass;
        while (made && !made->native_ctor)
            made = made->parent;
        if (made)
        {
            kwargs_ = is_nil(init) ? kw : nullptr;
            kwargs_taken_ = false;
            gc_pause(&gc_);
            inst->native_data = made->native_ctor(this, nargs, slot + 1);
            gc_resume(&gc_);
            kwargs_ = nullptr;
            if (!had_error_ && is_nil(init) && !kwargs_taken_)
                runtime_error("TypeError: %s() takes no keyword arguments", klass->name->chars);
            if (had_error_)
                return false;
        }
        if (is_native(init))
            call_native_kw(this, as_native(init), slot + 1, nargs, kw, current_fiber_->stack_end);
        return !had_error_;
    }

    /* A call no opcode takes as it is. slot[0] is register a and holds the callee, or the receiver (has_self); the
    ** arguments follow, then the keyword map kw. method: its name, when the call is a method's.
    ** 1: laid out again, the opcode goes on at call_relaid. 2: done, the result is in slot[0]. 0: the error is set. */
    int VM::relay_call(Value callee, bool has_self, Value *slot, int a, int nargs, int nresults, ObjMap *kw,
                                    const char *method)
    {
        const Value first = slot[0];
        if (prepare_call(callee, has_self ? &first : nullptr, slot, nargs, kw, current_fiber_->stack_end, &relay_nargs_))
        {
            relay_a_ = a;
            relay_nresults_ = nresults;
            return 1;
        }
        if (had_error_)
            return 0;
        if (method)
            runtime_error("TypeError: '%s.%s' is not callable", zen_type_name(first), method);
        else if (is_class(callee))
        {
            if (class_is_native_made(as_class(callee), init_selector_))
                return construct_native_kw(as_class(callee), slot, nargs, kw) ? 2 : 0;
            Value made_by;
            if (!as_class(callee)->constructable && kw && is_nil(class_init(as_class(callee), init_selector_)) &&
                find_method_in_chain(as_class(callee), intern_string(&gc_, "__new__", 7), &made_by) && is_closure(made_by))
            {
                slot[0] = callee; /* its first parameter */
                int count = nargs + 1;
                return bind_keyword_args(as_closure(made_by)->func, slot, &count, kw, current_fiber_->stack_end) &&
                               construct_other(as_class(callee), slot, count - 1) ? 2 : 0;
            }
            if (!as_class(callee)->constructable && kw && kw->count == 0) /* f(*args, **{}) */
                return construct_other(as_class(callee), slot, nargs) ? 2 : 0;
            runtime_error("TypeError: %s() takes no arguments", as_class(callee)->name->chars);
        }
        else if (is_bound_method(callee))
            runtime_error("TypeError: keyword arguments need a function the compiler can see (or a native function)");
        else
            runtime_error("TypeError: '%s' object is not callable", zen_type_name(callee));
        return 0;
    }

    /* obj.name(...) with no method of that name: a field, or a property, that holds something callable. */
    bool VM::relay_field_call(ObjString *name, Value *slot, int a, int nargs, int nresults, ObjMap *kw)
    {
        const bool of_class = is_class(slot[0]); /* Cls.name(...): a class variable */
        const char *const owner = (of_class ? as_class(slot[0]) : as_instance(slot[0])->klass)->name->chars;
        Value held;
        int found = of_class ? 0 : instance_field_callee(this, as_instance(slot[0]), name, &held);
        if (found == 0)
        {
            found = instance_attr(slot[0], name, &held);
            if (found > 0 && !is_callable(held))
                found = -1;
            if (had_error_)
                return false;
        }
        if (found <= 0)
        {
            if (found < 0)
                runtime_error("'%s.%s' is not callable (it holds %s)", owner, name->chars, zen_type_name(held));
            else if (of_class)
                runtime_error("AttributeError: class '%s' has no method '%s'", owner, name->chars);
            else
                runtime_error("'%s' has no method '%s'", owner, name->chars);
            return false;
        }
        slot[0] = held;
        relay_a_ = a;
        relay_nargs_ = encode_call(slot + 1, nargs, kw);
        relay_nresults_ = nresults;
        return true;
    }

    bool VM::relay_function_call(ObjString *name, Value *slot, int a, int nargs, int nresults, ObjMap *kw)
    {
        Value held;
        if (!function_attr(slot[0], name, &held))
            runtime_error("AttributeError: 'function' object has no attribute '%s'", name->chars);
        else if (!is_callable(held))
            runtime_error("TypeError: '%s' object is not callable", zen_type_name(held));
        else
        {
            slot[0] = held;
            relay_a_ = a;
            relay_nargs_ = encode_call(slot + 1, nargs, kw);
            relay_nresults_ = nresults;
            return true;
        }
        return false;
    }

    bool VM::is_callable(Value v)
    {
        Value fn;
        return is_closure(v) || is_native(v) || is_class(v) || is_bound_method(v) || is_struct_def(v) ||
               is_native_struct_def(v) || find_instance_method(v, "__call__", &fn);
    }

    /* call_fn for the same callables. */
    Value VM::call_other(Value callee, bool bound, Value self, const Value *args, int nargs)
    {
        if (is_free_method(callee))
        {
            const int kind = free_method_kind(callee);
            ct::Vector<Value> all;
            if (bound && kind != 1)
                all.push_back(kind == 2 && is_instance(self) ? val_obj((Obj *)as_instance(self)->klass) : self);
            for (int i = 0; i < nargs; i++)
                all.push_back(args[i]);
            return call_fn(as_bound_method(callee)->method, all.data(), (int)all.size());
        }
        Value fn;
        if (find_instance_method(callee, "__call__", &fn))
            return call_fn_bound(fn, true, callee, const_cast<Value *>(args), nargs);
        if (is_bound_method(callee))
            return call_fn(callee, const_cast<Value *>(args), nargs);
        runtime_error("TypeError: '%s' object is not callable", zen_type_name(callee));
        return val_nil();
    }

    /* ---- properties and decorated methods of script classes ---- */

    ZEN_SMALL_BEGIN
    static void set_script_property(GC *gc, ObjClass *k, ObjString *name, Value fn, bool setter)
    {
        int32_t idx = 0;
        while (idx < k->num_props && k->props[idx].name != name)
            idx++;
        if (idx == k->num_props)
        {
            gc_pause(gc);
            k->props = (NativeProperty *)zen_realloc(gc, k->props, sizeof(NativeProperty) * (size_t)idx,
                                                     sizeof(NativeProperty) * (size_t)(idx + 1));
            gc_resume(gc);
            /* `@Base.x.setter`-less setter in a subclass: the getter stays the inherited one */
            const NativeProperty *inherited = k->parent ? class_find_property(k->parent, name) : nullptr;
            k->props[idx].name = name;
            k->props[idx].getter = inherited ? inherited->getter : nullptr;
            k->props[idx].setter = inherited && setter ? inherited->setter : nullptr;
            k->num_props = idx + 1;
        }
        (setter ? k->props[idx].setter : k->props[idx].getter) = fn.as.obj;
    }

    /* ---- what the end of a class statement checks and makes: enum and abc ---- */

    static const char *const kPlainMethods[STANDS_FOR_COUNT] = {nullptr, "__as_dict__", "__as_list__", "__as_tuple__", "__as_str__", "__as_int__"};

    static bool class_answers(GC *gc, ObjClass *k, const char *method)
    {
        Value v;
        return find_method_in_chain(k, intern_string(gc, method, (int)strlen(method)), &v);
    }

    static bool is_abstract(Value v)
    {
        if (is_free_method(v))
            v = as_bound_method(v)->method;
        return is_obj(v) && v.as.obj && (v.as.obj->flags & OBJ_FLAG_ABSTRACT);
    }

    /* The abstract methods and properties that klass has not written over. */
    static void abstract_names(ObjClass *klass, ct::Vector<const ObjString *> &out)
    {
        const auto add = [&](const ObjString *name) {
            size_t at = 0;
            for (; at < out.size(); at++)
            {
                const int order = strcmp(out[at]->chars, name->chars);
                if (order == 0)
                    return;
                if (order > 0)
                    break;
            }
            out.push_back(name);
            for (size_t i = out.size() - 1; i > at; i--)
            {
                const ObjString *const moved = out[i];
                out[i] = out[i - 1];
                out[i - 1] = moved;
            }
        };
        for (const ObjClass *k = klass; k; k = k->parent)
        {
            for (int32_t i = 0; k->methods && i < k->methods->capacity; i++)
            {
                const auto &node = k->methods->nodes[i];
                Value now;
                if (node.hash != 0xFFFFFFFFu && is_abstract(node.value) &&
                    find_method_in_chain(klass, as_string(node.key), &now) && is_abstract(now))
                    add(as_string(node.key));
            }
            for (int32_t i = 0; i < k->num_props; i++)
            {
                const NativeProperty *now = k->props[i].getter && is_abstract(val_obj(k->props[i].getter))
                                                ? class_find_property(klass, k->props[i].name) : nullptr;
                if (now && now->getter && is_abstract(val_obj(now->getter)))
                    add(k->props[i].name);
            }
        }
    }

    static int32_t class_field_index(const ObjClass *k, const char *name)
    {
        for (int32_t i = 0; k && i < k->num_fields; i++)
            if (k->field_names[i] && !strcmp(k->field_names[i]->chars, name))
                return i;
        return -1;
    }

    /* The dict name -> member of a class of enum.py, or nullptr. */
    ObjMap *VM::enum_members(Value v)
    {
        if (!is_class(v) || !as_class(v)->parent || !as_class(v)->methods)
            return nullptr;
        bool found = false;
        const Value members = map_get(as_class(v)->methods, val_obj((Obj *)intern_string(&gc_, "_member_map_", 12)), &found);
        return found && is_map(members) ? as_map(members) : nullptr;
    }

    /* The members in the order they were written, without the second names of a value. A script reaches the dict
    ** (Color._member_map_) and may put anything in it: only what is a member counts. */
    bool VM::enum_list(Value v, Value *out)
    {
        ObjMap *members = enum_members(v);
        if (!members)
            return false;
        const int32_t name_at = class_field_index(as_class(v), "name"), value_at = class_field_index(as_class(v), "value");
        const bool flags = class_answers(&gc_, as_class(v), "__flag__"); /* only the ones of a single bit */
        gc_pause(&gc_);
        ObjArray *list = new_array(&gc_);
        int64_t pos = 0;
        bool found;
        Value key;
        while (iter_step_table(members, pos, key) > 0)
        {
            const Value member = map_get(members, key, &found);
            if (!is_instance(member) || !class_is_or_inherits(as_instance(member)->klass, as_class(v)))
                continue;
            const Value name = as_instance(member)->fields[name_at], held = as_instance(member)->fields[value_at];
            if (flags && is_int(held) && (held.as.integer <= 0 || (held.as.integer & (held.as.integer - 1)) != 0))
                continue;
            if (is_string(name) && values_equal(name, key))
                array_push(&gc_, list, member);
        }
        gc_resume(&gc_);
        *out = val_obj((Obj *)list);
        return true;
    }

    /* class Color(Enum): RED = 1. Each value the class body gave becomes the one instance that carries it, with its name;
    ** __init__, when the class has one, gets the value, or its items when it is a tuple. */
    bool VM::finish_enum(ObjClass *klass)
    {
        const ObjClass *parent = klass->parent;
        if (ObjMap *taken = enum_members(val_obj((Obj *)parent)))
            if (taken->count > 0)
            {
                runtime_error("TypeError: <enum '%s'> cannot extend <enum '%s'>", klass->name->chars, parent->name->chars);
                return false;
            }
        const int32_t name_at = class_field_index(klass, "name"), value_at = class_field_index(klass, "value");
        if (name_at < 0 || value_at < 0)
            return true;
        const auto is_member = [&](int32_t fi) {
            const ObjString *name = klass->field_names[fi];
            const Value v = klass->field_defaults[fi];
            const bool dunder = name->length > 2 && name->chars[0] == '_' && name->chars[name->length - 1] == '_';
            return !dunder && !is_unset_default(v) && !is_missing_field(v) && !is_closure(v) && !is_native(v) &&
                   class_field_index(parent, name->chars) < 0;
        };
        const int32_t field_count = klass->num_fields < klass->num_field_defaults ? klass->num_fields : klass->num_field_defaults;
        int32_t member_count = 0;
        for (int32_t fi = 0; fi < field_count; fi++)
            member_count += klass->field_names[fi] && is_member(fi);
        if (member_count == 0)
            return true; /* a base of enums, with only methods */

        gc_pause(&gc_);
        ObjMap *members = new_map(&gc_);
        map_set(&gc_, klass->methods, val_obj((Obj *)intern_string(&gc_, "_member_map_", 12)), val_obj((Obj *)members));
        gc_resume(&gc_);
        int64_t next_auto = 1;
        for (int32_t fi = 0; fi < field_count; fi++)
        {
            if (!klass->field_names[fi] || !is_member(fi))
                continue;
            Value value = klass->field_defaults[fi];
            if (is_instance(value) && class_answers(&gc_, as_instance(value)->klass, "__enum_auto__"))
            {
                value = val_int(next_auto);
                Value made_by;
                if (find_method_in_chain(klass, intern_string(&gc_, "_generate_next_value_", 21), &made_by))
                {
                    if (is_free_method(made_by))
                        made_by = as_bound_method(made_by)->method;
                    gc_pause(&gc_);
                    ObjArray *last = new_array(&gc_);
                    for (int32_t k = 0; k < fi; k++)
                        if (klass->field_names[k] && is_instance(klass->field_defaults[k]) &&
                            as_instance(klass->field_defaults[k])->klass == klass)
                            array_push(&gc_, last, as_instance(klass->field_defaults[k])->fields[value_at]);
                    gc_resume(&gc_);
                    Value args[4] = {val_obj((Obj *)klass->field_names[fi]), val_int(1), val_int(arr_count(last)), val_obj((Obj *)last)};
                    const int alive = ref(args[3]);
                    value = call_fn_bound(made_by, true, val_obj((Obj *)klass), args, 4); /* the unused receiver of a static method */
                    unref(alive);
                    if (had_error_)
                        return false;
                    klass->field_defaults[fi] = value; /* alive while __init__ runs */
                    if (is_obj(value))
                        gc_write_barrier(&gc_, (Obj *)klass, value.as.obj);
                }
            }
            if (is_int(value) && value.as.integer >= next_auto)
                next_auto = value.as.integer + 1;
            const Value name = val_obj((Obj *)klass->field_names[fi]);
            Value same = val_nil();
            for (int32_t i = 0; i < members->capacity && is_nil(same); i++)
                if (members->nodes[i].hash != 0xFFFFFFFFu && is_instance(members->nodes[i].value) &&
                    as_instance(members->nodes[i].value)->klass == klass)
                {
                    const Value held = as_instance(members->nodes[i].value)->fields[value_at];
                    if (held.type == value.type && (values_equal(held, value) || values_deep_equal(held, value)))
                        same = members->nodes[i].value;
                }
            if (!is_nil(same))
            {
                klass->field_defaults[fi] = same;
                map_set(&gc_, members, name, same);
                continue;
            }
            ObjInstance *member = new_instance(&gc_, klass);
            for (int32_t k = 0; k < field_count && k < member->num_fields; k++)
                if (klass->field_names[k] && is_member(k))
                    member->fields[k] = val_missing_field(); /* Color.RED.GREEN is read from the class */
            member->fields[name_at] = name;
            member->fields[value_at] = value;
            klass->field_defaults[fi] = val_obj((Obj *)member);
            map_set(&gc_, members, name, val_obj((Obj *)member));
            const Value init = init_selector_ >= 0 && init_selector_ < klass->vtable_size ? klass->vtable[init_selector_]
                                                                                          : val_nil_bare();
            if (is_nil(init))
                continue;
            Value *args = is_array(value) ? as_array(value)->data : &value;
            call_fn_bound(init, true, val_obj((Obj *)member), args, is_array(value) ? (int)arr_count(as_array(value)) : 1);
            if (had_error_)
                return false;
        }
        klass->constructable = false;
        Value copy;
        find_method_in_chain(klass, intern_string(&gc_, "__enum__", 8), &copy); /* a dict that takes no assignment */
        copy = call_fn_bound(copy, true, val_obj((Obj *)members), nullptr, 0);
        if (had_error_)
            return false;
        gc_pause(&gc_);
        map_set(&gc_, klass->methods, val_obj((Obj *)intern_string(&gc_, "__members__", 11)), copy);
        gc_resume(&gc_);
        return true;
    }

    /* The last instruction of a class statement. keywords: of `class Square(Shape, tag="sq")`, for __init_subclass__. */
    bool VM::seal_class(ObjClass *klass, ObjMap *keywords)
    {
        if (const ObjString *hidden = class_field_hiding_method(klass))
        {
            runtime_error("AttributeError: '%s.%s' is a method; zenpy instance attributes cannot hide methods",
                          klass->name->chars, hidden->chars);
            return false;
        }
        klass->sealed = true;
        Value hook;
        for (int kind = 1; kind < STANDS_FOR_COUNT && klass->stands_for == STANDS_FOR_NONE; kind++)
            if (map_find_string(klass->methods, intern_string(&gc_, kPlainMethods[kind], (int)strlen(kPlainMethods[kind]))) >= 0)
                klass->stands_for = (uint8_t)kind;
        if (find_method_in_chain(klass, intern_string(&gc_, "__new__", 7), &hook) && is_closure(hook))
            klass->constructable = false; /* so that a call of the class comes to construct_other */
        if (klass->parent && find_method_in_chain(klass->parent, intern_string(&gc_, "__init_subclass__", 17), &hook) &&
            is_closure(hook))
        {
            Value args[33];
            for (Value &arg : args)
                arg = val_nil();
            int count = 0;
            if (keywords && !bind_keyword_args(as_closure(hook)->func, args, &count, keywords, args + 33))
                return false;
            call_fn_bound(hook, true, val_obj((Obj *)klass), args, count);
            if (had_error_)
                return false;
        }
        else if (keywords)
        {
            runtime_error("TypeError: %s.__init_subclass__() takes no keyword arguments", klass->name->chars);
            return false;
        }
        if (!klass->parent)
            return true;
        if (class_answers(&gc_, klass, "__enum__"))
            return finish_enum(klass);
        if (class_answers(&gc_, klass, "__abc__"))
        {
            ct::Vector<const ObjString *> names;
            abstract_names(klass, names);
            if (!names.empty())
                klass->constructable = false;
        }
        return true;
    }

    ZEN_SMALL_END

    Value VM::plain_value(Value v)
    {
        const int kind = stands_for(v);
        Value method;
        if (kind == STANDS_FOR_NONE || !find_instance_method(v, kPlainMethods[kind], &method))
            return v;
        return call_fn_bound(method, true, v, nullptr, 0);
    }

    ObjMap *VM::mapping_of(Value v)
    {
        if (stands_for(v) == STANDS_FOR_DICT)
            v = plain_value(v); /* alive: the instance holds it */
        return is_map(v) && !had_error_ ? as_map(v) : nullptr;
    }

    /* A class with a __new__ of its own: what it returns is the value of the call, and __init__ runs when that is an
    ** instance of the class. */
    bool VM::construct_by_new(ObjClass *klass, Value method, Value *slot, int nargs)
    {
        const Value cls = val_obj((Obj *)klass);
        ObjMap *const extras = kw_extras_; /* the **kw of the call, for both */
        kw_extras_ = nullptr;
        gc_pause(&gc_);
        ObjArray *all = new_tuple(&gc_, nargs + 2); /* the arguments of __init__ live here while __new__ runs */
        array_push(&gc_, all, cls);
        for (int i = 0; i < nargs; i++)
            array_push(&gc_, all, slot[1 + i]);
        if (extras)
        {
            array_push(&gc_, all, val_obj((Obj *)extras)); /* after the last argument: only to be alive */
            if (is_closure(method) && as_closure(method)->func->has_kwargs)
            {
                ObjMap *copy = new_map(&gc_); /* each has its own dict */
                for (int32_t i = 0; i < extras->capacity; i++)
                    if (extras->nodes[i].hash != 0xFFFFFFFFu)
                        map_set(&gc_, copy, extras->nodes[i].key, extras->nodes[i].value);
                kw_extras_ = copy;
            }
        }
        gc_resume(&gc_);
        const int args_alive = ref(val_obj((Obj *)all));
        const Value made = call_fn_bound(method, true, cls, all->data, nargs + 1);
        const Value init = init_selector_ >= 0 && init_selector_ < klass->vtable_size ? klass->vtable[init_selector_]
                                                                                      : val_nil_bare();
        if (!had_error_ && !is_nil(init) && is_instance(made) && class_is_or_inherits(as_instance(made)->klass, klass))
        {
            const int alive = ref(made);
            kw_extras_ = is_closure(init) && as_closure(init)->func->has_kwargs ? extras : nullptr;
            call_fn_bound(init, true, made, all->data + 1, nargs);
            unref(alive);
        }
        unref(args_alive);
        slot[0] = made;
        return !had_error_;
    }

    ZEN_SMALL_BEGIN
    /* object.__new__(cls) */
    static bool new_bare(VM *vm, Value cls, Value *out)
    {
        if (!is_class(cls))
        {
            vm->runtime_error("TypeError: object.__new__(X): X is not a type object (%s)", zen_type_name(cls));
            return false;
        }
        for (const ObjClass *k = as_class(cls); k; k = k->parent)
            if (k->native_ctor)
            {
                vm->runtime_error("TypeError: object.__new__(%s) is not safe: the class is built over a native one, "
                                  "call %s(...)", as_class(cls)->name->chars, as_class(cls)->name->chars);
                return false;
            }
        *out = val_obj((Obj *)new_instance(&vm->get_gc(), as_class(cls)));
        return true;
    }

    static int object_new(VM *vm, Value *args, int)
    {
        return new_bare(vm, args[-1], &args[0]) ? 1 : -1;
    }

    /* The rest of what object has: `super().__repr__()`, `object.__setattr__(self, name, value)`. args[-1] is the object. */
    static int object_repr(VM *vm, Value *args, int)
    {
        ct::String text;
        if (is_instance(args[-1]))
        {
            text += '<';
            text += as_instance(args[-1])->klass->name->chars;
            text += " object>";
        }
        else
            zen_append_value(vm, text, args[-1], true);
        args[0] = val_obj((Obj *)vm->make_string(text.c_str(), (int)text.size()));
        return vm->had_error() ? -1 : 1;
    }

    static int object_str(VM *vm, Value *args, int)
    {
        ct::String text;
        zen_append_value(vm, text, args[-1], true);
        if (vm->had_error())
            return -1;
        args[0] = val_obj((Obj *)vm->make_string(text.c_str(), (int)text.size()));
        return 1;
    }

    static int object_eq(VM *vm, Value *args, int nargs)
    {
        const bool same = nargs > 0 && is_obj(args[0]) && is_obj(args[-1]) && args[0].as.obj == args[-1].as.obj;
        args[0] = same ? val_bool(true) : vm->late_builtin("NotImplemented");
        return 1;
    }

    static int object_ne(VM *vm, Value *args, int nargs)
    {
        object_eq(vm, args, nargs);
        if (is_bool(args[0]))
            args[0] = val_bool(false);
        return 1;
    }

    static int object_hash(VM *, Value *args, int)
    {
        args[0] = val_int(is_obj(args[-1]) ? (int64_t)((uintptr_t)args[-1].as.obj >> 4) : 0);
        return 1;
    }

    /* The name __getattribute__ and the like take, with `count` arguments. nullptr: the error is set. */
    static ObjString *attribute_name(VM *vm, const char *method, Value *args, int nargs, int count)
    {
        if (nargs == count && is_string(args[0]))
            return as_string(args[0]);
        if (nargs != count)
            vm->runtime_error("TypeError: object.%s() takes %d arguments after the object (%d given)", method, count, nargs);
        else
            vm->runtime_error("TypeError: attribute name must be string, not '%s'", zen_type_name(args[0]));
        return nullptr;
    }

    /* What the VM answered: 0, there is no such attribute. */
    static int attribute_done(VM *vm, Value self, const ObjString *name, int done)
    {
        if (done == 0 && !vm->had_error())
            vm->runtime_error("AttributeError: '%s' object has no attribute '%s'", zen_type_name(self), name->chars);
        return done > 0 ? 1 : -1;
    }

    static int object_getattribute(VM *vm, Value *args, int nargs)
    {
        ObjString *const name = attribute_name(vm, "__getattribute__", args, nargs, 1);
        Value got = val_nil();
        const int done = name ? attribute_done(vm, args[-1], name, vm->instance_attr(args[-1], name, &got)) : -1;
        args[0] = got;
        return done;
    }

    static int object_setattr(VM *vm, Value *args, int nargs)
    {
        ObjString *const name = attribute_name(vm, "__setattr__", args, nargs, 2);
        const int done = name ? attribute_done(vm, args[-1], name, vm->instance_set_attr(args[-1], name, args[1])) : -1;
        args[0] = val_nil();
        return done;
    }

    static int object_delattr(VM *vm, Value *args, int nargs)
    {
        ObjString *const name = attribute_name(vm, "__delattr__", args, nargs, 1);
        const int done = name ? attribute_done(vm, args[-1], name, vm->instance_delete_attr(args[-1], name)) : -1;
        args[0] = val_nil();
        return done;
    }

    static int object_init(VM *, Value *args, int)
    {
        args[0] = val_nil();
        return 1;
    }

    static const struct { const char *name; NativeFn fn; } kObjectMethods[] = {
        {"__new__", object_new}, {"__init__", object_init}, {"__repr__", object_repr}, {"__str__", object_str},
        {"__eq__", object_eq}, {"__ne__", object_ne}, {"__hash__", object_hash}, {"__getattribute__", object_getattribute},
        {"__setattr__", object_setattr}, {"__delattr__", object_delattr}};

    static void add_object_methods(VM *vm, ObjClass *object)
    {
        for (const auto &m : kObjectMethods)
            add_hidden_method(vm, object, m.name, m.fn, -1, false);
    }

    /* 1: the result is in slot[0]. 0: object has no such method. -1: the error is set. slot[0] is self. */
    int VM::object_method(const char *name, Value *slot, int nargs)
    {
        if (!strcmp(name, "__init_subclass__"))
        {
            slot[0] = val_nil();
            return 1;
        }
        if (!strcmp(name, "__new__"))
            return new_bare(this, nargs > 0 ? slot[1] : val_nil(), &slot[0]) ? 1 : -1;
        for (const auto &m : kObjectMethods)
        {
            if (strcmp(name, m.name) != 0)
                continue;
            Value args[3] = {slot[0], nargs > 0 ? slot[1] : val_nil(), nargs > 1 ? slot[2] : val_nil()};
            if (m.fn(this, args + 1, nargs) < 0)
                return -1;
            slot[0] = args[1];
            return 1;
        }
        return 0;
    }

    ZEN_SMALL_END

    /* Cls(...) of a class that makes no instances: Color(2) is the member with that value; the rest is an error. */
    bool VM::construct_other(ObjClass *klass, Value *slot, int nargs)
    {
        if (ObjMap *members = enum_members(val_obj((Obj *)klass)))
        {
            if (nargs != 1)
            {
                runtime_error("TypeError: %s() takes one argument, the value of a member (%d given)", klass->name->chars, nargs);
                return false;
            }
            const Value value = slot[1];
            const int32_t value_at = class_field_index(klass, "value");
            for (int32_t i = 0; i < members->capacity; i++)
            {
                if (members->nodes[i].hash == 0xFFFFFFFFu || !is_instance(members->nodes[i].value) ||
                    !class_is_or_inherits(as_instance(members->nodes[i].value)->klass, klass))
                    continue;
                const Value member = members->nodes[i].value, held = as_instance(member)->fields[value_at];
                if (values_equal(member, value) || values_equal(held, value) ||
                    (is_obj(held) && is_obj(value) && values_deep_equal(held, value)))
                {
                    slot[0] = member;
                    return true;
                }
            }
            Value missing;
            if (find_method_in_chain(klass, intern_string(&gc_, "_missing_", 9), &missing))
            {
                if (is_free_method(missing))
                    missing = as_bound_method(missing)->method;
                Value arg = value;
                const Value made = call_fn_bound(missing, true, val_obj((Obj *)klass), &arg, 1);
                if (had_error_)
                    return false;
                if (is_instance(made) && class_is_or_inherits(as_instance(made)->klass, klass))
                {
                    slot[0] = made;
                    return true;
                }
            }
            ct::String text;
            zen_append_value(this, text, value, true);
            if (!had_error_)
                runtime_error("ValueError: %s is not a valid %s", text.c_str(), klass->name->chars);
            return false;
        }
        ct::Vector<const ObjString *> names;
        abstract_names(klass, names);
        Value made_by;
        if (names.empty() && find_method_in_chain(klass, intern_string(&gc_, "__new__", 7), &made_by) && is_closure(made_by))
            return construct_by_new(klass, made_by, slot, nargs);
        if (names.empty())
        {
            runtime_error("class '%s' cannot be instantiated from script", klass->name->chars);
            return false;
        }
        ct::String text;
        for (size_t i = 0; i < names.size(); i++)
        {
            text += i ? ", '" : "'";
            text += names[i]->chars;
            text += "'";
        }
        runtime_error("TypeError: Can't instantiate abstract class %s without an implementation for abstract method%s %s",
                      klass->name->chars, names.size() > 1 ? "s" : "", text.c_str());
        return false;
    }

    /* The step of a `for` over what is neither a container nor an instance: a class of enum.py. As iter_instance_next. */
    int VM::iter_other(Value *src, Value *idx)
    {
        if (enum_list(*src, src))
        {
            *idx = val_int(0);
            return 2;
        }
        runtime_error("TypeError: '%s' object is not iterable", zen_type_name(*src));
        return -1;
    }

    /* len(x) of what has no length of its own. */
    bool VM::len_other(Value v, Value *out)
    {
        Value list;
        if (!enum_list(v, &list))
        {
            runtime_error("object of type '%s' has no len()", zen_type_name(v));
            return false;
        }
        *out = val_int(arr_count(as_array(list)));
        return true;
    }

    /* `needle in x` for what is no container. 1, 0, or -1: the error is set. */
    int VM::contains_other(Value haystack, Value needle)
    {
        if (is_fiber(haystack))
        {
            const bool found = generator_contains(this, as_fiber(haystack), needle);
            return had_error_ ? -1 : found;
        }
        Value list;
        if (enum_list(haystack, &list))
        {
            const int32_t value_at = class_field_index(as_class(haystack), "value");
            for (int32_t i = 0; i < arr_count(as_array(list)); i++)
            {
                const Value member = as_array(list)->data[i];
                if (values_equal(member, needle) || values_equal(as_instance(member)->fields[value_at], needle))
                    return 1;
            }
            return 0;
        }
        runtime_error("argument of type '%s' is not iterable", zen_type_name(haystack));
        return -1;
    }

    /* A StopIteration that leaves a generator would end the loop over it in silence: it becomes a RuntimeError. */
    void VM::generator_stop_error(ObjFiber *fiber)
    {
        const ObjFunc *body = fiber->frame_capacity > 0 ? fiber->frames[0].func : nullptr;
        if (fatal_error_ || !body || !body->is_generator || is_nil(pending_exception_) ||
            !exception_classes_[EXC_STOP_ITERATION] ||
            !exception_matches(pending_exception_, val_obj((Obj *)exception_classes_[EXC_STOP_ITERATION])))
            return;
        const Value exc = make_exception(EXC_RUNTIME, "generator raised StopIteration");
        if (is_nil(exc))
            return;
        /* field 1 of an exception is where it was raised (builtin_exceptions.cpp) */
        const ObjInstance *stop = as_instance(pending_exception_);
        if (is_instance(pending_exception_) && stop->num_fields > 1 && as_instance(exc)->num_fields > 1)
            as_instance(exc)->fields[1] = stop->fields[1];
        pending_exception_ = exc;
    }

    /* gen.throw(exc): the generator goes on as if its yield had raised. 1: it yielded *out; 0: it ended; -1: the error is
    ** set, exc itself when nothing in there caught it. */
    int VM::generator_throw(ObjFiber *gen, Value exc, Value *out)
    {
        if (gen->state == FIBER_RUNNING)
        {
            runtime_error("ValueError: generator already executing");
            return -1;
        }
        const bool inside = gen->state == FIBER_SUSPENDED && gen->yield_dest >= 0;
        if (!inside)
        {
            if (gen->state == FIBER_SUSPENDED)
                gen->state = FIBER_DONE; /* not started: it never will be */
            raise_value(exc, false);
            return -1;
        }
        ObjFiber *const caller = current_fiber_;
        const int stop_depth = external_call_stop_depth_;
        external_call_stop_depth_ = -1;
        gen->caller = caller;
        gen->state = FIBER_RUNNING;
        current_fiber_ = gen;
        gen->frames[gen->frame_count - 1].ip--; /* the yield, not what follows it: its line, its try */
        raise_value(exc, false);
        const bool caught = !is_nil(pending_exception_) && unwind_to_handler(gen);
        current_fiber_ = caller;
        if (caller)
            caller->state = FIBER_RUNNING;
        external_call_stop_depth_ = stop_depth;
        if (!caught)
        {
            gen->state = FIBER_DONE;
            return -1;
        }
        gen->yield_dest = -1;
        gen->state = FIBER_SUSPENDED;
        return generator_next(gen, out) ? 1 : had_error_ ? -1 : 0;
    }

    /* gen.close(): GeneratorExit at the yield, so that the finally and the with around it run. False: the error is set. */
    bool VM::generator_close(ObjFiber *gen)
    {
        if (gen->state != FIBER_RUNNING && (gen->state != FIBER_SUSPENDED || gen->yield_dest < 0))
        {
            gen->state = FIBER_DONE;
            return true;
        }
        ObjFiber *const inner = delegated_to(gen);
        if (inner && !generator_close(inner)) /* `yield from`: the inner one first */
            return false;
        Value *const base = current_fiber_->stack_top;
        const int frames = current_fiber_->frame_count;
        const Value exc = gen->state == FIBER_RUNNING ? val_nil() : make_exception(EXC_GENERATOR_EXIT, "");
        const int alive = ref(exc);
        Value ignored = val_nil();
        ++exception_probe_;
        const int done = generator_throw(gen, exc, &ignored);
        --exception_probe_;
        unref(alive);
        if (done == 1)
        {
            gen->state = FIBER_DONE;
            runtime_error("RuntimeError: generator ignored GeneratorExit");
            return false;
        }
        if (done < 0 && had_error_ && take_exception(EXC_GENERATOR_EXIT, EXC_STOP_ITERATION))
        {
            current_fiber_->frame_count = frames;
            current_fiber_->stack_top = base;
            current_fiber_->state = FIBER_RUNNING;
        }
        return !had_error_;
    }

    /* gen.send(v), gen.throw(exc), gen.close() and gen.__next__(). 1: done; 0: a generator has no such method; -1: the
    ** error is set. */
    int VM::generator_method(ObjFiber *gen, const char *name, const Value *args, int nargs, Value *out)
    {
        const bool send = !strcmp(name, "send"), close = !strcmp(name, "close"), raise = !strcmp(name, "throw");
        if (!send && !close && !raise && strcmp(name, "__next__") != 0)
            return 0;
        if (raise ? nargs < 1 || nargs > 3 : nargs != (send ? 1 : 0))
        {
            runtime_error("TypeError: generator.%s() takes %s (%d given)", name,
                          send ? "exactly one argument" : raise ? "from 1 to 3 arguments" : "no arguments", nargs);
            return -1;
        }
        if (close)
        {
            *out = val_nil();
            return generator_close(gen) ? 1 : -1;
        }
        int step;
        const bool ended_before = gen->state == FIBER_DONE;
        if (raise)
        {
            Value exc = nargs > 1 && !is_nil(args[1]) ? args[1] : args[0]; /* throw(type, value, traceback), the old way */
            step = generator_throw(gen, exc, out);
        }
        else
        {
            if (send && gen->yield_dest < 0 && gen->state == FIBER_SUSPENDED && !is_nil(args[0]))
            {
                runtime_error("TypeError: can't send non-None value to a just-started generator");
                return -1;
            }
            if (send && is_string(args[0]) && is_obj(args[0]))
                args[0].as.obj->flags |= OBJ_FLAG_SHARED;
            step = generator_next(gen, out, send ? args[0] : val_nil()) ? 1 : 0;
        }
        if (step == 1)
            return 1;
        if (!had_error_)
            raise_stop_iteration(ended_before ? val_nil() : gen->transfer_value);
        return -1;
    }

    /* a[0] = the attribute of v that the class a[0] calls a[1], a name or a position in a pattern; a[1] = it has one. */
    bool VM::match_attr(Value v, Value *a)
    {
        const Value cls = a[0];
        Value which = a[1];
        a[1] = val_bool(false);
        if (is_int(which))
        {
            const int64_t position = which.as.integer;
            if (!is_class(cls)) /* int(n), str(s), list(xs): the value itself */
            {
                if (position > 0)
                    runtime_error("TypeError: %s() accepts 1 positional sub-pattern", zen_type_name(v));
                a[0] = v;
                a[1] = val_bool(true);
                return !had_error_;
            }
            ObjClass *klass = as_class(cls);
            Value names = val_nil(), made;
            ObjString *const rows = intern_string(&gc_, "_dc_fields", 10, hash_string("_dc_fields", 10));
            if (class_attr(klass, make_string("__match_args__"), &names) != 1 && find_method_in_chain(klass, rows, &made))
            {
                names = call_fn(is_free_method(made) ? as_bound_method(made)->method : made, nullptr, 0);
                if (had_error_)
                    return false;
            }
            int64_t n = 0;
            which = val_nil();
            for (int32_t i = 0; is_array(names) && i < arr_count(as_array(names)); i++)
            {
                const Value one = as_array(names)->data[i];
                const bool row = is_array(one) && arr_count(as_array(one)) > 1; /* a dataclass: [name, in __init__, ...] */
                if (row && !is_truthy(as_array(one)->data[1]))
                    continue;
                if (n++ == position)
                    which = row ? as_array(one)->data[0] : one;
            }
            if (position >= n)
            {
                runtime_error("TypeError: %s() accepts %d positional sub-patterns (%d given)", klass->name->chars, (int)n,
                              (int)position + 1);
                return false;
            }
            if (!is_string(which))
            {
                runtime_error("TypeError: __match_args__ elements must be strings (got %s)", zen_type_name(which));
                return false;
            }
        }
        Value out;
        const int found = instance_attr(v, as_string(which), &out);
        if (had_error_)
            return false;
        if (found == 1)
        {
            a[0] = out;
            a[1] = val_bool(true);
        }
        return true;
    }

    bool VM::cold_op(int kind, Value *a, Value *b)
    {
        switch (kind)
        {
        case COLD_ABSTRACT:
        {
            const Value fn = is_free_method(*a) ? as_bound_method(*a)->method : *a;
            if (is_obj(fn) && fn.as.obj)
                fn.as.obj->flags |= OBJ_FLAG_ABSTRACT;
            return true;
        }
        case COLD_EXC_INFO:
        {
            const Value exc = *b;
            const ObjInstance *inst = is_instance(exc) ? as_instance(exc) : nullptr;
            a[0] = inst ? val_obj((Obj *)inst->klass) : val_nil();
            a[1] = exc;
            a[2] = inst && inst->num_fields > 1 ? inst->fields[1] : val_nil(); /* kFieldTrace */
            return true;
        }
        case COLD_MATCH_SEQ:
        {
            const int kind = stands_for(*b);
            const Value seq = kind == STANDS_FOR_LIST || kind == STANDS_FOR_TUPLE ? plain_value(*b) : *b;
            if (had_error_)
                return false;
            const int64_t want = a->as.integer, n = is_array(seq) ? arr_count(as_array(seq)) : -1;
            *a = val_bool(n >= 0 && (want < 0 ? n >= -want - 1 : n == want));
            return true;
        }
        case COLD_MATCH_MAP:
            *a = val_bool(is_map(*b) ? !as_map(*b)->is_module : stands_for(*b) == STANDS_FOR_DICT);
            return true;
        case COLD_MATCH_REST:
        {
            const ObjMap *from = mapping_of(*b);
            if (!from)
                return false;
            ObjMap *copy = new_map(&gc_);
            *a = val_obj((Obj *)copy);
            for (int32_t i = 0; i < from->capacity; i++)
                if (from->nodes[i].hash != 0xFFFFFFFFu)
                    map_set(&gc_, copy, from->nodes[i].key, from->nodes[i].value);
            return true;
        }
        case COLD_MATCH_CLASS:
        {
            const int is = zen_isinstance(this, *b, *a);
            if (is < 0)
                runtime_error("TypeError: called match pattern must be a class");
            *a = val_bool(is == 1);
            return is >= 0;
        }
        case COLD_MATCH_ATTR:
            return match_attr(*b, a);
        case COLD_CLASS_DOC:
            if (is_class(*a) && is_string(*b))
                as_class(*a)->doc = as_string(*b);
            return true;
        case COLD_CLASS_SHARE:
        {
            ObjClass *klass = as_class(*a);
            if (klass->parent && class_answers(&gc_, klass, "__enum__"))
                return true; /* Color.RED is a member, not a variable */
            const int32_t fi = class_field_index(klass, as_string(*b)->chars);
            if (fi < 0 || fi >= klass->num_field_defaults || is_unset_default(klass->field_defaults[fi]))
                return true;
            const Value v = klass->field_defaults[fi];
            gc_pause(&gc_);
            if (!klass->shared)
            {
                klass->shared = new_map(&gc_);
                gc_write_barrier(&gc_, (Obj *)klass, (Obj *)klass->shared);
            }
            map_set(&gc_, klass->shared, *b, v);
            gc_resume(&gc_);
            klass->field_defaults[fi] = val_unset_default();
            return true;
        }
        case COLD_INIT_RETURN:
            if (is_nil(*a))
                return true;
            runtime_error("TypeError: __init__() should return None, not '%s'", zen_type_name(*a));
            return false;
        case COLD_EXTEND:
        {
            Value src = *b;
            if (!is_array(src) && !is_string(src))
            {
                if (!(is_fiber(src) || is_range(src) || is_set(src) || is_map(src) ||
                      (is_instance(src) && instance_iterable(src))))
                {
                    runtime_error("TypeError: Value after * must be an iterable, not %s", zen_type_name(src));
                    return false;
                }
                if (!zen_spread_to_array(this, src, &src))
                    return false;
            }
            list_extend(&gc_, as_array(*a), src);
            return true;
        }
        case COLD_SET_UPDATE:
        {
            Value src = *b;
            if (!is_array(src))
            {
                if (!(is_string(src) || is_fiber(src) || is_range(src) || is_set(src) || is_map(src) ||
                      (is_instance(src) && instance_iterable(src))))
                {
                    runtime_error("TypeError: '%s' object is not iterable", zen_type_name(src));
                    return false;
                }
                if (!zen_spread_to_array(this, src, &src))
                    return false;
            }
            gc_pause(&gc_); /* src may be a list only C++ holds */
            const ObjArray *from = as_array(src);
            for (int32_t i = 0; i < arr_count(from) && !key_error_; i++)
                set_add(&gc_, as_set(*a), from->data[i]);
            gc_resume(&gc_);
            break;
        }
        case COLD_MAP_UPDATE:
        {
            const ObjMap *from = is_map(*b) ? as_map(*b) : mapping_of(*b);
            if (!from)
            {
                if (!had_error_)
                    runtime_error("TypeError: '%s' object is not a mapping", zen_type_name(*b));
                return false;
            }
            for (int32_t i = 0; i < from->capacity && !key_error_; i++)
                if (from->nodes[i].hash != 0xFFFFFFFFu)
                    map_set(&gc_, as_map(*a), from->nodes[i].key, from->nodes[i].value);
            break;
        }
        case COLD_MAKE_SLICE:
            *a = make_slice(this, b[0], b[1], b[2]);
            return true;
        case COLD_BY_ANNOTATION:
        {
            const ObjMap *attrs = is_closure(*b) ? func_attrs(&gc_, as_closure(*b), false) : nullptr;
            *a = val_bool(attrs && map_find_string(attrs, intern_string(&gc_, "__by_annotation__", 17)) >= 0);
            return true;
        }
        case COLD_SET_SLICE:
            return store_slice(this, *a, b, b + 3);
        case COLD_DEL_SLICE:
            return store_slice(this, *a, b, nullptr);
        case COLD_PROP_GET:
        case COLD_PROP_SET:
            if (!is_callable(b[1]))
            {
                runtime_error("TypeError: property() needs functions, not %s", zen_type_name(b[1]));
                return false;
            }
            set_script_property(&gc_, as_class(*a), as_string(b[0]), b[1], kind == COLD_PROP_SET);
            return true;
        case COLD_FREE_METHOD:
        case COLD_FREE_STATIC:
        case COLD_FREE_CLASSMETHOD:
            if (is_property_value(*b))
                return true;
            if (!is_callable(*b) && !is_instance(*b))
            {
                runtime_error("TypeError: a method decorator must return a callable, not %s", zen_type_name(*b));
                return false;
            }
            *b = val_obj((Obj *)new_bound_method(&gc_, val_ptr((void *)&kFreeMethodTag[kind - COLD_FREE_METHOD]), *b));
            return true;
        case COLD_DELEGATE:
        {
            int step;
            const bool ended_before = is_fiber(b[0]) && as_fiber(b[0])->state == FIBER_DONE;
            if (is_fiber(b[0]) && !is_nil(b[2]))
                step = generator_next(as_fiber(b[0]), &b[3], b[2]) ? 1 : had_error_ ? -1 : 0;
            else
                while ((step = iter_step(&b[0], &b[1], &b[3])) == 2)
                    ;
            if (step < 0)
                return false;
            *a = val_bool(step > 0);
            b[2] = val_nil();
            if (step == 0)
                b[3] = is_fiber(b[0]) && !ended_before ? as_fiber(b[0])->transfer_value : val_nil();
            return true;
        }
        case COLD_METHOD:
        {
            Value method;
            if (!find_method_in_chain(as_class(*a), as_string(*b), &method))
            {
                runtime_error("NameError: name '%s' is not defined", as_string(*b)->chars);
                return false;
            }
            *a = method;
            return true;
        }
        case COLD_VARS_SET:
        case COLD_VARS_UPDATE:
        {
            const bool one = kind == COLD_VARS_SET;
            if (one ? !is_string(b[0]) : !is_map(*b))
            {
                runtime_error(one ? "TypeError: attribute name must be string, not '%s'" : "TypeError: '%s' object is not a mapping",
                              zen_type_name(*b));
                return false;
            }
            const auto store = [&](Value key, Value value) {
                if (!is_string(key))
                    runtime_error("TypeError: attribute name must be string, not '%s'", zen_type_name(key));
                else if (instance_set_attr(*a, as_string(key), value) == 0)
                    runtime_error("AttributeError: '%s' object has no attribute '__dict__'", zen_type_name(*a));
                return !had_error_;
            };
            if (one)
                return store(b[0], b[1]);
            for (int32_t i = 0; i < as_map(*b)->capacity; i++) /* a setter can run: the dict again on each step */
                if (as_map(*b)->nodes[i].hash != 0xFFFFFFFFu && !store(as_map(*b)->nodes[i].key, as_map(*b)->nodes[i].value))
                    return false;
            return true;
        }
        case COLD_POS: /* +x */
        {
            Value fn;
            if (is_numeric_like(*b) || is_vec(*b))
                *a = is_bool(*b) ? val_int(b->as.boolean) : *b;
            else if (find_instance_method(*b, "__pos__", &fn))
                *a = call_method(*b, fn, nullptr, 0);
            else
                runtime_error("TypeError: bad operand type for unary +: '%s'", zen_type_name(*b));
            return !had_error_;
        }
        case COLD_IMPORT_OUTER:
        case COLD_IMPORT_LINK:
            return import_packages(a, as_string(*b), kind == COLD_IMPORT_LINK);
        case COLD_FILE: /* a host with files of its own (an archive) gets the name it gave */
            if (!sandbox() && callbacks_.io.open == zen_default_callbacks().io.open)
            {
                char full[4096 + 1024];
                if (platform_getcwd(full, 4096))
                {
                    const size_t used = strlen(full);
                    snprintf(full + used, sizeof(full) - used, "/%s", as_cstring(*b));
                    *a = val_obj((Obj *)make_string(full));
                }
            }
            return true;
        case COLD_IMPORT_FROM:
            return import_from(a, as_string(*b));
        case COLD_DROP_ITER:
            drop_iterator(a[0], (int)(a - current_fiber_->frames[current_fiber_->frame_count - 1].base));
            return !had_error_;
        case COLD_CAUSE:
            if (is_class(*a) && class_is_or_inherits(as_class(*a), exception_classes_[EXC_BASE]))
                *a = make_instance(as_class(*a), nullptr, 0);
            if (!had_error_ && is_exception_instance(*a) && !is_nil(*b))
            {
                if (is_class(*b) && class_is_or_inherits(as_class(*b), exception_classes_[EXC_BASE]))
                    *b = make_instance(as_class(*b), nullptr, 0);
                if (!had_error_ && !is_exception_instance(*b))
                    runtime_error("TypeError: exception causes must derive from BaseException");
                else if (!had_error_)
                    instance_set_attr(*a, make_string("__cause__"), *b);
            }
            return !had_error_;
        case COLD_UNSET:
            *a = val_undefined_global();
            return true;
        case COLD_NEED_FREE:
            if (!is_undefined_global(*a))
                return true;
            runtime_error("NameError: cannot access free variable '%s' where it is not associated with a value in enclosing scope",
                          as_string(*b)->chars);
            return false;
        case COLD_NEED_LOCAL:
            if (!is_undefined_global(*a))
                return true;
            [[fallthrough]];
        case COLD_UNBOUND:
            runtime_error("UnboundLocalError: cannot access local variable '%s' where it is not associated with a value",
                          as_string(*b)->chars);
            return false;
        case COLD_MATMUL:
        {
            const Value lhs = b[0], rhs = b[1];
            Value fn;
            Value r = val_nil();
            bool done = false;
            if (find_instance_method(lhs, "__matmul__", &fn))
            {
                Value arg = rhs;
                r = call_method(lhs, fn, &arg, 1);
                done = had_error_ || !is_not_implemented(r);
            }
            if (!done && find_instance_method(rhs, "__rmatmul__", &fn))
            {
                Value arg = lhs;
                r = call_method(rhs, fn, &arg, 1);
                done = had_error_ || !is_not_implemented(r);
            }
            if (!done)
                runtime_error("TypeError: unsupported operand type(s) for @: '%s' and '%s'", zen_type_name(lhs), zen_type_name(rhs));
            if (had_error_)
                return false;
            *a = r;
            return true;
        }
        case COLD_SUPER_GET:
        {
            if (!is_class(b[0]))
            {
                runtime_error("TypeError: the parent of a class must be a class, not %s", zen_type_name(b[0]));
                return false;
            }
            ObjClass *parent = as_class(b[0]);
            ObjString *name = as_string(b[1]);
            Value found;
            const NativeProperty *prop = class_find_property(parent, name);
            if (prop && prop->getter)
                return property_get(this, prop, *a, a);
            if (!find_method_in_chain(parent, name, &found))
            {
                runtime_error("AttributeError: 'super' object has no attribute '%s'", name->chars);
                return false;
            }
            *a = is_free_method(found) ? free_method_value(*a, found)
                                       : val_obj((Obj *)new_bound_method(&gc_, *a, found));
            return true;
        }
        case COLD_KW_TAKE:
        case COLD_KW_NEED:
        {
            bool found = false;
            if (is_map(b[2]))
            {
                const Value v = map_get(as_map(b[2]), b[0], &found);
                if (found)
                {
                    *a = v;
                    map_delete(as_map(b[2]), b[0]);
                }
            }
            if (found)
                return true;
            if (kind == COLD_KW_TAKE)
            {
                *a = b[1];
                return true;
            }
            const ObjFiber *f = current_fiber_;
            const ObjFunc *fn = f->frames[f->frame_count - 1].func;
            runtime_error("TypeError: %s() missing 1 required keyword-only argument: '%s'",
                          fn->name ? fn->name->chars : "function", as_string(b[0])->chars);
            return false;
        }
        case COLD_KW_END:
        {
            if (!is_map(*b) || as_map(*b)->count == 0)
                return true;
            const ObjMap *left = as_map(*b);
            const char *name = "?";
            for (int32_t i = 0; i < left->capacity; i++)
                if (left->nodes[i].hash != 0xFFFFFFFFu && is_string(left->nodes[i].key))
                {
                    name = as_string(left->nodes[i].key)->chars;
                    break;
                }
            const ObjFiber *f = current_fiber_;
            const ObjFunc *fn = f->frames[f->frame_count - 1].func;
            runtime_error("TypeError: %s() got an unexpected keyword argument '%s'",
                          fn->name ? fn->name->chars : "function", name);
            return false;
        }
        default:
            runtime_error("SystemError: unknown helper %d in the bytecode", kind);
            return false;
        }
        if (key_error_) /* a __hash__ or __eq__ raised inside the table (ZEN_KEY_CHECK) */
        {
            key_error_ = false;
            return !(had_error_ || !is_nil(pending_exception_));
        }
        return true;
    }
