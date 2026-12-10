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

    /* or'ed into jit_backedge's pc when a native called from compiled code raised: the error is set and the
    ** frame's ip already saved (to that pc); the interpreter goes straight to its error path */
    static const int32_t kJitErrorExit = 0x20000000;

    /* what VM::jit_call_global / jit_call_mod / jit_call_reg return to compiled code */
    enum JitCall
    {
        JIT_CALL_DONE = 0,   /* called, results in place */
        JIT_CALL_NOT = 1,    /* not a plain native call: nothing done, the interpreter runs the instruction */
        JIT_CALL_ERROR = 2,  /* the native raised (error set, frame ip saved) */
        JIT_CALL_GC_DUE = 3, /* called, but a collection is due: leave for the interpreter's safepoint */
    };
}

#endif
#endif
