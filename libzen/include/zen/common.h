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

    /* VM limits */
    constexpr int kMaxRegs = 250;                   /* registers per call frame */
    constexpr int kMaxFrames = 2000;                /* max call depth */
    constexpr int kMaxFiberDepth = 64;              /* max nested fiber resumes (C stack) */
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
#if defined(__GNUC__) || defined(__clang__)
#define ZEN_ALWAYS_INLINE inline __attribute__((always_inline))
#elif defined(_MSC_VER)
#define ZEN_ALWAYS_INLINE __forceinline
#else
#define ZEN_ALWAYS_INLINE inline
#endif

#endif /* ZEN_COMMON_H */
