#ifdef ZEN_OPCODE_PROFILE
#include "debug.h"
#include <x86intrin.h>
#include <cstdlib>
#include <cstdio>
#endif
#include <cctype>
#include <ct/vector.hpp>
#include <ct/sort.hpp>
#include "vm.h"
#include "compiler.h"
#include "debug.h"
#include "name_tables.h"
#include "iter_steps.h"
#include "zenconf.h"
#include "text_internal.h"
#include <cassert>
#include <cmath>
#include <ctime>

namespace zen
{

    /* Several values into one target are a list, and one list into several
    ** targets is unpacked: `p = get_position()` and `a, b = f()` where f
    ** returns [1, 2] both behave as Python's tuples do. */
    static Value pack_results(GC *gc, const Value *src, int count)
    {
        gc_pause(gc);
        ObjArray *arr = new_array(gc);
        for (int j = 0; j < count; j++)
            array_push(gc, arr, src[j]);
        gc_resume(gc);
        return val_obj((Obj *)arr);
    }

    /* A native gave nret values where the call wants nresults > 1. One value is
    ** a sequence to unpack; none is None; several that do not fit are an error,
    ** as in CPython. False with the error set. */
    static ZEN_NOINLINE bool native_results_slow(VM *vm, Value *dst, Value *src, int nret, int nresults)
    {
        if (nret == 1)
            return zen_unpack_values(vm, src[0], dst, nresults, -1);
        if (nret <= 0)
        {
            vm->runtime_error("TypeError: cannot unpack non-iterable NoneType object");
            return false;
        }
        if (nret > nresults)
            vm->runtime_error("ValueError: too many values to unpack (expected %d)", nresults);
        else
            vm->runtime_error("ValueError: not enough values to unpack (expected %d, got %d)", nresults, nret);
        return false;
    }

    static inline void copy_native_results(GC *gc, Value *dst, Value *src, int nret, int nresults)
    {
        if (__builtin_expect(nresults == 1 && nret > 1, 0))
        {
            dst[0] = pack_results(gc, src, nret);
            return;
        }
        int wanted = nresults <= 0 ? 0 : nresults;
        int copy_count = nret > 0 ? (nret < wanted ? nret : wanted) : 0;
        for (int j = 0; j < copy_count; j++)
            dst[j] = src[j];
        for (int j = copy_count; j < wanted; j++)
            dst[j] = val_nil();
    }

    /* Call a native function. The default convention pauses the GC for the
       whole call — natives do multi-step allocations (new_array + push,
       new_map + set, ...) holding intermediates only in C locals, which the
       collector cannot see. A ZEN_NATIVE_GC_SAFE native instead promises to
       vm->root() everything it must keep before the next allocation, so the
       GC stays live while it runs. Roots land above stack_top on the marked
       fiber stack; restoring the top afterwards frees them all at once. */
    static inline int call_native(VM *vm, ObjNative *nat, Value *args, int nargs)
    {
        /* Every caller of this helper (OP_CALL, OP_INVOKE, OP_INVOKE_VT, the
        ** .inl method tables, class __init__, ...) reaches it having already
        ** decided this is a plain positional call — none of them know how
        ** to split off type arguments. A generic native (registered via
        ** ClassBuilder::generic_method) must only ever be reached through
        ** OP_INVOKE_GENERIC, which calls generic_fn directly and never goes
        ** through here. */
        if (nat->generic_arity > 0)
        {
            vm->runtime_error("'%s' is a generic native function/method — call it with <...> type arguments",
                               nat->name ? nat->name->chars : "?");
            return -1;
        }
        ObjFiber *fiber = vm->current_fiber();
        Value *saved_top = fiber->stack_top;
        const bool paused = !(nat->flags & ZEN_NATIVE_GC_SAFE);
        if (paused)
            gc_pause(&vm->get_gc());
        int ret = nat->fn(vm, args, nargs);
        if (paused)
            gc_resume(&vm->get_gc());
        fiber->stack_top = saved_top;
        return ret;
    }

    /* Native property access (ClassBuilder::property), reached from OP_GETFIELD /
    ** OP_SETFIELD only after the instance field lookup failed. Out of line so
    ** the dispatch loop's frame and register allocation stay as they were. The
    ** natives follow the method convention (self at args[-1]), laid out in a
    ** small scratch area instead of the register file: sc[0] = self,
    ** sc[1..] = the argument / result slot. */
    static ZEN_NOINLINE bool property_get(VM *vm, const NativeProperty *prop, Value self, Value *out)
    {
        Value sc[2] = {self, val_nil()};
        int nret = call_native(vm, prop->getter, &sc[1], 0);
        if (nret < 0)
        {
            if (!vm->had_error())
                vm->runtime_error("native property '%s' getter failed", prop->name->chars);
            return false;
        }
        *out = nret > 0 ? sc[1] : val_nil();
        return true;
    }

    static ZEN_NOINLINE bool property_set(VM *vm, const NativeProperty *prop, Value self, Value val)
    {
        Value sc[2] = {self, val};
        int nret = call_native(vm, prop->setter, &sc[1], 1);
        if (nret < 0)
        {
            if (!vm->had_error())
                vm->runtime_error("native property '%s' setter failed", prop->name->chars);
            return false;
        }
        return true;
    }

    /* Method by name in a class or an ancestor (`methods` holds only a
       class's own definitions; `name` is interned, so the map probe is a
       pointer compare). Used to turn `obj.method` read as a value into a
       bound method. */
    static inline bool find_method_in_chain(ObjClass *k, ObjString *name, Value *out)
    {
        for (; k != nullptr; k = k->parent)
        {
            bool found;
            Value m = map_get(k->methods, val_obj((Obj *)name), &found);
            if (found)
            {
                *out = m;
                return true;
            }
        }
        return false;
    }

