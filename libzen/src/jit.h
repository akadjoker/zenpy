#ifndef ZEN_JIT_H
#define ZEN_JIT_H

/* J40 level 1: a template JIT for numeric for-range loops (jit_x64.cpp).
**
** The interpreter's OP_FORLOOP counts back edges per function (ObjFunc::jit_counter). When the count runs out it
** calls jit_backedge(): the loop ending at that FORLOOP is compiled once it is hot, and from then on every back edge
** of it runs the machine code instead. The code reads and writes the frame's registers R[] exactly as the
** interpreter would, with an int type check before each operation; when a check fails, or the loop ends, it returns
** the pc where the interpreter goes on. The instruction there has not run yet, so the interpreter simply runs it.
**
** Only with ZEN_JIT (CMake option, off by default), and only in execute_plain: the metered loop (instruction
** budget, stop requests) and the debug hook never enter compiled code. */

#include "object.h"

#if ZEN_JIT

namespace zen
{
    class VM;
    /* At the FORLOOP at `pc` of fn, before it runs, with the frame's registers R. Returns the pc to go on at
    ** (compiled code ran: the FORLOOP and possibly many iterations are done), or -1: run the FORLOOP as usual.
    ** Sets fn->jit_counter for the next call. Never collects, never raises. */
    int32_t jit_backedge(VM *vm, ObjFunc *fn, int32_t pc, Value *R);

    /* The machine code and loop table of fn, when fn is freed. */
    void jit_free(ObjFunc *fn);

    /* The values fn's JIT keeps (types seen at failed checks), marked with fn. */
    struct GC;
    void jit_mark(GC *gc, ObjFunc *fn);

    /* or'ed into jit_backedge's pc when a native called from compiled code raised: the error is set and the
    ** frame's ip already saved (to that pc); the interpreter goes straight to its error path */
    static const int32_t kJitErrorExit = 0x20000000;
    /* returned instead when a script function called from compiled code did not finish there: its frame (and maybe
    ** more above it) is on the fiber with its ip saved; the interpreter reloads the top frame and goes on in it */
    static const int32_t kJitReload = 0x10000000;
    /* what a compiled function's code returns at its RETURN, or'ed with the register holding the result */
    static const int32_t kJitReturn = 0x08000000;

    typedef int32_t (*JitCodeFn)(Value *R);

    /* A call from the interpreter, its frame pushed (base its registers, all set): runs fn's compiled code, compiling
    ** it once hot. -1: not run, the interpreter starts fn; else where to go on in fn (a pc, or kJitReturn with the pc
    ** of the RETURN to run: jit_return_pc), or kJitErrorExit / kJitReload. Sets fn->jit_calls. */
    int32_t jit_enter(VM *vm, ObjFunc *fn, Value *base);
    static inline int32_t jit_return_pc(int32_t r) { return (r >> 8) & 0x7FFFF; }

    /* The machine code of fn as a whole function, for a call with these arguments: nullptr while fn is still cold
    ** (*failed false: run it in the interpreter, it is counted) or when it cannot be compiled (*failed true). */
    JitCodeFn jit_function(VM *vm, ObjFunc *fn, const Value *args, int nargs, bool *failed);
    /* Runs it on the frame just pushed at base; returns what the code returned, kGuardExit taken off (and counted) */
    int32_t jit_run_function(VM *vm, ObjFunc *fn, JitCodeFn code, Value *base);

    /* what VM::jit_call_global / jit_call_mod / jit_call_reg return to compiled code */
    enum JitCall
    {
        JIT_CALL_DONE = 0,   /* called, results in place */
        JIT_CALL_NOT = 1,    /* not a plain native call: nothing done, the interpreter runs the instruction */
        JIT_CALL_ERROR = 2,  /* the native raised (error set, frame ip saved) */
        JIT_CALL_GC_DUE = 3, /* called, but a collection is due: leave for the interpreter's safepoint */
        JIT_CALL_PUSHED = 4, /* a script function's frame is left on the fiber: leave with kJitReload */
    };
}

#endif
#endif
