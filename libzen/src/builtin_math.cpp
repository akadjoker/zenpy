/* =========================================================
** builtin_math.cpp — math module for Zen
**
** Usage:
**   import math
**   math.sin(x), math.sqrt(x), math.pi, ...
**
**   from math import sin, cos, pi
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include <cmath>
#include <cstdlib>
#include <ctime>
#include <cstdint>

namespace zen
{

    /* The number in v (a bool counts), false for anything else. */
    static ZEN_ALWAYS_INLINE bool math_num(Value v, double *out)
    {
        if (__builtin_expect(v.type == VAL_FLOAT, 1))
            *out = v.as.number;
        else if (v.type == VAL_INT)
            *out = (double)v.as.integer;
        else if (v.type == VAL_BOOL)
            *out = v.as.boolean ? 1.0 : 0.0;
        else
            return false;
        return true;
    }

    /* args[0] = args[0].name(), for an object that has it: 1 done, 0 it has not, -1 the error is set */
    static ZEN_NOINLINE int math_own_method(VM *vm, const char *name, Value *arg)
    {
        Value fn, none = val_nil();
        if (!is_instance(*arg) || !vm->find_instance_method(*arg, name, &fn))
            return 0;
        const Value result = vm->call_method(*arg, fn, &none, 0);
        if (vm->had_error())
            return -1;
        *arg = result;
        return 1;
    }

    ZEN_SMALL_BEGIN
    /* What is not a plain number: an object with __float__ becomes one (true, when all of them do); the rest is an error. */
    static ZEN_NOINLINE bool math_numbers_slow(VM *vm, const char *name, Value *args, int nargs, int n, double *x)
    {
        bool ok = nargs == n;
        for (int i = 0; i < n && ok; i++)
        {
            if (math_own_method(vm, "__float__", &args[i]) < 0)
                return false;
            ok = math_num(args[i], &x[i]);
        }
        if (ok)
            return true;
        if (nargs != n)
            vm->runtime_error("TypeError: %s() takes %d argument%s (%d given)", name, n, n == 1 ? "" : "s", nargs);
        else
            for (int i = 0; i < n; i++)
                if (!is_numeric_like(args[i]))
                {
                    vm->runtime_error("TypeError: %s() expects a number, got %s", name, zen_type_name(args[i]));
                    break;
                }
        return false;
    }

    ZEN_SMALL_END
    /* The `n` arguments of a fixed-arity math function as numbers (the call does not count them). */
    static ZEN_ALWAYS_INLINE bool math_numbers(VM *vm, const char *name, Value *args, int nargs, int n, double *x)
    {
        bool ok = nargs == n;
        for (int i = 0; i < n && ok; i++)
            ok = math_num(args[i], &x[i]);
        return __builtin_expect(ok, 1) || math_numbers_slow(vm, name, args, nargs, n, x);
    }

