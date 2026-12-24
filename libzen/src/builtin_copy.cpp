/*
** builtin_copy.cpp: the copy module: copy(x) and deepcopy(x, memo=None). The rules are those of Lib/copy.py
** of CPython 3.12 (deepcopy, _reconstruct, _keep_alive), with a stack of its own instead of recursion, so the depth of
** the data is limited by memory only. Script code (hooks, __hash__, __eq__) may run between any two steps and may
** collect or change what is being copied: everything the walk holds is in lists the collector sees, and nothing is
** kept in a C++ pointer over a call.
*/
#include "module.h"
#include "vm.h"
#include "memory.h"
#include "native_args.h"

namespace zen
{
    namespace
    {
        bool is_atomic(Value v)
        {
            if (v.type != VAL_OBJ)
                return true;
            switch (v.as.obj->type)
            {
            case OBJ_STRING:
            case OBJ_FUNC:
            case OBJ_NATIVE:
            case OBJ_CLOSURE:
            case OBJ_CLASS:
            case OBJ_RANGE:
            case OBJ_STRUCT_DEF:
            case OBJ_NATIVE_STRUCT_DEF:
                return true;
            default:
                return false;
            }
        }

        bool cannot_copy(VM *vm, Value v)
        {
            vm->runtime_error("TypeError: cannot pickle '%s' object",
                              is_map(v) && as_map(v)->is_module ? "module" : zen_type_name(v));
            return false;
        }

        /* An instance that is its fields and nothing else: no C++ object behind it, none the class would free. The exceptions
        ** have a constructor in C++ that leaves none. */
        bool plain_instance(const ObjInstance *inst)
        {
            if (inst->native_data || inst->klass->persistent || !inst->klass->constructable)
                return false;
            for (const ObjClass *k = inst->klass; k; k = k->parent)
                if (k->native_dtor)
                    return false;
            return true;
        }

        bool set_field(VM *vm, Value inst, int32_t i, Value v)
        {
            ObjInstance *dst = as_instance(inst);
            if (i >= dst->num_fields) /* the class got this field after dst was made */
                return vm->instance_set_attr(inst, dst->klass->field_names[i], native_shared(v)) > 0;
            dst->fields[i] = native_shared(v);
            if (is_obj(v))
                gc_write_barrier(&vm->get_gc(), (Obj *)dst, v.as.obj);
            return true;
        }

        /* The value of field i that a copy needs: false when the instance has none of its own. A value that is the very
        ** object the class body gave stays shared, as a class attribute does in Python. */
        bool own_field(const ObjInstance *src, int32_t i, Value *out)
        {
            const Value v = src->fields[i];
            if (is_missing_field(v))
                return false;
            const ObjClass *k = src->klass;
            if (is_obj(v) && i < k->num_field_defaults && is_obj(k->field_defaults[i]) &&
                k->field_defaults[i].as.obj == v.as.obj)
                return false;
            *out = v;
            return true;
        }

        /* An exception's traceback is about the raise, not about the object. */
        bool is_traceback(const ObjInstance *exc, int32_t i)
        {
            return strcmp(exc->klass->field_names[i]->chars, "__traceback__") == 0;
        }

        /* =========================================================
        ** the walk
        ** ========================================================= */

        enum Kind
        {
            K_LIST,
            K_SET,
            K_DICT,
            K_INSTANCE,
            K_METHOD,
            K_REDUCE
        };

        /* One object being copied: these slots in the `stack` list. */
        enum FrameSlot
        {
            F_SRC,
            F_DST,
            F_A,    /* list, set: what is walked; dict: the value while its key is copied; reduce: the tuple */
            F_B,    /* dict: the key; instance: is it an exception; reduce: the arguments, then the iterator */
            F_POS,
            F_STEP, /* the phase */
            F_KIND,
            F_SIZE  /* dict: its size at the start */
        };
        const int kFrame = 8;

        enum RootSlot
        {
            R_STACK,
            R_MEMO, /* None: a shallow copy */
            R_KEEP, /* memo[id(memo)]: the sources, so no address in the memo is used again */
            R_CUR,  /* the object enter() is looking at */
            R_RET,  /* the last finished copy */
            R_CLASS,
            R_COUNT
        };

