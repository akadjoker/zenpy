#ifndef ZEN_NATIVE_ARGS_H
#define ZEN_NATIVE_ARGS_H

/* What the native modules share: arguments by position and name with CPython's messages, bytes as str or Uint8Array,
** a module's hidden state, roots. */

#include <cstdint>
#include <cstring>
#include "text_internal.h"

namespace zen
{
    /* How the messages about a function's arguments are worded. */
    enum NativeStyle : uint8_t
    {
        ARGS_DEF, /* a Python def: "f() missing 1 required positional argument: 'x'" */
        ARGS_C,   /* a C function with keywords: "f() missing required argument 'x' (pos 1)" */
    };

    struct NativeSignature
    {
        static constexpr int kMax = 4;
        const char *name;
        const char *params[kMax];
        int count;
        int required;
        NativeStyle style;
        int positional; /* 0: all of them; else the rest are keyword-only */
    };

    /* out[i] and given[i] for each parameter; false with the TypeError set. */
    inline bool native_bind(VM *vm, const NativeSignature &sig, const Value *args, int nargs, Value *out, bool *given)
    {
        const ObjMap *kw = vm->kwargs();
        const int most = sig.positional ? sig.positional : sig.count;
        const int named = kw ? kw->count : 0;
        for (int i = 0; i < sig.count; i++)
        {
            given[i] = i < nargs && i < most;
            out[i] = given[i] ? args[i] : val_nil();
        }
        if (sig.style == ARGS_DEF ? nargs > most : (nargs > most || nargs + named > sig.count))
        {
            if (sig.style == ARGS_DEF && sig.required == most)
                vm->runtime_error("TypeError: %s() takes %d positional argument%s but %d were given", sig.name, most,
                                  most == 1 ? "" : "s", nargs);
            else if (sig.style == ARGS_DEF)
                vm->runtime_error("TypeError: %s() takes from %d to %d positional arguments but %d were given", sig.name,
                                  sig.required, most, nargs);
            else
                vm->runtime_error("TypeError: %s() takes at most %d %sargument%s (%d given)", sig.name, most,
                                  sig.positional ? "positional " : "", most == 1 ? "" : "s", nargs > most ? nargs : nargs + named);
            return false;
        }
        for (int32_t i = 0; kw && i < kw->capacity; i++)
        {
            if (kw->nodes[i].hash == 0xFFFFFFFFu)
                continue;
            const Value key = kw->nodes[i].key;
            const char *shown = is_string(key) ? as_string(key)->chars : "?";
            int at = -1;
            for (int k = 0; k < sig.count && is_string(key); k++)
                if (strcmp(sig.params[k], shown) == 0)
                    at = k;
            if (at < 0)
            {
                if (sig.style == ARGS_DEF)
                    vm->runtime_error("TypeError: %s() got an unexpected keyword argument '%s'", sig.name, shown);
                else
                    vm->runtime_error("TypeError: '%s' is an invalid keyword argument for %s()", shown, sig.name);
                return false;
            }
            if (given[at])
            {
                vm->runtime_error("TypeError: %s() got multiple values for argument '%s'", sig.name, shown);
                return false;
            }
            out[at] = kw->nodes[i].value;
            given[at] = true;
        }
        for (int i = 0; i < sig.required; i++)
            if (!given[i])
            {
                if (sig.style == ARGS_DEF)
                    vm->runtime_error("TypeError: %s() missing 1 required positional argument: '%s'", sig.name, sig.params[i]);
                else
                    vm->runtime_error("TypeError: %s() missing required argument '%s' (pos %d)", sig.name, sig.params[i], i + 1);
                return false;
            }
        return true;
    }

    /* A method takes between least and most arguments (self not counted); `shown` is "deque.append". */
    inline bool native_count(VM *vm, const char *shown, int nargs, int least, int most)
    {
        if (nargs >= least && nargs <= most)
            return true;
        if (most == 0)
            vm->runtime_error("TypeError: %s() takes no arguments (%d given)", shown, nargs);
        else if (least == most && most == 1)
            vm->runtime_error("TypeError: %s() takes exactly one argument (%d given)", shown, nargs);
        else if (least == most)
            vm->runtime_error("TypeError: %s() takes exactly %d arguments (%d given)", shown, most, nargs);
        else if (nargs < least)
            vm->runtime_error("TypeError: %s expected at least %d argument%s, got %d", shown, least, least == 1 ? "" : "s", nargs);
        else
            vm->runtime_error("TypeError: %s expected at most %d argument%s, got %d", shown, most, most == 1 ? "" : "s", nargs);
        return false;
    }

    inline bool native_int(VM *vm, Value v, int64_t *out)
    {
        if (is_int(v))
            *out = v.as.integer;
        else if (is_bool(v))
            *out = v.as.boolean ? 1 : 0;
        else
        {
            vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(v));
            return false;
        }
        return true;
    }

    /* The bytes of a str (it holds any byte) or of a Uint8Array; false, with no error set, for anything else.
    ** They stay valid until something allocates or runs script code. */
    inline bool native_bytes(Value v, const uint8_t **data, size_t *size)
    {
        if (is_string(v))
        {
            *data = (const uint8_t *)as_string(v)->chars;
            *size = (size_t)as_string(v)->length;
            return true;
        }
        if (is_buffer(v) && as_buffer(v)->btype == BUF_UINT8)
        {
            *data = as_buffer(v)->data;
            *size = (size_t)as_buffer(v)->count;
            return true;
        }
        return false;
    }

    /* A string kept in an object: `s += x` must copy it, not grow it in place. */
    inline Value native_shared(Value v)
    {
        if (is_string(v))
            v.as.obj->flags |= OBJ_FLAG_SHARED;
        return v;
    }

    /* A module's own classes: a list in a hidden global, one per VM. `hint` (thread_local, -1 at first) is where the
    ** global was last time, checked by name. nullptr when it is not there. */
    inline ObjArray *native_state(VM *vm, const char *name, int count, int &hint)
    {
        const char *there = hint >= 0 && hint < vm->num_globals() ? vm->global_name(hint) : nullptr;
        if (!there || strcmp(there, name) != 0)
            hint = vm->find_global(name);
        const Value v = hint >= 0 ? vm->get_global(hint) : val_nil();
        return is_array(v) && arr_count(as_array(v)) == count ? as_array(v) : nullptr;
    }

    /* Slots the collector sees, for as long as the scope lives. collect() called by a script frees what is not rooted
    ** even while the collector is paused, so a native that runs script code needs them with or without GC_SAFE. A
    ** native called from C++ (an operator, a step of a `for`) does not get its roots dropped by the VM: this does it. */
    class NativeRoots
    {
    public:
        NativeRoots(VM *vm, int n) : fiber_(vm->current_fiber()), top_(fiber_->stack_top)
        {
            for (int i = 0; i < n; i++)
                if (Value *slot = vm->root(val_nil()))
                {
                    if (i == 0)
                        slots_ = slot;
                }
                else
                {
                    slots_ = nullptr;
                    break;
                }
        }
        ~NativeRoots() { fiber_->stack_top = top_; }
        NativeRoots(const NativeRoots &) = delete;
        NativeRoots &operator=(const NativeRoots &) = delete;
        bool ok() const { return slots_ != nullptr; } /* false: the fiber's stack is full, the error is set */
        Value &operator[](int i) { return slots_[i]; }
        Value *slots() { return slots_; }

    private:
        ObjFiber *fiber_;
        Value *top_;
        Value *slots_ = nullptr;
    };
}

#endif /* ZEN_NATIVE_ARGS_H */