#define MATH_1(name, fn)                                        \
    static int nat_math_##name(VM *vm, Value *args, int nargs)  \
    {                                                           \
        double x[1];                                            \
        if (!math_numbers(vm, #name, args, nargs, 1, x))        \
            return -1;                                          \
        args[0] = val_float(fn(x[0]));                          \
        return 1;                                               \
    }

#define MATH_2(name, fn)                                        \
    static int nat_math_##name(VM *vm, Value *args, int nargs)  \
    {                                                           \
        double x[2];                                            \
        if (!math_numbers(vm, #name, args, nargs, 2, x))        \
            return -1;                                          \
        args[0] = val_float(fn(x[0], x[1]));                    \
        return 1;                                               \
    }

#define MATH_1_RANGE(name, fn)                                                  \
    static int nat_math_##name(VM *vm, Value *args, int nargs)                  \
    {                                                                           \
        double x[1];                                                            \
        if (!math_numbers(vm, #name, args, nargs, 1, x))                        \
            return -1;                                                          \
        double r = fn(x[0]);                                                    \
        if (__builtin_expect(std::isinf(r) && std::isfinite(x[0]), 0))         \
        {                                                                       \
            vm->runtime_error("OverflowError: math range error");               \
            return -1;                                                          \
        }                                                                       \
        args[0] = val_float(r);                                                 \
        return 1;                                                               \
    }

    /* One body for the functions that no loop of a game calls: 25 bytes each, and not 150. */
    static ZEN_NOINLINE int math_rare(VM *vm, const char *name, Value *args, int nargs, double (*fn)(double))
    {
        double x[1];
        if (!math_numbers(vm, name, args, nargs, 1, x))
            return -1;
        const double r = fn(x[0]);
        if (std::isinf(r) && std::isfinite(x[0]) && (fn == (double (*)(double))::sinh || fn == (double (*)(double))::cosh ||
                                                     fn == (double (*)(double))::expm1 || fn == (double (*)(double))::exp2))
        {
            vm->runtime_error("OverflowError: math range error");
            return -1;
        }
        args[0] = val_float(r);
        return 1;
    }
#define MATH_RARE(name, fn) \
    static int nat_math_##name(VM *vm, Value *args, int nargs) { return math_rare(vm, #name, args, nargs, fn); }

    MATH_1(sin, ::sin)
    MATH_1(cos, ::cos)
    MATH_1(tan, ::tan)
    MATH_1(asin, ::asin)
    MATH_1(acos, ::acos)
    MATH_1(atan, ::atan)
    MATH_2(atan2, ::atan2)
    MATH_1(sqrt, ::sqrt)
    MATH_RARE(cbrt, ::cbrt)
    MATH_1_RANGE(exp, ::exp)
    static int nat_math_log(VM *vm, Value *args, int nargs)
    {
        double x[2];
        if (!math_numbers(vm, "log", args, nargs, nargs == 2 ? 2 : 1, x))
            return -1;
        double r = ::log(x[0]);
        if (nargs == 2)
            r = r / ::log(x[1]);
        args[0] = val_float(r);
        return 1;
    }
    MATH_RARE(log2, ::log2)
    MATH_RARE(log10, ::log10)
#define MATH_TO_INT(name, fn)                                                 \
    static int nat_math_##name(VM *vm, Value *args, int nargs)                \
    {                                                                         \
        if (nargs == 1 && is_int(args[0]))                                    \
            return 1;                                                         \
        double x[1];                                                          \
        if (nargs != 1 || !math_num(args[0], x))                              \
        {                                                                     \
            const int own = nargs == 1 ? math_own_method(vm, "__" #name "__", args) : 0; \
            if (own != 0)                                                     \
                return own;                                                   \
            if (!math_numbers(vm, #name, args, nargs, 1, x))                  \
                return -1;                                                    \
        }                                                                     \
        const double r = fn(x[0]);                                            \
        if (r != r)                                                           \
        {                                                                     \
            vm->runtime_error("ValueError: cannot convert float NaN to integer"); \
            return -1;                                                        \
        }                                                                     \
        if (r >= 9223372036854775808.0 || r < -9223372036854775808.0)        \
        {                                                                     \
            vm->runtime_error("OverflowError: " #name "() cannot convert %g to a 64-bit integer", r); \
            return -1;                                                        \
        }                                                                     \
        args[0] = val_int((int64_t)r);                                        \
        return 1;                                                             \
    }

    MATH_TO_INT(ceil, ::ceil)
    MATH_TO_INT(floor, ::floor)
    static int nat_math_pow(VM *vm, Value *args, int nargs)
    {
        double x[2];
        if (!math_numbers(vm, "pow", args, nargs, 2, x))
            return -1;
        if (x[0] == 0.0 && x[1] < 0.0)
        {
            vm->runtime_error("ValueError: math domain error");
            return -1;
        }
        double r = ::pow(x[0], x[1]);
        if (__builtin_expect(std::isinf(r) && std::isfinite(x[0]) && std::isfinite(x[1]), 0))
        {
            vm->runtime_error("OverflowError: math range error");
            return -1;
        }
        args[0] = val_float(r);
        return 1;
    }
    MATH_1(abs, ::fabs)

    static int nat_math_round(VM *vm, Value *args, int nargs)
    {
        double x[1];
        if (!math_numbers(vm, "round", args, nargs, 1, x))
            return -1;
        args[0] = val_float(::round(x[0]));
        return 1;
    }

    static int nat_math_min(VM *vm, Value *args, int nargs)
    {
        double x[2];
        if (!math_numbers(vm, "min", args, nargs, 2, x))
            return -1;
        double a = x[0];
        double b = x[1];
        args[0] = val_float(a < b ? a : b);
        return 1;
    }

    static int nat_math_max(VM *vm, Value *args, int nargs)
    {
        double x[2];
        if (!math_numbers(vm, "max", args, nargs, 2, x))
            return -1;
        double a = x[0];
        double b = x[1];
        args[0] = val_float(a > b ? a : b);
        return 1;
    }

    static int nat_math_clamp(VM *vm, Value *args, int nargs)
    {
        double x[3];
        if (!math_numbers(vm, "clamp", args, nargs, 3, x))
            return -1;
        double v = x[0];
        double lo = x[1];
        double hi = x[2];
        if (v < lo)
            v = lo;
        if (v > hi)
            v = hi;
        args[0] = val_float(v);
        return 1;
    }

    static int nat_math_lerp(VM *vm, Value *args, int nargs)
    {
        double x[3];
        if (!math_numbers(vm, "lerp", args, nargs, 3, x))
            return -1;
        double a = x[0];
        double b = x[1];
        double t = x[2];
        args[0] = val_float(a + (b - a) * t);
        return 1;
    }

    ZEN_SMALL_BEGIN
    static int nat_math_hermite(VM *vm, Value *args, int nargs)
    {
        double x[5];
        if (!math_numbers(vm, "hermite", args, nargs, 5, x))
            return -1;
        double value1 = x[0];
        double tangent1 = x[1];
        double value2 = x[2];
        double tangent2 = x[3];
        double amount = x[4];

        if (amount == 0.0)
        {
            args[0] = val_float(value1);
            return 1;
        }
        if (amount == 1.0)
        {
            args[0] = val_float(value2);
            return 1;
        }

        double s2 = amount * amount;
        double s3 = s2 * amount;
        double result = (2.0 * value1 - 2.0 * value2 + tangent2 + tangent1) * s3 + (3.0 * value2 - 3.0 * value1 - 2.0 * tangent1 - tangent2) * s2 + tangent1 * amount + value1;
        args[0] = val_float(result);
        return 1;
    }

    ZEN_SMALL_END
    static int nat_math_smooth_step(VM *vm, Value *args, int nargs)
    {
        double x[3];
        if (!math_numbers(vm, "smooth_step", args, nargs, 3, x))
            return -1;
        double value1 = x[0];
        double value2 = x[1];
        double amount = x[2];
        if (amount < 0.0)
            amount = 0.0;
        if (amount > 1.0)
            amount = 1.0;

        double s2 = amount * amount;
        double s3 = s2 * amount;
        args[0] = val_float((2.0 * value1 - 2.0 * value2) * s3 + (3.0 * value2 - 3.0 * value1) * s2 + value1);
        return 1;
    }

    ZEN_SMALL_BEGIN
    static int nat_math_ping_pong(VM *vm, Value *args, int nargs)
    {
        double x[2];
        if (!math_numbers(vm, "ping_pong", args, nargs, 2, x))
            return -1;
        double t = x[0];
        double length = x[1];
        if (length <= 0.0)
        {
            args[0] = val_float(0.0);
            return 1;
        }

        double wrapped = fmod(t, length * 2.0);
        if (wrapped < 0.0)
            wrapped += length * 2.0;
        args[0] = val_float(length - fabs(wrapped - length));
        return 1;
    }

    ZEN_SMALL_END
    static double shortest_angle_delta(double from_deg, double to_deg)
    {
        double delta = to_deg - from_deg;
        while (delta > 180.0)
            delta -= 360.0;
        while (delta < -180.0)
            delta += 360.0;
        return delta;
    }

    static int nat_math_angle_delta(VM *vm, Value *args, int nargs)
    {
        double x[2];
        if (!math_numbers(vm, "angle_delta", args, nargs, 2, x))
            return -1;
        args[0] = val_float(shortest_angle_delta(x[0], x[1]));
        return 1;
    }

    static int nat_math_lerp_angle(VM *vm, Value *args, int nargs)
    {
        double x[3];
        if (!math_numbers(vm, "lerp_angle", args, nargs, 3, x))
            return -1;
        double current = x[0];
        double target = x[1];
        double t = x[2];
        args[0] = val_float(current + shortest_angle_delta(current, target) * t);
        return 1;
    }

    /* random()        → float in [0, 1)
       random(max)     → float in [0, max)
       random(min,max) → float in [min, max) */
    static int nat_math_random(VM *vm, Value *args, int nargs)
    {
        (void)vm;
        /* xorshift64*, one state per thread: libc rand() is one generator shared by every VM */
        static thread_local uint64_t state = 0;
        if (state == 0)
            state = ((uint64_t)(uintptr_t)&state ^ (uint64_t)time(nullptr)) * 0x9E3779B97F4A7C15ULL | 1ULL;
        state ^= state >> 12;
        state ^= state << 25;
        state ^= state >> 27;
        const uint64_t bits = (state * 0x2545F4914F6CDD1DULL) >> 11;
        double r = (double)bits * (1.0 / 9007199254740992.0);
        double lim[2];
        if (nargs > 2 || (nargs > 0 && !math_numbers(vm, "random", args, nargs, nargs, lim)))
        {
            if (nargs > 2)
                vm->runtime_error("TypeError: random() takes at most 2 arguments (%d given)", nargs);
            return -1;
        }
        if (nargs == 0) {
            args[0] = val_float(r);
        } else if (nargs == 1) {
            double mx = to_number(args[0]);
            args[0] = val_float(r * mx);
        } else {
            double mn = to_number(args[0]);
            double mx = to_number(args[1]);
            args[0] = val_float(mn + r * (mx - mn));
        }
        return 1;
    }

    static ZEN_NOINLINE int math_hypot_n(VM *vm, Value *args, int nargs)
    {
        for (int i = 0; i < nargs; i++)
            if (!is_numeric_like(args[i]) && (math_own_method(vm, "__float__", &args[i]) < 0 || !is_numeric_like(args[i])))
            {
                if (vm->had_error())
                    return -1;
                vm->runtime_error("TypeError: hypot() expects numbers, got %s", zen_type_name(args[i]));
                return -1;
            }
        double maxv = 0.0;
        bool nan = false;
        for (int i = 0; i < nargs; i++)
        {
            const double d = ::fabs(to_number(args[i]));
            nan = nan || zen_isnan(d);
            if (d > maxv)
                maxv = d;
        }
        if (zen_isinf(maxv) || nan || maxv == 0.0)
        {
            args[0] = val_float(zen_isinf(maxv) ? maxv : nan ? (double)NAN : 0.0);
            return 1;
        }
        double sum = 0.0;
        for (int i = 0; i < nargs; i++)
        {
            const double d = to_number(args[i]) / maxv;
            sum += d * d;
        }
        args[0] = val_float(::sqrt(sum) * maxv);
        return 1;
    }

    /* hypot(*xs): the length of the vector xs, as Python 3.8 */
    static int nat_math_hypot(VM *vm, Value *args, int nargs)
    {
        double a, b;
        if (__builtin_expect(nargs == 2 && math_num(args[0], &a) && math_num(args[1], &b), 1))
        {
            args[0] = val_float(::hypot(a, b));
            return 1;
        }
        return math_hypot_n(vm, args, nargs);
    }

    /* zen_isnan(x) */
    static int nat_math_isnan(VM *vm, Value *args, int nargs)
    {
        double x[1];
        if (!math_numbers(vm, "isnan", args, nargs, 1, x))
            return -1;
        args[0] = val_bool(zen_isnan(x[0]));
        return 1;
    }

    /* zen_isinf(x) */
    static int nat_math_isinf(VM *vm, Value *args, int nargs)
    {
        double x[1];
        if (!math_numbers(vm, "isinf", args, nargs, 1, x))
            return -1;
        args[0] = val_bool(zen_isinf(x[0]));
        return 1;
    }

    static int nat_math_radians(VM *vm, Value *args, int nargs)
    {
        double x[1];
        if (!math_numbers(vm, "radians", args, nargs, 1, x))
            return -1;
        args[0] = val_float(x[0] * (3.14159265358979323846 / 180.0));
        return 1;
    }

    static int nat_math_degrees(VM *vm, Value *args, int nargs)
    {
        double x[1];
        if (!math_numbers(vm, "degrees", args, nargs, 1, x))
            return -1;
        args[0] = val_float(x[0] * (180.0 / 3.14159265358979323846));
        return 1;
    }


    MATH_1(fabs, ::fabs)
    MATH_RARE(sinh, ::sinh)
    MATH_RARE(cosh, ::cosh)
    MATH_RARE(tanh, ::tanh)
    MATH_RARE(asinh, ::asinh)
    MATH_RARE(acosh, ::acosh)
    MATH_RARE(atanh, ::atanh)
    MATH_RARE(log1p, ::log1p)
    MATH_RARE(expm1, ::expm1)
    MATH_RARE(exp2, ::exp2)
    MATH_RARE(erf, ::erf)
    MATH_RARE(erfc, ::erfc)
    MATH_RARE(gamma, ::tgamma)
    MATH_RARE(lgamma, ::lgamma)
    MATH_2(copysign, ::copysign)
    MATH_2(fmod, ::fmod)
    MATH_2(remainder, ::remainder)
    MATH_2(nextafter, ::nextafter)
    MATH_TO_INT(trunc, ::trunc)

    static int nat_math_isfinite(VM *vm, Value *args, int nargs)
    {
        double x[1];
        if (!math_numbers(vm, "isfinite", args, nargs, 1, x))
            return -1;
        args[0] = val_bool(zen_isfinite(x[0]));
        return 1;
    }

    ZEN_SMALL_BEGIN
    static int nat_math_ldexp(VM *vm, Value *args, int nargs)
    {
        double x[2];
        if (!math_numbers(vm, "ldexp", args, nargs, 2, x))
            return -1;
        if (!is_int(args[1]))
        {
            vm->runtime_error("ldexp() expects an integer exponent");
            return -1;
        }
        const int64_t e = args[1].as.integer;
        const int clamped = e > 100000 ? 100000 : (e < -100000 ? -100000 : (int)e);
        args[0] = val_float(::ldexp(x[0], clamped));
        return 1;
    }

    static int nat_math_ulp(VM *vm, Value *args, int nargs)
    {
        double v[1];
        if (!math_numbers(vm, "ulp", args, nargs, 1, v))
            return -1;
        const double x = ::fabs(v[0]);
        if (zen_isnan(x) || zen_isinf(x))
        {
            args[0] = val_float(x);
            return 1;
        }
        const double up = ::nextafter(x, HUGE_VAL);
        args[0] = val_float(zen_isinf(up) ? x - ::nextafter(x, 0.0) : up - x);
        return 1;
    }

    ZEN_SMALL_END
    static Value math_pair(VM *vm, Value first, Value second)
    {
        GC *gc = &vm->get_gc();
        ObjArray *r = new_tuple(gc, 2);
        array_push(gc, r, first);
        array_push(gc, r, second);
        return val_obj((Obj *)r);
    }

    ZEN_SMALL_BEGIN
    static int nat_math_modf(VM *vm, Value *args, int nargs)
    {
        double x[1];
        if (!math_numbers(vm, "modf", args, nargs, 1, x))
            return -1;
        double ip;
        const double fp = ::modf(x[0], &ip);
        args[0] = math_pair(vm, val_float(fp), val_float(ip));
        return 1;
    }

    static int nat_math_frexp(VM *vm, Value *args, int nargs)
    {
        double x[1];
        if (!math_numbers(vm, "frexp", args, nargs, 1, x))
            return -1;
        int e;
        const double m = ::frexp(x[0], &e);
        args[0] = math_pair(vm, val_float(m), val_int(e));
        return 1;
    }

    static int nat_math_isclose(VM *vm, Value *args, int nargs)
    {
        if (nargs != 2)
        {
            vm->runtime_error("isclose() takes exactly 2 positional arguments (%d given)", nargs);
            return -1;
        }
        double rel_tol = 1e-09, abs_tol = 0.0;
        if (ObjMap *kw = vm->kwargs())
        {
            bool found;
            Value v = map_get(kw, val_obj((Obj *)vm->make_string("rel_tol")), &found);
            if (found)
                rel_tol = to_number(v);
            v = map_get(kw, val_obj((Obj *)vm->make_string("abs_tol")), &found);
            if (found)
                abs_tol = to_number(v);
        }
        if (rel_tol < 0.0 || abs_tol < 0.0)
        {
            vm->runtime_error("tolerances must be non-negative");
            return -1;
        }
        double ab[2];
        if (!math_numbers(vm, "isclose", args, 2, 2, ab))
            return -1;
        const double a = ab[0], b = ab[1];
        bool close;
        if (a == b)
            close = true;
        else if (zen_isinf(a) || zen_isinf(b))
            close = false;
        else
        {
            const double diff = ::fabs(b - a);
            close = (diff <= ::fabs(rel_tol * b)) || (diff <= ::fabs(rel_tol * a)) || diff <= abs_tol;
        }
        args[0] = val_bool(close);
        return 1;
    }

    ZEN_SMALL_END
    static bool math_int_args(VM *vm, const char *who, Value *args, int n)
    {
        for (int i = 0; i < n; i++)
        {
            if (!is_int(args[i]) && !is_bool(args[i]))
            {
                vm->runtime_error("TypeError: %s(): '%s' object cannot be interpreted as an integer", who, zen_type_name(args[i]));
                return false;
            }
        }
        return true;
    }

    static uint64_t math_gcd_u(uint64_t a, uint64_t b)
    {
        while (b)
        {
            const uint64_t t = a % b;
            a = b;
            b = t;
        }
        return a;
    }

    static uint64_t math_abs_u(int64_t v) { return v < 0 ? 0 - (uint64_t)v : (uint64_t)v; }

    ZEN_SMALL_BEGIN
    static int nat_math_gcd(VM *vm, Value *args, int nargs)
    {
        if (!math_int_args(vm, "gcd", args, nargs))
            return 0;
        uint64_t g = 0;
        for (int i = 0; i < nargs; i++)
            g = math_gcd_u(g, math_abs_u(to_integer(args[i])));
        if (g > (uint64_t)INT64_MAX)
        {
            vm->runtime_error("OverflowError: gcd() result does not fit in 64 bits");
            return -1;
        }
        args[0] = val_int((int64_t)g);
        return 1;
    }

    static int nat_math_lcm(VM *vm, Value *args, int nargs)
    {
        if (!math_int_args(vm, "lcm", args, nargs))
            return 0;
        uint64_t l = 1;
        for (int i = 0; i < nargs; i++)
        {
            const uint64_t v = math_abs_u(to_integer(args[i]));
            if (v == 0)
            {
                l = 0;
                break;
            }
            const uint64_t g = math_gcd_u(l, v);
            const uint64_t q = l / g;
            if (q > (uint64_t)INT64_MAX / v)
            {
                vm->runtime_error("OverflowError: lcm() result does not fit in 64 bits");
                return -1;
            }
            l = q * v;
        }
        args[0] = val_int((int64_t)l);
        return 1;
    }

    static int nat_math_isqrt(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        if (!math_int_args(vm, "isqrt", args, 1))
            return 0;
        const int64_t n = to_integer(args[0]);
        if (n < 0)
        {
            vm->runtime_error("ValueError: isqrt() argument must be nonnegative");
            return -1;
        }
        uint64_t r = (uint64_t)::sqrt((double)n);
        while (r * r > (uint64_t)n)
            r--;
        while ((r + 1) * (r + 1) <= (uint64_t)n)
            r++;
        args[0] = val_int((int64_t)r);
        return 1;
    }

    ZEN_SMALL_END
    static bool math_mul_checked(uint64_t a, uint64_t b, uint64_t *out)
    {
        if (a != 0 && b > (uint64_t)INT64_MAX / a)
            return false;
        *out = a * b;
        return true;
    }

    ZEN_SMALL_BEGIN
    static int nat_math_factorial(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        if (!math_int_args(vm, "factorial", args, 1))
            return 0;
        const int64_t n = to_integer(args[0]);
        if (n < 0)
        {
            vm->runtime_error("ValueError: factorial() not defined for negative values");
            return -1;
        }
        uint64_t r = 1;
        for (int64_t i = 2; i <= n; i++)
        {
            if (!math_mul_checked(r, (uint64_t)i, &r))
            {
                vm->runtime_error("OverflowError: factorial() result does not fit in 64 bits");
                return -1;
            }
        }
        args[0] = val_int((int64_t)r);
        return 1;
    }

    ZEN_SMALL_END
    static bool math_perm_comb(VM *vm, const char *who, int64_t n, int64_t k, bool comb, int64_t *out)
    {
        if (n < 0 || k < 0)
        {
            vm->runtime_error("ValueError: %s must be a non-negative integer", n < 0 ? "n" : "k");
            return false;
        }
        if (k > n)
        {
            *out = 0;
            return true;
        }
        if (comb && k > n - k)
            k = n - k;
        uint64_t r = 1;
        for (int64_t i = 1; i <= k; i++)
        {
            uint64_t prod;
            if (comb)
            {
                const uint64_t factor = (uint64_t)(n - k + i);
                const uint64_t g = math_gcd_u(r, (uint64_t)i);
                const uint64_t reduced = r / g;
                const uint64_t divisor = (uint64_t)i / g;
                if (!math_mul_checked(reduced, factor / divisor, &prod))
                    prod = 0, vm->runtime_error("OverflowError: %s() result does not fit in 64 bits", who);
                if (prod == 0)
                    return false;
            }
            else if (!math_mul_checked(r, (uint64_t)(n - i + 1), &prod))
            {
                vm->runtime_error("OverflowError: %s() result does not fit in 64 bits", who);
                return false;
            }
            r = prod;
        }
        *out = (int64_t)r;
        return true;
    }

    ZEN_SMALL_BEGIN
    static int nat_math_comb(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        if (!math_int_args(vm, "comb", args, 2))
            return 0;
        int64_t r;
        if (!math_perm_comb(vm, "comb", to_integer(args[0]), to_integer(args[1]), true, &r))
            return 0;
        args[0] = val_int(r);
        return 1;
    }

    static int nat_math_perm(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || nargs > 2)
        {
            vm->runtime_error("perm expected 1 or 2 arguments, got %d", nargs);
            return -1;
        }
        if (nargs == 1)
            return nat_math_factorial(vm, args, 1);
        if (!math_int_args(vm, "perm", args, 2))
            return 0;
        int64_t r;
        if (!math_perm_comb(vm, "perm", to_integer(args[0]), to_integer(args[1]), false, &r))
            return 0;
        args[0] = val_int(r);
        return 1;
    }

    /* The numbers of any iterable: arg is replaced by the list they are in. */
    static bool math_iterable_items(VM *vm, Value *arg, Value **items, int *count)
    {
        if (!is_array(*arg) && !zen_spread_to_array(vm, *arg, arg))
            return false;
        *items = as_array(*arg)->data;
        *count = arr_count(as_array(*arg));
        for (int i = 0; i < *count; i++)
            if (!is_numeric_like((*items)[i]))
            {
                vm->runtime_error("TypeError: must be real number, not %s", zen_type_name((*items)[i]));
                return false;
            }
        return true;
    }

    /* The sum of the infinities alone, as CPython keeps it: a nan among the numbers is no error. */
    static bool inf_minus_inf(const Value *items, int n)
    {
        double sum = 0.0;
        for (int i = 0; i < n; i++)
        {
            const double x = to_number(items[i]);
            if (x == x && !zen_isfinite(x))
                sum += x;
        }
        return sum != sum;
    }

    static int nat_math_fsum(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        Value *items;
        int n;
        if (!math_iterable_items(vm, &args[0], &items, &n))
            return 0;
        double partials[64];
        int np = 0;
        double special = 0.0;
        bool infinite = false;
        for (int i = 0; i < n; i++)
        {
            double x = to_number(items[i]);
            if (!zen_isfinite(x))
            {
                special += x;
                infinite = infinite || x == x;
                continue;
            }
            int m = 0;
            for (int j = 0; j < np; j++)
            {
                double y = partials[j];
                if (::fabs(x) < ::fabs(y))
                {
                    const double t = x;
                    x = y;
                    y = t;
                }
                const double hi = x + y;
                const double lo = y - (hi - x);
                if (lo != 0.0)
                    partials[m++] = lo;
                x = hi;
            }
            if (!zen_isfinite(x)) /* the parts of an endless sum would never end either */
            {
                vm->runtime_error("OverflowError: intermediate overflow in fsum");
                return -1;
            }
            partials[m++] = x;
            np = m;
        }
        if (special != special && infinite && inf_minus_inf(items, n))
        {
            vm->runtime_error("ValueError: -inf + inf in fsum");
            return -1;
        }
        double result = special;
        if (special == 0.0 && np > 0)
        {
            /* from the largest down, until a part no longer fits; what is left only decides a tie (as CPython) */
            double lo = 0.0;
            result = partials[--np];
            while (np > 0 && lo == 0.0)
            {
                const double x = result, y = partials[--np];
                result = x + y;
                lo = y - (result - x);
            }
            if (np > 0 && ((lo < 0.0 && partials[np - 1] < 0.0) || (lo > 0.0 && partials[np - 1] > 0.0)))
            {
                const double y = lo * 2.0, x = result + y;
                if (y == x - result)
                    result = x;
            }
        }
        args[0] = val_float(result);
        return 1;
    }

    static int nat_math_prod(VM *vm, Value *args, int nargs)
    {
        Value *items;
        int n;
        if (!math_iterable_items(vm, &args[0], &items, &n))
            return 0;
        Value acc = val_int(1);
        if (nargs > 1)
            acc = args[1];
        else if (ObjMap *kw = vm->kwargs())
        {
            bool found;
            Value v = map_get(kw, val_obj((Obj *)vm->make_string("start")), &found);
            if (found)
                acc = v;
        }
        if (!is_numeric_like(acc))
        {
            vm->runtime_error("TypeError: must be real number, not %s", zen_type_name(acc));
            return -1;
        }
        for (int i = 0; i < n; i++)
        {
            if (!is_float(acc) && !is_float(items[i]))
            {
                int64_t r;
                if (mul_overflow_i64(to_integer(acc), to_integer(items[i]), &r))
                {
                    vm->runtime_error("OverflowError: prod() result does not fit in 64 bits");
                    return -1;
                }
                acc = val_int(r);
            }
            else
                acc = val_float(to_number(acc) * to_number(items[i]));
        }
        args[0] = acc;
        return 1;
    }

    static int nat_math_dist(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        Value *p;
        Value *q;
        int np, nq;
        if (!math_iterable_items(vm, &args[0], &p, &np) || !math_iterable_items(vm, &args[1], &q, &nq))
            return 0;
        if (np != nq)
        {
            vm->runtime_error("ValueError: both points must have the same number of dimensions");
            return -1;
        }
        double maxv = 0.0;
        for (int i = 0; i < np; i++)
        {
            const double d = ::fabs(to_number(p[i]) - to_number(q[i]));
            if (d > maxv)
                maxv = d;
        }
        if (maxv == 0.0 || zen_isinf(maxv) || zen_isnan(maxv))
        {
            args[0] = val_float(maxv);
            return 1;
        }
        double sum = 0.0;
        for (int i = 0; i < np; i++)
        {
            const double d = (to_number(p[i]) - to_number(q[i])) / maxv;
            sum += d * d;
        }
        args[0] = val_float(::sqrt(sum) * maxv);
        return 1;
    }
    ZEN_SMALL_END

    /* ----- function table ----- */

    /* All of these compute a number into args[0] and allocate nothing, so they
** are safe to run with the collector live. Without the flag every call is
** wrapped in gc_pause/gc_resume, which is pure overhead on the hot path a
** script takes when it drives engine code. */
static const NativeReg math_functions[] = {
        {"sin", nat_math_sin, 1, ZEN_NATIVE_GC_SAFE},
        {"cos", nat_math_cos, 1, ZEN_NATIVE_GC_SAFE},
        {"tan", nat_math_tan, 1, ZEN_NATIVE_GC_SAFE},
        {"asin", nat_math_asin, 1, ZEN_NATIVE_GC_SAFE},
        {"acos", nat_math_acos, 1, ZEN_NATIVE_GC_SAFE},
        {"atan", nat_math_atan, 1, ZEN_NATIVE_GC_SAFE},
        {"atan2", nat_math_atan2, 2, ZEN_NATIVE_GC_SAFE},
        {"sqrt", nat_math_sqrt, 1, ZEN_NATIVE_GC_SAFE},
        {"cbrt", nat_math_cbrt, 1, ZEN_NATIVE_GC_SAFE},
        {"exp", nat_math_exp, 1, ZEN_NATIVE_GC_SAFE},
        {"log", nat_math_log, -1, ZEN_NATIVE_GC_SAFE},
        {"log2", nat_math_log2, 1, ZEN_NATIVE_GC_SAFE},
        {"log10", nat_math_log10, 1, ZEN_NATIVE_GC_SAFE},
        {"ceil", nat_math_ceil, 1, ZEN_NATIVE_GC_SAFE},
        {"floor", nat_math_floor, 1, ZEN_NATIVE_GC_SAFE},
        {"round", nat_math_round, 1, ZEN_NATIVE_GC_SAFE},
        {"pow", nat_math_pow, 2, ZEN_NATIVE_GC_SAFE},
        {"abs", nat_math_abs, 1, ZEN_NATIVE_GC_SAFE},
        {"min", nat_math_min, 2, ZEN_NATIVE_GC_SAFE},
        {"max", nat_math_max, 2, ZEN_NATIVE_GC_SAFE},
        {"clamp", nat_math_clamp, 3, ZEN_NATIVE_GC_SAFE},
        {"lerp", nat_math_lerp, 3, ZEN_NATIVE_GC_SAFE},
        {"hermite", nat_math_hermite, 5, ZEN_NATIVE_GC_SAFE},
        {"smooth_step", nat_math_smooth_step, 3, ZEN_NATIVE_GC_SAFE},
        {"ping_pong", nat_math_ping_pong, 2, ZEN_NATIVE_GC_SAFE},
        {"angle_delta", nat_math_angle_delta, 2, ZEN_NATIVE_GC_SAFE},
        {"lerp_angle", nat_math_lerp_angle, 3, ZEN_NATIVE_GC_SAFE},
        {"random", nat_math_random, -1, ZEN_NATIVE_GC_SAFE},
        {"radians", nat_math_radians, 1, ZEN_NATIVE_GC_SAFE},
        {"degrees", nat_math_degrees, 1, ZEN_NATIVE_GC_SAFE},
        {"hypot", nat_math_hypot, -1, ZEN_NATIVE_GC_SAFE},
        {"isnan", nat_math_isnan, 1, ZEN_NATIVE_GC_SAFE},
        {"isinf", nat_math_isinf, 1, ZEN_NATIVE_GC_SAFE},
        {"fabs", nat_math_fabs, 1, ZEN_NATIVE_GC_SAFE},
        {"sinh", nat_math_sinh, 1, ZEN_NATIVE_GC_SAFE},
        {"cosh", nat_math_cosh, 1, ZEN_NATIVE_GC_SAFE},
        {"tanh", nat_math_tanh, 1, ZEN_NATIVE_GC_SAFE},
        {"asinh", nat_math_asinh, 1, ZEN_NATIVE_GC_SAFE},
        {"acosh", nat_math_acosh, 1, ZEN_NATIVE_GC_SAFE},
        {"atanh", nat_math_atanh, 1, ZEN_NATIVE_GC_SAFE},
        {"log1p", nat_math_log1p, 1, ZEN_NATIVE_GC_SAFE},
        {"expm1", nat_math_expm1, 1, ZEN_NATIVE_GC_SAFE},
        {"exp2", nat_math_exp2, 1, ZEN_NATIVE_GC_SAFE},
        {"erf", nat_math_erf, 1, ZEN_NATIVE_GC_SAFE},
        {"erfc", nat_math_erfc, 1, ZEN_NATIVE_GC_SAFE},
        {"gamma", nat_math_gamma, 1, ZEN_NATIVE_GC_SAFE},
        {"lgamma", nat_math_lgamma, 1, ZEN_NATIVE_GC_SAFE},
        {"copysign", nat_math_copysign, 2, ZEN_NATIVE_GC_SAFE},
        {"fmod", nat_math_fmod, 2, ZEN_NATIVE_GC_SAFE},
        {"remainder", nat_math_remainder, 2, ZEN_NATIVE_GC_SAFE},
        {"nextafter", nat_math_nextafter, 2, ZEN_NATIVE_GC_SAFE},
        {"trunc", nat_math_trunc, 1, ZEN_NATIVE_GC_SAFE},
        {"isfinite", nat_math_isfinite, 1, ZEN_NATIVE_GC_SAFE},
        {"ldexp", nat_math_ldexp, 2, ZEN_NATIVE_GC_SAFE},
        {"ulp", nat_math_ulp, 1, ZEN_NATIVE_GC_SAFE},
        {"modf", nat_math_modf, 1, 0},
        {"frexp", nat_math_frexp, 1, 0},
        {"isclose", nat_math_isclose, -1, 0},
        {"gcd", nat_math_gcd, -1, ZEN_NATIVE_GC_SAFE},
        {"lcm", nat_math_lcm, -1, ZEN_NATIVE_GC_SAFE},
        {"isqrt", nat_math_isqrt, 1, ZEN_NATIVE_GC_SAFE},
        {"factorial", nat_math_factorial, 1, ZEN_NATIVE_GC_SAFE},
        {"comb", nat_math_comb, 2, ZEN_NATIVE_GC_SAFE},
        {"perm", nat_math_perm, -1, ZEN_NATIVE_GC_SAFE},
        {"fsum", nat_math_fsum, 1, 0},
        {"prod", nat_math_prod, -1, 0},
        {"dist", nat_math_dist, 2, 0},
    };

    /* ----- constants ----- */

    /* Filled during static initialisation, before any VM thread exists. */
    static NativeConst math_constants[] = {
        {"pi", val_float(3.14159265358979323846)},
        {"e", val_float(2.71828182845904523536)},
        {"tau", val_float(6.28318530717958647692)},
        {"inf", val_float(HUGE_VAL)},
        {"nan", val_float((double)NAN)},
    };

    const NativeLib zen_lib_math = {
        "math",
        math_functions,
        (int)(sizeof(math_functions) / sizeof(math_functions[0])),
        math_constants,
        (int)(sizeof(math_constants) / sizeof(math_constants[0])),
        nullptr,
    };

} /* namespace zen */