        enum Hook
        {
            H_DEEPCOPY = 1,
            H_REDUCE_EX = 2,
            H_REDUCE = 4,
            H_GETSTATE = 8,
            H_SETSTATE = 16
        };

        enum Entered
        {
            FAILED = -1,
            DONE = 0,   /* the copy is in R_RET */
            PUSHED = 1, /* a new frame makes it */
        };

        class Walk
        {
        public:
            explicit Walk(VM *vm) : vm_(vm), gc_(&vm->get_gc()), roots_(vm, R_COUNT) {}

            /* memo: a dict, or None for a new one; deep = false copies one level, for copy.copy of an object with
            ** __reduce__ or __getstate__. */
            bool run(Value x, Value memo, bool deep)
            {
                if (!roots_.ok())
                    return false;
                deep_ = deep;
                roots_[R_CUR] = x;
                roots_[R_STACK] = val_obj((Obj *)new_array(gc_));
                if (deep && !open_memo(memo))
                    return false;
                Entered e = deep ? enter(x) : enter_instance(x);
                while (e != FAILED)
                {
                    ObjArray *st = stack();
                    if (st->end == st->data)
                        return true;
                    /* DONE here: the top frame's child is in R_RET, or it has just been pushed (step 0) */
                    e = step();
                    if (e == DONE)
                    {
                        roots_[R_RET] = frame()[F_DST];
                        st = stack();
                        st->end -= kFrame;
                    }
                }
                return false;
            }

            Value result() { return roots_[R_RET]; }

        private:
            ObjArray *stack() { return as_array(roots_[R_STACK]); }
            Value *frame() { return stack()->end - kFrame; }

            static Value key_of(const Obj *o) { return val_int((int64_t)(uintptr_t)o); }

            bool failed() const { return vm_->had_error(); }

            bool open_memo(Value memo)
            {
                if (is_nil(memo))
                    memo = val_obj((Obj *)new_map(gc_));
                else if (!is_map(memo) || as_map(memo)->is_module)
                {
                    vm_->runtime_error("AttributeError: '%s' object has no attribute 'get'", zen_type_name(memo));
                    return false;
                }
                roots_[R_MEMO] = memo;
                bool found = false;
                const Value keep = map_get(as_map(memo), key_of(memo.as.obj), &found);
                if (found && is_array(keep))
                    roots_[R_KEEP] = keep;
                return true;
            }

            /* memo[id(src)] = dst. Both are rooted. */
            bool remember(Value src, Value dst)
            {
                if (!deep_)
                    return true;
                if (gc_->bytes_allocated > gc_->next_gc && gc_->pause_depth == 0)
                    vm_->gc_poll();
                if (is_nil(roots_[R_KEEP]))
                {
                    roots_[R_KEEP] = val_obj((Obj *)new_array(gc_));
                    map_set(gc_, as_map(roots_[R_MEMO]), key_of(roots_[R_MEMO].as.obj), roots_[R_KEEP]);
                }
                map_set(gc_, as_map(roots_[R_MEMO]), key_of(src.as.obj), dst);
                array_push(gc_, as_array(roots_[R_KEEP]), src);
                return !failed(); /* a collection may have found the memory limit passed */
            }

            /* src is rooted. The new frame, or nullptr with the error set. */
            Value *push(Value src, Kind kind)
            {
                ObjArray *st = stack();
                if (st->cap_end - st->end < kFrame)
                {
                    const int32_t cap = arr_capacity(st);
                    if (cap > INT32_MAX / 2 - kFrame)
                    {
                        vm_->runtime_error("RecursionError: maximum recursion depth exceeded");
                        return nullptr;
                    }
                    array_reserve(gc_, st, cap ? cap * 2 : 8 * kFrame);
                }
                Value *f = st->end;
                for (int i = 0; i < kFrame; i++)
                    f[i] = val_nil();
                f[F_SRC] = src;
                f[F_POS] = val_int(0);
                f[F_STEP] = val_int(0);
                f[F_KIND] = val_int(kind);
                st->end += kFrame;
                return f;
            }

