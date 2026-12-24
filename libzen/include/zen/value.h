#ifndef ZEN_VALUE_H
#define ZEN_VALUE_H

#include <cmath>
#include "common.h"

namespace zen
{

    /*
    ** Value — tagged union, 16 bytes.
    **
    ** Tipos imediatos (vivem dentro do Value, sem GC):
    **   NIL, BOOL, INT, FLOAT, VEC2, VEC3
    **
    ** Vec2/Vec3 are value types: their float components live inside the
    ** Value itself (x in the 4 bytes that used to be padding after the
    ** tag, y and z in the payload), so a vector costs no allocation and
    ** is invisible to the GC. The numeric types are the contiguous range
    ** NIL..FLOAT: `type <= VAL_FLOAT` ("is_numeric_type") is the one
    ** compare the arithmetic fast paths use, so a vector (or object)
    ** operand falls out of them into the slow branch.
    **
    ** Tipos heap (apontam para GCObject, geridos pelo GC):
    **   OBJ → ObjString, ObjFunc, ObjArray, ObjMap, ObjClass, ObjInstance
    **
    */

    enum ValueType : uint8_t
    {
        VAL_NIL,
        VAL_BOOL,
        VAL_INT,
        VAL_FLOAT,
        VAL_OBJ, /* qualquer objecto no heap (string, func, array...) */
        VAL_PTR, /* raw pointer (não gerido pelo GC) */
        VAL_VEC2, /* 2 x float, inline (vx, as.v.y) */
        VAL_VEC3, /* 3 x float, inline (vx, as.v.y, as.v.z) */
    };

    struct Value
    {
        ValueType type; /* offset 0 */
        float vx;       /* offset 4: x of VAL_VEC2 / VAL_VEC3 (former padding) */
        union
        {
            bool boolean;
            int64_t integer;
            double number;
            Obj *obj;
            void *pointer;
            struct
            {
                float y, z;
            } v; /* y, z of VAL_VEC2 (z == 0) / VAL_VEC3 */
        } as;    /* offset 8 */
    };
    static_assert(sizeof(Value) == 16, "Value must stay 16 bytes");
    static_assert(offsetof(Value, as) == 8, "Value payload must sit at offset 8");
    static_assert(offsetof(Value, vx) == 4, "Value::vx must sit in the padding");

    /* Plain C++ vectors for hosts: what a native takes with as_vec2/as_vec3
    ** and returns with val_vec2/val_vec3. */
    struct Vec2f
    {
        float x, y;
    };
    struct Vec3f
    {
        float x, y, z;
    };

    /* Constructores inline — sem overhead */
    /* The payload is cleared: is_undefined_global() and is_missing_field() read it, and a None built over a stack
    ** slot that held one of those would otherwise be taken for it (a spurious NameError in a debug build). The
    ** interpreter loop keeps val_nil_bare() where a clean nil was measured to cost instructions (see bugs.md 139). */
    inline Value val_nil()
    {
        Value v{};
        return v;
    }
    /* Only the tag; the payload is whatever the slot held. For a nil that is only tested with is_nil(), and for the
    ** interpreter's own hot stores (clear_new_regs, returns, instance defaults). */
    inline Value val_nil_bare()
    {
        Value v;
        v.type = VAL_NIL;
        return v;
    }
    /* What a compile with set_strict(true) (or set_sandbox(true)) puts in a global's slot before anything is assigned to it: a
    ** nil everywhere except OP_CHKDEF. */
    inline Value val_undefined_global()
    {
        Value v;
        v.type = VAL_NIL;
        v.as.integer = (int64_t)0x5A454E5544454630LL;
        return v;
    }
    inline bool is_undefined_global(Value v)
    {
        return v.type == VAL_NIL && v.as.integer == (int64_t)0x5A454E5544454630LL;
    }
    inline Value val_bool(bool b)
    {
        Value v;
        v.type = VAL_BOOL;
        v.as.boolean = b;
        return v;
    }
    inline Value val_int(int64_t i)
    {
        Value v;
        v.type = VAL_INT;
        v.as.integer = i;
        return v;
    }
    inline Value val_float(double d)
    {
        Value v;
        v.type = VAL_FLOAT;
        v.as.number = d;
        return v;
    }
    inline Value val_obj(Obj *o)
    {
        Value v;
        v.type = VAL_OBJ;
        v.as.obj = o;
        return v;
    }
    inline Value val_ptr(void *p)
    {
        Value v;
        v.type = VAL_PTR;
        v.as.pointer = p;
        return v;
    }