    bool VM::find_instance_method(Value instance, const char *name, Value *out)
    {
        if (!is_instance(instance))
            return false;
        const int len = (int)strlen(name);
        ObjString *key = intern_string(&gc_, name, len, hash_string(name, len));
        return find_method_in_chain(as_instance(instance)->klass, key, out);
    }

    bool VM::instance_iterable(Value v)
    {
        Value m;
        return find_instance_method(v, "__iter__", &m) || find_instance_method(v, "__getitem__", &m);
    }

    int VM::iter_instance_next(Value *src, Value *idx, Value *out)
    {
        Value fn;
        ObjFiber *fiber = current_fiber_;
        /* The callee's frames and registers are dropped when its exception is the
        ** end of the iteration. */
        Value *const base = fiber->stack_top;
        const int frames = fiber->frame_count;
        auto call = [&](Value m, Value *args, int n, VM::ExcKind stop, bool *ended) -> Value {
            ++exception_probe_;
            Value r = call_method(*src, m, args, n);
            --exception_probe_;
            *ended = false;
            if (had_error_)
            {
                if (take_exception(stop, VM::EXC_STOP_ITERATION))
                {
                    close_upvalues(fiber, base);
                    fiber->frame_count = frames;
                    fiber->stack_top = base;
                    fiber->state = FIBER_RUNNING;
                    *ended = true;
                }
                return val_nil();
            }
            return r;
        };
        bool ended;
        const int64_t at = idx->as.integer;
        if (at == 0 && find_instance_method(*src, "__iter__", &fn))
        {
            Value it = call(fn, nullptr, 0, VM::EXC_STOP_ITERATION, &ended);
            if (had_error_ || ended)
                return had_error_ ? -1 : 0;
            if (is_instance(it))
            {
                Value nx;
                if (!find_instance_method(it, "__next__", &nx))
                {
                    runtime_error("TypeError: iter() returned non-iterator of type '%s'", zen_type_name(it));
                    return -1;
                }
                *idx = val_int(-1); /* from here on: __next__ */
            }
            else
                *idx = val_int(0);
            *src = it;
            return 2;
        }
        if (at < 0)
        {
            if (!find_instance_method(*src, "__next__", &fn))
            {
                runtime_error("TypeError: '%s' object is not an iterator", zen_type_name(*src));
                return -1;
            }
            Value r = call(fn, nullptr, 0, VM::EXC_STOP_ITERATION, &ended);
            if (had_error_)
                return -1;
            if (ended)
                return 0;
            *out = r;
            return 1;
        }
        if (find_instance_method(*src, "__getitem__", &fn))
        {
            Value arg = *idx;
            Value r = call(fn, &arg, 1, VM::EXC_INDEX, &ended);
            if (had_error_)
                return -1;
            if (ended)
                return 0;
            *idx = val_int(at + 1);
            *out = r;
            return 1;
        }
        runtime_error("TypeError: '%s' object is not iterable", zen_type_name(*src));
        return -1;
    }

    int VM::iter_step(Value *src, Value *idx, Value *out)
    {
        const Value it = *src;
        if (is_array(it))
        {
            ObjArray *a = as_array(it);
            const int64_t i = idx->as.integer;
            if (i >= arr_count(a))
                return 0;
            *out = a->data[i];
            *idx = val_int(i + 1);
            return 1;
        }
        if (is_string(it))
        {
            int64_t pos = idx->as.integer;
            if (!iter_step_string(&gc_, it, pos, *out))
                return 0;
            *idx = val_int(pos);
            return 1;
        }
        if (is_map(it))
        {
            int64_t pos = idx->as.integer;
            const int step = iter_step_table(as_map(it), pos, *out);
            if (step < 0)
                runtime_error("RuntimeError: dictionary changed size during iteration");
            if (step <= 0)
                return step;
            *idx = val_int(pos);
            return 1;
        }
        if (is_set(it))
        {
            int64_t pos = idx->as.integer;
            const int step = iter_step_table(as_set(it), pos, *out);
            if (step < 0)
                runtime_error("RuntimeError: set changed size during iteration");
            if (step <= 0)
                return step;
            *idx = val_int(pos);
            return 1;
        }
        if (is_range(it))
        {
            int64_t pos = idx->as.integer;
            if (!iter_step_range(as_range(it), pos, *out))
                return 0;
            *idx = val_int(pos);
            return 1;
        }
        if (is_fiber(it))
        {
            if (as_fiber(it)->state == FIBER_RUNNING)
            {
                runtime_error("cannot iterate running fiber");
                return -1;
            }
            if (generator_next(as_fiber(it), out))
                return 1;
            return had_error_ ? -1 : 0;
        }
        if (is_instance(it))
        {
            /* An iterator iter() made: its own fields are the state, *idx is not used.
            ** Tested here and not in iter_instance_next, which `for` calls for every
            ** step over an instance of a script class. */
            ObjInstance *inst = as_instance(it);
            if (inst->klass == iterator_class_)
            {
                Value s = inst->fields[0], pos = inst->fields[1];
                if (is_nil(s))
                    return 0;
                int r;
                while ((r = iter_step(&s, &pos, out)) == 2)
                    ;
                inst->fields[0] = r == 0 ? val_nil() : s;
                inst->fields[1] = pos;
                return r;
            }
            return iter_instance_next(src, idx, out);
        }
        runtime_error("TypeError: '%s' object is not iterable", zen_type_name(it));
        return -1;
    }