            /* A copy that is not walked: a leaf, or what a hook gave. */
            Entered done(Value v)
            {
                roots_[R_RET] = native_shared(v);
                return DONE;
            }

            /* deepcopy(v): see Entered. The caller's frame holds v, or R_CUR does. */
            Entered enter(Value v)
            {
                if (!deep_ || is_atomic(v))
                    return done(v);
                bool found = false;
                const Value seen = map_get(as_map(roots_[R_MEMO]), key_of(v.as.obj), &found);
                if (found)
                    return done(seen);
                roots_[R_CUR] = v;
                switch (v.as.obj->type)
                {
                case OBJ_ARRAY:
                {
                    Value *f = push(v, K_LIST);
                    if (!f)
                        return FAILED;
                    ObjArray *y = new_array(gc_);
                    f[F_DST] = val_obj((Obj *)y);
                    f[F_A] = v;
                    if (arr_count(as_array(v)))
                        array_reserve(gc_, y, arr_count(as_array(v)));
                    return remember(v, val_obj((Obj *)y)) ? PUSHED : FAILED;
                }
                case OBJ_MAP:
                {
                    if (as_map(v)->is_module)
                        break;
                    Value *f = push(v, K_DICT);
                    if (!f)
                        return FAILED;
                    ObjMap *y = new_map(gc_);
                    f[F_DST] = val_obj((Obj *)y);
                    f[F_SIZE] = val_int(as_map(v)->count);
                    map_reserve(gc_, y, as_map(v)->count);
                    return remember(v, val_obj((Obj *)y)) ? PUSHED : FAILED;
                }
                case OBJ_SET:
                {
                    Value *f = push(v, K_SET);
                    if (!f)
                        return FAILED;
                    /* CPython copies the list of the items too, so a hook may change the set */
                    const ObjSet *x = as_set(v);
                    ObjArray *items = x->count ? new_array_inline(gc_, x->count) : new_array(gc_);
                    for (int32_t i = 0; i < x->capacity; i++)
                        if (x->nodes[i].hash != 0xFFFFFFFFu)
                            array_push(gc_, items, x->nodes[i].key);
                    f[F_A] = val_obj((Obj *)items);
                    f[F_DST] = val_obj((Obj *)new_set(gc_));
                    return remember(v, f[F_DST]) ? PUSHED : FAILED;
                }
                case OBJ_BUFFER:
                {
                    done(copy_buffer(vm_, as_buffer(v)));
                    return remember(v, roots_[R_RET]) ? DONE : FAILED;
                }
                case OBJ_BOUND_METHOD:
                    return push(v, K_METHOD) ? PUSHED : FAILED;
                case OBJ_INSTANCE:
                    return enter_instance(v);
                default:
                    break;
                }
                cannot_copy(vm_, v);
                return FAILED;
            }

            unsigned hooks_of(Value v)
            {
                Obj *klass = (Obj *)as_instance(v)->klass;
                if (is_obj(roots_[R_CLASS]) && roots_[R_CLASS].as.obj == klass)
                    return hooks_;
                static const struct
                {
                    const char *name;
                    unsigned bit;
                } kHooks[] = {{"__deepcopy__", H_DEEPCOPY}, {"__reduce_ex__", H_REDUCE_EX}, {"__reduce__", H_REDUCE},
                              {"__getstate__", H_GETSTATE}, {"__setstate__", H_SETSTATE}};
                hooks_ = 0;
                Value fn;
                for (const auto &h : kHooks)
                    if (vm_->find_instance_method(v, h.name, &fn))
                        hooks_ |= h.bit;
                roots_[R_CLASS] = val_obj(klass);
                return hooks_;
            }

        public:
            /* v.name(args): false with the error set */
            static bool call_hook(VM *vm, Value v, const char *name, Value *args, int nargs, Value *out)
            {
                Value fn;
                if (!vm->find_instance_method(v, name, &fn))
                {
                    vm->runtime_error("AttributeError: '%s' object has no attribute '%s'", zen_type_name(v), name);
                    return false;
                }
                const Value r = vm->call_method(v, fn, args, nargs);
                if (vm->had_error())
                    return false;
                *out = r;
                return true;
            }

