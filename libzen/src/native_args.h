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
        static constexpr int kMax = 6;
        const char *name;
        const char *params[kMax];
        int count;
        int required;
        NativeStyle style;
        int positional; /* 0: all of them; else the rest are keyword-only */
    };

    /* out[i] and given[i] for each parameter; false with the TypeError set. */
    bool native_bind(VM *vm, const NativeSignature &sig, const Value *args, int nargs, Value *out, bool *given);

    /* A method takes between least and most arguments (self not counted); `shown` is "deque.append". */
    void native_count_error(VM *vm, const char *shown, int nargs, int least, int most);
    inline bool native_count(VM *vm, const char *shown, int nargs, int least, int most)
    {
        if (nargs >= least && nargs <= most)
            return true;
        native_count_error(vm, shown, nargs, least, most);
        return false;
    }

    /* An int, a bool or what __index__() gives; false with the error set. That one is script code: what the caller keeps
    ** must be alive and is looked up again after it. */
    bool native_int(VM *vm, Value v, int64_t *out);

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
    ObjArray *native_state(VM *vm, const char *name, int count, int &hint);

    /* The class of a module's own error, `class <shown>(Exception)`, made once per VM and kept in such a list of one. */
    Value native_error_class(VM *vm, const char *state, const char *shown, int &hint);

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