    /* In an instance field the instance does not have (added to another instance, or deleted). A nil with a
    ** magic payload, like val_undefined_global(): the unchecked field reads (OP_GETFIELD_IDX, `self.x` in a
    ** method) copy it without a test and a script sees None; every read by name tests for it. */
    inline Value val_missing_field()
    {
        Value v;
        v.type = VAL_NIL;
        v.as.integer = (int64_t)0x5A454E4D49535346LL;
        return v;
    }
    inline bool is_missing_field(Value v) { return v.type == VAL_NIL && v.as.integer == (int64_t)0x5A454E4D49535346LL; }

    /* In ObjClass::field_defaults, a field no class body gave a value (only `self.x = ...` creates it): None in an
    ** instance, not an attribute of the class. */
    inline Value val_unset_default()
    {
        Value v;
        v.type = VAL_NIL;
        v.as.integer = (int64_t)0x5A454E554E534554LL;
        return v;
    }
    inline bool is_unset_default(Value v) { return v.type == VAL_NIL && v.as.integer == (int64_t)0x5A454E554E534554LL; }

    inline Value val_vec2(float x, float y)
    {
        Value v;
        v.type = VAL_VEC2;
        v.vx = x;
        v.as.v.y = y;
        v.as.v.z = 0.0f; /* deterministic: equality and hashing read all three */
        return v;
    }
    inline Value val_vec3(float x, float y, float z)
    {
        Value v;
        v.type = VAL_VEC3;
        v.vx = x;
        v.as.v.y = y;
        v.as.v.z = z;
        return v;
    }
    inline Value val_vec2(Vec2f f) { return val_vec2(f.x, f.y); }
    inline Value val_vec3(Vec3f f) { return val_vec3(f.x, f.y, f.z); }

    /* Type checks */
    inline bool is_nil(Value v) { return v.type == VAL_NIL; }
    inline bool is_bool(Value v) { return v.type == VAL_BOOL; }
    inline bool is_int(Value v) { return v.type == VAL_INT; }
    inline bool is_float(Value v) { return v.type == VAL_FLOAT; }
    inline bool is_obj(Value v) { return v.type == VAL_OBJ; }
    inline bool is_ptr(Value v) { return v.type == VAL_PTR; }
    inline void *as_ptr(Value v) { return v.as.pointer; }
    inline bool is_vec2(Value v) { return v.type == VAL_VEC2; }
    inline bool is_vec3(Value v) { return v.type == VAL_VEC3; }
    inline bool is_vec(Value v) { return v.type >= VAL_VEC2; }
    inline float vec_x(Value v) { return v.vx; }
    inline float vec_y(Value v) { return v.as.v.y; }
    inline float vec_z(Value v) { return v.as.v.z; }
    inline Vec2f as_vec2(Value v) { return Vec2f{v.vx, v.as.v.y}; }
    inline Vec3f as_vec3(Value v) { return Vec3f{v.vx, v.as.v.y, v.as.v.z}; }
    /* nil, bool, int, float: the types that coerce to a number. Objects,
    ** pointers and vectors are above VAL_FLOAT. */
    inline bool is_numeric_type(Value v) { return v.type <= VAL_FLOAT; }

    bool objects_equal(Obj *a, Obj *b);

    /* Truthiness — nil e false são falsy, tudo o resto truthy */
    inline bool is_truthy(Value v)
    {
        switch (v.type)
        {
        case VAL_NIL:   return false;
        case VAL_BOOL:  return v.as.boolean;
        case VAL_INT:   return v.as.integer != 0;
        case VAL_FLOAT: return v.as.number != 0.0;
        case VAL_VEC2:  return v.vx != 0.0f || v.as.v.y != 0.0f;
        case VAL_VEC3:  return v.vx != 0.0f || v.as.v.y != 0.0f || v.as.v.z != 0.0f;
        default:        return true; /* objects: refined in is_truthy_full() */
        }
    }

    /* Conversão numérica */
    inline double to_number(Value v)
    {
        if (v.type == VAL_INT)
            return (double)v.as.integer;
        if (v.type == VAL_FLOAT)
            return v.as.number;
        if (v.type == VAL_BOOL)
            return v.as.boolean ? 1.0 : 0.0; /* bool is a number, as in Python */
        return 0.0;
    }

    /* NaN/inf tests without <cmath>'s std:: overloads. */
    inline bool zen_isnan(double d) { return d != d; }
    inline bool zen_isinf(double d) { return d == HUGE_VAL || d == -HUGE_VAL; }
    inline bool zen_isfinite(double d) { return d == d && d != HUGE_VAL && d != -HUGE_VAL; }