    bool VM::iter_of(Value x, Value *out)
    {
        if (is_fiber(x) || (is_instance(x) && iterator_class_ && as_instance(x)->klass == iterator_class_))
        {
            *out = x;
            return true;
        }
        if (is_instance(x))
        {
            Value fn;
            if (find_instance_method(x, "__iter__", &fn))
            {
                /* what the `for` statement does with __iter__: the same call, the same checks */
                Value src = x, idx = val_int(0), unused;
                const int r = iter_instance_next(&src, &idx, &unused);
                if (r < 0)
                    return false;
                if (r == 0)
                {
                    runtime_error("TypeError: iter() returned non-iterator of type '%s'", zen_type_name(x));
                    return false;
                }
                if (is_fiber(src) || is_instance(src))
                {
                    *out = src;
                    return true;
                }
                x = src;
            }
            else if (!find_instance_method(x, "__getitem__", &fn))
            {
                runtime_error("TypeError: '%s' object is not iterable", zen_type_name(x));
                return false;
            }
        }
        else if (!(is_array(x) || is_string(x) || is_map(x) || is_set(x) || is_range(x)))
        {
            runtime_error("TypeError: '%s' object is not iterable", zen_type_name(x));
            return false;
        }
        if (!iterator_class_)
        {
            runtime_error("iter() is not available: the base library was not loaded");
            return false;
        }
        if (is_string(x))
            x.as.obj->flags |= OBJ_FLAG_SHARED;
        gc_pause(&gc_);
        ObjInstance *it = new_instance(&gc_, iterator_class_);
        it->fields[0] = x;
        it->fields[1] = val_int(0);
        gc_resume(&gc_);
        *out = val_obj((Obj *)it);
        return true;
    }

    static int iterator_self(VM *, Value *args, int)
    {
        args[0] = args[-1];
        return 1;
    }

    static int iterator_next(VM *vm, Value *args, int)
    {
        Value self = args[-1], pos = val_int(0), item;
        const int r = vm->iter_step(&self, &pos, &item);
        if (r < 0)
            return -1;
        if (r == 0)
        {
            vm->runtime_error("StopIteration: ");
            return -1;
        }
        args[0] = item;
        return 1;
    }

    void VM::define_iterator()
    {
        /* Neither a global (end(false)) nor a selector (the methods go into `methods`
        ** by hand; VM::intern_selector gives them a vtable entry when the name is
        ** first interned): the slot numbers a .zbc file holds do not move. */
        iterator_class_ = def_class("iterator")
                              .field("__iterable")
                              .field("__position")
                              .constructable(false)
                              .end(false);
        gc_pause(&gc_);
        const struct
        {
            const char *name;
            NativeFn fn;
        } methods[] = {{"__iter__", iterator_self}, {"__next__", iterator_next}};
        for (const auto &m : methods)
        {
            ObjString *s = intern_string(&gc_, m.name, (int)strlen(m.name), hash_string(m.name, (int)strlen(m.name)));
            ObjNative *nat = new_native(&gc_, m.fn, 0, s);
            map_set(&gc_, iterator_class_->methods, val_obj((Obj *)s), val_obj((Obj *)nat));
        }
        gc_resume(&gc_);
    }

    /* Clear unused registers in a new call frame so GC never sees stale Values.
       Call AFTER setting stack_top = base + num_regs. */
    static inline void clear_new_regs(Value *base, int first_used, int num_regs)
    {
        /* Frames are small (a handful of registers): a few direct stores
        ** beat a memset call. Large frames still take memset. */
        Value *p = base + first_used;
        Value *end = base + num_regs;
        if (end - p > 16)
        {
            memset(p, 0, (size_t)(end - p) * sizeof(Value));
            return;
        }
        for (; p < end; p++)
            *p = val_nil();
    }

    static inline const char *val_type_str(Value v)
    {
        switch (v.type)
        {
        case VAL_NIL:
            return "nil";
        case VAL_BOOL:
            return "bool";
        case VAL_INT:
            return "int";
        case VAL_FLOAT:
            return "float";
        case VAL_OBJ:
            switch (v.as.obj->type)
            {
            case OBJ_STRING:
                return "string";
            case OBJ_FUNC:
                return "function";
            case OBJ_NATIVE:
                return "native function";
            case OBJ_CLOSURE:
                return "function";
            case OBJ_ARRAY:
                return "array";
            case OBJ_MAP:
                return "map";
            case OBJ_CLASS:
                return "class";
            case OBJ_INSTANCE:
                return "instance";
            case OBJ_STRUCT_DEF:
                return "struct_def";
            case OBJ_STRUCT:
                return "struct";
            case OBJ_BUFFER:
                return "buffer";
            case OBJ_NATIVE_STRUCT_DEF:
                return "native_struct_def";
            case OBJ_NATIVE_STRUCT:
                return "native_struct";
            default:
                return "object";
            }
        case VAL_VEC2:
            return "Vec2";
        case VAL_VEC3:
            return "Vec3";
        default:
            return "unknown";
        }
    }

    /* Narrow a script integer used as a slice bound/step to int32 without
    ** wrapping: values beyond +-2^30 are clamped (they are past either end of
    ** any real container anyway, and the clamp keeps `k += step` in range). */
    static inline int32_t clamp_slice_i32(int64_t v)
    {
        const int64_t lim = (int64_t)1 << 30;
        return (int32_t)(v > lim ? lim : (v < -lim ? -lim : v));
    }

    static inline int int_to_cstr(int64_t n, char *buf)
    {
        bool neg = n < 0;
        uint64_t u = neg ? -(uint64_t)n : (uint64_t)n;
        char tmp[21];
        int i = 20;
        tmp[i] = '\0';
        do
        {
            tmp[--i] = '0' + (char)(u % 10);
            u /= 10;
        } while (u);
        if (neg)
            tmp[--i] = '-';
        int len = 20 - i;
        memcpy(buf, tmp + i, (size_t)len + 1);
        return len;
    }

