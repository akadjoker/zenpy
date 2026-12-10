/* J40 level 1: a template JIT for numeric for-range loops, x86-64 (System V), see jit.h.
**
** "Template": every supported opcode becomes a fixed piece of machine code with its registers filled in. Nothing
** is kept in machine registers across instructions; each one loads its operands from R[], checks they are ints,
** computes and stores the result back, exactly as the interpreter's int fast path does. What it saves is the
** dispatch: reading the opcode, the indirect jump, decoding A/B/C, and the branches on types that are known to be
** ints after the check.
**
** The compiled loop is a function   int32_t loop(Value *R)   (R in rdi). It starts at the FORLOOP, runs the body
** as many times as the loop goes, and returns the pc where the interpreter continues:
**   - the instruction after the FORLOOP when the loop is done (or a jump out of the body, a `break`);
**   - the pc of an instruction whose type check failed, with kGuardExit set: that instruction has not run, and
**     nothing after the last finished instruction was written, so the interpreter runs it as if it had been there
**     all along.
** Scratch registers only (rax, rcx, rdx; rdi is R), no prologue. A native call (CALLGLOBAL, CALLMOD) goes through a
** C++ helper of the VM: rdi is pushed around it (which also aligns the stack), nothing else lives across it.
**
** Value layout (value.h): 16 bytes, the type byte at offset 0, the int64 at offset 8. R[r] is at rdi + 16*r. */

#include "jit.h"

#if ZEN_JIT

#include "opcodes.h"
#include "bytecode.h"
#include "value.h"
#include "object.h"
#include "vm.h"
#include "memory.h"

#include <algorithm>
#include <cstddef>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

namespace zen
{
    static_assert(sizeof(Value) == 16, "the JIT addresses R[r] as R + 16*r");
    static_assert(offsetof(Value, type) == 0, "the JIT checks the type byte at offset 0");
    static_assert(offsetof(Value, as) == 8, "the JIT reads the int64 at offset 8");
    static_assert(VAL_INT == 2, "the JIT compares the type byte with 2");
    static_assert(offsetof(Obj, type) == 0 && sizeof(((Obj *)nullptr)->type) == 1, "the JIT checks Obj::type as a byte");
    static_assert(offsetof(ObjInstance, num_fields) < 128 && offsetof(ObjInstance, fields) < 128, "disp8 addressing of an instance");
    static_assert(offsetof(ObjInstance, klass) < 128 && offsetof(ObjClass, num_fields) < 128 &&
                  offsetof(ObjClass, field_names) < 128, "disp8 addressing of a class");
    static_assert(offsetof(ObjArray, data) < 128 && offsetof(ObjArray, end) < 128, "disp8 addressing of a list");

    typedef int32_t (*JitLoopFn)(Value *R);

    static const int32_t kGuardExit = 0x40000000; /* or'ed into the returned pc by a failed type check */
    /* or'ed too (with kGuardExit) when the check that failed is one of the entry's: the types the code assumes for the
    ** whole loop (or function) from its start; the next compile of it assumes none */
    static const int32_t kEntryExit = 0x04000000;
    static const int kMaxGuardExits = 64;         /* a loop that keeps failing its checks is given up */
    static const int kMaxLoops = 16;
    static const int kMaxRecompiles = 2;          /* compiles again for a pc that failed before, before giving up */

    enum JitState : uint8_t
    {
        JIT_WARM,     /* seen once; compiled the next time */
        JIT_COMPILED, /* code is set */
        JIT_FAILED,   /* an opcode outside the list, or too many failed checks: never again */
    };

    struct JitLoop
    {
        int32_t pc; /* of the FORLOOP */
        JitState state;
        int32_t guard_exits;
        int32_t recompiles; /* with the types seen now, after its checks kept failing */
        JitLoopFn code;
        size_t code_bytes; /* mapped size */
        int32_t active;    /* runs of the code under way: a native may call back into this same loop */
        int32_t fast_nargs; /* a whole function: its arity while compiled and called the plain way, else -1 */
        int32_t fail_pcs[16]; /* the pcs whose failed checks made it compile again */
        int32_t nfail;
        int32_t repeats;      /* compiled again for a pc already in fail_pcs: the hints did not help there */
        bool entry_off;       /* an entry check failed: compiled again with no types assumed from the start */
        bool no_inline;       /* its methods run inline kept leaving: compiled again with none (Translator::inline_call) */
        int32_t inline_exits; /* exits from inside a method run inline (counted by the code) */
        int32_t inline_retries;
    };
    static const int kMaxInlineExits = 64;
    static const int kMaxInlineDepth = 3; /* normalized -> length -> dot */

    /* a register's value when a check failed at pc, taken as its type there by every later compile of fn (a call's
    ** result is only guessed otherwise); objects kept alive by jit_mark */
    struct JitHint
    {
        int32_t pc;
        int32_t reg;
        Value v;
    };
    static const int kMaxHints = 48;

    static const int kMaxPins = 32;

/* UBSan's -fsanitize=function reads a signature word just before the function an indirect call lands on; the
** compiled code has none (it starts a fresh page, so that read faults): not checked where the JIT's code is called */
#if defined(__clang__)
#define ZEN_JIT_CALLER __attribute__((no_sanitize("function")))
#else
#define ZEN_JIT_CALLER
#endif

    struct JitInfo
    {
        JitHint hints[kMaxHints];
        int nhints;
        Obj *pins[kMaxPins]; /* objects the compiled code compares by address (a class, its __init__): kept alive */
        int npins;
        int next_hint; /* the one replaced once full */
        JitLoop loops[kMaxLoops];
        int count;
        bool any_compiled;
        JitLoop func;  /* the whole function, called from compiled code (pc unused) */
        int32_t calls; /* such calls while it is cold */
        /* Virtual objects (Translator::vr) of the code compiled for this function (it the outermost): their fields
        ** in varea (kVSlots, made at the first use; no call runs while one lives, so nothing else uses it), and
        ** the lists their exits materialize them from (vsnaps: kept as long as the function) */
        Value *varea;
        Obj **vorigin; /* per slot of a virtual a loop's entry took from a real object (8f): that object */
        struct VSnap **vsnaps;
        int nvsnaps, capvsnaps;
    };
    static const int kVSlots = 256;
    static const int kMaxVSnaps = 4096;

    /* What jit_materialize makes: for each register of a virtual object (reg_off: bytes from the R it gets), an
    ** instance of k with the nf fields at varea[slot]; registers with the same slot get the same instance. A slot
    ** a loop carries (orig) may still hold the object its entry took the fields from: that object, not a copy. */
    struct VSnapEnt
    {
        int32_t reg_off, slot, nf, orig;
        ObjClass *k;
    };
    struct VSnap
    {
        int32_t n, pad;
        Value *area;
        Obj **origin;
        VSnapEnt e[1];
    };

    /* ---- settings (environment, read once) ---- */

    static int32_t g_threshold = -1; /* back edges of a function before its loops are looked at */
    static const char *g_dump_dir = nullptr;
    static bool g_verbose = false;
    static bool g_novirt = false; /* ZEN_JIT_NOVIRT=1: no virtual objects (Translator::vr), to compare */
    static FILE *g_perf_map = nullptr; /* ZEN_JIT_PERFMAP=1: /tmp/perf-<pid>.map, so perf names the compiled code */

    static void read_settings()
    {
        if (g_threshold >= 0)
            return;
        const char *t = getenv("ZEN_JIT_THRESHOLD");
        g_threshold = t ? atoi(t) : 1000;
        if (g_threshold < 1)
            g_threshold = 1;
        const char *off = getenv("ZEN_JIT_OFF");
        if (off && *off && *off != '0')
            g_threshold = 0x7fffffff;
        g_dump_dir = getenv("ZEN_JIT_DUMP");
        const char *v = getenv("ZEN_JIT_VERBOSE");
        g_verbose = v && *v && *v != '0';
        const char *nv = getenv("ZEN_JIT_NOVIRT");
        g_novirt = nv && *nv && *nv != '0';
        const char *pm = getenv("ZEN_JIT_PERFMAP");
        if (pm && *pm && *pm != '0')
        {
            char path[64];
            snprintf(path, sizeof path, "/tmp/perf-%d.map", (int)getpid());
            g_perf_map = fopen(path, "w");
        }
    }

    static void perf_map(const void *code, size_t len, const ObjFunc *fn, const char *what, int32_t pc)
    {
        if (!g_perf_map)
            return;
        fprintf(g_perf_map, "%lx %zx zen:%s:%s%d\n", (unsigned long)(uintptr_t)code, len,
                fn->name ? fn->name->chars : "<script>", what, pc);
        fflush(g_perf_map);
    }

    /* =========================================================
    ** The emitter: one function per x86-64 instruction form we use.
    ** Memory operands are always [rdi + disp32] (mod = 10, rm = rdi = 7).
    ** ========================================================= */

    static int jit_unfinished(VM *vm, int32_t r);
    NativeFn math_sqrt_native(); /* builtin_math.cpp */
    NativeFn base_min_native();  /* builtin_base.cpp */
    NativeFn base_max_native();
    static void jit_inline_exit(VM *vm, int32_t r, JitLoop *owner);

    /* The virtual objects of a list made real (Translator::materialize): one instance per slot, its fields from the
    ** area, written to every register of it. alloc_obj never collects, so nothing here can run the collector. */
    static void jit_materialize(VM *vm, Value *R, const VSnap *s)
    {
        Obj *made[64];
        for (int i = 0; i < s->n && i < 64; i++)
        {
            const VSnapEnt &en = s->e[i];
            Obj *o = nullptr;
            for (int j = 0; j < i && !o; j++)
                if (s->e[j].slot == en.slot)
                    o = made[j];
            if (!o && en.orig)
                o = s->origin[en.slot];
            if (!o)
            {
                ObjInstance *in = new_instance(&vm->get_gc(), en.k);
                memcpy((void *)in->fields, (const void *)(s->area + en.slot), sizeof(Value) * (size_t)en.nf);
                o = (Obj *)in;
            }
            made[i] = o;
            *(Value *)((char *)R + en.reg_off) = val_obj(o);
        }
    }
    static JitInfo *info_of(ObjFunc *fn);

    namespace
    {
    enum Reg : uint8_t
    {
        RAX = 0,
        RCX = 1,
        RDX = 2,
    };

    struct Emitter
    {
        uint8_t *buf = nullptr;
        size_t len = 0, cap = 0;
        bool oom = false;
        /* the registers the current instruction writes a type into: 0 none, a ValueType + 1, kWroteMixed for two
        ** different ones or 16 bytes of any type (the Translator reads it, see known) */
        uint8_t wt[256];
        int whi = 0; /* wt is 0 from whi on (the loops over it stop there) */
        static const uint8_t kWroteMixed = 0xFF;
        /* the registers whose payload the current instruction wrote to memory since the machine register that keeps
        ** it was last brought up to date (Translator::mreg) */
        uint8_t dirty[256];
        void wrote_payload(int32_t disp)
        {
            if (disp >= 0 && disp < 16 * 256)
                dirty[disp >> 4] = 1;
        }

        ~Emitter() { free(buf); }

        void wrote(int32_t disp, uint8_t code)
        {
            if (disp < 0 || (disp & 15) || disp >= 16 * 256)
                return;
            uint8_t &w = wt[disp >> 4];
            w = w == 0 || w == code ? code : kWroteMixed;
            if ((disp >> 4) >= whi)
                whi = (disp >> 4) + 1;
        }

        void byte(uint8_t b)
        {
            if (len == cap)
            {
                size_t ncap = cap ? cap * 2 : 1024;
                uint8_t *nb = (uint8_t *)realloc(buf, ncap);
                if (!nb)
                {
                    oom = true;
                    return;
                }
                buf = nb;
                cap = ncap;
            }
            buf[len++] = b;
        }
        /* n bytes at once (a method's code copied to its call) */
        void bytes(const uint8_t *src, size_t n)
        {
            if (len + n > cap)
            {
                size_t ncap = cap ? cap : 1024;
                while (ncap < len + n)
                    ncap *= 2;
                uint8_t *nb = (uint8_t *)realloc(buf, ncap);
                if (!nb)
                {
                    oom = true;
                    return;
                }
                buf = nb;
                cap = ncap;
            }
            memcpy(buf + len, src, n);
            len += n;
        }
        void u32(uint32_t v)
        {
            for (int k = 0; k < 4; k++)
                byte((uint8_t)(v >> (8 * k)));
        }
        void u64(uint64_t v)
        {
            for (int k = 0; k < 8; k++)
                byte((uint8_t)(v >> (8 * k)));
        }
        void patch32(size_t at, uint32_t v)
        {
            for (int k = 0; k < 4; k++)
                buf[at + k] = (uint8_t)(v >> (8 * k));
        }

        /* modrm for [rdi + disp32] with `reg` in the reg field */
        void mem(uint8_t reg, int32_t disp)
        {
            byte((uint8_t)(0x80 | (reg << 3) | 7));
            u32((uint32_t)disp);
        }

        /* op r64, [rdi + disp]  (8B mov, 03 add, 2B sub, 23 and, 0B or, 33 xor, 3B cmp) */
        void op_r_m(uint8_t opcode, Reg r, int32_t disp)
        {
            byte(0x48);
            byte(opcode);
            mem(r, disp);
        }
        void load(Reg r, int32_t disp) { op_r_m(0x8B, r, disp); }
        /* mov [rdi + disp], r64 */
        void store(int32_t disp, Reg r)
        {
            wrote_payload(disp);
            byte(0x48);
            byte(0x89);
            mem(r, disp);
        }
        /* imul r64, [rdi + disp] */
        void imul_r_m(Reg r, int32_t disp)
        {
            byte(0x48);
            byte(0x0F);
            byte(0xAF);
            mem(r, disp);
        }
        /* op rax, rcx  (01 add, 29 sub, 21 and, 09 or, 31 xor, 39 cmp): modrm 11 001 000 */
        void op_rax_rcx(uint8_t opcode)
        {
            byte(0x48);
            byte(opcode);
            byte(0xC8);
        }
        /* imul rax, rcx */
        void imul_rax_rcx()
        {
            byte(0x48);
            byte(0x0F);
            byte(0xAF);
            byte(0xC1);
        }
        /* add/sub/cmp rax, imm8 sign-extended: 83 /0, /5, /7 */
        void op_rax_imm8(uint8_t ext, int8_t imm)
        {
            byte(0x48);
            byte(0x83);
            byte((uint8_t)(0xC0 | (ext << 3)));
            byte((uint8_t)imm);
        }
        /* mov r64, imm64 */
        void mov_imm64(Reg r, int64_t v)
        {
            byte(0x48);
            byte((uint8_t)(0xB8 + r));
            u64((uint64_t)v);
        }
        /* imul rax, [rdi + disp], imm32 */
        void imul_rax_m_imm32(int32_t disp, int32_t imm)
        {
            byte(0x48);
            byte(0x69);
            mem(RAX, disp);
            u32((uint32_t)imm);
        }
        /* mov qword [rdi + disp], imm32 (sign-extended) */
        /* xorps xmm0, xmm0: for store_zero16 */
        void zero_xmm0() { byte(0x0F), byte(0x57), byte(0xC0); }
        /* [rdi + disp] = None (all zero) in one 16-byte store; xmm0 must be zero (zero_xmm0) */
        void store_zero16(int32_t disp)
        {
            wrote(disp, VAL_NIL + 1);
            wrote_payload(disp);
            byte(0x0F), byte(0x11), mem(0, disp); /* movups [rdi + disp], xmm0 */
        }
        void store_imm32(int32_t disp, int32_t imm)
        {
            wrote(disp, imm >= 0 && imm <= VAL_VEC3 ? (uint8_t)(imm + 1) : kWroteMixed);
            wrote_payload(disp);
            byte(0x48);
            byte(0xC7);
            mem(0, disp);
            u32((uint32_t)imm);
        }
        /* cmp byte [rdi + disp], imm8 */
        void cmp_byte(int32_t disp, uint8_t imm)
        {
            byte(0x80);
            mem(7, disp);
            byte(imm);
        }
        /* xmm0 = [rdi + from] in two halves / movups [rdi + to], xmm0 */
        void copy16(int32_t to, int32_t from)
        {
            wrote(to, kWroteMixed);
            wrote_payload(to);
            movups_load(0, from);
            byte(0x0F);
            byte(0x11);
            mem(0, to);
        }
        /* SSE2, xmm0..xmm2 only (no REX.R needed). F2 0F 10 movsd load, F2 0F 11 store, F2 REX.W 0F 2A cvtsi2sd */
        void movsd_load(int x, int32_t disp)
        {
            byte(0xF2), byte(0x0F), byte(0x10);
            mem((uint8_t)x, disp);
        }
        void movsd_store(int32_t disp, int x)
        {
            wrote_payload(disp);
            byte(0xF2), byte(0x0F), byte(0x11);
            mem((uint8_t)x, disp);
        }
        void cvtsi2sd_load(int x, int32_t disp)
        {
            byte(0xF2), byte(0x48), byte(0x0F), byte(0x2A);
            mem((uint8_t)x, disp);
        }
        /* movsd / cvtsi2sd xmm, [rax + 8] (a Value's payload through rax) */
        void movsd_load_rax8(int x)
        {
            byte(0xF2), byte(0x0F), byte(0x10), byte((uint8_t)(0x40 | (x << 3))), byte(8);
        }
        void cvtsi2sd_load_rax8(int x)
        {
            byte(0xF2), byte(0x48), byte(0x0F), byte(0x2A), byte((uint8_t)(0x40 | (x << 3))), byte(8);
        }
        /* cvtsi2sd xmm, rax */
        void cvtsi2sd_rax(int x)
        {
            byte(0xF2), byte(0x48), byte(0x0F), byte(0x2A), byte((uint8_t)(0xC0 | (x << 3)));
        }
        /* addsd 58, mulsd 59, subsd 5C, divsd 5E: xmm_d = xmm_d op xmm_s */
        void sse(uint8_t opc, int d, int sx)
        {
            byte(0xF2), byte(0x0F), byte(opc), byte((uint8_t)(0xC0 | (d << 3) | sx));
        }
        /* ucomisd xmm_a, xmm_b: flags of a - b (unordered: ZF = PF = CF = 1) */
        void ucomisd(int a, int b)
        {
            byte(0x66), byte(0x0F), byte(0x2E), byte((uint8_t)(0xC0 | (a << 3) | b));
        }
        /* xorpd xmm, xmm */
        void xorpd(int a, int b)
        {
            byte(0x66), byte(0x0F), byte(0x57), byte((uint8_t)(0xC0 | (a << 3) | b));
        }

        /* movups xmm_x, [rdi + disp] */
        /* xmm_x = the 16 bytes of a register, read as its two 8-byte halves: the code writes a register's type and
        ** payload apart (8 bytes each), and one 16-byte read over two such writes waits until they reach the cache
        ** (store forwarding fails); two halves each match a write (or sit inside a 16-byte one) */
        void movups_load(int x, int32_t disp)
        {
            byte(0xF3), byte(0x0F), byte(0x7E); /* movq xmm_x, [rdi + disp] */
            mem((uint8_t)x, disp);
            byte(0x0F), byte(0x16);             /* movhps xmm_x, [rdi + disp + 8] */
            mem((uint8_t)x, disp + 8);
        }

        /* cmp qword [rdi + disp], imm8 */
        void cmp_qword_imm8(int32_t disp, int8_t imm)
        {
            byte(0x48);
            byte(0x83);
            mem(7, disp);
            byte((uint8_t)imm);
        }
        /* movups xmm0, [rax]; movups [rdi + disp], xmm0 */
        void copy16_from_rax(int32_t to)
        {
            wrote(to, kWroteMixed);
            wrote_payload(to);
            byte(0x0F);
            byte(0x10);
            byte(0x00);
            byte(0x0F);
            byte(0x11);
            mem(0, to);
        }
        /* setcc al; movzx eax, al (cc = 0x94 sete, 0x9C setl, 0x9E setle) */
        void setcc_eax(uint8_t cc)
        {
            byte(0x0F);
            byte(cc);
            byte(0xC0);
            byte(0x0F);
            byte(0xB6);
            byte(0xC0);
        }
        /* jcc rel32 (cc = 0x84 je, 0x85 jne, 0x8C jl, 0x8D jge, 0x8E jle, 0x8F jg); returns where rel32 is */
        size_t jcc(uint8_t cc)
        {
            byte(0x0F);
            byte(cc);
            size_t at = len;
            u32(0);
            return at;
        }
        size_t jmp()
        {
            byte(0xE9);
            size_t at = len;
            u32(0);
            return at;
        }
        /* mov eax, imm32; ret */
        void ret_imm(int32_t v)
        {
            byte(0xB8);
            u32((uint32_t)v);
            byte(0xC3);
        }
    };

    static inline int32_t slot(int r) { return 16 * r; }
    static inline int32_t val(int r) { return 16 * r + 8; }

    /* =========================================================
    ** The translator: the body of one loop, opcode by opcode.
    ** ========================================================= */


    /* the C++ side of a native call (VM::jit_call_global / jit_call_mod, vm_dispatch.cpp) */
    static int call_global_thunk(VM *vm, Value *R, const Instruction *at) { return vm->jit_call_global(R, at); }
    static int call_reg_thunk(VM *vm, Value *R, const Instruction *at) { return vm->jit_call_reg(R, at); }
    /* a native compiled code calls itself (direct_native), as call_native (vm_dispatch.cpp) calls it once the checks
    ** are done: the GC paused around it unless it is GC-safe, the fiber's stack top put back. kNativeRaised when it
    ** raised, else what it returned */
    static constexpr int kNativeRaised = (int)0x80000000;
    template <bool kPaused>
    static int native_direct(VM *vm, Value *args, int nargs, ObjNative *nat)
    {
        ObjFiber *fb = *vm->current_fiber_address();
        Value *const saved = fb->stack_top;
        if (kPaused)
            gc_pause(&vm->get_gc());
        const int ret = nat->fn(vm, args, nargs);
        if (kPaused)
            gc_resume(&vm->get_gc());
        fb->stack_top = saved;
        return vm->had_error() ? kNativeRaised : ret;
    }
    static void native_results_thunk(VM *vm, Value *dst, int nret) { vm->jit_native_results(dst, nret); }
    static int mod_results_thunk(VM *vm, Value *dst, int nret, ObjString *key) { return vm->jit_mod_results(dst, nret, key); }
    static int op_thunk(VM *vm, Value *R, const Instruction *at) { return vm->jit_op(R, at); }
    /* a new instance for compiled code's `C(args)`; may collect (everything lives in the registers on the stack) */
    static Obj *new_instance_thunk(VM *vm, ObjClass *klass) { return (Obj *)new_instance(&vm->get_gc(), klass); }
    static int call_operator_thunk(VM *vm, Value *R, const Instruction *at) { return vm->jit_call_operator(R, at); }
    static int call_method_thunk(VM *vm, Value *R, const Instruction *at) { return vm->jit_call_method(R, at); }
    static int call_mod_thunk(VM *vm, Value *R, const Instruction *at, const Value *K)
    {
        return vm->jit_call_mod(R, at, K);
    }

    struct Fixup
    {
        size_t at;      /* where the rel32 is */
        int32_t target; /* a pc inside the loop (a label), or an exit */
        bool exit;      /* jump to the exit stub that returns `target` */
        const VSnap *snap; /* an exit: the virtual objects its stub makes real first (Translator::vr) */
    };

    struct Translator
    {
        VM *vm;
        const ObjFunc *fn;
        int32_t body, end; /* the loop is pcs [body, end]; end is the FORLOOP */
        Emitter e;
        int32_t *label = nullptr; /* code offset of each pc in [body, end], -1 inside a 2-word instruction */
        Fixup *fix = nullptr;
        int nfix = 0, capfix = 0;
        const char *why = nullptr; /* the reason it did not compile */
        /* A sample of each register when the code is compiled: its type picks the path each op takes, and an
        ** instance tells a field's index. A loop takes the registers at its back edge as they are; a whole function
        ** starts from its arguments and follows every instruction in order (learn), so a register written by a
        ** field read gets the field's value, by an add of two floats a float, and so on. */
        Value samp[256];
        Value back[256]; /* a loop: the registers at its back edge, kept for what learn cannot know (a call's result) */
        bool func_mode = false;
        JitLoop *owner = nullptr; /* the code being compiled (its counters, no_inline) */
        /* Inline mode: this translator writes the body of a small method for the caller's code to copy in
        ** (inline_call): no machine registers and no frames (a call or a helper is an exit), rdi is the method's
        ** frame. A return goes through ret_tail (the value to the caller's R[inl_a], rdi back), an exit through
        ** exit_tail (the method's frame made real, then out with kJitReload); both end in a jump the caller patches. */
        bool inl = false;
        int inl_a = 0, inl_cb = 0;
        int32_t inl_resume = 0;          /* the caller's pc after the call */
        const ObjFunc *inl_caller = nullptr;
        ObjClosure *inl_closure = nullptr;
        size_t inl_rets[64], inl_exits[256];
        int ninl_rets = 0, ninl_exits = 0;
        size_t inl_done_at = 0, inl_reload_at = 0;
        bool inl_allocates = false; /* it made an instance: the caller checks for a collection after it */
        /* Nested: a method run inline inside one run inline (`length` -> `dot`), up to kMaxInlineDepth. Its exit
        ** makes every frame of the chain (exit_tail), and its kJitReload jump goes to the end of the parent's
        ** (inl_reloads, patched there). A call in an inline body that could not be inlined itself (inl_call_exit)
        ** would leave every time: the parent is not inlined then. */
        Translator *inl_parent = nullptr; /* the code this method is inline in (plain code too: its virtuals) */
        int inl_depth = 0; /* 1 for a method inlined into plain code */
        size_t inl_reloads[64];
        int ninl_reloads = 0;
        bool inl_call_exit = false;
        /* the sample of what a function returns: every return's register sample when they agree (a type, an
        ** instance's class), else nothing (ret_merge; a return with no sample, a constructor's, adds nothing: it
        ** is a guess, checked where used); the result of a call inlined at inl_result_pc is that */
        Value ret_samp = val_nil_bare();
        bool ret_seen = false;
        Value inl_result = val_nil_bare();
        int32_t inl_result_pc = -1;
        void ret_merge(Value v)
        {
            if (v.type == VAL_NIL)
                return;
            if (!ret_seen)
                ret_samp = v, ret_seen = true;
            else if (ret_samp.type != v.type ||
                     (is_instance(ret_samp) && (!is_instance(v) || as_instance(v)->klass != as_instance(ret_samp)->klass)))
                ret_samp = val_nil_bare();
        }
        const JitInfo *ji = nullptr;   /* its hints */

        /* ---- virtual objects (J40 8d) ----
        ** An instance a method run inline builds (inline_construct: a plain __init__, every field a known number) is
        ** not made: its fields go to slots of the area (JitInfo::varea of the outermost function), and the register
        ** holding it is virtual (vr): its value in memory is stale, its fields are in the area. Instructions that
        ** only read fields, move it, or pass it to a method run inline use it as it is (v_check); anything else
        ** makes it real first (materialize), and so does every exit (a VSnap per exit stub) and every jump to a
        ** place that does not assume it (v_edge). Registers of one object share its slot: made real, they get one
        ** instance. shp is the class and field types of an instance register, virtual or not (a guess otherwise:
        ** checked where used). No call runs while one lives, and the area holds numbers only: the collector never
        ** sees it. */
        struct Shape
        {
            ObjClass *k;
            uint8_t nf;
            uint8_t ft[8]; /* ValueType + 1 of each field, 0 not known */
        };
        struct VEnt
        {
            int16_t r, slot;
            Shape s;
        };
        static const int kMaxV = 16;
        bool v_on = false;
        Shape shp[256] = {};
        bool vr[256] = {};
        int vhi = 0; /* vr and shp are clear from vhi on: the loops over them stop there */
        void vmark(int r)
        {
            if (r >= vhi)
                vhi = r + 1;
        }
        int16_t vslot[256] = {};
        JitInfo *vji = nullptr;    /* the outermost function's: the area and the stubs' lists */
        int *vnext = nullptr;      /* the next free slot (the outermost's counter, shared down the chain) */
        int vnext_own = 0, vnext_start = 0;
        VEnt vin[8] = {};          /* a method run inline: its arguments that come in virtual */
        int nvin = 0;
        Shape shin[8] = {};        /* and the shape of each argument (a guess) */
        bool v_arg_escaped = false; /* an argument that came in virtual had to be made real here: the caller retries */
        bool vret_on = false;      /* a method run inline returning a virtual leaves it virtual (in vret_slot) */
        int vret_slot = -1;
        Shape vret_shape{};
        bool vret_all = true, vret_any = false;
        Shape ret_shape{};         /* the class every return gives (a guess for the caller) */
        bool ret_shape_seen = false;
        bool v_unsettled = false;  /* a jump target assumed more virtuals than one of its ways in brings */
        int v_res = -1;            /* the instruction leaves R[v_res] virtual in slot v_res_slot / with v_res_shape */
        int16_t v_res_slot = -1;
        Shape v_res_shape{};
        bool v_res_virtual = false;
        int v_clobber = -1;        /* an inline method's frame starts here: registers from it on are its */
        /* ---- virtuals a loop carries round (J40 8f) ----
        ** The outermost loop: what its body brings to the back edge virtual (cand, this pass) the next pass's entry
        ** takes from the real objects (carry: checks the class and the field types, copies the fields to the
        ** slot, keeps the object in vorigin[slot]), so they stay virtual round after round. Until the slot is
        ** built again (inline_construct clears vorigin) the virtual is that object: made real, it is that object,
        ** and a store into it (another register may hold it) leaves first (v_store_check). */
        VEnt carry[kMaxV], cand[kMaxV], anyv[kMaxV];
        int ncarry = 0, ncand = 0, nanyv = 0;
        /* registers the loop never writes holding an instance it reads: carried as they are (read-only), in the
        ** last kInvSlots of the area (8 fields each), so the field reads are the area's and their types known */
        static const int kInvSlots = 64;
        VEnt inv[8];
        int ninv = 0;
        void find_invariants()
        {
            ninv = 0;
            bool wr[256] = {};
            for (int32_t pc = body; pc <= end; pc += instruction_word_count(fn->code[pc]))
            {
                int w[8];
                const int n = writes(pc, w);
                const uint32_t i = fn->code[pc];
                const OpCode op = (OpCode)ZEN_OP(i);
                if (n >= 0)
                {
                    for (int k = 0; k < n; k++)
                        if (w[k] >= 0 && w[k] < 256)
                            wr[w[k]] = true;
                    continue;
                }
                const bool call = op == OP_CALL || op == OP_CALLGLOBAL || op == OP_CALLMOD || op == OP_INVOKE ||
                                  op == OP_INVOKE_VT || op == OP_INVOKE_R || op == OP_INVOKE_VT_R;
                if (!call)
                    return; /* (what it writes is not known here: none) */
                for (int r = ZEN_A(i); r < 256; r++)
                    wr[r] = true; /* the result and the callee's frame above it */
            }
            for (int r = 0; r < fn->num_regs && r < 256 && ninv < 8; r++)
            {
                if (wr[r] || !live_at(end, r) || !is_instance(samp[r]))
                    continue;
                const ObjInstance *in = as_instance(samp[r]);
                const ObjClass *k = in->klass;
                if (k->num_fields < 1 || k->num_fields > 8 || in->num_fields < k->num_fields)
                    continue;
                VEnt v{};
                v.r = (int16_t)r;
                v.slot = (int16_t)(kVSlots - kInvSlots + 8 * ninv);
                v.s.k = (ObjClass *)k;
                v.s.nf = (uint8_t)k->num_fields;
                for (int f = 0; f < k->num_fields; f++)
                {
                    const ValueType t = in->fields[f].type;
                    v.s.ft[f] = t == VAL_INT || t == VAL_FLOAT ? (uint8_t)(t + 1) : 0;
                }
                inv[ninv++] = v;
            }
        }
        bool cand_seen = false, cand_rec = false, carry_off = false;
        uint8_t carry_own[kVSlots] = {};
        const uint8_t *vcarry = nullptr; /* the outermost's carry_own (shared down the chain) */
        int32_t carried(int slot) const { return vcarry && slot >= 0 && slot < kVSlots && vcarry[slot] ? 1 : 0; }
        Obj **vorigin_at(int slot) const { return vji->vorigin + slot; }