    /* int, float or bool: the operands arithmetic and == accept as numbers. */
    inline bool is_numeric_like(Value v)
    {
        return v.type == VAL_INT || v.type == VAL_FLOAT || v.type == VAL_BOOL;
    }
    /* Ordering of two values as Python defines it for numbers, strings and
    ** lists (lexicographic, recursive). 0 for incomparable values. */
    int values_compare(Value a, Value b);
    /* Python's repr of a float: the shortest string that reads back to the
    ** same double, always with a '.' or an exponent (1.0, 0.1, 1e-05, inf). */
    int format_float_py(double d, char *buf, size_t cap);
    /* Same for a float32: the shortest string that reads back to the same
    ** float (0.1f prints 0.1, not 0.10000000149011612). */
    int format_float32_py(float f, char *buf, size_t cap);
    /* "Vec2(1.0, 2.0)" / "Vec3(1.0, 2.0, 3.0)" for a vector value. */
    int format_vec_py(Value v, char *buf, size_t cap);

    /* Conversão para inteiro (bitwise ops) */
    inline int64_t to_integer(Value v)
    {
        if (v.type == VAL_INT)
            return v.as.integer;
        if (v.type == VAL_FLOAT)
            return (int64_t)v.as.number;
        if (v.type == VAL_BOOL)
            return v.as.boolean ? 1 : 0;
        return 0;
    }

    /* An int against a float exactly, as Python does (2**63 - 1 < 2.0**63): -1, 0, 1, or 2 when f is nan. */
    inline int compare_int_float(int64_t i, double f)
    {
        if (f != f)
            return 2;
        if (f >= 9223372036854775808.0)
            return -1;
        if (f < -9223372036854775808.0)
            return 1;
        const int64_t t = (int64_t)f;
        if (i != t)
            return i < t ? -1 : 1;
        const double ft = (double)t;
        return f > ft ? -1 : (f < ft ? 1 : 0);
    }

    /* Two numbers (bools as 0/1): -1, 0, 1, or 2 when unordered (a nan). */
    inline int compare_numbers(Value a, Value b)
    {
        if (a.type == VAL_FLOAT && b.type == VAL_FLOAT)
            return a.as.number < b.as.number ? -1 : a.as.number > b.as.number ? 1 : a.as.number == b.as.number ? 0 : 2;
        if (a.type != VAL_FLOAT && b.type != VAL_FLOAT)
        {
            const int64_t x = to_integer(a), y = to_integer(b);
            return x < y ? -1 : (x > y ? 1 : 0);
        }
        if (b.type == VAL_FLOAT)
            return compare_int_float(to_integer(a), b.as.number);
        const int c = compare_int_float(to_integer(b), a.as.number);
        return c == 2 ? 2 : -c;
    }

    inline bool numbers_less(Value a, Value b, bool or_equal)
    {
        const int c = compare_numbers(a, b);
        return or_equal ? c <= 0 : c < 0;
    }

    /* Comparação de igualdade — fast path for int (most common in tables) */
    inline bool values_equal(Value a, Value b)
    {
        if (a.type == b.type) {
            if (__builtin_expect(a.type == VAL_INT, 1))
                return a.as.integer == b.as.integer;
            switch (a.type)
            {
            case VAL_NIL:
                return true;
            case VAL_BOOL:
                return a.as.boolean == b.as.boolean;
            case VAL_INT:
                __builtin_unreachable();
            case VAL_FLOAT:
                return a.as.number == b.as.number;
            case VAL_OBJ:
                return objects_equal(a.as.obj, b.as.obj);
            case VAL_PTR:
                return a.as.pointer == b.as.pointer;
            case VAL_VEC2:
                return a.vx == b.vx && a.as.v.y == b.as.v.y;
            case VAL_VEC3:
                return a.vx == b.vx && a.as.v.y == b.as.v.y && a.as.v.z == b.as.v.z;
            }
        }
        /* Mixed numbers: int/float by value, bool as 0/1 (True == 1 in Python) */
        if (is_numeric_like(a) && is_numeric_like(b))
        {
            const double x = to_number(a), y = to_number(b);
            if (x != y)
                return false;
            /* equal as doubles: an int equals a float only if the float holds it exactly (2**63 - 1 != 2.0**63) */
            if (a.type == VAL_INT && b.type == VAL_FLOAT)
                return y < 9223372036854775808.0 && (int64_t)y == a.as.integer;
            if (b.type == VAL_INT && a.type == VAL_FLOAT)
                return x < 9223372036854775808.0 && (int64_t)x == b.as.integer;
            return true;
        }
        return false;
    }

    /* Deep equality for == operator (compares array/map contents recursively) */
    bool values_deep_equal(Value a, Value b);
    bool is_builtin_type_name(const char *name); /* a type that is a function here: int, str, list... */

} /* namespace zen */

#endif /* ZEN_VALUE_H */