    /* Python-style value printing (for print() statement) */
    /* Python-style type name for error messages. */
    static const char *zen_type_name_of(Value v)
    {
        if (is_nil(v)) return "NoneType";
        if (is_bool(v)) return "bool";
        if (is_int(v)) return "int";
        if (is_float(v)) return "float";
        if (is_string(v)) return "str";
        if (is_array(v)) return "list";
        if (is_map(v)) return "dict";
        if (is_set(v)) return "set";
        if (is_instance(v)) return as_instance(v)->klass->name->chars;
        if (is_closure(v) || is_native(v)) return "function";
        if (is_class(v)) return "type";
        if (is_vec2(v)) return "Vec2";
        if (is_vec3(v)) return "Vec3";
        return "object";
    }

    /* `obj.name(...)` with no method `name`: is there a FIELD of that name?
    ** 0 = no such field, 1 = it holds something callable (closure, native,
    ** bound method; *out), -1 = it holds a non-callable value (*out). Kept
    ** out of line: it is the rare path of OP_INVOKE and must not change how
    ** the dispatch loop is compiled. */
    static ZEN_NOINLINE int instance_field_callee(ObjInstance *inst, ObjString *name, Value *out)
    {
        ObjClass *klass = inst->klass;
        for (int32_t fi = 0; fi < inst->num_fields && fi < klass->num_fields; fi++)
        {
            if (klass->field_names[fi] != name)
                continue;
            *out = inst->fields[fi];
            return (is_closure(*out) || is_native(*out) || is_bound_method(*out)) ? 1 : -1;
        }
        return 0;
    }


    /* Vec2/Vec3 arithmetic, shared by every opcode that can see a vector
    ** operand. Returns 0 and fills *out, 1 for an unsupported operand pair
    ** (the caller raises the error), 2 for division by zero.
    **   vec +- vec (same kind)    vec * vec (component-wise, same kind)
    **   vec * scalar, scalar * vec    vec / scalar
    ** Only reached from the slow branch of the arithmetic opcodes. */
    enum VecOp { VOP_ADD, VOP_SUB, VOP_MUL, VOP_DIV };
    static int vec_arith(VecOp op, Value a, Value b, Value *out)
    {
        const bool av = is_vec(a), bv = is_vec(b);
        if (av && bv)
        {
            if (a.type != b.type || op == VOP_DIV)
                return 1;
            float x, y, z;
            switch (op)
            {
            case VOP_ADD: x = a.vx + b.vx; y = a.as.v.y + b.as.v.y; z = a.as.v.z + b.as.v.z; break;
            case VOP_SUB: x = a.vx - b.vx; y = a.as.v.y - b.as.v.y; z = a.as.v.z - b.as.v.z; break;
            default:      x = a.vx * b.vx; y = a.as.v.y * b.as.v.y; z = a.as.v.z * b.as.v.z; break;
            }
            *out = a.type == VAL_VEC3 ? val_vec3(x, y, z) : val_vec2(x, y);
            return 0;
        }
        if (op == VOP_ADD || op == VOP_SUB)
            return 1;
        if (av && (b.type == VAL_INT || b.type == VAL_FLOAT || b.type == VAL_BOOL))
        {
            double d = to_number(b);
            if (op == VOP_DIV && d == 0.0)
                return 2;
            float s = (float)d;
            float x, y, z;
            if (op == VOP_MUL) { x = a.vx * s; y = a.as.v.y * s; z = a.as.v.z * s; }
            else               { x = a.vx / s; y = a.as.v.y / s; z = a.as.v.z / s; }
            *out = a.type == VAL_VEC3 ? val_vec3(x, y, z) : val_vec2(x, y);
            return 0;
        }
        if (bv && op == VOP_MUL && (a.type == VAL_INT || a.type == VAL_FLOAT || a.type == VAL_BOOL))
        {
            float s = (float)to_number(a);
            float x = s * b.vx, y = s * b.as.v.y, z = s * b.as.v.z;
            *out = b.type == VAL_VEC3 ? val_vec3(x, y, z) : val_vec2(x, y);
            return 0;
        }
        return 1;
    }


    /* Set algebra for the | & ^ - operators: 0 union, 1 intersection,
    ** 2 difference, 3 symmetric difference. */
    static ObjSet *set_binop(GC *gc, ObjSet *a, ObjSet *b, int kind)
    {
        ObjSet *out = new_set(gc);
        for (int32_t i = 0; i < a->capacity; i++)
        {
            if (a->nodes[i].hash == 0xFFFFFFFFu) continue;
            bool in_b = set_contains(b, a->nodes[i].key);
            if (kind == 0 || (kind == 1 && in_b) || (kind == 2 && !in_b) || (kind == 3 && !in_b))
                set_add(gc, out, a->nodes[i].key);
        }
        if (kind == 0 || kind == 3)
            for (int32_t i = 0; i < b->capacity; i++)
            {
                if (b->nodes[i].hash == 0xFFFFFFFFu) continue;
                if (kind == 0 || !set_contains(a, b->nodes[i].key))
                    set_add(gc, out, b->nodes[i].key);
            }
        return out;
    }

    /* The operands | & ^ take as numbers. to_integer() gives 0 for anything else,
    ** which would be a wrong value with no error. */
    static inline bool is_bit_operand(Value v)
    {
        return v.type != VAL_OBJ && v.type != VAL_VEC2 && v.type != VAL_VEC3;
    }

    /* | & ^ when the operands are not two ints. kind as in set_binop: 0 |, 1 &, 3 ^.
    ** False: the operator does not take these types. */
    static bool bitwise_slow(GC *gc, Value b, Value c, int kind, Value *out)
    {
        if (is_set(b) && is_set(c))
        {
            gc_pause(gc);
            *out = val_obj((Obj *)set_binop(gc, as_set(b), as_set(c), kind));
            gc_resume(gc);
            return true;
        }
        if (!is_bit_operand(b) || !is_bit_operand(c))
            return false;
        const int64_t x = to_integer(b), y = to_integer(c);
        *out = val_int(kind == 0 ? x | y : kind == 1 ? x & y : x ^ y);
        return true;
    }