            static Value copy_buffer(VM *vm, const ObjBuffer *x)
            {
                ObjBuffer *y = new_buffer(&vm->get_gc(), x->btype, x->count);
                if (x->count)
                    memcpy(y->data, x->data, (size_t)x->count * (size_t)buffer_elem_size[x->btype]);
                return val_obj((Obj *)y);
            }

        private:
            /* v is in R_CUR. */
            Entered enter_instance(Value v)
            {
                const unsigned hooks = hooks_of(v);
                Value r = val_nil();
                if (deep_ && (hooks & H_DEEPCOPY))
                {
                    Value arg = roots_[R_MEMO];
                    if (!call_hook(vm_, v, "__deepcopy__", &arg, 1, &r))
                        return FAILED;
                    done(r);
                    const bool itself = is_obj(r) && r.as.obj == v.as.obj;
                    return itself || remember(v, roots_[R_RET]) ? DONE : FAILED;
                }
                if (hooks & (H_REDUCE_EX | H_REDUCE))
                {
                    Value protocol = val_int(4);
                    const bool ex = (hooks & H_REDUCE_EX) != 0;
                    if (!call_hook(vm_, v, ex ? "__reduce_ex__" : "__reduce__", &protocol, ex ? 1 : 0, &r))
                        return FAILED;
                    if (is_string(r))
                        return done(v);
                    const int n = is_array(r) ? arr_count(as_array(r)) : 0;
                    if (n < 2 || n > 5 || !is_array(as_array(r)->data[1]))
                    {
                        vm_->runtime_error(n < 2 || n > 5
                                               ? "TypeError: %s must return a string or a tuple of two to five items"
                                               : "TypeError: the second item of what %s returns must be a tuple",
                                           ex ? "__reduce_ex__" : "__reduce__");
                        return FAILED;
                    }
                    roots_[R_RET] = r;
                    Value *f = push(v, K_REDUCE);
                    if (!f)
                        return FAILED;
                    f[F_A] = r;
                    return PUSHED;
                }
                if (!plain_instance(as_instance(v)))
                {
                    cannot_copy(vm_, v);
                    return FAILED;
                }
                if (!(hooks & (H_GETSTATE | H_SETSTATE)))
                {
                    Value *f = push(v, K_INSTANCE);
                    if (!f)
                        return FAILED;
                    f[F_DST] = val_obj((Obj *)new_instance(gc_, as_instance(v)->klass));
                    f[F_B] = val_bool(vm_->is_exception_instance(v));
                    return remember(v, f[F_DST]) ? PUSHED : FAILED;
                }
                /* the state goes through a dict: [class, [], state], with the object already made */
                if (hooks & H_GETSTATE)
                {
                    if (!call_hook(vm_, v, "__getstate__", nullptr, 0, &r))
                        return FAILED;
                    roots_[R_RET] = r;
                }
                else
                    roots_[R_RET] = fields_dict(v);
                Value *f = push(v, K_REDUCE);
                if (!f)
                    return FAILED;
                ObjArray *made = new_array_inline(gc_, 3);
                f[F_A] = val_obj((Obj *)made);
                array_push(gc_, made, val_nil());
                array_push(gc_, made, val_nil());
                array_push(gc_, made, native_shared(roots_[R_RET]));
                f[F_DST] = val_obj((Obj *)new_instance(gc_, as_instance(v)->klass));
                f[F_STEP] = val_int(P_STATE);
                return remember(v, f[F_DST]) ? PUSHED : FAILED;
            }

            /* The instance's fields as a dict, None when it has none (object.__getstate__). Not rooted. */
            Value fields_dict(Value v)
            {
                const ObjInstance *src = as_instance(v);
                const bool exc = vm_->is_exception_instance(v);
                Value out = val_nil();
                gc_pause(gc_);
                for (int32_t i = 0; i < src->num_fields; i++)
                {
                    Value x;
                    if (!own_field(src, i, &x) || (exc && is_traceback(src, i)))
                        continue;
                    if (is_nil(out))
                        out = val_obj((Obj *)new_map(gc_));
                    map_set(gc_, as_map(out), val_obj((Obj *)src->klass->field_names[i]), x);
                }
                gc_resume(gc_);
                return out;
            }