        /* the outermost code: virtual objects on, the area of ji's function made at the first use */
        void v_setup(JitInfo *root)
        {
            v_on = false;
            if (g_novirt || !root)
                return;
            if (!root->varea)
                root->varea = (Value *)calloc(kVSlots, sizeof(Value));
            if (!root->vorigin)
                root->vorigin = (Obj **)calloc(kVSlots, sizeof(Obj *));
            if (!root->varea || !root->vorigin)
                return;
            vcarry = carry_own;
            vji = root;
            vnext = &vnext_own;
            vnext_start = 0;
            v_on = true;
        }
        /* ---- which registers are live (read before written on some way on) before each pc of [body, end] ----
        ** Only to drop a virtual that nothing reads any more instead of making it real at a jump or before a call.
        ** Conservative: an instruction not known here, a way out of the code, a function with closures (they read
        ** registers through upvalues): everything live. */
        uint64_t (*lv)[4] = nullptr;
        static void bset(uint64_t *b, int r) { if (r >= 0 && r < 256) b[r >> 6] |= 1ull << (r & 63); }
        static void ball(uint64_t *b) { b[0] = b[1] = b[2] = b[3] = ~0ull; }
        bool live_at(int32_t pc, int r) const
        {
            if (r >= fn->num_regs && r < 256)
                return false; /* above the frame: a callee's frame, done with */
            if (!lv || pc < 0 || pc >= fn->code_count || r < 0 || r >= 256)
                return true;
            return (lv[pc][r >> 6] >> (r & 63)) & 1;
        }
        /* registers instruction pc may read (rd), its successors (succ, -2 for "out of the code"); false when the
        ** instruction is not known here */
        bool flow(int32_t pc, uint64_t *rd, int32_t *succ, int *nsucc) const
        {
            const uint32_t i = fn->code[pc];
            const OpCode op = (OpCode)ZEN_OP(i);
            const int a = ZEN_A(i), b = ZEN_B(i), c = ZEN_C(i);
            const int w = instruction_word_count(i);
            *nsucc = 0;
            bool falls = true;
            auto range = [&](int from) { for (int r = from; r < 256; r++) bset(rd, r); };
            switch (op)
            {
            case OP_LOADI: case OP_LOADK: case OP_LOADNIL: case OP_GETGLOBAL: case OP_NEWARRAY: case OP_NEWMAP:
            case OP_GETUPVAL: case OP_GETGLOBAL_AUG:
                break;
            case OP_SETGLOBAL: case OP_SETUPVAL: case OP_SETGLOBAL_AUG:
                bset(rd, a);
                break;
            case OP_CLOSURE: /* (takes the addresses of the registers it captures; read later, through upvalues) */
            {
                const Value *k = constant(ZEN_BX(i));
                if (!k || !is_func(*k))
                    return false;
                const ObjFunc *cf = as_func(*k);
                for (int j = 0; j < cf->upvalue_count; j++)
                    if (cf->upval_descs[j].is_local)
                        bset(rd, cf->upval_descs[j].index);
                break;
            }
            case OP_CLOSE: /* (copies every register from A on into the upvalues that close) */
                range(a);
                break;
            case OP_IDIVK:
                bset(rd, b);
                break;
            case OP_POW: case OP_CONTAINS:
                bset(rd, b), bset(rd, c);
                break;
            case OP_DELINDEX:
                bset(rd, a), bset(rd, b);
                break;
            case OP_GETSLICE:
                bset(rd, b);
                for (int r = c; r <= c + 2; r++)
                    bset(rd, r);
                break;
            case OP_ASSERT:
                bset(rd, a), bset(rd, b);
                break;
            case OP_RAISE: /* (no handler here: out of the function) */
                bset(rd, a);
                falls = false;
                break;
            case OP_JMPIFEQNIL: case OP_JMPIFNEQNIL:
                bset(rd, a);
                succ[(*nsucc)++] = pc + 1 + ZEN_SBX(i);
                break;
            case OP_LOADBOOL:
                if (c)
                    falls = false, succ[(*nsucc)++] = pc + 2;
                break;
            case OP_MOVE: case OP_NOT: case OP_NEG: case OP_LEN:
            case OP_ADDI: case OP_SUBI: case OP_MULI: case OP_IDIVI: case OP_MODI:
            case OP_GETFIELD_IDX: case OP_GETFIELD: case OP_GETFIELD_IDXC:
                bset(rd, b);
                break;
            case OP_ADDK: case OP_SUBK: case OP_MULK: case OP_DIVK: case OP_RSUBK: case OP_MODK:
                /* (word 2 reads R[B] and the register word 1 wrote the constant to) */
                bset(rd, b);
                break;
            case OP_GETFIELD_MUL: case OP_GETFIELD_SUB:
            {
                /* word 1 writes R[A], word 2 reads it and its other operand */
                bset(rd, b);
                const uint32_t w2 = fn->code[pc + 1];
                if (ZEN_B(w2) != a)
                    bset(rd, ZEN_B(w2));
                if (ZEN_C(w2) != a)
                    bset(rd, ZEN_C(w2));
                break;
            }
            case OP_ADD: case OP_ADD_AUG: case OP_SUB: case OP_SUB_AUG: case OP_MUL: case OP_DIV: case OP_MOD:
            case OP_IDIV: case OP_SHL: case OP_SHR: case OP_BAND: case OP_BAND_AUG: case OP_BOR: case OP_BOR_AUG:
            case OP_BXOR: case OP_BXOR_AUG: case OP_EQ: case OP_LT: case OP_LE: case OP_IS: case OP_GETINDEX:
                bset(rd, b), bset(rd, c);
                break;
            case OP_SETINDEX: case OP_SETFIELD: case OP_SETFIELD_IDX: case OP_SETFIELD_IDXC: case OP_APPEND:
                bset(rd, a), bset(rd, b), bset(rd, c);
                break;
            case OP_JMP:
                falls = false;
                succ[(*nsucc)++] = pc + 1 + ZEN_SBX(i);
                break;
            case OP_JMPIF: case OP_JMPIFNOT: case OP_JMPIFNIL: case OP_JMPIFNOTNIL:
                bset(rd, a);
                succ[(*nsucc)++] = pc + 1 + ZEN_SBX(i);
                break;
            /* (R[B] against R[C] / K[C] / the imm8 C; A too, to be safe) */
            case OP_LTJMPIFNOT: case OP_LEJMPIFNOT: case OP_EQJMPIFNOT: case OP_NEJMPIFNOT:
                bset(rd, a), bset(rd, b), bset(rd, c);
                succ[(*nsucc)++] = pc + 2 + ZEN_SBX(fn->code[pc + 1]);
                break;
            case OP_LTKJMPIFNOT: case OP_LEKJMPIFNOT: case OP_GTKJMPIFNOT: case OP_GEKJMPIFNOT:
            case OP_LTIJMPIFNOT: case OP_LEIJMPIFNOT: case OP_GTIJMPIFNOT: case OP_GEIJMPIFNOT:
            case OP_EQIJMPIFNOT: case OP_NEIJMPIFNOT:
                bset(rd, a), bset(rd, b);
                succ[(*nsucc)++] = pc + 2 + ZEN_SBX(fn->code[pc + 1]);
                break;
            case OP_FORLOOP: case OP_FORPREP:
                bset(rd, a), bset(rd, a + 1), bset(rd, a + 2);
                succ[(*nsucc)++] = pc + 1 + ZEN_SBX(i);
                break;
            case OP_FOR_NEXT:
                bset(rd, a), bset(rd, b), bset(rd, b + 1);
                succ[(*nsucc)++] = pc + 2 + (int32_t)fn->code[pc + 1];
                break;
            case OP_RETURN:
                for (int r = a; r < a + (b > 0 ? b - 1 : 255) && r < 256; r++)
                    bset(rd, r);
                falls = false;
                break;
            case OP_RETURNNIL: case OP_HALT:
                falls = false;
                break;
            /* a call reads its arguments (R[A+1..A+B]; a spread or keywords: everything from A on) */
            case OP_CALL: case OP_CALLGLOBAL:
                if (b & 0xC0)
                    range(a);
                else
                {
                    if (op == OP_CALL)
                        bset(rd, a);
                    for (int r = a + 1; r <= a + b; r++)
                        bset(rd, r);
                }
                break;
            case OP_CALLMOD:
                range(a);
                break;
            case OP_INVOKE: case OP_INVOKE_VT: case OP_INVOKE_R: case OP_INVOKE_VT_R:
                if (b & 0xC0)
                    range(op == OP_INVOKE_R || op == OP_INVOKE_VT_R ? std::min(a, c) : a);
                else
                {
                    bset(rd, op == OP_INVOKE_R || op == OP_INVOKE_VT_R ? c : a);
                    for (int r = a + 1; r <= a + b; r++)
                        bset(rd, r);
                }
                break;
            default:
                return false;
            }
            if (falls)
                succ[(*nsucc)++] = pc + w;
            return true;
        }
        void liveness()
        {
            free(lv);
            lv = nullptr;
            /* the whole function (a loop's registers may be read after it); any instruction not known here (a
            ** try's handler is reached from anywhere in its block, a closure reads registers through upvalues): no
            ** table, everything live */
            const int32_t n = fn->code_count;
            uint64_t (*t)[4] = (uint64_t(*)[4])calloc((size_t)n, sizeof *t);
            uint8_t *start = (uint8_t *)calloc((size_t)n, 1);
            bool known_all = t && start && fn->handler_count == 0; /* (a handler reads registers from anywhere) */
            for (int32_t pc = 0; pc < n && known_all; pc += instruction_word_count(fn->code[pc]))
            {
                start[pc] = 1;
                uint64_t rd[4] = {0, 0, 0, 0};
                int32_t succ[4];
                int ns = 0;
                known_all = flow(pc, rd, succ, &ns) && ZEN_OP(fn->code[pc]) != OP_CLOSURE;
            }
            for (bool changed = known_all; changed;)
            {
                changed = false;
                for (int32_t pc = n - 1; pc >= 0; pc--)
                {
                    if (!start[pc])
                        continue; /* the second word of an instruction */
                    uint64_t in[4] = {0, 0, 0, 0}, out[4] = {0, 0, 0, 0};
                    int32_t succ[4];
                    int ns = 0;
                    flow(pc, in, succ, &ns);
                    for (int k = 0; k < ns; k++)
                    {
                        if (succ[k] < 0 || succ[k] >= n || !start[succ[k]])
                        {
                            ball(out);
                            continue;
                        }
                        for (int q = 0; q < 4; q++)
                            out[q] |= t[succ[k]][q];
                    }
                    int wr[8];
                    int nw = writes(pc, wr);
                    const OpCode op = (OpCode)ZEN_OP(fn->code[pc]);
                    {
                        /* a call with one result writes R[A] whatever else it does */
                        const uint32_t ci = fn->code[pc];
                        const bool one = ((op == OP_CALL || op == OP_CALLGLOBAL) && ZEN_C(ci) == 1) || op == OP_INVOKE ||
                                         op == OP_INVOKE_VT || op == OP_INVOKE_R || op == OP_INVOKE_VT_R;
                        if (nw < 0 && one && !(ZEN_B(ci) & 0xC0))
                            wr[0] = ZEN_A(ci), nw = 1;
                    }
                    if (op != OP_FORLOOP && op != OP_FOR_NEXT && op != OP_FORPREP)
                        for (int k = 0; k < nw; k++)
                            if (wr[k] >= 0 && wr[k] < 256)
                                out[wr[k] >> 6] &= ~(1ull << (wr[k] & 63));
                    for (int q = 0; q < 4; q++)
                        in[q] |= out[q];
                    for (int q = 0; q < 4; q++)
                        if (in[q] != t[pc][q])
                            t[pc][q] = in[q], changed = true;
                }
            }
            /* the other words of an instruction (a K op's operator runs at its second word): its own */
            for (int32_t pc = 0; pc < n && known_all; pc++)
                if (!start[pc] && pc > 0)
                    memcpy(t[pc], t[pc - 1], sizeof t[pc]);
            free(start);
            if (known_all)
                lv = t;
            else
                free(t);
        }

        int vlive() const
        {
            int n = 0;
            for (int r = 0; r < vhi; r++)
                n += vr[r];
            return n;
        }
        bool chain_live() const
        {
            for (const Translator *t = this; t; t = t->inl_parent)
                if (t->vlive())
                    return true;
            return false;
        }
        bool arg_slot(int slot) const
        {
            for (int k = 0; k < nvin; k++)
                if (vin[k].slot == slot)
                    return true;
            return false;
        }
        int vslot_alloc(int nf)
        {
            if (!vnext || *vnext + nf > kVSlots - kInvSlots)
                return -1;
            const int r = *vnext;
            *vnext += nf;
            return r;
        }
        Value *varea_at(int slot) const { return vji->varea + slot; }
        /* the registers of this code that are virtual now */
        int v_state(VEnt *out) const
        {
            int n = 0;
            for (int r = 0; r < vhi && n < kMaxV; r++)
                if (vr[r])
                    out[n++] = VEnt{(int16_t)r, vslot[r], shp[r]};
            return n;
        }
        /* A list for jit_materialize (kept by the outermost function): ents of this code, and with chain the virtuals
        ** of the methods this one sits in (their registers below rdi); null when empty or full */
        bool snap_full = false; /* make_snap had no room */
        VSnap *make_snap(const VEnt *ents, int n, bool chain)
        {
            VSnapEnt all[64];
            int m = 0;
            for (int k = 0; k < n && m < 64; k++)
                all[m++] = VSnapEnt{16 * ents[k].r, ents[k].slot, ents[k].s.nf, carried(ents[k].slot), ents[k].s.k};
            int32_t below = 0;
            for (const Translator *t = this; chain && t->inl_parent; t = t->inl_parent)
            {
                below += 16 * t->inl_cb;
                const Translator *p = t->inl_parent;
                for (int r = 0; r < p->vhi && m < 64; r++)
                    if (p->vr[r] && !(p->v_clobber >= 0 && r >= p->v_clobber))
                        all[m++] = VSnapEnt{16 * r - below, p->vslot[r], p->shp[r].nf, carried(p->vslot[r]), p->shp[r].k};
            }
            if (m == 0)
                return nullptr; /* nothing virtual for it (the caller's own list was empty, its parents' left out) */
            if (vji->nvsnaps >= kMaxVSnaps)
                return snap_full = true, nullptr;
            /* the same list made before: that one */
            for (int q = vji->nvsnaps - 1; q >= 0 && q >= vji->nvsnaps - 64; q--)
            {
                const VSnap *o = vji->vsnaps[q];
                if (o->n == m && memcmp(o->e, all, sizeof(VSnapEnt) * (size_t)m) == 0)
                    return vji->vsnaps[q];
            }
            if (vji->nvsnaps == vji->capvsnaps)
            {
                const int nc = vji->capvsnaps ? vji->capvsnaps * 2 : 64;
                VSnap **nv = (VSnap **)realloc(vji->vsnaps, sizeof(VSnap *) * (size_t)nc);
                if (!nv)
                    return snap_full = true, nullptr;
                vji->vsnaps = nv;
                vji->capvsnaps = nc;
            }
            VSnap *sn = (VSnap *)calloc(1, sizeof(VSnap) + sizeof(VSnapEnt) * (size_t)m);
            if (!sn)
                return snap_full = true, nullptr;
            sn->n = m;
            sn->area = vji->varea;
            sn->origin = vji->vorigin;
            memcpy(sn->e, all, sizeof(VSnapEnt) * (size_t)m);
            vji->vsnaps[vji->nvsnaps++] = sn;
            return sn;
        }
        /* call jit_materialize(vm, rdi, sn): rdi kept, everything else caller-saved lost */
        void emit_materialize(const VSnap *sn)
        {
            enum { rAX = 0, rDX = 2, rSI = 6, rDI = 7 };
            push(rDI);
            mov_rr(rSI, rDI);
            mov_imm(rDX, (uint64_t)(uintptr_t)sn);
            mov_imm(rDI, (uint64_t)(uintptr_t)vm);
            mov_imm(rAX, (uint64_t)(uintptr_t)&jit_materialize);
            e.byte(0xFF), e.byte(0xD0); /* call rax */
            pop(rDI);
        }
        /* the machine registers from R[] again (a C call lost xmm8..15), the dirty marks left as they are */
        void reload_all_cache()
        {
            for (int k = 0; k < ncache && use_cache; k++)
            {
                const int r = cache_r[k], m = mreg[r];
                if (m >= 16)
                    sse_rm(0xF2, 0x10, m - 16, val(r));
                else
                    ld(m, 7, val(r));
            }
        }
        /* drop the virtual registers of the slots in ents (now real), noting they hold an instance */
        void v_made_real(const VEnt *ents, int n)
        {
            for (int k = 0; k < n; k++)
                for (int r = 0; r < vhi; r++)
                    if (vr[r] && vslot[r] == ents[k].slot)
                    {
                        vr[r] = false;
                        kt[r] = (uint8_t)(VAL_OBJ + 1);
                        if (arg_slot(vslot[r]))
                            v_arg_escaped = true;
                    }
        }
        /* make the virtuals ents (and every register sharing their slots) real here, on the way through; the
        ** outermost code then leaves at `pc` if a collection is due (the state after: what remains virtual) */
        void materialize(VEnt *ents, int n, int32_t pc)
        {
            VEnt all[kMaxV];
            int m = 0;
            for (int r = 0; r < vhi && m < kMaxV; r++)
                if (vr[r])
                    for (int k = 0; k < n; k++)
                        if (ents[k].slot == vslot[r])
                        {
                            all[m++] = VEnt{(int16_t)r, vslot[r], shp[r]};
                            break;
                        }
            if (!m)
                return;
            VSnap *sn = make_snap(all, m, false);
            if (!sn)
            {
                e.oom = true; /* (no room for the list: this compile fails) */
                why = "virtual lists full";
                return;
            }
            emit_materialize(sn);
            reload_all_cache();
            v_made_real(all, m);
            if (inl)
                inl_allocates = true;
            else
                gc_due_exit(pc);
        }
        /* every live virtual made real at pc (before a call); the dead ones dropped */
        void materialize_all(int32_t pc)
        {
            VEnt st[kMaxV];
            int n = v_state(st);
            for (int j = 0; j < n;)
                if (!live_at(pc, st[j].r))
                    st[j] = st[--n];
                else
                    j++;
            materialize(st, n, pc);
            for (int r = 0; r < vhi; r++)
                vr[r] = false;
        }

        int32_t seen_pc = -1;          /* recompiled after its checks failed at this pc: */
        const Value *seen = nullptr;   /* the registers there, taken as the types at that instruction */

        /* ---- what is known of each register's type where the code is being emitted ----
        ** kt[r]: a ValueType + 1, or 0 when not known. A fact comes from a type the code itself writes (LOADI, an
        ** add of two known ints...), from a check that passed (it exits when it fails), or from the checks at the
        ** entry of the whole code (entry[]: the types the back edge's registers had, or a function's arguments,
        ** kept where the code keeps them). Within one instruction a register it already wrote is not known (see
        ** Emitter::wt). After the instruction: the registers it writes (writes()) take the type it wrote on every
        ** path, else not known; an instruction that calls out forgets everything (a closure may change any
        ** register). A jump target meets the facts of every way in; a backward jump's are only known at its end,
        ** so translate runs again with them until no target assumed more than its ways in give (facts only
        ** shrink: it ends). */
        uint8_t kt[256];
        uint8_t entry[256];
        bool calls_out = false;
        bool no_capture = false; /* no OP_CLOSURE here: script code a call runs cannot reach these registers */
        /* the lowest register a call at pc may change: a call writes its own R[A] and up (its frame, its results);
        ** what is below keeps its facts when no closure of this function holds a register. -1: everything */
        int call_floor(int32_t pc) const
        {
            if (!no_capture || blind)
                return -1;
            const uint32_t i = fn->code[pc];
            switch ((OpCode)ZEN_OP(i))
            {
            case OP_CALL: case OP_CALLGLOBAL: case OP_CALLMOD:
            case OP_INVOKE: case OP_INVOKE_VT: case OP_INVOKE_R: case OP_INVOKE_VT_R:
                return ZEN_A(i);
            default:
                return -1;
            }
        }
        struct Target
        {
            int32_t pc;
            bool any_prev, any_cur; /* a jump seen in the previous pass / in this one */
            bool fall;              /* reached by falling through in this pass (fall_kt then) */
            bool labeled;           /* its label passed in this pass (used then) */
            uint8_t prev[256], cur[256], used[256], fall_kt[256];
            /* the virtual objects the code at its label assumes (vc this pass, vp the last one's): each way in
            ** brings at least these (else vc is lowered and the passes go on), any other it brings is made real on
            ** that way (v_edge) */
            bool v_prev, v_cur;
            int nvp, nvc;
            VEnt vp[kMaxV], vc[kMaxV];
        };
        Target *tg = nullptr;
        int ntg = 0, captg = 0;
        int32_t *tix = nullptr; /* per pc of the region: its Target, or -1 */
        bool late_target = false; /* a target made after its label passed: not checked in this pass */
        uint8_t bfact[256];     /* facts the current instruction states for its own jumps (FORLOOP's back edge) */
        int nbfact = 0;
        int bfact_r[8];

        int known(int r) const { return r >= 0 && r < 256 && !e.wt[r] && kt[r] ? kt[r] - 1 : -1; }

        /* ---- payloads kept in machine registers, written through ----
        ** A few registers of the frame (the most used ones whose type is known as an int or a float) also live in a
        ** machine register: rbx, r12..r15 (kept by C calls; the code saves them) or xmm8..xmm15. R[] in memory stays
        ** the truth: every write still goes there, and the machine register follows it (store_int / store_float),
        ** or is loaded again after the instruction (any other write, a call). So an exit needs nothing. Reads take the
        ** machine register while it is up to date (mr). A conditional jump inside the code with one out of date
        ** (never seen) gives up the registers for this compile (cache_broken). */
        bool use_cache = false, cache_broken = false;
        int8_t mreg[256];         /* -1, a GPR number, or 16 + an xmm number */
        int ncache = 0, cache_r[13];
        int nsaved = 0;           /* GPRs pushed by the prologue (rbx, r12..r15 in that order) */
        int32_t icount[256], fcount[256]; /* uses of each register while known as an int / a float (the choice) */
        size_t *epi = nullptr;    /* jumps to the shared epilogue (it pops the GPRs) */
        int nepi = 0, capepi = 0;

        int mr(int r) const { return use_cache && r >= 0 && r < 256 && mreg[r] >= 0 && !e.dirty[r] ? mreg[r] : -1; }
        void sse_rr(uint8_t pfx, bool w, uint8_t op, int reg, int rmr)
        {
            if (pfx)
                e.byte(pfx);
            const uint8_t rex = (uint8_t)(0x40 | (w ? 8 : 0) | ((reg >> 3) << 2) | (rmr >> 3));
            if (rex != 0x40)
                e.byte(rex);
            e.byte(0x0F), e.byte(op), e.byte((uint8_t)(0xC0 | ((reg & 7) << 3) | (rmr & 7)));
        }
        void sse_rm(uint8_t pfx, uint8_t op, int reg, int32_t disp) /* op xmm, [rdi + disp] */
        {
            if (pfx)
                e.byte(pfx);
            if (reg >= 8)
                e.byte(0x44);
            e.byte(0x0F), e.byte(op), e.byte((uint8_t)(0x80 | ((reg & 7) << 3) | 7));
            e.u32((uint32_t)disp);
        }
        /* GPR `to` = R[r]'s payload */
        void ld_int(int to, int r)
        {
            const int m = mr(r);
            if (m < 0)
                ld(to, 7, val(r));
            else if (m >= 16)
                sse_rr(0x66, true, 0x7E, m - 16, to); /* movq to, xmm */
            else if (m != to)
                mov_rr(to, m);
        }
        /* cmp rax, R[r] */
        void cmp_rax_reg(int r)
        {
            if (mr(r) >= 0)
                ld_int(RCX, r), e.op_rax_rcx(0x39);
            else
                e.op_r_m(0x3B, RAX, val(r));
        }
        /* xmm x = R[r]'s payload (a float's bits) */
        void ld_f(int x, int r)
        {
            const int m = mr(r);
            if (m < 0)
                e.movsd_load(x, val(r));
            else if (m >= 16)
                sse_rr(0x66, false, 0x28, x, m - 16); /* movapd x, xmm (the whole register: no false dependency) */
            else
                sse_rr(0x66, true, 0x6E, x, m);       /* movq x, gpr */
        }
        /* xmm x = R[r] (an int) as a double */
        void cvt_f(int x, int r)
        {
            const int m = mr(r);
            if (m < 0)
                e.cvtsi2sd_load(x, val(r));
            else if (m < 16)
                sse_rr(0xF2, true, 0x2A, x, m);       /* cvtsi2sd x, gpr */
            else
            {
                sse_rr(0x66, true, 0x7E, m - 16, RAX);
                e.cvtsi2sd_rax(x);
            }
        }
        /* the machine register of R[a] takes the payload just written from GPR g (or xmm x) */
        void sync_gpr(int a, int g)
        {
            if (!use_cache || a < 0 || a >= 256 || mreg[a] < 0)
                return;
            const int m = mreg[a];
            if (m >= 16)
                sse_rr(0x66, true, 0x6E, m - 16, g);
            else if (m != g)
                mov_rr(m, g);
            e.dirty[a] = 0;
        }
        void sync_xmm(int a, int x)
        {
            if (!use_cache || a < 0 || a >= 256 || mreg[a] < 0)
                return;
            const int m = mreg[a];
            if (m >= 16)
                sse_rr(0x66, false, 0x28, m - 16, x); /* movapd */
            else
                sse_rr(0x66, true, 0x7E, x, m); /* movq gpr, x */
            e.dirty[a] = 0;
        }
        /* mov [rdi + val(a)], g and its machine register */
        void st_payload(int a, Reg g)
        {
            e.store(val(a), g);
            sync_gpr(a, g);
        }
        /* the machine registers of R[] out of date loaded again */
        void reload_dirty()
        {
            for (int k = 0; k < ncache && use_cache; k++)
            {
                const int r = cache_r[k];
                if (!e.dirty[r])
                    continue;
                const int m = mreg[r];
                if (m >= 16)
                    sse_rm(0xF2, 0x10, m - 16, val(r));
                else
                    ld(m, 7, val(r));
            }
        }
        /* mov eax, v; ret, through the epilogue when the prologue saved GPRs */
        void emit_ret(int32_t v)
        {
            if (inl)
            {
                if (v & kJitReturn)
                {
                    e.movups_load(0, slot(v & 0xFF)); /* xmm0 = the value returned */
                    if (ninl_rets == 64)
                        e.oom = true;
                    else
                        inl_rets[ninl_rets++] = e.jmp();
                }
                else
                {
                    e.byte(0xB8), e.u32((uint32_t)v); /* mov eax, the pc and flags */
                    if (ninl_exits == 256)
                        e.oom = true;
                    else
                        inl_exits[ninl_exits++] = e.jmp();
                }
                return;
            }
            if (!nsaved)
            {
                e.ret_imm(v);
                return;
            }
            e.byte(0xB8), e.u32((uint32_t)v);
            if (nepi == capepi)
            {
                const int ncap = capepi ? capepi * 2 : 32;
                size_t *ne = (size_t *)realloc(epi, sizeof(size_t) * (size_t)ncap);
                if (!ne)
                {
                    e.oom = true;
                    return;
                }
                epi = ne;
                capepi = ncap;
            }
            epi[nepi++] = e.jmp();
        }
        bool kint(int r) const { return known(r) == VAL_INT; }
        bool kflt(int r) const { return known(r) == VAL_FLOAT; }
        /* a check of R[r] passed on every path from here on in this instruction */
        void fact(int r, int type)
        {
            if (r >= 0 && r < 256 && !e.wt[r])
                kt[r] = (uint8_t)(type + 1);
        }

        /* ---- generic forms on any of the 16 registers: op [base + disp32] (base never rsp or r12) ---- */
        void rex_rm(bool w, int reg, int base)
        {
            const uint8_t rex = (uint8_t)(0x40 | (w ? 8 : 0) | ((reg >> 3) << 2) | (base >> 3));
            if (rex != 0x40)
                e.byte(rex);
        }
        void modrm_disp(int reg, int base, int32_t disp)
        {
            e.byte((uint8_t)(0x80 | ((reg & 7) << 3) | (base & 7)));
            e.u32((uint32_t)disp);
        }
        /* op with a 64-bit (w) or 32-bit operand; reg is the register or the /ext */
        void rm(uint8_t op, bool w, int reg, int base, int32_t disp)
        {
            rex_rm(w, reg, base);
            e.byte(op);
            modrm_disp(reg, base, disp);
        }
        void ld(int r, int base, int32_t disp) { rm(0x8B, true, r, base, disp); }
        void st(int base, int32_t disp, int r) { rm(0x89, true, r, base, disp); }
        void lea(int r, int base, int32_t disp) { rm(0x8D, true, r, base, disp); }
        void st_imm32(int base, int32_t disp, int32_t v, bool w)
        {
            rm(0xC7, w, 0, base, disp);
            e.u32((uint32_t)v);
        }
        void cmp_dword_imm(int base, int32_t disp, int32_t v)
        {
            rm(0x81, false, 7, base, disp);
            e.u32((uint32_t)v);
        }
        void cmp_byte_imm(int base, int32_t disp, uint8_t v)
        {
            rm(0x80, false, 7, base, disp);
            e.byte(v);
        }
        void inc_dword(int base, int32_t disp) { rm(0xFF, false, 0, base, disp); }
        void dec_dword(int base, int32_t disp) { rm(0xFF, false, 1, base, disp); }
        void push(int r)
        {
            if (r >= 8)
                e.byte(0x41);
            e.byte((uint8_t)(0x50 + (r & 7)));
        }
        void pop(int r)
        {
            if (r >= 8)
                e.byte(0x41);
            e.byte((uint8_t)(0x58 + (r & 7)));
        }
        void mov_rr(int d, int src)
        {
            e.byte((uint8_t)(0x48 | ((src >> 3) << 2) | (d >> 3)));
            e.byte(0x89);
            e.byte((uint8_t)(0xC0 | ((src & 7) << 3) | (d & 7)));
        }
        void mov_imm(int r, uint64_t v)
        {
            e.byte((uint8_t)(0x48 | (r >> 3)));
            e.byte((uint8_t)(0xB8 + (r & 7)));
            e.u64(v);
        }
        void patch_here(size_t at) { e.patch32(at, (uint32_t)((int32_t)e.len - (int32_t)(at + 4))); }

        ~Translator()
        {
            free(label);
            free(lv);
            free(fix);
            free(tg);
            free(tix);
            free(epi);
        }

        /* an exit takes the virtual objects alive here (its stub makes them real); kJitReload follows an inline
        ** method's own exit, which did that already */
        void add_fix(size_t at, int32_t target, bool exit)
        {
            const VSnap *sn = nullptr;
            if (exit && v_on && target != kJitReload && chain_live())
            {
                VEnt st[kMaxV];
                const int n = v_state(st);
                sn = make_snap(st, n, true);
                if (!sn && snap_full)
                    e.oom = true, why = "virtual lists full";
            }
            add_fix_snap(at, target, exit, sn);
        }
        void add_fix_snap(size_t at, int32_t target, bool exit, const VSnap *sn)
        {
            if (nfix == capfix)
            {
                int ncap = capfix ? capfix * 2 : 64;
                Fixup *nf = (Fixup *)realloc(fix, sizeof(Fixup) * (size_t)ncap);
                if (!nf)
                {
                    e.oom = true;
                    return;
                }
                fix = nf;
                capfix = ncap;
            }
            fix[nfix++] = Fixup{at, target, exit, sn};
        }

        /* R[r] must be an int, or leave at `pc` (that instruction not run); sure: on every path of the instruction
        ** from here (not inside one of its branches), so a fact after it */
        void guard_int(int r, int32_t pc, bool sure = true)
        {
            if (kint(r))
                return;
            e.cmp_byte(slot(r), VAL_INT);
            add_fix(e.jcc(0x85), pc | kGuardExit, true);
            if (sure)
                fact(r, VAL_INT);
        }
        /* R[A] = rax as an int; the type word is left alone when it already says int */
        void store_int(int a)
        {
            if (kint(a))
                e.wt[a] = e.wt[a] ? Emitter::kWroteMixed : (uint8_t)(VAL_INT + 1);
            else
                e.store_imm32(slot(a), VAL_INT); /* type = 2, the rest of the first word 0 */
            st_payload(a, RAX);
        }
        /* a jump to pc `to`: inside the loop to its label, anywhere else out of the compiled code */
        void branch(uint8_t cc, int32_t to)
        {
            const bool inside = to >= body && to <= end;
            if (inside && use_cache)
                for (int k = 0; k < ncache; k++)
                    if (e.dirty[cache_r[k]])
                    {
                        if (cc)
                            cache_broken = true; /* (not seen: no instruction writes, then jumps on a condition) */
                        else
                            reload_dirty();
                        break;
                    }
            if (!(inside && v_on && v_branch(cc, to)))
                add_fix(cc ? e.jcc(cc) : e.jmp(), to, !inside);
            if (inside)
            {
                uint8_t st[256];
                jump_state(st);
                arrive(to, st);
            }
        }

        /* ---- the facts across instructions (see kt) ---- */
        bool blind = false;    /* no facts at all: the last resort when the passes do not settle */
        bool no_entry = false; /* an entry check failed before: assume no types at the entry */
        bool dead = false;     /* the instruction before does not fall through */
        int32_t cur_pc = 0;