    /* "<bound method Class.name>" -- what print()/str() show for obj.method. */
    static int bound_method_label(Value v, char *buf, size_t cap)
    {
        ObjBoundMethod *bm = as_bound_method(v);
        ObjString *mn = is_closure(bm->method) ? as_closure(bm->method)->func->name
                      : is_native(bm->method) ? as_native(bm->method)->name : nullptr;
        const char *cn = is_instance(bm->receiver) ? as_instance(bm->receiver)->klass->name->chars : nullptr;
        /* Script methods are already named "Class.name" (the defining
        ** class, as in Python); natives carry the bare name. */
        if (mn && strchr(mn->chars, '.'))
            cn = nullptr;
        return snprintf(buf, cap, "<bound method %s%s%s>", cn ? cn : "", cn ? "." : "",
                        mn ? mn->chars : "?");
    }

    static void print_value_py(Value v, bool repr)
    {
        PrintGuard guard;
        if (is_array(v) && !guard.enter(v.as.obj)) { zen_writes("[...]"); return; }
        if ((is_map(v) || is_set(v)) && !guard.enter(v.as.obj)) { zen_writes("{...}"); return; }
        if (is_nil(v))
        {
            zen_writes("None");
        }
        else if (is_bool(v))
        {
            zen_writes(v.as.boolean ? "True" : "False");
        }
        else if (is_int(v))
        {
            char buf[21];
            int len = int_to_cstr(v.as.integer, buf);
            zen_write(buf, (size_t)len);
        }
        else if (is_float(v))
        {
            char buf[40];
            int len = format_float_py(v.as.number, buf, sizeof buf);
            zen_write(buf, (size_t)len);
        }
        else if (is_vec(v))
        {
            char buf[160];
            int len = format_vec_py(v, buf, sizeof buf);
            zen_write(buf, (size_t)len);
        }
        else if (is_string(v))
        {
            ObjString *s = as_string(v);
            if (repr)
            {
                zen_writes("'");
                zen_write(s->chars, (size_t)s->length);
                zen_writes("'");
            }
            else
            {
                zen_write(s->chars, (size_t)s->length);
            }
        }
        else if (is_array(v))
        {
            ObjArray *a = as_array(v);
            int32_t n = arr_count(a);
            zen_writes("[");
            for (int32_t i = 0; i < n; i++)
            {
                if (i > 0)
                    zen_writes(", ");
                print_value_py(a->data[i], true);
            }
            zen_writes("]");
        }
        else if (is_map(v))
        {
            ObjMap *m = as_map(v);
            zen_writes("{");
            bool first = true;
            for (int32_t i = 0; i < m->capacity; i++)
            {
                if (m->nodes[i].hash == 0xFFFFFFFFu)
                    continue;
                if (!first)
                    zen_writes(", ");
                first = false;
                print_value_py(m->nodes[i].key, true);
                zen_writes(": ");
                print_value_py(m->nodes[i].value, true);
            }
            zen_writes("}");
        }
        else if (is_set(v))
        {
            ObjSet *s = as_set(v);
            zen_writes("{");
            bool first = true;
            for (int32_t i = 0; i < s->capacity; i++)
            {
                if (s->nodes[i].hash == 0xFFFFFFFFu)
                    continue;
                if (!first)
                    zen_writes(", ");
                first = false;
                print_value_py(s->nodes[i].key, true);
            }
            zen_writes("}");
        }
        else if (is_instance(v))
        {
            ObjInstance *inst = as_instance(v);
            char buf[128];
            snprintf(buf, sizeof(buf), "<%s instance>", inst->klass->name->chars);
            zen_writes(buf);
        }
        else if (is_bound_method(v))
        {
            char buf[256];
            bound_method_label(v, buf, sizeof buf);
            zen_writes(buf);
        }
        else
        {
            zen_writes("<object>");
        }
    }

    static void dump_value_rec(Value v, int depth)
    {
        static const int MAX_DEPTH = 8;
        auto do_indent = [](int d)
        {
            for (int i = 0; i < d * 2; i++)
                putchar(' ');
        };

        if (is_nil(v))
        {
            printf("nil");
        }
        else if (is_bool(v))
        {
            printf(v.as.boolean ? "true" : "false");
        }
        else if (is_int(v))
        {
            printf("%lld", (long long)v.as.integer);
        }
        else if (is_float(v))
        {
            printf("%g", v.as.number);
        }
        else if (is_vec(v))
        {
            char vbuf[160];
            format_vec_py(v, vbuf, sizeof vbuf);
            printf("%s", vbuf);
        }
        else if (is_string(v))
        {
            printf("\"%s\"", as_cstring(v));
        }
        else if (is_array(v))
        {
            ObjArray *a = as_array(v);
            int32_t n = arr_count(a);
            if (n == 0)
            {
                printf("[]");
                return;
            }
            if (depth >= MAX_DEPTH)
            {
                printf("<array[%d]>", n);
                return;
            }
            printf("[\n");
            for (int32_t i = 0; i < n; i++)
            {
                do_indent(depth + 1);
                dump_value_rec(a->data[i], depth + 1);
                printf(",\n");
            }
            do_indent(depth);
            printf("]");
        }
        else if (is_map(v))
        {
            ObjMap *m = as_map(v);
            if (m->count == 0)
            {
                printf("{}");
                return;
            }
            if (depth >= MAX_DEPTH)
            {
                printf("<map[%d]>", m->count);
                return;
            }
            printf("{\n");
            for (int32_t i = 0; i < m->capacity; i++)
            {
                if (m->nodes[i].hash == 0xFFFFFFFFu)
                    continue;
                do_indent(depth + 1);
                dump_value_rec(m->nodes[i].key, depth + 1);
                printf(": ");
                dump_value_rec(m->nodes[i].value, depth + 1);
                printf(",\n");
            }
            do_indent(depth);
            printf("}");
        }
        else if (is_set(v))
        {
            ObjSet *s = as_set(v);
            if (s->count == 0)
            {
                printf("#{}");
                return;
            }
            if (depth >= MAX_DEPTH)
            {
                printf("<set[%d]>", s->count);
                return;
            }
            printf("#{\n");
            for (int32_t i = 0; i < s->capacity; i++)
            {
                if (s->nodes[i].hash == 0xFFFFFFFFu)
                    continue;
                do_indent(depth + 1);
                dump_value_rec(s->nodes[i].key, depth + 1);
                printf(",\n");
            }
            do_indent(depth);
            printf("}");
        }
        else if (is_obj(v))
        {
            Obj *obj = v.as.obj;
            switch (obj->type)
            {
            case OBJ_FUNC:
            case OBJ_CLOSURE:
                printf("<function>");
                break;
            case OBJ_BOUND_METHOD:
                printf("<bound method>");
                break;
            case OBJ_NATIVE:
                printf("<native %s>", ((ObjNative *)obj)->name->chars);
                break;
            case OBJ_INSTANCE:
                printf("<instance %s>", ((ObjInstance *)obj)->klass->name->chars);
                break;
            case OBJ_STRUCT:
                printf("<struct %s>", ((ObjStruct *)obj)->def->name->chars);
                break;
            case OBJ_NATIVE_STRUCT:
                printf("<native_struct %s>", ((ObjNativeStruct *)obj)->def->name->chars);
                break;
            case OBJ_CLASS:
                printf("<class %s>", ((ObjClass *)obj)->name->chars);
                break;
            default:
                printf("<object>");
                break;
            }
        }
        else
        {
            printf("?");
        }
    }