            /* ---- one frame goes on until it needs a child (PUSHED) or its copy is whole (DONE) ---- */

            Entered step()
            {
                switch ((Kind)frame()[F_KIND].as.integer)
                {
                case K_LIST:
                case K_SET:
                    return step_items();
                case K_DICT:
                    return step_dict();
                case K_INSTANCE:
                    return step_instance();
                case K_METHOD:
                    return step_method();
                case K_REDUCE:
                    return step_reduce();
                }
                return FAILED;
            }

            /* F_STEP 1: item F_POS has been copied, to R_RET */
            Entered step_items()
            {
                Value *f = frame();
                const bool set = f[F_KIND].as.integer == K_SET;
                bool ready = f[F_STEP].as.integer == 1;
                int64_t i = f[F_POS].as.integer;
                f[F_STEP] = val_int(1);
                for (;;)
                {
                    const ObjArray *x = as_array(f[F_A]);
                    Value v;
                    if (ready)
                        v = roots_[R_RET];
                    else if (i >= arr_count(x))
                        return DONE;
                    else if (!is_atomic(x->data[i]))
                    {
                        f[F_POS] = val_int(i);
                        const Entered e = enter(x->data[i]);
                        if (e != DONE)
                            return e;
                        f = frame();
                        v = roots_[R_RET];
                    }
                    else
                        v = x->data[i];
                    ready = false;
                    if (set)
                    {
                        set_add(gc_, as_set(f[F_DST]), v);
                        if (key_failed())
                            return FAILED;
                        f = frame();
                    }
                    else
                        array_push(gc_, as_array(f[F_DST]), v);
                    i++;
                }
            }

            /* a __hash__ or __eq__ that raised inside a dict or set operation */
            bool key_failed()
            {
                vm_->key_error_ = false;
                return failed();
            }

            /* y[deepcopy(key)] = deepcopy(value): the value first. F_STEP 1: R_RET is the value; 2: it is the key. */
            Entered step_dict()
            {
                for (;;)
                {
                    Value *f = frame();
                    int64_t phase = f[F_STEP].as.integer;
                    if (phase == 0)
                    {
                        const ObjMap *x = as_map(f[F_SRC]);
                        if (x->count != f[F_SIZE].as.integer)
                        {
                            vm_->runtime_error("RuntimeError: dictionary changed size during iteration");
                            return FAILED;
                        }
                        int64_t i = f[F_POS].as.integer;
                        while (i < x->capacity && x->nodes[i].hash == 0xFFFFFFFFu)
                            i++;
                        if (i >= x->capacity)
                            return DONE;
                        f[F_POS] = val_int(i + 1);
                        f[F_B] = x->nodes[i].key;
                        const Value v = x->nodes[i].value;
                        f[F_STEP] = val_int(1);
                        if (is_atomic(v))
                            f[F_A] = v;
                        else
                        {
                            const Entered e = enter(v);
                            if (e != DONE)
                                return e;
                            f = frame();
                            f[F_A] = roots_[R_RET];
                        }
                    }
                    else if (phase == 1)
                        f[F_A] = roots_[R_RET];
                    if (phase != 2)
                    {
                        f[F_STEP] = val_int(2);
                        if (is_atomic(f[F_B]))
                            roots_[R_RET] = f[F_B];
                        else
                        {
                            const Entered e = enter(f[F_B]);
                            if (e != DONE)
                                return e;
                            f = frame();
                        }
                    }
                    map_set(gc_, as_map(f[F_DST]), roots_[R_RET], native_shared(f[F_A]));
                    if (key_failed())
                        return FAILED;
                    frame()[F_STEP] = val_int(0);
                }
            }