        /* the registers instruction pc writes (out[], at most 8), -1 for any (a call: a closure, a callee's frame) */
        int writes(int32_t pc, int *out) const
        {
            const uint32_t i = fn->code[pc];
            const int a = ZEN_A(i), b = ZEN_B(i);
            switch ((OpCode)ZEN_OP(i))
            {
            case OP_LOADI: case OP_MOVE: case OP_ADD: case OP_ADD_AUG: case OP_SUB: case OP_SUB_AUG: case OP_MUL:
            case OP_BAND: case OP_BAND_AUG: case OP_BOR: case OP_BOR_AUG: case OP_BXOR: case OP_BXOR_AUG:
            case OP_ADDI: case OP_SUBI: case OP_MULI: case OP_MODK: case OP_MODI: case OP_DIV: case OP_LOADK:
            case OP_LT: case OP_LE: case OP_EQ: case OP_GETINDEX: case OP_LOADNIL: case OP_GETFIELD_IDX:
            case OP_GETGLOBAL: case OP_GETFIELD: case OP_MOD: case OP_IDIV: case OP_IDIVI: case OP_LEN: case OP_SHL:
            case OP_SHR: case OP_LOADBOOL: case OP_NOT: case OP_IS: case OP_GETFIELD_IDXC: case OP_NEG: case OP_DIVK:
            case OP_ADDK: case OP_SUBK: case OP_MULK: case OP_RSUBK: case OP_NEWARRAY: case OP_GETUPVAL:
            case OP_GETGLOBAL_AUG: case OP_CLOSURE:
                out[0] = a;
                return 1;
            case OP_GETFIELD_MUL: case OP_GETFIELD_SUB:
                out[0] = a;
                out[1] = ZEN_A(fn->code[pc + 1]);
                return 2;
            case OP_FORLOOP: case OP_FORPREP:
                out[0] = a, out[1] = a + 1, out[2] = a + 3;
                return 3;
            case OP_FOR_NEXT:
                out[0] = a, out[1] = b + 1;
                return 2;
            case OP_LTJMPIFNOT: case OP_LEJMPIFNOT: case OP_EQJMPIFNOT: case OP_NEJMPIFNOT: case OP_LTKJMPIFNOT:
            case OP_LEKJMPIFNOT: case OP_GTKJMPIFNOT: case OP_GEKJMPIFNOT: case OP_LTIJMPIFNOT: case OP_LEIJMPIFNOT:
            case OP_GTIJMPIFNOT: case OP_GEIJMPIFNOT: case OP_EQIJMPIFNOT: case OP_NEIJMPIFNOT: case OP_JMP:
            case OP_JMPIFNIL: case OP_JMPIFNOTNIL: case OP_JMPIFEQNIL: case OP_JMPIFNEQNIL: case OP_JMPIF:
            case OP_JMPIFNOT: case OP_RAISE: case OP_RETURN: case OP_RETURNNIL: case OP_HALT: case OP_SETINDEX:
            case OP_SETFIELD: case OP_SETFIELD_IDX: case OP_SETFIELD_IDXC: case OP_APPEND:
            case OP_SETUPVAL: /* (another frame's register, or a closed upvalue: never this frame's) */
            case OP_SETGLOBAL: case OP_SETGLOBAL_AUG:
            case OP_CLOSE: /* (the upvalues get copies; the registers stay) */
                return 0;
            default:
                return -1;
            }
        }
        static bool in_list(int r, const int *l, int n)
        {
            for (int k = 0; k < n; k++)
                if (l[k] == r)
                    return true;
            return false;
        }
        /* the facts a jump from here takes: what is known now (the checks passed), less what the instruction
        ** writes (before or after the jump: not known), plus what it states for its jumps (bfact) */
        void jump_state(uint8_t *st) const
        {
            int w[8];
            const int n = calls_out ? -1 : writes(cur_pc, w);
            const int fl = calls_out ? call_floor(cur_pc) : -1;
            if (fl >= 0)
                for (int r = 0; r < 256; r++)
                    st[r] = r >= fl || e.wt[r] ? 0 : kt[r];
            else if (n < 0 || blind)
                memset(st, 0, 256);
            else
                for (int r = 0; r < 256; r++)
                    st[r] = e.wt[r] || in_list(r, w, n) ? 0 : kt[r];
            for (int k = 0; k < nbfact && !blind; k++)
                st[bfact_r[k]] = bfact[k];
        }
        static void meet(uint8_t *a, const uint8_t *b)
        {
            for (int r = 0; r < 256; r++)
                if (a[r] != b[r])
                    a[r] = 0;
        }
        int target_of(int32_t pc)
        {
            int &ix = tix[pc - body];
            if (ix >= 0)
                return ix;
            if (ntg == captg)
            {
                const int ncap = captg ? captg * 2 : 16;
                Target *nt = (Target *)realloc(tg, sizeof(Target) * (size_t)ncap);
                if (!nt)
                {
                    e.oom = true;
                    return -1;
                }
                tg = nt;
                captg = ncap;
            }
            Target &t = tg[ntg];
            t.pc = pc;
            t.any_prev = t.any_cur = t.fall = t.labeled = false;
            t.v_prev = t.v_cur = false;
            t.nvp = t.nvc = 0;
            if (label[pc - body] >= 0)
                late_target = true;
            ix = ntg;
            return ntg++;
        }
        /* a jump to pc with facts st */
        void arrive(int32_t pc, const uint8_t *st)
        {
            const int ix = target_of(pc);
            if (ix < 0)
                return;
            Target &t = tg[ix];
            if (t.any_cur)
                meet(t.cur, st);
            else
                memcpy(t.cur, st, 256), t.any_cur = true;
        }
        /* at the label of pc, before its instruction: the facts there */
        void at_label(int32_t pc)
        {
            const int ix = tix[pc - body];
            if (ix < 0)
            {
                if (dead)
                    memset(kt, 0, 256); /* reached by no jump seen yet: nothing known */
                return;
            }
            Target &t = tg[ix];
            t.labeled = true;
            t.fall = !dead;
            if (!dead)
                memcpy(t.fall_kt, kt, 256);
            bool have = !dead;
            if (t.any_cur)
                have ? meet(kt, t.cur) : (void)memcpy(kt, t.cur, 256), have = true;
            if (t.any_prev)
                have ? meet(kt, t.prev) : (void)memcpy(kt, t.prev, 256), have = true;
            if (!have || blind)
                memset(kt, 0, 256);
            memcpy(t.used, kt, 256);
        }
        /* the copies v_edge found for its way (from slot -> to slot), and their code: the fields, and the object
        ** behind a carried slot */
        struct VMove
        {
            int16_t from, to;
            uint8_t nf;
        };
        VMove vmove[kMaxV];
        int nvmove = 0;
        void emit_vmoves(const VMove *mv, int n)
        {
            enum { rAX = 0, rCX = 1, rDX = 2 };
            for (int k = 0; k < n; k++)
            {
                mov_imm(rCX, (uint64_t)(uintptr_t)varea_at(mv[k].from));
                mov_imm(rDX, (uint64_t)(uintptr_t)varea_at(mv[k].to));
                for (int f = 0; f < mv[k].nf; f++)
                {
                    e.byte(0x0F), rm(0x10, false, 0, rCX, 16 * f); /* movups xmm0, [rcx + 16f] */
                    e.byte(0x0F), rm(0x11, false, 0, rDX, 16 * f); /* movups [rdx + 16f], xmm0 */
                }
                if (carried(mv[k].to))
                {
                    mov_imm(rDX, (uint64_t)(uintptr_t)vorigin_at(mv[k].to));
                    if (carried(mv[k].from))
                    {
                        mov_imm(rCX, (uint64_t)(uintptr_t)vorigin_at(mv[k].from));
                        ld(rAX, rCX, 0);
                        st(rDX, 0, rAX);
                    }
                    else
                        st_imm32(rDX, 0, 0, true);
                }
            }
        }
        /* a way to the back edge brings st: cand keeps what every way brings (same register, slot and class) */
        void cand_meet(const VEnt *st, int n)
        {
            if (!cand_seen)
            {
                memcpy(cand, st, sizeof(VEnt) * (size_t)n), ncand = n, cand_seen = true;
                return;
            }
            for (int i = 0; i < ncand;)
            {
                int j = 0;
                while (j < n && !(st[j].r == cand[i].r && st[j].slot == cand[i].slot && st[j].s.k == cand[i].s.k))
                    j++;
                if (j == n)
                {
                    cand[i] = cand[--ncand];
                    continue;
                }
                for (int f = 0; f < 8; f++)
                    if (cand[i].s.ft[f] != st[j].s.ft[f])
                        cand[i].s.ft[f] = 0;
                i++;
            }
        }
        /* the next pass's carry: this one's met with what the back edge got (the first time: what it got, one
        ** register per slot, a register of this frame, a class with 1..8 fields); true when it changed */
        bool carry_next()
        {
            VEnt nc[kMaxV];
            int nn = 0;
            VEnt first[2 * kMaxV];
            int nfirst = 0;
            for (int k = 0; k < nanyv; k++)
            {
                /* the field types the object there has now (a guess the passes lower: what the body builds from
                ** them may then be known too) */
                VEnt v = anyv[k];
                const Value o = samp[v.r];
                if (is_instance(o) && as_instance(o)->klass == v.s.k && as_instance(o)->num_fields >= v.s.nf)
                    for (int f = 0; f < v.s.nf; f++)
                    {
                        const ValueType t = as_instance(o)->fields[f].type;
                        v.s.ft[f] = t == VAL_INT || t == VAL_FLOAT ? (uint8_t)(t + 1) : 0;
                    }
                first[nfirst++] = v;
            }
            for (int k = 0; k < ninv && nfirst < kMaxV; k++)
            {
                bool have = false;
                for (int q = 0; q < nanyv && !have; q++)
                    have = anyv[q].r == inv[k].r;
                if (!have)
                    first[nfirst++] = inv[k];
            }
            const VEnt *from = ncarry ? carry : first;
            const int nf = ncarry ? ncarry : nfirst;
            for (int i = 0; i < nf; i++)
            {
                VEnt v = from[i];
                if (!v.s.k || v.s.nf < 1 || v.s.nf > 8 || v.r >= fn->num_regs || v.slot < 0 || v.slot + v.s.nf > kVSlots)
                    continue;
                bool shared = false;
                for (int j = 0; j < nf; j++)
                    shared |= j != i && from[j].slot == v.slot;
                if (shared)
                    continue;
                if (ncarry)
                {
                    int j = 0;
                    while (j < (cand_seen ? ncand : 0) && !(cand[j].r == v.r && cand[j].slot == v.slot && cand[j].s.k == v.s.k))
                        j++;
                    if (j == (cand_seen ? ncand : 0))
                        continue;
                    for (int f = 0; f < 8; f++)
                        if (v.s.ft[f] != cand[j].s.ft[f])
                            v.s.ft[f] = 0;
                }
                nc[nn++] = v;
            }
            bool changed = nn != ncarry;
            for (int i = 0; i < nn && !changed; i++)
                changed = memcmp(&nc[i], &carry[i], sizeof(VEnt)) != 0;
            memcpy(carry, nc, sizeof(VEnt) * (size_t)nn);
            ncarry = nn;
            return changed;
        }
        /* the loop's entry: the carried registers' objects checked (an instance of the class, the field types,
        ** no two the same object) and copied into their slots, those registers virtual from here on */
        void carry_in()
        {
            enum { rAX = 0, rCX = 1, rDX = 2, rDI = 7 };
            const int32_t out = end | kGuardExit | kEntryExit;
            for (int k = 0; k < ncarry; k++)
            {
                const VEnt &v = carry[k];
                cmp_byte_imm(rDI, slot(v.r), VAL_OBJ);
                add_fix(e.jcc(0x85), out, true);
                ld(rAX, rDI, val(v.r));
                cmp_byte_imm(rAX, 0, OBJ_INSTANCE);
                add_fix(e.jcc(0x85), out, true);
                mov_imm(rCX, (uint64_t)(uintptr_t)v.s.k);
                rm(0x3B, true, rCX, rAX, (int32_t)offsetof(ObjInstance, klass)); /* cmp rcx, [rax + klass] */
                add_fix(e.jcc(0x85), out, true);
                cmp_dword_imm(rAX, (int32_t)offsetof(ObjInstance, num_fields), v.s.nf);
                add_fix(e.jcc(0x8C), out, true); /* fewer fields: out */
                for (int j = 0; j < k; j++)
                {
                    rm(0x3B, true, rAX, rDI, val(carry[j].r)); /* the same object as another: out */
                    add_fix(e.jcc(0x84), out, true);
                }
                ld(rCX, rAX, (int32_t)offsetof(ObjInstance, fields));
                for (int f = 0; f < v.s.nf; f++)
                    if (v.s.ft[f])
                    {
                        cmp_byte_imm(rCX, 16 * f, (uint8_t)(v.s.ft[f] - 1));
                        add_fix(e.jcc(0x85), out, true);
                    }
                mov_imm(rDX, (uint64_t)(uintptr_t)varea_at(v.slot));
                for (int f = 0; f < v.s.nf; f++)
                {
                    e.byte(0x0F), rm(0x10, false, 0, rCX, 16 * f); /* movups xmm0, [rcx + 16f] */
                    e.byte(0x0F), rm(0x11, false, 0, rDX, 16 * f); /* movups [rdx + 16f], xmm0 */
                }
                mov_imm(rDX, (uint64_t)(uintptr_t)vorigin_at(v.slot));
                st(rDX, 0, rAX);
            }
            for (int k = 0; k < ncarry; k++)
            {
                const int r = carry[k].r;
                vr[r] = true, vslot[r] = carry[k].slot, shp[r] = carry[k].s;
                vmark(r);
                kt[r] = 0;
            }
            const int32_t at[2] = {end, body};
            for (int q = 0; q < 2; q++)
            {
                const int ix = target_of(at[q]);
                if (ix < 0)
                    continue;
                memcpy(tg[ix].vc, carry, sizeof(VEnt) * (size_t)ncarry);
                tg[ix].nvc = ncarry, tg[ix].v_cur = true;
            }
        }
        /* SETFIELD into a real object while carried virtuals live: if it is one of their objects, out first (the
        ** interpreter stores into it after they are made real, that object) */
        void v_store_check(int a, int32_t pc)
        {
            enum { rAX = 0, rCX = 1, rDI = 7 };
            if (vr[a])
                return; /* (made real first: v_check) */
            int slots[kMaxV], ns = 0;
            for (const Translator *t = this, *c = nullptr; t; c = t, t = t->inl_parent)
                for (int r = 0; r < t->vhi && ns < kMaxV; r++)
                    if (t->vr[r] && carried(t->vslot[r]) && !(c && t->v_clobber >= 0 && r >= t->v_clobber))
                    {
                        bool dup = false;
                        for (int q = 0; q < ns; q++)
                            dup |= slots[q] == t->vslot[r];
                        if (!dup)
                            slots[ns++] = t->vslot[r];
                    }
            if (!ns)
                return;
            ld(rAX, rDI, val(a));
            for (int q = 0; q < ns; q++)
            {
                mov_imm(rCX, (uint64_t)(uintptr_t)vorigin_at(slots[q]));
                rm(0x3B, true, rAX, rCX, 0); /* cmp rax, [rcx] */
                add_fix(e.jcc(0x84), pc | kGuardExit, true);
            }
        }
        /* building into slot vs (nf fields) while another live register of the chain is virtual there (the
        ** carried one it replaces, still read after): not virtual then */
        bool vslot_busy(int vs, int nf, int a, int32_t after) const
        {
            if (!vcarry)
                return false;
            const Translator *c = nullptr;
            for (const Translator *t = this; t; c = t, t = t->inl_parent)
                for (int r = 0; r < t->vhi; r++)
                {
                    if (!t->vr[r] || t->vslot[r] >= vs + nf || vs >= t->vslot[r] + t->shp[r].nf)
                        continue;
                    if (!c)
                    {
                        if (r != a && live_at(after, r))
                            return true;
                    }
                    else if (!(t->v_clobber >= 0 && r >= t->v_clobber) && r != c->inl_a && t->live_at(c->inl_resume, r))
                        return true;
                }
            return false;
        }
        /* A way into the label of `to` with the virtuals alive now: the ones it brings beyond what the label assumes
        ** go to ex (made real on this way); the label's assumption lowered to what this way brings */
        int v_edge(int32_t to, VEnt *ex)
        {
            VEnt st[kMaxV];
            int n = v_state(st);
            /* one nothing reads from `to` on is dropped on this way (never made real) */
            for (int j = 0; j < n;)
                if (!live_at(to, st[j].r))
                    st[j] = st[--n];
                else
                    j++;
            nvmove = 0;
            /* (any register virtual on some way and read at the back edge: what the first carry tries) */
            for (int j = 0; j < n && cand_rec; j++)
            {
                bool have = false;
                for (int q = 0; q < nanyv && !have; q++)
                    have = anyv[q].r == st[j].r;
                if (!have && nanyv < kMaxV && st[j].r < fn->num_regs && live_at(end, st[j].r))
                    anyv[nanyv++] = st[j];
            }
            const int ix = target_of(to);
            if (ix < 0)
            {
                if (cand_rec && to == end)
                    cand_meet(st, n);
                return 0;
            }
            Target &t = tg[ix];
            if (!t.v_cur)
            {
                if (t.v_prev)
                    memcpy(t.vc, t.vp, sizeof(VEnt) * (size_t)t.nvp), t.nvc = t.nvp;
                else
                    memcpy(t.vc, st, sizeof(VEnt) * (size_t)n), t.nvc = n;
                t.v_cur = true;
            }
            /* the label has the register in another slot (built on another way): its fields copied there on this
            ** way, when no other register of this way is in either slot (outermost code only) */
            for (int i = 0; i < t.nvc && !inl; i++)
            {
                int j = 0;
                while (j < n && !(st[j].r == t.vc[i].r && st[j].s.k == t.vc[i].s.k && st[j].s.nf == t.vc[i].s.nf))
                    j++;
                if (j == n || st[j].slot == t.vc[i].slot || nvmove == kMaxV)
                    continue;
                const int from = st[j].slot, to_s = t.vc[i].slot;
                bool clash = carried(from) && !carried(to_s);
                for (int q = 0; q < n && !clash; q++)
                    clash = st[q].slot == to_s || (q != j && st[q].slot == from);
                for (int q = 0; q < nvmove && !clash; q++)
                    clash = vmove[q].to == to_s;
                if (clash)
                    continue;
                vmove[nvmove++] = VMove{(int16_t)from, (int16_t)to_s, st[j].s.nf};
                st[j].slot = (int16_t)to_s;
            }
            if (cand_rec && to == end)
                cand_meet(st, n);
            for (int i = 0; i < t.nvc;)
            {
                int j = 0;
                while (j < n && !(st[j].r == t.vc[i].r && st[j].slot == t.vc[i].slot && st[j].s.k == t.vc[i].s.k))
                    j++;
                if (j == n)
                {
                    t.vc[i] = t.vc[--t.nvc]; /* not brought: not assumed */
                    v_unsettled = true;
                    continue;
                }
                for (int f = 0; f < 8; f++)
                    if (t.vc[i].s.ft[f] != st[j].s.ft[f] && t.vc[i].s.ft[f])
                        t.vc[i].s.ft[f] = 0, v_unsettled = true;
                i++;
            }
            int nex = 0;
            for (int j = 0; j < n; j++)
            {
                bool kept = false;
                for (int i = 0; i < t.nvc && !kept; i++)
                    kept = t.vc[i].r == st[j].r;
                if (kept)
                    continue;
                /* one object both kept and made real would split in two: not assumed either */
                for (int i = 0; i < t.nvc;)
                    if (t.vc[i].slot == st[j].slot)
                        t.vc[i] = t.vc[--t.nvc], v_unsettled = true;
                    else
                        i++;
                ex[nex++] = st[j];
            }
            return nex;
        }
        /* at the label of pc (a jump target): the virtuals it assumes are the state */
        void v_at_label(int32_t pc)
        {
            const int ix = tix[pc - body];
            if (ix < 0)
            {
                if (dead)
                    memset(vr, 0, sizeof vr);
                return;
            }
            Target &t = tg[ix];
            if (!t.v_cur)
            {
                if (t.v_prev)
                    memcpy(t.vc, t.vp, sizeof(VEnt) * (size_t)t.nvp), t.nvc = t.nvp;
                else
                    t.nvc = 0; /* reached by nothing yet (backward jumps only): none */
                t.v_cur = true;
            }
            memset(vr, 0, sizeof vr);
            for (int i = 0; i < t.nvc; i++)
            {
                const int r = t.vc[i].r;
                vr[r] = true, vslot[r] = t.vc[i].slot, shp[r] = t.vc[i].s;
                vmark(r);
                kt[r] = 0;
            }
        }
        /* a label nothing virtual may reach (a cold run's) */
        void v_force_empty(int32_t pc)
        {
            const int ix = tix[pc - body];
            if (ix < 0)
                return;
            Target &t = tg[ix];
            if ((t.v_cur && t.nvc) || (!t.v_cur && t.v_prev && t.nvp))
                v_unsettled = true;
            t.v_cur = true;
            t.nvc = 0;
        }
        /* the jump of branch() to `to` inside the code when it brings virtuals the label does not assume: they are
        ** made real on a side way (this way's state unchanged), then on to the label; the outermost code leaves at
        ** `to` from there if a collection is due. True when emitted. */
        bool v_branch(uint8_t cc, int32_t to)
        {
            VEnt ex[kMaxV];
            const int n = v_edge(to, ex);
            VMove mv[kMaxV];
            const int nmv = nvmove;
            memcpy(mv, vmove, sizeof(VMove) * (size_t)nmv);
            if (!n && !nmv)
                return false;
            if (!n)
            {
                const size_t over = cc ? e.jcc((uint8_t)(cc ^ 1)) : 0;
                emit_vmoves(mv, nmv);
                add_fix_snap(e.jmp(), to, false, nullptr);
                if (over)
                    patch_here(over);
                return true;
            }
            /* every register of those slots */
            VEnt all[kMaxV];
            int m = 0;
            for (int r = 0; r < vhi && m < kMaxV; r++)
                if (vr[r])
                    for (int k = 0; k < n; k++)
                        if (ex[k].slot == vslot[r])
                        {
                            all[m++] = VEnt{(int16_t)r, vslot[r], shp[r]};
                            if (arg_slot(vslot[r]))
                                v_arg_escaped = true;
                            break;
                        }
            VSnap *sn = make_snap(all, m, false);
            const Target &t = tg[tix[to - body]];
            VSnap *rest = t.nvc ? make_snap(t.vc, t.nvc, true) : nullptr;
            if (!sn || (t.nvc && !rest))
            {
                e.oom = true, why = "virtual lists full";
                return false;
            }
            const size_t over = cc ? e.jcc((uint8_t)(cc ^ 1)) : 0;
            emit_materialize(sn);
            reload_all_cache();
            emit_vmoves(mv, nmv);
            if (inl)
                inl_allocates = true;
            else
            {
                enum { rAX = 0, rCX = 1 };
                GC &gc = vm->get_gc();
                mov_imm(rAX, (uint64_t)(uintptr_t)&gc.bytes_allocated);
                ld(rAX, rAX, 0);
                mov_imm(rCX, (uint64_t)(uintptr_t)&gc.next_gc);
                rm(0x3B, true, rAX, rCX, 0);
                add_fix_snap(e.jcc(0x87), to, true, rest); /* ja: out at the label's pc, its virtuals made real */
            }
            add_fix_snap(e.jmp(), to, false, nullptr);
            if (over)
                patch_here(over);
            return true;
        }

        /* R[a] = field f of the virtual R[b], from the area; its type known when the object's is */
        void vget(int a, int b, int f)
        {
            mov_imm(0, (uint64_t)(uintptr_t)varea_at(vslot[b] + f));
            e.copy16_from_rax(slot(a));
            if (shp[b].ft[f])
                e.wt[a] = shp[b].ft[f];
        }
        /* the sample of field f of R[b]: the profiled instance's, or a number of the type its shape knows */
        Value fsamp(int b, int f) const
        {
            if (f < 0)
                return val_nil_bare();
            if (!vr[b] && is_instance(samp[b]) && f < as_instance(samp[b])->num_fields)
                return as_instance(samp[b])->fields[f];
            if (shp[b].k && f < shp[b].nf)
                return shp[b].ft[f] == VAL_FLOAT + 1 ? val_float(0) : shp[b].ft[f] == VAL_INT + 1 ? val_int(0)
                                                                                                 : val_nil_bare();
            return val_nil_bare();
        }
        /* the class of R[r]: its shape's, else the profiled instance's */
        ObjClass *kls(int r) const
        {
            if (v_on && (vr[r] || shp[r].k))
                return shp[r].k;
            return is_instance(samp[r]) ? as_instance(samp[r])->klass : nullptr;
        }
        /* field `name` of the virtual R[r]'s class, -1 if it has none */
        int vfield(int r, const Value *kn) const
        {
            if (!kn || !is_string(*kn) || !shp[r].k)
                return -1;
            const ObjClass *k = shp[r].k;
            for (int32_t f = 0; f < k->num_fields && f < shp[r].nf; f++)
                if (k->field_names[f] == as_string(*kn))
                    return f;
            return -1;
        }
        /* Before the instruction at pc: the virtuals it reads but cannot use as they are made real, and all of them
        ** before one that may run code (a call: frames above this one, anything at all) in the outermost code */
        void v_check(int32_t pc)
        {
            const uint32_t i = fn->code[pc];
            const OpCode op = (OpCode)ZEN_OP(i);
            if (v_on && vcarry && (op == OP_SETFIELD || op == OP_SETFIELD_IDX || op == OP_SETFIELD_IDXC))
                v_store_check(ZEN_A(i), pc);
            if (!v_on || !vlive())
                return;
            const int a = ZEN_A(i), b = ZEN_B(i), c = ZEN_C(i);
            VEnt rd[4];
            int nrd = 0;
            bool all = false;
            auto read = [&](int r) {
                if (r >= 0 && r < 256 && vr[r] && nrd < 4)
                    rd[nrd++] = VEnt{(int16_t)r, vslot[r], shp[r]};
            };
            switch (op)
            {
            /* nothing read, or a virtual used as it is (the instruction sees to it) */
            case OP_MOVE: case OP_LOADI: case OP_LOADK: case OP_LOADNIL: case OP_LOADBOOL: case OP_GETGLOBAL:
            case OP_JMP: case OP_FORLOOP: case OP_RETURNNIL: case OP_HALT: case OP_GETUPVAL: case OP_GETGLOBAL_AUG:
            case OP_ADD: case OP_ADD_AUG: case OP_SUB: case OP_SUB_AUG: case OP_MUL: case OP_DIV:
            case OP_ADDK: case OP_SUBK: case OP_MULK: case OP_DIVK: case OP_RSUBK:
            case OP_INVOKE: case OP_INVOKE_VT: case OP_INVOKE_R: case OP_INVOKE_VT_R:
                return;
            case OP_GETFIELD_IDX:
                if (vr[b] && c >= shp[b].nf)
                    read(b);
                break;
            case OP_GETFIELD_IDXC:
            {
                const Value *kn = constant(ZEN_C(fn->code[pc + 1]));
                if (vr[b] && vfield(b, kn) != c)
                    read(b);
                break;
            }
            case OP_GETFIELD:
                if (vr[b] && vfield(b, constant(c)) < 0)
                    read(b);
                break;
            case OP_GETFIELD_MUL: case OP_GETFIELD_SUB:
            {
                if (vr[b] && c >= shp[b].nf)
                    read(b);
                const uint32_t w2 = fn->code[pc + 1];
                if (ZEN_B(w2) != a)
                    read(ZEN_B(w2));
                if (ZEN_C(w2) != a)
                    read(ZEN_C(w2));
                break;
            }
            case OP_RETURN:
                if (!(inl && vret_on))
                    read(a);
                break;
            case OP_NEG: /* a number's (checked, leaves otherwise); an instance's runs its __neg__ */
                read(b);
                if (isinst(b) && !inl)
                    all = true;
                break;
            /* inline, a call is an exit (its stub makes them real); in the outermost code it runs: all made real */
            case OP_CALLGLOBAL: case OP_CALLMOD: case OP_CALL:
                if (op == OP_CALLGLOBAL && minmax_kind(pc) >= 0)
                    break; /* min/max of two floats: nothing runs, the arguments are numbers */
                if (!inl && construct_only(pc))
                {
                    for (int r = a + 1; r <= a + b; r++)
                        read(r); /* (stored into a real instance) */
                    break;
                }
                if (!inl)
                    all = true;
                break;
            /* read their operands (only the registers among them), never run code */
            case OP_ADDI: case OP_SUBI: case OP_MULI: case OP_MODI: case OP_IDIVI: case OP_MODK: case OP_NOT:
            case OP_LTKJMPIFNOT: case OP_LEKJMPIFNOT: case OP_GTKJMPIFNOT: case OP_GEKJMPIFNOT:
            case OP_LTIJMPIFNOT: case OP_LEIJMPIFNOT: case OP_GTIJMPIFNOT: case OP_GEIJMPIFNOT:
            case OP_EQIJMPIFNOT: case OP_NEIJMPIFNOT:
                read(b);
                break;
            case OP_JMPIF: case OP_JMPIFNOT: case OP_JMPIFNIL: case OP_JMPIFNOTNIL:
                read(a);
                break;
            case OP_EQ: case OP_LT: case OP_LE: case OP_IS:
            case OP_LTJMPIFNOT: case OP_LEJMPIFNOT: case OP_EQJMPIFNOT: case OP_NEJMPIFNOT:
            case OP_GETINDEX: case OP_MOD: case OP_IDIV: case OP_SHL: case OP_SHR: case OP_BAND: case OP_BAND_AUG:
            case OP_BOR: case OP_BOR_AUG: case OP_BXOR: case OP_BXOR_AUG:
                read(b), read(c);
                break;
            case OP_SETFIELD: case OP_SETFIELD_IDX: case OP_SETFIELD_IDXC: /* (B a name or an index) */
                read(a), read(c);
                break;
            case OP_SETUPVAL: case OP_SETGLOBAL: case OP_SETGLOBAL_AUG: /* (the object escapes: made real) */
                read(a);
                break;
            case OP_SETINDEX: case OP_FOR_NEXT:
                read(a), read(b), read(c);
                if (op == OP_FOR_NEXT)
                    read(b + 1);
                break;
            default:
                read(a), read(b), read(c);
                if (!inl)
                    all = true;
                break;
            }
            if (all)
                materialize_all(pc);
            else if (nrd)
                materialize(rd, nrd, pc);
        }
        /* After the instruction at pc (learn done): the registers it wrote are no longer virtual, and its result is
        ** virtual (v_res) or of a known shape */
        void v_after(int32_t pc)
        {
            v_apply(pc);
            v_res = v_clobber = -1;
            v_res_virtual = false;
        }
        void v_apply() { v_apply(cur_pc); }
        void v_apply(int32_t pc)
        {
            int w[8];
            const int n = pure_a ? (w[0] = ZEN_A(fn->code[pc]), 1) : writes(pc, w);
            if (n < 0)
            {
                if (v_clobber >= 0)
                    for (int r = v_clobber; r < vhi; r++)
                        vr[r] = false, shp[r] = Shape{};
                else if (v_res < 0)
                {
                    memset(vr, 0, sizeof vr); /* (a call that ran code: every register may hold another thing) */
                    for (int r = 0; r < vhi; r++)
                        shp[r] = Shape{};
                }
            }
            else
                for (int k = 0; k < n; k++)
                    vr[w[k]] = false, shp[w[k]] = Shape{};
            if (v_res >= 0)
            {
                vr[v_res] = v_res_virtual;
                vmark(v_res);
                if (v_res_virtual)
                    vslot[v_res] = v_res_slot;
                shp[v_res] = v_res_shape;
            }
        }

        /* after the instruction at pc */
        void after_instruction(int32_t pc)
        {
            int w[8];
            const int n = pure_a ? (w[0] = ZEN_A(fn->code[pc]), 1) : calls_out ? -1 : writes(pc, w);
            const int fl = !pure_a && calls_out ? call_floor(pc) : -1;
            if (fl >= 0)
                for (int r = 0; r < 256; r++)
                    kt[r] = r >= fl || e.wt[r] ? 0 : kt[r];
            else if (n < 0 || blind)
                memset(kt, 0, 256);
            else
            {
                /* (the instruction's own registers are below num_regs; a frame it made above them is in whi) */
                const int hi = std::max((int)fn->num_regs, e.whi);
                for (int r = 0; r < hi && r < 256; r++)
                    if (e.wt[r] || in_list(r, w, n))
                        kt[r] = in_list(r, w, n) && e.wt[r] != Emitter::kWroteMixed ? e.wt[r] : 0;
            }
            memset(e.wt, 0, (size_t)std::min(256, std::max((int)fn->num_regs, e.whi)));
            e.whi = 0;
            reload_dirty();
            memset(e.dirty, 0, sizeof e.dirty);
            calls_out = false;
            nbfact = 0;
            const OpCode op = (OpCode)ZEN_OP(fn->code[pc]);
            dead = op == OP_JMP || op == OP_RAISE || op == OP_RETURN || op == OP_RETURNNIL || op == OP_HALT ||
                   op == OP_FORLOOP || op == OP_FOR_NEXT || (op == OP_LOADBOOL && ZEN_C(fn->code[pc]));
        }
        void state_fact(int r, int type)
        {
            if (nbfact < 8)
                bfact_r[nbfact] = r, bfact[nbfact++] = (uint8_t)(type + 1);
        }

        /* the type the code is specialized on: the known one, else the profile's */
        bool isf(int r) const { return known(r) >= 0 ? known(r) == VAL_FLOAT : samp[r].type == VAL_FLOAT; }

        /* R[r] must be a float, or leave at `pc` */
        void guard_float(int r, int32_t pc)
        {
            if (kflt(r))
                return;
            e.cmp_byte(slot(r), VAL_FLOAT);
            add_fix(e.jcc(0x85), pc | kGuardExit, true);
            fact(r, VAL_FLOAT);
        }
        /* xmm_x = R[r] as a double: a float as it is, an int converted (to_number); the type is the profiled one */
        void fload(int x, int r, int32_t pc)
        {
            if (isf(r))
            {
                guard_float(r, pc);
                e.movsd_load(x, val(r));
            }
            else
            {
                guard_int(r, pc);
                e.cvtsi2sd_load(x, val(r));
            }
        }
        /* xmm_x = a constant (int or float) as a double */
        void fload_k(int x, const Value *kv)
        {
            e.mov_imm64(RAX, (int64_t)(uintptr_t)kv);
            if (kv->type == VAL_FLOAT)
                e.movsd_load_rax8(x);
            else
                e.cvtsi2sd_load_rax8(x);
        }
        void fload_imm(int x, int64_t v)
        {
            e.mov_imm64(RAX, v);
            e.cvtsi2sd_rax(x);
        }
        void store_float(int a, int x)
        {
            if (kflt(a))
                e.wt[a] = e.wt[a] ? Emitter::kWroteMixed : (uint8_t)(VAL_FLOAT + 1);
            else
                e.store_imm32(slot(a), VAL_FLOAT);
            e.movsd_store(val(a), x);
            sync_xmm(a, x);
        }
        /* if !(p < q) (or !(p <= q)) jump to `to`: ucomisd q, p sets CF when q < p and on NaN, ZF when equal or NaN */
        void fjump_unless_less(int p, int q, bool or_equal, int32_t to)
        {
            e.ucomisd(q, p);
            branch(or_equal ? 0x82 : 0x86, to); /* jb / jbe */
        }
        static bool exact_double(int64_t v) { return v >= -(1LL << 53) && v <= (1LL << 53); }

        const Value *constant(int c) const
        {
            return c < fn->const_count ? &fn->constants[c] : nullptr;
        }

        bool constant_int(int c, int64_t *out)
        {
            if (c >= fn->const_count || fn->constants[c].type != VAL_INT)
                return false;
            *out = fn->constants[c].as.integer;
            return true;
        }

        /* R[A] = R[B] op R[C] for two ints, wrapping as the interpreter's uint64 arithmetic */
        /* An operand of a numeric op: a register, an immediate int, or a constant of the pool (int or float) */
        struct Opnd
        {
            enum Kind { REG, IMM, KONST } kind;
            int r;
            int64_t imm;
            const Value *k;
        };
        static Opnd oreg(int r) { return Opnd{Opnd::REG, r, 0, nullptr}; }
        static Opnd oimm(int64_t v) { return Opnd{Opnd::IMM, 0, v, nullptr}; }
        static Opnd okonst(const Value *k) { return Opnd{Opnd::KONST, 0, 0, k}; }
        bool can_int(const Opnd &o) const { return o.kind != Opnd::KONST || o.k->type == VAL_INT; }
        bool prof_float(const Opnd &o) const
        {
            return o.kind == Opnd::REG ? isf(o.r) : o.kind == Opnd::KONST && o.k->type == VAL_FLOAT;
        }
        /* the register (if any) is an int, or jump to the rel32 returned (0: nothing to check) */
        size_t check_int(const Opnd &o)
        {
            if (o.kind != Opnd::REG || kint(o.r))
                return 0;
            e.cmp_byte(slot(o.r), VAL_INT);
            return e.jcc(0x85);
        }
        void int_load(Reg to, const Opnd &o)
        {
            if (o.kind == Opnd::REG)
                ld_int(to, o.r);
            else
                e.mov_imm64(to, o.kind == Opnd::IMM ? o.imm : o.k->as.integer);
        }
        /* xmm_x = o as a double; a register neither int nor float leaves at pc */
        void float_load_any(int x, const Opnd &o, int32_t pc)
        {
            if (o.kind == Opnd::IMM)
            {
                fload_imm(x, o.imm);
                return;
            }
            if (o.kind == Opnd::KONST)
            {
                fload_k(x, o.k);
                return;
            }
            if (kflt(o.r))
            {
                ld_f(x, o.r);
                return;
            }
            if (kint(o.r))
            {
                cvt_f(x, o.r);
                return;
            }
            e.cmp_byte(slot(o.r), VAL_FLOAT);
            const size_t is_float = e.jcc(0x84);
            guard_int(o.r, pc, false);
            e.cvtsi2sd_load(x, val(o.r));
            const size_t over = e.jmp();
            patch_here(is_float);
            e.movsd_load(x, val(o.r));
            patch_here(over);
        }
        /* rax = the location of upvalue b of the closure running this code: the top frame's (every call from
        ** compiled code pushes its frame; an inline body has no upvalues). Clobbers rcx, r8 */
        void upval_location(int b)
        {
            enum { rAX = 0, rCX = 1, r8 = 8 };
            mov_imm(r8, (uint64_t)(uintptr_t)vm->current_fiber_address());
            ld(r8, r8, 0);
            rm(0x8B, false, rAX, r8, (int32_t)offsetof(ObjFiber, frame_count)); /* mov eax, frame_count */
            e.byte(0x6B), e.byte(0xC0), e.byte((uint8_t)sizeof(CallFrame));    /* imul eax, eax, sizeof */
            ld(rCX, r8, (int32_t)offsetof(ObjFiber, frames));
            e.byte(0x48), e.byte(0x01), e.byte(0xC1);                          /* add rcx, rax */
            ld(rCX, rCX, (int32_t)offsetof(CallFrame, upvalues) - (int32_t)sizeof(CallFrame));
            ld(rCX, rCX, 8 * b);
            ld(rAX, rCX, (int32_t)offsetof(ObjUpvalue, location));
        }
        /* A whole function with OP_CLOSURE returning: the upvalues still open on its registers are closed, as the
        ** interpreter's RETURN closes them (the frame is popped by the caller: jit_call_closure or script_call).
        ** Only when the newest open upvalue points into R[] (a C call then). Clobbers rax, rcx, r8, rsi, rdx */
        void close_frame_upvalues(int32_t pc)
        {
            enum { rAX = 0, r8 = 8 };
            mov_imm(r8, (uint64_t)(uintptr_t)vm->current_fiber_address());
            ld(r8, r8, 0);
            ld(rAX, r8, (int32_t)offsetof(ObjFiber, open_upvalues));
            e.byte(0x48), e.byte(0x85), e.byte(0xC0);                          /* test rax, rax */
            const size_t none = e.jcc(0x84);
            ld(rAX, rAX, (int32_t)offsetof(ObjUpvalue, location));
            e.byte(0x48), e.byte(0x39), e.byte(0xF8);                          /* cmp rax, rdi */
            const size_t below = e.jcc(0x82);                                  /* jb: not this frame's */
            e.byte(0x57);                                                      /* push rdi (16-aligned call) */
            e.byte(0x48), e.byte(0x89), e.byte(0xFE);                          /* mov rsi, rdi */
            e.byte(0x48), e.byte(0xBF), e.u64((uint64_t)(uintptr_t)vm);        /* mov rdi, vm */
            e.byte(0x48), e.byte(0xBA), e.u64((uint64_t)(uintptr_t)&fn->code[pc]); /* mov rdx, at (a return) */
            e.mov_imm64(RAX, (int64_t)(uintptr_t)&op_thunk);
            e.byte(0xFF), e.byte(0xD0);                                        /* call rax */
            e.byte(0x5F);                                                      /* pop rdi */
            patch_here(none);
            patch_here(below);
        }
        /* a string in R[r] gets OBJ_FLAG_SHARED, as the interpreter marks a string stored in a field (clobbers rax) */
        void share_if_string(int r)
        {
            if (known(r) >= 0 && known(r) != VAL_OBJ)
                return;
            e.cmp_byte(slot(r), VAL_OBJ);
            const size_t not_obj = e.jcc(0x85);
            e.load(RAX, val(r));
            e.byte(0x80), e.byte(0x38), e.byte(OBJ_STRING);                                 /* cmp byte [rax], OBJ_STRING */
            const size_t not_str = e.jcc(0x85);
            e.byte(0x80), e.byte(0x48), e.byte((uint8_t)offsetof(Obj, flags)), e.byte(OBJ_FLAG_SHARED); /* or byte [rax+flags] */
            patch_here(not_obj);
            patch_here(not_str);
        }
        /* xmm_x = R[r] as a double, for a comparison: a float, or an int a double holds exactly (|i| <= 2^53: then
        ** the interpreter's exact int/float comparison is the double one); anything else leaves at pc */
        void float_load_exact(int x, int r, int32_t pc)
        {
            if (kflt(r))
            {
                ld_f(x, r);
                return;
            }
            const bool ki = kint(r);
            size_t is_float = 0;
            if (!ki)
            {
                e.cmp_byte(slot(r), VAL_FLOAT);
                is_float = e.jcc(0x84);
                guard_int(r, pc, false);
            }
            ld_int(RAX, r);
            e.mov_imm64(RCX, (int64_t)1 << 53);
            e.byte(0x48), e.byte(0x01), e.byte(0xC1);              /* add rcx, rax */
            e.byte(0x48), e.byte(0xC1), e.byte(0xE9), e.byte(54);  /* shr rcx, 54: 0 for -2^53 <= rax < 2^53 */
            add_fix(e.jcc(0x85), pc | kGuardExit, true);
            e.cvtsi2sd_rax(x);
            if (ki)
                return;
            const size_t over = e.jmp();
            patch_here(is_float);
            e.movsd_load(x, val(r));
            patch_here(over);
        }
        /* R[A] = x op y for numbers, as the interpreter: two ints in int64 (wrapping), else both as doubles. The
        ** path the profile saw comes first; the other one follows instead of an exit; only a value that is not a
        ** number leaves (at pc). iop: 0x01 add, 0x29 sub, 0 imul; sop: 0x58 / 0x5C / 0x59. */
        void num_arith(uint8_t iop, uint8_t sop, int a, const Opnd &x, const Opnd &y, int32_t pc)
        {
            const bool ints = can_int(x) && can_int(y);
            auto knum = [&](const Opnd &o) { return o.kind != Opnd::REG || kint(o.r) || kflt(o.r); };
            auto kfl = [&](const Opnd &o) { return o.kind == Opnd::REG ? kflt(o.r) : !can_int(o); };
            if (knum(x) && knum(y))
            {
                /* both types known: the one path, no check */
                if (!kfl(x) && !kfl(y))
                {
                    int_load(RAX, x);
                    int_load(RCX, y);
                    if (iop)
                        e.op_rax_rcx(iop);
                    else
                        e.imul_rax_rcx();
                    store_int(a);
                }
                else
                {
                    float_load_any(0, x, pc);
                    float_load_any(1, y, pc);
                    e.sse(sop, 0, 1);
                    store_float(a, 0);
                }
                return;
            }
            size_t to_done[3];
            int ndone = 0;
            size_t gen[2] = {0, 0};
            auto int_path = [&](size_t *fail) {
                fail[0] = check_int(x);
                fail[1] = check_int(y);
                int_load(RAX, x);
                int_load(RCX, y);
                if (iop)
                    e.op_rax_rcx(iop);
                else
                    e.imul_rax_rcx();
                store_int(a);
            };
            if (ints && !prof_float(x) && !prof_float(y))
            {
                int_path(gen);
                to_done[ndone++] = e.jmp();
                for (size_t g : gen)
                    if (g)
                        patch_here(g);
            }
            else if (ints)
            {
                /* the profile saw a float: both floats first (no conversion), then the full path */
                size_t notf[2] = {0, 0};
                if (x.kind == Opnd::REG)
                    e.cmp_byte(slot(x.r), VAL_FLOAT), notf[0] = e.jcc(0x85);
                if (y.kind == Opnd::REG)
                    e.cmp_byte(slot(y.r), VAL_FLOAT), notf[1] = e.jcc(0x85);
                if (x.kind == Opnd::REG && y.kind == Opnd::REG)
                {
                    e.movsd_load(0, val(x.r));
                    e.movsd_load(1, val(y.r));
                    e.sse(sop, 0, 1);
                    store_float(a, 0);
                    to_done[ndone++] = e.jmp();
                }
                for (size_t g : notf)
                    if (g)
                        patch_here(g);
                size_t fail[2] = {0, 0};
                int_path(fail);
                to_done[ndone++] = e.jmp();
                for (size_t g : fail)
                    if (g)
                        patch_here(g);
            }
            float_load_any(0, x, pc);
            float_load_any(1, y, pc);
            e.sse(sop, 0, 1);
            store_float(a, 0);
            for (int k = 0; k < ndone; k++)
                patch_here(to_done[k]);
        }

