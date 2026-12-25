#ifndef ZEN_COMMON_H
#define ZEN_COMMON_H

/*
** common.h — Base types and VM configuration.
*/

#include <cstdint>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <cstdlib>

#ifdef _MSC_VER
#include <intrin.h>
#ifndef __builtin_expect
#define __builtin_expect(expr, value) (expr)
#endif
#ifndef __builtin_unreachable
#define __builtin_unreachable() __assume(0)
#endif
#ifndef __builtin_prefetch
#define __builtin_prefetch(address, read_write, locality) ((void)0)
#endif
#endif

namespace zen
{

    /* *out = a * b in 64 bits; true when the product does not fit (*out is then the low 64 bits). The _plain forms use
    ** nothing of the compiler: for one with neither the builtin nor the MSVC intrinsics. */
    inline bool mul_overflow_i64_plain(int64_t a, int64_t b, int64_t *out)
    {
        const int64_t r = (int64_t)((uint64_t)a * (uint64_t)b);
        *out = r;
        if (a == 0 || b == 0)
            return false;
        if ((a == -1 && b == INT64_MIN) || (b == -1 && a == INT64_MIN))
            return true;
        return r / b != a;
    }

    inline bool mul_overflow_u64_plain(uint64_t a, uint64_t b, uint64_t *out)
    {
        *out = a * b;
        return b != 0 && a > UINT64_MAX / b;
    }

    inline bool mul_overflow_i64(int64_t a, int64_t b, int64_t *out)
    {
#if defined(__GNUC__) || defined(__clang__)
        return __builtin_mul_overflow(a, b, out);
#elif defined(_MSC_VER) && defined(_M_X64)
        int64_t high;
        *out = _mul128(a, b, &high);
        return high != (*out >> 63);
#elif defined(_MSC_VER) && defined(_M_ARM64)
        const int64_t high = __mulh(a, b);
        *out = (int64_t)((uint64_t)a * (uint64_t)b);
        return high != (*out >> 63);
#else
        return mul_overflow_i64_plain(a, b, out);
#endif
    }

    /* The same for a + b and a - b. */
    inline bool add_overflow_i64_plain(int64_t a, int64_t b, int64_t *out)
    {
        const uint64_t r = (uint64_t)a + (uint64_t)b;
        *out = (int64_t)r;
        return ((((uint64_t)a ^ r) & ((uint64_t)b ^ r)) >> 63) != 0; /* both signs differ from the result's */
    }

    inline bool sub_overflow_i64_plain(int64_t a, int64_t b, int64_t *out)
    {
        const uint64_t r = (uint64_t)a - (uint64_t)b;
        *out = (int64_t)r;
        return ((((uint64_t)a ^ (uint64_t)b) & ((uint64_t)a ^ r)) >> 63) != 0;
    }

    inline bool add_overflow_i64(int64_t a, int64_t b, int64_t *out)
    {
#if defined(__GNUC__) || defined(__clang__)
        return __builtin_add_overflow(a, b, out);
#else
        return add_overflow_i64_plain(a, b, out);
#endif
    }

    inline bool sub_overflow_i64(int64_t a, int64_t b, int64_t *out)
    {
#if defined(__GNUC__) || defined(__clang__)
        return __builtin_sub_overflow(a, b, out);
#else
        return sub_overflow_i64_plain(a, b, out);
#endif
    }

    inline bool mul_overflow_u64(uint64_t a, uint64_t b, uint64_t *out)
    {
#if defined(__GNUC__) || defined(__clang__)
        return __builtin_mul_overflow(a, b, out);
#elif defined(_MSC_VER) && (defined(_M_X64) || defined(_M_ARM64))
        *out = a * b;
        return __umulh(a, b) != 0;
#else
        return mul_overflow_u64_plain(a, b, out);
#endif
    }

    /* Index of the lowest bit set; v is never 0. The _plain forms use nothing of the compiler. */
    inline int ctz64_plain(uint64_t v)
    {
        int n = 0;
        for (int half = 32; half; half >>= 1)
            if ((v & ((1ull << half) - 1)) == 0)
            {
                v >>= half;
                n += half;
            }
        return n;
    }

    inline int ctz64(uint64_t v)
    {
#if defined(__GNUC__) || defined(__clang__)
        return __builtin_ctzll(v);
#elif defined(_MSC_VER) && (defined(_M_X64) || defined(_M_ARM64))
        unsigned long at;
        _BitScanForward64(&at, v);
        return (int)at;
#else
        return ctz64_plain(v);
#endif
    }

    inline int popcount64(uint64_t v)
    {
#if defined(__GNUC__) || defined(__clang__)
        return __builtin_popcountll(v);
#else
        v -= (v >> 1) & 0x5555555555555555ull;
        v = (v & 0x3333333333333333ull) + ((v >> 2) & 0x3333333333333333ull);
        v = (v + (v >> 4)) & 0x0F0F0F0F0F0F0F0Full;
        return (int)((v * 0x0101010101010101ull) >> 56);
#endif
    }