            Entered step_instance()
            {
                Value *f = frame();
                int64_t i = f[F_POS].as.integer;
                if (f[F_STEP].as.integer == 1)
                {
                    if (!set_field(vm_, f[F_DST], (int32_t)i, roots_[R_RET]))
                        return FAILED;
                    i++;
                }
                f[F_STEP] = val_int(1);
                for (;; i++)
                {
                    const ObjInstance *x = as_instance(f[F_SRC]);
                    if (i >= x->num_fields)
                        return DONE;
                    Value v;
                    if (!own_field(x, (int32_t)i, &v))
                        continue;
                    if (f[F_B].as.boolean && is_traceback(x, (int32_t)i))
                        continue;
                    if (!is_atomic(v))
                    {
                        f[F_POS] = val_int(i);
                        const Entered e = enter(v);
                        if (e != DONE)
                            return e;
                        f = frame();
                        v = roots_[R_RET];
                    }
                    if (!set_field(vm_, f[F_DST], (int32_t)i, v))
                        return FAILED;
                }
            }

            /* a bound method: the same function on the copy of its object */
            Entered step_method()
            {
                Value *f = frame();
                const ObjBoundMethod *x = as_bound_method(f[F_SRC]);
                if (f[F_STEP].as.integer == 0)
                {
                    f[F_STEP] = val_int(1);
                    const Entered e = enter(x->receiver);
                    if (e != DONE)
                        return e;
                    f = frame();
                    x = as_bound_method(f[F_SRC]);
                }
                f[F_DST] = val_obj((Obj *)new_bound_method(gc_, roots_[R_RET], x->method));
                return remember(f[F_SRC], f[F_DST]) ? DONE : FAILED;
            }

            enum Phase /* of K_REDUCE; each P_x_READY has the copy of x in R_RET */
            {
                P_ARGS,
                P_ARGS_READY,
                P_STATE,
                P_STATE_READY,
                P_ITEMS,
                P_ITEM_NEXT,
                P_ITEM_READY,
                P_PAIRS,
                P_PAIR_NEXT,
                P_PAIR_READY
            };

            /* copy._reconstruct(x, memo, *rv) */
            Entered step_reduce()
            {
                for (;;)
                {
                    Value *f = frame();
                    const ObjArray *rv = as_array(f[F_A]);
                    const int n = arr_count(rv);
                    const int phase = (int)f[F_STEP].as.integer;
                    if (n < 2) /* a hook has changed the list it returned */
                    {
                        vm_->runtime_error("RuntimeError: the result of __reduce__ changed while it was used");
                        return FAILED;
                    }
                    switch (phase)
                    {
                    case P_ARGS:
                    case P_STATE:
                    {
                        const Value v = phase == P_ARGS ? rv->data[1] : n > 2 ? rv->data[2] : val_nil();
                        if (phase == P_STATE && is_nil(v))
                        {
                            f[F_STEP] = val_int(P_ITEMS);
                            break;
                        }
                        f[F_STEP] = val_int(phase + 1);
                        const Entered e = enter(v);
                        if (e != DONE)
                            return e;
                        break;
                    }
                    case P_ARGS_READY:
                    {
                        /* the call gets a list of its own: a native may write its first argument back */
                        if (!is_array(roots_[R_RET]))
                            return cannot_copy(vm_, f[F_SRC]) ? DONE : FAILED;
                        const ObjArray *given = as_array(roots_[R_RET]);
                        const int count = arr_count(given);
                        ObjArray *call = count ? new_array_inline(gc_, count) : new_array(gc_);
                        for (int i = 0; i < count; i++)
                            array_push_no_grow(gc_, call, given->data[i]);
                        f[F_B] = val_obj((Obj *)call);
                        const Value made = vm_->call_fn(rv->data[0], call->data, count);
                        if (failed())
                            return FAILED;
                        f = frame();
                        f[F_DST] = native_shared(made);
                        f[F_STEP] = val_int(P_STATE);
                        if (!remember(f[F_SRC], f[F_DST]))
                            return FAILED;
                        break;
                    }
                    case P_STATE_READY:
                        f[F_STEP] = val_int(P_ITEMS);
                        if (!set_state(f[F_DST], roots_[R_RET]))
                            return FAILED;
                        break;
                    case P_ITEMS:
                    case P_PAIRS:
                    {
                        const int at = phase == P_ITEMS ? 3 : 4;
                        const Value it = n > at ? rv->data[at] : val_nil();
                        if (is_nil(it))
                        {
                            if (phase == P_PAIRS)
                                return DONE;
                            f[F_STEP] = val_int(P_PAIRS);
                            break;
                        }
                        f[F_B] = it;
                        f[F_POS] = val_int(0);
                        f[F_STEP] = val_int(phase + 1);
                        break;
                    }
                    case P_ITEM_NEXT:
                    case P_PAIR_NEXT:
                    {
                        const int r = vm_->iter_step(&f[F_B], &f[F_POS], &roots_[R_CUR]);
                        if (r < 0 || failed())
                            return FAILED;
                        if (r == 2)
                            break;
                        f = frame();
                        if (r == 0)
                        {
                            if (phase == P_PAIR_NEXT)
                                return DONE;
                            f[F_STEP] = val_int(P_PAIRS);
                            break;
                        }
                        f[F_STEP] = val_int(phase + 1);
                        const Entered e = enter(roots_[R_CUR]);
                        if (e != DONE)
                            return e;
                        break;
                    }
                    case P_ITEM_READY:
                        f[F_STEP] = val_int(P_ITEM_NEXT);
                        if (is_array(f[F_DST]))
                            array_push(gc_, as_array(f[F_DST]), roots_[R_RET]);
                        else
                        {
                            Value arg = roots_[R_RET], unused;
                            if (!call_hook(vm_, f[F_DST], "append", &arg, 1, &unused))
                                return FAILED;
                        }
                        break;
                    case P_PAIR_READY:
                    {
                        f[F_STEP] = val_int(P_PAIR_NEXT);
                        const Value pair = roots_[R_RET];
                        if (!is_array(pair) || arr_count(as_array(pair)) != 2)
                        {
                            vm_->runtime_error("TypeError: the last item of what __reduce__ returns must give (key, value) pairs");
                            return FAILED;
                        }
                        Value kv[2] = {as_array(pair)->data[0], as_array(pair)->data[1]};
                        Value unused;
                        if (is_map(f[F_DST]))
                        {
                            map_set(gc_, as_map(f[F_DST]), kv[0], native_shared(kv[1]));
                            if (key_failed())
                                return FAILED;
                        }
                        else if (!call_hook(vm_, f[F_DST], "__setitem__", kv, 2, &unused))
                            return FAILED;
                        break;
                    }
                    default:
                        return FAILED;
                    }
                }
            }