        void binop(OpCode op, int a, int b, int c, int32_t pc)
        {
            if (operator_call(op, a, b, c, nullptr, pc, pc + 1))
                return;
            const bool arith = op == OP_ADD || op == OP_ADD_AUG || op == OP_SUB || op == OP_SUB_AUG || op == OP_MUL;
            if (arith)
            {
                const bool sub = op == OP_SUB || op == OP_SUB_AUG;
                num_arith(op == OP_MUL ? 0 : sub ? 0x29 : 0x01, op == OP_MUL ? 0x59 : sub ? 0x5C : 0x58, a, oreg(b),
                          oreg(c), pc);
                return;
            }
            guard_int(b, pc);
            guard_int(c, pc);
            ld_int(RAX, b);
            if (mr(c) >= 0)
            {
                ld_int(RCX, c);
                switch (op)
                {
                case OP_ADD: case OP_ADD_AUG: e.op_rax_rcx(0x01); break;
                case OP_SUB: case OP_SUB_AUG: e.op_rax_rcx(0x29); break;
                case OP_MUL: e.imul_rax_rcx(); break;
                case OP_BAND: case OP_BAND_AUG: e.op_rax_rcx(0x21); break;
                case OP_BOR: case OP_BOR_AUG: e.op_rax_rcx(0x09); break;
                default: e.op_rax_rcx(0x31); break;
                }
                store_int(a);
                return;
            }
            switch (op)
            {
            case OP_ADD: case OP_ADD_AUG: e.op_r_m(0x03, RAX, val(c)); break;
            case OP_SUB: case OP_SUB_AUG: e.op_r_m(0x2B, RAX, val(c)); break;
            case OP_MUL: e.imul_r_m(RAX, val(c)); break;
            case OP_BAND: case OP_BAND_AUG: e.op_r_m(0x23, RAX, val(c)); break;
            case OP_BOR: case OP_BOR_AUG: e.op_r_m(0x0B, RAX, val(c)); break;
            default: e.op_r_m(0x33, RAX, val(c)); break;
            }
            store_int(a);
        }

        /* R[A] = R[B].fields[C] of a script instance (a struct or anything else leaves at pc) */
        void getfield(int a, int b, int c, int32_t pc)
        {
            const int32_t out = pc | kGuardExit;
            e.cmp_byte(slot(b), VAL_OBJ);
            add_fix(e.jcc(0x85), out, true);
            e.load(RAX, val(b));
            e.byte(0x80), e.byte(0x38), e.byte(OBJ_INSTANCE); /* cmp byte [rax], OBJ_INSTANCE */
            add_fix(e.jcc(0x85), out, true);
            e.byte(0x81), e.byte(0x78), e.byte((uint8_t)offsetof(ObjInstance, num_fields)); /* cmp dword [rax+n], C */
            e.u32((uint32_t)c);
            add_fix(e.jcc(0x8E), out, true); /* num_fields <= C: out */
            e.byte(0x48), e.byte(0x8B), e.byte(0x40), e.byte((uint8_t)offsetof(ObjInstance, fields)); /* mov rax, [rax+fields] */
            e.byte(0x48), e.byte(0x05), e.u32((uint32_t)(16 * c));                                 /* add rax, 16*C */
            e.copy16_from_rax(slot(a));
        }

        /* R[r] is a script instance whose class has field `idx` named `name` (and the instance holds it), as the
        ** interpreter's _IDXC check; else out. Leaves rax = the instance. */
        void field_check(int r, int idx, const ObjString *name, int32_t out)
        {
            e.cmp_byte(slot(r), VAL_OBJ);
            add_fix(e.jcc(0x85), out, true);
            e.load(RAX, val(r));
            e.byte(0x80), e.byte(0x38), e.byte(OBJ_INSTANCE);
            add_fix(e.jcc(0x85), out, true);
            e.byte(0x81), e.byte(0x78), e.byte((uint8_t)offsetof(ObjInstance, num_fields)), e.u32((uint32_t)idx);
            add_fix(e.jcc(0x8E), out, true);
            e.byte(0x48), e.byte(0x8B), e.byte(0x48), e.byte((uint8_t)offsetof(ObjInstance, klass));    /* rcx = klass */
            e.byte(0x81), e.byte(0x79), e.byte((uint8_t)offsetof(ObjClass, num_fields)), e.u32((uint32_t)idx);
            add_fix(e.jcc(0x8E), out, true);
            e.byte(0x48), e.byte(0x8B), e.byte(0x49), e.byte((uint8_t)offsetof(ObjClass, field_names)); /* rcx = names */
            e.mov_imm64(RDX, (int64_t)(uintptr_t)name);
            e.byte(0x48), e.byte(0x39), e.byte(0x91), e.u32((uint32_t)(8 * idx));                     /* cmp [rcx+8i], rdx */
            add_fix(e.jcc(0x85), out, true);
        }

        /* A K op on an instance: as the interpreter's ZEN_CONST_DEOPT, the constant goes into word 2's other
        ** register and word 2 (a plain ADD / SUB / MUL / DIV) runs, here as an operator call at pc + 1 */
        bool konst_operator(int a, int b, const Value *kv, int32_t pc)
        {
            (void)a;
            const uint32_t w2 = fn->code[pc + 1];
            const OpCode op2 = (OpCode)ZEN_OP(w2);
            if (op2 != OP_ADD && op2 != OP_SUB && op2 != OP_MUL && op2 != OP_DIV)
                return false;
            const int other = ZEN_B(w2) == b ? ZEN_C(w2) : ZEN_B(w2);
            if (ZEN_B(w2) != b && ZEN_C(w2) != b)
                return false;
            guard_type_obj(b, pc); /* the constant is written only when the interpreter would write it too */
            if (vr[other])
                vr[other] = false, shp[other] = Shape{}; /* the constant replaces a virtual held there */
            e.mov_imm64(RAX, (int64_t)(uintptr_t)kv);
            e.copy16_from_rax(slot(other));
            samp[other] = *kv;
            if (!operator_call(op2, ZEN_A(w2), ZEN_B(w2), ZEN_C(w2), nullptr, pc + 1, pc + 2))
                add_fix(e.jmp(), (pc + 1) | kGuardExit, true);
            return true;
        }
        /* R[r] is an object (not an int or a float: a K op with it goes to its word 2), or leave at pc */
        void guard_type_obj(int r, int32_t pc)
        {
            if (v_on && vr[r])
                return; /* a virtual one is an instance */
            e.cmp_byte(slot(r), VAL_OBJ);
            add_fix(e.jcc(0x85), pc | kGuardExit, true);
        }

        /* R[A] = R[B] % k (k != 0) with Python's sign: the remainder takes the sign of the divisor */
        /* rax = floor(rax / rcx), rcx neither 0 nor -1 (Python's floor: one less when the remainder's sign differs) */
        void floor_div_rcx()
        {
            e.byte(0x48), e.byte(0x99);               /* cqo */
            e.byte(0x48), e.byte(0xF7), e.byte(0xF9); /* idiv rcx: quotient in rax, remainder in rdx */
            e.byte(0x48), e.byte(0x85), e.byte(0xD2); /* test rdx, rdx */
            e.byte(0x74), e.byte(8);                  /* je: exact */
            e.byte(0x48), e.byte(0x31), e.byte(0xCA); /* xor rdx, rcx */
            e.byte(0x79), e.byte(3);                  /* jns: same sign */
            e.byte(0x48), e.byte(0xFF), e.byte(0xC8); /* dec rax */
        }

        /* Hacker's Delight, signed division by a constant d (|d| >= 2, d != INT64_MIN): trunc(x / d) is hi(M * x)
        ** (+ x when d > 0 and M < 0, - x when d < 0 and M > 0) >> s, plus 1 when negative. Checked against exact
        ** floor division for ~10M (x, d) pairs, the edges included (J40 step 7c) */
        static void magic_s64(int64_t d, int64_t *M, int *s)
        {
            const uint64_t two63 = 1ull << 63;
            const uint64_t ad = d < 0 ? (uint64_t)0 - (uint64_t)d : (uint64_t)d;
            const uint64_t t = two63 + ((uint64_t)d >> 63);
            const uint64_t anc = t - 1 - t % ad;
            int p = 63;
            uint64_t q1 = two63 / anc, r1 = two63 - q1 * anc;
            uint64_t q2 = two63 / ad, r2 = two63 - q2 * ad;
            uint64_t delta;
            do
            {
                p++;
                q1 *= 2, r1 *= 2;
                if (r1 >= anc)
                    q1++, r1 -= anc;
                q2 *= 2, r2 *= 2;
                if (r2 >= ad)
                    q2++, r2 -= ad;
                delta = ad - r2;
            } while (q1 < delta || (q1 == delta && r1 == 0));
            const uint64_t m = q2 + 1;
            *M = d < 0 ? (int64_t)((uint64_t)0 - m) : (int64_t)m;
            *s = p - 64;
        }
        /* rax = x // k (floor) or x % k (Python's sign) for a constant k, |k| >= 2, k != INT64_MIN, by a multiply
        ** (no idiv); clobbers rcx, rdx, r8 */
        void const_divmod(int64_t k, bool rem)
        {
            int64_t M;
            int sh;
            magic_s64(k, &M, &sh);
            const bool k32 = k >= INT32_MIN && k <= INT32_MAX;
            e.byte(0x48), e.byte(0x89), e.byte(0xC1);                       /* mov rcx, rax: x */
            e.mov_imm64(RAX, M);
            e.byte(0x48), e.byte(0xF7), e.byte(0xE9);                       /* imul rcx: rdx = hi(M * x) */
            if (k > 0 && M < 0)
                e.byte(0x48), e.byte(0x01), e.byte(0xCA);                   /* add rdx, rcx */
            if (k < 0 && M > 0)
                e.byte(0x48), e.byte(0x29), e.byte(0xCA);                   /* sub rdx, rcx */
            if (sh)
                e.byte(0x48), e.byte(0xC1), e.byte(0xFA), e.byte((uint8_t)sh); /* sar rdx, s */
            e.byte(0x48), e.byte(0x89), e.byte(0xD0);                       /* mov rax, rdx */
            e.byte(0x48), e.byte(0xC1), e.byte(0xE8), e.byte(63);           /* shr rax, 63 */
            e.byte(0x48), e.byte(0x01), e.byte(0xC2);                       /* add rdx, rax: q = trunc(x / k) */
            e.byte(0x48), e.byte(0x89), e.byte(0xD0);                       /* mov rax, rdx */
            if (!k32)
                e.byte(0x49), e.byte(0xB8), e.u64((uint64_t)k);             /* mov r8, k */
            if (k32)
                e.byte(0x48), e.byte(0x69), e.byte(0xC0), e.u32((uint32_t)(int32_t)k); /* imul rax, rax, k */
            else
                e.byte(0x49), e.byte(0x0F), e.byte(0xAF), e.byte(0xC0);     /* imul rax, r8 */
            e.byte(0x48), e.byte(0x29), e.byte(0xC1);                       /* sub rcx, rax: r = x - q * k */
            e.byte(0x48), e.byte(0x85), e.byte(0xC9);                       /* test rcx, rcx */
            /* floor: a remainder of the other sign than k moves one k over (q one less) */
            const uint8_t skip = rem ? (k32 ? 7 : 3) : 3;
            e.byte(k > 0 ? 0x79 : 0x7E), e.byte(skip);                      /* jns / jle: no fix */
            if (rem && k32)
                e.byte(0x48), e.byte(0x81), e.byte(0xC1), e.u32((uint32_t)(int32_t)k); /* add rcx, k */
            else if (rem)
                e.byte(0x4C), e.byte(0x01), e.byte(0xC1);                   /* add rcx, r8 */
            else
                e.byte(0x48), e.byte(0xFF), e.byte(0xCA);                   /* dec rdx */
            if (rem)
                e.byte(0x48), e.byte(0x89), e.byte(0xC8);                   /* mov rax, rcx */
            else
                e.byte(0x48), e.byte(0x89), e.byte(0xD0);                   /* mov rax, rdx */
        }

        void modulo(int a, int b, int64_t k, int32_t pc)
        {
            guard_int(b, pc);
            if (k == -1)
            {
                e.store_imm32(slot(a), VAL_INT); /* x % -1 == 0, and idiv would trap on INT64_MIN */
                e.store_imm32(val(a), 0);
                return;
            }
            ld_int(RAX, b);
            if (k > 0 && (k & (k - 1)) == 0)
            {
                /* a power of two: the floor modulo is the low bits, negative x included */
                e.mov_imm64(RCX, k - 1);
                e.op_rax_rcx(0x21); /* and rax, rcx */
                store_int(a);
                return;
            }
            if (k == 1 || k == INT64_MIN)
            {
                e.mov_imm64(RCX, k);
                e.byte(0x48), e.byte(0x99);              /* cqo */
                e.byte(0x48), e.byte(0xF7), e.byte(0xF9); /* idiv rcx: remainder in rdx */
                e.byte(0x48), e.byte(0x85), e.byte(0xD2); /* test rdx, rdx */
                e.byte(k > 0 ? 0x79 : 0x7E);              /* k > 0: jns over; k < 0: jle over */
                e.byte(3);
                e.byte(0x48), e.byte(0x01), e.byte(0xCA); /* add rdx, rcx */
                e.byte(0x48), e.byte(0x89), e.byte(0xD0); /* mov rax, rdx */
            }
            else
                const_divmod(k, true);
            store_int(a);
        }

        /* A script function compiled whole, called the plain way (nargs exact, one result), in machine code: the
        ** frame pushed as VM::jit_call_closure pushes it, the code called, the frame popped as OP_RETURN pops it.
        ** A check that fails (not such a function now, no room) lands at the end, where the caller emits the
        ** helper path; the returned jump (after a finished call) is patched by the caller to after that path. A
        ** function that did not finish goes to jit_unfinished (error, or frames left for the interpreter).
        ** rdi R, rsi closure, rdx fn, rcx its JitInfo, r8 fiber, r9 callee base, r10 new stack top, r11 new frame.
        ** stack_top after the return is the end of this function's frame (rdi + 16 * num_regs). */
        enum CallKind { CALL_REG, CALL_GLOBAL, CALL_METHOD, CALL_CONSTRUCT, CALL_OPERATOR };
        /* CALL_OPERATOR: `self` (a register) op `other` (a register, or a constant), the method in self's class
        ** operator slot; num_r >= 0: a register that must hold an int or a float (the reflected form, `2 * v`: the
        ** interpreter only gets to v.__rmul__ when the left one is not an instance with __mul__) */
        struct OpCall
        {
            int self_r, other_r;
            const Value *other_k;
            int slot, num_r;
        } opc{};

        bool isinst(int r) const
        {
            return (known(r) < 0 || known(r) == VAL_OBJ) &&
                   (is_instance(samp[r]) || (v_on && r >= 0 && r < 256 && (vr[r] || shp[r].k)));
        }
        /* the guess for R[a] = an operator method's result on the instance R[self]: one of self's class (`a - b` and
        ** `a * k` of a V3 are V3s; what the back edge left in R[a] may be any later value); checked where used */
        /* `C(...)` makes a C: one seen in a register (the back edge's value there may be anything, e.g. the float
        ** a later call leaves in it), else not known */
        Value instance_sample(const ObjClass *k) const
        {
            for (int r = 0; r < fn->num_regs && r < 256; r++)
                if (is_instance(samp[r]) && as_instance(samp[r])->klass == k)
                    return samp[r];
            for (int r = 0; r < fn->num_regs && r < 256 && !func_mode; r++)
                if (is_instance(back[r]) && as_instance(back[r])->klass == k)
                    return back[r];
            return val_nil_bare();
        }
        Value op_guess(int a, int self) const
        {
            return is_instance(samp[self]) ? samp[self] : func_mode ? val_nil_bare() : back[a];
        }
        bool isnum(int r) const
        {
            const int t = known(r) >= 0 ? known(r) : samp[r].type;
            return t == VAL_INT || t == VAL_FLOAT;
        }

        /* R[A] = R[B] op R[C] when the profile has an instance there: its __add__ & co, or the reflected one of an
        ** instance on the right of a number; ints / floats / anything else at run time leave at pc (the interpreter).
        ** next = the pc after the whole instruction. True when emitted. */
        bool operator_call(OpCode op, int a, int b, int c, const Value *ck, int32_t pc, int32_t next)
        {
            int fwd, refl;
            switch (op)
            {
            case OP_ADD: case OP_ADD_AUG: fwd = VM::SLOT_ADD, refl = VM::SLOT_RADD; break;
            case OP_SUB: case OP_SUB_AUG: fwd = VM::SLOT_SUB, refl = VM::SLOT_RSUB; break;
            case OP_MUL: fwd = VM::SLOT_MUL, refl = VM::SLOT_RMUL; break;
            case OP_DIV: fwd = VM::SLOT_DIV, refl = VM::SLOT_RDIV; break;
            default: return false;
            }
            if (isinst(b))
                opc = OpCall{b, ck ? -1 : c, ck, fwd, -1};
            else if (!ck && isinst(c) && isnum(b))
                opc = OpCall{c, b, nullptr, refl, b};
            else
                return false;
            /* forward only: the reflected form also needs the left one checked as a number */
            bool whole = false;
            const size_t fast = opc.num_r < 0 ? inline_call(a, opc.self_r, opc.other_r, opc.other_k, 1, pc, next - pc,
                                                            true, fwd, &whole) : 0;
            if (whole)
            {
                patch_here(fast); /* no general call: its failed checks leave */
                return true;
            }
            if (!fast && !inl && v_on && vlive())
                materialize_all(pc); /* the general call runs code: nothing virtual through it */
            if (inl && !fast)
                inl_call_exit = true;
            const size_t done = script_call(a, 1, pc, next - pc, CALL_OPERATOR);
            native_call((const void *)&call_operator_thunk, pc, next - pc, next, nullptr);
            if (done)
                patch_here(done);
            if (fast)
                patch_here(fast);
            return true;
        }
        /* kind CALL_REG / CALL_GLOBAL: the result to R[a], the frame at R[a + 1]; CALL_METHOD: the receiver in
        ** R[a] is self, the frame and the result at R[a], the method from its class's vtable slot `sel` */
        size_t script_call(int a, int nargs, int32_t pc, int words, CallKind kind, int sel = 0)
        {
            enum { rAX = 0, rCX = 1, rDX = 2, rSI = 6, rDI = 7, r8 = 8, r9 = 9, r10 = 10, r11 = 11 };
            calls_out = true;
            if (inl)
                return 0; /* a frame pushed here would sit on the caller's: native_call's exit does it */
            const bool global = kind == CALL_GLOBAL;
            const bool ctor = kind == CALL_CONSTRUCT;
            const bool oper = kind == CALL_OPERATOR;
            /* the callee's base register: an operator's frame goes above this whole frame, as the interpreter's */
            const int cb = oper ? fn->num_regs : kind == CALL_METHOD || ctor ? a : a + 1;
            const int so = kind == CALL_METHOD || ctor || oper ? 1 : 0;
            const int isel = vm->init_selector();
            const int32_t jf = (int32_t)offsetof(JitInfo, func);
            const int32_t gidx16 = global ? 16 * (int32_t)ZEN_BX(fn->code[pc + 1]) : 0;
            size_t outs[12];
            int nout = 0;
            /* the closure a global holds now (kept alive with the code): the one checked for, so its frame size and
            ** constants are known here */
            ObjClosure *kc = nullptr;
            if (global)
            {
                const Value g = (*vm->globals_address())[ZEN_BX(fn->code[pc + 1])];
                if (is_closure(g) && pin(g.as.obj))
                    kc = as_closure(g);
            }
            /* rax = &the callee value */
            if (global)
            {
                mov_imm(rAX, (uint64_t)(uintptr_t)vm->globals_address());
                ld(rAX, rAX, 0);
                lea(rAX, rAX, gidx16);
            }
            else if (oper)
            {
                if (opc.num_r >= 0)
                {
                    /* the left one an int or a float (VAL_INT 2, VAL_FLOAT 3: type - 2 below 2) */
                    e.byte(0x0F), e.byte(0xB6), e.byte(0x87), e.u32((uint32_t)slot(opc.num_r)); /* movzx eax, byte */
                    e.byte(0x83), e.byte(0xE8), e.byte(VAL_INT);                               /* sub eax, 2 */
                    e.byte(0x83), e.byte(0xF8), e.byte(1);                                     /* cmp eax, 1 */
                    outs[nout++] = e.jcc(0x87);                                                /* ja */
                }
                cmp_byte_imm(rDI, slot(opc.self_r), VAL_OBJ);
                outs[nout++] = e.jcc(0x85);
                ld(rAX, rDI, val(opc.self_r));
                cmp_byte_imm(rAX, 0, OBJ_INSTANCE);
                outs[nout++] = e.jcc(0x85);
                ld(rCX, rAX, (int32_t)offsetof(ObjInstance, klass));
                lea(rAX, rCX, (int32_t)offsetof(ObjClass, operator_slots) + 16 * opc.slot);
            }
            else if (ctor)
            {
                /* G[Bx] is a class the interpreter builds with no native constructor up its parents (the loop
                ** over them), constructable, its __init__ in the vtable; rax = &that slot */
                class_init_slot(pc, outs, &nout, isel);
            }
            else if (kind == CALL_METHOD)
            {
                /* a script instance, its class's vtable slot (a slot past the end, or empty: the helper path,
                ** which also looks in the parents) */
                cmp_byte_imm(rDI, slot(a), VAL_OBJ);
                outs[nout++] = e.jcc(0x85);
                ld(rAX, rDI, val(a));
                cmp_byte_imm(rAX, 0, OBJ_INSTANCE);
                outs[nout++] = e.jcc(0x85);
                ld(rCX, rAX, (int32_t)offsetof(ObjInstance, klass));
                cmp_dword_imm(rCX, (int32_t)offsetof(ObjClass, vtable_size), sel);
                outs[nout++] = e.jcc(0x8E);                                    /* jle: size <= sel */
                ld(rAX, rCX, (int32_t)offsetof(ObjClass, vtable));
                lea(rAX, rAX, 16 * sel);
            }
            else
                lea(rAX, rDI, slot(a));
            cmp_byte_imm(rAX, 0, VAL_OBJ);
            outs[nout++] = e.jcc(0x85);
            ld(rSI, rAX, 8);
            if (kc)
            {
                mov_imm(r11, (uint64_t)(uintptr_t)kc);
                e.byte(0x4C), e.byte(0x39), e.byte(0xDE);                      /* cmp rsi, r11 */
            }
            else
                cmp_byte_imm(rSI, 0, OBJ_CLOSURE);
            outs[nout++] = e.jcc(0x85);
            if (global)
            {
                /* R[A] = the callee, as the interpreter's CALLGLOBAL leaves it (rax is its slot; written even if a later
                ** check fails: the interpreter writes the same) */
                e.byte(0x0F), e.byte(0x10), e.byte(0x00);                      /* movups xmm0, [rax] */
                e.byte(0x0F), e.byte(0x11);                                    /* movups [rdi + slot(a)], xmm0 */
                e.mem(0, slot(a));
            }
            if (kc)
                mov_imm(rDX, (uint64_t)(uintptr_t)kc->func);
            else
                ld(rDX, rSI, (int32_t)offsetof(ObjClosure, func));
            ld(rCX, rDX, (int32_t)offsetof(ObjFunc, jit));
            e.byte(0x48), e.byte(0x85), e.byte(0xC9);                          /* test rcx, rcx */
            outs[nout++] = e.jcc(0x84);
            cmp_dword_imm(rCX, jf + (int32_t)offsetof(JitLoop, fast_nargs), nargs);
            outs[nout++] = e.jcc(0x85);
            if (ctor)
            {
                /* the instance, R[A] = it (the slow path reads the class again from the global), then the
                ** registers the allocation took are found again the same way */
                push(rDI);
                mov_imm(rSI, 0);
                mov_imm(rAX, (uint64_t)(uintptr_t)vm->globals_address());
                ld(rAX, rAX, 0);
                ld(rSI, rAX, (int32_t)ZEN_BX(fn->code[pc + 1]) * 16 + 8);
                mov_imm(rDI, (uint64_t)(uintptr_t)vm);
                mov_imm(rAX, (uint64_t)(uintptr_t)&new_instance_thunk);
                e.byte(0xFF), e.byte(0xD0);                                    /* call rax */
                pop(rDI);
                st_imm32(rDI, slot(a), VAL_OBJ, true);
                st(rDI, val(a), rAX);
                size_t again[8];
                int nagain = 0;
                class_init_slot(pc, again, &nagain, isel);                     /* (cannot fail now) */
                ld(rSI, rAX, 8);
                ld(rDX, rSI, (int32_t)offsetof(ObjClosure, func));
                ld(rCX, rDX, (int32_t)offsetof(ObjFunc, jit));
                const size_t over = e.jmp();
                for (int k = 0; k < nagain; k++)
                    patch_here(again[k]);
                e.byte(0x0F), e.byte(0x0B);                                    /* ud2 */
                patch_here(over);
            }
            mov_imm(r8, (uint64_t)(uintptr_t)vm->current_fiber_address());
            ld(r8, r8, 0);
            rm(0x8B, false, rAX, r8, (int32_t)offsetof(ObjFiber, frame_count)); /* mov eax, frame_count */
            e.byte(0x3D), e.u32((uint32_t)kMaxFrames);                         /* cmp eax, kMaxFrames */
            outs[nout++] = e.jcc(0x8D);                                        /* jge */
            lea(r9, rDI, slot(cb));
            if (kc)
                lea(r10, r9, 16 * kc->func->num_regs);
            else
            {
                rm(0x63, true, r10, rDX, (int32_t)offsetof(ObjFunc, num_regs));  /* movsxd r10, num_regs */
                e.byte(0x49), e.byte(0xC1), e.byte(0xE2), e.byte(4);           /* shl r10, 4 */
                e.byte(0x4D), e.byte(0x01), e.byte(0xCA);                      /* add r10, r9 */
            }
            rm(0x3B, true, r10, r8, (int32_t)offsetof(ObjFiber, stack_end));   /* cmp r10, stack_end */
            outs[nout++] = e.jcc(0x87);                                        /* ja: no room */
            if (oper)
            {
                /* self and other into the new frame (no strings marked: invoke_operator copies them as they are) */
                e.movups_load(0, slot(opc.self_r));
                rex_rm(false, 0, r9), e.byte(0x0F), e.byte(0x11), modrm_disp(0, r9, 0);       /* movups [r9], xmm0 */
                if (opc.other_k)
                {
                    mov_imm(r11, (uint64_t)(uintptr_t)opc.other_k);
                    rex_rm(false, 0, r11), e.byte(0x0F), e.byte(0x10), modrm_disp(0, r11, 0); /* movups xmm0, [r11] */
                }
                else
                    e.movups_load(0, slot(opc.other_r));
                rex_rm(false, 0, r9), e.byte(0x0F), e.byte(0x11), modrm_disp(0, r9, 16);      /* movups [r9+16], xmm0 */
            }
            /* string arguments marked shared, as the interpreter does before any call (rax is free here: eax is
            ** reloaded from frame_count below) */
            for (int r = cb + so; !oper && r < cb + so + nargs; r++)
            {
                cmp_byte_imm(rDI, slot(r), VAL_OBJ);
                const size_t not_obj = e.jcc(0x85);
                ld(r11, rDI, val(r));
                cmp_byte_imm(r11, 0, OBJ_STRING);
                const size_t not_str = e.jcc(0x85);
                rm(0x80, false, 1, r11, (int32_t)offsetof(Obj, flags));        /* or byte [r11+flags], SHARED */
                e.byte(OBJ_FLAG_SHARED);
                patch_here(not_obj);
                patch_here(not_str);
            }
            rm(0x8B, false, rAX, r8, (int32_t)offsetof(ObjFiber, frame_count)); /* mov eax, frame_count */
            /* the frames: the caller's (count - 1) gets its ip, the new one (count) is filled */
            e.byte(0x6B), e.byte(0xC0), e.byte((uint8_t)sizeof(CallFrame));    /* imul eax, eax, sizeof */
            ld(r11, r8, (int32_t)offsetof(ObjFiber, frames));
            e.byte(0x49), e.byte(0x01), e.byte(0xC3);                          /* add r11, rax */
            mov_imm(rAX, (uint64_t)(uintptr_t)&fn->code[pc + words]);
            st(r11, (int32_t)offsetof(CallFrame, ip) - (int32_t)sizeof(CallFrame), rAX);
            st(r11, (int32_t)offsetof(CallFrame, closure), rSI);
            if (kc)
                mov_imm(rAX, (uint64_t)(uintptr_t)kc->func->constants);
            else
                ld(rAX, rDX, (int32_t)offsetof(ObjFunc, constants));
            st(r11, (int32_t)offsetof(CallFrame, constants), rAX);
            ld(rAX, rSI, (int32_t)offsetof(ObjClosure, upvalues));
            st(r11, (int32_t)offsetof(CallFrame, upvalues), rAX);
            st(r11, (int32_t)offsetof(CallFrame, func), rDX);
            if (kc)
                mov_imm(rAX, (uint64_t)(uintptr_t)kc->func->code);
            else
                ld(rAX, rDX, (int32_t)offsetof(ObjFunc, code));
            st(r11, (int32_t)offsetof(CallFrame, ip), rAX);
            st(r11, (int32_t)offsetof(CallFrame, base), r9);
            st_imm32(r11, (int32_t)offsetof(CallFrame, ret_reg), a, false);
            st_imm32(r11, (int32_t)offsetof(CallFrame, ret_count), 1, false);
            inc_dword(r8, (int32_t)offsetof(ObjFiber, frame_count));
            st(r8, (int32_t)offsetof(ObjFiber, stack_top), r10);
            /* clear_new_regs: from base + self + nargs up to the new top, one 16-byte store each (a known frame
            ** size: no loop) */
            e.byte(0x0F), e.byte(0x57), e.byte(0xC0);                          /* xorps xmm0, xmm0 */
            if (kc && kc->func->num_regs - (so + nargs) <= 16)
                for (int r = so + nargs; r < kc->func->num_regs; r++)
                {
                    rex_rm(false, 0, r9), e.byte(0x0F), e.byte(0x11), modrm_disp(0, r9, 16 * r); /* movups [r9+], xmm0 */
                }
            else
            {
                lea(rAX, r9, 16 * (so + nargs));
                const size_t clear_top = e.len;
                e.byte(0x4C), e.byte(0x39), e.byte(0xD0);                      /* cmp rax, r10 */
                const size_t clear_done = e.jcc(0x83);                         /* jae */
                e.byte(0x0F), e.byte(0x11), e.byte(0x00);                      /* movups [rax], xmm0 */
                e.byte(0x48), e.byte(0x83), e.byte(0xC0), e.byte(16);          /* add rax, 16 */
                e.byte(0xE9), e.u32((uint32_t)((int32_t)clear_top - (int32_t)(e.len + 4)));
                patch_here(clear_done);
            }
            /* run it; three pushes keep rsp 16-aligned at the call */
            inc_dword(rCX, jf + (int32_t)offsetof(JitLoop, active));
            push(rDI);
            push(r9);
            push(rCX);
            mov_rr(rDI, r9);
            rm(0xFF, false, 2, rCX, jf + (int32_t)offsetof(JitLoop, code));     /* call [rcx + code] */
            pop(rCX);
            pop(r9);
            pop(rDI);
            dec_dword(rCX, jf + (int32_t)offsetof(JitLoop, active));
            e.byte(0xA9), e.u32((uint32_t)kJitReturn);                         /* test eax, kJitReturn */
            const size_t unfinished = e.jcc(0x84);
            /* R[A] = base[result register]; pop the frame */
            e.byte(0x0F), e.byte(0xB6), e.byte(0xC0);                          /* movzx eax, al */
            e.byte(0xC1), e.byte(0xE0), e.byte(4);                             /* shl eax, 4 */
            e.byte(0x4C), e.byte(0x01), e.byte(0xC8);                          /* add rax, r9 */
            e.byte(0x0F), e.byte(0x10), e.byte(0x00);                          /* movups xmm0, [rax] */
            e.byte(0x0F), e.byte(0x11);                                        /* movups [rdi + slot(a)], xmm0 */
            e.mem(0, slot(a));
            mov_imm(r8, (uint64_t)(uintptr_t)vm->current_fiber_address());
            ld(r8, r8, 0);
            dec_dword(r8, (int32_t)offsetof(ObjFiber, frame_count));
            lea(rAX, rDI, 16 * fn->num_regs);
            st(r8, (int32_t)offsetof(ObjFiber, stack_top), rAX);
            /* a collection due (the callee allocated): out after the call, to the interpreter's safepoint */
            GC &gc = vm->get_gc();
            mov_imm(rAX, (uint64_t)(uintptr_t)&gc.bytes_allocated);
            ld(rAX, rAX, 0);
            mov_imm(rCX, (uint64_t)(uintptr_t)&gc.next_gc);
            rm(0x3B, true, rAX, rCX, 0);                                       /* cmp rax, [rcx] */
            add_fix(e.jcc(0x87), pc + words, true);                            /* ja */
            const size_t done = e.jmp();
            /* did not finish: jit_unfinished says an error (out with kJitErrorExit) or frames left (kJitReload) */
            patch_here(unfinished);
            push(rDI);
            e.byte(0x89), e.byte(0xC6);                                        /* mov esi, eax */
            mov_imm(rDI, (uint64_t)(uintptr_t)vm);
            mov_imm(rAX, (uint64_t)(uintptr_t)&jit_unfinished);
            e.byte(0xFF), e.byte(0xD0);                                        /* call rax */
            pop(rDI);
            e.byte(0x83), e.byte(0xF8), e.byte(JIT_CALL_ERROR);                /* cmp eax, 2 */
            add_fix(e.jcc(0x84), (pc + words) | kJitErrorExit, true);
            add_fix(e.jmp(), kJitReload, true);
            /* every failed check lands here: the helper path follows */
            for (int k = 0; k < nout; k++)
                patch_here(outs[k]);
            all_dirty();
            return done;
        }

        /* Keeps o alive as long as fn's code (the code compares an address with it); false when the list is full */
        bool pin(Obj *o)
        {
            JitInfo *m = const_cast<JitInfo *>(ji);
            if (!m)
                return false;
            for (int p = 0; p < m->npins; p++)
                if (m->pins[p] == o)
                    return true;
            if (m->npins == kMaxPins)
                return false;
            m->pins[m->npins++] = o;
            gc_write_barrier(&vm->get_gc(), (Obj *)fn, o); /* fn may be black already */
            return true;
        }

        /* The __init__ of klass when it only copies its arguments into fields (`self.x = x`...: SETFIELD_IDX R0 with
        ** an argument, then return self), the constructor VM::jit_construct would run for nargs; else null */
        /* CALLGLOBAL at pc builds an instance of a class with a plain __init__ here (inline_construct): no code runs */
        bool construct_only(int32_t pc) const
        {
            const uint32_t i = fn->code[pc];
            if (ZEN_OP(i) != OP_CALLGLOBAL || (ZEN_B(i) & 0xC0) || ZEN_C(i) != 1 || vm->init_selector() < 0)
                return false;
            const Value g = (*vm->globals_address())[ZEN_BX(fn->code[pc + 1])];
            return is_class(g) && plain_init(as_class(g), ZEN_B(i), vm->init_selector());
        }
        ObjClosure *plain_init(ObjClass *klass, int nargs, int isel) const
        {
            if (!klass->constructable || klass->persistent || isel < 0 || isel >= klass->vtable_size)
                return nullptr;
            for (const ObjClass *c = klass; c; c = c->parent)
                if (c->native_ctor)
                    return nullptr;
            const Value init = klass->vtable[isel];
            if (!is_closure(init))
                return nullptr;
            const ObjFunc *f = as_closure(init)->func;
            if ((f->generic_arity | f->default_count | (int32_t)f->is_generator) != 0 || f->arity != nargs)
                return nullptr;
            for (int32_t q = 0; q < f->code_count; q++)
            {
                const uint32_t w = f->code[q];
                if (ZEN_OP(w) == OP_SETFIELD_IDX && ZEN_A(w) == 0 && ZEN_C(w) >= 1 && ZEN_C(w) <= nargs &&
                    ZEN_B(w) < klass->num_fields)
                    continue;
                if (ZEN_OP(w) == OP_RETURN && ZEN_A(w) == 0 && ZEN_B(w) == 1)
                    return as_closure(init);
                return nullptr;
            }
            return nullptr;
        }