    static const char *value_debug_type(Value v)
    {
        switch (v.type)
        {
        case VAL_NIL:
            return "None";
        case VAL_BOOL:
            return "bool";
        case VAL_INT:
            return "int";
        case VAL_FLOAT:
            return "float";
        case VAL_PTR:
            return "ptr";
        case VAL_VEC2:
            return "Vec2";
        case VAL_VEC3:
            return "Vec3";
        case VAL_OBJ:
            if (!v.as.obj)
                return "obj(null)";
            switch (v.as.obj->type)
            {
            case OBJ_STRING:
                return "string";
            case OBJ_FUNC:
                return "function";
            case OBJ_NATIVE:
                return "native";
            case OBJ_UPVALUE:
                return "upvalue";
            case OBJ_CLOSURE:
                return "closure";
            case OBJ_FIBER:
                return "fiber";

            case OBJ_ARRAY:
                return "array";
            case OBJ_MAP:
                return "map";
            case OBJ_SET:
                return "set";
            case OBJ_BUFFER:
                return "buffer";
            case OBJ_CLASS:
                return "class";
            case OBJ_INSTANCE:
                return "instance";
            case OBJ_STRUCT_DEF:
                return "struct_def";
            case OBJ_STRUCT:
                return "struct";
            case OBJ_NATIVE_STRUCT_DEF:
                return "native_struct_def";
            case OBJ_NATIVE_STRUCT:
                return "native_struct";
            case OBJ_RANGE:
                return "range";
            case OBJ_BOUND_METHOD:
                return "function";
            }
            return "obj(unknown)";
        }
        return "unknown";
    }

    static bool instance_has_method_slot(Value receiver, int slot)
    {
        if (!is_instance(receiver) || slot < 0)
            return false;

        ObjClass *klass = as_instance(receiver)->klass;
        return slot < VM::SLOT_OPERATOR_COUNT && !is_nil(klass->operator_slots[slot]);
    }

    static bool try_binary_operator(VM *vm, Value lhs, Value rhs,
                                    int slot, int reflected_slot,
                                    Value *out)
    {
        if (instance_has_method_slot(lhs, slot))
        {
            Value args[1] = {rhs};
            *out = vm->invoke_operator(lhs, slot, args, 1);
            return true;
        }

        if (reflected_slot >= 0 && instance_has_method_slot(rhs, reflected_slot))
        {
            Value args[1] = {lhs};
            *out = vm->invoke_operator(rhs, reflected_slot, args, 1);
            return true;
        }

        return false;
    }

    /* to_number() for the numeric paths of the arithmetic opcodes, which
    ** is_numeric_type lets None into: it must not count as 0. */
    static inline bool arith_number(Value v, double *out)
    {
        if (v.type == VAL_INT)
            *out = (double)v.as.integer;
        else if (v.type == VAL_FLOAT)
            *out = v.as.number;
        else if (v.type == VAL_BOOL)
            *out = v.as.boolean ? 1.0 : 0.0;
        else
            return false;
        return true;
    }

    /* Out of line: built in OP_NEG, the message costs its int path instructions. */
    static ZEN_NOINLINE void negate_type_error(VM *vm, Value v)
    {
        vm->runtime_error("TypeError: bad operand type for unary -: '%s'", zen_type_name_of(v));
    }

    /* list.extend(src) and `dst += src`; src is a list or a string. */
    static ZEN_NOINLINE void list_extend(GC *gc, ObjArray *dst, Value src)
    {
        gc_pause(gc);
        if (is_string(src))
        {
            ObjString *s = as_string(src);
            for (int k = 0; k < s->length; k++)
                array_push(gc, dst, val_obj((Obj *)create_string(gc, s->chars + k, 1)));
        }
        else
        {
            ObjArray *from = as_array(src);
            const int32_t n = arr_count(from);
            if (n > 0)
            {
                if (from == dst) /* the push can move the data it is reading */
                {
                    from = new_array(gc);
                    array_push_n(gc, from, dst->data, n);
                }
                array_push_n(gc, dst, from->data, n);
            }
        }
        gc_resume(gc);
    }