    /* VM limits */
    constexpr int kMaxRegs = 250;                   /* registers per call frame */
    constexpr int kMaxFrames = 2000;                /* max call depth */
    constexpr int kMaxFiberDepth = 64;              /* max nested fiber resumes (C stack) */
    constexpr int kStackAskDepth = 8;               /* from here on, what nests on the C stack asks how much is left: a thread may have 256 KB */
    constexpr int kFarConstantSlot = 255;           /* see OP_LOADNAME */
    constexpr int kMaxConstants = 65536;            /* constant pool per function */
    constexpr int kOperatorSlotCount = 22;          /* fixed object operator slots */
    /* Width of the table when bytecode minor was 1-2 (before __len__ became
    ** a slot). Frozen forever — it describes what those files already have
    ** on disk, not what the VM supports today. See bytecode.cpp read_class. */
    constexpr int kOperatorSlotCountV1 = 15;
    constexpr int kSlotEq = 11;   /* indices into operator_slots that the container code reads: VM::OperatorSlot */
    constexpr int kSlotHash = 21;
    constexpr int kOperatorSlotCountV16 = 20; /* minor 16-20: before __bool__ and __hash__ */
    constexpr int kOperatorSlotCountV3 = 18; /* minor 3-15: before __floordiv__ and __pow__ */
    /* Globals are stored in a dynamic array (grows on demand).
    ** kInitGlobalCapacity = how big the table is allocated up front.
    ** kMaxGlobalsHard   = absolute ceiling (OP_GETGLOBAL/SETGLOBAL encode
    **                     the index as a 16-bit Bx field). */
    constexpr int kInitGlobalCapacity = 1024;
    constexpr int kMaxGlobalsHard = 65536;
    /* Ceiling on the selector table a bytecode file may carry: an engine VM
    ** registers thousands of method names before any script loads. */
    constexpr int kMaxSelectorsHard = 65536;
    /* Backwards-compat alias: previously this was the hard cap. Kept so
    ** external code that referenced it still compiles. New code should use
    ** kMaxGlobalsHard for the ceiling, kInitGlobalCapacity for sizing. */
    constexpr int MAX_GLOBALS = kInitGlobalCapacity;
    /* GC tuning defaults (runtime-configurable: VM::set_gc_tuning, gc_tune()).
    ** The first collection runs at the minimum threshold; after a cycle the
    ** next one is scheduled at max(live_bytes * grow_factor, min_threshold).
    ** kGCFloorThreshold is the lowest minimum the setter accepts. */
    /* 512 KB, not 4 MB: the garbage is swept while it is still in the cache (physics2d -14 %, softbody -16 % cycles, 2026-12-10) */
    constexpr size_t kGCDefaultMinThreshold = 512 * 1024;
    constexpr float kGCDefaultGrowFactor = 2.0f;               /* Lua pause 200% */
    constexpr size_t kGCFloorThreshold = 64 * 1024;            /* 64 KB */

    /* Forward declarations */
    class VM;
    struct Obj;
    struct ObjString;
    struct ObjFunc;
    struct ObjUpvalue;
    struct ObjClosure;
    struct ObjFiber;
    struct ObjArray;
    struct ObjMap;
    struct ObjSet;
    struct ObjClass;
    struct ObjInstance;
    struct NativeStructDef;
    struct ObjNativeStruct;

} /* namespace zen */


/* Keep a cold path out of its caller's body — used for the rare branches of
** the interpreter's big handlers, which otherwise inflate execute() and cost
** every opcode register pressure. */
#if defined(__clang__) && (defined(__x86_64__) || defined(__aarch64__))
#define ZEN_COLD_CALL __attribute__((noinline, preserve_most))
#elif defined(__GNUC__) || defined(__clang__)
#define ZEN_COLD_CALL __attribute__((noinline))
#elif defined(_MSC_VER)
#define ZEN_COLD_CALL __declspec(noinline)
#else
#define ZEN_COLD_CALL
#endif
#if defined(__GNUC__) || defined(__clang__)
#define ZEN_NOINLINE __attribute__((noinline))
#elif defined(_MSC_VER)
#define ZEN_NOINLINE __declspec(noinline)
#else
#define ZEN_NOINLINE
#endif
/* The way of a failure: the branch that calls it counts as never taken, and does not compete for the registers of
** execute(). Only for what a working program does not call in a loop. */
#if defined(__GNUC__) || defined(__clang__)
#define ZEN_FAILURE __attribute__((noinline, cold))
#else
#define ZEN_FAILURE ZEN_NOINLINE
#endif
/* What stands between the two is built for size inside a file that is built for speed: what runs once, or waits for the
** system, or is mostly calls into the VM. The loops that scripts lean on stay outside. */
#if defined(__clang__)
#define ZEN_SMALL_BEGIN _Pragma("clang attribute push(__attribute__((minsize)), apply_to = function)")
#define ZEN_SMALL_END _Pragma("clang attribute pop")
#else
#define ZEN_SMALL_BEGIN
#define ZEN_SMALL_END
#endif
#if defined(__GNUC__) || defined(__clang__)
#define ZEN_ALWAYS_INLINE inline __attribute__((always_inline))
#elif defined(_MSC_VER)
#define ZEN_ALWAYS_INLINE __forceinline
#else
#define ZEN_ALWAYS_INLINE inline
#endif

#endif /* ZEN_COMMON_H */