            /* y.__setstate__(state), or y.__dict__.update(state). Both are rooted. */
            bool set_state(Value y, Value state)
            {
                Value fn;
                if (vm_->find_instance_method(y, "__setstate__", &fn))
                {
                    vm_->call_method(y, fn, &state, 1);
                    return !failed();
                }
                Value parts[2] = {state, val_nil()};
                if (is_array(state) && arr_count(as_array(state)) == 2)
                {
                    parts[0] = as_array(state)->data[0];
                    parts[1] = as_array(state)->data[1];
                }
                for (const Value part : parts)
                {
                    if (is_nil(part))
                        continue;
                    if (!is_map(part) || !is_instance(y))
                    {
                        vm_->runtime_error("TypeError: cannot set the state of a '%s' object from a '%s'", zen_type_name(y),
                                           zen_type_name(part));
                        return false;
                    }
                    for (int32_t i = 0; i < as_map(part)->capacity; i++)
                    {
                        const MapNode node = as_map(part)->nodes[i];
                        if (node.hash == 0xFFFFFFFFu)
                            continue;
                        if (!is_string(node.key))
                        {
                            vm_->runtime_error("TypeError: attribute name must be string, not '%s'", zen_type_name(node.key));
                            return false;
                        }
                        if (vm_->instance_set_attr(y, as_string(node.key), native_shared(node.value)) < 0 || failed())
                            return false;
                    }
                }
                return true;
            }

            VM *vm_;
            GC *gc_;
            NativeRoots roots_;
            unsigned hooks_ = 0;
            bool deep_ = true;
        };

        /* =========================================================
        ** the module
        ** ========================================================= */

        int nat_deepcopy(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"deepcopy", {"x", "memo", "_nil"}, 3, 1, ARGS_DEF, 0};
            Value v[3];
            bool given[3];
            if (!native_bind(vm, sig, args, nargs, v, given))
                return -1;
            if (is_atomic(v[0]))
            {
                args[0] = v[0];
                return 1;
            }
            Walk walk(vm);
            if (!walk.run(v[0], v[1], true))
                return -1;
            args[0] = walk.result();
            return 1;
        }