        /* R[A] = G[Bx](R[A+1..]) for a class with a plain __init__ (plain_init): the instance made and its fields
        ** written here, no frame. Checked on every call: G[Bx] is still that class and its __init__ that closure
        ** (both pinned); else the general call that follows. Returns the jump to the end, 0 when not done. */
        size_t inline_construct(int a, int nargs, int32_t pc, int words, ObjClass *klass, ObjClosure *init, int isel)
        {
            enum { rAX = 0, rCX = 1, rDX = 2, rSI = 6, rDI = 7 };
            if (!pin((Obj *)klass) || !pin((Obj *)init))
                return 0;
            size_t outs[4];
            int nout = 0;
            mov_imm(rAX, (uint64_t)(uintptr_t)vm->globals_address());
            ld(rAX, rAX, 0);
            cmp_byte_imm(rAX, 16 * (int32_t)ZEN_BX(fn->code[pc + 1]), VAL_OBJ);
            outs[nout++] = e.jcc(0x85);
            mov_imm(rCX, (uint64_t)(uintptr_t)klass);
            rm(0x3B, true, rCX, rAX, 16 * (int32_t)ZEN_BX(fn->code[pc + 1]) + 8); /* cmp rcx, [rax + val] */
            outs[nout++] = e.jcc(0x85);
            ld(rAX, rCX, (int32_t)offsetof(ObjClass, vtable));
            cmp_byte_imm(rAX, 16 * isel, VAL_OBJ);
            outs[nout++] = e.jcc(0x85);
            mov_imm(rDX, (uint64_t)(uintptr_t)init);
            rm(0x3B, true, rDX, rAX, 16 * isel + 8);                           /* cmp rdx, [rax + val] */
            outs[nout++] = e.jcc(0x85);
            const ObjFunc *f = init->func;
            /* the shape: every field set from an argument (each once), its type when known */
            Shape sh{};
            sh.k = klass;
            sh.nf = (uint8_t)(klass->num_fields <= 8 ? klass->num_fields : 0);
            uint32_t set = 0;
            for (int32_t q = 0; ZEN_OP(f->code[q]) == OP_SETFIELD_IDX; q++)
            {
                const int fb = ZEN_B(f->code[q]), t = known(a + ZEN_C(f->code[q]));
                if (fb < 8)
                    sh.ft[fb] = t == VAL_INT || t == VAL_FLOAT ? (uint8_t)(t + 1) : 0, set |= 1u << fb;
            }
            const bool whole = sh.nf > 0 && set == (1u << sh.nf) - 1;
            if (v_on && sh.nf)
                v_res = a, v_res_shape = sh;
            /* inline, every field set by __init__: not made at all (virtual, its fields in the area; the collector
            ** never runs while it lives, so they may be anything) */
            const int vs = v_on && (inl || !func_mode) && whole && vnext && !vslot_busy(*vnext, sh.nf, a, pc + words) ? vslot_alloc(sh.nf) : -1;
            if (vs >= 0)
            {
                for (int f = 0; f < sh.nf; f++)
                    if (carried(vs + f))
                    {
                        mov_imm(rAX, (uint64_t)(uintptr_t)vorigin_at(vs + f));
                        st_imm32(rAX, 0, 0, true); /* a new object now (mov qword [rax], 0) */
                    }
                for (int r = a + 1; r <= a + nargs; r++)
                    share_if_string(r); /* (as when stored into a real one) */
                for (int32_t q = 0; ZEN_OP(f->code[q]) == OP_SETFIELD_IDX; q++)
                {
                    e.movups_load(0, slot(a + ZEN_C(f->code[q])));
                    mov_imm(rAX, (uint64_t)(uintptr_t)varea_at(vs + ZEN_B(f->code[q])));
                    e.byte(0x0F), e.byte(0x11), e.byte(0x00); /* movups [rax], xmm0 */
                }
                v_res_virtual = true, v_res_slot = (int16_t)vs;
                const size_t vdone = e.jmp();
                for (int k = 0; k < nout; k++)
                    patch_here(outs[k]);
                return vdone;
            }
            /* string arguments marked shared, as before any call */
            for (int r = a + 1; r <= a + nargs; r++)
                share_if_string(r);
            push(rDI);
            mov_imm(rSI, (uint64_t)(uintptr_t)klass);
            mov_imm(rDI, (uint64_t)(uintptr_t)vm);
            mov_imm(rAX, (uint64_t)(uintptr_t)&new_instance_thunk);
            e.byte(0xFF), e.byte(0xD0);                                        /* call rax */
            pop(rDI);
            st_imm32(rDI, slot(a), VAL_OBJ, true);
            st(rDI, val(a), rAX);
            ld(rCX, rAX, (int32_t)offsetof(ObjInstance, fields));
            for (int32_t q = 0; ZEN_OP(f->code[q]) == OP_SETFIELD_IDX; q++)
            {
                e.movups_load(0, slot(a + ZEN_C(f->code[q])));
                rex_rm(false, 0, rCX), e.byte(0x0F), e.byte(0x11), modrm_disp(0, rCX, 16 * ZEN_B(f->code[q])); /* movups */
            }
            /* a collection due: out after it, to the interpreter's safepoint (inline code: the caller's code checks
            ** after the method, with no frame to make) */
            if (inl)
                inl_allocates = true;
            else
                gc_due_exit(pc + words);
            const size_t done = e.jmp();
            for (int k = 0; k < nout; k++)
                patch_here(outs[k]);
            return done;
        }

        /* A method small enough to run inline: plain code (fields, arithmetic, compares, jumps, plain constructors),
        ** no closures, upvalues or calls a frame would need */
        bool inlinable(const ObjFunc *f, int nargs) const
        {
            if ((f->generic_arity | f->default_count | (int32_t)f->is_generator) != 0 || f->arity != nargs ||
                f->code_count > 64 || f->num_regs > 64 || f->upvalue_count != 0)
                return false;
            for (int32_t q = 0; q < f->code_count;)
            {
                const uint32_t w = f->code[q];
                switch ((OpCode)ZEN_OP(w))
                {
                case OP_LOADNIL: case OP_LOADBOOL: case OP_LOADK: case OP_LOADI: case OP_MOVE:
                case OP_ADD: case OP_SUB: case OP_MUL: case OP_DIV: case OP_NEG: case OP_ADDI: case OP_SUBI: case OP_MULI:
                case OP_ADDK: case OP_SUBK: case OP_MULK: case OP_DIVK: case OP_RSUBK: case OP_ADD_AUG: case OP_SUB_AUG:
                case OP_EQ: case OP_LT: case OP_LE: case OP_NOT: case OP_IS:
                case OP_JMP: case OP_JMPIF: case OP_JMPIFNOT: case OP_LTJMPIFNOT: case OP_LEJMPIFNOT:
                case OP_LTIJMPIFNOT: case OP_LEIJMPIFNOT: case OP_GTIJMPIFNOT: case OP_GEIJMPIFNOT:
                case OP_LTKJMPIFNOT: case OP_LEKJMPIFNOT: case OP_GTKJMPIFNOT: case OP_GEKJMPIFNOT:
                case OP_EQIJMPIFNOT: case OP_NEIJMPIFNOT: case OP_EQJMPIFNOT: case OP_NEJMPIFNOT:
                case OP_JMPIFNIL: case OP_JMPIFNOTNIL:
                case OP_GETFIELD: case OP_GETFIELD_IDX: case OP_GETFIELD_IDXC: case OP_SETFIELD: case OP_SETFIELD_IDX:
                case OP_SETFIELD_IDXC: case OP_GETFIELD_MUL: case OP_GETFIELD_SUB:
                case OP_RETURN: case OP_RETURNNIL: case OP_HALT:
                    break;
                /* a method call: inline too (inline_call, nested), else this method is not inlined (inl_call_exit) */
                case OP_INVOKE: case OP_INVOKE_VT: case OP_INVOKE_R: case OP_INVOKE_VT_R:
                    break;
                case OP_CALLMOD:
                {
                    /* math.sqrt (sqrt_call); any other native would always leave */
                    const uint32_t kx = f->code[q + 2] & 0xFFFF;
                    if (ZEN_B(w) != 1 || kx >= (uint32_t)f->const_count || !is_string(f->constants[kx]) ||
                        strcmp(as_string(f->constants[kx])->chars, "sqrt") != 0)
                        return false;
                    break;
                }
                case OP_GETGLOBAL:
                    break;
                case OP_CALLGLOBAL:
                {
                    /* a class whose plain __init__ inline_construct builds with no frame */
                    /* or min/max of two (minmax_call; its failed checks are exits) */
                    const Value g = (*vm->globals_address())[ZEN_BX(f->code[q + 1])];
                    if (minmax_native(g) >= 0 && ZEN_B(w) == 2 && ZEN_C(w) == 1)
                        break;
                    if (!is_class(g) || ZEN_C(w) != 1 || !plain_init(as_class(g), ZEN_B(w), vm->init_selector()))
                        return false;
                    break;
                }
                default:
                    return false;
                }
                q += instruction_word_count(w);
            }
            return true;
        }

        /* `self op other` (oper; other a register or the constant other_k) or `self.method(R[a+1..a+nargs])` with
        ** the method a small one (inlinable) run inline: R[self_r] an instance of the class the profile has
        ** (checked; classes are closed, so the class fixes the method), its body translated in inline mode and
        ** copied here with rdi moved to its frame (where the interpreter's call would put it). Returns the jump to
        ** the end of the instruction; 0 when not done (the general call follows, also where the check fails). */
        size_t inline_call(int a, int self_r, int other_r, const Value *other_k, int nargs, int32_t pc, int words,
                           bool oper, int slot_or_sel, bool *total)
        {
            enum { rAX = 0, rCX = 1, rDI = 7, r8 = 8, r10 = 10, r11 = 11 };
            *total = false;
            if (inl_depth >= kMaxInlineDepth || !owner || owner->no_inline || !isinst(self_r) || nargs > 7)
                return 0;
            ObjClass *klass = kls(self_r);
            if (!klass)
                return 0;
            Value mv = val_nil_bare();
            if (oper)
                mv = klass->operator_slots[slot_or_sel];
            else if (slot_or_sel >= 0 && slot_or_sel < klass->vtable_size)
                mv = klass->vtable[slot_or_sel];
            if (!is_closure(mv))
                return 0;
            ObjClosure *m = as_closure(mv);
            ObjFunc *cf = m->func;
            if (!inlinable(cf, nargs) || !info_of(cf))
                return 0;
            const int cb = oper ? fn->num_regs : a;
            /* the register each argument comes from (0 self; -1 the constant) */
            int src[8];
            src[0] = self_r;
            for (int k = 1; k <= nargs; k++)
                src[k] = oper ? (other_k ? -1 : other_r) : a + k;
            Translator *sub = nullptr;
            bool real_args = false, real_ret = false;
            for (int attempt = 0; attempt < 3; attempt++)
            {
                sub = new Translator;
                sub->vm = vm;
                sub->fn = cf;
                sub->func_mode = true;
                sub->inl = true;
                sub->inl_a = a;
                sub->inl_cb = cb;
                sub->inl_resume = pc + words;
                sub->inl_caller = fn;
                sub->inl_closure = m;
                sub->inl_parent = this; /* (the outermost code too: its virtuals go in the exits' lists) */
                sub->inl_depth = inl_depth + 1;
                sub->owner = owner;
                sub->ji = cf->jit;
                sub->v_on = v_on;
                sub->vji = vji;
                sub->vnext = vnext;
                sub->vcarry = vcarry;
                sub->vnext_start = vnext ? *vnext : 0;
                sub->vret_on = v_on && !real_ret;
                for (int k = 0; k <= nargs && v_on; k++)
                {
                    const int r = src[k];
                    if (r < 0)
                        continue;
                    sub->shin[k] = shp[r];
                    if (vr[r] && !real_args)
                        sub->vin[sub->nvin++] = VEnt{(int16_t)k, vslot[r], shp[r]};
                }
                for (int r = 0; r < 256; r++)
                    sub->samp[r] = val_nil_bare();
                sub->samp[0] = samp[self_r];
                if ((samp[self_r].type == VAL_INT || samp[self_r].type == VAL_FLOAT) && known(self_r) != samp[self_r].type)
                    sub->samp[0] = val_nil_bare(); /* (a number only where known: the method's entry checks it) */
                /* the arguments' samples: a number only where this code knows it is one (the method's entry checks
                ** it, a wrong guess would leave there every time); an instance as seen, or one of self's class when
                ** nothing was seen (`a + b`, `a.cross(b)`; not `a * k`), checked where read */
                for (int k = 1; k <= nargs; k++)
                {
                    const int r = src[k];
                    Value v = r < 0 ? *other_k : samp[r];
                    if ((v.type == VAL_INT || v.type == VAL_FLOAT) && r >= 0 && known(r) != v.type)
                        v = val_nil_bare();
                    else if (!is_instance(v) && v.type != VAL_INT && v.type != VAL_FLOAT && r >= 0 &&
                             (!oper || slot_or_sel == VM::SLOT_ADD || slot_or_sel == VM::SLOT_SUB))
                    {
                        v = samp[self_r];
                        if (v_on && !sub->shin[k].k && !(vr[r] && !real_args))
                            sub->shin[k] = shp[self_r]; /* (a guess: checked where read) */
                    }
                    sub->samp[k] = v;
                }
                sub->body = 0;
                sub->end = cf->code_count - 1;
                /* while it is translated, this frame from cb on is the method's (its exits' lists leave it) */
                const int saved = v_clobber;
                v_clobber = cb;
                const bool ok = sub->translate();
                v_clobber = saved;
                if (ok && sub->v_arg_escaped && sub->nvin)
                {
                    /* it needs an argument real: made real here, before anything of the call, then once more */
                    delete sub;
                    sub = nullptr;
                    VEnt ents[8];
                    int n = 0;
                    for (int k = 0; k <= nargs; k++)
                        if (src[k] >= 0 && vr[src[k]])
                            ents[n++] = VEnt{(int16_t)src[k], vslot[src[k]], shp[src[k]]};
                    materialize(ents, n, pc);
                    if (!oper && self_r != a)
                        e.copy16(slot(a), slot(self_r)); /* the _R form's receiver copy, now of the real one */
                    real_args = true;
                    continue;
                }
                if (ok && sub->vret_on && sub->vret_any && !sub->vret_all)
                {
                    delete sub; /* returns of both kinds: once more with every return real */
                    sub = nullptr;
                    real_ret = true;
                    continue;
                }
                if (!ok)
                {
                    delete sub;
                    sub = nullptr;
                }
                break;
            }
            if (!sub || sub->inl_call_exit || (inl && ninl_reloads == 64) || !pin((Obj *)klass) || !pin((Obj *)m))
            {
                delete sub;
                return 0;
            }
            const bool vret = sub->vret_on && sub->vret_any && sub->vret_all;
            /* with virtuals alive here (or coming out) the general call cannot follow (a frame over the area, a
            ** real result on one way and a virtual on the other): a failed check leaves */
            const bool whole = !inl && v_on && (chain_live() || vret);
            size_t outs[8];
            int nout = 0;
            /* the receiver: an instance of that class (a virtual one is) */
            if (!(v_on && vr[self_r]))
            {
                cmp_byte_imm(rDI, slot(self_r), VAL_OBJ);
                outs[nout++] = e.jcc(0x85);
                ld(rAX, rDI, val(self_r));
                cmp_byte_imm(rAX, 0, OBJ_INSTANCE);
                outs[nout++] = e.jcc(0x85);
                mov_imm(rCX, (uint64_t)(uintptr_t)klass);
                rm(0x3B, true, rCX, rAX, (int32_t)offsetof(ObjInstance, klass)); /* cmp rcx, [rax + klass] */
                outs[nout++] = e.jcc(0x85);
            }
            /* room for its frame, should it leave (the general call raises otherwise) */
            mov_imm(r8, (uint64_t)(uintptr_t)vm->current_fiber_address());
            ld(r8, r8, 0);
            /* (nested: the frames of the methods it sits in come first, inl_depth in all) */
            cmp_dword_imm(r8, (int32_t)offsetof(ObjFiber, frame_count), kMaxFrames - inl_depth);
            outs[nout++] = e.jcc(0x8D);                                        /* jge */
            lea(r10, rDI, 16 * (cb + cf->num_regs));
            rm(0x3B, true, r10, r8, (int32_t)offsetof(ObjFiber, stack_end));   /* cmp r10, stack_end */
            outs[nout++] = e.jcc(0x87);                                        /* ja */
            if (oper)
            {
                /* self and other into its frame, above this one (no strings marked: invoke_operator does not; a
                ** virtual's stale value copied too: a valid value, its object made real over it at an exit) */
                e.copy16(slot(cb), slot(self_r));
                if (other_k)
                {
                    mov_imm(r11, (uint64_t)(uintptr_t)other_k);
                    rex_rm(false, 0, r11), e.byte(0x0F), e.byte(0x10), modrm_disp(0, r11, 0); /* movups xmm0, [r11] */
                    e.byte(0x0F), e.byte(0x11), e.mem(0, slot(cb + 1));                        /* movups [rdi+], xmm0 */
                }
                else
                    e.copy16(slot(cb + 1), slot(other_r));
            }
            else
                for (int r = a + 1; r <= a + nargs; r++)
                    if (!(v_on && vr[r]))
                        share_if_string(r);
            /* its other registers None, as clear_new_regs: a frame made real at an exit holds no stale value */
            if (cb + 1 + nargs < cb + cf->num_regs)
                e.zero_xmm0();
            for (int r = cb + 1 + nargs; r < cb + cf->num_regs; r++)
                e.store_zero16(slot(r));
            lea(rDI, rDI, 16 * cb);
            const size_t off = e.len;
            e.bytes(sub->e.buf, sub->e.len);
            if (inl)
                inl_reloads[ninl_reloads++] = off + sub->inl_reload_at; /* to this method's own reload jump */
            else
                add_fix(off + sub->inl_reload_at, kJitReload, true);
            size_t done = off + sub->inl_done_at;
            inl_result = sub->ret_samp, inl_result_pc = pc; /* learn: the sample of R[a] after the call */
            if (v_on)
            {
                if (!oper)
                    v_clobber = a; /* its frame: from a on */
                if (vret)
                    v_res = a, v_res_virtual = true, v_res_slot = (int16_t)sub->vret_slot, v_res_shape = sub->vret_shape;
                else if (sub->ret_shape_seen && sub->ret_shape.k)
                    v_res = a, v_res_shape = sub->ret_shape;
            }
            if (sub->inl_allocates && inl)
                inl_allocates = true; /* the plain code it sits in checks, after the outermost method */
            else if (sub->inl_allocates)
            {
                patch_here(done);
                v_apply(); /* (the exit there sees the result, virtual or not) */
                gc_due_exit(pc + words); /* R[a] holds the result: the interpreter's safepoint after the call */
                done = e.jmp();
            }
            delete sub;
            /* a failed check: the general call that follows; inline (where that call is an exit anyway) or with
            ** virtuals, a failed check, so the hint left for this method's pc is the receiver seen now (another
            ** caller's class may have left one that never matches here) */
            for (int k = 0; k < nout; k++)
                inl || whole ? add_fix(outs[k], pc | kGuardExit, true) : patch_here(outs[k]);
            *total = whole;
            return done;
        }

        /* The node of R[c]'s module that `key` (word 3 of the CALLMOD at pc) names, when it is math.sqrt; else -1 */
        /* 0 for the builtin min, 1 for max, -1 for anything else */
        static int minmax_native(Value g)
        {
            if (!is_native(g) || as_native(g)->generic_arity != 0)
                return -1;
            return as_native(g)->fn == base_min_native() ? 0 : as_native(g)->fn == base_max_native() ? 1 : -1;
        }
        /* the CALLGLOBAL at pc is min(x, y) or max(x, y) with two floats (known or seen): 0 min, 1 max; else -1 */
        int minmax_kind(int32_t pc) const
        {
            const uint32_t i = fn->code[pc];
            if (ZEN_OP(i) != OP_CALLGLOBAL || ZEN_B(i) != 2 || ZEN_C(i) != 1)
                return -1;
            const int kind = minmax_native((*vm->globals_address())[ZEN_BX(fn->code[pc + 1])]);
            const int a = ZEN_A(i);
            for (int r = a + 1; r <= a + 2 && kind >= 0; r++)
                if ((v_on && vr[r]) || !(kflt(r) || samp[r].type == VAL_FLOAT))
                    return -1;
            return kind;
        }
        /* R[A] = min/max(R[A+1], R[A+2]) for two floats, as nat_minmax does (the first unless the second is
        ** strictly smaller / larger: a NaN keeps the first, the same bits copied), while the global is still that
        ** native. Nothing runs, so a failed check is an exit (the interpreter calls it), never the call here. */
        bool minmax_call(int a, int32_t pc, int kind)
        {
            enum { rAX = 0, rCX = 1 };
            const int32_t gi = 16 * (int32_t)ZEN_BX(fn->code[pc + 1]);
            const Value g = (*vm->globals_address())[gi / 16];
            if (!pin(g.as.obj))
                return false;
            const int32_t out = pc | kGuardExit;
            mov_imm(rAX, (uint64_t)(uintptr_t)vm->globals_address());
            ld(rAX, rAX, 0);
            cmp_byte_imm(rAX, gi, VAL_OBJ);
            add_fix(e.jcc(0x85), out, true);
            mov_imm(rCX, (uint64_t)(uintptr_t)g.as.obj);
            rm(0x3B, true, rCX, rAX, gi + 8); /* cmp rcx, [rax + val] */
            add_fix(e.jcc(0x85), out, true);
            for (int r = a + 1; r <= a + 2; r++)
                if (!kflt(r))
                {
                    e.cmp_byte(slot(r), VAL_FLOAT);
                    add_fix(e.jcc(0x85), out, true);
                }
            e.movsd_load(0, val(a + 1));
            e.movsd_load(1, val(a + 2));
            if (kind == 0)
                e.byte(0x66), e.byte(0x0F), e.byte(0x2E), e.byte(0xC1); /* ucomisd xmm0, xmm1: x > y takes y */
            else
                e.byte(0x66), e.byte(0x0F), e.byte(0x2E), e.byte(0xC8); /* ucomisd xmm1, xmm0: y > x takes y */
            const size_t keep = e.jcc(0x86);                            /* jbe (or unordered): x */
            e.byte(0x0F), e.byte(0x28), e.byte(0xC1);                   /* movaps xmm0, xmm1 */
            patch_here(keep);
            store_float(a, 0);
            inl_result = val_float(0), inl_result_pc = pc;
            pure_a = true;
            return true;
        }
        bool pure_a = false; /* the instruction wrote R[A] only and ran nothing (minmax_call) */

        /* the node of R[c] (a module, as sampled) that holds the native CALLMOD at pc names, -1 if not one */
        int32_t mod_node(int c, int32_t pc) const
        {
            const Value m = samp[c];
            if (!is_map(m) || !as_map(m)->is_module || as_map(m)->slots)
                return -1;
            const Value *kk = constant((int)(fn->code[pc + 2] & 0xFFFF));
            if (!kk || !is_string(*kk))
                return -1;
            const int32_t node = map_find_string(as_map(m), as_string(*kk));
            if (node < 0)
                return -1;
            const Value f = as_map(m)->nodes[node].value;
            return is_native(f) && as_native(f)->generic_arity == 0 ? node : -1;
        }
        int32_t sqrt_node(int c, int32_t pc) const
        {
            const int32_t node = mod_node(c, pc);
            return node >= 0 && as_native(as_map(samp[c])->nodes[node].value)->fn == math_sqrt_native() ? node : -1;
        }
        /* checks that R[c] is still the module mp and its node still holds f (outs: the jumps when not) */
        void mod_guard(int c, int32_t node, ObjMap *mp, Value f, size_t *outs, int *nout)
        {
            enum { rAX = 0, rCX = 1, rDX = 2, rDI = 7 };
            cmp_byte_imm(rDI, slot(c), VAL_OBJ);
            outs[(*nout)++] = e.jcc(0x85);
            mov_imm(rCX, (uint64_t)(uintptr_t)mp);
            rm(0x3B, true, rCX, rDI, val(c));                                  /* cmp rcx, [rdi + val(c)] */
            outs[(*nout)++] = e.jcc(0x85);
            cmp_dword_imm(rCX, (int32_t)offsetof(ObjMap, capacity), node);
            outs[(*nout)++] = e.jcc(0x8E);                                     /* jle: capacity <= node */
            ld(rAX, rCX, (int32_t)offsetof(ObjMap, nodes));
            const int32_t at = node * (int32_t)sizeof(MapNode);
            cmp_dword_imm(rAX, at + (int32_t)offsetof(MapNode, hash), -1);     /* not a deleted node */
            outs[(*nout)++] = e.jcc(0x84);
            mov_imm(rDX, (uint64_t)(uintptr_t)f.as.obj);
            rm(0x3B, true, rDX, rAX, at + (int32_t)offsetof(MapNode, value) + 8); /* cmp rdx, [rax + value] */
            outs[(*nout)++] = e.jcc(0x85);
        }

        /* R[A] = math.sqrt(R[A+1]) as sqrtsd (the native is ::sqrt of the number as a double: the same bits),
        ** while R[c] is the module seen and its node still holds that native. Returns the jump to the end, 0 when
        ** not done (the native call follows, also where a check fails). */
        size_t sqrt_call(int a, int c, int32_t pc)
        {
            enum { rAX = 0, rCX = 1, rDX = 2, rDI = 7 };
            const int32_t node = sqrt_node(c, pc);
            if (node < 0)
                return 0;
            ObjMap *mp = as_map(samp[c]);
            const Value f = mp->nodes[node].value;
            if (!pin((Obj *)mp) || !pin(f.as.obj))
                return 0;
            size_t outs[8];
            int nout = 0;
            mod_guard(c, node, mp, f, outs, &nout);
            /* a float, or an int as a double (the profiled one; else out at pc) */
            const int r = a + 1;
            if (!kint(r) && (kflt(r) || samp[r].type != VAL_INT)) /* (no sample: a float, sqrt's usual) */
            {
                if (!kflt(r))
                {
                    e.cmp_byte(slot(r), VAL_FLOAT);
                    outs[nout++] = e.jcc(0x85);
                }
                e.movsd_load(0, val(r));
            }
            else
            {
                if (!kint(r))
                {
                    e.cmp_byte(slot(r), VAL_INT);
                    outs[nout++] = e.jcc(0x85);
                }
                e.cvtsi2sd_load(0, val(r));
            }
            e.byte(0xF2), e.byte(0x0F), e.byte(0x51), e.byte(0xC0);            /* sqrtsd xmm0, xmm0 */
            store_float(a, 0);
            inl_result = val_float(0), inl_result_pc = pc;
            const size_t done = e.jmp();
            for (int k = 0; k < nout; k++)
                patch_here(outs[k]);
            return done;
        }

        /* out at `to` when a collection is due (bytes_allocated > next_gc) */
        void gc_due_exit(int32_t to)
        {
            enum { rAX = 0, rCX = 1 };
            GC &gc = vm->get_gc();
            mov_imm(rAX, (uint64_t)(uintptr_t)&gc.bytes_allocated);
            ld(rAX, rAX, 0);
            mov_imm(rCX, (uint64_t)(uintptr_t)&gc.next_gc);
            rm(0x3B, true, rAX, rCX, 0);                                       /* cmp rax, [rcx] */
            add_fix(e.jcc(0x87), to, true);                                    /* ja */
        }

        /* the ends of a method translated in inline mode (see inl) */
        void inline_tails()
        {
            enum { rAX = 0, rCX = 1, rDX = 2, rSI = 6, rDI = 7, r8 = 8, r9 = 9, r11 = 11 };
            /* ret_tail: xmm0 = the value; rdi back to the caller's frame, the value to R[inl_a] */
            for (int k = 0; k < ninl_rets; k++)
                patch_here(inl_rets[k]);
            lea(rDI, rDI, -16 * inl_cb);
            if (!(vret_on && vret_any && vret_all))
                e.byte(0x0F), e.byte(0x11), e.mem(0, slot(inl_a));             /* movups [rdi + slot(a)], xmm0 */
            inl_done_at = e.jmp();
            /* exit_tail: eax = the method's pc and flags. Its frame as the interpreter's call would have pushed it,
            ** the caller's ip after the call; jit_unfinished gives it that pc (and counts a failed check) */
            for (int k = 0; k < ninl_exits; k++)
                patch_here(inl_exits[k]);
            e.byte(0x41), e.byte(0x89), e.byte(0xC1);                          /* mov r9d, eax */
            mov_imm(r8, (uint64_t)(uintptr_t)vm->current_fiber_address());
            ld(r8, r8, 0);
            rm(0x8B, false, rAX, r8, (int32_t)offsetof(ObjFiber, frame_count)); /* mov eax, frame_count */
            e.byte(0x6B), e.byte(0xC0), e.byte((uint8_t)sizeof(CallFrame));    /* imul eax, eax, sizeof */
            ld(r11, r8, (int32_t)offsetof(ObjFiber, frames));
            e.byte(0x49), e.byte(0x01), e.byte(0xC3);                          /* add r11, rax */
            /* nested: the frames of the methods this one sits in first, outermost first, each stopped after its
            ** call; their bases below rdi by the callee base of each one inside */
            const Translator *chain[kMaxInlineDepth];
            int nchain = 0;
            for (const Translator *t = this; t && t->inl && nchain < kMaxInlineDepth; t = t->inl_parent)
                chain[nchain++] = t;
            int32_t below = 0; /* rdi - the base of chain[i] */
            for (int k = 0; k < nchain - 1; k++)
                below += 16 * chain[k]->inl_cb;
            for (int i = nchain - 1; i >= 0; i--)
            {
                const Translator *t = chain[i];
                mov_imm(rAX, (uint64_t)(uintptr_t)&t->inl_caller->code[t->inl_resume]);
                st(r11, (int32_t)offsetof(CallFrame, ip) - (int32_t)sizeof(CallFrame), rAX);
                mov_imm(rCX, (uint64_t)(uintptr_t)t->inl_closure);
                st(r11, (int32_t)offsetof(CallFrame, closure), rCX);
                ld(rAX, rCX, (int32_t)offsetof(ObjClosure, upvalues));
                st(r11, (int32_t)offsetof(CallFrame, upvalues), rAX);
                ld(rDX, rCX, (int32_t)offsetof(ObjClosure, func));
                st(r11, (int32_t)offsetof(CallFrame, func), rDX);
                ld(rAX, rDX, (int32_t)offsetof(ObjFunc, constants));
                st(r11, (int32_t)offsetof(CallFrame, constants), rAX);
                ld(rAX, rDX, (int32_t)offsetof(ObjFunc, code));
                st(r11, (int32_t)offsetof(CallFrame, ip), rAX);
                lea(rAX, rDI, -below);
                st(r11, (int32_t)offsetof(CallFrame, base), rAX);
                st_imm32(r11, (int32_t)offsetof(CallFrame, ret_reg), t->inl_a, false);
                st_imm32(r11, (int32_t)offsetof(CallFrame, ret_count), 1, false);
                inc_dword(r8, (int32_t)offsetof(ObjFiber, frame_count));
                if (i > 0)
                {
                    lea(r11, r11, (int32_t)sizeof(CallFrame));
                    below -= 16 * chain[i - 1]->inl_cb;
                }
            }
            lea(rAX, rDI, 16 * fn->num_regs);
            st(r8, (int32_t)offsetof(ObjFiber, stack_top), rAX);
            push(rDI);                                                         /* rsp 16-aligned for the call */
            e.byte(0x44), e.byte(0x89), e.byte(0xCE);                          /* mov esi, r9d */
            mov_imm(rDX, (uint64_t)(uintptr_t)owner);
            mov_imm(rDI, (uint64_t)(uintptr_t)vm);
            mov_imm(rAX, (uint64_t)(uintptr_t)&jit_inline_exit);
            e.byte(0xFF), e.byte(0xD0);                                        /* call rax */
            pop(rDI);
            for (int k = 0; k < ninl_reloads; k++)
                patch_here(inl_reloads[k]); /* the exits of methods nested in this one end here too */
            inl_reload_at = e.jmp();                                          /* the caller's exit with kJitReload */
        }

        /* rax = &the __init__ slot of the class in G[Bx of word 2], the checks of VM::jit_construct on the way */
        void class_init_slot(int32_t pc, size_t *outs, int *nout, int isel)
        {
            enum { rAX = 0, rCX = 1, rSI = 6 };
            mov_imm(rAX, (uint64_t)(uintptr_t)vm->globals_address());
            ld(rAX, rAX, 0);
            lea(rAX, rAX, 16 * (int32_t)ZEN_BX(fn->code[pc + 1]));
            cmp_byte_imm(rAX, 0, VAL_OBJ);
            outs[(*nout)++] = e.jcc(0x85);
            ld(rSI, rAX, 8);
            cmp_byte_imm(rSI, 0, OBJ_CLASS);
            outs[(*nout)++] = e.jcc(0x85);
            cmp_byte_imm(rSI, (int32_t)offsetof(ObjClass, constructable), 0);
            outs[(*nout)++] = e.jcc(0x84);
            mov_rr(rCX, rSI);
            const size_t walk = e.len;                                         /* no native_ctor up the parents */
            rm(0x83, true, 7, rCX, (int32_t)offsetof(ObjClass, native_ctor));  /* cmp qword [rcx+ctor], 0 */
            e.byte(0);
            outs[(*nout)++] = e.jcc(0x85);
            ld(rCX, rCX, (int32_t)offsetof(ObjClass, parent));
            e.byte(0x48), e.byte(0x85), e.byte(0xC9);                          /* test rcx, rcx */
            e.byte(0x0F), e.byte(0x85), e.u32((uint32_t)((int32_t)walk - (int32_t)(e.len + 4))); /* jnz walk */
            cmp_dword_imm(rSI, (int32_t)offsetof(ObjClass, vtable_size), isel);
            outs[(*nout)++] = e.jcc(0x8E);                                     /* jle: size <= sel */
            ld(rAX, rSI, (int32_t)offsetof(ObjClass, vtable));
            lea(rAX, rAX, 16 * isel);
        }

        /* R[A] = nat(R[A+1..A+B]) for CALLGLOBAL (2 words) while G[Bx] is still that native (pinned), else the
        ** general helper (native_call) */
        void direct_native(int a, int nargs, int32_t pc, ObjNative *nat)
        {
            enum { rAX = 0, rCX = 1 };
            calls_out = true;
            fuse_reads(pc);
            const int32_t gs = 16 * (int32_t)ZEN_BX(fn->code[pc + 1]);
            mov_imm(rAX, (uint64_t)(uintptr_t)vm->globals_address());
            ld(rAX, rAX, 0);
            e.byte(0x80), e.byte(0xB8), e.u32((uint32_t)gs), e.byte(VAL_OBJ);   /* cmp byte [rax+gs], VAL_OBJ */
            const size_t other1 = e.jcc(0x85);
            mov_imm(rCX, (uint64_t)(uintptr_t)nat);
            rm(0x39, true, rCX, rAX, gs + 8);                                   /* cmp [rax+gs+8], rcx */
            const size_t other2 = e.jcc(0x85);
            e.store_imm32(slot(a), VAL_OBJ);                                    /* R[A] = the native */
            st(7, val(a), rCX);
            native_body(a, nargs, pc, 2, nat, nullptr);
            const size_t done = e.jmp();
            patch_here(other1);
            patch_here(other2);
            native_call((const void *)&call_global_thunk, pc, 2, pc + 2, nullptr);
            patch_here(done);
        }
        /* The call itself, as VM::jit_call_global / jit_call_mod make it once they found the native: string
        ** arguments marked shared, the top frame's ip at pc + 2 (an error names this line), nat->fn through
        ** native_direct; one result copied here, any other count by the VM (jit_native_results, or jit_mod_results
        ** for a module's native: key); raised: out with kJitErrorExit at pc + 2; a collection due: out at the next
        ** instruction, pc + words */
        void native_body(int a, int nargs, int32_t pc, int words, ObjNative *nat, ObjString *key)
        {
            enum { rAX = 0, rCX = 1, rDX = 2, rSI = 6, rDI = 7, r8 = 8 };
            for (int k = 0; k < nargs; k++)
                share_if_string(a + 1 + k);
            mov_imm(r8, (uint64_t)(uintptr_t)vm->current_fiber_address());
            ld(r8, r8, 0);
            rm(0x8B, false, rAX, r8, (int32_t)offsetof(ObjFiber, frame_count)); /* mov eax, frame_count */
            e.byte(0x6B), e.byte(0xC0), e.byte((uint8_t)sizeof(CallFrame));    /* imul eax, eax, sizeof */
            ld(rCX, r8, (int32_t)offsetof(ObjFiber, frames));
            e.byte(0x48), e.byte(0x01), e.byte(0xC1);                          /* add rcx, rax */
            mov_imm(rAX, (uint64_t)(uintptr_t)&fn->code[pc + 2]);
            st(rCX, (int32_t)offsetof(CallFrame, ip) - (int32_t)sizeof(CallFrame), rAX);
            e.byte(0x57);                                                      /* push rdi: rsp 16-aligned */
            lea(rSI, rDI, slot(a + 1));
            mov_imm(rDI, (uint64_t)(uintptr_t)vm);
            mov_imm(rDX, (uint64_t)(uint32_t)nargs);
            mov_imm(rCX, (uint64_t)(uintptr_t)nat);
            mov_imm(rAX, (uint64_t)(uintptr_t)((nat->flags & ZEN_NATIVE_GC_SAFE) ? &native_direct<false>
                                                                                  : &native_direct<true>));
            e.byte(0xFF), e.byte(0xD0);                                        /* call rax */
            e.byte(0x5F);                                                      /* pop rdi */
            e.byte(0x83), e.byte(0xF8), e.byte(1);                             /* cmp eax, 1 */
            const size_t not_one = e.jcc(0x85);
            e.copy16(slot(a), slot(a + 1));
            const size_t over = e.jmp();
            patch_here(not_one);
            e.byte(0x3D), e.u32((uint32_t)kNativeRaised);                      /* cmp eax, kNativeRaised */
            add_fix(e.jcc(0x84), (pc + 2) | kJitErrorExit, true);
            e.byte(0x57);                                                      /* push rdi */
            e.byte(0x89), e.byte(0xC2);                                        /* mov edx, eax */
            lea(rSI, rDI, slot(a));
            mov_imm(rDI, (uint64_t)(uintptr_t)vm);
            if (key)
                mov_imm(rCX, (uint64_t)(uintptr_t)key);
            mov_imm(rAX, (uint64_t)(uintptr_t)(key ? (const void *)&mod_results_thunk : (const void *)&native_results_thunk));
            e.byte(0xFF), e.byte(0xD0);                                        /* call rax */
            e.byte(0x5F);                                                      /* pop rdi */
            if (key)
            {
                e.byte(0x85), e.byte(0xC0);                                    /* test eax, eax */
                add_fix(e.jcc(0x85), (pc + 2) | kJitErrorExit, true);
            }
            patch_here(over);
            all_dirty(); /* (R[] may have changed, the xmm registers are lost) */
            gc_due_exit(pc + words);
        }
        /* R[A] = R[C].<K name>(R[A+1..A+B]) for CALLMOD (3 words) while R[C] is the module seen and its node still
        ** holds that native (both pinned): native_body. Returns the jump to the end, 0 when not done (the native
        ** call follows, also where a check fails). */
        size_t direct_mod(int a, int nargs, int c, int32_t pc)
        {
            const int32_t node = mod_node(c, pc);
            if (node < 0 || inl)
                return 0;
            ObjMap *mp = as_map(samp[c]);
            const Value f = mp->nodes[node].value;
            const int cap = as_native(f)->flags >> 8;
            if ((cap != 0 && nargs >= cap) || !pin((Obj *)mp) || !pin(f.as.obj))
                return 0;
            calls_out = true;
            fuse_reads(pc);
            size_t outs[6];
            int nout = 0;
            mod_guard(c, node, mp, f, outs, &nout);
            native_body(a, nargs, pc, 3, as_native(f), as_string(*constant((int)(fn->code[pc + 2] & 0xFFFF))));
            const size_t done = e.jmp();
            for (int k = 0; k < nout; k++)
                patch_here(outs[k]);
            return done;
        }