    static bool try_unary_operator(VM *vm, Value operand, int slot, Value *out)
    {
        if (!instance_has_method_slot(operand, slot))
            return false;

        *out = vm->invoke_operator(operand, slot, nullptr, 0);
        return true;
    }

    static bool try_string_operator(VM *vm, Value receiver, Value *out)
    {
        if (!instance_has_method_slot(receiver, VM::SLOT_STR))
            return false;

        *out = vm->invoke_operator(receiver, VM::SLOT_STR, nullptr, 0);
        return true;
    }

    static Value default_to_string(GC *gc, Value v)
    {
        if (is_string(v))
            return v;

        char buf[64];
        int len = 0;
        if (is_nil(v))
            len = snprintf(buf, sizeof(buf), "None");
        else if (is_bool(v))
            len = snprintf(buf, sizeof(buf), "%s", v.as.boolean ? "True" : "False");
        else if (is_int(v))
            len = int_to_cstr(v.as.integer, buf);
        else if (is_float(v))
            len = snprintf(buf, sizeof(buf), "%g", v.as.number);
        else if (is_vec(v))
            len = format_vec_py(v, buf, sizeof(buf));
        else if (is_bound_method(v))
        {
            char big[256];
            len = bound_method_label(v, big, sizeof big);
            if (len >= (int)sizeof big)
                len = (int)sizeof big - 1;
            return val_obj((Obj *)new_string(gc, big, len));
        }
        else
            len = snprintf(buf, sizeof(buf), "<object>");

        return val_obj((Obj *)new_string(gc, buf, len));
    }

#ifdef ZEN_OPCODE_PROFILE
    static uint64_t g_prof_cycles[256];
    static uint64_t g_prof_count[256];
    static int g_prof_prev = -1;
    static uint64_t g_prof_t0 = 0;
    static bool g_prof_registered = false;

    static void zen_prof_dump()
    {
        int order[256];
        int n = 0;
        uint64_t total = 0;
        for (int i = 0; i < 256; i++)
        {
            if (g_prof_count[i])
            {
                order[n++] = i;
                total += g_prof_cycles[i];
            }
        }
        ct::sort(order, order + n, [](int a, int b) { return g_prof_cycles[a] > g_prof_cycles[b]; });
        fprintf(stderr, "\n%-18s %12s %14s %7s %8s\n", "opcode", "count", "cycles", "%", "avg");
        for (int k = 0; k < n && k < 40; k++)
        {
            int i = order[k];
            fprintf(stderr, "%-18s %12llu %14llu %6.1f%% %8.1f\n", opcode_name((OpCode)i),
                    (unsigned long long)g_prof_count[i], (unsigned long long)g_prof_cycles[i],
                    100.0 * (double)g_prof_cycles[i] / (double)(total ? total : 1),
                    (double)g_prof_cycles[i] / (double)g_prof_count[i]);
        }
        fprintf(stderr, "total dispatches: %llu\n", (unsigned long long)[]{ uint64_t c = 0; for (int i = 0; i < 256; i++) c += g_prof_count[i]; return c; }());
    }

    static inline void zen_prof_tick(int op)
    {
        uint64_t now = __rdtsc();
        if (g_prof_prev >= 0)
            g_prof_cycles[g_prof_prev] += now - g_prof_t0;
        else if (!g_prof_registered)
        {
            g_prof_registered = true;
            atexit(zen_prof_dump);
        }
        g_prof_count[op]++;
        g_prof_prev = op;
        g_prof_t0 = now;
    }
#endif


    /* Struct construction, out of line — see the call sites in OP_CALL.
    ** Returns false when it raised a runtime error. */
    ZEN_NOINLINE bool VM::call_make_struct(Value *R, int a, int nargs, Value callee)
    {
        ObjStructDef *def = as_struct_def(callee);
        if (nargs != def->num_fields)
        {
            runtime_error("struct '%s' expects %d args but got %d",
                          def->name->chars, def->num_fields, nargs);
            return false;
        }
        ObjStruct *s = (ObjStruct *)zen_alloc_now(&gc_, sizeof(ObjStruct));
        s->obj.type = OBJ_STRUCT;
        s->obj.color = gc_.white_val;
        s->obj.interned = 0;
        s->obj.flags = 0;
        s->obj.hash = 0;
        s->obj.gc_next = gc_.objects;
        gc_.objects = (Obj *)s;
        s->def = def;
        s->fields = (Value *)zen_alloc_now(&gc_, sizeof(Value) * def->num_fields);
        for (int fi = 0; fi < def->num_fields; fi++)
            s->fields[fi] = R[a + 1 + fi];
        R[a] = val_obj((Obj *)s);
        return true;
    }

    ZEN_NOINLINE void VM::call_make_native_struct(Value *R, int a, int nargs, Value callee)
    {
        NativeStructDef *def = as_native_struct_def(callee);
        ObjNativeStruct *ns = (ObjNativeStruct *)zen_alloc_now(&gc_, sizeof(ObjNativeStruct));
        ns->obj.type = OBJ_NATIVE_STRUCT;
        ns->obj.color = gc_.white_val;
        ns->obj.hash = 0;
        ns->obj.interned = 0;
        ns->obj.flags = 0;
        ns->obj.gc_next = gc_.objects;
        gc_.objects = (Obj *)ns;
        ns->def = def;
        ns->data = zen_alloc_now(&gc_, def->struct_size);
        memset(ns->data, 0, def->struct_size);
        if (def->ctor)
            def->ctor(this, ns->data, nargs, &R[a + 1]);
        R[a] = val_obj((Obj *)ns);
    }