        int nat_copy(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"copy", {"x"}, 1, 1, ARGS_DEF, 0};
            Value x;
            bool given;
            if (!native_bind(vm, sig, args, nargs, &x, &given))
                return -1;
            GC *gc = &vm->get_gc();
            if (is_atomic(x) || is_bound_method(x))
                args[0] = x;
            else if (is_array(x))
            {
                NativeRoots roots(vm, 2);
                if (!roots.ok())
                    return -1;
                roots[0] = x;
                roots[1] = val_obj((Obj *)new_array(gc));
                array_reserve(gc, as_array(roots[1]), arr_count(as_array(x)));
                for (int32_t i = 0; i < arr_count(as_array(x)); i++)
                    array_push_no_grow(gc, as_array(roots[1]), as_array(x)->data[i]);
                args[0] = roots[1];
            }
            else if (is_buffer(x))
                args[0] = Walk::copy_buffer(vm, as_buffer(x));
            else if (is_set(x) || (is_map(x) && !as_map(x)->is_module))
            {
                /* as dict.copy() and set.copy() of the VM: the keys are hashed again */
                NativeRoots roots(vm, 2);
                if (!roots.ok())
                    return -1;
                roots[0] = x;
                roots[1] = val_obj(is_map(x) ? (Obj *)new_map(gc) : (Obj *)new_set(gc));
                if (is_map(x))
                {
                    map_reserve(gc, as_map(roots[1]), as_map(x)->count);
                    for (int32_t i = 0; i < as_map(x)->capacity; i++)
                    {
                        const MapNode node = as_map(x)->nodes[i];
                        if (node.hash != 0xFFFFFFFFu)
                            map_set(gc, as_map(roots[1]), node.key, node.value);
                        if (vm->had_error())
                            break;
                    }
                }
                else
                    for (int32_t i = 0; i < as_set(x)->capacity; i++)
                    {
                        const SetNode node = as_set(x)->nodes[i];
                        if (node.hash != 0xFFFFFFFFu)
                            set_add(gc, as_set(roots[1]), node.key);
                        if (vm->had_error())
                            break;
                    }
                vm->key_error_ = false;
                if (vm->had_error())
                    return -1;
                args[0] = roots[1];
            }
            else if (is_instance(x))
            {
                Value fn;
                if (vm->find_instance_method(x, "__copy__", &fn))
                {
                    const Value r = vm->call_method(x, fn, nullptr, 0);
                    if (vm->had_error())
                        return -1;
                    args[0] = r;
                    return 1;
                }
                Walk walk(vm);
                if (!walk.run(x, val_nil(), false))
                    return -1;
                args[0] = walk.result();
            }
            else
            {
                cannot_copy(vm, x);
                return -1;
            }
            return 1;
        }

        const char kErrorName[] = "__zen_copy_state";
        thread_local int state_hint = -1;

        void copy_init(VM *vm)
        {
            ObjArray *state = native_state(vm, kErrorName, 1, state_hint);
            if (!state)
            {
                GC *gc = &vm->get_gc();
                gc_pause(gc);
                VM::ClassBuilder b = vm->def_class("Error");
                b.parent("Exception").field("args").field("__traceback__");
                state = new_array_inline(gc, 1);
                array_push(gc, state, val_obj((Obj *)b.end(false)));
                vm->def_global(kErrorName, val_obj((Obj *)state));
                gc_resume(gc);
            }
            vm->module_define("Error", state->data[0]);
            vm->module_define("error", state->data[0]);
        }

        const NativeReg copy_functions[] = {
            {"copy", nat_copy, -1, ZEN_NATIVE_GC_SAFE},
            {"deepcopy", nat_deepcopy, -1, ZEN_NATIVE_GC_SAFE},
        };
    } /* namespace */

    extern const NativeLib zen_lib_copy = {
        "copy",
        copy_functions,
        (int)(sizeof(copy_functions) / sizeof(copy_functions[0])),
        nullptr,
        0,
        copy_init,
    };

} /* namespace zen */