        /* A native call through a helper: helper(vm, R, &code[pc] [, K]). Its answer (JitCall): done, on to the
        ** next instruction; not a native, out at pc (nothing done); raised, out with kJitErrorExit at err_pc (the
        ** ip the helper saved); a collection due, out at the next instruction, pc + words (the call is done). */
        void native_call(const void *helper, int32_t pc, int words, int32_t err_pc, const Value *K)
        {
            calls_out = true;
            if (inl)
            {
                /* the method's frame first (the helper reads the top frame, an error needs it): out, the interpreter
                ** runs this instruction */
                add_fix(e.jmp(), pc, true);
                all_dirty();
                return;
            }
            fuse_reads(pc);
            e.byte(0x57);                                        /* push rdi: rsp is 16-aligned for the call */
            e.byte(0x48), e.byte(0x89), e.byte(0xFE);            /* mov rsi, rdi */
            e.byte(0x48), e.byte(0xBF), e.u64((uint64_t)(uintptr_t)vm);              /* mov rdi, vm */
            e.byte(0x48), e.byte(0xBA), e.u64((uint64_t)(uintptr_t)&fn->code[pc]);   /* mov rdx, at */
            if (K)
                e.byte(0x48), e.byte(0xB9), e.u64((uint64_t)(uintptr_t)K);           /* mov rcx, K */
            e.mov_imm64(RAX, (int64_t)(uintptr_t)helper);
            e.byte(0xFF), e.byte(0xD0);                          /* call rax */
            e.byte(0x5F);                                        /* pop rdi */
            e.byte(0x85), e.byte(0xC0);                          /* test eax, eax */
            const size_t done = e.jcc(0x84);
            e.byte(0x83), e.byte(0xF8), e.byte(JIT_CALL_NOT);   /* cmp eax, 1 */
            add_fix(e.jcc(0x84), pc | kGuardExit, true);
            e.byte(0x83), e.byte(0xF8), e.byte(JIT_CALL_ERROR); /* cmp eax, 2 */
            add_fix(e.jcc(0x84), err_pc | kJitErrorExit, true);
            e.byte(0x83), e.byte(0xF8), e.byte(JIT_CALL_PUSHED); /* cmp eax, 4 */
            add_fix(e.jcc(0x84), kJitReload, true);
            add_fix(e.jmp(), pc + words, true);
            e.patch32(done, (uint32_t)((int32_t)e.len - (int32_t)(done + 4)));
            all_dirty(); /* (R[] may have changed, the xmm registers are lost) */
        }
        /* The registers the instruction at pc reads, each written again as one 16-byte store before a helper (C)
        ** reads it: this code writes a register's type and payload apart, and C reads a Value as 16 bytes, which
        ** cannot be served from two smaller writes (store forwarding fails: the read waits for the cache) */
        void fuse_reads(int32_t pc)
        {
            uint64_t rd[4] = {0, 0, 0, 0};
            int32_t succ[4];
            int ns = 0;
            if (!flow(pc, rd, succ, &ns))
                return;
            int n = 0;
            for (int r = 0; r < fn->num_regs && r < 256; r++)
                n += (int)((rd[r >> 6] >> (r & 63)) & 1);
            if (n > 6)
                return; /* (a range: not worth it) */
            for (int r = 0; r < fn->num_regs && r < 256; r++)
                if ((rd[r >> 6] >> (r & 63)) & 1)
                {
                    e.movups_load(0, slot(r));
                    e.byte(0x0F), e.byte(0x11), e.mem(0, slot(r)); /* movups [rdi + slot], xmm0 */
                }
        }
        void all_dirty()
        {
            for (int k = 0; k < ncache; k++)
                e.dirty[cache_r[k]] = 1;
        }

        /* one instruction at pc; returns its words, 0 when it cannot be compiled */
        int instruction(int32_t pc)
        {
            const uint32_t i = fn->code[pc];
            const int a = ZEN_A(i), b = ZEN_B(i), c = ZEN_C(i);
            const OpCode op = (OpCode)ZEN_OP(i);
            int64_t k;
            switch (op)
            {
            case OP_LOADI:
                e.store_imm32(slot(a), VAL_INT);
                e.store_imm32(val(a), ZEN_SBX(i));
                return 1;
            case OP_MOVE:
                if (v_on && a != b && (vr[b] || shp[b].k))
                {
                    v_res = a, v_res_virtual = vr[b], v_res_slot = vslot[b], v_res_shape = shp[b];
                    if (vr[b])
                        return 1; /* the same object: nothing to copy */
                }
                if (a != b)
                {
                    const int kb = known(b);
                    e.copy16(slot(a), slot(b));
                    if (kb >= 0)
                        e.wt[a] = (uint8_t)(kb + 1); /* the same type as R[B] */
                }
                return 1;

            /* R[A] = R[B] op R[C], ints wrap (the interpreter computes in uint64) */
            case OP_ADD:
            case OP_ADD_AUG:
            case OP_SUB:
            case OP_SUB_AUG:
            case OP_MUL:
            case OP_BAND:
            case OP_BAND_AUG:
            case OP_BOR:
            case OP_BOR_AUG:
            case OP_BXOR:
            case OP_BXOR_AUG:
                if ((op == OP_ADD || op == OP_ADD_AUG) && is_string(samp[b]) && is_string(samp[c]) &&
                    (known(b) < 0 || known(b) == VAL_OBJ) && (known(c) < 0 || known(c) == VAL_OBJ))
                {
                    native_call((const void *)&op_thunk, pc, 1, pc, nullptr); /* two strings */
                    calls_out = false; /* (VM::jit_op runs no script code: R[A] alone changes) */
                    return 1;
                }
                binop(op, a, b, c, pc);
                return 1;
            /* R[A].append(R[B]) of the compiler's list building: in place while there is room and no object (an
            ** object needs the GC's write barrier), else the helper */
            case OP_APPEND:
            {
                e.load(RCX, val(a));
                e.byte(0x48), e.byte(0x8B), e.byte(0x41), e.byte((uint8_t)offsetof(ObjArray, end));     /* mov rax, [rcx+end] */
                e.byte(0x48), e.byte(0x3B), e.byte(0x41), e.byte((uint8_t)offsetof(ObjArray, cap_end)); /* cmp rax, [rcx+cap_end] */
                const size_t full = e.jcc(0x84);
                e.cmp_byte(slot(b), VAL_OBJ);
                const size_t obj = e.jcc(0x84);
                e.byte(0x0F), e.byte(0x10), e.byte(0x87), e.u32((uint32_t)slot(b));                      /* movups xmm0, [rdi+slot] */
                e.byte(0x0F), e.byte(0x11), e.byte(0x00);                                                /* movups [rax], xmm0 */
                e.byte(0x48), e.byte(0x83), e.byte(0xC0), e.byte(16);                                    /* add rax, 16 */
                e.byte(0x48), e.byte(0x89), e.byte(0x41), e.byte((uint8_t)offsetof(ObjArray, end));     /* mov [rcx+end], rax */
                const size_t done = e.jmp();
                patch_here(full);
                patch_here(obj);
                native_call((const void *)&op_thunk, pc, 1, pc, nullptr);
                calls_out = false;
                patch_here(done);
                return 1;
            }

            /* R[A] = R[B] op imm8 */
            case OP_ADDI:
            case OP_SUBI:
                num_arith(op == OP_ADDI ? 0x01 : 0x29, op == OP_ADDI ? 0x58 : 0x5C, a, oreg(b), oimm((int8_t)c), pc);
                return 1;
            case OP_MULI: /* 2 words: the second is the generic fallback, never run here */
                num_arith(0, 0x59, a, oreg(b), oimm((int8_t)c), pc);
                return 2;

            /* R[A] = R[B] op K[C], the constant read now (the pool never changes) */
            case OP_ADDK:
            case OP_SUBK:
            case OP_MULK:
            case OP_RSUBK:
            {
                const Value *kv = constant(c);
                if (kv && isinst(b) && konst_operator(a, b, kv, pc))
                    return 2;
                if (!kv || (kv->type != VAL_INT && kv->type != VAL_FLOAT))
                    return 0;
                if (op == OP_RSUBK) /* K - R[B] */
                {
                    num_arith(0x29, 0x5C, a, okonst(kv), oreg(b), pc);
                    return 2;
                }
                /* the interpreter: two ints in int64, a float on either side in doubles */
                num_arith(op == OP_MULK ? 0 : op == OP_SUBK ? 0x29 : 0x01, op == OP_MULK ? 0x59 : op == OP_SUBK ? 0x5C : 0x58,
                          a, oreg(b), okonst(kv), pc);
                return 2;
            }
            case OP_MODK:
                if (!constant_int(c, &k) || k == 0)
                    return 0;
                modulo(a, b, k, pc);
                return 2;
            case OP_MODI: /* 2 words, the divisor an imm8 */
                if ((int8_t)c == 0)
                    return 0;
                modulo(a, b, (int8_t)c, pc);
                return 2;

            /* R[A] = R[B] / R[C], always a float; a zero (or NaN) divisor leaves here (the interpreter raises) */
            case OP_DIV:
                if (operator_call(op, a, b, c, nullptr, pc, pc + 1))
                    return 1;
                float_load_any(0, oreg(b), pc);
                float_load_any(1, oreg(c), pc);
                e.xorpd(2, 2);
                e.ucomisd(1, 2);
                add_fix(e.jcc(0x84), pc | kGuardExit, true); /* je: zero, or unordered */
                e.sse(0x5E, 0, 1);
                store_float(a, 0);
                return 1;
            /* R[A] = R[B] / K[C] in doubles; the interpreter checks no zero here (a zero constant gives inf) */
            case OP_DIVK:
            {
                const Value *kv = constant(c);
                if (kv && isinst(b) && konst_operator(a, b, kv, pc))
                    return 2;
                if (!kv || (kv->type != VAL_INT && kv->type != VAL_FLOAT))
                    return 0;
                float_load_any(0, oreg(b), pc);
                fload_k(1, kv);
                e.sse(0x5E, 0, 1);
                store_float(a, 0);
                return 2;
            }
            case OP_NEG:
                if (isinst(b))
                {
                    native_call((const void *)&op_thunk, pc, 1, pc, nullptr); /* its __neg__ */
                    return 1;
                }
                if (isf(b))
                {
                    guard_float(b, pc);
                    ld_int(RAX, b);
                    e.byte(0x48), e.byte(0x0F), e.byte(0xBA), e.byte(0xF8), e.byte(63); /* btc rax, 63: the sign */
                    if (kflt(a))
                        e.wt[a] = VAL_FLOAT + 1;
                    else
                        e.store_imm32(slot(a), VAL_FLOAT);
                    st_payload(a, RAX);
                    return 1;
                }
                guard_int(b, pc);
                ld_int(RAX, b);
                e.byte(0x48), e.byte(0xF7), e.byte(0xD8); /* neg rax */
                store_int(a);
                return 1;

            /* R[A] = K[Bx]: the 16 bytes of the constant, read from the pool (it lives as long as fn) */
            case OP_LOADK:
                if (ZEN_BX(i) >= fn->const_count)
                    return 0;
                e.mov_imm64(RAX, (int64_t)(uintptr_t)&fn->constants[ZEN_BX(i)]);
                e.copy16_from_rax(slot(a));
                e.wt[a] = (uint8_t)(fn->constants[ZEN_BX(i)].type + 1);
                return 1;

            /* R[A] = bool(R[B] op R[C]) for two ints */
            case OP_LT:
            case OP_LE:
            case OP_EQ:
                if (isf(b) || isf(c))
                {
                    float_load_exact(0, b, pc);
                    float_load_exact(1, c, pc);
                    e.ucomisd(1, 0);                          /* flags of c - b */
                    if (op == OP_EQ)
                    {
                        e.setcc_eax(0x94);                                 /* sete */
                        e.byte(0x0F), e.byte(0x9B), e.byte(0xC1);         /* setnp cl: NaN is unequal */
                        e.byte(0x0F), e.byte(0xB6), e.byte(0xC9);         /* movzx ecx, cl */
                        e.byte(0x21), e.byte(0xC8);                       /* and eax, ecx */
                    }
                    else
                        e.setcc_eax(op == OP_LT ? 0x97 : 0x93);   /* seta: b < c; setae: b <= c (NaN: false) */
                    e.store_imm32(slot(a), VAL_BOOL);
                    e.store(val(a), RAX);
                    return 1;
                }
                guard_int(b, pc);
                guard_int(c, pc);
                ld_int(RAX, b);
                cmp_rax_reg(c);
                e.setcc_eax(op == OP_LT ? 0x9C : op == OP_LE ? 0x9E : 0x94); /* setl / setle / sete */
                if (known(a) != VAL_BOOL)
                    e.store_imm32(slot(a), VAL_BOOL);
                else
                    e.wt[a] = VAL_BOOL + 1;
                st_payload(a, RAX);
                return 1;

            /* R[A] = R[B][R[C]] for a list and an int; anything else (a dict, a string, out of range: the
            ** interpreter raises) leaves at this instruction */
            case OP_GETINDEX:
            {
                const int32_t out = pc | kGuardExit;
                e.cmp_byte(slot(b), VAL_OBJ);
                add_fix(e.jcc(0x85), out, true);
                guard_int(c, pc);
                e.load(RAX, val(b));                                /* rax = the object */
                e.byte(0x80), e.byte(0x38), e.byte(OBJ_ARRAY);      /* cmp byte [rax], OBJ_ARRAY */
                add_fix(e.jcc(0x85), out, true);
                ld_int(RCX, c);                                     /* rcx = index */
                e.byte(0x48), e.byte(0x8B), e.byte(0x50), e.byte((uint8_t)offsetof(ObjArray, end));  /* mov rdx, [rax+end] */
                e.byte(0x48), e.byte(0x8B), e.byte(0x40), e.byte((uint8_t)offsetof(ObjArray, data)); /* mov rax, [rax+data] */
                e.byte(0x48), e.byte(0x29), e.byte(0xC2);           /* sub rdx, rax */
                e.byte(0x48), e.byte(0xC1), e.byte(0xFA), e.byte(4); /* sar rdx, 4: the count */
                e.byte(0x48), e.byte(0x85), e.byte(0xC9);           /* test rcx, rcx */
                e.byte(0x79), e.byte(3);                            /* jns: not negative */
                e.byte(0x48), e.byte(0x01), e.byte(0xD1);           /* add rcx, rdx: xs[-1] is the last */
                e.byte(0x48), e.byte(0x39), e.byte(0xD1);           /* cmp rcx, rdx */
                add_fix(e.jcc(0x83), out, true);                    /* jae: out of range (or still negative) */
                e.byte(0x48), e.byte(0xC1), e.byte(0xE1), e.byte(4); /* shl rcx, 4 */
                e.byte(0x48), e.byte(0x01), e.byte(0xC8);           /* add rax, rcx */
                e.copy16_from_rax(slot(a));
                return 1;
            }

            /* if !(cond): pc += sBx of the next word; the jump lands at pc + 2 + sBx */
            case OP_LTJMPIFNOT:
            case OP_LEJMPIFNOT:
            case OP_EQJMPIFNOT:
            case OP_NEJMPIFNOT:
            {
                const int32_t to = pc + 2 + ZEN_SBX(fn->code[pc + 1]);
                if (isf(b) || isf(c))
                {
                    float_load_exact(0, b, pc);
                    float_load_exact(1, c, pc);
                    if (op == OP_LTJMPIFNOT || op == OP_LEJMPIFNOT)
                    {
                        fjump_unless_less(0, 1, op == OP_LEJMPIFNOT, to);
                        return 2;
                    }
                    /* == of two floats: unordered (NaN) is unequal; ucomisd sets ZF and PF then */
                    e.ucomisd(0, 1);
                    if (op == OP_EQJMPIFNOT)
                    {
                        branch(0x85, to); /* jne: unequal */
                        branch(0x8A, to); /* jp: NaN */
                    }
                    else
                    {
                        e.byte(0x7A), e.byte(6); /* jp over the je (6 bytes): NaN is not equal, no jump */
                        branch(0x84, to);        /* je */
                    }
                    return 2;
                }
                if ((op == OP_EQJMPIFNOT || op == OP_NEJMPIFNOT) && samp[b].type == VAL_BOOL &&
                    samp[c].type == VAL_BOOL)
                {
                    /* two bools (`(a < b) != (c < d)`) */
                    e.cmp_byte(slot(b), VAL_BOOL);
                    add_fix(e.jcc(0x85), pc | kGuardExit, true);
                    e.cmp_byte(slot(c), VAL_BOOL);
                    add_fix(e.jcc(0x85), pc | kGuardExit, true);
                    e.byte(0x0F), e.byte(0xB6), e.byte(0x87), e.u32((uint32_t)val(b));  /* movzx eax, byte */
                    e.byte(0x3A), e.byte(0x87), e.u32((uint32_t)val(c));                /* cmp al, byte */
                    branch(op == OP_EQJMPIFNOT ? 0x85 : 0x84, to);
                    return 2;
                }
                guard_int(b, pc);
                guard_int(c, pc);
                ld_int(RAX, b);
                cmp_rax_reg(c); /* cmp rax, R[C] */
                const uint8_t cc = op == OP_LTJMPIFNOT ? 0x8D   /* !(b < c): jge */
                                 : op == OP_LEJMPIFNOT ? 0x8F   /* !(b <= c): jg */
                                 : op == OP_EQJMPIFNOT ? 0x85   /* jne */
                                                       : 0x84; /* je */
                branch(cc, to);
                return 2;
            }
            case OP_LTKJMPIFNOT:
            case OP_LEKJMPIFNOT:
            case OP_GTKJMPIFNOT:
            case OP_GEKJMPIFNOT:
            {
                const int32_t to = pc + 2 + ZEN_SBX(fn->code[pc + 1]);
                const Value *kv = constant(c);
                if (!kv || (kv->type != VAL_INT && kv->type != VAL_FLOAT))
                    return 0;
                /* in doubles: a float constant, or an int one a double holds exactly (then the interpreter's exact
                ** int/float comparison is the double one) */
                const bool k_double = kv->type == VAL_FLOAT || exact_double(kv->as.integer);
                auto float_path = [&]() {
                    float_load_exact(0, b, pc);
                    fload_k(1, kv);
                    const bool k_left = op == OP_GTKJMPIFNOT || op == OP_GEKJMPIFNOT;
                    const bool le = op == OP_LEKJMPIFNOT || op == OP_GEKJMPIFNOT;
                    fjump_unless_less(k_left ? 1 : 0, k_left ? 0 : 1, le, to);
                };
                if (kv->type == VAL_FLOAT || (isf(b) && k_double))
                {
                    float_path();
                    return 2;
                }
                /* an int constant: two ints first, a float x after it */
                const bool ki = kint(b);
                size_t not_int = 0;
                if (!ki)
                    e.cmp_byte(slot(b), VAL_INT), not_int = e.jcc(0x85);
                ld_int(RAX, b);
                e.mov_imm64(RCX, kv->as.integer);
                e.op_rax_rcx(0x39); /* cmp rax, rcx: flags of x - k */
                const uint8_t cc = op == OP_LTKJMPIFNOT ? 0x8D   /* !(x < k): jge */
                                 : op == OP_LEKJMPIFNOT ? 0x8F   /* !(x <= k): jg */
                                 : op == OP_GTKJMPIFNOT ? 0x8E   /* !(k < x): jle */
                                                        : 0x8C; /* !(k <= x): jl */
                branch(cc, to);
                if (ki)
                    return 2;
                const size_t over = e.jmp();
                patch_here(not_int);
                if (k_double)
                    float_path();
                else
                    add_fix(e.jmp(), pc | kGuardExit, true);
                patch_here(over);
                return 2;
            }
            case OP_LTIJMPIFNOT:
            case OP_LEIJMPIFNOT:
            case OP_GTIJMPIFNOT:
            case OP_GEIJMPIFNOT:
            case OP_EQIJMPIFNOT:
            case OP_NEIJMPIFNOT:
            {
                const int32_t to = pc + 2 + ZEN_SBX(fn->code[pc + 1]);
                /* x against the imm8 in doubles (an int x too: exact up to 2^53, else it leaves) */
                auto float_path = [&]() {
                    float_load_exact(0, b, pc);
                    fload_imm(1, (int8_t)c);
                    if (op == OP_EQIJMPIFNOT || op == OP_NEIJMPIFNOT)
                    {
                        e.ucomisd(0, 1);
                        if (op == OP_EQIJMPIFNOT)
                        {
                            branch(0x85, to); /* jne */
                            branch(0x8A, to); /* jp: NaN is unequal */
                        }
                        else
                        {
                            e.byte(0x7A), e.byte(6); /* jp over the je: NaN is not equal, no jump */
                            branch(0x84, to);
                        }
                        return;
                    }
                    const bool imm_left = op == OP_GTIJMPIFNOT || op == OP_GEIJMPIFNOT;
                    const bool le = op == OP_LEIJMPIFNOT || op == OP_GEIJMPIFNOT;
                    fjump_unless_less(imm_left ? 1 : 0, imm_left ? 0 : 1, le, to);
                };
                if (isf(b))
                {
                    float_path();
                    return 2;
                }
                /* the int path the profile saw, a float after it */
                const bool ki = kint(b);
                size_t not_int = 0;
                if (!ki)
                    e.cmp_byte(slot(b), VAL_INT), not_int = e.jcc(0x85);
                ld_int(RAX, b);
                e.op_rax_imm8(7, (int8_t)c); /* cmp rax, imm8 */
                const uint8_t cc = op == OP_LTIJMPIFNOT ? 0x8D
                                 : op == OP_LEIJMPIFNOT ? 0x8F
                                 : op == OP_GTIJMPIFNOT ? 0x8E
                                 : op == OP_GEIJMPIFNOT ? 0x8C
                                 : op == OP_EQIJMPIFNOT ? 0x85
                                                        : 0x84;
                branch(cc, to);
                if (ki)
                    return 2;
                const size_t over = e.jmp();
                patch_here(not_int);
                float_path();
                patch_here(over);
                return 2;
            }
            case OP_LOADNIL:
                e.store_imm32(slot(a), 0); /* val_nil(): all zero */
                e.store_imm32(val(a), 0);
                return 1;
            case OP_JMP:
                branch(0, pc + 1 + ZEN_SBX(i));
                return 1;

            /* R[A] = R[B].fields[C] of a script instance (a struct or anything else leaves here) */
            case OP_GETFIELD_IDX:
                if (v_on && vr[b])
                    vget(a, b, c);
                else
                    getfield(a, b, c, pc);
                return 1;

            /* word 1 R[A] = R[B].fields[C], word 2 a whole MUL / SUB the interpreter can run alone: a failed check
            ** in it leaves at pc + 1 (with the field already loaded, as the interpreter does) */
            case OP_GETFIELD_MUL:
            case OP_GETFIELD_SUB:
            {
                const uint32_t i2 = fn->code[pc + 1];
                const OpCode op2 = (OpCode)ZEN_OP(i2);
                if (op2 != OP_MUL && op2 != OP_SUB)
                    return 0;
                const Value fs = fsamp(b, c);
                if (v_on && vr[b])
                    vget(a, b, c);
                else
                    getfield(a, b, c, pc);
                /* word 2 is specialized on the field just read (learn runs after the whole instruction) */
                samp[a] = fs;
                if (v_on && vr[b] && shp[b].ft[c])
                {
                    /* the field's type is known: word 2 may count on it */
                    kt[a] = shp[b].ft[c];
                    e.wt[a] = 0;
                }
                binop(op2, ZEN_A(i2), ZEN_B(i2), ZEN_C(i2), pc + 1);
                return 2;
            }

            /* R[A] = globals[Bx], as the interpreter: a string gets OBJ_FLAG_SHARED (not by the AUG read, whose
            ** register only feeds the store back: `g += x` may append in place); an undefined global leaves here
            ** (the interpreter raises) */
            case OP_GETGLOBAL:
            case OP_GETGLOBAL_AUG:
            {
                e.mov_imm64(RAX, (int64_t)(uintptr_t)vm->globals_address());
                e.byte(0x48), e.byte(0x8B), e.byte(0x00);                   /* mov rax, [rax]: the array now */
                e.byte(0x48), e.byte(0x05), e.u32((uint32_t)(16 * ZEN_BX(i))); /* add rax, 16*Bx */
                e.byte(0x80), e.byte(0x38), e.byte(VAL_NIL);                /* cmp byte [rax], VAL_NIL */
                const size_t not_nil = e.jcc(0x85);
                e.byte(0x48), e.byte(0xB9), e.u64((uint64_t)val_undefined_global().as.integer); /* mov rcx, mark */
                e.byte(0x48), e.byte(0x39), e.byte(0x48), e.byte(8);        /* cmp [rax+8], rcx */
                add_fix(e.jcc(0x84), pc, true);                             /* (a plain exit: the error) */
                const size_t nil_done = e.jmp();
                patch_here(not_nil);
                size_t not_obj = 0, not_str = 0;
                if (op == OP_GETGLOBAL)
                {
                    e.byte(0x80), e.byte(0x38), e.byte(VAL_OBJ);            /* cmp byte [rax], VAL_OBJ */
                    not_obj = e.jcc(0x85);
                    e.byte(0x48), e.byte(0x8B), e.byte(0x48), e.byte(8);    /* mov rcx, [rax+8]: the object */
                    e.byte(0x80), e.byte(0x39), e.byte(OBJ_STRING);         /* cmp byte [rcx], OBJ_STRING */
                    not_str = e.jcc(0x85);
                    e.byte(0x80), e.byte(0x49), e.byte((uint8_t)offsetof(Obj, flags)), e.byte(OBJ_FLAG_SHARED); /* or */
                    patch_here(not_obj);
                    patch_here(not_str);
                }
                patch_here(nil_done);
                e.copy16_from_rax(slot(a));
                return 1;
            }
            /* globals[Bx] = R[A]: a string marked shared as the interpreter does (not by the AUG store). Every check
            ** on a global (a known closure, class, native) reads the array at run time: nothing to forget. */
            case OP_SETGLOBAL:
            case OP_SETGLOBAL_AUG:
            {
                if (op == OP_SETGLOBAL)
                    share_if_string(a);
                e.mov_imm64(RAX, (int64_t)(uintptr_t)vm->globals_address());
                e.byte(0x48), e.byte(0x8B), e.byte(0x00);                   /* mov rax, [rax] */
                e.movups_load(0, slot(a));
                e.byte(0x0F), e.byte(0x11), e.byte(0x80), e.u32((uint32_t)(16 * ZEN_BX(i))); /* movups [rax+16*Bx], xmm0 */
                return 1;
            }

            /* R[A] = upvalue B of the running closure (a string gets OBJ_FLAG_SHARED, as the interpreter marks it) */
            case OP_GETUPVAL:
            {
                if (inl)
                    return 0; /* (inlinable takes no function with upvalues) */
                upval_location(b);
                e.byte(0x80), e.byte(0x38), e.byte(VAL_OBJ);                /* cmp byte [rax], VAL_OBJ */
                const size_t not_obj = e.jcc(0x85);
                e.byte(0x48), e.byte(0x8B), e.byte(0x48), e.byte(8);        /* mov rcx, [rax+8]: the object */
                e.byte(0x80), e.byte(0x39), e.byte(OBJ_STRING);             /* cmp byte [rcx], OBJ_STRING */
                const size_t not_str = e.jcc(0x85);
                e.byte(0x80), e.byte(0x49), e.byte((uint8_t)offsetof(Obj, flags)), e.byte(OBJ_FLAG_SHARED); /* or */
                patch_here(not_obj);
                patch_here(not_str);
                e.copy16_from_rax(slot(a));
                return 1;
            }
            /* upvalue B of the running closure = R[A]: the caller's register (written to memory there, and the
            ** caller has OP_CLOSURE: it keeps no facts across the call, reloads its machine registers) or the closed
            ** value */
            case OP_SETUPVAL:
            {
                if (inl)
                    return 0;
                share_if_string(a);
                upval_location(b);
                e.movups_load(0, slot(a));
                e.byte(0x0F), e.byte(0x11), e.byte(0x00);                   /* movups [rax], xmm0 */
                return 1;
            }

            /* R[A] = R[B].<name K[C]> of a script instance. The index comes from the instance the register held
            ** at compile time; at run time the check is the interpreter's own: klass->field_names[fi] is that
            ** interned name (whatever the class). A None (or missing) field, a property, a method, any other
            ** receiver: the interpreter, from here. */
            case OP_GETFIELD:
            {
                const Value *kn = constant(c);
                if (!kn || !is_string(*kn))
                    return 0;
                const int32_t out = pc | kGuardExit;
                if (v_on && vr[b])
                {
                    vget(a, b, vfield(b, kn)); /* (v_check: the class has it) */
                    return 1;
                }
                int32_t fi = -1;
                if (kls(b))
                {
                    const ObjClass *k = kls(b);
                    for (int32_t f = 0; f < k->num_fields && fi < 0; f++)
                        if (k->field_names[f] == as_string(*kn))
                            fi = f;
                }
                if (fi < 0 || fi > 0x7ffffff)
                {
                    add_fix(e.jmp(), out, true); /* not seen on an instance: always the interpreter */
                    return 1;
                }
                e.cmp_byte(slot(b), VAL_OBJ);
                add_fix(e.jcc(0x85), out, true);
                e.load(RAX, val(b));
                e.byte(0x80), e.byte(0x38), e.byte(OBJ_INSTANCE);                                     /* cmp byte [rax], INSTANCE */
                add_fix(e.jcc(0x85), out, true);
                e.byte(0x81), e.byte(0x78), e.byte((uint8_t)offsetof(ObjInstance, num_fields)), e.u32((uint32_t)fi);
                add_fix(e.jcc(0x8E), out, true);                                                      /* inst->num_fields <= fi */
                e.byte(0x48), e.byte(0x8B), e.byte(0x48), e.byte((uint8_t)offsetof(ObjInstance, klass)); /* mov rcx, [rax+klass] */
                e.byte(0x81), e.byte(0x79), e.byte((uint8_t)offsetof(ObjClass, num_fields)), e.u32((uint32_t)fi);
                add_fix(e.jcc(0x8E), out, true);                                                      /* klass->num_fields <= fi */
                e.byte(0x48), e.byte(0x8B), e.byte(0x49), e.byte((uint8_t)offsetof(ObjClass, field_names)); /* mov rcx, [rcx+names] */
                e.mov_imm64(RDX, (int64_t)(uintptr_t)as_string(*kn));
                e.byte(0x48), e.byte(0x39), e.byte(0x91), e.u32((uint32_t)(8 * fi));                  /* cmp [rcx+8*fi], rdx */
                add_fix(e.jcc(0x85), out, true);
                e.byte(0x48), e.byte(0x8B), e.byte(0x40), e.byte((uint8_t)offsetof(ObjInstance, fields)); /* mov rax, [rax+fields] */
                e.byte(0x48), e.byte(0x05), e.u32((uint32_t)(16 * fi));                               /* add rax, 16*fi */
                e.byte(0x80), e.byte(0x38), e.byte(VAL_NIL);                                          /* None or missing */
                add_fix(e.jcc(0x84), out, true);
                e.copy16_from_rax(slot(a));
                return 1;
            }

            /* R[A] = R[B] % R[C] for two ints, Python's sign; a zero divisor leaves here (the interpreter raises) */
            case OP_MOD:
            {
                guard_int(b, pc);
                guard_int(c, pc);
                ld_int(RCX, c);
                e.byte(0x48), e.byte(0x85), e.byte(0xC9);     /* test rcx, rcx */
                add_fix(e.jcc(0x84), pc | kGuardExit, true);  /* zero */
                e.byte(0x31), e.byte(0xD2);                   /* xor edx, edx: x % -1 == 0 */
                e.byte(0x48), e.byte(0x83), e.byte(0xF9), e.byte(0xFF); /* cmp rcx, -1 */
                const size_t minus_one = e.jcc(0x84);
                ld_int(RAX, b);
                e.byte(0x48), e.byte(0x99);                   /* cqo */
                e.byte(0x48), e.byte(0xF7), e.byte(0xF9);     /* idiv rcx: remainder in rdx */
                e.byte(0x48), e.byte(0x85), e.byte(0xD2);     /* test rdx, rdx */
                e.byte(0x74), e.byte(11);                     /* je: 0 stays 0 */
                e.byte(0x48), e.byte(0x89), e.byte(0xD0);     /* mov rax, rdx */
                e.byte(0x48), e.byte(0x31), e.byte(0xC8);     /* xor rax, rcx */
                e.byte(0x79), e.byte(3);                      /* jns: same sign */
                e.byte(0x48), e.byte(0x01), e.byte(0xCA);     /* add rdx, rcx */
                e.patch32(minus_one, (uint32_t)((int32_t)e.len - (int32_t)(minus_one + 4)));
                e.byte(0x48), e.byte(0x89), e.byte(0xD0);     /* mov rax, rdx */
                store_int(a);
                return 1;
            }

            /* `x is None` / `x is not None` jumps: the type alone */
            case OP_JMPIFNIL:
            case OP_JMPIFNOTNIL:
                e.cmp_byte(slot(a), VAL_NIL);
                branch(op == OP_JMPIFNIL ? 0x84 : 0x85, pc + 1 + ZEN_SBX(i));
                return 1;

            /* `raise`: always cold, the interpreter runs it (every value is in R). A plain exit, not a failed check:
            ** a raise caught on every iteration must not make the loop give up */
            case OP_RAISE:
                add_fix(e.jmp(), pc, true);
                return 1;

            /* R[A] = R[B] // R[C] for two ints, Python's floor; zero and -1 (INT64_MIN // -1) leave here */
            case OP_IDIV:
            {
                guard_int(b, pc);
                guard_int(c, pc);
                ld_int(RCX, c);
                ld_int(RAX, b);
                e.byte(0x48), e.byte(0x85), e.byte(0xC9);               /* test rcx, rcx */
                add_fix(e.jcc(0x84), pc, true);                         /* zero: the interpreter raises (not a check) */
                e.byte(0x48), e.byte(0x83), e.byte(0xF9), e.byte(0xFF); /* cmp rcx, -1 */
                const size_t divide = e.jcc(0x85);
                e.byte(0x48), e.byte(0xF7), e.byte(0xD8);               /* neg rax */
                add_fix(e.jcc(0x80), pc, true);                         /* jo: INT64_MIN // -1, the interpreter's error */
                const size_t done = e.jmp();
                e.patch32(divide, (uint32_t)((int32_t)e.len - (int32_t)(divide + 4)));
                floor_div_rcx();
                e.patch32(done, (uint32_t)((int32_t)e.len - (int32_t)(done + 4)));
                store_int(a);
                return 1;
            }
            /* 2 words, the divisor an imm8 */
            case OP_IDIVI:
            {
                const int64_t k = (int8_t)c;
                if (k == 0 || k == -1)
                    return 0;
                guard_int(b, pc);
                ld_int(RAX, b);
                if (k > 0 && (k & (k - 1)) == 0)
                {
                    int sh = 0;
                    while ((int64_t)1 << sh != k)
                        sh++;
                    e.byte(0x48), e.byte(0xC1), e.byte(0xF8), e.byte((uint8_t)sh); /* sar rax, sh: the floor */
                }
                else
                    const_divmod(k, false); /* |k| >= 2 (0 and -1 not compiled; 1 a power of two) */
                store_int(a);
                return 2;
            }

            /* if R[A] is (not) None: an instance leaves here (it may have __eq__) */
            case OP_JMPIFEQNIL:
            case OP_JMPIFNEQNIL:
            {
                const int32_t to = pc + 1 + ZEN_SBX(i);
                e.cmp_byte(slot(a), VAL_OBJ);
                const size_t not_obj = e.jcc(0x85);
                e.load(RAX, val(a));
                e.byte(0x80), e.byte(0x38), e.byte(OBJ_INSTANCE);
                add_fix(e.jcc(0x84), pc | kGuardExit, true);
                e.patch32(not_obj, (uint32_t)((int32_t)e.len - (int32_t)(not_obj + 4)));
                e.cmp_byte(slot(a), VAL_NIL);
                branch(op == OP_JMPIFEQNIL ? 0x84 : 0x85, to);
                return 1;
            }

            /* An inner loop: its FORLOOP goes back to its own body, inside this code */
            case OP_FORLOOP:
            {
                const int32_t target = pc + 1 + ZEN_SBX(i);
                if (target < body || target > pc)
                    return 0;
                forloop(pc);
                return 1;
            }
            case OP_FOR_NEXT: /* a loop inside the compiled code (the outermost one is translate's end) */
            {
                const int32_t target = pc + 2 + (int32_t)fn->code[pc + 1];
                if (target < body || target > pc)
                    return 0;
                for_next(pc);
                return 2;
            }
            /* for x in range(start, stop) with step 1 (range(n) too): the count, as the interpreter's FORPREP. Ints
            ** only; another step leaves here (the interpreter also raises for step 0). */
            case OP_FORPREP:
            {
                const int32_t out = pc | kGuardExit;
                guard_int(a, pc);
                guard_int(a + 1, pc);
                guard_int(a + 2, pc);
                e.load(RAX, val(a + 2));
                e.op_rax_imm8(7, 1);                      /* cmp rax, 1 */
                add_fix(e.jcc(0x85), out, true);
                e.load(RAX, val(a));                      /* start */
                e.load(RCX, val(a + 1));                  /* stop */
                e.byte(0x48), e.byte(0x39), e.byte(0xC8); /* cmp rax, rcx */
                branch(0x8D, pc + 1 + ZEN_SBX(i));        /* start >= stop: empty, skip the loop */
                e.byte(0x48), e.byte(0x89), e.byte(0xCA); /* mov rdx, rcx */
                e.byte(0x48), e.byte(0x29), e.byte(0xC2); /* sub rdx, rax: the count, as uint64 */
                e.byte(0x48), e.byte(0x85), e.byte(0xD2); /* test rdx, rdx */
                e.byte(0x79), e.byte(10);                 /* jns: fits in int64 */
                e.mov_imm64(RDX, INT64_MAX);              /* (10 bytes) more than 2**63 - 1: capped */
                store_int(a);                             /* R[A] = start (rax) */
                e.store_imm32(slot(a + 1), VAL_INT);
                e.store(val(a + 1), RDX);
                store_int(a + 3);                         /* the loop variable = start */
                return 1;
            }

            /* R[A][R[B]] = R[C] for a list and an int index; no write barrier (the interpreter has none: the
            ** collector is not incremental). A string value leaves here (the interpreter marks it shared). */
            case OP_SETINDEX:
            {
                const int32_t out = pc | kGuardExit;
                if (known(c) < 0 || known(c) == VAL_OBJ)
                {
                    e.cmp_byte(slot(c), VAL_OBJ);
                    const size_t not_obj = e.jcc(0x85);
                    e.load(RAX, val(c));
                    e.byte(0x80), e.byte(0x38), e.byte(OBJ_STRING); /* cmp byte [rax], OBJ_STRING */
                    add_fix(e.jcc(0x84), out, true);
                    e.patch32(not_obj, (uint32_t)((int32_t)e.len - (int32_t)(not_obj + 4)));
                }
                e.cmp_byte(slot(a), VAL_OBJ);
                add_fix(e.jcc(0x85), out, true);
                guard_int(b, pc);
                e.load(RAX, val(a));
                e.byte(0x80), e.byte(0x38), e.byte(OBJ_ARRAY);      /* cmp byte [rax], OBJ_ARRAY */
                add_fix(e.jcc(0x85), out, true);
                ld_int(RCX, b);
                e.byte(0x48), e.byte(0x8B), e.byte(0x50), e.byte((uint8_t)offsetof(ObjArray, end));  /* mov rdx, [rax+end] */
                e.byte(0x48), e.byte(0x8B), e.byte(0x40), e.byte((uint8_t)offsetof(ObjArray, data)); /* mov rax, [rax+data] */
                e.byte(0x48), e.byte(0x29), e.byte(0xC2);           /* sub rdx, rax */
                e.byte(0x48), e.byte(0xC1), e.byte(0xFA), e.byte(4); /* sar rdx, 4 */
                e.byte(0x48), e.byte(0x85), e.byte(0xC9);           /* test rcx, rcx */
                e.byte(0x79), e.byte(3);
                e.byte(0x48), e.byte(0x01), e.byte(0xD1);           /* add rcx, rdx */
                e.byte(0x48), e.byte(0x39), e.byte(0xD1);           /* cmp rcx, rdx */
                add_fix(e.jcc(0x83), out, true);                    /* jae: out of range */
                e.byte(0x48), e.byte(0xC1), e.byte(0xE1), e.byte(4); /* shl rcx, 4 */
                e.byte(0x48), e.byte(0x01), e.byte(0xC8);           /* add rax, rcx */
                e.movups_load(0, slot(c));
                e.byte(0x0F), e.byte(0x11), e.byte(0x00);           /* movups [rax], xmm0 */
                return 1;
            }

            /* R[A].fields[B] = R[C] of a script instance that has the field (no barrier, as the interpreter); a
            ** string value (the interpreter marks it shared), a missing field, anything else: the interpreter */
            /* R[A].<name K[B]> = R[C] where the class has that field at the index the profile's instance gives (as
            ** the interpreter's loop over the names finds it); else the interpreter (a new field, a property...) */
            case OP_SETFIELD:
            {
                const Value *kn = constant(b);
                if (!kn || !is_string(*kn))
                    return 0;
                const int32_t out = pc | kGuardExit;
                int32_t fi = -1;
                if (is_instance(samp[a]))
                {
                    const ObjInstance *in = as_instance(samp[a]);
                    for (int32_t f = 0; f < in->num_fields && f < in->klass->num_fields && fi < 0; f++)
                        if (in->klass->field_names[f] == as_string(*kn))
                            fi = f;
                }
                if (fi < 0 || fi > 0x7ffffff)
                {
                    add_fix(e.jmp(), out, true);
                    return 1;
                }
                e.cmp_byte(slot(a), VAL_OBJ);
                add_fix(e.jcc(0x85), out, true);
                e.load(RAX, val(a));
                e.byte(0x80), e.byte(0x38), e.byte(OBJ_INSTANCE);
                add_fix(e.jcc(0x85), out, true);
                e.byte(0x81), e.byte(0x78), e.byte((uint8_t)offsetof(ObjInstance, num_fields)), e.u32((uint32_t)fi);
                add_fix(e.jcc(0x8E), out, true);                                                      /* num_fields <= fi */
                e.byte(0x48), e.byte(0x8B), e.byte(0x48), e.byte((uint8_t)offsetof(ObjInstance, klass)); /* mov rcx, [rax+klass] */
                e.byte(0x81), e.byte(0x79), e.byte((uint8_t)offsetof(ObjClass, num_fields)), e.u32((uint32_t)fi);
                add_fix(e.jcc(0x8E), out, true);
                e.byte(0x48), e.byte(0x8B), e.byte(0x49), e.byte((uint8_t)offsetof(ObjClass, field_names)); /* mov rcx, names */
                e.mov_imm64(RDX, (int64_t)(uintptr_t)as_string(*kn));
                e.byte(0x48), e.byte(0x39), e.byte(0x91), e.u32((uint32_t)(8 * fi));                  /* cmp [rcx+8*fi], rdx */
                add_fix(e.jcc(0x85), out, true);
                share_if_string(c);
                e.load(RAX, val(a));
                e.byte(0x48), e.byte(0x8B), e.byte(0x40), e.byte((uint8_t)offsetof(ObjInstance, fields)); /* mov rax, fields */
                e.movups_load(0, slot(c));
                e.byte(0x0F), e.byte(0x11), e.byte(0x80), e.u32((uint32_t)(16 * fi));                 /* movups [rax+16fi] */
                return 1;
            }
            case OP_SETFIELD_IDX:
            {
                const int32_t out = pc | kGuardExit;
                e.cmp_byte(slot(a), VAL_OBJ);
                add_fix(e.jcc(0x85), out, true);
                e.load(RAX, val(a));
                e.byte(0x80), e.byte(0x38), e.byte(OBJ_INSTANCE);
                add_fix(e.jcc(0x85), out, true);
                e.byte(0x81), e.byte(0x78), e.byte((uint8_t)offsetof(ObjInstance, num_fields)), e.u32((uint32_t)b);
                add_fix(e.jcc(0x8E), out, true);                                                      /* num_fields <= B */
                share_if_string(c);
                e.load(RAX, val(a));
                e.byte(0x48), e.byte(0x8B), e.byte(0x40), e.byte((uint8_t)offsetof(ObjInstance, fields)); /* mov rax, fields */
                e.movups_load(0, slot(c));
                e.byte(0x0F), e.byte(0x11), e.byte(0x80), e.u32((uint32_t)(16 * b));                  /* movups [rax+16B] */
                return 1;
            }

            /* word 1 R[A] = R[B].fields[C] when the class has the field of word 2's name at C (None too, as the
            ** interpreter); else word 2, the GETFIELD by name, in the interpreter */
            case OP_GETFIELD_IDXC:
            {
                const Value *kn = constant(ZEN_C(fn->code[pc + 1]));
                if (!kn || !is_string(*kn))
                    return 0;
                if (v_on && vr[b])
                {
                    vget(a, b, c); /* (v_check: field c of its class has that name) */
                    return 2;
                }
                field_check(b, c, as_string(*kn), (pc + 1) | kGuardExit);
                e.byte(0x48), e.byte(0x8B), e.byte(0x40), e.byte((uint8_t)offsetof(ObjInstance, fields));
                e.byte(0x48), e.byte(0x05), e.u32((uint32_t)(16 * c));                                 /* add rax, 16C */
                e.copy16_from_rax(slot(a));
                return 2;
            }
            /* word 1 R[A].fields[B] = R[C] under the same check (a string value marked shared); else word 2 */
            case OP_SETFIELD_IDXC:
            {
                const Value *kn = constant(ZEN_B(fn->code[pc + 1]));
                if (!kn || !is_string(*kn))
                    return 0;
                field_check(a, b, as_string(*kn), (pc + 1) | kGuardExit);
                e.cmp_byte(slot(c), VAL_OBJ);
                const size_t not_obj = e.jcc(0x85);
                e.load(RCX, val(c));
                e.byte(0x80), e.byte(0x39), e.byte(OBJ_STRING);                                       /* cmp byte [rcx] */
                const size_t not_str = e.jcc(0x85);
                e.byte(0x80), e.byte(0x49), e.byte((uint8_t)offsetof(Obj, flags)), e.byte(OBJ_FLAG_SHARED); /* or */
                e.patch32(not_obj, (uint32_t)((int32_t)e.len - (int32_t)(not_obj + 4)));
                e.patch32(not_str, (uint32_t)((int32_t)e.len - (int32_t)(not_str + 4)));
                e.byte(0x48), e.byte(0x8B), e.byte(0x40), e.byte((uint8_t)offsetof(ObjInstance, fields));
                e.movups_load(0, slot(c));
                e.byte(0x0F), e.byte(0x11), e.byte(0x80), e.u32((uint32_t)(16 * b));                  /* movups [rax+16B] */
                return 2;
            }

            /* R[A] = len(R[B]) of a list or a string (its bytes, as the interpreter counts); anything else leaves
            ** here */
            case OP_LEN:
            {
                const int32_t out = pc | kGuardExit;
                e.cmp_byte(slot(b), VAL_OBJ);
                add_fix(e.jcc(0x85), out, true);
                e.load(RCX, val(b));
                e.byte(0x80), e.byte(0x39), e.byte(OBJ_ARRAY);      /* cmp byte [rcx], OBJ_ARRAY */
                const size_t not_arr = e.jcc(0x85);
                e.byte(0x48), e.byte(0x8B), e.byte(0x41), e.byte((uint8_t)offsetof(ObjArray, end));  /* mov rax, [rcx+end] */
                e.byte(0x48), e.byte(0x2B), e.byte(0x41), e.byte((uint8_t)offsetof(ObjArray, data)); /* sub rax, [rcx+data] */
                e.byte(0x48), e.byte(0xC1), e.byte(0xF8), e.byte(4); /* sar rax, 4 */
                const size_t have = e.jmp();
                patch_here(not_arr);
                e.byte(0x80), e.byte(0x39), e.byte(OBJ_STRING);     /* cmp byte [rcx], OBJ_STRING */
                const size_t other = e.jcc(0x85);
                e.byte(0x48), e.byte(0x63), e.byte(0x41), e.byte((uint8_t)offsetof(ObjString, length)); /* movsxd rax, [rcx+length] */
                patch_here(have);
                store_int(a);
                const size_t done = e.jmp();
                patch_here(other);                                  /* a dict, a set: the helper */
                native_call((const void *)&op_thunk, pc, 1, pc, nullptr);
                calls_out = false;                                  /* (an int in R[A], as the inline path) */
                e.wt[a] = e.wt[a] == VAL_INT + 1 ? e.wt[a] : Emitter::kWroteMixed;
                patch_here(done);
                return 1;
            }

            /* R[A..] = G[Bx of word 2](R[A+1..]) for a native with plain arguments; compiled only when the global
            ** holds one now, and checked again on every call */
            case OP_CALLGLOBAL:
            {
                const Value g = (*vm->globals_address())[ZEN_BX(fn->code[pc + 1])];
                if (!(b & 0xC0) && minmax_kind(pc) >= 0 && minmax_call(a, pc, minmax_kind(pc)))
                    return 2;
                if ((b & 0xC0) || !(is_closure(g) || is_class(g) || (is_native(g) && as_native(g)->generic_arity == 0)))
                    return 0;
                if (is_native(g) && c == 1 && !inl)
                {
                    const ObjNative *nat = as_native(g);
                    const int cap = nat->flags >> 8;
                    if ((cap == 0 || b < cap) && pin(g.as.obj))
                    {
                        direct_native(a, b, pc, as_native(g));
                        return 2;
                    }
                }
                {
                    const bool cls = is_class(g) && vm->init_selector() >= 0;
                    ObjClosure *pinit = cls && c == 1 ? plain_init(as_class(g), b, vm->init_selector()) : nullptr;
                    /* virtuals alive: their area holds no roots, so no general call; built here, else out */
                    const bool vkeep = pinit && !inl && v_on && (!func_mode || chain_live());
                    const size_t fast = pinit ? inline_construct(a, b, pc, 2, as_class(g), pinit, vm->init_selector()) : 0;
                    if (vkeep && fast)
                    {
                        add_fix(e.jmp(), pc | kGuardExit, true);
                        patch_here(fast);
                        all_dirty(); /* (the xmm registers lost in the call) */
                        pure_a = true;
                        return 2;
                    }
                    const size_t done = c == 1 && (is_closure(g) || cls)
                                            ? script_call(a, b, pc, 2, cls ? CALL_CONSTRUCT : CALL_GLOBAL) : 0;
                    native_call((const void *)&call_global_thunk, pc, 2, pc + 2, nullptr);
                    if (done)
                        patch_here(done);
                    if (fast)
                        patch_here(fast);
                }
                return 2;
            }
            /* R[A..] = R[A](R[A+1..]) for a native with plain arguments; anything else (a closure, a class, a bound
            ** method) leaves here. The callee's register holds the result at the back edge: no profile to check. */
            case OP_CALL:
                if (b & 0xC0)
                    return 0;
                {
                    const size_t done = c == 1 ? script_call(a, b, pc, 1, CALL_REG) : 0;
                    native_call((const void *)&call_reg_thunk, pc, 1, pc + 1, nullptr);
                    if (done)
                        patch_here(done);
                }
                return 1;
            /* obj.m(args) with a script method: the _R forms copy the receiver in first; one result only */
            case OP_INVOKE:
            case OP_INVOKE_VT:
            case OP_INVOKE_R:
            case OP_INVOKE_VT_R:
            {
                const bool r_form = op == OP_INVOKE_R || op == OP_INVOKE_VT_R;
                if ((b & 0xC0) || (!r_form && c > 1))
                    return 0;
                if (r_form && a != c)
                    e.copy16(slot(a), slot(c));
                const int sel = (int)(fn->code[pc + 1] >> 16);
                bool whole = false;
                const size_t fast = inline_call(a, r_form ? c : a, -1, nullptr, b, pc, 2, false, sel, &whole);
                if (whole)
                {
                    patch_here(fast); /* no general call: its failed checks leave */
                    return 2;
                }
                if (!fast && !inl && v_on && vlive())
                {
                    materialize_all(pc); /* the general call runs code: nothing virtual through it */
                    if (r_form && a != c)
                        e.copy16(slot(a), slot(c)); /* the receiver again, now real */
                }
                if (inl && !fast)
                    inl_call_exit = true;
                const size_t done = script_call(a, b, pc, 2, CALL_METHOD, sel);
                native_call((const void *)&call_method_thunk, pc, 2, pc + 2, nullptr);
                if (done)
                    patch_here(done);
                if (fast)
                    patch_here(fast);
                return 2;
            }
            /* `math.sqrt(x)`: CALLMOD and the 2-word INVOKE behind it, for a module's native; anything else leaves
            ** at the CALLMOD (which falls into the INVOKE in the interpreter) */
            case OP_CALLMOD:
            {
                /* (the module's register is usually reused by the result, so the profile cannot tell) */
                if (pc + 2 >= end || ZEN_OP(fn->code[pc + 1]) != OP_INVOKE || (b & 0xC0))
                    return 0;
                size_t fast = b == 1 ? sqrt_call(a, c, pc) : 0;
                v_clobber = a; /* R[a] and the argument registers above it */
                if (!fast)
                    fast = direct_mod(a, b, c, pc);
                native_call((const void *)&call_mod_thunk, pc, 3, pc + 2, fn->constants);
                if (fast)
                    patch_here(fast);
                return 3;
            }

            /* if (not) R[A]: pc += sBx, for a bool or an int (0 is false); anything else leaves here */
            /* x << n for two ints, 0 <= n < 64, no bit past the sign; else the interpreter (its errors, `0 << 99`) */
            case OP_SHL:
                guard_int(b, pc);
                guard_int(c, pc);
                ld_int(RCX, c);
                e.byte(0x48), e.byte(0x83), e.byte(0xF9), e.byte(63);   /* cmp rcx, 63 */
                add_fix(e.jcc(0x87), pc, true);                         /* ja: negative or too big */
                ld_int(RAX, b);
                e.byte(0x48), e.byte(0x89), e.byte(0xC2);               /* mov rdx, rax */
                e.byte(0x48), e.byte(0xD3), e.byte(0xE2);               /* shl rdx, cl */
                e.byte(0x49), e.byte(0x89), e.byte(0xD0);               /* mov r8, rdx */
                e.byte(0x49), e.byte(0xD3), e.byte(0xF8);               /* sar r8, cl */
                e.byte(0x49), e.byte(0x39), e.byte(0xC0);               /* cmp r8, rax */
                add_fix(e.jcc(0x85), pc, true);                         /* bits lost: OverflowError */
                e.byte(0x48), e.byte(0x89), e.byte(0xD0);               /* mov rax, rdx */
                store_int(a);
                return 1;
            /* R[A] = R[B] >> R[C] for two ints, 0 <= shift < 64 (else the interpreter: an error, or all shifted out) */
            case OP_SHR:
                guard_int(b, pc);
                guard_int(c, pc);
                ld_int(RCX, c);
                e.byte(0x48), e.byte(0x83), e.byte(0xF9), e.byte(63);   /* cmp rcx, 63 */
                add_fix(e.jcc(0x87), pc | kGuardExit, true);            /* ja: negative or too big */
                ld_int(RAX, b);
                e.byte(0x48), e.byte(0xD3), e.byte(0xF8);               /* sar rax, cl */
                store_int(a);
                return 1;
            /* a new closure (captures registers of this frame: the function has OP_CLOSURE, so no_capture is off
            ** and its calls keep no facts); close the upvalues of the registers from A on. Both need the frame
            ** (the top one's upvalues, open upvalues into R[]): never inline */
            case OP_CLOSURE:
            case OP_CLOSE:
                if (inl)
                    return 0;
                native_call((const void *)&op_thunk, pc, 1, pc, nullptr);
                calls_out = false; /* (no script code runs: R[A] alone changes) */
                return 1;
            /* a new list; `a, b = seq` (a tuple, a list...: may raise) */
            case OP_NEWARRAY:
            case OP_UNPACK:
                native_call((const void *)&op_thunk, pc, 1, pc, nullptr);
                if (op == OP_NEWARRAY)
                    calls_out = false; /* R[A] alone */
                return 1;
            /* R[A] = B != 0; C: the next instruction skipped */
            case OP_LOADBOOL:
                e.store_imm32(slot(a), VAL_BOOL);
                e.mov_imm64(RAX, b != 0);
                e.store(val(a), RAX);
                if (c)
                    branch(0, pc + 2);
                return 1;
            /* R[A] = not R[B] for a bool, an int or None; anything else (an instance may have __bool__) leaves */
            case OP_NOT:
            {
                e.cmp_byte(slot(b), VAL_BOOL);
                const size_t not_bool = e.jcc(0x85);
                e.cmp_byte(val(b), 0);
                const size_t set1 = e.jmp();
                patch_here(not_bool);
                e.cmp_byte(slot(b), VAL_NIL);
                const size_t set2 = e.jcc(0x84);                      /* None: ZF set, not None is True */
                guard_int(b, pc, false);
                e.cmp_qword_imm8(val(b), 0);
                patch_here(set1);
                patch_here(set2);
                e.setcc_eax(0x94);                                    /* sete */
                e.store_imm32(slot(a), VAL_BOOL);
                e.store(val(a), RAX);
                return 1;
            }
            /* R[A] = R[B] is R[C]: same type, then the same object / int / bool (None is None); a float or
            ** anything else leaves */
            case OP_IS:
            {
                e.byte(0x0F), e.byte(0xB6), e.byte(0x87), e.u32((uint32_t)slot(b)); /* movzx eax, byte type */
                e.byte(0x3A), e.byte(0x87), e.u32((uint32_t)slot(c));               /* cmp al, byte type */
                const size_t differ = e.jcc(0x85);
                e.byte(0x3C), e.byte(VAL_NIL);                                       /* cmp al, imm8 */
                const size_t nil = e.jcc(0x84);
                e.byte(0x3C), e.byte(VAL_BOOL);
                const size_t boolean = e.jcc(0x84);
                e.byte(0x3C), e.byte(VAL_OBJ);
                const size_t obj = e.jcc(0x84);
                e.byte(0x3C), e.byte(VAL_INT);
                add_fix(e.jcc(0x85), pc | kGuardExit, true);
                patch_here(obj);
                e.load(RAX, val(b));
                e.op_r_m(0x3B, RAX, val(c));
                const size_t set1 = e.jmp();
                patch_here(boolean);
                e.byte(0x0F), e.byte(0xB6), e.byte(0x87), e.u32((uint32_t)val(b));  /* movzx eax, byte payload */
                e.byte(0x3A), e.byte(0x87), e.u32((uint32_t)val(c));                /* cmp al, byte payload */
                patch_here(differ);
                patch_here(nil);
                patch_here(set1);
                e.setcc_eax(0x94);
                e.store_imm32(slot(a), VAL_BOOL);
                e.store(val(a), RAX);
                return 1;
            }
            case OP_JMPIFNOT:
            case OP_JMPIF:
            {
                /* the truth of a bool, an int, None or a list (not empty); anything else (an instance's __bool__, a
                ** string...) leaves */
                const int32_t to = pc + 1 + ZEN_SBX(i);
                const uint8_t taken = op == OP_JMPIFNOT ? 0x84 : 0x85; /* je when false / jne when true */
                if (known(a) == VAL_BOOL || known(a) == VAL_INT)
                {
                    if (known(a) == VAL_BOOL)
                        e.cmp_byte(val(a), 0);
                    else if (mr(a) >= 0)
                        ld_int(RAX, a), e.byte(0x48), e.byte(0x85), e.byte(0xC0); /* test rax, rax */
                    else
                        e.cmp_qword_imm8(val(a), 0);
                    branch(taken, to);
                    return 1;
                }
                e.cmp_byte(slot(a), VAL_BOOL);
                const size_t is_bool = e.jcc(0x84);
                e.cmp_byte(slot(a), VAL_INT);
                const size_t is_int = e.jcc(0x84);
                e.cmp_byte(slot(a), VAL_NIL);
                const size_t is_nil = e.jcc(0x84);
                e.cmp_byte(slot(a), VAL_OBJ);
                add_fix(e.jcc(0x85), pc | kGuardExit, true);
                e.load(RAX, val(a));
                e.byte(0x80), e.byte(0x38), e.byte(OBJ_ARRAY);                                      /* cmp byte [rax], OBJ_ARRAY */
                add_fix(e.jcc(0x85), pc | kGuardExit, true);
                e.byte(0x48), e.byte(0x8B), e.byte(0x50), e.byte((uint8_t)offsetof(ObjArray, end));  /* mov rdx, [rax+end] */
                e.byte(0x48), e.byte(0x2B), e.byte(0x50), e.byte((uint8_t)offsetof(ObjArray, data)); /* sub rdx, [rax+data]: ZF empty */
                const size_t t1 = e.jmp();
                patch_here(is_nil);
                e.byte(0x31), e.byte(0xC0);                                                         /* xor eax, eax: ZF, false */
                const size_t t2 = e.jmp();
                patch_here(is_int);
                e.cmp_qword_imm8(val(a), 0);
                const size_t t3 = e.jmp();
                patch_here(is_bool);
                e.cmp_byte(val(a), 0);
                patch_here(t1);
                patch_here(t2);
                patch_here(t3);
                branch(taken, to);
                return 1;
            }
            /* a whole function's return of one value: the register goes back to the caller (VM::jit_call_closure
            ** pops the frame); other returns, and any return inside a loop's code, leave here for the interpreter */
            case OP_RETURN:
                if (!func_mode || b != 1)
                {
                    add_fix(e.jmp(), pc, true); /* the interpreter returns them (not a failed check) */
                    return 1;
                }
                if (!inl && !no_capture)
                    close_frame_upvalues(pc);
                ret_merge(samp[a]);
                /* the class returned (a guess for the caller; a return of nothing known adds nothing) */
                if (shp[a].k && !ret_shape_seen)
                    ret_shape = shp[a], ret_shape_seen = true;
                else if (shp[a].k && ret_shape.k == shp[a].k)
                    for (int f = 0; f < 8; f++)
                        ret_shape.ft[f] = ret_shape.ft[f] == shp[a].ft[f] ? ret_shape.ft[f] : 0;
                else if (shp[a].k)
                    ret_shape = Shape{};
                if (inl && vret_on)
                {
                    if (!vr[a])
                    {
                        if (!dead)
                            vret_all = false; /* a real value: tried again with every return made real */
                        emit_ret(kJitReturn | (pc << 8) | a);
                        return 1;
                    }
                    /* a virtual: it stays one for the caller, in vret_slot (the first one returned; the others
                    ** copied there, unless that would split an argument from its caller's register) */
                    vret_any = true;
                    if (vret_slot < 0)
                        vret_slot = vslot[a], vret_shape = shp[a];
                    else if (shp[a].k != vret_shape.k || shp[a].nf != vret_shape.nf)
                        vret_all = false;
                    else if (vslot[a] != vret_slot)
                    {
                        if (arg_slot(vslot[a]) || arg_slot(vret_slot))
                            vret_all = false;
                        for (int f = 0; f < shp[a].nf; f++)
                        {
                            mov_imm(0, (uint64_t)(uintptr_t)varea_at(vslot[a] + f));
                            e.byte(0x0F), e.byte(0x10), e.byte(0x00); /* movups xmm0, [rax] */
                            mov_imm(0, (uint64_t)(uintptr_t)varea_at(vret_slot + f));
                            e.byte(0x0F), e.byte(0x11), e.byte(0x00); /* movups [rax], xmm0 */
                            if (vret_shape.ft[f] != shp[a].ft[f])
                                vret_shape.ft[f] = 0;
                        }
                    }
                    if (ninl_rets == 64)
                        e.oom = true;
                    else
                        inl_rets[ninl_rets++] = e.jmp();
                    return 1;
                }
                emit_ret(kJitReturn | (pc << 8) | a);
                return 1;
            case OP_RETURNNIL:
                if (!func_mode)
                {
                    add_fix(e.jmp(), pc, true); /* a return inside a loop: the interpreter's, once */
                    return 1;
                }
                if (!inl && !no_capture)
                    close_frame_upvalues(pc);
                e.store_imm32(slot(0), VAL_NIL);
                e.store_imm32(val(0), 0);
                ret_merge(val_nil_bare());
                if (!dead)
                    vret_all = false; /* (the RETURNNIL after a method's last return is never reached) */
                emit_ret(kJitReturn | (pc << 8) | 0);
                return 1;
            case OP_HALT: /* after the last return of a function, never reached */
                if (!func_mode)
                    return 0;
                add_fix(e.jmp(), pc | kGuardExit, true);
                return 1;
            default:
                return 0;
            }
        }

