/* The parts of native_args.h that several modules share and no loop needs inline. */

#include "native_args.h"
#include <ct/string.hpp>
#include "module.h"
#include "vm.h"
#include "memory.h"

namespace zen
{
    bool native_bind(VM *vm, const NativeSignature &sig, const Value *args, int nargs, Value *out, bool *given)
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
                if (sig.style == ARGS_DEF)
                    vm->runtime_error("TypeError: %s() got multiple values for argument '%s'", sig.name, shown);
                else
                    vm->runtime_error("TypeError: argument for %s() given by name ('%s') and position (%d)", sig.name, shown, at + 1);
                return false;
            }
            out[at] = kw->nodes[i].value;
            given[at] = true;
        }
        ct::String missing; /* 'a', 'b', and 'c' */
        int left = 0;
        for (int i = 0; i < sig.required; i++)
            left += !given[i];
        const int lost = left;
        for (int i = 0; left > 0; i++)
        {
            if (given[i])
                continue;
            if (sig.style == ARGS_C)
            {
                vm->runtime_error("TypeError: %s() missing required argument '%s' (pos %d)", sig.name, sig.params[i], i + 1);
                return false;
            }
            missing += '\'';
            missing += sig.params[i];
            missing += '\'';
            if (--left)
                missing += left > 1 ? ", " : lost > 2 ? ", and " : " and ";
        }
        if (lost)
        {
            vm->runtime_error("TypeError: %s() missing %d required positional argument%s: %s", sig.name, lost, lost == 1 ? "" : "s",
                              missing.c_str());
            return false;
        }
        return true;
    }

    void native_count_error(VM *vm, const char *shown, int nargs, int least, int most)
    {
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
    }

    bool native_int(VM *vm, Value v, int64_t *out)
    {
        if (is_int(v))
            *out = v.as.integer;
        else if (is_bool(v))
            *out = v.as.boolean ? 1 : 0;
        else
        {
            Value fn;
            if (!is_instance(v) || !vm->find_instance_method(v, "__index__", &fn))
            {
                vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(v));
                return false;
            }
            const Value at = vm->call_method(v, fn, nullptr, 0);
            if (vm->had_error())
                return false;
            if (!is_int(at))
            {
                vm->runtime_error("TypeError: __index__ returned non-int (type %s)", zen_type_name(at));
                return false;
            }
            *out = at.as.integer;
        }
        return true;
    }

    ObjArray *native_state(VM *vm, const char *name, int count, int &hint)
    {
        const char *there = hint >= 0 && hint < vm->num_globals() ? vm->global_name(hint) : nullptr;
        if (!there || strcmp(there, name) != 0)
            hint = vm->find_global(name);
        const Value v = hint >= 0 ? vm->get_global(hint) : val_nil();
        return is_array(v) && arr_count(as_array(v)) == count ? as_array(v) : nullptr;
    }

    Value native_error_class(VM *vm, const char *state, const char *shown, int &hint)
    {
        ObjArray *kept = native_state(vm, state, 1, hint);
        if (!kept)
        {
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            VM::ClassBuilder b = vm->def_class(shown);
            b.parent("Exception").field("args").field("__traceback__");
            kept = new_array_inline(gc, 1);
            array_push(gc, kept, val_obj((Obj *)b.end(false)));
            vm->def_global(state, val_obj((Obj *)kept));
            gc_resume(gc);
        }
        return kept->data[0];
    }
}