    /* The interned ObjString for `name`, or nullptr when no such string exists:
    ** field, property and method names are all interned, so a name that is not
    ** cannot belong to any class. */
    static ObjString *interned_name(GC *gc, ObjString *name)
    {
        if (name->obj.interned)
            return name;
        return find_interned(gc, name->chars, name->length, hash_string(name->chars, name->length));
    }

    int VM::instance_attr(Value receiver, ObjString *name, Value *out)
    {
        if (!is_instance(receiver))
            return 0;
        name = interned_name(&gc_, name);
        if (!name)
            return 0;
        ObjInstance *inst = as_instance(receiver);
        ObjClass *klass = inst->klass;
        for (int32_t fi = 0; fi < klass->num_fields; fi++)
        {
            if (klass->field_names[fi] == name)
            {
                *out = fi < inst->num_fields ? inst->fields[fi] : val_nil();
                return 1;
            }
        }
        if (const NativeProperty *prop = class_find_property(klass, name))
        {
            if (!prop->getter)
            {
                runtime_error("'%s.%s' is write-only", klass->name->chars, name->chars);
                return -1;
            }
            return property_get(this, prop, receiver, out) ? 1 : -1;
        }
        Value method;
        if (find_method_in_chain(klass, name, &method) && (is_closure(method) || is_native(method)))
        {
            *out = val_obj((Obj *)new_bound_method(&gc_, receiver, method));
            return 1;
        }
        return 0;
    }

    bool VM::instance_has_attr(Value receiver, ObjString *name)
    {
        if (!is_instance(receiver))
            return false;
        name = interned_name(&gc_, name);
        if (!name)
            return false;
        ObjClass *klass = as_instance(receiver)->klass;
        for (int32_t fi = 0; fi < klass->num_fields; fi++)
            if (klass->field_names[fi] == name)
                return true;
        if (const NativeProperty *prop = class_find_property(klass, name))
            return prop->getter != nullptr;
        Value method;
        return find_method_in_chain(klass, name, &method) && (is_closure(method) || is_native(method));
    }

    int VM::instance_set_attr(Value receiver, ObjString *name, Value val)
    {
        if (!is_instance(receiver))
            return 0;
        if (!name->obj.interned) /* field names are compared by pointer */
            name = intern_string(&gc_, name->chars, name->length);
        ObjInstance *inst = as_instance(receiver);
        ObjClass *klass = inst->klass;
        int32_t class_idx = -1;
        for (int32_t fi = 0; fi < klass->num_fields; fi++)
        {
            if (klass->field_names[fi] == name)
            {
                class_idx = fi;
                break;
            }
        }
        if (class_idx >= 0 && class_idx < inst->num_fields)
        {
            inst->fields[class_idx] = val;
            return 1;
        }
        if (class_idx < 0 && (klass->num_props > 0 || klass->parent))
        {
            /* Not a field anywhere: a native property (own or inherited)
            ** takes the store instead of a new script field that would
            ** shadow it. */
            if (const NativeProperty *prop = class_find_property(klass, name))
            {
                if (!prop->setter)
                {
                    runtime_error("'%s.%s' is read-only", klass->name->chars, name->chars);
                    return -1;
                }
                return property_set(this, prop, receiver, val) ? 1 : -1;
            }
        }
        if (class_idx < 0)
        {
            class_idx = klass->num_fields;
            klass->num_fields = class_idx + 1;
            gc_pause(&gc_);
            klass->field_names = (ObjString **)zen_realloc(
                &gc_, klass->field_names,
                sizeof(ObjString *) * class_idx,
                sizeof(ObjString *) * (class_idx + 1));
            gc_resume(&gc_);
            klass->field_names[class_idx] = name;
        }
        /* Grow the instance's fields; all of them live in the arena. */
        int32_t old_n = inst->num_fields;
        int32_t new_n = class_idx + 1;
        gc_pause(&gc_);
        if (inst->fields_inline)
        {
            Value *detached = (Value *)zen_alloc(&gc_, sizeof(Value) * new_n);
            if (old_n > 0 && inst->fields) /* memcpy(dst, nullptr, 0) is UB */
                memcpy(detached, inst->fields, sizeof(Value) * old_n);
            inst->fields = detached;
            inst->fields_inline = false;
        }
        else
        {
            inst->fields = (Value *)zen_realloc(
                &gc_, inst->fields,
                sizeof(Value) * old_n,
                sizeof(Value) * new_n);
        }
        gc_resume(&gc_);
        for (int32_t fi = old_n; fi < new_n; fi++)
            inst->fields[fi] = val_nil();
        inst->fields[class_idx] = val;
        inst->num_fields = new_n;
        return 1;
    }

    /* OP_EVAL compilation, out of line. A Compiler is ~82 KB and eval needs two
    ** of them; as locals of execute() they inflated its frame to ~170 KB, and
    ** with stack-clash protection every host->script entry probed all of it.
    ** Returns nullptr when neither compile attempt succeeded. */
    ZEN_NOINLINE ObjFunc *VM::compile_eval_source(const char *source)
    {
        Compiler comp;
        ObjFunc *fn = comp.compile_eval(&gc_, this, source, "<eval>", /*silent=*/true);
        if (!fn)
        {
            Compiler comp2;
            fn = comp2.compile_unkept(&gc_, this, source, "<eval>");
        }
        return fn;
    }

#define ZEN_METERED 0
#define ZEN_EXECUTE_NAME execute_plain
#include "vm_execute.inl"
#undef ZEN_METERED
#undef ZEN_EXECUTE_NAME

#define ZEN_METERED 1
#define ZEN_EXECUTE_NAME execute_metered
#include "vm_execute.inl"
#undef ZEN_METERED
#undef ZEN_EXECUTE_NAME

    void VM::execute(ObjFiber *fiber)
    {
        if (__builtin_expect(metered_, 0))
            execute_metered(fiber);
        else
            execute_plain(fiber);
    }

} /* namespace zen */