        /* What instruction pc leaves in its target register, as a sample (see samp). A loop starts from its back
        ** edge and follows its body the same way: a register is often reused (a callee's frame clears the ones it
        ** overlaps), so its value at the back edge says little about what it holds half way through. */
        void learn(int32_t pc)
        {
            const uint32_t i = fn->code[pc];
            const int a = ZEN_A(i), b = ZEN_B(i), c = ZEN_C(i);
            Value v = val_nil_bare();
            switch ((OpCode)ZEN_OP(i))
            {
            case OP_LOADI: v = val_int(0); break;
            case OP_LOADK: if (ZEN_BX(i) < fn->const_count) v = fn->constants[ZEN_BX(i)]; break;
            case OP_MOVE: v = samp[b]; break;
            case OP_ADD: case OP_ADD_AUG: case OP_SUB: case OP_SUB_AUG: case OP_MUL:
                if (is_string(samp[b]) && is_string(samp[c]))
                    v = samp[b];
                else if (isinst(b) || isinst(c))
                    v = op_guess(a, isinst(b) ? b : c); /* an operator method's result */
                else if (isf(b) || isf(c))
                    v = val_float(0);
                else if (samp[b].type == VAL_INT && samp[c].type == VAL_INT)
                    v = val_int(0);
                break;
            case OP_BAND: case OP_BAND_AUG: case OP_BOR: case OP_BOR_AUG: case OP_BXOR: case OP_BXOR_AUG:
            case OP_MOD: case OP_MODK: case OP_MODI: case OP_LEN: case OP_SHR: case OP_SHL: case OP_IDIV: case OP_IDIVI:
                v = val_int(0);
                break;
            case OP_ADDI: case OP_SUBI: case OP_MULI:
                v = isf(b) ? val_float(0) : val_int(0);
                break;
            case OP_ADDK: case OP_SUBK: case OP_MULK: case OP_DIVK: case OP_RSUBK:
            {
                if (isinst(b))
                {
                    /* the K op wrote the constant into word 2's other register, word 2 the result */
                    const uint32_t w2 = fn->code[pc + 1];
                    const int other = ZEN_B(w2) == b ? ZEN_C(w2) : ZEN_B(w2);
                    if (constant(c))
                        samp[other] = *constant(c);
                    samp[ZEN_A(w2)] = op_guess(ZEN_A(w2), b);
                    return;
                }
                const Value *kv = constant(c);
                v = (ZEN_OP(i) == OP_DIVK || isf(b) || (kv && kv->type == VAL_FLOAT)) ? val_float(0) : val_int(0);
                break;
            }
            case OP_DIV:
                v = isinst(b) || isinst(c) ? op_guess(a, isinst(b) ? b : c) : val_float(0);
                break;
            case OP_NEG: v = isinst(b) ? op_guess(a, b) : samp[b]; break;
            case OP_LT: case OP_LE: case OP_EQ: case OP_LOADBOOL: case OP_NOT: case OP_IS: v = val_bool(false); break;
            case OP_LOADNIL: v = val_nil(); break;
            case OP_FOR_NEXT:
                samp[b + 1] = val_int(0);
                v = is_array(samp[b]) && arr_count(as_array(samp[b])) > 0 ? as_array(samp[b])->data[0] : (func_mode ? val_nil_bare() : back[a]);
                break;
            case OP_UNPACK: /* not known until a check fails there (hints) */
                for (int k = 0; k < c && a + k < 256; k++)
                    samp[a + k] = val_nil_bare();
                return;
            case OP_GETFIELD_IDX:
            case OP_GETFIELD_IDXC:
                v = fsamp(b, c);
                break;
            case OP_GETFIELD:
            {
                const Value *kn = constant(c);
                if (v_on && (vr[b] || (!is_instance(samp[b]) && shp[b].k)))
                    v = fsamp(b, vfield(b, kn));
                else if (kn && is_string(*kn) && is_instance(samp[b]))
                {
                    const ObjInstance *in = as_instance(samp[b]);
                    for (int32_t f = 0; f < in->klass->num_fields && f < in->num_fields; f++)
                        if (in->klass->field_names[f] == as_string(*kn))
                            v = in->fields[f];
                }
                break;
            }
            case OP_GETINDEX:
                if (is_array(samp[b]) && arr_count(as_array(samp[b])) > 0)
                    v = as_array(samp[b])->data[0];
                break;
            case OP_GETGLOBAL: case OP_GETGLOBAL_AUG: v = (*vm->globals_address())[ZEN_BX(i)]; break;
            case OP_GETUPVAL:
            {
                /* the value now, when the top frame runs this function (a loop compiled at its back edge); else
                ** not known until a check fails (hints) */
                const ObjFiber *fb = *vm->current_fiber_address();
                const CallFrame *top = fb && fb->frame_count > 0 ? &fb->frames[fb->frame_count - 1] : nullptr;
                if (top && top->func == fn && top->upvalues && b < fn->upvalue_count && top->upvalues[b])
                    v = *top->upvalues[b]->location;
                break;
            }
            case OP_FORPREP:
                for (int k = 0; k < 4 && a + k < 256; k++)
                    samp[a + k] = val_int(0);
                return;
            case OP_GETFIELD_MUL: case OP_GETFIELD_SUB:
            {
                /* the field, then the whole MUL / SUB of word 2 */
                samp[a] = fsamp(b, c);
                const uint32_t i2 = fn->code[pc + 1];
                const int b2 = ZEN_B(i2), c2 = ZEN_C(i2);
                samp[ZEN_A(i2)] = isf(b2) || isf(c2) ? val_float(0) : val_int(0);
                return;
            }
            /* calls: not known (a loop keeps what the register held at its back edge, likely the same call's) */
            case OP_CALLMOD:
                if (pc == inl_result_pc)
                    v = inl_result; /* math.sqrt as sqrtsd */
                else if (!func_mode)
                    v = back[a];
                break;
            case OP_CALL: case OP_CALLGLOBAL:
            case OP_INVOKE: case OP_INVOKE_VT: case OP_INVOKE_R: case OP_INVOKE_VT_R:
                if (pc == inl_result_pc)
                    v = inl_result; /* a method run inline: what its returns gave */
                else if (ZEN_OP(i) == OP_CALLGLOBAL && is_class((*vm->globals_address())[ZEN_BX(fn->code[pc + 1])]))
                    v = instance_sample(as_class((*vm->globals_address())[ZEN_BX(fn->code[pc + 1])]));
                else if (!func_mode)
                    v = back[a];
                break;
            case OP_CLOSURE: break; /* a new closure: no sample */
            default: return; /* jumps, stores, returns: no register written */
            }
            samp[a] = v;
        }

        /* The FORLOOP at `end`, with R[a] the counter, R[a+1] the iterations left, R[a+2] the step and R[a+3] the
        ** loop variable (all ints since FORPREP). If more are left: count down, step, copy, back to the body;
        ** else leave at the next instruction, nothing written (the interpreter does the same). */
        void forloop(int32_t pc)
        {
            const uint32_t i = fn->code[pc];
            const int a = ZEN_A(i);
            ld_int(RAX, a + 1);
            e.op_rax_imm8(5, 1); /* sub rax, 1 */
            branch(0x8E, pc + 1); /* left <= 0: done, on to the next instruction (out, for the outermost) */
            st_payload(a + 1, RAX);
            ld_int(RAX, a);
            if (mr(a + 2) >= 0)
                ld_int(RCX, a + 2), e.op_rax_rcx(0x01);
            else
                e.op_r_m(0x03, RAX, val(a + 2));
            st_payload(a, RAX);
            store_int(a + 3);
            state_fact(a, VAL_INT), state_fact(a + 1, VAL_INT), state_fact(a + 3, VAL_INT);
            branch(0, pc + 1 + ZEN_SBX(i));
        }

        /* The FOR_NEXT at pc (2 words: the second the signed jump back), as the interpreter's array path: R[B] a
        ** list, R[B+1] the next index; one more: R[A] = it, the index on, back to the body; none: on at pc + 2.
        ** Anything else (a generator, a string...) leaves before it runs. */
        void for_next(int32_t pc)
        {
            const uint32_t i = fn->code[pc];
            const int a = ZEN_A(i), b = ZEN_B(i);
            const int32_t out = pc | kGuardExit;
            e.cmp_byte(slot(b), VAL_OBJ);
            add_fix(e.jcc(0x85), out, true);
            e.load(RAX, val(b));
            e.byte(0x80), e.byte(0x38), e.byte(OBJ_ARRAY);                                      /* cmp byte [rax], OBJ_ARRAY */
            add_fix(e.jcc(0x85), out, true);
            e.byte(0x48), e.byte(0x63), e.byte(0x8F), e.u32((uint32_t)val(b + 1));               /* movsxd rcx, dword index */
            e.byte(0x48), e.byte(0x8B), e.byte(0x50), e.byte((uint8_t)offsetof(ObjArray, end));  /* mov rdx, [rax+end] */
            e.byte(0x48), e.byte(0x8B), e.byte(0x40), e.byte((uint8_t)offsetof(ObjArray, data)); /* mov rax, [rax+data] */
            e.byte(0x48), e.byte(0x29), e.byte(0xC2);                                           /* sub rdx, rax */
            e.byte(0x48), e.byte(0xC1), e.byte(0xFA), e.byte(4);                                /* sar rdx, 4 */
            e.byte(0x48), e.byte(0x39), e.byte(0xD1);                                           /* cmp rcx, rdx */
            branch(0x8D, pc + 2);                                                               /* jge: done */
            e.byte(0x48), e.byte(0xC1), e.byte(0xE1), e.byte(4);                                /* shl rcx, 4 */
            e.byte(0x48), e.byte(0x01), e.byte(0xC8);                                           /* add rax, rcx */
            e.byte(0x48), e.byte(0xC1), e.byte(0xF9), e.byte(4);                                /* sar rcx, 4 */
            e.copy16_from_rax(slot(a));
            e.byte(0x48), e.byte(0xFF), e.byte(0xC1);                                           /* inc rcx */
            e.byte(0x48), e.byte(0x89), e.byte(0xC8);                                           /* mov rax, rcx */
            store_int(b + 1);
            state_fact(b + 1, VAL_INT);
            branch(0, pc + 2 + (int32_t)fn->code[pc + 1]);
        }

        /* Whether the code from pc goes straight (no jump, at most 32 instructions) to a RAISE inside the region:
        ** then *after is the pc after that RAISE */
        bool cold_run(int32_t pc, int32_t *after) const
        {
            const int32_t limit = func_mode ? end + 1 : end;
            for (int n = 0; n < 32 && pc < limit; n++)
            {
                const uint32_t ins = fn->code[pc];
                switch ((OpCode)ZEN_OP(ins))
                {
                case OP_RAISE:
                    *after = pc + 1;
                    return true;
                case OP_JMP: case OP_JMPIF: case OP_JMPIFNOT: case OP_RETURN: case OP_RETURNNIL: case OP_RESUME:
                case OP_YIELD: case OP_FOR_ITER: case OP_FSTRJMP: case OP_LTJMPIFNOT: case OP_LEJMPIFNOT:
                case OP_FORPREP: case OP_FORLOOP: case OP_ITER_ELEM: case OP_HALT: case OP_LTIJMPIFNOT:
                case OP_LEIJMPIFNOT: case OP_GTIJMPIFNOT: case OP_GEIJMPIFNOT: case OP_JMPIFNIL: case OP_JMPIFNOTNIL:
                case OP_JMPIFEQNIL: case OP_JMPIFNEQNIL: case OP_FOR_NEXT: case OP_EQIJMPIFNOT: case OP_NEIJMPIFNOT:
                case OP_EQJMPIFNOT: case OP_NEJMPIFNOT: case OP_NEXT: case OP_ITER: case OP_LTKJMPIFNOT:
                case OP_LEKJMPIFNOT: case OP_GTKJMPIFNOT: case OP_GEKJMPIFNOT: case OP_ZIPNEXT:
                    return false;
                default:
                    pc += instruction_word_count(ins);
                }
            }
            return false;
        }

        /* one pass over the region (see kt) */
        bool emit_pass(const Value *samp0, const uint8_t *entry_used)
        {
            e.len = 0;
            e.oom = false;
            nfix = 0;
            nepi = 0;
            cache_broken = false;
            memset(e.wt, 0, sizeof e.wt);
            e.whi = 0;
            memset(e.dirty, 0, sizeof e.dirty);
            memset(kt, 0, sizeof kt);
            memset(icount, 0, sizeof icount);
            memset(fcount, 0, sizeof fcount);
            calls_out = false;
            nbfact = 0;
            for (int r = 0; r < 256; r++)
                samp[r] = samp0[r];
            for (int k = 0; k < ntg; k++)
                tg[k].any_cur = tg[k].fall = tg[k].labeled = tg[k].v_cur = false;
            late_target = false;
            /* the virtual objects: none, or a method's arguments that come in virtual */
            memset(vr, 0, sizeof vr);
            memset(shp, 0, sizeof shp);
            vhi = 0;
            v_unsettled = v_arg_escaped = false;
            vret_slot = -1, vret_all = true, vret_any = false, ret_shape_seen = false;
            v_res = v_clobber = -1;
            if (vnext)
                *vnext = vnext_start;
            ncand = nanyv = 0, cand_seen = cand_rec = false;
            if (!inl && !func_mode)
            {
                memset(carry_own, 0, sizeof carry_own);
                for (int k = 0; k < ncarry && v_on; k++)
                    carry_own[carry[k].slot] = 1;
            }
            for (int k = 0; k < 8 && func_mode; k++)
                if (shin[k].k)
                    shp[k] = shin[k], vmark(k);
            for (int k = 0; k < nvin && v_on; k++)
                vr[vin[k].r] = true, vslot[vin[k].r] = vin[k].slot, shp[vin[k].r] = vin[k].s, vmark(vin[k].r);

            /* the entry: its checks (what the code assumes from its start), then on to the back edge's code (a
            ** loop's runs start at its FORLOOP, FOR_NEXT or JMP) or into the function */
            const int32_t entry_pc = func_mode ? body : end;
            /* the prologue: the GPRs that keep registers saved (rsp stays 16-aligned for the calls) */
            static const int kSaved[5] = {3, 12, 13, 14, 15}; /* rbx, r12..r15 */
            for (int k = 0; k < nsaved; k++)
                push(kSaved[k]);
            if (nsaved & 1)
                e.byte(0x48), e.byte(0x83), e.byte(0xEC), e.byte(8); /* sub rsp, 8 */
            uint8_t eg[256];
            for (int r = 0; r < 256; r++)
                eg[r] = blind || (entry_used && entry_used[r] != entry[r]) ? 0 : entry[r];
            for (int r = 0; r < 256; r++)
                if (eg[r])
                {
                    e.cmp_byte(slot(r), (uint8_t)(eg[r] - 1));
                    add_fix(e.jcc(0x85), entry_pc | kGuardExit | kEntryExit, true);
                }
            for (int k = 0; k < ncache && use_cache; k++)
                e.dirty[cache_r[k]] = 1;
            reload_dirty(); /* the machine registers from R[] */
            memset(e.dirty, 0, sizeof e.dirty);
            size_t enter = 0;
            if (func_mode)
            {
                memcpy(kt, eg, 256);
                dead = false;
            }
            else
            {
                if (v_on && ncarry)
                    carry_in();
                arrive(end, eg);
                if (v_on)
                {
                    VEnt ex[kMaxV];
                    v_edge(end, ex); /* (none alive at the entry but the carried ones, assumed there) */
                    cand_rec = true; /* (the ways to the back edge from here on) */
                }
                enter = e.jmp();
                dead = true;
            }

            for (int32_t pc = body; func_mode ? pc <= end : pc < end;)
            {
                if (v_on && !dead && tix[pc - body] >= 0)
                {
                    /* falling into a jump target: what it does not assume made real before its label */
                    VEnt ex[kMaxV];
                    const int n = v_edge(pc, ex);
                    VMove mv[kMaxV];
                    const int nmv = nvmove;
                    memcpy(mv, vmove, sizeof(VMove) * (size_t)nmv);
                    if (n)
                        materialize(ex, n, pc);
                    emit_vmoves(mv, nmv);
                }
                label[pc - body] = (int32_t)e.len;
                cur_pc = pc;
                at_label(pc);
                if (v_on)
                    v_at_label(pc);
                if (pc == seen_pc && seen)
                    for (int r = 0; r < fn->num_regs && r < 256; r++)
                        samp[r] = seen[r]; /* what the registers held when this instruction's check failed */
                if (ji)
                    for (int h = 0; h < ji->nhints; h++)
                        if (ji->hints[h].pc == pc)
                            samp[ji->hints[h].reg] = ji->hints[h].v;
                int32_t after_raise;
                if (cold_run(pc, &after_raise))
                {
                    /* (its labels assume nothing virtual: made real here first) */
                    if (v_on)
                    {
                        if (vlive())
                            materialize_all(pc); /* (after the label: every way in has these, its assumption) */
                        for (int32_t p = pc; p < after_raise; p += instruction_word_count(fn->code[p]))
                            v_force_empty(p);
                    }
                    /* straight on to a `raise`: cold, every instruction an exit to the interpreter (a jump into the
                    ** middle still finds its label) */
                    for (int32_t p = pc; p < after_raise; p += instruction_word_count(fn->code[p]))
                    {
                        label[p - body] = (int32_t)e.len;
                        add_fix(e.jmp(), p, true);
                    }
                    pc = after_raise;
                    memset(kt, 0, sizeof kt);
                    dead = true;
                    continue;
                }
                {
                    const uint32_t w = fn->code[pc];
                    const int ops[3] = {ZEN_A(w), ZEN_B(w), ZEN_C(w)};
                    for (int k = 0; k < 3; k++)
                        if (ops[k] < fn->num_regs && ops[k] < 256)
                            icount[ops[k]] += kint(ops[k]), fcount[ops[k]] += kflt(ops[k]);
                }
                v_check(pc);
                pure_a = false;
                const int words = instruction(pc);
                if (words > 0)
                    learn(pc);
                if (words > 0)
                    v_after(pc);
                if (words == 0)
                {
                    why = "opcode";
                    if (g_verbose)
                        fprintf(stderr, "[jit] %s pc %d: opcode %d not compiled\n",
                                fn->name ? fn->name->chars : "<script>", pc, ZEN_OP(fn->code[pc]));
                    return false;
                }
                after_instruction(pc);
                pc += words;
                if (pc > end + (func_mode ? 1 : 0))
                {
                    why = "shape";
                    return false;
                }
            }
            if (!func_mode)
            {
                /* the back edge's code is also where the entry lands (nothing virtual there): what falls into it
                ** made real first */
                if (v_on && !dead)
                {
                    VEnt ex[kMaxV];
                    const int n = v_edge(end, ex);
                    VMove mv[kMaxV];
                    const int nmv = nvmove;
                    memcpy(mv, vmove, sizeof(VMove) * (size_t)nmv);
                    if (n)
                        materialize(ex, n, end);
                    emit_vmoves(mv, nmv);
                }
                label[end - body] = (int32_t)e.len;
                cur_pc = end;
                at_label(end);
                if (v_on)
                    v_at_label(end);
                e.patch32(enter + 0, (uint32_t)((int32_t)e.len - (int32_t)(enter + 4)));
                if (ZEN_OP(fn->code[end]) == OP_FOR_NEXT)
                    for_next(end);
                else if (ZEN_OP(fn->code[end]) == OP_JMP)
                    branch(0, body); /* a `while`'s back edge: on to its condition */
                else
                    forloop(end);
                after_instruction(end);
            }
            return !e.oom;
        }

        bool translate()
        {
            const int32_t n = end - body + 1;
            label = (int32_t *)malloc(sizeof(int32_t) * (size_t)n);
            tix = (int32_t *)malloc(sizeof(int32_t) * (size_t)n);
            if (!label || !tix)
                return false;
            for (int32_t p = 0; p < n; p++)
                label[p] = -1, tix[p] = -1;
            no_capture = true;
            for (int32_t pc = 0; pc < fn->code_count; pc += instruction_word_count(fn->code[pc]))
                if (ZEN_OP(fn->code[pc]) == OP_CLOSURE)
                    no_capture = false;
            if (v_on)
                liveness();
            if (v_on && !func_mode && !inl && !no_entry)
                find_invariants();

            /* the types assumed at the entry: ints and floats of the back edge's registers (a loop) or of the
            ** arguments (a function); kept only where the code keeps them */
            Value samp0[256];
            for (int r = 0; r < 256; r++)
                samp0[r] = samp[r];
            memset(entry, 0, sizeof entry);
            for (int r = 0; r < 256 && r < fn->num_regs && !no_entry; r++)
                if ((!func_mode || r <= fn->arity) && (samp[r].type == VAL_INT || samp[r].type == VAL_FLOAT))
                    entry[r] = (uint8_t)(samp[r].type + 1);
            if (!func_mode)
            {
                /* the first pass takes the body's start as the entry has it (a guess the passes check) */
                const int ix = target_of(body);
                if (ix < 0)
                    return false;
                memcpy(tg[ix].prev, entry, 256);
                tg[ix].any_prev = true;
            }
            uint8_t entry_used[256];
            bool have_entry_used = false;
            for (int pass = 0;; pass++)
            {
                if (pass == 8)
                    blind = true, v_on = false; /* not settled: no facts at all, nothing virtual */
                if (!emit_pass(samp0, have_entry_used ? entry_used : nullptr))
                    return false;
                if (blind)
                    break;
                bool settled = !late_target && !v_unsettled;
                for (int k = 0; k < ntg; k++)
                    if (tg[k].v_cur)
                    {
                        memcpy(tg[k].vp, tg[k].vc, sizeof(VEnt) * (size_t)tg[k].nvc);
                        tg[k].nvp = tg[k].nvc, tg[k].v_prev = true;
                    }
                if (!func_mode && !inl && v_on && !no_entry && !carry_off)
                {
                    const bool grew = ncarry == 0;
                    if (carry_next())
                    {
                        if (pass >= 4)
                        {
                            /* not settling: none carried, the passes left for the rest */
                            ncarry = 0, carry_off = true;
                            for (int k = 0; k < ntg; k++)
                                tg[k].v_prev = false;
                        }
                        settled = false;
                        for (int k = 0; k < ntg && grew; k++)
                            tg[k].v_prev = false; /* (assumed from what comes now) */
                    }
                    if (g_verbose && ncarry && settled)
                        fprintf(stderr, "[jit] %s: loop at pc %d carries %d virtual%s\n", fn->name ? fn->name->chars : "<script>",
                                end, ncarry, ncarry > 1 ? "s" : "");
                }
                for (int k = 0; k < ntg; k++)
                {
                    Target &t = tg[k];
                    uint8_t act[256];
                    bool have = t.fall;
                    if (t.fall)
                        memcpy(act, t.fall_kt, 256);
                    if (t.any_cur)
                        have ? meet(act, t.cur) : (void)memcpy(act, t.cur, 256), have = true;
                    if (have && t.labeled)
                        for (int r = 0; r < 256; r++)
                            if (t.used[r] && t.used[r] != act[r])
                                settled = false;
                    if (t.any_cur)
                        t.any_prev ? meet(t.prev, t.cur) : (void)memcpy(t.prev, t.cur, 256), t.any_prev = true;
                }
                const int ex = tix[(func_mode ? body : end) - body];
                if (ex >= 0 && tg[ex].labeled)
                {
                    if (have_entry_used && memcmp(entry_used, tg[ex].used, 256) != 0)
                        settled = false; /* fewer entry checks: once more, so the code matches them */
                    memcpy(entry_used, tg[ex].used, 256);
                    have_entry_used = true;
                }
                if (settled)
                    break;
                for (int32_t p = 0; p < n; p++)
                    label[p] = -1;
            }
            if (!blind && !inl && choose_cache())
            {
                /* once more with the machine registers (the same facts: nothing it reads changed) */
                use_cache = true;
                for (int32_t p = 0; p < n; p++)
                    label[p] = -1;
                if (!emit_pass(samp0, have_entry_used ? entry_used : nullptr))
                    return false;
                if (cache_broken)
                {
                    use_cache = false;
                    nsaved = ncache = 0;
                    for (int32_t p = 0; p < n; p++)
                        label[p] = -1;
                    if (!emit_pass(samp0, have_entry_used ? entry_used : nullptr))
                        return false;
                }
            }

            /* exit stubs, one per distinct pc, then every jump patched */
            for (int f = 0; f < nfix; f++)
            {
                int32_t dest;
                if (fix[f].exit)
                {
                    int prev = -1;
                    for (int g = 0; g < f && prev < 0; g++)
                        if (fix[g].exit && fix[g].target == fix[f].target && fix[g].snap == fix[f].snap)
                            prev = g;
                    if (prev >= 0)
                    {
                        /* the stub of the earlier one: read back where its rel32 points */
                        const size_t at = fix[prev].at;
                        const int32_t rel = (int32_t)(fix[prev].at + 4) +
                                            (int32_t)((uint32_t)e.buf[at] | ((uint32_t)e.buf[at + 1] << 8) |
                                                      ((uint32_t)e.buf[at + 2] << 16) | ((uint32_t)e.buf[at + 3] << 24));
                        dest = rel;
                    }
                    else
                    {
                        dest = (int32_t)e.len;
                        if (fix[f].snap)
                            emit_materialize(fix[f].snap);
                        emit_ret(fix[f].target);
                    }
                }
                else
                {
                    dest = label[fix[f].target - body];
                    if (dest < 0)
                    {
                        why = "jump into an instruction";
                        return false;
                    }
                }
                e.patch32(fix[f].at, (uint32_t)(dest - (int32_t)(fix[f].at + 4)));
            }
            if (inl)
                inline_tails();
            if (nsaved)
            {
                /* the epilogue: the saved GPRs back, eax already set */
                for (int k = 0; k < nepi; k++)
                    patch_here(epi[k]);
                static const int kSaved[5] = {3, 12, 13, 14, 15};
                if (nsaved & 1)
                    e.byte(0x48), e.byte(0x83), e.byte(0xC4), e.byte(8); /* add rsp, 8 */
                for (int k = nsaved - 1; k >= 0; k--)
                    pop(kSaved[k]);
                e.byte(0xC3);
            }
            return !e.oom;
        }

        /* the registers kept in machine registers: the most used while known as ints (5 GPRs) and floats (8 xmm),
        ** from the counts of the last pass */
        bool choose_cache()
        {
            static const int kSaved[5] = {3, 12, 13, 14, 15};
            memset(mreg, -1, sizeof mreg);
            ncache = nsaved = 0;
            int nx = 0;
            for (;;)
            {
                int best = -1;
                int32_t bc = 1; /* at least 2 uses */
                for (int r = 0; r < 256; r++)
                    if (mreg[r] < 0 && std::max(icount[r], fcount[r]) > bc)
                    {
                        const bool f = fcount[r] > icount[r];
                        if ((f && nx < 8) || (!f && nsaved < 5))
                            best = r, bc = std::max(icount[r], fcount[r]);
                    }
                if (best < 0)
                    break;
                if (fcount[best] > icount[best])
                    mreg[best] = (int8_t)(16 + 8 + nx++);
                else
                    mreg[best] = (int8_t)kSaved[nsaved++];
                cache_r[ncache++] = best;
            }
            return ncache > 0;
        }
    };
    } /* namespace: the emitter and the translator are this file's alone (the bytecode compiler has a zen::Emitter
    ** too: one name for both made the linker keep one inline ~Emitter for the two, run on the other's layout) */

    /* the operands of the instruction at pc (its B and C registers), as R holds them now: hints for every later
    ** compile of fn */
    static void record_hints(VM *vm, ObjFunc *fn, int32_t pc, const Value *R)
    {
        JitInfo *ji = fn->jit;
        if (!ji || pc < 0 || pc >= fn->code_count)
            return;
        const uint32_t i = fn->code[pc];
        const int regs[2] = {(int)ZEN_B(i), (int)ZEN_C(i)};
        for (int k = 0; k < 2; k++)
        {
            const int r = regs[k];
            if (r >= fn->num_regs || r >= 256 || (k == 1 && r == regs[0]))
                continue;
            int h = 0;
            while (h < ji->nhints && !(ji->hints[h].pc == pc && ji->hints[h].reg == r))
                h++;
            if (h == ji->nhints)
            {
                if (ji->nhints < kMaxHints)
                    ji->nhints++;
                else
                    h = ji->next_hint, ji->next_hint = (ji->next_hint + 1) % kMaxHints;
            }
            ji->hints[h].pc = pc;
            ji->hints[h].reg = r;
            ji->hints[h].v = R[r];
            if (R[r].type == VAL_OBJ)
                gc_write_barrier(&vm->get_gc(), (Obj *)fn, R[r].as.obj); /* fn may be black already */
        }
    }

    void jit_mark(GC *gc, ObjFunc *fn)
    {
        if (fn->jit)
        {
            for (int h = 0; h < fn->jit->nhints; h++)
                gc_mark_value(gc, fn->jit->hints[h].v);
            for (int p = 0; p < fn->jit->npins; p++)
                gc_mark_obj(gc, fn->jit->pins[p]);
        }
    }

    /* Compile l again after its checks kept failing at pc? Each recompile takes the types seen there (hints), so a
    ** new pc is progress (a whole function only meets its next failing pc once the earlier ones pass: they leave it
    ** for the interpreter); a pc that failed before means the hints did not help: twice at most. */
    static bool may_recompile(JitLoop *l, int32_t pc)
    {
        for (int k = 0; k < l->nfail; k++)
            if (l->fail_pcs[k] == pc)
                return ++l->repeats <= kMaxRecompiles;
        if (l->nfail == 16)
            return false;
        l->fail_pcs[l->nfail++] = pc;
        return true;
    }

    /* RW pages filled, then made RX: never writable and executable at once */
    static JitLoopFn install(const uint8_t *code, size_t len, size_t *mapped)
    {
        const size_t page = (size_t)sysconf(_SC_PAGESIZE);
        const size_t size = (len + page - 1) / page * page;
        void *mem = mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (mem == MAP_FAILED)
            return nullptr;
        memcpy(mem, code, len);
        if (mprotect(mem, size, PROT_READ | PROT_EXEC) != 0)
        {
            munmap(mem, size);
            return nullptr;
        }
        *mapped = size;
        return (JitLoopFn)mem;
    }

    static void compile(VM *vm, ObjFunc *fn, JitLoop *loop, const Value *R, int32_t seen_pc = -1)
    {
        loop->state = JIT_FAILED;
        const uint32_t i = fn->code[loop->pc];
        Translator t;
        t.vm = vm;
        t.fn = fn;
        t.owner = loop;
        t.seen_pc = seen_pc;
        t.seen = R;
        t.ji = fn->jit;
        t.v_setup(fn->jit);
        t.no_entry = loop->entry_off;
        for (int r = 0; r < 256; r++)
            t.back[r] = t.samp[r] = r < fn->num_regs ? R[r] : val_nil_bare();
        t.end = loop->pc;
        if (ZEN_OP(i) == OP_FOR_NEXT && !is_array(R[ZEN_B(i)]))
            return; /* a generator, a string...: the interpreter's */
        t.body = ZEN_OP(i) == OP_FOR_NEXT ? loop->pc + 2 + (int32_t)fn->code[loop->pc + 1] : loop->pc + 1 + ZEN_SBX(i);
        if (t.body < 0 || t.body > t.end || !t.translate())
            return;
        loop->code = install(t.e.buf, t.e.len, &loop->code_bytes);
        if (!loop->code)
            return;
        loop->state = JIT_COMPILED;
        perf_map((const void *)loop->code, t.e.len, fn, "loop@", loop->pc);
        if (g_verbose)
            fprintf(stderr, "[jit] %s: loop pcs %d..%d, %zu bytes\n", fn->name ? fn->name->chars : "<script>",
                    t.body, t.end, t.e.len);
        if (g_dump_dir)
        {
            char path[512];
            snprintf(path, sizeof path, "%s/%s_%d.bin", g_dump_dir, fn->name ? fn->name->chars : "script", loop->pc);
            FILE *f = fopen(path, "wb");
            if (f)
            {
                fwrite(t.e.buf, 1, t.e.len, f);
                fclose(f);
            }
        }
    }

    static void release(JitLoop *loop)
    {
        if (loop->code)
            munmap((void *)loop->code, loop->code_bytes);
        loop->code = nullptr;
        loop->fast_nargs = -1;
    }

    /* Whether fn has a loop worth a look at every back edge: compiled, or to be compiled again now. Once its last
    ** loop is given up the counter goes back to the threshold; else each back edge would come here only to hear no
    ** (a loop given up after its recompiles made the whole function slower than the plain interpreter). */
    static void refresh(JitInfo *ji)
    {
        ji->any_compiled = false;
        for (int k = 0; k < ji->count; k++)
            if (ji->loops[k].state == JIT_COMPILED || (ji->loops[k].state == JIT_WARM && ji->loops[k].recompiles > 0))
                ji->any_compiled = true;
    }

    /* l's methods run inline kept leaving (their checks fail, or they need a frame): its code goes, the next compile
    ** calls them the general way. Not while a run of it is still on the C stack. */
    static bool drop_inline(ObjFunc *fn, JitLoop *l)
    {
        if (l->inline_exits < kMaxInlineExits || l->active != 0)
            return false;
        if (g_verbose)
            fprintf(stderr, "[jit] %s: methods run inline keep leaving, compiled again%s\n",
                    fn->name ? fn->name->chars : "<script>", l->inline_retries ? " without them" : "");
        l->inline_exits = 0;
        l->no_inline = l->inline_retries++ > 0; /* once more with the hints those exits left, then without */
        release(l);
        l->state = JIT_WARM;
        return true;
    }

    ZEN_JIT_CALLER int32_t jit_backedge(VM *vm, ObjFunc *fn, int32_t pc, Value *R)
    {
        read_settings();
        JitInfo *ji = fn->jit;
        if (!ji)
        {
            ji = (JitInfo *)calloc(1, sizeof(JitInfo));
            if (!ji)
            {
                fn->jit_counter = 0x7fffffff;
                return -1;
            }
            ji->func.fast_nargs = -1; /* not compiled whole: compiled callers must not call its (null) code */
            fn->jit = ji;
        }
        JitLoop *loop = nullptr;
        for (int k = 0; k < ji->count && !loop; k++)
            if (ji->loops[k].pc == pc)
                loop = &ji->loops[k];
        if (!loop)
        {
            if (ji->count == kMaxLoops)
            {
                fn->jit_counter = ji->any_compiled ? 1 : g_threshold;
                return -1;
            }
            loop = &ji->loops[ji->count++];
            loop->pc = pc;
            loop->state = JIT_WARM;
            loop->guard_exits = 0;
            loop->recompiles = 0;
            loop->nfail = 0;
            loop->repeats = 0;
            loop->entry_off = false;
            loop->code = nullptr;
            loop->active = 0;
            if (g_threshold > 1)
            {
                fn->jit_counter = ji->any_compiled ? 1 : g_threshold;
                return -1;
            }
        }
        if (loop->state == JIT_WARM)
        {
            compile(vm, fn, loop, R);
            refresh(ji);
        }
        fn->jit_counter = ji->any_compiled ? 1 : g_threshold;
        if (loop->state != JIT_COMPILED)
            return -1;
        /* a collection is due (a native allocated): the interpreter's FORLOOP has the safepoint */
        const GC &gc = vm->get_gc();
        if (gc.bytes_allocated > gc.next_gc)
            return -1;

        loop->active++;
        int32_t to = loop->code(R);
        loop->active--;
        if (drop_inline(fn, loop))
        {
            refresh(ji);
            fn->jit_counter = 1;
        }
        if (to & kGuardExit)
        {
            if (to & kEntryExit)
                loop->entry_off = true;
            to &= ~(kGuardExit | kEntryExit);
            /* what failed there, for the next compile: every exit, so one recompile learns all the pcs that failed */
            record_hints(vm, fn, to, R);
            /* not while an outer run of this code is still on the C stack (it called a native that came back) */
            if (++loop->guard_exits >= kMaxGuardExits && loop->active == 0)
            {
                /* the types changed (ints then floats): compile again with what the registers hold now, twice
                ** at most, then give up */
                const bool again = may_recompile(loop, to);
                if (g_verbose)
                    fprintf(stderr, "[jit] %s: loop at pc %d keeps failing its checks at pc %d, %s\n",
                            fn->name ? fn->name->chars : "<script>", pc, to, again ? "compiled again" : "given up");
                release(loop);
                loop->guard_exits = 0;
                loop->recompiles++;
                loop->state = JIT_FAILED;
                /* now, while R holds the very values that failed at `to` (a call's result is only guessed from
                ** the back edge, where its register may hold something else) */
                if (again)
                    compile(vm, fn, loop, R, to);
                refresh(ji);
                fn->jit_counter = ji->any_compiled ? 1 : g_threshold;
            }
        }
        return to;
    }

    /* ---- whole functions, called from compiled code (VM::jit_call_closure) ---- */

    static JitInfo *info_of(ObjFunc *fn)
    {
        if (!fn->jit)
        {
            fn->jit = (JitInfo *)calloc(1, sizeof(JitInfo));
            if (fn->jit)
                fn->jit->func.fast_nargs = -1;
        }
        return fn->jit;
    }

    static void compile_function(VM *vm, ObjFunc *fn, JitLoop *f, const Value *args, int nargs)
    {
        f->state = JIT_FAILED;
        if (fn->code_count < 1 || fn->code_count >= (1 << 19)) /* a RETURN's pc goes in 19 bits (jit_return_pc) */
            return;
        Translator t;
        t.vm = vm;
        t.fn = fn;
        t.owner = f;
        t.func_mode = true;
        t.ji = fn->jit;
        t.v_setup(fn->jit);
        t.no_entry = f->entry_off;
        for (int r = 0; r < 256; r++)
            t.samp[r] = r < nargs ? args[r] : val_nil_bare();
        t.body = 0;
        t.end = fn->code_count - 1;
        if (!t.translate())
            return;
        f->code = install(t.e.buf, t.e.len, &f->code_bytes);
        if (!f->code)
            return;
        f->state = JIT_COMPILED;
        perf_map((const void *)f->code, t.e.len, fn, "func", 0);
        if (g_dump_dir)
        {
            char path[512];
            snprintf(path, sizeof path, "%s/%s_func.bin", g_dump_dir, fn->name ? fn->name->chars : "script");
            FILE *df = fopen(path, "wb");
            if (df)
            {
                fwrite(t.e.buf, 1, t.e.len, df);
                fclose(df);
            }
        }
        f->fast_nargs = (fn->generic_arity | fn->default_count | (int32_t)fn->is_generator) == 0 ? fn->arity : -1;
        if (g_verbose)
            fprintf(stderr, "[jit] %s: whole function, %zu bytes\n", fn->name ? fn->name->chars : "<script>", t.e.len);
    }

    JitCodeFn jit_function(VM *vm, ObjFunc *fn, const Value *args, int nargs, bool *failed)
    {
        read_settings();
        *failed = false;
        JitInfo *ji = info_of(fn);
        if (!ji)
        {
            *failed = true;
            return nullptr;
        }
        JitLoop *f = &ji->func;
        if (f->state == JIT_COMPILED)
            return f->code;
        if (f->state == JIT_FAILED)
        {
            *failed = true;
            return nullptr;
        }
        if (f->recompiles == 0 && ++ji->calls < g_threshold)
            return nullptr; /* cold: the interpreter runs it */
        compile_function(vm, fn, f, args, nargs);
        if (f->state != JIT_COMPILED)
        {
            *failed = true;
            return nullptr;
        }
        return f->code;
    }

    /* a whole function's code left at pc r through a failed check: recompiled or given up after too many */
    static void function_guard_exit(VM *vm, ObjFunc *fn, int32_t r, const Value *base)
    {
        JitLoop *f = &fn->jit->func;
        {
            record_hints(vm, fn, r, base);
            if (++f->guard_exits >= kMaxGuardExits && f->active == 0)
            {
                const bool again = may_recompile(f, r);
                if (g_verbose)
                    fprintf(stderr, "[jit] %s: whole function keeps failing its checks at pc %d, %s\n",
                            fn->name ? fn->name->chars : "<script>", r, again ? "compiled again" : "given up");
                release(f);
                f->guard_exits = 0;
                f->recompiles++;
                f->state = again ? JIT_WARM : JIT_FAILED;
            }
        }
    }

    ZEN_JIT_CALLER int32_t jit_run_function(VM *vm, ObjFunc *fn, JitCodeFn code, Value *base)
    {
        JitLoop *f = &fn->jit->func;
        f->active++;
        int32_t r = code(base);
        f->active--;
        drop_inline(fn, f);
        if (r & kGuardExit)
        {
            if (r & kEntryExit)
                f->entry_off = true;
            r &= ~(kGuardExit | kEntryExit);
            function_guard_exit(vm, fn, r, base);
        }
        return r;
    }

    int32_t jit_enter(VM *vm, ObjFunc *fn, Value *base)
    {
        const int32_t never = 0x7fffffff;
        if (__builtin_expect(fn->jit && fn->jit->func.state == JIT_COMPILED, 1))
        {
            JitLoop *f = &fn->jit->func;
            fn->jit_calls = 1;
            const int32_t r = jit_run_function(vm, fn, f->code, base);
            if (f->state == JIT_FAILED)
                fn->jit_calls = never;
            return r;
        }
        read_settings();
        if (g_threshold == never || fn->is_generator || fn->generic_arity || fn->num_regs > 256)
        {
            fn->jit_calls = never;
            return -1;
        }
        JitInfo *ji = info_of(fn);
        if (!ji)
        {
            fn->jit_calls = never;
            return -1;
        }
        JitLoop *f = &ji->func;
        /* cold: the calls left before jit_function compiles it, counted by fn->jit_calls */
        if (f->state == JIT_WARM && f->recompiles == 0 && ji->calls < g_threshold - 1)
        {
            fn->jit_calls = g_threshold - 1 - ji->calls;
            ji->calls = g_threshold - 1;
            return -1;
        }
        bool failed = false;
        const JitCodeFn code = jit_function(vm, fn, base, fn->num_regs, &failed);
        if (!code)
        {
            fn->jit_calls = failed ? never : 1;
            return -1;
        }
        fn->jit_calls = 1; /* every call comes here */
        const int32_t r = jit_run_function(vm, fn, code, base);
        if (f->state == JIT_FAILED)
            fn->jit_calls = never;
        return r;
    }

    /* Translator::script_call's function did not return: an error (frames and ips in place), frames left above
    ** (kJitReload), or it stopped at a pc itself: its frame, the top one, gets that ip (a failed check counts).
    ** JIT_CALL_ERROR or JIT_CALL_PUSHED. */
    static int jit_unfinished(VM *vm, int32_t r)
    {
        if (r & kJitErrorExit)
            return JIT_CALL_ERROR;
        if (r & kJitReload)
            return JIT_CALL_PUSHED;
        ObjFiber *fb = *vm->current_fiber_address();
        CallFrame *top = &fb->frames[fb->frame_count - 1];
        const int32_t pc = r & ~(kGuardExit | kEntryExit);
        top->ip = top->func->code + pc;
        if (r & kEntryExit)
            top->func->jit->func.entry_off = true;
        if (r & kGuardExit)
            function_guard_exit(vm, top->func, pc, top->base);
        return JIT_CALL_PUSHED;
    }

    /* An exit from a method run inline, its frame just made the top one: that frame gets the pc; a failed check
    ** leaves a hint for the method (the next inline translation of it reads them), but counts nothing against the
    ** method's own code (they count against owner, the code they left: drop_inline) */
    static void jit_inline_exit(VM *vm, int32_t r, JitLoop *owner)
    {
        /* enough: compiled callers stop calling owner's code directly, so the next call reaches drop_inline */
        if (++owner->inline_exits >= kMaxInlineExits)
            owner->fast_nargs = -1;
        ObjFiber *fb = *vm->current_fiber_address();
        CallFrame *top = &fb->frames[fb->frame_count - 1];
        const int32_t pc = r & ~(kGuardExit | kEntryExit);
        top->ip = top->func->code + pc;
        if (g_verbose)
            fprintf(stderr, "[jit] inline exit: %s pc %d%s%s\n", top->func->name ? top->func->name->chars : "?", pc,
                    (r & kGuardExit) ? " check" : "", (r & kEntryExit) ? " entry" : "");
        if ((r & kGuardExit) && !(r & kEntryExit))
            record_hints(vm, top->func, pc, top->base);
    }

    void jit_free(ObjFunc *fn)
    {
        if (!fn->jit)
            return;
        release(&fn->jit->func);
        for (int k = 0; k < fn->jit->count; k++)
            release(&fn->jit->loops[k]);
        for (int k = 0; k < fn->jit->nvsnaps; k++)
            free(fn->jit->vsnaps[k]);
        free(fn->jit->vsnaps);
        free(fn->jit->varea);
        free(fn->jit->vorigin);
        free(fn->jit);
        fn->jit = nullptr;
    }
}

#endif
