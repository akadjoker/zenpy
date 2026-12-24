/*
** vm_execute.inl — the interpreter loop. Included twice by vm_dispatch.cpp:
** as VM::execute_plain (ZEN_METERED 0), which is the loop and nothing else, and
** as VM::execute_metered (ZEN_METERED 1), which also counts instructions against
** a budget and looks at the host's stop request. A VM runs the metered one only
** after the host asked for a budget or for stop requests, so a VM that did not
** pays nothing for them.
*/

    void VM::ZEN_EXECUTE_NAME(ObjFiber *fiber)
    {
        /* Cache hot state em locals */
        CallFrame *frame = &fiber->frames[fiber->frame_count - 1];
        Instruction *ip = frame->ip;
        Value *R = frame->base;
        Value *K = frame->constants;
        ObjUpvalue **UV = frame->upvalues;
        /* OP_CALL and OP_CALLGLOBAL share one body (see op_call_shared);
        ** the decoded operands travel through these so the shared entry
        ** point does not jump over any initialised local. */
        int call_a = 0, call_nargs = 0, call_nresults = 0;
        /* OP_INVOKE's result count: read from C by OP_INVOKE itself, fixed
        ** at 1 by the _R forms (whose C is the receiver register). Every
        ** `goto op_invoke_entry` sets it first. */
        int invoke_nresults = 1;
        /* OP_RETURN and OP_RETURNNIL share one body; the instruction word
        ** travels through here (RETURNNIL substitutes `RETURN R[0], 1`). */
        uint32_t ret_word = 0;

/* `f(*xs)` takes a list as it is; any other iterable (a generator, a range,
** a string, an instance with __iter__) is collected into one first. */
#define SPREAD_AS_LIST(spread_val_)                                                             \
    if (!is_array(spread_val_))                                                                 \
    {                                                                                           \
        if (!(is_fiber(spread_val_) || is_range(spread_val_) || is_string(spread_val_) ||       \
              is_set(spread_val_) || is_map(spread_val_) ||                                     \
              (is_instance(spread_val_) && instance_iterable(spread_val_))))                    \
        {                                                                                       \
            RT_ERROR("argument unpacking requires a list");                                     \
        }                                                                                       \
        SAVE_IP();                                                                              \
        if (!zen_spread_to_array(this, spread_val_, &spread_val_))                              \
            ERROR_EXIT();                                                                       \
        LOAD_STATE();                                                                           \
    }

/* Macro para reload após CALL/RETURN (frame mudou) */
#define LOAD_STATE()                                \
    frame = &fiber->frames[fiber->frame_count - 1]; \
    ip = frame->ip;                                 \
    R = frame->base;                                \
    K = frame->constants;                           \
    UV = frame->upvalues /* every frame the VM pushes carries its closure */

/* Reload from a frame pointer already in hand (no fiber->frame_count round
** trip through memory: the store above would have to be forwarded to the
** load before any of the other loads can issue). */
#define LOAD_STATE_FROM(f_)     \
    frame = (f_);               \
    ip = frame->ip;             \
    R = frame->base;            \
    K = frame->constants;       \
    UV = frame->upvalues

/* Enter a frame just pushed: everything is still in registers. The frame is
** fully built (args in place, other registers cleared, stack_top set), which
** makes this the one place every script-closure call passes through — it
** doubles as the function-entry GC safe point (see ZEN_GC_SAFEPOINT, defined
** below; the macro body is only expanded at the use sites). */
#define ENTER_FRAME(nf_, fn_, cl_, base_) \
    frame = (nf_);                        \
    ip = (fn_)->code;                     \
    R = (base_);                          \
    K = (fn_)->constants;                 \
    UV = (cl_)->upvalues;                 \
    ZEN_GC_SAFEPOINT()

/* `def f(a, b=2, *rest)`: the regular parameters the call left out take their defaults before the extras are packed. */
#define FILL_VARARG_DEFAULTS(fn_, base_, nargs_, min_args_)                                              \
    do                                                                                                    \
    {                                                                                                     \
        if ((fn_)->default_count > 0)                                                                     \
            for (int di_ = (nargs_); di_ < (min_args_); di_++)                                            \
                (base_)[di_] = (fn_)->defaults[di_ - ((min_args_) - (fn_)->default_count)];               \
    } while (0)

#define SAVE_IP() frame->ip = ip

/* An error is over for this execute() when nothing catches it; with an exception
** in flight and a handler in one of its frames, the loop resumes at the handler. */
#define ERROR_EXIT() goto op_error

/* A native's results into the registers of the call. A count that does not
** fit what the call asks for (`a, b = s.split()`) is taken out of line. */
#define COPY_NATIVE_RESULTS(dst_, src_, nret_, nresults_)                                    \
    do                                                                                       \
    {                                                                                        \
        if (__builtin_expect((nresults_) > 1 && (nret_) != (nresults_), 0))             \
        {                                                                                    \
            SAVE_IP();                                                                       \
            if (!native_results_slow(this, dst_, src_, nret_, nresults_))                    \
                ERROR_EXIT();                                                                \
        }                                                                                    \
        else                                                                                 \
            copy_native_results(&gc_, dst_, src_, nret_, nresults_);                         \
    } while (0)

/* A call that produced one value in R[a_] where it was asked for several
** (`a, b = Point()`, `a, b = Struct(1, 2)`): the value is a sequence to
** unpack, or an error as in CPython. */
#define UNPACK_SINGLE_RESULT(a_, nresults_)                                                  \
    do                                                                                       \
    {                                                                                        \
        if (__builtin_expect((nresults_) > 1, 0))                                            \
        {                                                                                    \
            SAVE_IP();                                                                       \
            if (!zen_unpack_values(this, R[a_], &R[a_], (nresults_), -1))                    \
                ERROR_EXIT();                                                                \
        }                                                                                    \
    } while (0)

/* Save IP before runtime errors so stack traces report correct lines */
#define UNDEFINED_GLOBAL_ERROR(gi_)                                                         \
    do                                                                                      \
    {                                                                                       \
        const char *gname_ = global_names_[gi_] ? global_names_[gi_]->chars : "?";          \
        const char *colon_ = strrchr(gname_, ':');                                          \
        RT_ERROR("NameError: name '%s' is not defined", colon_ ? colon_ + 1 : gname_);      \
    } while (0)

/* `if obj:` with an instance whose class has __bool__ or __len__ runs it; everything else is is_truthy_full. */
#define ZEN_TRUTH(var_, value_)                                                              \
    do                                                                                       \
    {                                                                                        \
        const Value tv_ = (value_);                                                          \
        if (__builtin_expect(tv_.type == VAL_BOOL, 1))                                       \
            (var_) = tv_.as.boolean;                                                         \
        else if (__builtin_expect(is_instance(tv_), 0) && instance_has_truth_method(tv_))    \
        {                                                                                    \
            SAVE_IP();                                                                       \
            (var_) = instance_truth(tv_);                                                    \
            if (had_error_)                                                                  \
                ERROR_EXIT();                                                                \
            LOAD_STATE();                                                                    \
        }                                                                                    \
        else                                                                                 \
            (var_) = is_truthy_full(tv_);                                                    \
    } while (0)

/* A __hash__ or __eq__ that failed inside a dict or set operation raises where the operation is.
** A flag left by an error already raised and caught elsewhere (inside a native) is only cleared. */
#define ZEN_KEY_CHECK()                                   \
    do                                                    \
    {                                                     \
        if (__builtin_expect(key_error_, 0))              \
        {                                                 \
            key_error_ = false;                           \
            if (had_error_ || !is_nil(pending_exception_)) \
            {                                             \
                SAVE_IP();                                \
                ERROR_EXIT();                             \
            }                                             \
        }                                                 \
    } while (0)

#define RT_ERROR(...)               \
    do                              \
    {                               \
        SAVE_IP();                  \
        runtime_error(__VA_ARGS__); \
        ERROR_EXIT();               \
    } while (0)

/* A method that takes no arguments, called with some (the method name is in mname). */
#define NO_ARGS()                                                                                  \
    do                                                                                             \
    {                                                                                              \
        if (__builtin_expect(arg_count != 0, 0))                                                   \
            RT_ERROR("TypeError: %s() takes no arguments (%d given)", mname, arg_count);           \
    } while (0)

/* An int or a float: the fused field + arithmetic forms compute only these (bug 178). */
#define ZEN_INT_OR_FLOAT(v) ((uint8_t)((v).type - VAL_INT) <= (uint8_t)(VAL_FLOAT - VAL_INT))

/* A field read by index that was never assigned (or was deleted): the class's value if it has one, else the
** AttributeError a read by name gives (bug 134). Only a None takes the test past its first compare. */
#define ZEN_FIELD_PRESENT(inst, idx, v)                                                                       \
    do                                                                                                        \
    {                                                                                                         \
        if (__builtin_expect(is_missing_field(v), 0))                                                         \
        {                                                                                                     \
            (v) = instance_field((inst), (idx));                                                              \
            if (is_missing_field(v))                                                                          \
            {                                                                                                 \
                const ObjClass *fk_ = (inst)->klass;                                                          \
                RT_ERROR("AttributeError: '%s' object has no attribute '%s'", fk_->name->chars,               \
                         (idx) < fk_->num_fields && fk_->field_names[idx] ? fk_->field_names[idx]->chars : "?"); \
            }                                                                                                 \
        }                                                                                                     \
    } while (0)

/* A call with the wrong number of arguments is the caller's error: the frame already pushed for the callee goes first,
** or the trace would name the callee at line 0. */
#define ARG_COUNT_ERROR(...)        \
    do                              \
    {                               \
        fiber->frame_count--;       \
        RT_ERROR(__VA_ARGS__);      \
    } while (0)

/* GC safe point: between two instructions every live value sits in a
** register, a frame or a global, so a collection here can see all of
** them. alloc_obj deliberately never collects (a newborn is unrooted
** while it is being filled in), so this is where instance- and
** string-only workloads get collected at all. Natives run with the GC
** paused (pause_depth > 0), which also keeps a nested execute() started
** from inside a native from collecting under that native's C locals. */
#ifdef ZEN_DEBUG_STRESS_GC
#define ZEN_GC_SAFEPOINT()                                                     \
    do                                                                         \
    {                                                                          \
        if (gc_.pause_depth == 0 && gc_stress_due())                           \
        {                                                                      \
            SAVE_IP();                                                         \
            gc_collect(this);                                                  \
            ip = frame->ip;                                                    \
            if (__builtin_expect(had_error_, 0))                               \
                ERROR_EXIT();                                                  \
        }                                                                      \
    } while (0)
#else
#define ZEN_GC_SAFEPOINT()                                                     \
    do                                                                         \
    {                                                                          \
        if (__builtin_expect(gc_.bytes_allocated > gc_.next_gc, 0))            \
        {                                                                      \
            SAVE_IP();                                                         \
            gc_poll();                                                         \
            ip = frame->ip;                                                    \
            if (__builtin_expect(had_error_, 0))                               \
                ERROR_EXIT();                                                  \
        }                                                                      \
    } while (0)
#endif

/* Check that the fiber's data stack has room for a new frame */
#define CHECK_STACK_SPACE(fiber_, base_, num_regs_)                       \
    do                                                                    \
    {                                                                     \
        if ((base_) + (num_regs_) > (fiber_)->stack_end)                       \
        {                                                                 \
            RT_ERROR("stack overflow (data)");                            \
        }                                                                 \
    } while (0)

/* Aritmética helpers — use int64_t wrapping via unsigned cast to avoid UB */
/* int op int stays int; bool counts as 0/1 (True + True == 2, as in Python);
** anything else numeric goes through double; a non-number is an error, not
** a silent 0. */
#define ZEN_INTLIKE(v) ((v).type == VAL_INT || (v).type == VAL_BOOL)
#define ZEN_INTVAL(v) ((v).type == VAL_INT ? (v).as.integer : (int64_t)((v).as.boolean ? 1 : 0))
#define NUM_BINOP(op)                                                         \
    do                                                                        \
    {                                                                         \
        Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];                             \
        if (__builtin_expect(vb.type == VAL_INT && vc.type == VAL_INT, 1))    \
            R[ZEN_A(i)] = val_int((int64_t)((uint64_t)vb.as.integer           \
                                                op(uint64_t) vc.as.integer)); \
        else if (ZEN_INTLIKE(vb) && ZEN_INTLIKE(vc))                          \
            R[ZEN_A(i)] = val_int((int64_t)((uint64_t)ZEN_INTVAL(vb)          \
                                                op(uint64_t) ZEN_INTVAL(vc))); \
        else if (__builtin_expect(is_numeric_like(vb) && is_numeric_like(vc), 1)) \
            R[ZEN_A(i)] = val_float(to_number(vb) op to_number(vc));          \
        else                                                                  \
            RT_ERROR("unsupported operand type(s) for " #op ": '%s' and '%s'",    \
                     zen_type_name_of(vb), zen_type_name_of(vc));             \
    } while (0)

/* int op int that does not fit in 64 bits: OverflowError (as //, divmod and <<
** already do); the test is the CPU's overflow flag, the error is out of line. */
#define ZEN_INT_OVERFLOW(opstr, x, y)                                               \
    RT_ERROR("OverflowError: %lld " opstr " %lld does not fit in a 64-bit integer", \
             (long long)(x), (long long)(y))
#define ZEN_CHECKED(OVF, opstr, x, y, out)                     \
    do                                                         \
    {                                                          \
        const int64_t x_ = (x), y_ = (y);                      \
        if (__builtin_expect(OVF(x_, y_, &(out)), 0))          \
            ZEN_INT_OVERFLOW(opstr, x_, y_);                   \
    } while (0)
/* NUM_BINOP with the int results checked: OVF is mul_overflow_i64 */
#define NUM_BINOP_OVF(op, OVF)                                                \
    do                                                                        \
    {                                                                         \
        Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];                             \
        int64_t r_;                                                           \
        if (__builtin_expect(vb.type == VAL_INT && vc.type == VAL_INT, 1))    \
        {                                                                     \
            ZEN_CHECKED(OVF, #op, vb.as.integer, vc.as.integer, r_);          \
            R[ZEN_A(i)] = val_int(r_);                                        \
        }                                                                     \
        else if (ZEN_INTLIKE(vb) && ZEN_INTLIKE(vc))                          \
        {                                                                     \
            ZEN_CHECKED(OVF, #op, ZEN_INTVAL(vb), ZEN_INTVAL(vc), r_);        \
            R[ZEN_A(i)] = val_int(r_);                                        \
        }                                                                     \
        else if (__builtin_expect(is_numeric_like(vb) && is_numeric_like(vc), 1)) \
            R[ZEN_A(i)] = val_float(to_number(vb) op to_number(vc));          \
        else                                                                  \
            RT_ERROR("unsupported operand type(s) for " #op ": '%s' and '%s'",    \
                     zen_type_name_of(vb), zen_type_name_of(vc));             \
    } while (0)

/* A vector operand reached the slow branch of an arithmetic opcode:
** R[A] = vb <op> vc, or the error. */
#define VEC_BINOP(VOP, OPSTR)                                                 \
    do                                                                        \
    {                                                                         \
        Value vr_;                                                            \
        int vst_ = vec_arith(VOP, vb, vc, &vr_);                              \
        if (__builtin_expect(vst_ == 0, 1))                                   \
            R[ZEN_A(i)] = vr_;                                                \
        else if (vst_ == 2)                                                   \
            RT_ERROR((is_float(vb) || is_float(vc)) ? "float division by zero" : "division by zero");                                     \
        else                                                                  \
            RT_ERROR("unsupported operand type(s) for " OPSTR ": '%s' and '%s'",  \
                     zen_type_name_of(vb), zen_type_name_of(vc));             \
    } while (0)

#define BAD_OPERANDS(OPSTR)                                                    \
    RT_ERROR("TypeError: unsupported operand type(s) for %s: '%s' and '%s'", OPSTR, \
             zen_type_name_of(vb), zen_type_name_of(vc))
/* word1 of a constant-operand pair saw a non-number: the constant goes to the register word2
** reads (the operand of word2 that is not word1's B), and word2 runs. */
#define ZEN_CONST_DEOPT(constant)                                              \
    {                                                                          \
        const uint32_t w2_ = ip[1];                                            \
        R[ZEN_B(w2_) == ZEN_B(i) ? ZEN_C(w2_) : ZEN_B(w2_)] = (constant);      \
        NEXT();                                                                \
    }
#define BAD_NEG_OPERAND()                       \
    do                                          \
    {                                           \
        SAVE_IP();                              \
        negate_type_error(this, R[ZEN_B(i)]);   \
        ERROR_EXIT();                           \
    } while (0)

        /* =================================================================
        **  DISPATCH SETUP
        ** ================================================================= */

/* The metered loop takes one tick per instruction; op_meter runs when the chunk is used up. */
#if ZEN_METERED
#define ZEN_METER_TICK()                                      \
    do                                                        \
    {                                                         \
        if (__builtin_expect(--meter_left_ <= 0, 0))          \
            goto op_meter;                                    \
    } while (0)
#else
#define ZEN_METER_TICK() ((void)0)
#endif

#ifdef ZEN_COMPUTED_GOTO

        /* --- Computed goto (GCC/Clang) --- */
        static const void *const dispatch_table[] = {
            &&lbl_OP_LOADNIL,
            &&lbl_OP_LOADBOOL,
            &&lbl_OP_LOADK,
            &&lbl_OP_LOADI,
            &&lbl_OP_MOVE,
            &&lbl_OP_GETGLOBAL,
            &&lbl_OP_SETGLOBAL,
            &&lbl_OP_ADD,
            &&lbl_OP_SUB,
            &&lbl_OP_MUL,
            &&lbl_OP_DIV,
            &&lbl_OP_IDIV,
            &&lbl_OP_MOD,
            &&lbl_OP_POW,
            &&lbl_OP_NEG,
            &&lbl_OP_ADD_OBJ,
            &&lbl_OP_SUB_OBJ,
            &&lbl_OP_MUL_OBJ,
            &&lbl_OP_DIV_OBJ,
            &&lbl_OP_MOD_OBJ,
            &&lbl_OP_NEG_OBJ,
            &&lbl_OP_EQ_OBJ,
            &&lbl_OP_LT_OBJ,
            &&lbl_OP_LE_OBJ,
            &&lbl_OP_ADDI,
            &&lbl_OP_SUBI,
            &&lbl_OP_BAND,
            &&lbl_OP_BOR,
            &&lbl_OP_BXOR,
            &&lbl_OP_BNOT,
            &&lbl_OP_SHL,
            &&lbl_OP_SHR,
            &&lbl_OP_EQ,
            &&lbl_OP_LT,
            &&lbl_OP_LE,
            &&lbl_OP_NOT,
            &&lbl_OP_CONTAINS,
            &&lbl_OP_IS,
            &&lbl_OP_JMP,
            &&lbl_OP_JMPIF,
            &&lbl_OP_JMPIFNOT,
            &&lbl_OP_CALL,
            &&lbl_OP_CALLGLOBAL,
            &&lbl_OP_RETURN,
            &&lbl_OP_CLOSURE,
            &&lbl_OP_GETUPVAL,
            &&lbl_OP_SETUPVAL,
            &&lbl_OP_CLOSE,
            &&lbl_OP_NEWFIBER,
            &&lbl_OP_RESUME,
            &&lbl_OP_YIELD,
            &&lbl_OP_AWAIT,
            &&lbl_OP_FOR_ITER,
            &&lbl_OP_NEWARRAY,
            &&lbl_OP_NEWMAP,
            &&lbl_OP_NEWSET,
            &&lbl_OP_NEWBUFFER,
            &&lbl_OP_APPEND,
            &&lbl_OP_SETADD,
            &&lbl_OP_GETFIELD,
            &&lbl_OP_SETFIELD,
            &&lbl_OP_GETFIELD_IDX,
            &&lbl_OP_SETFIELD_IDX,
            &&lbl_OP_GETINDEX,
            &&lbl_OP_SETINDEX,
            &&lbl_OP_DELINDEX,
            &&lbl_OP_GETSLICE,
            &&lbl_OP_INVOKE,
            &&lbl_OP_INVOKE_VT,
            &&lbl_OP_SUPER_INVOKE,
            &&lbl_OP_NEWCLASS,
            &&lbl_OP_NEWINSTANCE,
            &&lbl_OP_GETMETHOD,
            &&lbl_OP_CLASSFIELD,
            &&lbl_OP_BUILDSTR,
            &&lbl_OP_STRADD,
            &&lbl_OP_FSTRJMP,
            &&lbl_OP_TOSTRING_OBJ,
            &&lbl_OP_LEN,
            &&lbl_OP_PRINT,
            &&lbl_OP_LTJMPIFNOT,
            &&lbl_OP_LEJMPIFNOT,
            &&lbl_OP_FORPREP,
            &&lbl_OP_FORLOOP,
            &&lbl_OP_GETFIELD_MUL,
            &&lbl_OP_GETFIELD_SUB,
            &&lbl_OP_ITER_ELEM,
            &&lbl_OP_EVAL,
            &&lbl_OP_ASSERT,
            &&lbl_OP_HALT,
            &&lbl_OP_IMPORT,
            &&lbl_OP_CLASSFIELDDEF,
            &&lbl_OP_GETGLOBAL_AUG,
            &&lbl_OP_SETGLOBAL_AUG,
            &&lbl_OP_CALL_GENERIC,
            &&lbl_OP_INVOKE_GENERIC,
            &&lbl_OP_CLASSFLATTEN,
            &&lbl_OP_CLASSSEAL,
            &&lbl_OP_INVOKE_VT_FAST,
            &&lbl_OP_FIELD_MULADD,
            &&lbl_OP_LTIJMPIFNOT,
            &&lbl_OP_LEIJMPIFNOT,
            &&lbl_OP_GTIJMPIFNOT,
            &&lbl_OP_GEIJMPIFNOT,
            &&lbl_OP_JMPIFNIL,
            &&lbl_OP_JMPIFNOTNIL,
            &&lbl_OP_JMPIFEQNIL,
            &&lbl_OP_JMPIFNEQNIL,
            &&lbl_OP_FOR_NEXT,
            &&lbl_OP_GETFIELD_IDXC,
            &&lbl_OP_SETFIELD_IDXC,
            &&lbl_OP_EQIJMPIFNOT,
            &&lbl_OP_NEIJMPIFNOT,
            &&lbl_OP_INVOKE_R,
            &&lbl_OP_INVOKE_VT_R,
            &&lbl_OP_EQJMPIFNOT,
            &&lbl_OP_NEJMPIFNOT,
            &&lbl_OP_NEXT,
            &&lbl_OP_RETURNNIL,
            &&lbl_OP_CLASSFIELD_R,
            &&lbl_OP_CLASSFIELDDEF_R,
            &&lbl_OP_LOADNAME,
            &&lbl_OP_KWTAKE,
            &&lbl_OP_RAISE,
            &&lbl_OP_CHKDEF,
            &&lbl_OP_UNPACK,
            &&lbl_OP_UNPACK_STAR,
            &&lbl_OP_INVOKE_N,
            &&lbl_OP_ITER,
            &&lbl_OP_ADD, /* OP_ADD_AUG */
            &&lbl_OP_MULI, &&lbl_OP_MODI, &&lbl_OP_IDIVI, &&lbl_OP_ADDK, &&lbl_OP_SUBK, &&lbl_OP_MULK, &&lbl_OP_MODK, &&lbl_OP_IDIVK, &&lbl_OP_DIVK, &&lbl_OP_RSUBK, &&lbl_OP_DELFIELD, &&lbl_OP_CALLMOD, &&lbl_OP_LTKJMPIFNOT, &&lbl_OP_LEKJMPIFNOT, &&lbl_OP_GTKJMPIFNOT, &&lbl_OP_GEKJMPIFNOT,
            &&lbl_OP_SUB, &&lbl_OP_BAND, &&lbl_OP_BOR, &&lbl_OP_BXOR, /* OP_SUB_AUG, OP_BAND_AUG, OP_BOR_AUG, OP_BXOR_AUG */
            &&lbl_OP_ZIPNEXT,
            &&lbl_OP_MUL, &&lbl_OP_DIV, &&lbl_OP_IDIV, &&lbl_OP_MOD, &&lbl_OP_POW, &&lbl_OP_SHL, &&lbl_OP_SHR, &&lbl_OP_ADDI, &&lbl_OP_SUBI, /* OP_MUL_AUG .. OP_SUBI_AUG */
            &&lbl_OP_COLD,
        };

        /* Same rule as s_opnames in debug.cpp, and worse when it breaks: a
        ** missing entry here shifts every later label, so DISPATCH() jumps
        ** into the wrong handler and the VM misbehaves with a clean build. */
        static_assert(sizeof(dispatch_table) / sizeof(dispatch_table[0]) == (size_t)OP_LAST + 1,
                      "dispatch_table is out of sync with the OpCode enum");

#ifdef ZEN_OPCODE_PROFILE
/* Per-opcode cycle profile (build with -DZEN_OPCODE_PROFILE). Every
** dispatch charges the cycles since the previous dispatch to the opcode
** that just ran, so the table shows where the interpreter's time goes
** without perf/valgrind. rdtsc adds a constant per dispatch; compare
** opcodes against each other, not against wall-clock. */
#define DISPATCH()                     \
    do                                 \
    {                                  \
        ZEN_METER_TICK();              \
        zen_prof_tick(ZEN_OP(*ip));    \
        goto *dispatch_table[ZEN_OP(*ip)]; \
    } while (0)
#elif ZEN_DEBUG_HOOK
#define DISPATCH()                     \
    do                                 \
    {                                  \
        ZEN_METER_TICK();              \
        goto *table[ZEN_OP(*ip)];      \
    } while (0)
#else
#define DISPATCH()                     \
    do                                 \
    {                                  \
        ZEN_METER_TICK();              \
        goto *dispatch_table[ZEN_OP(*ip)]; \
    } while (0)
#endif
#define CASE(op) lbl_##op:
#define NEXT()      \
    do              \
    {               \
        ++ip;       \
        DISPATCH(); \
    } while (0)

#if ZEN_DEBUG_HOOK
        /* While a debug hook is set every entry of the table in use goes
        ** through lbl_debug_hook first. Only a build with ZEN_DEBUG_HOOK has
        ** this; any other dispatches exactly as without a debugger. */
        static const void *debug_table[sizeof(dispatch_table) / sizeof(dispatch_table[0])];
        if (!debug_table[0])
            for (size_t d = 0; d < sizeof(debug_table) / sizeof(debug_table[0]); ++d)
                debug_table[d] = &&lbl_debug_hook;
        const void *const *table = debug_hook_ ? debug_table : dispatch_table;

        DISPATCH();

    lbl_debug_hook:
        SAVE_IP();
        debug_step(fiber);
        LOAD_STATE();
        table = debug_hook_ ? debug_table : dispatch_table;
        goto *dispatch_table[ZEN_OP(*ip)];
#else
        DISPATCH();
#endif

#else

/* --- Switch (portável) --- */
/* goto, not continue: NEXT() expands inside a do{...}while(0), where a
** continue leaves the do-while instead of the dispatch loop and drops into
** the next case — every opcode would run the one after it. A goto also
** survives the for/while a handler opens around its own NEXT(). */
#define DISPATCH() goto zen_dispatch_top
#define CASE(op) case op:
#define NEXT()                 \
    do                         \
    {                          \
        ++ip;                  \
        goto zen_dispatch_top; \
    } while (0)

        for (;;)
        {
        zen_dispatch_top:
            ZEN_METER_TICK();
#if ZEN_DEBUG_HOOK
            if (debug_hook_)
            {
                SAVE_IP();
                debug_step(fiber);
                LOAD_STATE();
            }
#endif

#define SWITCH_TOP       \
    switch (ZEN_OP(*ip)) \
    {
            SWITCH_TOP

#endif

        /* =================================================================
        **  OPCODES
        ** ================================================================= */

        CASE(OP_LOADNIL)
        {
            uint32_t i = *ip;
            R[ZEN_A(i)] = val_nil();
            NEXT();
        }

        CASE(OP_LOADBOOL)
        {
            uint32_t i = *ip;
            R[ZEN_A(i)] = val_bool(ZEN_B(i) != 0);
            if (ZEN_C(i))
                ++ip; /* skip next if C */
            NEXT();
        }

        CASE(OP_LOADK)
        {
            uint32_t i = *ip;
            R[ZEN_A(i)] = K[ZEN_BX(i)];
            NEXT();
        }

        CASE(OP_LOADI)
        {
            uint32_t i = *ip;
            R[ZEN_A(i)] = val_int(ZEN_SBX(i));
            NEXT();
        }

        CASE(OP_MOVE)
        {
            uint32_t i = *ip;
            R[ZEN_A(i)] = R[ZEN_B(i)];
            NEXT();
        }

        CASE(OP_GETGLOBAL)
        {
            uint32_t i = *ip;
            Value v = globals_[ZEN_BX(i)];
            /* A string read into a register can outlive this frame's view of
            ** it (locals, other frames) — mark it shared so in-place append
            ** never mutates something a register still holds. The AUG pair
            ** below is the one read that legitimately skips this. */
            if (__builtin_expect(is_obj(v) && is_string(v), 0))
                v.as.obj->flags |= OBJ_FLAG_SHARED;
            else if (__builtin_expect(v.type == VAL_NIL && is_undefined_global(v), 0))
                UNDEFINED_GLOBAL_ERROR(ZEN_BX(i));
            R[ZEN_A(i)] = v;
            NEXT();
        }

        CASE(OP_SETGLOBAL)
        {
            uint32_t i = *ip;
            Value v = R[ZEN_A(i)];
            if (__builtin_expect(is_string(v), 0))
                v.as.obj->flags |= OBJ_FLAG_SHARED;
            globals_[ZEN_BX(i)] = v;
            NEXT();
        }

        /* --- Augmented assignment on a global: the non-marking pair.
        ** See opcodes.h. The value loaded lands in a compiler temp that no
        ** closure can capture, and the store rewrites the very slot the load
        ** came from. --- */
        CASE(OP_GETGLOBAL_AUG)
        {
            uint32_t i = *ip;
            const Value v = globals_[ZEN_BX(i)];
            if (__builtin_expect(v.type == VAL_NIL && is_undefined_global(v), 0))
                UNDEFINED_GLOBAL_ERROR(ZEN_BX(i));
            R[ZEN_A(i)] = v;
            NEXT();
        }

        CASE(OP_SETGLOBAL_AUG)
        {
            uint32_t i = *ip;
            globals_[ZEN_BX(i)] = R[ZEN_A(i)];
            NEXT();
        }

        /* --- Aritmética --- */
#ifndef ZEN_COMPUTED_GOTO
        case OP_ADD_AUG:
#endif
        CASE(OP_ADD_OBJ) /* never emitted; a loaded .zbc may still carry it */
        CASE(OP_ADD)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(is_numeric_type(vb) && is_numeric_type(vc), 1))
            {
                NUM_BINOP(+);
            }
            else if (is_string(vb) && is_string(vc))
            {
                ObjString *sb = as_string(vb);
                /* In-place only when A == B (augmented assignment: s += x)
                   AND no intra-frame aliases exist.
                   When A != B the source register must be preserved. */
                if (ZEN_A(i) == ZEN_B(i)) {
                    bool aliased = sb->obj.interned || (sb->obj.flags & OBJ_FLAG_SHARED);
                    if (!aliased) {
                        int b_reg = ZEN_B(i);
                        int nregs = frame->func->num_regs;
                        for (int r = 0; r < nregs; r++) {
                            if (r != b_reg &&
                                is_obj(R[r]) && R[r].as.obj == (Obj *)sb) {
                                aliased = true;
                                break;
                            }
                        }
                    }
                    if (aliased)
                        R[ZEN_A(i)] = val_obj((Obj *)new_string_concat(&gc_, sb, as_string(vc)));
                    else {
#ifndef NDEBUG
                        /* DEBUG: exhaustive alias scan across ALL frames, globals,
                           upvalues, and caller fibers.  Catches any missing shared
                           marking.  Zero cost in release builds. */
                        {
                            Obj *target = (Obj *)sb;
                            auto chk = [&](Value v, const char *where, int idx) {
                                if (is_obj(v) && v.as.obj == target) {
                                    fprintf(stderr,
                                        "STRING SAFETY ASSERT: undetected alias!\n"
                                        "  string='%.*s' found in %s[%d]\n"
                                        "  current frame=%d reg=%d\n",
                                        sb->length, sb->chars, where, idx,
                                        fiber->frame_count - 1, ZEN_A(i));
                                    assert(false && "string_append_inplace: undetected alias");
                                }
                            };
                            /* All frames of current fiber */
                            for (int fi = 0; fi < fiber->frame_count; fi++) {
                                CallFrame &cf = fiber->frames[fi];
                                int nr = cf.func->num_regs;
                                /* A caller's window runs past its callee's base
                                ** into registers that returned calls left
                                ** behind: dead, never read again. */
                                if (fi + 1 < fiber->frame_count) {
                                    const long upto = (long)(fiber->frames[fi + 1].base - cf.base);
                                    if (upto >= 0 && upto < nr) nr = (int)upto;
                                }
                                for (int ri = 0; ri < nr; ri++) {
                                    Value *slot = &cf.base[ri];
                                    if (slot == &R[ZEN_A(i)]) continue;
                                    chk(*slot, "frame_reg", fi * 1000 + ri);
                                }
                            }
                            /* Globals — except the slot the augmented pair
                            ** is about to rewrite: it legitimately holds the
                            ** string while g += x runs. */
                            int aug_slot = -1;
                            if (ZEN_OP(ip[1]) == OP_SETGLOBAL_AUG &&
                                ZEN_A(ip[1]) == ZEN_A(i))
                                aug_slot = (int)ZEN_BX(ip[1]);
                            for (int gi = 0; gi < num_globals_; gi++)
                                if (gi != aug_slot)
                                    chk(globals_[gi], "global", gi);
                            /* Open upvalues */
                            for (ObjUpvalue *uv = fiber->open_upvalues; uv; uv = uv->next) {
                                if (uv->location != &R[ZEN_A(i)])
                                    chk(*uv->location, "upvalue", 0);
                            }
                            /* Caller fiber chain */
                            for (ObjFiber *cf = fiber->caller; cf; cf = cf->caller) {
                                for (int fi = 0; fi < cf->frame_count; fi++) {
                                    CallFrame &cfr = cf->frames[fi];
                                    int nr = cfr.func->num_regs;
                                    for (int ri = 0; ri < nr; ri++)
                                        chk(cfr.base[ri], "caller_fiber_reg", fi * 1000 + ri);
                                }
                                chk(cf->transfer_value, "caller_transfer", 0);
                            }
                        }
#endif
                        R[ZEN_A(i)] = val_obj((Obj *)string_append_inplace(&gc_, sb, as_string(vc)));
                    }
                } else {
                    R[ZEN_A(i)] = val_obj((Obj *)new_string_concat(&gc_, sb, as_string(vc)));
                }
            }
            else if (is_array(vb) && ZEN_OP(i) == OP_ADD_AUG && (is_array(vc) || is_string(vc)))
            {
                /* xs += ys: the list itself grows, every alias sees it */
                list_extend(&gc_, as_array(vb), vc);
                R[ZEN_A(i)] = vb;
                ZEN_GC_SAFEPOINT();
            }
            else if (is_array(vb) && is_array(vc))
            {
                /* [1, 2] + [3]: a new list, both operands untouched */
                ObjArray *xa = as_array(vb), *xb = as_array(vc);
                gc_pause(&gc_);
                ObjArray *r = new_array(&gc_);
                if (arr_count(xa) > 0)
                    array_push_n(&gc_, r, xa->data, arr_count(xa));
                if (arr_count(xb) > 0)
                    array_push_n(&gc_, r, xb->data, arr_count(xb));
                /* Rooted before the resume so the collection below cannot
                ** take it.
                **
                ** `a = a + [i]` in a loop builds a fresh array each time and
                ** drops the previous one, but every allocation happens inside
                ** the pause above, so the normal threshold check never sees
                ** an unpaused moment and nothing is ever collected: 4.7 GB
                ** resident for a 20k-element list, with 16k munmap calls
                ** handing pages back one at a time. Checking here, where the
                ** result is reachable, bounds it. Not in gc_resume() itself —
                ** the compiler holds a pause across a whole compilation and
                ** returns an ObjFunc nothing roots yet, so collecting on
                ** every resume segfaults under stress-GC. */
                R[ZEN_A(i)] = val_obj((Obj *)r);
                gc_resume(&gc_);
                if (gc_.bytes_allocated > gc_.next_gc)
                {
                    SAVE_IP();
                    gc_collect(this);
                    LOAD_STATE();
                }
            }
            else if (is_instance(vb) || is_instance(vc))
            {
                Value result;
                SAVE_IP();
                if (instance_operator(this, ZEN_OP(i), vb, vc, SLOT_ADD, SLOT_RADD, &result))
                {
                    if (had_error_) ERROR_EXIT();
                    LOAD_STATE();
                    R[ZEN_A(i)] = result;
                }
                else
                {
                    LOAD_STATE();
                    /* only `"text" + obj` / `obj + "text"` turn the object into text, and not in strict mode */
                    if (__builtin_expect(strict() || !(is_string(vb) || is_string(vc)), 0))
                        RT_ERROR("TypeError: unsupported operand type(s) for +: '%s' and '%s'",
                                 zen_type_name_of(vb), zen_type_name_of(vc));
                    Value sv = vb, sc = vc;
                    if (!is_string(sv))
                    {
                        Value str_result;
                        if (try_string_operator(this, sv, &str_result))
                            sv = str_result;
                        else
                            sv = default_to_string(&gc_, sv);
                        if (had_error_) ERROR_EXIT();
                    }
                    if (!is_string(sc))
                    {
                        Value str_result;
                        if (try_string_operator(this, sc, &str_result))
                            sc = str_result;
                        else
                            sc = default_to_string(&gc_, sc);
                        if (had_error_) ERROR_EXIT();
                    }
                    LOAD_STATE();
                    R[ZEN_A(i)] = val_obj((Obj *)new_string_concat(&gc_, as_string(sv), as_string(sc)));
                }
            }
            else if (is_string(vb) || is_string(vc))
            {
                if (__builtin_expect(strict(), 0))
                {
                    if (is_string(vb))
                        RT_ERROR("TypeError: can only concatenate str (not \"%s\") to str", zen_type_name_of(vc));
                    RT_ERROR("TypeError: unsupported operand type(s) for +: '%s' and 'str'", zen_type_name_of(vb));
                }
                char buf[64], buf2[64];
                const char *sa;
                int la;
                const char *sb;
                int lb;
                if (is_string(vb))
                {
                    sa = safe_string_chars(vb);
                    la = safe_string_len(vb);
                }
                else if (is_int(vb))
                {
                    la = int_to_cstr(vb.as.integer, buf);
                    sa = buf;
                }
                else if (is_float(vb))
                {
                    la = c_snprintf(buf, sizeof(buf), "%g", vb.as.number);
                    sa = buf;
                }
                else if (is_bool(vb))
                {
                    sa = vb.as.boolean ? "true" : "false";
                    la = vb.as.boolean ? 4 : 5;
                }
                else if (is_vec(vb))
                {
                    la = format_vec_py(vb, buf, sizeof(buf));
                    sa = buf;
                }
                else
                {
                    sa = "nil";
                    la = 3;
                }

                if (is_string(vc))
                {
                    sb = safe_string_chars(vc);
                    lb = safe_string_len(vc);
                }
                else if (is_int(vc))
                {
                    lb = int_to_cstr(vc.as.integer, buf2);
                    sb = buf2;
                }
                else if (is_float(vc))
                {
                    lb = c_snprintf(buf2, sizeof(buf2), "%g", vc.as.number);
                    sb = buf2;
                }
                else if (is_bool(vc))
                {
                    sb = vc.as.boolean ? "true" : "false";
                    lb = vc.as.boolean ? 4 : 5;
                }
                else if (is_vec(vc))
                {
                    lb = format_vec_py(vc, buf2, sizeof(buf2));
                    sb = buf2;
                }
                else
                {
                    sb = "nil";
                    lb = 3;
                }

                /* Fix: new_string_uninit — zero buffer intermédio */
                ObjString *result = new_string_uninit(&gc_, la + lb);
                memcpy(result->chars, sa, la);
                memcpy(result->chars + la, sb, lb);
                result->obj.hash = hash_string(result->chars, la + lb);
                R[ZEN_A(i)] = val_obj((Obj *)result);
            }
            else if (is_vec(vb) || is_vec(vc))
            {
                VEC_BINOP(VOP_ADD, "+");
            }
            else
            {
                NUM_BINOP(+);
            }
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_SUB_AUG:
#endif
        CASE(OP_SUB_OBJ) /* never emitted; a loaded .zbc may still carry it */
        CASE(OP_SUB)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(is_numeric_type(vb) && is_numeric_type(vc), 1))
            {
                NUM_BINOP(-);
            }
            else if (is_set(vb) && is_set(vc))
            {
                gc_pause(&gc_);
                ObjSet *diff = set_binop(&gc_, as_set(vb), as_set(vc), 2);
                if (ZEN_OP(i) == OP_SUB_AUG)
                {
                    set_take(&gc_, as_set(vb), diff);
                    R[ZEN_A(i)] = vb;
                }
                else
                    R[ZEN_A(i)] = val_obj((Obj *)diff);
                gc_resume(&gc_);
            }
            else if (is_instance(vb) || is_instance(vc))
            {
                Value result;
                SAVE_IP();
                if (instance_operator(this, ZEN_OP(i), vb, vc, SLOT_SUB, SLOT_RSUB, &result))
                {
                    if (had_error_)
                        ERROR_EXIT();
                    LOAD_STATE();
                    R[ZEN_A(i)] = result;
                }
                else
                {
                    LOAD_STATE();
                    NUM_BINOP(-);
                }
            }
            else if (is_vec(vb) || is_vec(vc))
            {
                VEC_BINOP(VOP_SUB, "-");
            }
            else
            {
                NUM_BINOP(-);
            }
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_MUL_AUG:
#endif
        CASE(OP_MUL_OBJ) /* never emitted; a loaded .zbc may still carry it */
        CASE(OP_MUL)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(is_numeric_type(vb) && is_numeric_type(vc), 1))
            {
                NUM_BINOP_OVF(*, mul_overflow_i64);
            }
            else if ((is_string(vb) && is_int(vc)) || (is_int(vb) && is_string(vc)))
            {
                /* String repetition: "abc" * 3 or 3 * "abc" */
                ObjString *s = is_string(vb) ? as_string(vb) : as_string(vc);
                int64_t n = is_int(vb) ? vb.as.integer : vc.as.integer;
                if (n <= 0)
                {
                    R[ZEN_A(i)] = val_obj((Obj *)new_string(&gc_, "", 0));
                }
                else
                {
                    int64_t total64;
                    if (mul_overflow_i64((int64_t)s->length, n, &total64) || total64 > 0x7FFFFFFF)
                    {
                        RT_ERROR("MemoryError: string repetition too large");
                    }
                    SAVE_IP();
                    if (!check_alloc((size_t)total64))
                        ERROR_EXIT();
                    int total = (int)total64;
                    ObjString *result = new_string_uninit(&gc_, total);
                    char *dst = result->chars;
                    for (int64_t ri = 0; ri < n; ri++, dst += s->length)
                        memcpy(dst, s->chars, s->length);
                    result->obj.hash = hash_string(result->chars, total);
                    R[ZEN_A(i)] = val_obj((Obj *)result);
                }
            }
            else if ((is_array(vb) && ZEN_INTLIKE(vc)) || (ZEN_INTLIKE(vb) && is_array(vc)))
            {
                /* [0] * n / n * [0]: n shallow copies of the elements */
                ObjArray *src = is_array(vb) ? as_array(vb) : as_array(vc);
                int64_t n = is_array(vb) ? ZEN_INTVAL(vc) : ZEN_INTVAL(vb);
                int32_t cnt = arr_count(src);
                int64_t total64;
                if (n > 0 && (mul_overflow_i64((int64_t)cnt, n, &total64) || total64 > 0x7FFFFFFF))
                    RT_ERROR("MemoryError: list repetition too large");
                SAVE_IP();
                if (n > 0 && !check_alloc((size_t)((int64_t)cnt * n) * sizeof(Value)))
                    ERROR_EXIT();
                gc_pause(&gc_);
                ObjArray *r = new_array(&gc_);
                for (int64_t k = 0; k < n && cnt > 0; k++)
                    array_push_n(&gc_, r, src->data, cnt);
                /* Rooted before the resume so the collection below cannot
                ** take it.
                **
                ** `a = a + [i]` in a loop builds a fresh array each time and
                ** drops the previous one, but every allocation happens inside
                ** the pause above, so the normal threshold check never sees
                ** an unpaused moment and nothing is ever collected: 4.7 GB
                ** resident for a 20k-element list, with 16k munmap calls
                ** handing pages back one at a time. Checking here, where the
                ** result is reachable, bounds it. Not in gc_resume() itself —
                ** the compiler holds a pause across a whole compilation and
                ** returns an ObjFunc nothing roots yet, so collecting on
                ** every resume segfaults under stress-GC. */
                R[ZEN_A(i)] = val_obj((Obj *)r);
                gc_resume(&gc_);
                if (gc_.bytes_allocated > gc_.next_gc)
                {
                    SAVE_IP();
                    gc_collect(this);
                    LOAD_STATE();
                }
            }
            else if (is_instance(vb) || is_instance(vc))
            {
                Value result;
                SAVE_IP();
                if (instance_operator(this, ZEN_OP(i), vb, vc, SLOT_MUL, SLOT_RMUL, &result))
                {
                    if (had_error_)
                        ERROR_EXIT();
                    LOAD_STATE();
                    R[ZEN_A(i)] = result;
                }
                else
                {
                    LOAD_STATE();
                    NUM_BINOP_OVF(*, mul_overflow_i64);
                }
            }
            else if (is_vec(vb) || is_vec(vc))
            {
                VEC_BINOP(VOP_MUL, "*");
            }
            else
            {
                NUM_BINOP_OVF(*, mul_overflow_i64);
            }
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_DIV_AUG:
#endif
        CASE(OP_DIV_OBJ) /* never emitted; a loaded .zbc may still carry it */
        CASE(OP_DIV)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(is_numeric_type(vb) && is_numeric_type(vc), 1))
            {
                double divisor = to_number(vc);
                if (divisor == 0.0)
                {
                    if (is_nil(vb) || is_nil(vc))
                        BAD_OPERANDS("/");
                    RT_ERROR((is_float(vb) || is_float(vc)) ? "float division by zero" : "division by zero");
                }
                double dividend;
                if (__builtin_expect(!arith_number(vb, &dividend), 0))
                    BAD_OPERANDS("/");
                R[ZEN_A(i)] = val_float(dividend / divisor);
            }
            else if (is_instance(vb) || is_instance(vc))
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, vc, SLOT_DIV, SLOT_RDIV, &result))
                    BAD_OPERANDS("/");
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
            }
            else if (is_vec(vb) || is_vec(vc))
            {
                VEC_BINOP(VOP_DIV, "/");
            }
            else
            {
                BAD_OPERANDS("/");
            }
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_IDIV_AUG:
#endif
        CASE(OP_IDIV)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(is_numeric_type(vb) && is_numeric_type(vc), 1))
            {
                if (vb.type == VAL_INT && vc.type == VAL_INT)
                {
                    int64_t b = vb.as.integer, c = vc.as.integer;
                    if (c == 0)
                    {
                        RT_ERROR("integer division or modulo by zero");
                    }
                    int64_t q;
                    if (c == -1)
                    {
                        if (b == INT64_MIN) /* would trap (UB); CPython's answer does not fit in 64 bits */
                        {
                            RT_ERROR("OverflowError: integer division result too large for a 64-bit integer");
                        }
                        q = -b;
                    }
                    else
                    {
                        q = b / c;
                        if ((b ^ c) < 0 && q * c != b)
                            q--; /* floor toward -inf */
                    }
                    R[ZEN_A(i)] = val_int(q);
                }
                else
                {
                    double b = to_number(vc);
                    if (b == 0.0)
                    {
                        if (is_nil(vb) || is_nil(vc))
                            BAD_OPERANDS("//");
                        RT_ERROR("float floor division by zero");
                    }
                    double a;
                    if (__builtin_expect(!arith_number(vb, &a), 0))
                        BAD_OPERANDS("//");
                    double m;
                    R[ZEN_A(i)] = val_float(float_floordiv(a, b, &m));
                }
            }
            else
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, vc, SLOT_IDIV, -1, &result))
                    BAD_OPERANDS("//");
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
            }
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_MOD_AUG:
#endif
        CASE(OP_MOD_OBJ) /* never emitted; a loaded .zbc may still carry it */
        CASE(OP_MOD)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(is_numeric_type(vb) && is_numeric_type(vc), 1))
            {
                if (vb.type == VAL_INT && vc.type == VAL_INT)
                {
                    int64_t divisor = vc.as.integer;
                    if (divisor == 0)
                        RT_ERROR("integer modulo by zero");
                    else
                    {

                        /* x % -1 is always 0; INT64_MIN % -1 would trap (UB) */
                        int64_t r = divisor == -1 ? 0 : vb.as.integer % divisor;
                        R[ZEN_A(i)] = val_int(r != 0 && (r ^ divisor) < 0 ? r + divisor : r);
                    }
                }
                else
                {
                    double a, b = to_number(vc);
                    if (__builtin_expect(!arith_number(vb, &a), 0))
                        BAD_OPERANDS("%");
                    if (b == 0.0)
                    {
                        if (is_nil(vc))
                            BAD_OPERANDS("%");
                        RT_ERROR("float modulo by zero");
                    }
                    else
                    {
                        double r = fmod(a, b);
                        if (r == 0.0)
                            r = copysign(0.0, b); /* Python: the result takes the divisor's sign */
                        else if ((r < 0.0) != (b < 0.0))
                            r += b;
                        R[ZEN_A(i)] = val_float(r);
                    }
                }
            }
            else
            {
                Value result;
                SAVE_IP();
                /* "fmt" % value and "fmt" % (a, b): printf-style formatting. A string on the left always formats,
                ** as in Python: the right operand's __rmod__ is never asked ("%r" % obj is obj's repr). */
                if (is_string(vb))
                    result = zen_percent_format(this, vb, vc);
                else if (!instance_operator(this, ZEN_OP(i), vb, vc, SLOT_MOD, SLOT_RMOD, &result))
                    BAD_OPERANDS("%");
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
            }
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_POW_AUG:
#endif
        CASE(OP_POW)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            /* Integer power: if both are int and exponent >= 0, compute int result */
            if (vb.type == VAL_INT && vc.type == VAL_INT && vc.as.integer >= 0)
            {
                /* by squaring: the old loop ran `exp` times (1 ** 10**10 hung) and missed a negative overflow
                ** ((-3) ** 40 was -6289078614652622815) */
                int64_t base = vb.as.integer;
                int64_t exp = vc.as.integer;
                int64_t result = 1;
                bool overflow = false;
                while (exp > 0 && !overflow)
                {
                    if ((exp & 1) && mul_overflow_i64(result, base, &result))
                        overflow = true;
                    exp >>= 1;
                    if (exp > 0 && mul_overflow_i64(base, base, &base))
                        overflow = true;
                }
                if (!overflow)
                {
                    R[ZEN_A(i)] = val_int(result);
                    NEXT();
                }
            }
            if (__builtin_expect(!is_numeric_type(vb) || !is_numeric_type(vc), 0))
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, vc, SLOT_POW, -1, &result))
                    BAD_OPERANDS("** or pow()");
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
                NEXT();
            }
            double base_value, exp_value;
            if (__builtin_expect(!arith_number(vb, &base_value) || !arith_number(vc, &exp_value), 0))
                BAD_OPERANDS("** or pow()");
            if (__builtin_expect(base_value == 0.0 && exp_value < 0.0, 0))
                RT_ERROR("ZeroDivisionError: 0.0 cannot be raised to a negative power");
            {
                double powr = pow(base_value, exp_value);
                if (__builtin_expect(std::isinf(powr), 0) && std::isfinite(base_value) && std::isfinite(exp_value))
                    RT_ERROR("OverflowError: (34, 'Numerical result out of range')");
                R[ZEN_A(i)] = val_float(powr);
            }
            NEXT();
        }
        CASE(OP_NEG_OBJ) /* never emitted; a loaded .zbc may still carry it */
        CASE(OP_NEG)
        {
            uint32_t i = *ip;
            Value v = R[ZEN_B(i)];
            if (__builtin_expect(is_numeric_type(v), 1))
            {
                if (v.type == VAL_INT)
                    R[ZEN_A(i)] = val_int((int64_t)(-(uint64_t)v.as.integer));
                else if (__builtin_expect(v.type == VAL_FLOAT, 1))
                    R[ZEN_A(i)] = val_float(-v.as.number);
                else if (v.type == VAL_BOOL)
                    R[ZEN_A(i)] = val_int(v.as.boolean ? -1 : 0);
                else
                    BAD_NEG_OPERAND();
            }
            else if (is_vec(v))
            {
                R[ZEN_A(i)] = v.type == VAL_VEC3 ? val_vec3(-v.vx, -v.as.v.y, -v.as.v.z)
                                                 : val_vec2(-v.vx, -v.as.v.y);
            }
            else if (is_instance(v))
            {
                Value result;
                SAVE_IP();
                if (!try_unary_operator(this, v, SLOT_NEG, &result))
                    BAD_NEG_OPERAND();
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
            }
            else
            {
                BAD_NEG_OPERAND();
            }
            NEXT();
        }

        /* --- Superinstructions (immediate) --- */
#ifndef ZEN_COMPUTED_GOTO
        case OP_ADDI_AUG:
#endif
        CASE(OP_ADDI)
        {
            /* R[A] = R[B] + imm. The compiler folds `x + <small int literal>`
            ** into this without knowing x's type, so every path here must
            ** produce exactly what OP_ADD would with vc = val_int(imm). The
            ** two numeric paths below ARE NUM_BINOP(+) specialised for an
            ** int right operand; the object path mirrors OP_ADD's remaining
            ** branches (instance operator overload, string + number
            ** concatenation, everything else an error). */
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)];
            int8_t imm = (int8_t)ZEN_C(i);
            if (__builtin_expect(vb.type == VAL_INT, 1))
                R[ZEN_A(i)] = val_int((int64_t)((uint64_t)vb.as.integer + (int64_t)imm));
            else if (vb.type == VAL_BOOL)
                R[ZEN_A(i)] = val_int((int64_t)(vb.as.boolean ? 1 : 0) + (int64_t)imm);
            else if (__builtin_expect(vb.type == VAL_FLOAT, 1))
                R[ZEN_A(i)] = val_float(vb.as.number + imm);
            else if (!is_obj(vb))
                RT_ERROR("unsupported operand type(s) for +: '%s' and 'int'", zen_type_name_of(vb));
            else if (is_instance(vb))
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, val_int((int64_t)imm), SLOT_ADD, SLOT_RADD, &result))
                    RT_ERROR("TypeError: unsupported operand type(s) for +: '%s' and 'int'", zen_type_name_of(vb));
                if (had_error_) ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
            }
            else if (is_string(vb))
            {
                if (__builtin_expect(strict(), 0))
                    RT_ERROR("TypeError: can only concatenate str (not \"int\") to str");
                char buf2[64];
                const char *sa = safe_string_chars(vb);
                int la = safe_string_len(vb);
                int lb = int_to_cstr((int64_t)imm, buf2);
                ObjString *result = new_string_uninit(&gc_, la + lb);
                memcpy(result->chars, sa, la);
                memcpy(result->chars + la, buf2, lb);
                result->obj.hash = hash_string(result->chars, la + lb);
                R[ZEN_A(i)] = val_obj((Obj *)result);
            }
            else
            {
                RT_ERROR("unsupported operand type(s) for +: '%s' and 'int'", zen_type_name_of(vb));
            }
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_SUBI_AUG:
#endif
        CASE(OP_SUBI)
        {
            /* R[A] = R[B] - imm — same contract as OP_ADDI: must equal
            ** OP_SUB with vc = val_int(imm), including the instance
            ** operator-overload path and the error without __sub__/__rsub__. */
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)];
            int8_t imm = (int8_t)ZEN_C(i);
            if (__builtin_expect(vb.type == VAL_INT, 1))
                R[ZEN_A(i)] = val_int((int64_t)((uint64_t)vb.as.integer - (int64_t)imm));
            else if (vb.type == VAL_BOOL)
                R[ZEN_A(i)] = val_int((int64_t)(vb.as.boolean ? 1 : 0) - (int64_t)imm);
            else if (__builtin_expect(vb.type == VAL_FLOAT, 1))
                R[ZEN_A(i)] = val_float(vb.as.number - imm);
            else if (!is_obj(vb))
                RT_ERROR("unsupported operand type(s) for -: '%s' and 'int'", zen_type_name_of(vb));
            else if (is_instance(vb))
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, val_int((int64_t)imm), SLOT_SUB, SLOT_RSUB, &result))
                    RT_ERROR("unsupported operand type(s) for -: '%s' and 'int'", zen_type_name_of(vb));
                if (had_error_) ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
            }
            else
            {
                RT_ERROR("unsupported operand type(s) for -: '%s' and 'int'", zen_type_name_of(vb));
            }
            NEXT();
        }

        /* --- Arithmetic with a constant operand: see opcodes.h --- */
#define ZEN_WRAP(x, op, y) ((int64_t)((uint64_t)(x)op(uint64_t)(y)))
        CASE(OP_MULI)
        {
            uint32_t i = *ip;
            const Value vb = R[ZEN_B(i)];
            const int64_t k = (int8_t)ZEN_C(i);
            if (__builtin_expect(vb.type == VAL_INT, 1))
            {
                int64_t r;
                ZEN_CHECKED(mul_overflow_i64, "*", vb.as.integer, k, r);
                R[ZEN_A(i)] = val_int(r);
            }
            else if (vb.type == VAL_FLOAT)
                R[ZEN_A(i)] = val_float(vb.as.number * (double)k);
            else
                ZEN_CONST_DEOPT(val_int(k));
            ++ip;
            NEXT();
        }
        CASE(OP_MODI)
        {
            uint32_t i = *ip;
            const Value vb = R[ZEN_B(i)];
            const int64_t k = (int8_t)ZEN_C(i);
            if (__builtin_expect(vb.type != VAL_INT, 0))
                ZEN_CONST_DEOPT(val_int(k));
            const int64_t r = vb.as.integer % k;
            R[ZEN_A(i)] = val_int(r != 0 && (r ^ k) < 0 ? r + k : r);
            ++ip;
            NEXT();
        }
        CASE(OP_IDIVI)
        {
            uint32_t i = *ip;
            const Value vb = R[ZEN_B(i)];
            const int64_t k = (int8_t)ZEN_C(i);
            if (__builtin_expect(vb.type != VAL_INT, 0))
                ZEN_CONST_DEOPT(val_int(k));
            const int64_t q = vb.as.integer / k, r = vb.as.integer % k;
            R[ZEN_A(i)] = val_int(r != 0 && (r ^ k) < 0 ? q - 1 : q);
            ++ip;
            NEXT();
        }
/* int with int stays int; an int or float with a float or int is a float */
#define ZEN_CONST_ARITH(OPNAME, op, LEFT, OVF)                                                \
        CASE(OPNAME)                                                                          \
        {                                                                                     \
            uint32_t i = *ip;                                                                 \
            const Value vb = R[ZEN_B(i)], k = K[ZEN_C(i)];                                    \
            if (__builtin_expect(vb.type == VAL_INT && k.type == VAL_INT, 1))                 \
            {                                                                                 \
                int64_t r;                                                                    \
                if (LEFT)                                                                     \
                    ZEN_CHECKED(OVF, #op, k.as.integer, vb.as.integer, r);                    \
                else                                                                          \
                    ZEN_CHECKED(OVF, #op, vb.as.integer, k.as.integer, r);                    \
                R[ZEN_A(i)] = val_int(r);                                                     \
            }                                                                                 \
            else if (vb.type == VAL_FLOAT || (vb.type == VAL_INT && k.type == VAL_FLOAT))     \
                R[ZEN_A(i)] = val_float((LEFT) ? to_number(k) op to_number(vb)                \
                                               : to_number(vb) op to_number(k));              \
            else                                                                              \
                ZEN_CONST_DEOPT(k);                                                           \
            ++ip;                                                                             \
            NEXT();                                                                           \
        }
/* + and - keep wrapping around: the test never fires */
#define ZEN_WRAP_ADD(x, y, r) (*(r) = ZEN_WRAP(x, +, y), false)
#define ZEN_WRAP_SUB(x, y, r) (*(r) = ZEN_WRAP(x, -, y), false)
        ZEN_CONST_ARITH(OP_ADDK, +, false, ZEN_WRAP_ADD)
        ZEN_CONST_ARITH(OP_SUBK, -, false, ZEN_WRAP_SUB)
        ZEN_CONST_ARITH(OP_MULK, *, false, mul_overflow_i64)
        ZEN_CONST_ARITH(OP_RSUBK, -, true, ZEN_WRAP_SUB)
#undef ZEN_WRAP_ADD
#undef ZEN_WRAP_SUB
#undef ZEN_CONST_ARITH
        CASE(OP_MODK)
        {
            uint32_t i = *ip;
            const Value vb = R[ZEN_B(i)], k = K[ZEN_C(i)];
            if (__builtin_expect(vb.type != VAL_INT || k.type != VAL_INT, 0))
                ZEN_CONST_DEOPT(k);
            const int64_t r = vb.as.integer % k.as.integer;
            R[ZEN_A(i)] = val_int(r != 0 && (r ^ k.as.integer) < 0 ? r + k.as.integer : r);
            ++ip;
            NEXT();
        }
        CASE(OP_IDIVK)
        {
            uint32_t i = *ip;
            const Value vb = R[ZEN_B(i)], k = K[ZEN_C(i)];
            if (__builtin_expect(vb.type != VAL_INT || k.type != VAL_INT, 0))
                ZEN_CONST_DEOPT(k);
            const int64_t q = vb.as.integer / k.as.integer, r = vb.as.integer % k.as.integer;
            R[ZEN_A(i)] = val_int(r != 0 && (r ^ k.as.integer) < 0 ? q - 1 : q);
            ++ip;
            NEXT();
        }
        CASE(OP_DIVK)
        {
            uint32_t i = *ip;
            const Value vb = R[ZEN_B(i)], k = K[ZEN_C(i)];
            if (__builtin_expect(vb.type != VAL_INT && vb.type != VAL_FLOAT, 0))
                ZEN_CONST_DEOPT(k);
            R[ZEN_A(i)] = val_float(to_number(vb) / to_number(k));
            ++ip;
            NEXT();
        }
#undef ZEN_WRAP
#undef ZEN_CONST_DEOPT

        /* --- Bitwise --- */
#ifndef ZEN_COMPUTED_GOTO
        case OP_BAND_AUG:
#endif
        CASE(OP_BAND)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(vb.type == VAL_INT && vc.type == VAL_INT, 1))
                R[ZEN_A(i)] = val_int(vb.as.integer & vc.as.integer);
            else if (!bitwise_slow(&gc_, vb, vc, 1, &R[ZEN_A(i)], ZEN_OP(i) == OP_BAND_AUG))
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, vc, -1, -1, &result))
                    RT_ERROR("TypeError: unsupported operand type(s) for &: '%s' and '%s'", zen_type_name(vb), zen_type_name(vc));
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
            }
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_BOR_AUG:
#endif
        CASE(OP_BOR)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(vb.type == VAL_INT && vc.type == VAL_INT, 1))
                R[ZEN_A(i)] = val_int(vb.as.integer | vc.as.integer);
            else if (!bitwise_slow(&gc_, vb, vc, 0, &R[ZEN_A(i)], ZEN_OP(i) == OP_BOR_AUG))
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, vc, -1, -1, &result))
                    RT_ERROR("TypeError: unsupported operand type(s) for |: '%s' and '%s'", zen_type_name(vb), zen_type_name(vc));
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
            }
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_BXOR_AUG:
#endif
        CASE(OP_BXOR)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(vb.type == VAL_INT && vc.type == VAL_INT, 1))
                R[ZEN_A(i)] = val_int(vb.as.integer ^ vc.as.integer);
            else if (!bitwise_slow(&gc_, vb, vc, 3, &R[ZEN_A(i)], ZEN_OP(i) == OP_BXOR_AUG))
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, vc, -1, -1, &result))
                    RT_ERROR("TypeError: unsupported operand type(s) for ^: '%s' and '%s'", zen_type_name(vb), zen_type_name(vc));
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
            }
            NEXT();
        }
        CASE(OP_BNOT)
        {
            uint32_t i = *ip;
            const Value vb = R[ZEN_B(i)];
            if (__builtin_expect(vb.type != VAL_INT && vb.type != VAL_BOOL, 0))
            {
                Value fn;
                if (!find_instance_method(vb, "__invert__", &fn))
                    RT_ERROR("TypeError: bad operand type for unary ~: '%s'", zen_type_name(vb));
                SAVE_IP();
                const Value result = call_method(vb, fn, nullptr, 0);
                LOAD_STATE();
                if (had_error_)
                    ERROR_EXIT();
                R[ZEN_A(i)] = result;
                NEXT();
            }
            R[ZEN_A(i)] = val_int(~to_integer(vb));
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_SHL_AUG:
#endif
        CASE(OP_SHL)
        {
            uint32_t i = *ip;
            const Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect((vb.type != VAL_INT && vb.type != VAL_BOOL) || (vc.type != VAL_INT && vc.type != VAL_BOOL), 0))
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, vc, -1, -1, &result))
                    RT_ERROR("TypeError: unsupported operand type(s) for <<: '%s' and '%s'", zen_type_name(vb), zen_type_name(vc));
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
                NEXT();
            }
            int64_t val = to_integer(vb);
            int64_t raw = to_integer(vc);
            if (raw < 0 || raw >= 64)
            {
                if (raw < 0)
                    RT_ERROR("ValueError: negative shift count");
                if (val != 0)
                    RT_ERROR("OverflowError: %lld << %lld does not fit in a 64-bit integer", (long long)val, (long long)raw);
                R[ZEN_A(i)] = val_int(0);
                NEXT();
            }
            const int64_t shifted = (int64_t)((uint64_t)val << (int)raw);
            if (__builtin_expect((shifted >> (int)raw) != val, 0)) /* bits went past the sign: Python's int grows */
                RT_ERROR("OverflowError: %lld << %lld does not fit in a 64-bit integer", (long long)val, (long long)raw);
            R[ZEN_A(i)] = val_int(shifted);
            NEXT();
        }
#ifndef ZEN_COMPUTED_GOTO
        case OP_SHR_AUG:
#endif
        CASE(OP_SHR)
        {
            uint32_t i = *ip;
            const Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect((vb.type != VAL_INT && vb.type != VAL_BOOL) || (vc.type != VAL_INT && vc.type != VAL_BOOL), 0))
            {
                Value result;
                SAVE_IP();
                if (!instance_operator(this, ZEN_OP(i), vb, vc, -1, -1, &result))
                    RT_ERROR("TypeError: unsupported operand type(s) for >>: '%s' and '%s'", zen_type_name(vb), zen_type_name(vc));
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = result;
                NEXT();
            }
            int64_t val = to_integer(vb);
            int64_t raw = to_integer(vc);
            if (raw < 0 || raw >= 64)
            {
                if (raw < 0)
                    RT_ERROR("ValueError: negative shift count");
                R[ZEN_A(i)] = val_int(val < 0 ? -1 : 0); /* every bit shifted out, as Python */
                NEXT();
            }
            int shift = (int)raw;
            /* Arithmetic right shift (sign-preserving) — portable implementation */
            R[ZEN_A(i)] = val_int((int64_t)(((uint64_t)val >> shift) | (val < 0 ? ~(~(uint64_t)0 >> shift) : 0)));
            NEXT();
        }

        /* --- Comparação --- */
        CASE(OP_EQ_OBJ) /* never emitted; a loaded .zbc may still carry it */
        CASE(OP_EQ)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (__builtin_expect(is_instance(vb) || is_instance(vc), 0))
            {
                Value result;
                SAVE_IP();
                if (try_binary_operator(this, vb, vc, SLOT_EQ, SLOT_EQ, &result))
                {
                    if (had_error_)
                        ERROR_EXIT();
                    LOAD_STATE();
                    R[ZEN_A(i)] = val_bool(is_truthy_full(result));
                }
                else
                {
                    LOAD_STATE();
                    R[ZEN_A(i)] = val_bool(values_deep_equal(vb, vc));
                }
            }
            else
            {
                SAVE_IP();
                R[ZEN_A(i)] = val_bool(values_deep_equal(vb, vc));
                ZEN_KEY_CHECK();
            }
            NEXT();
        }
        CASE(OP_LT_OBJ)
        CASE(OP_LT)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (vb.type == VAL_INT && vc.type == VAL_INT)
                R[ZEN_A(i)] = val_bool(vb.as.integer < vc.as.integer);
            else if (is_numeric_like(vb) && is_numeric_like(vc))
                R[ZEN_A(i)] = val_bool(numbers_less(vb, vc, false));
            else
            {
                SAVE_IP();
                const int held = zen_order(this, vb, vc, false, ZEN_OP(i) != OP_LT);
                if (held < 0)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = val_bool(held != 0);
            }
            NEXT();
        }
        CASE(OP_LE_OBJ)
        CASE(OP_LE)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            if (vb.type == VAL_INT && vc.type == VAL_INT)
                R[ZEN_A(i)] = val_bool(vb.as.integer <= vc.as.integer);
            else if (is_numeric_like(vb) && is_numeric_like(vc))
                R[ZEN_A(i)] = val_bool(numbers_less(vb, vc, true));
            else
            {
                SAVE_IP();
                const int held = zen_order(this, vb, vc, true, ZEN_OP(i) != OP_LE);
                if (held < 0)
                    ERROR_EXIT();
                LOAD_STATE();
                R[ZEN_A(i)] = val_bool(held != 0);
            }
            NEXT();
        }
        CASE(OP_NOT)
        {
            uint32_t i = *ip;
            bool truth_;
            ZEN_TRUTH(truth_, R[ZEN_B(i)]);
            R[ZEN_A(i)] = val_bool(!truth_);
            NEXT();
        }

        /* R[A] = (R[B] in R[C]) — containment check */
        CASE(OP_CONTAINS)
        {
            uint32_t i = *ip;
            SAVE_IP();
            Value needle = R[ZEN_B(i)];
            Value haystack = R[ZEN_C(i)];
            bool found = false;

            if (is_array(haystack))
            {
                found = array_find(as_array(haystack), needle) >= 0;
                ZEN_KEY_CHECK();
            }
            else if (is_set(haystack))
            {
                found = set_contains(as_set(haystack), needle);
                ZEN_KEY_CHECK();
            }
            else if (is_map(haystack))
            {
                bool ok;
                map_get(as_map(haystack), needle, &ok);
                ZEN_KEY_CHECK();
                found = ok;
            }
            else if (is_range(haystack))
            {
                /* by arithmetic, as CPython does for an int (a float that is a whole number counts) */
                const ObjRange *r = as_range(haystack);
                int64_t x;
                bool whole = needle.type == VAL_INT || needle.type == VAL_BOOL;
                if (whole)
                    x = to_integer(needle);
                else if (needle.type == VAL_FLOAT && needle.as.number >= -9223372036854775808.0 &&
                         needle.as.number < 9223372036854775808.0 && needle.as.number == (double)(int64_t)needle.as.number)
                {
                    whole = true;
                    x = (int64_t)needle.as.number;
                }
                if (whole)
                {
                    uint64_t mag;
                    const uint64_t span = range_span(r, &mag);
                    const uint64_t d = r->step > 0 ? (uint64_t)x - (uint64_t)r->start : (uint64_t)r->start - (uint64_t)x;
                    const bool inside = r->step > 0 ? x >= r->start && x < r->stop : x <= r->start && x > r->stop;
                    found = inside && d < span && d % mag == 0;
                }
            }
            else if (is_string(haystack))
            {
                if (!is_string(needle))
                {
                    RT_ERROR("'in <string>' requires string as left operand");
                }
                ObjString *h = as_string(haystack);
                ObjString *n = as_string(needle);
                if (n->length == 0)
                    found = true;
                else if (n->length <= h->length)
                    found = find_sep(h->chars, h->length, n->chars, n->length) != nullptr;
            }
            else if (is_instance(haystack))
            {
                /* __contains__, else walk the iteration protocol */
                Value fn;
                SAVE_IP();
                if (find_instance_method(haystack, "__contains__", &fn))
                {
                    Value arg = needle;
                    Value r = call_method(haystack, fn, &arg, 1);
                    LOAD_STATE();
                    if (had_error_)
                        ERROR_EXIT();
                    found = is_truthy(r);
                }
                else if (instance_iterable(haystack))
                {
                    /* The iterator and the position sit above the frame's
                    ** registers, which the collector marks, so it can run
                    ** between two steps and the items already seen are freed. */
                    Value *const roots = fiber->stack_top;
                    if (roots + 2 > fiber->stack_end)
                    {
                        RT_ERROR("stack overflow (data)");
                    }
                    roots[0] = haystack;
                    roots[1] = val_int(0);
                    fiber->stack_top = roots + 2;
                    Value item;
                    bool failed = false;
                    for (;;)
                    {
                        /* __next__ and __getitem__ run as nested calls, which
                        ** reach no safe point of their own when they have no loop */
                        if (__builtin_expect(gc_.bytes_allocated > gc_.next_gc, 0) && gc_.pause_depth == 0)
                        {
                            SAVE_IP();
                            gc_collect(this);
                            if (had_error_)
                            {
                                failed = true;
                                break;
                            }
                        }
                        const int step = iter_instance_next(&roots[0], &roots[1], &item);
                        if (step < 0)
                        {
                            failed = true;
                            break;
                        }
                        if (step == 0)
                            break;
                        if (step == 2)
                        {
                            const Value it = roots[0];
                            if (is_instance(it))
                                continue;
                            if (is_array(it))
                                found = array_find(as_array(it), needle) >= 0;
                            else if (is_fiber(it))
                            {
                                /* a generator: one item at a time, not all of it */
                                while (!found && generator_next(as_fiber(it), &item))
                                    found = values_equal(item, needle) || (item.type == VAL_OBJ && needle.type == VAL_OBJ && values_deep_equal(item, needle));
                                failed = had_error_;
                            }
                            else
                            {
                                Value all;
                                if (!zen_spread_to_array(this, it, &all))
                                    failed = true;
                                else
                                    found = array_find(as_array(all), needle) >= 0;
                            }
                            break;
                        }
                        if (values_equal(item, needle) || (item.type == VAL_OBJ && needle.type == VAL_OBJ && values_deep_equal(item, needle)))
                        {
                            found = true;
                            break;
                        }
                    }
                    fiber->stack_top = roots;
                    LOAD_STATE();
                    if (failed)
                        ERROR_EXIT();
                }
                else
                {
                    RT_ERROR("argument of type '%s' is not iterable", zen_type_name_of(haystack));
                }
            }
            else if (is_fiber(haystack))
            {
                /* a generator gives its items one by one, and stops at the one that matches */
                SAVE_IP();
                Value item;
                while (!found && generator_next(as_fiber(haystack), &item))
                    found = values_equal(item, needle) || values_deep_equal(item, needle);
                LOAD_STATE();
                if (had_error_)
                    ERROR_EXIT();
            }
            else
            {
                RT_ERROR("argument of type '%s' is not iterable", val_type_str(haystack));
            }

            R[ZEN_A(i)] = val_bool(found);
            NEXT();
        }

        /* --- Identity check (pointer comparison) --- */
        CASE(OP_IS)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            
            /* Identity check: true only if same type AND same bits */
            bool is_identical = false;
            
            if (vb.type == vc.type)
            {
                switch (vb.type)
                {
                case VAL_NIL:
                    /* Two nils are always identical */
                    is_identical = true;
                    break;
                case VAL_BOOL:
                    /* Two bools with same value are identical */
                    is_identical = vb.as.boolean == vc.as.boolean;
                    break;
                case VAL_INT:
                    /* Two ints with same value are identical */
                    is_identical = vb.as.integer == vc.as.integer;
                    break;
                case VAL_FLOAT:
                    /* Two floats with same value are identical (strict equality) */
                    is_identical = vb.as.number == vc.as.number;
                    break;
                case VAL_OBJ:
                    /* Objects: true only if same pointer (reference equality) */
                    is_identical = (vb.as.obj == vc.as.obj);
                    break;
                case VAL_VEC2:
                case VAL_VEC3:
                    /* Value types: identical when every component matches */
                    is_identical = values_equal(vb, vc);
                    break;
                default:
                    is_identical = false;
                    break;
                }
            }
            
            R[ZEN_A(i)] = val_bool(is_identical);
            NEXT();
        }

        /* --- Jumps --- */
        CASE(OP_JMP)
        {
            uint32_t i = *ip;
            if (ZEN_SBX(i) < 0) /* back edge: loop iteration */
                ZEN_GC_SAFEPOINT();
            ip += ZEN_SBX(i);
            NEXT();
        }
        CASE(OP_JMPIF)
        {
            uint32_t i = *ip;
            bool truth_;
            ZEN_TRUTH(truth_, R[ZEN_A(i)]);
            if (truth_)
                ip += ZEN_SBX(i);
            NEXT();
        }
        CASE(OP_JMPIFNOT)
        {
            uint32_t i = *ip;
            bool truth_;
            ZEN_TRUTH(truth_, R[ZEN_A(i)]);
            if (!truth_)
                ip += ZEN_SBX(i);
            NEXT();
        }

        /* --- Funções --- */
        CASE(OP_CALL)
        {
            call_a = ZEN_A(*ip);
            call_nargs = ZEN_B(*ip);
            call_nresults = ZEN_C(*ip);
        /* From here ip stays on the last word of the calling instruction, so that an error is reported on its line:
        ** frame->ip is that word, except once a script frame is pushed, when it is the one after (frame_pc). */
        op_call_shared:
        {
            int a = call_a;
            int nargs = call_nargs;
            int nresults = call_nresults;

            /* Keyword arguments for a callee without a visible signature
            ** travel as a map in the last argument slot (flag 0x40). It is
            ** taken out first: with a spread (flag 0x80) the unpacking
            ** below would otherwise run over its slot. */
            ObjMap *kwmap = nullptr;
            if (__builtin_expect(nargs & 0x40, 0))
            {
                const int slots = nargs & 0x3F;
                kwmap = as_map(R[a + slots]);
                nargs = (nargs & 0x80) | (slots - 1);
            }

            /* Spread expansion: bit 7 of nargs means last arg is an array to unpack */
            if (nargs & 0x80)
            {
                int fixed = (nargs & 0x7F) - 1; /* fixed args before the spread */
                Value spread_val = R[a + 1 + fixed];
                SPREAD_AS_LIST(spread_val)
                ObjArray *arr = as_array(spread_val);
                int arr_len = arr_count(arr);
                if (&R[a + 1 + fixed + arr_len] + 1 > fiber->stack_end)
                {
                    RT_ERROR("stack overflow (data)");
                }
                /* Shift spread elements into place */
                for (int si = 0; si < arr_len; si++)
                    R[a + 1 + fixed + si] = arr->data[si];
                nargs = fixed + arr_len;
            }
            Value callee = R[a];
            if (__builtin_expect(kwmap != nullptr && !is_native(callee) &&
                                     !(is_bound_method(callee) && is_native(as_bound_method(callee)->method)), 0))
            {
                /* A script function reached with a keyword map: name the
                ** arguments here, then go on as a plain positional call. */
                ObjClosure *kcl = is_closure(callee) ? as_closure(callee)
                                  : (is_bound_method(callee) && is_closure(as_bound_method(callee)->method))
                                        ? as_closure(as_bound_method(callee)->method) : nullptr;
                ObjClass *kclass = is_class(callee) ? as_class(callee) : nullptr;
                if (kclass)
                {
                    Value kinit = (init_selector_ >= 0 && init_selector_ < kclass->vtable_size)
                                      ? kclass->vtable[init_selector_] : val_nil_bare();
                    if (is_closure(kinit))
                        kcl = as_closure(kinit);
                }
                /* a class whose __init__ or constructor is native takes the map there, as a native does */
                const bool native_class = kclass && !kcl && class_is_native_made(kclass, init_selector_);
                if (!kcl && !native_class)
                {
                    int count;
                    SAVE_IP();
                    if (prepare_call(callee, nullptr, &R[a], nargs, kwmap, fiber->stack_end, &count))
                    {
                        call_a = a;
                        call_nargs = count;
                        call_nresults = nresults;
                        goto op_call_shared;
                    }
                    if (had_error_)
                        ERROR_EXIT();
                    if (is_undefined_global(callee) && ZEN_OP(ip[-1]) == OP_CALLGLOBAL && (int)ZEN_A(ip[-1]) == a)
                        UNDEFINED_GLOBAL_ERROR(ZEN_BX(*ip));
                    if (!is_class(callee) && !is_bound_method(callee))
                        RT_ERROR("TypeError: '%s' object is not callable", zen_type_name_of(callee));
                    if (is_class(callee))
                        RT_ERROR("TypeError: %s() takes no arguments", kclass->name->chars);
                    RT_ERROR("TypeError: keyword arguments need a function the compiler can see (or a native function)");
                }
                if (kcl)
                {
                    SAVE_IP();
                    if (!bind_keyword_args(kcl->func, &R[a + 1], &nargs, kwmap, fiber->stack_end))
                        ERROR_EXIT();
                    kwmap = nullptr;
                }
            }
            /* Mark string args as shared — protects against in-place
               mutation in the callee corrupting the caller's copies. */
            for (int ai = 0; ai < nargs; ai++) {
                Value av = R[a + 1 + ai];
                if (__builtin_expect(is_string(av), 0))
                    av.as.obj->flags |= OBJ_FLAG_SHARED;
            }
            /* Bound method (`f = obj.m; f(x)`): lay the call out exactly as
            ** OP_INVOKE does -- receiver in the callee's slot, arguments
            ** after it, frame base at the receiver, result back in R[a].
            ** The closure path below is shared: cbase is where it puts the
            ** frame base (R[a+1] for a plain call, R[a] for a bound method)
            ** and so is the number of leading self slots in front of the
            ** declared parameters (a method's arity does not count self,
            ** its parameters start at base[1]). */
            Value *cbase = &R[a + 1];
            int so = 0;
            if (__builtin_expect(is_bound_method(callee), 0))
            {
                ObjBoundMethod *bm = as_bound_method(callee);
                R[a] = bm->receiver;
                callee = bm->method;
                cbase = &R[a];
                so = 1;
                if (is_native(callee))
                {
                    /* ClassBuilder convention: args[-1] = self. */
                    ObjNative *nat = as_native(callee);
                    SAVE_IP();
                    int nret = __builtin_expect(kwmap != nullptr, 0) ? call_native_kw(this, nat, &R[a + 1], nargs, kwmap, fiber->stack_end)
                                     : call_native(this, nat, &R[a + 1], nargs);
                    if (had_error_)
                        ERROR_EXIT();
                    COPY_NATIVE_RESULTS(&R[a], &R[a + 1], nret, nresults);
                    NEXT();
                }
                /* kwmap != nullptr never gets here: the check above already
                ** rejected it, a bound method is not a native. */
            }
            if (is_closure(callee))
            {
                /* Script closure — hot path */
                ObjClosure *cl = as_closure(callee);
                ObjFunc *fn = cl->func;

                /* The common call: exact argument count, no defaults, no
                ** *args, not generic, not a generator. One combined test;
                ** everything else falls through to the general path below. */
                if (__builtin_expect((fn->generic_arity | fn->default_count | (int32_t)fn->is_generator) == 0 &&
                                         fn->arity == nargs, 1))
                {
                    if (fiber->frame_count >= kMaxFrames)
                        RT_ERROR("stack overflow");
                    CHECK_STACK_SPACE(fiber, cbase, fn->num_regs);
                    CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
                    new_frame->closure = cl;
                    new_frame->constants = cl->func->constants;
                    new_frame->upvalues = cl->upvalues;
                    new_frame->func = fn;
                    new_frame->ip = fn->code;
                    new_frame->base = cbase;
                    new_frame->ret_reg = a;
                    new_frame->ret_count = nresults;
                    fiber->stack_top = new_frame->base + fn->num_regs;
                    clear_new_regs(new_frame->base, nargs + so, fn->num_regs);
                    ++ip;
                    SAVE_IP();
                    ENTER_FRAME(new_frame, fn, cl, cbase);
                    DISPATCH();
                }

                /* A generic function called without <...> syntax must not
                ** silently treat its first value argument(s) as the type
                ** parameter(s) — OP_CALL_GENERIC is the only opcode that
                ** knows how to split type args from value args. */
                if (fn->generic_arity > 0)
                {
                    RT_ERROR("'%s' is generic and must be called with <...> type arguments",
                              fn->name ? fn->name->chars : "?");
                }

                /* Generator function: create a suspended fiber instead of calling */
                if (fn->is_generator)
                {
                    SAVE_IP();
                    ObjFiber *gen = make_generator(cl, so ? cbase : nullptr, cbase + so, nargs);
                    if (!gen)
                        ERROR_EXIT();
                    R[a] = val_obj((Obj *)gen);
                    if (__builtin_expect(nresults > 1, 0))
                    {
                        SAVE_IP();
                        if (!zen_unpack_values(this, R[a], &R[a], nresults, -1))
                            ERROR_EXIT();
                    }
                    NEXT();
                }

                if (fiber->frame_count >= kMaxFrames)
                {
                    RT_ERROR("stack overflow");
                }
                CHECK_STACK_SPACE(fiber, cbase, fn->num_regs);
                CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
                new_frame->closure = cl;
                new_frame->constants = cl->func->constants;
                new_frame->upvalues = cl->upvalues;
                new_frame->func = fn;
                new_frame->ip = fn->code;
                new_frame->base = cbase;
                new_frame->ret_reg = a;
                new_frame->ret_count = nresults;

                /* Vararg packing: def f(*args) -> arity<0 */
                if (fn->arity < 0)
                {
                    int min_args = (-fn->arity) - 1;
                    if (nargs < min_args - fn->default_count)
                        ARG_COUNT_ERROR("TypeError: expected at least %d args but got %d", min_args - fn->default_count, nargs);
                    FILL_VARARG_DEFAULTS(fn, new_frame->base + so, nargs, min_args);
                    int extra = nargs - min_args;
                    gc_pause(&gc_);
                    ObjArray *arr = new_array(&gc_);
                    if (extra > 0)
                        array_push_n(&gc_, arr, new_frame->base + so + min_args, extra);
                    new_frame->base[so + min_args] = val_obj((Obj *)arr);
                    gc_resume(&gc_);
                }
                else
                {
                    /* Apply defaults for missing trailing args */
                    int required = fn->arity - fn->default_count;
                    if (nargs < required)
                        ARG_COUNT_ERROR("TypeError: expected at least %d args but got %d", required, nargs);
                    if (nargs > fn->arity)
                        ARG_COUNT_ERROR("TypeError: expected at most %d args but got %d", fn->arity, nargs);
                    /* Extend stack first so writes are within bounds */
                    fiber->stack_top = new_frame->base + fn->num_regs;
                    for (int di = nargs; di < fn->arity; di++)
                        new_frame->base[so + di] = fn->defaults[di - required];
                }

                fiber->stack_top = new_frame->base + fn->num_regs;
                {
                    int used = so + (fn->arity < 0 ? ((-fn->arity - 1) + 1) : fn->arity);
                    clear_new_regs(new_frame->base, used, fn->num_regs);
                }
                ++ip;
                SAVE_IP();
                ENTER_FRAME(new_frame, fn, cl, cbase);
                DISPATCH();
            }
            if (is_native(callee))
            {
                ObjNative *nat = as_native(callee);
                SAVE_IP();
                int nret = __builtin_expect(kwmap != nullptr, 0) ? call_native_kw(this, nat, &R[a + 1], nargs, kwmap, fiber->stack_end)
                                 : call_native(this, nat, &R[a + 1], nargs);
                if (had_error_)
                    ERROR_EXIT();
                COPY_NATIVE_RESULTS(&R[a], &R[a + 1], nret, nresults);
                NEXT();
            }

            if (is_class(callee))
            {
                /* Class call → create instance + call init */
                ObjClass *klass = as_class(callee);

                /* Check if script is allowed to instantiate this class */
                if (!klass->constructable)
                {
                    RT_ERROR("class '%s' cannot be instantiated from script", klass->name->chars);
                }

                ObjInstance *inst = new_instance(&gc_, klass);
                R[a] = val_obj((Obj *)inst);

                /* __init__ sits in the vtable at its selector's slot like
                ** every other method, and a subclass's vtable is flattened
                ** from its parents: one indexed load, no interning and no
                ** method-map probe per construction — and an inherited
                ** constructor is found at any depth, not just one level up. */
                Value init_method = (init_selector_ >= 0 && init_selector_ < klass->vtable_size)
                                        ? klass->vtable[init_selector_]
                                        : val_nil_bare();
                bool found = !is_nil(init_method);

                /* Call native constructor if the class (or parent) has one;
                ** an __init__ that calls super().__init__(...) runs it there */
                ObjClass *ctor_src = klass;
                while (ctor_src && !ctor_src->native_ctor)
                    ctor_src = ctor_src->parent;
                if (ctor_src && ctor_src->native_ctor &&
                    !(found && is_closure(init_method) && as_closure(init_method)->func->calls_super_init))
                {
                    /* Like every other native it runs with the GC paused, and a
                    ** failure stops here rather than continuing into __init__
                    ** with null data. */
                    SAVE_IP();
                    const bool ctor_kw = __builtin_expect(kwmap != nullptr, 0) && !found;
                    if (ctor_kw)
                    {
                        kwargs_ = kwmap;
                        kwargs_taken_ = false;
                    }
                    gc_pause(&gc_);
                    inst->native_data = ctor_src->native_ctor(this, nargs, &R[a + 1]);
                    gc_resume(&gc_);
                    if (ctor_kw)
                    {
                        kwargs_ = nullptr;
                        if (!had_error_ && !kwargs_taken_)
                            RT_ERROR("TypeError: %s() takes no keyword arguments", klass->name->chars);
                    }
                    if (had_error_)
                        ERROR_EXIT();
                }

                if (found && is_closure(init_method))
                {
                    ObjClosure *cl = as_closure(init_method);
                    ObjFunc *fn = cl->func;
                    /* A generic __init__<T> constructed via plain ClassName(x)
                    ** (no <...>) must not silently bind x into T's register —
                    ** same failure mode as a plain generic function/method
                    ** called without <...>, just reached via construction. */
                    if (fn->generic_arity > 0)
                    {
                        RT_ERROR("'%s.__init__' is generic and must be constructed with <...> type arguments",
                                  klass->name->chars);
                    }
                    /* Check arity (init's arity = user params, self is implicit) */
                    if (fn->arity < 0)
                    {
                        int min_args = (-fn->arity) - 1;
                        if (nargs < min_args - fn->default_count)
                            RT_ERROR("init() expects at least %d args but got %d", min_args - fn->default_count, nargs);
                    }
                    else if (fn->default_count > 0)
                    {
                        int required = fn->arity - fn->default_count;
                        if (nargs < required)
                            RT_ERROR("init() expects at least %d args but got %d", required, nargs);
                        if (nargs > fn->arity)
                            RT_ERROR("init() expects at most %d args but got %d", fn->arity, nargs);
                    }
                    else if (nargs != fn->arity)
                    {
                        RT_ERROR("init() expects %d args but got %d", fn->arity, nargs);
                    }
                    /* Set up frame: R[a] = instance (self), args at R[a+1..] */
                    if (fiber->frame_count >= kMaxFrames)
                    {
                        RT_ERROR("stack overflow");
                    }
                    CHECK_STACK_SPACE(fiber, &R[a], fn->num_regs);
                    CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
                    new_frame->closure = cl;
                    new_frame->constants = cl->func->constants;
                    new_frame->upvalues = cl->upvalues;
                    new_frame->func = fn;
                    new_frame->ip = fn->code;
                    new_frame->base = &R[a]; /* self at base[0], args at base[1..] */
                    new_frame->ret_reg = a;
                    new_frame->ret_count = nresults;
                    fiber->stack_top = new_frame->base + fn->num_regs;

                    /* Fill in default values for missing args */
                    if (fn->arity >= 0 && fn->default_count > 0 && nargs < fn->arity)
                    {
                        int required = fn->arity - fn->default_count;
                        for (int di = nargs; di < fn->arity; di++)
                            new_frame->base[1 + di] = fn->defaults[di - required];
                    }

                    /* *args: the extras become one list in the vararg slot, as for any other call */
                    if (fn->arity < 0)
                    {
                        const int min_args = (-fn->arity) - 1;
                        FILL_VARARG_DEFAULTS(fn, new_frame->base + 1, nargs, min_args);
                        const int extra = nargs - min_args;
                        gc_pause(&gc_);
                        ObjArray *rest = new_array(&gc_);
                        if (extra > 0)
                            array_push_n(&gc_, rest, new_frame->base + 1 + min_args, extra);
                        new_frame->base[1 + min_args] = val_obj((Obj *)rest);
                        gc_resume(&gc_);
                    }

                    /* Clear unused regs: self(1) + arity args */
                    {
                        int used = 1 + (fn->arity >= 0 ? fn->arity : -fn->arity);
                        clear_new_regs(new_frame->base, used, fn->num_regs);
                    }

                    ++ip;
                    SAVE_IP();
                    ENTER_FRAME(new_frame, fn, cl, &R[a]);
                    DISPATCH();
                }
                else if (found && is_native(init_method))
                {
                    /* Native __init__ — call it directly with self at R[a] */
                    ObjNative *nat = as_native(init_method);
                    SAVE_IP();
                    if (__builtin_expect(kwmap != nullptr, 0))
                        call_native_kw(this, nat, &R[a + 1], nargs, kwmap, fiber->stack_end);
                    else
                        call_native(this, nat, &R[a + 1], nargs);
                    if (had_error_)
                        ERROR_EXIT();
                    /* Result is still R[a] = the instance */
                    UNPACK_SINGLE_RESULT(a, nresults);
                    NEXT();
                }
                else if (nargs > 0 && !ctor_src)
                {
                    /* Error only if no init AND no native_ctor handled the args */
                    RT_ERROR("class '%s' has no init() but received %d args", klass->name->chars, nargs);
                }
                /* No init and no args (or native_ctor consumed them) — just return the instance */
                UNPACK_SINGLE_RESULT(a, nresults);
                NEXT();
            }
            /* Struct construction: allocate and fill, no frame pushed and no
            ** re-entry, so it lives outside execute() where it does not add
            ** to the register pressure every other opcode pays for. */
            if (is_struct_def(callee))
            {
                SAVE_IP();
                if (!call_make_struct(R, a, nargs, callee))
                    ERROR_EXIT();
                UNPACK_SINGLE_RESULT(a, nresults);
                NEXT();
            }
            if (is_native_struct_def(callee))
            {
                SAVE_IP();
                call_make_native_struct(R, a, nargs, callee);
                UNPACK_SINGLE_RESULT(a, nresults);
                NEXT();
            }
            if (is_undefined_global(R[a]))
            {
                R[a] = val_nil_bare();
                R[a].as.integer = 0;
                if (ZEN_OP(ip[-1]) == OP_CALLGLOBAL && (int)ZEN_A(ip[-1]) == a)
                    UNDEFINED_GLOBAL_ERROR(ZEN_BX(*ip));
            }
            /* an instance with __call__, a decorated method: laid out again as a call this opcode takes */
            {
                const Value self = R[a];
                int count;
                SAVE_IP();
                if (prepare_call(callee, so ? &self : nullptr, &R[a], nargs, nullptr, fiber->stack_end, &count))
                {
                    call_a = a;
                    call_nargs = count;
                    call_nresults = nresults;
                    goto op_call_shared;
                }
                if (had_error_)
                    ERROR_EXIT();
            }
            RT_ERROR("'%s' object is not callable", zen_type_name_of(callee));
        }

        CASE(OP_CALL_GENERIC)
        {
            /* 2-word: word1=[OP|base|nargs|nresults] (nargs = ngeneric+nvalue,
            ** contiguous registers, same as OP_CALL); word2=ngeneric (low 16 bits). */
            uint32_t i = *ip;
            int a = ZEN_A(i);
            int nargs = ZEN_B(i);
            int nresults = ZEN_C(i);
            uint32_t word2 = *(++ip);
            int ngeneric = (int)(word2 & 0xFFFF);

            Value callee = R[a];
            if (!is_closure(callee))
            {
                RT_ERROR("generic call target must be a script function (got %s)", val_type_str(callee));
            }
            ObjClosure *cl = as_closure(callee);
            ObjFunc *fn = cl->func;

            if (fn->generic_arity == 0)
            {
                RT_ERROR("'%s' is not generic — called with <...> but takes no type arguments",
                          fn->name ? fn->name->chars : "?");
            }
            if (ngeneric != fn->generic_arity)
            {
                RT_ERROR("'%s' expects %d type argument%s but got %d",
                          fn->name ? fn->name->chars : "?", fn->generic_arity,
                          fn->generic_arity == 1 ? "" : "s", ngeneric);
            }
            for (int gi = 0; gi < ngeneric; gi++)
            {
                if (!is_class(R[a + 1 + gi]))
                {
                    RT_ERROR("'%s': type argument %d is not a type", fn->name ? fn->name->chars : "?", gi + 1);
                }
            }

            int nvalue = nargs - ngeneric;
            /* Mark string args as shared, same as OP_CALL. */
            for (int ai = 0; ai < nargs; ai++)
            {
                Value av = R[a + 1 + ai];
                if (__builtin_expect(is_string(av), 0))
                    av.as.obj->flags |= OBJ_FLAG_SHARED;
            }

            if (fn->is_generator)
            {
                RT_ERROR("generic generators are not supported yet");
            }
            if (fiber->frame_count >= kMaxFrames)
            {
                RT_ERROR("stack overflow");
            }
            CHECK_STACK_SPACE(fiber, &R[a + 1], fn->num_regs);
            CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
            new_frame->closure = cl;
            new_frame->constants = cl->func->constants;
            new_frame->upvalues = cl->upvalues;
            new_frame->func = fn;
            new_frame->ip = fn->code;
            new_frame->base = &R[a + 1]; /* base[0..ngeneric-1]=types, base[ngeneric..]=values */
            new_frame->ret_reg = a;
            new_frame->ret_count = nresults;

            if (fn->arity < 0)
            {
                int min_args = (-fn->arity) - 1;
                if (nvalue < min_args - fn->default_count)
                    ARG_COUNT_ERROR("TypeError: expected at least %d args but got %d", min_args - fn->default_count, nvalue);
                FILL_VARARG_DEFAULTS(fn, new_frame->base + ngeneric, nvalue, min_args);
                int extra = nvalue - min_args;
                gc_pause(&gc_);
                ObjArray *arr = new_array(&gc_);
                if (extra > 0)
                    array_push_n(&gc_, arr, new_frame->base + ngeneric + min_args, extra);
                new_frame->base[ngeneric + min_args] = val_obj((Obj *)arr);
                gc_resume(&gc_);
            }
            else
            {
                int required = fn->arity - fn->default_count;
                if (nvalue < required)
                    ARG_COUNT_ERROR("TypeError: expected at least %d args but got %d", required, nvalue);
                if (nvalue > fn->arity)
                    ARG_COUNT_ERROR("TypeError: expected at most %d args but got %d", fn->arity, nvalue);
                fiber->stack_top = new_frame->base + fn->num_regs;
                for (int di = nvalue; di < fn->arity; di++)
                    new_frame->base[ngeneric + di] = fn->defaults[di - required];
            }

            fiber->stack_top = new_frame->base + fn->num_regs;
            {
                int used_value = fn->arity < 0 ? ((-fn->arity - 1) + 1) : fn->arity;
                int used = ngeneric + used_value;
                clear_new_regs(new_frame->base, used, fn->num_regs);
            }
            ++ip;
            SAVE_IP();
            ENTER_FRAME(new_frame, fn, cl, &R[a + 1]);
            DISPATCH();
        }
        }

        CASE(OP_CALLGLOBAL)
        {
            /* GETGLOBAL + CALL in one dispatch. Word 2 carries the global
            ** index. The callee is read into R[A] exactly as GETGLOBAL
            ** would have done and the call then continues on OP_CALL's own
            ** path, so closures, natives, classes, bound methods and every
            ** error message behave precisely as in the two-instruction
            ** form. Only the dispatch is saved. */
            call_a = ZEN_A(*ip);
            call_nargs = ZEN_B(*ip);
            call_nresults = ZEN_C(*ip);
            ++ip;
            R[call_a] = globals_[ZEN_BX(*ip)];
            /* Calling a native with plain positional arguments — a script
            ** driving engine code does this every frame — needs none of the
            ** general path: no spread to expand, no keyword map, no class or
            ** struct construction, no frame to push. Those checks are what
            ** OP_CALL's 400 lines are for, and jumping into them cost the
            ** whole body's register pressure for a call that just forwards
            ** its arguments. Everything else still falls through unchanged. */
            {
                Value gcallee = R[call_a];
                if (__builtin_expect(is_native(gcallee) &&
                                     !(call_nargs & 0xC0), 1))
                {
                    ObjNative *nat = as_native(gcallee);
                    if (__builtin_expect(nat->generic_arity == 0, 1))
                    {
                        SAVE_IP();
                        /* Mark string args shared, as the general path does:
                        ** a native may hold on to one past the call. */
                        for (int ai = 0; ai < call_nargs; ai++)
                        {
                            Value av = R[call_a + 1 + ai];
                            if (__builtin_expect(is_obj(av) && is_string(av), 0))
                                av.as.obj->flags |= OBJ_FLAG_SHARED;
                        }
                        SAVE_IP();
                        int nret = call_native(this, nat, &R[call_a + 1], call_nargs);
                        if (had_error_)
                            ERROR_EXIT();
                        COPY_NATIVE_RESULTS(&R[call_a], &R[call_a + 1], nret, call_nresults);
                        NEXT();
                    }
                }
            }
            goto op_call_shared;
        }

        CASE(OP_NEXT)
        {
            /* next(gen) — advance a generator one step and yield its value.
            ** Generators are fibers here, and `for v in gen()` already knows
            ** how to resume one; this is the same sequence, reached from an
            ** expression instead of a loop header, so a generator can be
            ** consumed as a stream. A finished generator raises rather than
            ** returning nil, so the caller can tell "no more" from a yielded
            ** nil. */
            uint32_t i = *ip;
            Value it = R[ZEN_B(i)];
            /* C (next_default below): 0 for next(it); the register of the default plus
            ** one for next(it, default). Read only where it is needed: a live
            ** generator, the common case, never looks at it. */
            if (__builtin_expect(!is_fiber(it), 0))
            {
                /* An iterator iter() made, or an instance with __next__: the step
                ** `for` takes. The default stands for StopIteration. */
                if (!is_instance(it))
                {
                    RT_ERROR("TypeError: '%s' object is not an iterator", val_type_str(it));
                }
                Value item, pos = val_int(-1);
                SAVE_IP();
                const int step = iter_step(&it, &pos, &item);
                LOAD_STATE();
                if (step < 0)
                    ERROR_EXIT();
                if (step == 0)
                {
                    const int next_default = ZEN_C(i);
                    if (next_default == 0)
                    {
                        RT_ERROR("StopIteration: ");
                    }
                    R[ZEN_A(i)] = R[next_default - 1];
                    NEXT();
                }
                R[ZEN_A(i)] = item;
                NEXT();
            }
            ObjFiber *target = as_fiber(it);
            if (target->state == FIBER_DONE)
            {
                const int next_default = ZEN_C(i);
                if (next_default != 0)
                {
                    R[ZEN_A(i)] = R[next_default - 1];
                    NEXT();
                }
                RT_ERROR("next() on an exhausted generator");
            }
            if (target->state == FIBER_RUNNING)
            {
                RT_ERROR("next() on a running generator");
            }
            if (fiber_depth_ >= kMaxFiberDepth && c_stack_low())
            {
                RT_ERROR("RecursionError: maximum recursion depth exceeded (generators inside generators)");
            }
            target->transfer_value = val_nil_bare();
            target->caller = fiber;
            target->state = FIBER_RUNNING;
            fiber->state = FIBER_SUSPENDED;
            current_fiber_ = target;

            if (target->yield_dest >= 0)
            {
                CallFrame &tf = target->frames[target->frame_count - 1];
                tf.base[target->yield_dest] = val_nil_bare();
                target->yield_dest = -1;
            }

            ++fiber_depth_;
            SAVE_IP();
            /* the native call's stop depth belongs to its own fiber, not to this one */
            const int saved_stop_depth = external_call_stop_depth_;
            external_call_stop_depth_ = -1;
            execute(target);
            external_call_stop_depth_ = saved_stop_depth;
            --fiber_depth_;

            fiber->state = FIBER_RUNNING;
            current_fiber_ = fiber;

            if (had_error_ || target->state == FIBER_ERROR)
            {
                target->state = FIBER_DONE; /* a generator that raised is finished */
                ERROR_EXIT();
            }

            LOAD_STATE();

            if (target->state == FIBER_DONE)
            {
                const int next_default = ZEN_C(i);
                if (next_default != 0)
                {
                    R[ZEN_A(i)] = R[next_default - 1];
                    NEXT();
                }
                RT_ERROR("next() on an exhausted generator");
            }
            R[ZEN_A(i)] = target->transfer_value;
            NEXT();
        }

        CASE(OP_ZIPNEXT)
        {
            ZEN_GC_SAFEPOINT(); /* the loop's back edge */
            const uint32_t i = *ip;
            const int32_t offset = (int32_t)ip[1];
            ++ip;
            SAVE_IP();
            const int step = zip_next(&R[ZEN_B(i)], ZEN_C(i), &R[ZEN_A(i)]);
            LOAD_STATE();
            if (step < 0)
                ERROR_EXIT();
            if (step > 0)
                ip += offset;
            NEXT();
        }

        CASE(OP_ITER)
        {
            /* iter(x): what `for` would walk. __iter__ of an instance is a nested call. */
            const uint32_t i = *ip;
            Value it;
            SAVE_IP();
            if (!iter_of(R[ZEN_B(i)], &it))
                ERROR_EXIT();
            LOAD_STATE();
            R[ZEN_A(i)] = it;
            NEXT();
        }

        CASE(OP_RETURNNIL)
        {
            /* `return None` / end of function. Own fast path (the value is
            ** the constant nil); the general path is OP_RETURN's, entered
            ** as `RETURN R[0], 1` — every function has a register 0 and it
            ** is dead once the frame returns. */
            if (fiber->open_upvalues && fiber->open_upvalues->location >= frame->base)
                close_upvalues(fiber, frame->base);
            if (__builtin_expect(fiber->frame_count > 1 && frame->ret_count == 1 &&
                                     external_call_stop_depth_ < 0, 1))
            {
                int ret_reg = frame->ret_reg;
                fiber->frame_count--;
                CallFrame *caller_frame = frame - 1;
                caller_frame->base[ret_reg] = val_nil_bare();
                fiber->stack_top = caller_frame->base + caller_frame->func->num_regs;
                LOAD_STATE_FROM(caller_frame);
                DISPATCH();
            }
            R[0] = val_nil_bare();
            ret_word = ZEN_ENCODE(OP_RETURN, 0, 1, 0);
            goto op_return_slow;
        }
        CASE(OP_RETURN)
        {
            uint32_t i = *ip;
            int a = ZEN_A(i);
            int nresults = ZEN_B(i);

            /* Close upvalues do frame actual — skip se não há nenhum aberto */
            if (fiber->open_upvalues && fiber->open_upvalues->location >= frame->base)
                close_upvalues(fiber, frame->base);

            /* Copiar resultados para o caller */
            int ret_reg = frame->ret_reg;
            int ret_count = frame->ret_count;

            /* The common return: one value wanted, one provided, a script
            ** caller below, no native waiting at a stop depth. */
            if (__builtin_expect(fiber->frame_count > 1 && ret_count == 1 && nresults == 1 &&
                                     external_call_stop_depth_ < 0, 1))
            {
                fiber->frame_count--;
                CallFrame *caller_frame = frame - 1;
                caller_frame->base[ret_reg] = R[a];
                fiber->stack_top = caller_frame->base + caller_frame->func->num_regs;
                LOAD_STATE_FROM(caller_frame);
                DISPATCH();
            }
            ret_word = i;
            goto op_return_slow;
        }
        op_return_slow:
        {
            /* Upvalues are already closed by whichever entry came here. */
            uint32_t i = ret_word;
            int a = ZEN_A(i);
            int nresults = ZEN_B(i);
            int ret_reg = frame->ret_reg;
            int ret_count = frame->ret_count;

            fiber->frame_count--;
            if (fiber->frame_count == 0)
            {
                /* Retorno do top-level */
                fiber->state = FIBER_DONE;
                if (fiber->caller)
                {
                    Value rv = nresults > 0 ? R[a] : val_nil_bare();
                    if (__builtin_expect(is_string(rv), 0))
                        rv.as.obj->flags |= OBJ_FLAG_SHARED;
                    fiber->transfer_value = rv; /* yield from and StopIteration.value read it */
                    fiber->caller->transfer_value = rv;
                    fiber->caller->state = FIBER_RUNNING;
                    current_fiber_ = fiber->caller;
                }
                return;
            }

            /* Copiar resultados */
            CallFrame *caller_frame = &fiber->frames[fiber->frame_count - 1];
            Value *caller_base = caller_frame->base;
            int copy_count = ret_count < 0 ? nresults : ret_count;
            if (copy_count > nresults)
                copy_count = nresults;

            /* `a, b = f()` where f did not return two values: one is a sequence
            ** to unpack, anything else is an error as in CPython. The error
            ** belongs to the caller's line. */
            if (__builtin_expect(ret_count > 1 && nresults != ret_count, 0))
            {
                bool unpacked;
                --caller_frame->ip; /* the caller runs again: an error is its call's */
                /* __iter__ or __next__ of the value may run: above the caller's registers and the value */
                fiber->stack_top = caller_base + caller_frame->func->num_regs;
                if (fiber->stack_top <= &R[a])
                    fiber->stack_top = &R[a] + 1;
                if (nresults == 1)
                    unpacked = zen_unpack_values(this, R[a], &caller_base[ret_reg], ret_count, -1);
                else
                {
                    if (nresults <= 0)
                        runtime_error("TypeError: cannot unpack non-iterable NoneType object");
                    else if (nresults > ret_count)
                        runtime_error("ValueError: too many values to unpack (expected %d)", ret_count);
                    else
                        runtime_error("ValueError: not enough values to unpack (expected %d, got %d)", ret_count, nresults);
                    unpacked = false;
                }
                if (!unpacked)
                {
                    fiber->stack_top = caller_base + caller_frame->func->num_regs;
                    LOAD_STATE_FROM(caller_frame);
                    ERROR_EXIT();
                }
                ++caller_frame->ip;
                copy_count = ret_count;
                goto ret_copied;
            }

            /* Fast path: single return (most common), then void, then multi */
            if (__builtin_expect(copy_count == 1, 1))
            {
                if (__builtin_expect(ret_count == 1 && nresults > 1, 0))
                    caller_base[ret_reg] = pack_results(&gc_, &R[a], nresults);
                else
                    caller_base[ret_reg] = R[a];
            }
            else if (__builtin_expect(copy_count <= 0, 0))
            {
                /* void return — nothing to copy */
            }
            else
            {
                for (int j = 0; j < copy_count; j++)
                    caller_base[ret_reg + j] = R[a + j];
            }
            /* Nil-fill remaining */
            for (int j = copy_count; j < ret_count && ret_count > 0; j++)
            {
                caller_base[ret_reg + j] = val_nil_bare();
            }
        ret_copied:

            /* The callee's registers that overlap the caller's frame keep
            ** whatever the callee left there. They were live (scanned)
            ** during the callee, so they can never dangle; the GC merely
            ** treats them as conservatively alive until the caller reuses
            ** them, as Lua does. The slots above the caller's frame lie
            ** outside the scan and every new frame nils its own registers
            ** on entry (clear_new_regs), so no memset is needed here. */

            fiber->stack_top = caller_base + caller_frame->func->num_regs;
            if (external_call_stop_depth_ >= 0 && fiber->frame_count <= external_call_stop_depth_)
            {
                return;
            }
            LOAD_STATE_FROM(caller_frame);
            DISPATCH();
        }

        /* --- Closures / Upvalues --- */
        CASE(OP_CLOSURE)
        {
            uint32_t i = *ip;
            int a = ZEN_A(i);
            ObjFunc *fn = as_func(K[ZEN_BX(i)]);

            int nuv = fn->upvalue_count;
            ObjClosure *cl = (ObjClosure *)gc_new_obj(&gc_, sizeof(ObjClosure), OBJ_CLOSURE);
            cl->func = fn;
            cl->upvalues = nullptr;
            cl->upvalue_count = 0;
            R[a] = val_obj((Obj *)cl);
            if (nuv > 0)
            {
                cl->upvalues = (ObjUpvalue **)zen_alloc_owned(&gc_, &cl->obj, nuv * sizeof(ObjUpvalue *));
                for (int j = 0; j < nuv; j++)
                    cl->upvalues[j] = nullptr;
                cl->upvalue_count = nuv;
                for (int j = 0; j < nuv; j++)
                {
                    UpvalDesc &desc = fn->upval_descs[j];
                    if (desc.is_local)
                    {
                        /* Capture from enclosing frame's registers */
                        cl->upvalues[j] = capture_upvalue(fiber, &R[desc.index]);
                    }
                    else
                    {
                        /* Copy from enclosing closure's upvalue */
                        cl->upvalues[j] = UV[desc.index];
                    }
                }
            }
            else
            {
                cl->upvalue_count = 0;
            }
            NEXT();
        }

        CASE(OP_GETUPVAL)
        {
            uint32_t i = *ip;
            Value uv = *UV[ZEN_B(i)]->location;
            /* Mark shared: the string lives in both the parent frame's
               register and this frame's register — intra-frame scan
               at OP_ADD cannot detect cross-frame aliases. */
            if (__builtin_expect(is_string(uv), 0))
                uv.as.obj->flags |= OBJ_FLAG_SHARED;
            R[ZEN_A(i)] = uv;
            NEXT();
        }

        CASE(OP_SETUPVAL)
        {
            uint32_t i = *ip;
            { Value v = R[ZEN_A(i)]; if (is_string(v) && is_obj(v)) v.as.obj->flags |= OBJ_FLAG_SHARED; }
            *UV[ZEN_B(i)]->location = R[ZEN_A(i)];
            NEXT();
        }

        CASE(OP_CLOSE)
        {
            uint32_t i = *ip;
            close_upvalues(fiber, &R[ZEN_A(i)]);
            NEXT();
        }

        /* --- Fibers --- */
        CASE(OP_NEWFIBER)
        {
            uint32_t i = *ip;
            if (!is_closure(R[ZEN_B(i)]))
            {
                RT_ERROR("spawn expects a function");
            }
            ObjClosure *cl = as_closure(R[ZEN_B(i)]);
            ObjFiber *f = new_fiber(cl, 256);
            R[ZEN_A(i)] = val_obj((Obj *)f);
            NEXT();
        }

        CASE(OP_RESUME)
        {
            uint32_t i = *ip;
            if (!is_fiber(R[ZEN_B(i)]))
            {
                RT_ERROR("resume expects a fiber");
            }
            ObjFiber *target = as_fiber(R[ZEN_B(i)]);
            Value send_val = R[ZEN_C(i)];
            ++ip;
            SAVE_IP();

            if (target->state == FIBER_DONE)
            {
                R[ZEN_A(i)] = val_nil_bare();
                DISPATCH();
            }
            if (target->state == FIBER_RUNNING)
            {
                --ip;
                RT_ERROR("cannot resume running fiber");
            }

            if (__builtin_expect(is_string(send_val), 0))
                send_val.as.obj->flags |= OBJ_FLAG_SHARED;
            target->transfer_value = send_val;
            target->caller = fiber;
            target->state = FIBER_RUNNING;
            fiber->state = FIBER_SUSPENDED;
            current_fiber_ = target;

            /* If resuming a suspended fiber (not first time), write
               transfer_value into the yield_dest register */
            if (target->yield_dest >= 0)
            {
                CallFrame &tf = target->frames[target->frame_count - 1];
                Value *target_regs = tf.base;
                target_regs[target->yield_dest] = send_val;
                target->yield_dest = -1;
            }

            if (fiber_depth_ >= kMaxFiberDepth)
            {
                --ip;
                RT_ERROR("fiber resume depth exceeded");
            }
            ++fiber_depth_;
            /* the native call's stop depth belongs to its own fiber, not to this one */
            const int saved_stop_depth = external_call_stop_depth_;
            external_call_stop_depth_ = -1;
            execute(target);
            external_call_stop_depth_ = saved_stop_depth;
            --fiber_depth_;

            /* Voltámos — target fez yield ou terminou */
            fiber->state = FIBER_RUNNING;
            current_fiber_ = fiber;
            R[ZEN_A(i)] = target->transfer_value;
            LOAD_STATE();
            DISPATCH();
        }

        CASE(OP_YIELD)
        {
            uint32_t i = *ip;
            ++ip;
            SAVE_IP();

            if (!fiber->caller)
            {
                --ip;
                RT_ERROR("yield outside of fiber");
            }

            Value yv = R[ZEN_B(i)];
            if (__builtin_expect(is_string(yv), 0))
                yv.as.obj->flags |= OBJ_FLAG_SHARED;
            fiber->transfer_value = yv;
            fiber->yield_dest = ZEN_A(i);
            fiber->state = FIBER_SUSPENDED;
            /* Retorna ao execute() do caller (que está em OP_RESUME) */
            return;
        }

        /* OP_AWAIT A, B — R[A] = await R[B]
        ** If R[B] is a fiber: resume it repeatedly until FIBER_DONE,
        ** then R[A] = last transfer_value (the return value).
        ** If R[B] is not a fiber: R[A] = R[B] (pass-through). */
        CASE(OP_AWAIT)
        {
            uint32_t i = *ip;
            ++ip;
            SAVE_IP();

            int a = ZEN_A(i);
            int b = ZEN_B(i);
            Value val = R[b];

            if (!is_fiber(val))
            {
                /* Not a fiber — pass through */
                R[a] = val;
                DISPATCH();
            }

            ObjFiber *target = as_fiber(val);

            /* Resume loop until done */
            while (target->state != FIBER_DONE)
            {
                if (target->state == FIBER_ERROR)
                {
                    --ip;
                    RT_ERROR("await: fiber error: %s",
                             target->error ? target->error->chars : "unknown");
                }
                if (target->state == FIBER_RUNNING)
                {
                    --ip;
                    RT_ERROR("await: cannot await running fiber");
                }

                target->transfer_value = val_nil_bare();
                target->caller = fiber;
                target->state = FIBER_RUNNING;
                fiber->state = FIBER_SUSPENDED;
                current_fiber_ = target;

                if (target->yield_dest >= 0)
                {
                    CallFrame &tf = target->frames[target->frame_count - 1];
                    tf.base[target->yield_dest] = val_nil_bare();
                    target->yield_dest = -1;
                }

                if (fiber_depth_ >= kMaxFiberDepth)
                {
                    --ip;
                    RT_ERROR("await: fiber depth exceeded");
                }
                ++fiber_depth_;
                /* the native call's stop depth belongs to its own fiber, not to this one */
                const int saved_stop_depth = external_call_stop_depth_;
                external_call_stop_depth_ = -1;
                execute(target);
                external_call_stop_depth_ = saved_stop_depth;
                --fiber_depth_;

                fiber->state = FIBER_RUNNING;
                current_fiber_ = fiber;

                if (had_error_)
                    ERROR_EXIT();
            }

            /* The return value was stored in fiber->transfer_value by the
            ** target's final RETURN (via fiber->caller->transfer_value). */
            R[a] = fiber->transfer_value;
            DISPATCH();
        }

        /* OP_FOR_ITER A, B (2-word: word2 = signed jump offset)
        ** R[B] = iterable (array or fiber)
        ** R[B+1] = index counter (for arrays, initialized to 0 before loop)
        ** R[A] = next value
        ** If iteration done → pc += word2 (exit loop) */
        CASE(OP_FOR_ITER)
        {
            uint32_t i = *ip;
            int32_t offset = (int32_t)ip[1]; /* word2 = signed jump */
            ip += 2;

            int a = ZEN_A(i);
            int b = ZEN_B(i);
            Value iterable = R[b];

            if (is_fiber(iterable))
            {
                ObjFiber *target = as_fiber(iterable);
                if (target->state == FIBER_DONE)
                {
                    ip += offset;
                    DISPATCH();
                }
                if (target->state == FIBER_RUNNING)
                {
                    --ip;
                    RT_ERROR("cannot iterate running fiber");
                }
                if (fiber_depth_ >= kMaxFiberDepth && c_stack_low())
                {
                    --ip;
                    RT_ERROR("RecursionError: maximum recursion depth exceeded (generators inside generators)");
                }

                /* Resume the fiber */
                target->transfer_value = val_nil_bare();
                target->caller = fiber;
                target->state = FIBER_RUNNING;
                fiber->state = FIBER_SUSPENDED;
                current_fiber_ = target;

                if (target->yield_dest >= 0)
                {
                    CallFrame &tf = target->frames[target->frame_count - 1];
                    Value *target_regs = tf.base;
                    target_regs[target->yield_dest] = val_nil_bare();
                    target->yield_dest = -1;
                }

                ++fiber_depth_;
                SAVE_IP();
                /* the native call's stop depth belongs to its own fiber, not to this one */
                const int saved_stop_depth = external_call_stop_depth_;
                external_call_stop_depth_ = -1;
                execute(target);
                external_call_stop_depth_ = saved_stop_depth;
                --fiber_depth_;

                fiber->state = FIBER_RUNNING;
                current_fiber_ = fiber;

                if (had_error_ || target->state == FIBER_ERROR)
                {
                    target->state = FIBER_DONE; /* a generator that raised is finished */
                    ERROR_EXIT();
                }

                LOAD_STATE();

                if (target->state == FIBER_DONE)
                {
                    ip += offset;
                    DISPATCH();
                }
                R[a] = target->transfer_value;
            }
            else if (is_array(iterable))
            {
                ObjArray *arr = as_array(iterable);
                int32_t idx = R[b + 1].as.integer;
                if (idx >= arr_count(arr))
                {
                    ip += offset;
                    DISPATCH();
                }
                R[a] = arr->data[idx];
                R[b + 1] = val_int(idx + 1);
            }
            else if (is_range(iterable))
            {
                ObjRange *rng = as_range(iterable);
                int64_t idx = R[b + 1].as.integer;
                int64_t cur;
                if (!range_item(rng, (uint64_t)idx, &cur))
                {
                    ip += offset;
                    DISPATCH();
                }
                R[a] = val_int(cur);
                R[b + 1] = val_int(idx + 1);
            }
            else if (is_string(iterable))
            {
                /* String iteration: yield each character as a 1-char string */
                const char *chars = safe_string_chars(iterable);
                int len = safe_string_len(iterable);
                int32_t idx = R[b + 1].as.integer;
                
                if (idx >= len)
                {
                    ip += offset;
                    DISPATCH();
                }
                
                /* Create a single-character string */
                ObjString *char_str = char_string(&gc_, (uint8_t)chars[idx]);
                R[a] = val_obj((Obj *)char_str);
                R[b + 1] = val_int(idx + 1);
            }
            else if (is_map(iterable))
            {
                /* Map/dict iteration not yet implemented */
                --ip;
                RT_ERROR("'for' on dicts requires calling .items(), .keys(), or .values()");
            }
            else
            {
                --ip;
                RT_ERROR("'for' requires an iterable (array, string, or generator)");
            }
            DISPATCH();
        }

        CASE(OP_FOR_NEXT)
        {
            ZEN_GC_SAFEPOINT(); /* the loop's back edge */
            uint32_t i = *ip;
            int32_t offset = (int32_t)ip[1]; /* word2 = signed jump */
            ip += 2;

            int a = ZEN_A(i);
            int b = ZEN_B(i);
            Value iterable = R[b];

            /* Arrays first: what nearly every `for x in ...` walks. */
            if (__builtin_expect(is_array(iterable), 1))
            {
                ObjArray *arr = as_array(iterable);
                int32_t idx = R[b + 1].as.integer;
                if (idx < arr_count(arr))
                {
                    R[a] = arr->data[idx];
                    R[b + 1] = val_int(idx + 1);
                    ip += offset;
                }
                DISPATCH();
            }

            if (is_fiber(iterable))
            {
                ObjFiber *target = as_fiber(iterable);
                if (target->state == FIBER_DONE)
                {
                    DISPATCH(); /* done: fall through to the code after the loop */
                }
                if (target->state == FIBER_RUNNING)
                {
                    --ip;
                    RT_ERROR("cannot iterate running fiber");
                }
                if (fiber_depth_ >= kMaxFiberDepth && c_stack_low())
                {
                    --ip;
                    RT_ERROR("RecursionError: maximum recursion depth exceeded (generators inside generators)");
                }

                /* Resume the fiber */
                target->transfer_value = val_nil_bare();
                target->caller = fiber;
                target->state = FIBER_RUNNING;
                fiber->state = FIBER_SUSPENDED;
                current_fiber_ = target;

                if (target->yield_dest >= 0)
                {
                    CallFrame &tf = target->frames[target->frame_count - 1];
                    Value *target_regs = tf.base;
                    target_regs[target->yield_dest] = val_nil_bare();
                    target->yield_dest = -1;
                }

                ++fiber_depth_;
                SAVE_IP();
                /* the native call's stop depth belongs to its own fiber, not to this one */
                const int saved_stop_depth = external_call_stop_depth_;
                external_call_stop_depth_ = -1;
                execute(target);
                external_call_stop_depth_ = saved_stop_depth;
                --fiber_depth_;

                fiber->state = FIBER_RUNNING;
                current_fiber_ = fiber;

                if (had_error_ || target->state == FIBER_ERROR)
                {
                    target->state = FIBER_DONE; /* a generator that raised is finished */
                    ERROR_EXIT();
                }

                LOAD_STATE();

                if (target->state == FIBER_DONE)
                {
                    DISPATCH(); /* done: fall through to the code after the loop */
                }
                R[a] = target->transfer_value;
            }
            else if (is_array(iterable))
            {
                ObjArray *arr = as_array(iterable);
                int32_t idx = R[b + 1].as.integer;
                if (idx >= arr_count(arr))
                {
                    DISPATCH(); /* done: fall through to the code after the loop */
                }
                R[a] = arr->data[idx];
                R[b + 1] = val_int(idx + 1);
            }
            else if (is_range(iterable))
            {
                int64_t pos = R[b + 1].as.integer;
                if (!iter_step_range(as_range(iterable), pos, R[a]))
                {
                    DISPATCH(); /* done: fall through to the code after the loop */
                }
                R[b + 1] = val_int(pos);
            }
            else if (is_string(iterable))
            {
                /* the step iter_step takes, with no call and nothing saved */
                int64_t pos = R[b + 1].as.integer;
                if (!iter_step_string(&gc_, iterable, pos, R[a]))
                {
                    DISPATCH(); /* done: fall through to the code after the loop */
                }
                R[b + 1] = val_int(pos);
            }
            else if (is_map(iterable))
            {
                /* for k in d: the keys, in table order */
                int64_t pos = R[b + 1].as.integer;
                const int step = iter_step_table(as_map(iterable), pos, R[a]);
                if (__builtin_expect(step < 0, 0))
                {
                    --ip;
                    RT_ERROR("RuntimeError: dictionary changed size during iteration");
                }
                if (step > 0)
                {
                    R[b + 1] = val_int(pos);
                    ip += offset;
                }
                DISPATCH();
            }
            else if (is_set(iterable))
            {
                int64_t pos = R[b + 1].as.integer;
                const int step = iter_step_table(as_set(iterable), pos, R[a]);
                if (__builtin_expect(step < 0, 0))
                {
                    --ip;
                    RT_ERROR("RuntimeError: set changed size during iteration");
                }
                if (step > 0)
                {
                    R[b + 1] = val_int(pos);
                    ip += offset;
                }
                DISPATCH();
            }
            else if (is_instance(iterable))
            {
                /* __iter__ / __next__ / __getitem__: R[b] becomes the iterator
                ** on the first step, R[b+1] counts for __getitem__. */
                Value src = iterable, idx = R[b + 1], item;
                --ip;
                SAVE_IP();
                const int step = iter_instance_next(&src, &idx, &item);
                LOAD_STATE();
                if (step < 0)
                    ERROR_EXIT();
                ++ip;
                R[b] = src;
                R[b + 1] = idx;
                if (step == 0)
                    DISPATCH();
                if (step == 2)
                {
                    ip -= 2; /* ask again, now of what __iter__ gave */
                    DISPATCH();
                }
                R[a] = item;
            }
            else
            {
                --ip;
                RT_ERROR("'for' requires an iterable (array, string, or generator)");
            }
            ip += offset; /* next element in R[a]: back to the body */
            DISPATCH();
        }

        /* --- Collections --- */
        CASE(OP_NEWARRAY)
        {
            uint32_t i = *ip;
            const int n = ZEN_B(i);
            ObjArray *arr = n ? new_array_inline(&gc_, n) : new_array(&gc_);
            R[ZEN_A(i)] = val_obj((Obj *)arr);
            NEXT();
        }

        CASE(OP_NEWMAP)
        {
            uint32_t i = *ip;
            ObjMap *map = new_map(&gc_);
            R[ZEN_A(i)] = val_obj((Obj *)map);
            NEXT();
        }

        CASE(OP_NEWSET)
        {
            uint32_t i = *ip;
            ObjSet *set = new_set(&gc_);
            R[ZEN_A(i)] = val_obj((Obj *)set);
            NEXT();
        }

        CASE(OP_NEWBUFFER)
        {
            uint32_t i = *ip;
            int a = ZEN_A(i);
            int b = ZEN_B(i);
            BufferType btype = (BufferType)ZEN_C(i);
            Value arg = R[b];
            if (is_int(arg))
            {
                int64_t count64 = arg.as.integer; /* not narrowed first: 2**32 must not wrap to 0 */
                if (count64 < 0)
                {
                    RT_ERROR("buffer size must be non-negative");
                }
                if (count64 > INT32_MAX / 8)
                {
                    RT_ERROR("MemoryError: buffer size too large");
                }
                int32_t count = (int32_t)count64;
                ObjBuffer *buf = new_buffer(&gc_, btype, count);
                R[a] = val_obj((Obj *)buf);
            }
            else if (is_array(arg))
            {
                ObjArray *src = as_array(arg);
                int32_t count = arr_count(src);
                ObjBuffer *buf = new_buffer(&gc_, btype, count);
                for (int32_t idx = 0; idx < count; idx++)
                {
                    double v = 0;
                    if (is_int(src->data[idx]))
                        v = (double)src->data[idx].as.integer;
                    else if (is_float(src->data[idx]))
                        v = src->data[idx].as.number;
                    buffer_set(buf, idx, v);
                }
                R[a] = val_obj((Obj *)buf);
            }
            else
            {
                RT_ERROR("buffer constructor expects int or array");
            }
            NEXT();
        }

        CASE(OP_APPEND)
        {
            uint32_t i = *ip;
            ObjArray *arr = as_array(R[ZEN_A(i)]);
            Value v = R[ZEN_B(i)];
            if (__builtin_expect(is_string(v), 0))
                v.as.obj->flags |= OBJ_FLAG_SHARED;
            array_push(&gc_, arr, v);
            NEXT();
        }

        CASE(OP_SETADD)
        {
            uint32_t i = *ip;
            ObjSet *set = as_set(R[ZEN_A(i)]);
            Value v = R[ZEN_B(i)];
            if (__builtin_expect(is_string(v), 0))
                v.as.obj->flags |= OBJ_FLAG_SHARED;
            SAVE_IP();
            set_add(&gc_, set, v);
            ZEN_KEY_CHECK();
            NEXT();
        }

        /* --- Field/Index access --- */
        CASE(OP_GETFIELD)
        {
            /* R[A] = R[B].field_by_name(constants[C]) — pointer compare fallback */
            uint32_t i = *ip;
            Value receiver = R[ZEN_B(i)];
            ObjString *name = as_string(K[ZEN_C(i)]);

            if (is_struct(receiver))
            {
                ObjStruct *s = as_struct(receiver);
                ObjStructDef *def = s->def;
                for (int32_t fi = 0; fi < def->num_fields; fi++)
                {
                    if (def->field_names[fi] == name) /* pointer compare (interned) */
                    {
                        R[ZEN_A(i)] = s->fields[fi];
                        goto getfield_done;
                    }
                }
                RT_ERROR("struct '%s' has no field '%s'", def->name->chars, name->chars);
            }
            if (is_native_struct(receiver))
            {
                ObjNativeStruct *ns = as_native_struct(receiver);
                NativeStructDef *def = ns->def;
                for (int16_t fi = 0; fi < def->num_fields; fi++)
                {
                    if (def->fields[fi].name == name)
                    {
                        uint8_t *base = (uint8_t *)ns->data + def->fields[fi].offset;
                        switch (def->fields[fi].type)
                        {
                        case FIELD_BYTE:    R[ZEN_A(i)] = val_int(*(uint8_t *)base); break;
                        case FIELD_INT:     R[ZEN_A(i)] = val_int(*(int32_t *)base); break;
                        case FIELD_UINT:    R[ZEN_A(i)] = val_int((int64_t)*(uint32_t *)base); break;
                        case FIELD_FLOAT:   R[ZEN_A(i)] = val_float((double)*(float *)base); break;
                        case FIELD_DOUBLE:  R[ZEN_A(i)] = val_float(*(double *)base); break;
                        case FIELD_BOOL:    R[ZEN_A(i)] = val_bool(*(bool *)base); break;
                        case FIELD_POINTER: R[ZEN_A(i)] = val_ptr(*(void **)base); break;
                        }
                        goto getfield_done;
                    }
                }
                RT_ERROR("native struct '%s' has no field '%s'", def->name->chars, name->chars);
            }
            if (is_instance(receiver))
            {
                ObjInstance *inst = as_instance(receiver);
                ObjClass *klass = inst->klass;
                for (int32_t fi = 0; fi < klass->num_fields; fi++)
                {
                    if (klass->field_names[fi] == name) /* pointer compare (interned) */
                    {
                        const Value v = instance_field(inst, fi);
                        if (__builtin_expect(is_missing_field(v), 0))
                            break;
                        R[ZEN_A(i)] = v;
                        goto getfield_done;
                    }
                }
                /* Not a field: a native property (ClassBuilder::property, own or
                ** inherited) calls its getter. Fields win over properties,
                ** properties over methods. */
                if (klass->num_props > 0 || klass->parent)
                {
                    const NativeProperty *prop = class_find_property(klass, name);
                    if (prop)
                    {
                        SAVE_IP();
                        if (!prop->getter)
                            RT_ERROR("'%s.%s' is write-only", klass->name->chars, name->chars);
                        Value pv;
                        if (!property_get(this, prop, receiver, &pv))
                            ERROR_EXIT();
                        LOAD_STATE();
                        R[ZEN_A(i)] = pv;
                        goto getfield_done;
                    }
                }
                /* A method read as a value becomes a bound
                ** method {receiver, method} (`f = obj.m; f(x)`). */
                {
                    Value method;
                    if (find_method_in_chain(klass, name, &method))
                    {
                        if (is_closure(method) || is_native(method))
                            R[ZEN_A(i)] = val_obj((Obj *)new_bound_method(&gc_, receiver, method));
                        else
                            R[ZEN_A(i)] = is_free_method(method) ? free_method_value(receiver, method) : method;
                        goto getfield_done;
                    }
                }
                RT_ERROR("AttributeError: '%s' object has no attribute '%s'", klass->name->chars, name->chars);
            }
            if (is_vec(receiver))
            {
                /* Vec2/Vec3 components: one-letter names x, y and (Vec3) z */
                if (name->length == 1)
                {
                    char c = name->chars[0];
                    if (c == 'x') { R[ZEN_A(i)] = val_float((double)receiver.vx); goto getfield_done; }
                    if (c == 'y') { R[ZEN_A(i)] = val_float((double)receiver.as.v.y); goto getfield_done; }
                    if (c == 'z' && receiver.type == VAL_VEC3) { R[ZEN_A(i)] = val_float((double)receiver.as.v.z); goto getfield_done; }
                }
                RT_ERROR("%s has no field '%s'", zen_type_name_of(receiver), name->chars);
            }
            if (is_map(receiver))
            {
                /* Module / dict field access: R[A] = map[name] */
                bool found;
                Value v;
                if (as_map(receiver)->slots && module_global(as_map(receiver), val_obj((Obj *)name), &v))
                {
                    R[ZEN_A(i)] = v;
                    goto getfield_done;
                }
                v = map_get(as_map(receiver), val_obj((Obj *)name), &found);
                if (!found)
                {
                    if (as_map(receiver)->is_module)
                    {
                        SAVE_IP();
                        if (!module_missing_attr(as_map(receiver), name, &R[ZEN_A(i)]))
                            ERROR_EXIT();
                        goto getfield_done;
                    }
                    {
                        Value bm;
                        if (builtin_method_value(receiver, name, &bm))
                        {
                            R[ZEN_A(i)] = bm;
                            goto getfield_done;
                        }
                    }
                    RT_ERROR("'dict' object has no attribute '%s'", name->chars);
                }
                R[ZEN_A(i)] = v;
                goto getfield_done;
            }
            if (name->length == 8 && memcmp(name->chars, "__name__", 8) == 0)
            {
                /* type(x).__name__ (a string), f.__name__, Cls.__name__ */
                if (is_string(receiver)) { R[ZEN_A(i)] = receiver; goto getfield_done; }
                ObjString *nm = is_closure(receiver) ? as_closure(receiver)->func->name
                              : is_native(receiver) ? as_native(receiver)->name
                              : is_class(receiver) ? as_class(receiver)->name : nullptr;
                if (nm) { R[ZEN_A(i)] = val_obj((Obj *)nm); goto getfield_done; }
            }
            if (is_class(receiver))
            {
                /* Cls.field is the value the class body gave it; Cls.method
                ** is the plain function. */
                ObjClass *klass = as_class(receiver);
                for (int32_t fi = 0; fi < klass->num_fields; fi++)
                {
                    if (klass->field_names[fi] == name)
                    {
                        const Value v = fi < klass->num_field_defaults ? klass->field_defaults[fi] : val_unset_default();
                        if (is_missing_field(v) || is_unset_default(v))
                            break;
                        R[ZEN_A(i)] = v;
                        goto getfield_done;
                    }
                }
                Value method;
                if (find_method_in_chain(klass, name, &method))
                {
                    SAVE_IP();
                    R[ZEN_A(i)] = is_closure(method) || is_native(method) ? unbound_method_value(klass, name)
                                  : is_free_method(method) ? free_method_value(receiver, method) : method;
                    goto getfield_done;
                }
                RT_ERROR("class '%s' has no attribute '%s'", klass->name->chars, name->chars);
            }
            {
                Value bm;
                if (builtin_method_value(receiver, name, &bm))
                {
                    R[ZEN_A(i)] = bm;
                    goto getfield_done;
                }
            }
            if (is_type_value(receiver) && is_native(receiver))
                RT_ERROR("AttributeError: type object '%s' has no attribute '%s'", as_native(receiver)->name->chars, name->chars);
            RT_ERROR("'%s' object has no attribute '%s'", zen_type_name_of(receiver), name->chars);
        getfield_done:
            NEXT();
        }
        CASE(OP_SETFIELD)
        {
            /* R[A].field_by_name(constants[B]) = R[C] — pointer compare fallback */
            uint32_t i = *ip;
            Value receiver = R[ZEN_A(i)];
            ObjString *name = as_string(K[ZEN_B(i)]);
            Value val = R[ZEN_C(i)];
            if (is_string(val) && is_obj(val)) val.as.obj->flags |= OBJ_FLAG_SHARED;

            if (is_class(receiver))
            {
                ObjClass *klass = as_class(receiver);
                /* `Cls.field = v` (and `cls.field += v`) is refused: the class variable is only the value each
                ** new instance starts with, so the existing ones would keep the old value. */
                for (int32_t fi = 0; fi < klass->num_fields; fi++)
                {
                    if (klass->field_names[fi] == name && fi < klass->num_field_defaults)
                        RT_ERROR(ZEN_CLASS_VAR_WRITE_MSG, (int)klass->name->length, klass->name->chars,
                                 (int)name->length, name->chars);
                }
                /* Setting a method on a class object */
                if (klass->sealed)
                    RT_ERROR("class '%s' is closed; methods and class attributes cannot be added or changed at runtime", klass->name->chars);
                map_set(&gc_, klass->methods, val_obj((Obj *)name), val);
                /* Fill operator_slots for dunder methods (__add__, __eq__, etc.) */
                {
                    int op_slot = operator_slot_for_name(name->chars, name->length);
                    if (op_slot >= 0)
                        klass->operator_slots[op_slot] = val;
                }

                /* Also register in vtable — intern selector to ensure slot exists */
                int sel = intern_selector(name->chars, name->length);
                if (sel >= 0)
                {
                    if (sel >= klass->vtable_size)
                    {
                        int old_size = klass->vtable_size;
                        int new_size = sel + 1;
                        gc_pause(&gc_);
                        klass->vtable = (Value *)zen_realloc(
                            &gc_, klass->vtable,
                            sizeof(Value) * old_size,
                            sizeof(Value) * new_size);
                        gc_resume(&gc_);
                        for (int si = old_size; si < new_size; si++)
                            klass->vtable[si] = val_nil_bare();
                        klass->vtable_size = new_size;
                    }
                    class_vtable_set(&gc_, klass, sel, val);
                }
                goto setfield_done;
            }

            if (is_struct(receiver))
            {
                ObjStruct *s = as_struct(receiver);
                ObjStructDef *def = s->def;
                for (int32_t fi = 0; fi < def->num_fields; fi++)
                {
                    if (def->field_names[fi] == name)
                    {
                        s->fields[fi] = val;
                        goto setfield_done;
                    }
                }
                RT_ERROR("struct '%s' has no field '%s'", def->name->chars, name->chars);
            }

            if (is_native_struct(receiver))
            {
                ObjNativeStruct *ns = as_native_struct(receiver);
                NativeStructDef *ndef = ns->def;
                for (int16_t fi = 0; fi < ndef->num_fields; fi++)
                {
                    if (ndef->fields[fi].name == name)
                    {
                        if (ndef->fields[fi].read_only)
                            RT_ERROR("field '%s' of native struct '%s' is read-only", name->chars, ndef->name->chars);
                        uint8_t *base = (uint8_t *)ns->data + ndef->fields[fi].offset;
                        const uint8_t ftype = ndef->fields[fi].type;
                        const bool int_field = ftype == FIELD_BYTE || ftype == FIELD_INT || ftype == FIELD_UINT;
                        const bool num_field = ftype == FIELD_FLOAT || ftype == FIELD_DOUBLE || ftype == FIELD_BOOL;
                        if ((int_field && val.type != VAL_INT && val.type != VAL_BOOL) ||
                            (num_field && !is_numeric_like(val)) ||
                            (ftype == FIELD_POINTER && val.type != VAL_PTR && val.type != VAL_NIL))
                            RT_ERROR("TypeError: field '%s' of native struct '%s' cannot take a %s", name->chars,
                                     ndef->name->chars, zen_type_name_of(val));
                        const int64_t ival = val.type == VAL_BOOL ? (int64_t)val.as.boolean : val.as.integer;
                        switch (ftype)
                        {
                        case FIELD_BYTE:    *(uint8_t *)base  = (uint8_t)ival; break;
                        case FIELD_INT:     *(int32_t *)base  = (int32_t)ival; break;
                        case FIELD_UINT:    *(uint32_t *)base = (uint32_t)ival; break;
                        case FIELD_FLOAT:   *(float *)base    = (float)to_number(val); break;
                        case FIELD_DOUBLE:  *(double *)base   = to_number(val); break;
                        case FIELD_BOOL:    *(bool *)base     = to_number(val) != 0.0; break;
                        case FIELD_POINTER: *(void **)base    = val.type == VAL_PTR ? val.as.pointer : nullptr; break;
                        }
                        goto setfield_done;
                    }
                }
                RT_ERROR("native struct '%s' has no field '%s'", ndef->name->chars, name->chars);
            }

            if (is_instance(receiver))
            {
                ObjInstance *inst = as_instance(receiver);
                ObjClass *klass = inst->klass;
                /* Look for existing field in this instance */
                for (int32_t fi = 0; fi < inst->num_fields; fi++)
                {
                    if (klass->field_names[fi] == name) /* pointer compare (interned) */
                    {
                        inst->fields[fi] = val;
                        goto setfield_done;
                    }
                }
                /* A field this instance has not grown to yet, a native
                ** property, or a brand new field. */
                SAVE_IP();
                if (instance_set_attr(receiver, name, val) < 0)
                    ERROR_EXIT();
                LOAD_STATE();
                goto setfield_done;
            }
            if (is_vec(receiver))
            {
                /* v.x = f rewrites the vector held in the receiver register
                ** (a value type: there is no shared object to mutate). */
                if (name->length == 1)
                {
                    char c = name->chars[0];
                    if (c == 'x' || c == 'y' || (c == 'z' && receiver.type == VAL_VEC3))
                    {
                        if (!is_numeric_like(val))
                            RT_ERROR("%s.%s must be a number, got %s", zen_type_name_of(receiver),
                                     name->chars, zen_type_name_of(val));
                        float f = (float)to_number(val);
                        Value &dst = R[ZEN_A(i)];
                        if (c == 'x') dst.vx = f;
                        else if (c == 'y') dst.as.v.y = f;
                        else dst.as.v.z = f;
                        goto setfield_done;
                    }
                }
                RT_ERROR("%s has no field '%s'", zen_type_name_of(receiver), name->chars);
            }
            if (is_map(receiver) && as_map(receiver)->slots)
            {
                /* mod.name = v: the module's own functions see it too. */
                ObjMap *mod = as_map(receiver);
                module_set_global(mod, val_obj((Obj *)name), val);
                map_set(&gc_, mod, val_obj((Obj *)name), val);
                goto setfield_done;
            }
            RT_ERROR("AttributeError: '%s' object has no attribute '%s'", zen_type_name_of(receiver), name->chars);
        setfield_done:
            NEXT();
        }
        CASE(OP_GETFIELD_IDX)
        {
            /* R[A] = R[B].fields[C] — O(1) direct index */
            uint32_t i = *ip;
            Value obj = R[ZEN_B(i)];
            const int field_idx = ZEN_C(i);
            if (is_instance(obj))
            {
                ObjInstance *inst = as_instance(obj);
                if (field_idx < 0 || field_idx >= inst->num_fields)
                {
                    RT_ERROR("GETFIELD_IDX out of bounds: receiver=R%d class=%s field_index=%d field_count=%d", ZEN_B(i), inst->klass->name->chars, field_idx, inst->num_fields);
                }
                Value fv = inst->fields[field_idx];
                ZEN_FIELD_PRESENT(inst, field_idx, fv);
                R[ZEN_A(i)] = fv;
            }
            else if (is_struct(obj))
            {
                ObjStruct *s = as_struct(obj);
                if (field_idx < 0 || field_idx >= s->def->num_fields)
                    RT_ERROR("struct field index out of bounds");
                R[ZEN_A(i)] = s->fields[field_idx];
            }
            else
            {
                RT_ERROR("GETFIELD_IDX expected instance/struct: dst=R%d receiver=R%d receiver_type=%s field_index=%d", ZEN_A(i), ZEN_B(i), value_debug_type(obj), field_idx);
            }
            NEXT();
        }
        CASE(OP_GETFIELD_IDXC)
        {
            /* word1: R[A] = R[B].fields[C] when R[B]'s class has the field
            ** named by word2 at index C; otherwise word2 — the ordinary
            ** GETFIELD by name — runs as it always did. */
            uint32_t i = *ip;
            Value obj = R[ZEN_B(i)];
            if (__builtin_expect(is_instance(obj), 1))
            {
                ObjInstance *inst = as_instance(obj);
                ObjClass *k = inst->klass;
                const int idx = ZEN_C(i);
                ObjString *name = as_string(K[ZEN_C(ip[1])]);
                /* a field never assigned takes the by-name word, which raises or finds the class's value (bug 134) */
                if (__builtin_expect(idx < inst->num_fields && idx < k->num_fields && k->field_names[idx] == name &&
                                         !is_missing_field(inst->fields[idx]), 1))
                {
                    R[ZEN_A(i)] = inst->fields[idx];
                    ip += 2;
                    DISPATCH();
                }
            }
            ++ip;
            DISPATCH();
        }
        CASE(OP_SETFIELD_IDXC)
        {
            /* word1: R[A].fields[B] = R[C] under the same check; word2 is
            ** the by-name SETFIELD (which also handles a new field). */
            uint32_t i = *ip;
            Value recv = R[ZEN_A(i)];
            if (__builtin_expect(is_instance(recv), 1))
            {
                ObjInstance *inst = as_instance(recv);
                ObjClass *k = inst->klass;
                const int idx = ZEN_B(i);
                ObjString *name = as_string(K[ZEN_B(ip[1])]);
                if (__builtin_expect(idx < inst->num_fields && idx < k->num_fields && k->field_names[idx] == name, 1))
                {
                    Value v = R[ZEN_C(i)];
                    if (__builtin_expect(is_string(v), 0))
                        v.as.obj->flags |= OBJ_FLAG_SHARED;
                    inst->fields[idx] = v;
                    ip += 2;
                    DISPATCH();
                }
            }
            ++ip;
            DISPATCH();
        }
        CASE(OP_SETFIELD_IDX)
        {
            /* R[A].fields[B] = R[C] — O(1) direct index; grows instance if needed */
            uint32_t i = *ip;
            Value recv = R[ZEN_A(i)];
            const int field_idx = ZEN_B(i);
            { Value v = R[ZEN_C(i)]; if (is_string(v) && is_obj(v)) v.as.obj->flags |= OBJ_FLAG_SHARED; }
            if (is_instance(recv))
            {
                ObjInstance *inst = as_instance(recv);
                if (__builtin_expect(field_idx < inst->num_fields, 1))
                {
                    inst->fields[field_idx] = R[ZEN_C(i)];
                }
                else
                {
                    int old_n = inst->num_fields;
                    int new_n = field_idx + 1;
                    /* All instances use arena — persistent ones are simply
                    ** not in the GC object list so never swept. */
                    gc_pause(&gc_);
                    if (inst->fields_inline)
                    {
                        Value *detached = (Value *)zen_alloc_owned(&gc_, &inst->obj, sizeof(Value) * new_n);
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
                    for (int fi = old_n; fi < new_n; fi++)
                        inst->fields[fi] = fi < inst->klass->num_field_defaults ? inst->klass->field_defaults[fi] : val_nil_bare();
                    inst->num_fields = new_n;
                    inst->fields[field_idx] = R[ZEN_C(i)];
                }
            }
            else if (is_struct(recv))
            {
                ObjStruct *s = as_struct(recv);
                if (field_idx < 0 || field_idx >= s->def->num_fields)
                    RT_ERROR("struct field index out of bounds");
                s->fields[field_idx] = R[ZEN_C(i)];
            }
            else
            {
                RT_ERROR("SETFIELD_IDX expected instance/struct");
            }
            NEXT();
        }
        CASE(OP_GETINDEX)
        {
            uint32_t i = *ip;
            Value container = R[ZEN_B(i)];
            Value key = R[ZEN_C(i)];
            if (is_array(container))
            {
                if (!is_int(key))
                {
                    if (key.type == VAL_BOOL)
                        key = val_int(key.as.boolean);
                    else
                    {
                        SAVE_IP();
                        const int sliced = get_by_slice(container, key, &R[ZEN_A(i)]);
                        if (sliced < 0)
                            ERROR_EXIT();
                        if (sliced > 0)
                            NEXT();
                        RT_ERROR("list indices must be integers or slices, not %s", zen_type_name_of(key));
                    }
                }
                int64_t idx = key.as.integer; /* stays 64-bit: a 32-bit cast would wrap 2^32 to index 0 */
                ObjArray *arr = as_array(container);
                if (idx < 0)
                    idx += arr_count(arr);
                if ((uint64_t)idx >= (uint64_t)arr_count(arr))
                {
                    RT_ERROR("list index out of range");
                }
                R[ZEN_A(i)] = arr->data[idx];
            }
            else if (is_map(container))
            {
                bool found;
                SAVE_IP();
                R[ZEN_A(i)] = map_get(as_map(container), key, &found);
                ZEN_KEY_CHECK();
                if (!found)
                {
                    if (__builtin_expect(strict(), 0))
                    {
                        SAVE_IP();
                        raise_key_error(key);
                        ERROR_EXIT();
                    }
                    R[ZEN_A(i)] = val_nil_bare();
                }
            }
            else if (is_buffer(container))
            {
                if (!is_int(key))
                {
                    if (key.type != VAL_BOOL)
                        RT_ERROR("buffer index must be integer");
                    key = val_int(key.as.boolean);
                }
                ObjBuffer *buf = as_buffer(container);
                int64_t idx = key.as.integer;
                if (idx < 0)
                    idx += buf->count;
                if ((uint64_t)idx >= (uint64_t)buf->count)
                {
                    RT_ERROR("buffer index out of bounds");
                }
                double v = buffer_get(buf, (int32_t)idx);
                /* Float types return float, integer types return int64 */
                if (buf->btype >= BUF_FLOAT32)
                    R[ZEN_A(i)] = val_float(v);
                else
                    R[ZEN_A(i)] = val_int((int64_t)v);
            }
            else if (is_string(container))
            {
                if (!is_int(key))
                {
                    if (key.type == VAL_BOOL)
                        key = val_int(key.as.boolean);
                    else
                    {
                        SAVE_IP();
                        const int sliced = get_by_slice(container, key, &R[ZEN_A(i)]);
                        if (sliced < 0)
                            ERROR_EXIT();
                        if (sliced > 0)
                            NEXT();
                        RT_ERROR("string indices must be integers, not '%s'", zen_type_name_of(key));
                    }
                }
                ObjString *s = as_string(container);
                int64_t idx = key.as.integer;
                if (idx < 0)
                    idx += s->length;
                if ((uint64_t)idx >= (uint64_t)s->length)
                {
                    RT_ERROR("string index out of range");
                }
                R[ZEN_A(i)] = val_obj((Obj *)char_string(&gc_, (uint8_t)s->chars[idx]));
            }
            else if (is_range(container))
            {
                if (!is_int(key))
                {
                    if (key.type == VAL_BOOL)
                        key = val_int(key.as.boolean);
                    else
                    {
                        SAVE_IP();
                        const int sliced = get_by_slice(container, key, &R[ZEN_A(i)]);
                        if (sliced < 0)
                            ERROR_EXIT();
                        if (sliced > 0)
                            NEXT();
                        RT_ERROR("TypeError: range indices must be integers or slices, not %s", zen_type_name_of(key));
                    }
                }
                ObjRange *r = as_range(container);
                const uint64_t n = range_count(r);
                const uint64_t k = key.as.integer < 0 ? n + (uint64_t)key.as.integer : (uint64_t)key.as.integer;
                int64_t item;
                if ((key.as.integer < 0 && (uint64_t)(0 - (uint64_t)key.as.integer) > n) || !range_item(r, k, &item))
                {
                    RT_ERROR("IndexError: range object index out of range");
                }
                R[ZEN_A(i)] = val_int(item);
            }
            else if (is_instance(container))
            {
                Value fn;
                if (!find_instance_method(container, "__getitem__", &fn))
                {
                    RT_ERROR("'%s' object is not subscriptable", zen_type_name_of(container));
                }
                SAVE_IP();
                Value arg = key;
                Value r = call_method(container, fn, &arg, 1);
                LOAD_STATE();
                if (had_error_)
                    ERROR_EXIT();
                R[ZEN_A(i)] = r;
            }
            else if (is_type_value(container) && is_type_argument(key))
                R[ZEN_A(i)] = container; /* list[int], Stack[str]: only annotations tell it from the type */
            else
            {
                RT_ERROR("'%s' object is not subscriptable", zen_type_name_of(container));
            }
            NEXT();
        }
        CASE(OP_ITER_ELEM)
        {
            uint32_t i = *ip;
            Value container = R[ZEN_B(i)];
            Value vidx = R[ZEN_C(i)];
            int32_t idx = (int32_t)vidx.as.integer;
            if (is_array(container))
            {
                R[ZEN_A(i)] = array_get(as_array(container), idx);
            }
            else if (is_buffer(container))
            {
                ObjBuffer *buf = as_buffer(container);
                if ((uint32_t)idx >= (uint32_t)buf->count)
                {
                    RT_ERROR("buffer index out of bounds");
                }
                double v = buffer_get(buf, idx);
                if (buf->btype >= BUF_FLOAT32)
                    R[ZEN_A(i)] = val_float(v);
                else
                    R[ZEN_A(i)] = val_int((int64_t)v);
            }
            else if (is_string(container))
            {
                ObjString *s = as_string(container);
                if ((uint32_t)idx >= (uint32_t)s->length)
                {
                    RT_ERROR("string index out of range");
                }
                R[ZEN_A(i)] = val_obj((Obj *)char_string(&gc_, (uint8_t)s->chars[idx]));
            }
            else if (is_map(container))
            {
                ObjMap *map = as_map(container);
                int32_t ord = 0;
                bool found = false;
                for (int32_t n = 0; n < map->capacity; n++)
                {
                    if (map->nodes[n].hash != 0xFFFFFFFFu)
                    {
                        if (ord == idx)
                        {
                            R[ZEN_A(i)] = map->nodes[n].key;
                            found = true;
                            break;
                        }
                        ord++;
                    }
                }
                if (!found)
                {
                    RT_ERROR("map iteration index out of bounds");
                }
            }
            else if (is_set(container))
            {
                ObjSet *set = as_set(container);
                int32_t ord = 0;
                bool found = false;
                for (int32_t n = 0; n < set->capacity; n++)
                {
                    if (set->nodes[n].hash != 0xFFFFFFFFu)
                    {
                        if (ord == idx)
                        {
                            R[ZEN_A(i)] = set->nodes[n].key;
                            found = true;
                            break;
                        }
                        ord++;
                    }
                }
                if (!found)
                {
                    RT_ERROR("set iteration index out of bounds");
                }
            }
            else
            {
                RT_ERROR("cannot iterate value");
            }
            NEXT();
        }
        CASE(OP_SETINDEX)
        {
            uint32_t i = *ip;
            Value container = R[ZEN_A(i)];
            Value key = R[ZEN_B(i)];
            Value val = R[ZEN_C(i)];
            if (is_string(val) && is_obj(val)) val.as.obj->flags |= OBJ_FLAG_SHARED;
            if (is_array(container))
            {
                if (!is_int(key))
                {
                    if (key.type != VAL_BOOL)
                        RT_ERROR("list indices must be integers or slices, not %s", zen_type_name_of(key));
                    key = val_int(key.as.boolean);
                }
                int64_t idx = key.as.integer;
                ObjArray *arr = as_array(container);
                if (idx < 0)
                    idx += arr_count(arr);
                if ((uint64_t)idx < (uint64_t)arr_count(arr))
                {
                    arr->data[idx] = val;
                }
                else
                {
                    RT_ERROR("list index out of range");
                }
            }
            else if (is_map(container))
            {
                if (is_string(key) && is_obj(key)) key.as.obj->flags |= OBJ_FLAG_SHARED;
                SAVE_IP();
                map_set(&gc_, as_map(container), key, val);
                ZEN_KEY_CHECK();
            }
            else if (is_buffer(container))
            {
                if (!is_int(key))
                {
                    if (key.type != VAL_BOOL)
                        RT_ERROR("buffer index must be integer");
                    key = val_int(key.as.boolean);
                }
                ObjBuffer *buf = as_buffer(container);
                int64_t idx = key.as.integer;
                if (idx < 0)
                    idx += buf->count;
                if ((uint64_t)idx >= (uint64_t)buf->count)
                {
                    RT_ERROR("buffer index out of bounds");
                }
                double v = 0;
                if (is_int(val))
                    v = (double)val.as.integer;
                else if (is_float(val))
                    v = val.as.number;
                else
                {
                    RT_ERROR("buffer only accepts numbers");
                }
                buffer_set(buf, (int32_t)idx, v);
            }
            else if (is_instance(container))
            {
                /* Bug 184: `inst[k] = v` calls __setitem__ (it was never called). Without one, the write-back the
                ** compiler puts after `inst[k].field = v` (right after that SETFIELD of the same register) stores the
                ** very reference back: nothing to do for an object. */
                Value fn;
                if (find_instance_method(container, "__setitem__", &fn))
                {
                    SAVE_IP();
                    Value fargs[2] = {key, val};
                    call_method(container, fn, fargs, 2);
                    LOAD_STATE();
                    if (had_error_)
                        ERROR_EXIT();
                }
                else
                {
                    const uint32_t prev = ip[-1];
                    const bool writeback = (ZEN_OP(prev) == OP_SETFIELD || ZEN_OP(prev) == OP_SETFIELD_IDX) &&
                                           ZEN_A(prev) == ZEN_C(i);
                    if (!writeback || !is_obj(val))
                        RT_ERROR("TypeError: '%s' object does not support item assignment", zen_type_name_of(container));
                }
            }
            else
            {
                RT_ERROR("TypeError: '%s' object does not support item assignment", zen_type_name_of(container));
            }
            NEXT();
        }

        CASE(OP_CALLMOD)
        {
            /* `math.sqrt(x)`: the receiver is already in R[A], the OP_INVOKE it would run sits right after
            ** this word. A module's native function with plain arguments is called from here, with none of
            ** OP_INVOKE's prologue; anything else falls into that OP_INVOKE unchanged. */
            const uint32_t i = *ip;
            const Value mod = R[ZEN_C(i)];
            if (__builtin_expect(is_map(mod), 1) && as_map(mod)->is_module && !as_map(mod)->slots)
            {
                const int cm_args = ZEN_B(i);
                if (__builtin_expect(!(cm_args & 0xC0), 1))
                {
                    const uint32_t word2 = ip[2];
                    ObjString *cm_key = as_string(K[word2 & 0xFFFF]);
                    const ObjMap *cm_map = as_map(mod);
                    ModCallSlot &cm_slot = modcall_cache_[((uintptr_t)cm_key >> 4) & 63];
                    if (__builtin_expect(cm_slot.map != cm_map || (uint32_t)cm_slot.node >= (uint32_t)cm_map->capacity ||
                                         cm_map->nodes[cm_slot.node].key.as.obj != (Obj *)cm_key, 0))
                    {
                        cm_slot.map = cm_map;
                        cm_slot.node = map_find_string(cm_map, cm_key);
                    }
                    const MapNode *cm_node = cm_slot.node >= 0 ? &cm_map->nodes[cm_slot.node] : nullptr;
                    if (__builtin_expect(cm_node && cm_node->hash != 0xFFFFFFFFu && is_native(cm_node->value) &&
                                         as_native(cm_node->value)->generic_arity == 0, 1))
                    {
                        const Value cm_callee = cm_node->value;
                        Value *cm_base = &R[ZEN_A(i)];
                        for (int ai = 1; ai <= cm_args; ai++)
                            if (__builtin_expect(is_string(cm_base[ai]), 0))
                                cm_base[ai].as.obj->flags |= OBJ_FLAG_SHARED;
                        ip += 2;
                        SAVE_IP();
                        const int nret = call_native(this, as_native(cm_callee), cm_base + 1, cm_args);
                        if (__builtin_expect(nret < 0 || had_error_, 0))
                        {
                            if (!had_error_)
                                RT_ERROR("native function '%s' returned error", cm_key->chars);
                            ERROR_EXIT();
                        }
                        copy_native_results(&gc_, cm_base, cm_base + 1, nret, 1);
                        NEXT();
                    }
                }
            }
            NEXT();
        }

        CASE(OP_DELFIELD)
        {
            const uint32_t i = *ip;
            SAVE_IP();
            if (!delete_field(R[ZEN_A(i)], as_string(K[ZEN_BX(i)])))
                ERROR_EXIT();
            NEXT();
        }

        CASE(OP_DELINDEX)
        {
            uint32_t i = *ip;
            Value container = R[ZEN_A(i)];
            Value key = R[ZEN_B(i)];
            if (is_array(container))
            {
                if (!is_int(key))
                {
                    if (key.type != VAL_BOOL)
                        RT_ERROR("list indices must be integers or slices, not %s", zen_type_name_of(key));
                    key = val_int(key.as.boolean);
                }
                ObjArray *arr = as_array(container);
                int64_t idx = key.as.integer;
                if (idx < 0)
                    idx += arr_count(arr);
                if ((uint64_t)idx >= (uint64_t)arr_count(arr))
                {
                    RT_ERROR("del: index out of bounds");
                }
                array_remove(arr, (int32_t)idx);
            }
            else if (is_map(container))
            {
                SAVE_IP();
                const bool deleted = map_delete(as_map(container), key);
                ZEN_KEY_CHECK();
                if (__builtin_expect(!deleted, 0))
                {
                    SAVE_IP();
                    raise_key_error(key);
                    ERROR_EXIT();
                }
            }
            else
            {
                Value fn;
                if (!find_instance_method(container, "__delitem__", &fn))
                    RT_ERROR("TypeError: '%s' object doesn't support item deletion", zen_type_name_of(container));
                SAVE_IP();
                call_method(container, fn, &key, 1);
                LOAD_STATE();
                if (had_error_)
                    ERROR_EXIT();
            }
            NEXT();
        }

        CASE(OP_GETSLICE)
        {
            /* R[A] = R[B][R[C] : R[C+1] : R[C+2]]
            ** nil in start/stop/step means omitted (Python None). */
            uint32_t i = *ip;
            int dst = ZEN_A(i);
            Value container = R[ZEN_B(i)];
            int base = ZEN_C(i);
            Value vstart = R[base];
            Value vstop = R[base + 1];
            Value vstep = R[base + 2];

            if (__builtin_expect(!((is_int(vstart) || is_nil(vstart)) && (is_int(vstop) || is_nil(vstop)) && (is_int(vstep) || is_nil(vstep))), 0))
            {
                /* an instance takes any bounds in its __getitem__; for the rest this is the error */
                Value result;
                SAVE_IP();
                if (!get_slice(container, &R[base], &result))
                    ERROR_EXIT();
                LOAD_STATE();
                R[dst] = result;
                NEXT();
            }
            if (is_int(vstep) && vstep.as.integer == 0)
            {
                RT_ERROR("slice step cannot be zero");
            }
            /* bounds/step are clamped, not wrapped: s[:2**32] is the whole string, not empty */
            int32_t step = is_int(vstep) ? clamp_slice_i32(vstep.as.integer) : 1;

            if (is_array(container))
            {
                ObjArray *src = as_array(container);
                int32_t len = arr_count(src);
                int32_t start = is_int(vstart) ? clamp_slice_i32(vstart.as.integer) : (step > 0 ? 0 : len - 1);
                int32_t stop = is_int(vstop) ? clamp_slice_i32(vstop.as.integer) : (step > 0 ? len : -len - 1);
                /* Normalize negative indices */
                if (start < 0)
                    start += len;
                if (stop < 0)
                    stop += len;
                /* Clamp */
                if (step > 0)
                {
                    if (start < 0)
                        start = 0;
                    if (stop > len)
                        stop = len;
                }
                else
                {
                    if (start >= len)
                        start = len - 1;
                    if (stop < -1)
                        stop = -1;
                }
                ObjArray *result = new_array(&gc_);
                R[dst] = val_obj((Obj *)result); /* root before push triggers GC */
                if (step > 0)
                {
                    for (int32_t k = start; k < stop; k += step)
                        array_push(&gc_, as_array(R[dst]), src->data[k]);
                }
                else
                {
                    for (int32_t k = start; k > stop; k += step)
                        array_push(&gc_, as_array(R[dst]), src->data[k]);
                }
            }
            else if (is_string(container))
            {
                ObjString *src = as_string(container);
                int32_t len = src->length;
                int32_t start = is_int(vstart) ? clamp_slice_i32(vstart.as.integer) : (step > 0 ? 0 : len - 1);
                int32_t stop = is_int(vstop) ? clamp_slice_i32(vstop.as.integer) : (step > 0 ? len : -len - 1);
                if (start < 0)
                    start += len;
                if (stop < 0)
                    stop += len;
                if (step > 0)
                {
                    if (start < 0)
                        start = 0;
                    if (stop > len)
                        stop = len;
                }
                else
                {
                    if (start >= len)
                        start = len - 1;
                    if (stop < -1)
                        stop = -1;
                }
                /* Build result string */
                int32_t count = 0;
                if (step > 0)
                {
                    for (int32_t k = start; k < stop; k += step)
                        count++;
                }
                else
                {
                    for (int32_t k = start; k > stop; k += step)
                        count++;
                }
                char *buf = (char *)zen_alloc_now(&gc_, (size_t)(count + 1));
                int32_t wi = 0;
                if (step > 0)
                {
                    for (int32_t k = start; k < stop; k += step)
                        buf[wi++] = src->chars[k];
                }
                else
                {
                    for (int32_t k = start; k > stop; k += step)
                        buf[wi++] = src->chars[k];
                }
                buf[wi] = '\0';
                ObjString *res = create_string(&gc_, buf, count);
                zen_free(&gc_, buf, (size_t)(count + 1));
                R[dst] = val_obj((Obj *)res);
            }
            else
            {
                Value result;
                SAVE_IP();
                if (!get_slice(container, &R[base], &result))
                    ERROR_EXIT();
                LOAD_STATE();
                R[dst] = result;
            }
            NEXT();
        }

        /* --- OP_INVOKE: method dispatch by receiver type --- */
        /* 2-word instruction: word1=[OP_INVOKE|A|B|C], word2=name_ki */
        /* A=base (receiver at R[A], args at R[A+1]..R[A+B]), result → R[A] */
        CASE(OP_INVOKE_R)
        {
            /* Receiver lives in a local: copy it into the call base here
            ** (what a separate MOVE did) and continue as OP_INVOKE. */
            uint32_t i = *ip;
            R[ZEN_A(i)] = R[ZEN_C(i)];
            invoke_nresults = 1;
            goto op_invoke_entry;
        }
        CASE(OP_INVOKE)
        {
            invoke_nresults = ZEN_C(*ip);
            if (invoke_nresults == 0) invoke_nresults = 1;
        }
        op_invoke_entry: /* OP_INVOKE_VT/_R re-enter here on their slow path */
        {
#include "invoke_prologue.inl"

            if (is_instance(receiver))
            {
                /* Vtable dispatch using compile-time selector slot */
                ObjInstance *inst = as_instance(receiver);
                ObjClass *klass = inst->klass;

                /* A completed class owns a flattened vtable, so the common
                   case is one indexed load. Keep the parent walk solely for
                   dynamic changes made to a parent after a child was made. */
                Value mval = sel_slot < klass->vtable_size
                                 ? klass->vtable[sel_slot]
                                 : val_nil_bare();
                ObjClass *search = klass->parent;
                while (is_nil(mval) && search != nullptr)
                {
                    if (sel_slot < search->vtable_size)
                        mval = search->vtable[sel_slot];
                    search = search->parent;
                }

                if (is_nil(mval))
                {
                    /* No method of that name. `obj.cb(x)` where `cb` is a
                    ** FIELD holding a callable calls the field's value, as
                    ** in Python: no implicit self (a bound method brings
                    ** its own receiver). Same pointer compare on the
                    ** interned name GETFIELD uses. The call is handed to
                    ** op_call_shared with the callee in the receiver slot
                    ** and the arguments already after it. */
                    Value fval;
                    int fk = instance_field_callee(this, inst, method, &fval);
                    if (fk == 0)
                    {
                        /* a property whose value is called: `obj.handler(x)` */
                        SAVE_IP();
                        fk = instance_attr(receiver, method, &fval);
                        if (fk < 0)
                            ERROR_EXIT();
                        LOAD_STATE();
                        if (fk > 0 && !is_callable(fval))
                            fk = -1;
                    }
                    if (fk < 0)
                        RT_ERROR("'%s.%s' is not callable (it holds %s)", klass->name->chars, mname,
                                 zen_type_name_of(fval));
                    if (fk > 0)
                    {
                        R[base] = fval;
                        call_a = base;
                        /* the keyword map still sits in args[arg_count]; only
                        ** a native callee accepts it, op_call_shared checks */
                        call_nargs = encode_call(args, arg_count, kwmap);
                        call_nresults = nresults;
                        goto op_call_shared;
                    }
                    RT_ERROR("'%s' has no method '%s'", klass->name->chars, mname);
                }

                if (is_closure(mval))
                {
                    ObjClosure *cl = as_closure(mval);
                    ObjFunc *fn = cl->func;
                    if (__builtin_expect(kwmap != nullptr, 0))
                    {
                        SAVE_IP();
                        if (!bind_keyword_args(fn, args, &arg_count, kwmap, fiber->stack_end))
                            ERROR_EXIT();
                        kwmap = nullptr;
                    }
                    /* Common case first: exact arity, no defaults or *args, not
                    ** generic, not a generator — see OP_CALL. */
                    if (__builtin_expect((fn->generic_arity | fn->default_count | (int32_t)fn->is_generator) == 0 &&
                                             fn->arity == arg_count, 1))
                    {
                        if (fiber->frame_count >= kMaxFrames)
                            RT_ERROR("stack overflow");
                        CHECK_STACK_SPACE(fiber, &R[base], fn->num_regs);
                        ++ip;
                        SAVE_IP();
                        CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
                        new_frame->closure = cl;
                        new_frame->constants = cl->func->constants;
                        new_frame->upvalues = cl->upvalues;
                        new_frame->func = fn;
                        new_frame->ip = fn->code;
                        new_frame->base = &R[base];
                        new_frame->ret_reg = base;
                        new_frame->ret_count = nresults;
                        fiber->stack_top = new_frame->base + fn->num_regs;
                        clear_new_regs(new_frame->base, 1 + arg_count, fn->num_regs);
                        ENTER_FRAME(new_frame, fn, cl, &R[base]);
                        DISPATCH();
                    }
                    /* Same reasoning as OP_CALL: a generic method invoked
                    ** through plain OP_INVOKE (no <...>) must not silently
                    ** bind a value argument into a type-parameter register. */
                    if (fn->generic_arity > 0)
                    {
                        RT_ERROR("'%s.%s' is generic and must be called with <...> type arguments",
                                  klass->name->chars, mname);
                    }
                    /* A generator method gives its suspended fiber, as OP_CALL
                    ** does for a function; the fast path above never takes it. */
                    if (fn->is_generator)
                    {
                        SAVE_IP();
                        ObjFiber *gen = make_generator(cl, &R[base], args, arg_count);
                        if (!gen)
                            ERROR_EXIT();
                        R[base] = val_obj((Obj *)gen);
                        UNPACK_SINGLE_RESULT(base, nresults);
                        NEXT();
                    }
                    if (fn->arity < 0)
                    {
                        /* Vararg method */
                        int min_args = (-fn->arity) - 1;
                        if (arg_count < min_args - fn->default_count)
                            RT_ERROR("%s.%s() expects at least %d args but got %d", klass->name->chars, mname, min_args - fn->default_count, arg_count);
                    }
                    else if (fn->default_count > 0)
                    {
                        int required = fn->arity - fn->default_count;
                        if (arg_count < required)
                            RT_ERROR("%s.%s() expects at least %d args but got %d", klass->name->chars, mname, required, arg_count);
                        if (arg_count > fn->arity)
                            RT_ERROR("%s.%s() expects at most %d args but got %d", klass->name->chars, mname, fn->arity, arg_count);
                    }
                    else if (arg_count != fn->arity)
                    {
                        RT_ERROR("%s.%s() expects %d args but got %d", klass->name->chars, mname, fn->arity, arg_count);
                    }
                    if (fiber->frame_count >= kMaxFrames)
                    {
                        RT_ERROR("stack overflow");
                    }
                    CHECK_STACK_SPACE(fiber, &R[base], fn->num_regs);
                    ++ip;
                    SAVE_IP();
                    CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
                    new_frame->closure = cl;
                    new_frame->constants = cl->func->constants;
                    new_frame->upvalues = cl->upvalues;
                    new_frame->func = fn;
                    new_frame->ip = fn->code;
                    new_frame->base = &R[base]; /* base[0]=self, base[1..]=args */
                    new_frame->ret_reg = base;
                    new_frame->ret_count = nresults;
                    fiber->stack_top = new_frame->base + fn->num_regs;

                    /* Vararg method: pack the extras into the *args array,
                    ** same as OP_CALL does for a free function. */
                    if (fn->arity < 0)
                    {
                        int min_args = (-fn->arity) - 1;
                        FILL_VARARG_DEFAULTS(fn, new_frame->base + 1, arg_count, min_args);
                        int extra = arg_count - min_args;
                        gc_pause(&gc_);
                        ObjArray *arr = new_array(&gc_);
                        if (extra > 0)
                            array_push_n(&gc_, arr, new_frame->base + 1 + min_args, extra);
                        new_frame->base[1 + min_args] = val_obj((Obj *)arr);
                        gc_resume(&gc_);
                    }
                    /* Fill in default values for missing args */
                    else if (fn->default_count > 0 && arg_count < fn->arity)
                    {
                        int required = fn->arity - fn->default_count;
                        for (int di = arg_count; di < fn->arity; di++)
                            new_frame->base[1 + di] = fn->defaults[di - required];
                    }

                    /* Clear unused regs: self(1) + params (the *args slot included) */
                    {
                        int used = 1 + (fn->arity >= 0 ? fn->arity : (-fn->arity));
                        clear_new_regs(new_frame->base, used, fn->num_regs);
                    }

                    ENTER_FRAME(new_frame, fn, cl, &R[base]);
                    DISPATCH();
                }
                else if (is_native(mval))
                {
                    ObjNative *nat = as_native(mval);
                    /* ClassBuilder convention: args[-1]=self, args[0..n-1]=arguments */
                    SAVE_IP();
                    int nret = __builtin_expect(kwmap != nullptr, 0) ? call_native_kw(this, nat, &R[base + 1], arg_count, kwmap, fiber->stack_end)
                                     : call_native(this, nat, &R[base + 1], arg_count);
                    /* a native that raised and still returned a count failed all the same (bug 173) */
                    if (__builtin_expect(had_error_, 0))
                        ERROR_EXIT();
                    if (nret >= 0)
                    {
                        COPY_NATIVE_RESULTS(&R[base], &R[base + 1], nret, nresults);
                    }
                    else
                        RT_ERROR("native method '%s' returned error", mname);
                }
                else
                {
                    int count;
                    SAVE_IP();
                    if (prepare_call(mval, &receiver, &R[base], arg_count, kwmap, fiber->stack_end, &count))
                    {
                        /* a method a decorator made */
                        call_a = base;
                        call_nargs = count;
                        call_nresults = nresults;
                        goto op_call_shared;
                    }
                    if (had_error_)
                        ERROR_EXIT();
                    RT_ERROR("'%s.%s' is not callable", klass->name->chars, mname);
                }
                NEXT(); /* a script instance, or an instance native */
            }
            else
            {
#include "invoke_chain.inl"
            }
            /* `a, b = x.m()` on a builtin receiver (OP_INVOKE_N): the one value the
            ** method gave is unpacked here, once, for every kind of receiver. */
            if (__builtin_expect(nresults > 1, 0))
            {
                SAVE_IP();
                if (!zen_unpack_values(this, R[base], &R[base], nresults, -1))
                    ERROR_EXIT();
            }
            NEXT();
        }

        /* --- OP_INVOKE_N: OP_INVOKE with C = nresults >= 2, same body --- */
        CASE(OP_INVOKE_N)
        {
            invoke_nresults = ZEN_C(*ip);
            goto op_invoke_entry;
        }

        CASE(OP_INVOKE_GENERIC)
        {
            /* 3-word: word1=[OP|base|nargs|nresults] (nargs=ngeneric+nvalue);
            ** word2=(sel_slot<<16|name_ki) like OP_INVOKE; word3=ngeneric. */
            uint32_t i = *ip;
            uint8_t base = ZEN_A(i);
            uint8_t nargs = ZEN_B(i);
            uint8_t nresults = ZEN_C(i);
            if (nresults == 0) nresults = 1;
            uint32_t word2 = ip[1];
            uint16_t sel_slot = (uint16_t)(word2 >> 16);
            uint16_t name_ki = (uint16_t)(word2 & 0xFFFF);
            int ngeneric = (int)ip[2];
            /* `ip` still points at word1 here — deliberately NOT advanced
            ** yet, unlike OP_INVOKE's `*(++ip)` which leaves ip on its last
            ** word. Each branch below must advance ip by exactly 3 words
            ** total before resuming: the native branch falls through to
            ** NEXT() (which itself does one ++ip), so it advances by 2
            ** first; the closure branch never reaches NEXT() (it jumps via
            ** DISPATCH()), so it must advance by all 3 itself before
            ** SAVE_IP(). Getting either wrong leaves the caller's saved
            ** resume ip mid-instruction: on return the VM decodes a raw
            ** operand word (e.g. ngeneric) as a bogus opcode, corrupting
            ** the caller's registers before execution resynchronizes —
            ** found live via exactly this bug in the closure branch. */
            Value receiver = R[base];
            ObjString *method = as_string(K[name_ki]);
            const char *mname = method->chars;

            if (!is_instance(receiver))
            {
                RT_ERROR("generic methods are not supported on this type (got %s)", val_type_str(receiver));
            }
            ObjInstance *inst = as_instance(receiver);
            ObjClass *klass = inst->klass;

            Value mval = val_nil_bare();
            ObjClass *search = klass;
            while (search != nullptr)
            {
                if (sel_slot < search->vtable_size)
                    mval = search->vtable[sel_slot];
                if (!is_nil(mval))
                    break;
                search = search->parent;
            }
            if (is_nil(mval))
            {
                RT_ERROR("'%s' has no method '%s'", klass->name->chars, mname);
            }
            int nvalue = nargs - ngeneric;
            for (int ai = 0; ai < nargs; ai++)
            {
                Value av = R[base + 1 + ai];
                if (__builtin_expect(is_string(av), 0))
                    av.as.obj->flags |= OBJ_FLAG_SHARED;
            }

            if (is_native(mval))
            {
                /* Native generic method, e.g. entity.get_component<Transform>().
                ** Registered via ClassBuilder::generic_method() — see
                ** object.h's ObjNative::generic_fn. Type args and value args
                ** are handed to C++ as two separate arrays; unlike script
                ** generics there is no shared-register trick to perform,
                ** just two pointers into the same contiguous register block. */
                ObjNative *nat = as_native(mval);
                if (nat->generic_arity == 0)
                {
                    RT_ERROR("'%s.%s' is not generic — called with <...> but takes no type arguments",
                              klass->name->chars, mname);
                }
                if (ngeneric != nat->generic_arity)
                {
                    RT_ERROR("'%s.%s' expects %d type argument%s but got %d",
                              klass->name->chars, mname, nat->generic_arity,
                              nat->generic_arity == 1 ? "" : "s", ngeneric);
                }
                for (int gi = 0; gi < ngeneric; gi++)
                {
                    if (!is_class(R[base + 1 + gi]))
                        RT_ERROR("'%s.%s': type argument %d is not a type", klass->name->chars, mname, gi + 1);
                }
                if (nat->arity >= 0 && nvalue != nat->arity)
                {
                    RT_ERROR("%s.%s() expects %d args but got %d", klass->name->chars, mname, nat->arity, nvalue);
                }

                Value *type_args = &R[base + 1];
                Value *value_args = &R[base + 1 + ngeneric];
                ObjFiber *cur = fiber;
                Value *saved_top = cur->stack_top;
                const bool paused = !(nat->flags & ZEN_NATIVE_GC_SAFE);
                SAVE_IP();
                if (paused)
                    gc_pause(&gc_);
                int nret = nat->generic_fn(this, receiver, type_args, ngeneric, value_args, nvalue);
                if (paused)
                    gc_resume(&gc_);
                cur->stack_top = saved_top;
                if (had_error_)
                    ERROR_EXIT();
                if (nret < 0)
                {
                    RT_ERROR("generic native method '%s' returned error", mname);
                }
                COPY_NATIVE_RESULTS(&R[base], value_args, nret, nresults);
                /* Advance past word2+word3 ourselves — NEXT() only adds 1
                ** more, for a total of 3, matching this instruction's real
                ** width (ip is still on word1 at this point). */
                ip += 2;
                NEXT();
            }

            if (!is_closure(mval))
            {
                RT_ERROR("cannot invoke generic method '%s' on this type", mname);
            }

            {
                /* Closure branch never reaches NEXT() (it exits via
                ** LOAD_STATE()/DISPATCH() into the callee), so it must
                ** account for all 3 words itself before saving ip for the
                ** eventual return, just before it enters the callee — this
                ** is the exact spot the original bug lived: advancing only
                ** 2 corrupts the caller's registers on return (see the
                ** comment above this CASE). */
                ObjClosure *cl = as_closure(mval);
                ObjFunc *fn = cl->func;
                if (fn->generic_arity == 0)
                {
                    RT_ERROR("'%s.%s' is not generic — called with <...> but takes no type arguments",
                              klass->name->chars, mname);
                }
                if (fn->is_generator)
                {
                    RT_ERROR("generic generators are not supported yet");
                }
                if (ngeneric != fn->generic_arity)
                {
                    RT_ERROR("'%s.%s' expects %d type argument%s but got %d",
                              klass->name->chars, mname, fn->generic_arity,
                              fn->generic_arity == 1 ? "" : "s", ngeneric);
                }
                for (int gi = 0; gi < ngeneric; gi++)
                {
                    if (!is_class(R[base + 1 + gi]))
                    {
                        RT_ERROR("'%s.%s': type argument %d is not a type", klass->name->chars, mname, gi + 1);
                    }
                }

                int min_args = 0;
                if (fn->arity < 0)
                {
                    min_args = (-fn->arity) - 1;
                    if (nvalue < min_args - fn->default_count)
                        RT_ERROR("%s.%s() expects at least %d args but got %d", klass->name->chars, mname, min_args - fn->default_count, nvalue);
                }
                else if (fn->default_count > 0)
                {
                    int required = fn->arity - fn->default_count;
                    if (nvalue < required)
                        RT_ERROR("%s.%s() expects at least %d args but got %d", klass->name->chars, mname, required, nvalue);
                    if (nvalue > fn->arity)
                        RT_ERROR("%s.%s() expects at most %d args but got %d", klass->name->chars, mname, fn->arity, nvalue);
                }
                else if (nvalue != fn->arity)
                {
                    RT_ERROR("%s.%s() expects %d args but got %d", klass->name->chars, mname, fn->arity, nvalue);
                }
                if (fiber->frame_count >= kMaxFrames)
                {
                    RT_ERROR("stack overflow");
                }
                CHECK_STACK_SPACE(fiber, &R[base], fn->num_regs);
                CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
                new_frame->closure = cl;
                new_frame->constants = cl->func->constants;
                new_frame->upvalues = cl->upvalues;
                new_frame->func = fn;
                new_frame->ip = fn->code;
                /* base[0]=self, base[1..ngeneric]=types, base[1+ngeneric..]=values */
                new_frame->base = &R[base];
                new_frame->ret_reg = base;
                new_frame->ret_count = nresults;
                fiber->stack_top = new_frame->base + fn->num_regs;

                if (fn->arity < 0)
                {
                    /* Vararg method: pack the trailing values into *args,
                    ** same as OP_CALL_GENERIC's vararg branch — this was
                    ** previously missing here, silently leaving *args
                    ** holding whatever raw value sat in that register. */
                    FILL_VARARG_DEFAULTS(fn, new_frame->base + 1 + ngeneric, nvalue, min_args);
                    int extra = nvalue - min_args;
                    gc_pause(&gc_);
                    ObjArray *arr = new_array(&gc_);
                    if (extra > 0)
                        array_push_n(&gc_, arr, new_frame->base + 1 + ngeneric + min_args, extra);
                    new_frame->base[1 + ngeneric + min_args] = val_obj((Obj *)arr);
                    gc_resume(&gc_);
                    fiber->stack_top = new_frame->base + fn->num_regs;
                }
                else if (fn->default_count > 0 && nvalue < fn->arity)
                {
                    int required = fn->arity - fn->default_count;
                    for (int di = nvalue; di < fn->arity; di++)
                        new_frame->base[1 + ngeneric + di] = fn->defaults[di - required];
                }

                {
                    int used_value = fn->arity < 0 ? ((-fn->arity - 1) + 1) : fn->arity;
                    int used = 1 + ngeneric + used_value;
                    clear_new_regs(new_frame->base, used, fn->num_regs);
                }

                ip += 3;
                SAVE_IP();
                ENTER_FRAME(new_frame, fn, cl, &R[base]);
                DISPATCH();
            }
        }

        CASE(OP_INVOKE_VT_R)
        {
            uint32_t i = *ip;
            R[ZEN_A(i)] = R[ZEN_C(i)];
            invoke_nresults = 1;
            goto op_invoke_vt_entry;
        }
        CASE(OP_INVOKE_VT)
        {
            invoke_nresults = ZEN_C(*ip);
            if (invoke_nresults == 0) invoke_nresults = 1;
        }
        op_invoke_vt_entry:
        {
            /* Two words laid out exactly like OP_INVOKE: (base, nargs,
            ** nresults) + (selector << 16 | name constant). Fast path when
            ** the receiver is a script instance whose class holds a plain
            ** closure of matching arity in the selector's vtable slot. Any
            ** other shape — a value of another type, a slot the class never
            ** filled, a native method, defaults, varargs, a generator —
            ** re-enters OP_INVOKE on these same words, so a statically
            ** typed receiver is only ever a hint about speed, never a
            ** promise about behaviour. */
            uint32_t i = *ip;
            uint8_t base = ZEN_A(i);
            uint8_t arg_count = ZEN_B(i);
            uint8_t nresults = (uint8_t)invoke_nresults;
            uint16_t slot = (uint16_t)(ip[1] >> 16);
            Value receiver = R[base];
            if (__builtin_expect(!is_instance(receiver) || (arg_count & 0xC0), 0))
                goto op_invoke_entry; /* not an instance, or spread/keyword arguments */
            ObjClass *klass = as_instance(receiver)->klass;
            if (__builtin_expect(slot >= klass->vtable_size, 0))
                goto op_invoke_entry;
            Value mval = klass->vtable[slot];
            if (__builtin_expect(!is_closure(mval), 0))
            {
                /* A native method (ClassBuilder) in the slot: call it right
                ** here — the engine's `tree.count(...)`, `tex.draw(...)`
                ** path — instead of re-entering OP_INVOKE's by-type chain.
                ** Same convention as the general path: args[-1] = self,
                ** results copied back over the base register. */
                if (is_native(mval) && as_native(mval)->generic_arity == 0)
                {
                    ObjNative *nat = as_native(mval);
                    for (int ai = 0; ai < arg_count; ai++)
                    {
                        Value av = R[base + 1 + ai];
                        if (__builtin_expect(is_string(av), 0))
                            av.as.obj->flags |= OBJ_FLAG_SHARED;
                    }
                    ++ip;
                    SAVE_IP();
                    int nret = call_native(this, nat, &R[base + 1], arg_count);
                    if (__builtin_expect(nret < 0 || had_error_, 0))
                    {
                        if (had_error_)
                            ERROR_EXIT();
                        RT_ERROR("native method '%s' returned error", nat->name ? nat->name->chars : "?");
                    }
                    COPY_NATIVE_RESULTS(&R[base], &R[base + 1], nret, nresults);
                    NEXT();
                }
                goto op_invoke_entry;
            }
            ObjClosure *cl = as_closure(mval);
            ObjFunc *fn = cl->func;
            if (__builtin_expect(fn->arity != arg_count || fn->generic_arity > 0 || fn->is_generator, 0))
                goto op_invoke_entry;

            /* Mark string args as shared — matches OP_CALL behaviour */
            for (int ai = 0; ai < arg_count; ai++)
            {
                Value av = R[base + 1 + ai];
                if (__builtin_expect(is_string(av), 0))
                    av.as.obj->flags |= OBJ_FLAG_SHARED;
            }
            if (fiber->frame_count >= kMaxFrames)
                RT_ERROR("stack overflow");
            CHECK_STACK_SPACE(fiber, &R[base], fn->num_regs);
            ip += 2;
            SAVE_IP();
            CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
            new_frame->closure = cl;
            new_frame->constants = cl->func->constants;
            new_frame->upvalues = cl->upvalues;
            new_frame->func = fn;
            new_frame->ip = fn->code;
            new_frame->base = &R[base]; /* base[0]=self, base[1..]=args */
            new_frame->ret_reg = base;
            new_frame->ret_count = nresults;
            fiber->stack_top = new_frame->base + fn->num_regs;
            clear_new_regs(new_frame->base, 1 + arg_count, fn->num_regs);
            ENTER_FRAME(new_frame, fn, cl, &R[base]);
            DISPATCH();
        }
        CASE(OP_SUPER_INVOKE)
        {
            /* 3-word: word1=[OP|base|argc|0], word2=(sel<<16|name_ki), word3=parent_gidx */
            uint32_t i = *ip;
            uint8_t base = ZEN_A(i);
            int arg_count = ZEN_B(i);
            uint32_t word2 = ip[1];
            int sel_slot = (int)(word2 >> 16);
            int name_ki = (int)(word2 & 0xFFFF);
            uint32_t parent_gidx = ip[2];

            /* The keyword map (bit 6) comes out before the spread is unpacked. */
            ObjMap *skw = nullptr;
            if (__builtin_expect(arg_count & 0x40, 0))
            {
                const int slots = arg_count & 0x3F;
                skw = as_map(R[base + slots]);
                arg_count = (arg_count & 0x80) | (slots - 1);
            }

            /* `super().m(a, *xs)`: unpack the spread list in place (see OP_INVOKE). */
            if (__builtin_expect(arg_count & 0x80, 0))
            {
                int fixed = (arg_count & 0x7F) - 1;
                Value spread_val = R[base + 1 + fixed];
                SPREAD_AS_LIST(spread_val)
                ObjArray *arr = as_array(spread_val);
                int arr_len = arr_count(arr);
                if (&R[base + 1 + fixed] + arr_len > fiber->stack_end)
                {
                    RT_ERROR("stack overflow (data)");
                }
                for (int si = 0; si < arr_len; si++)
                    R[base + 1 + fixed + si] = arr->data[si];
                arg_count = fixed + arr_len;
            }

            /* Resolve parent class from globals table */
            Value parent_val = globals_[parent_gidx];
            if (!is_class(parent_val))
            {
                RT_ERROR("super: parent is not a class");
            }
            ObjClass *parent = as_class(parent_val);

            /* Mark string args as shared — matches OP_CALL behaviour */
            for (int ai = 0; ai < arg_count; ai++) {
                Value av = R[base + 1 + ai];
                if (__builtin_expect(is_string(av), 0))
                    av.as.obj->flags |= OBJ_FLAG_SHARED;
            }

            /* Vtable lookup on static parent */
            Value mval = val_nil_bare();
            if (sel_slot < parent->vtable_size)
                mval = parent->vtable[sel_slot];

            if (is_nil(mval) && sel_slot == init_selector_)
            {
                /* No script __init__ up there: the native constructor of the base, or object.__init__ */
                ObjClass *ctor_src = parent;
                while (ctor_src && !ctor_src->native_ctor)
                    ctor_src = ctor_src->parent;
                if (ctor_src && is_instance(R[base]))
                {
                    ObjInstance *self_inst = as_instance(R[base]);
                    SAVE_IP();
                    if (self_inst->native_data && !self_inst->borrowed)
                    {
                        ObjClass *dtor_src = self_inst->klass;
                        while (dtor_src && !dtor_src->native_dtor)
                            dtor_src = dtor_src->parent;
                        if (dtor_src)
                            dtor_src->native_dtor(this, self_inst->native_data);
                        self_inst->native_data = nullptr;
                    }
                    kwargs_ = skw;
                    gc_pause(&gc_);
                    void *data = ctor_src->native_ctor(this, arg_count, &R[base + 1]);
                    gc_resume(&gc_);
                    kwargs_ = nullptr;
                    if (had_error_)
                        ERROR_EXIT();
                    self_inst->native_data = data;
                }
                else if (arg_count > 0 || skw)
                {
                    RT_ERROR("TypeError: object.__init__() takes exactly one argument (the instance to initialize)");
                }
                R[base] = val_nil_bare();
                ip += 2; /* skip word2+word3 */
                NEXT();
            }
            if (is_nil(mval))
            {
                const char *mname = as_string(frame->func->constants[name_ki])->chars;
                RT_ERROR("parent class '%s' has no method '%s'", parent->name->chars, mname);
            }

            if (is_closure(mval))
            {
                ObjClosure *cl = as_closure(mval);
                ObjFunc *fn = cl->func;
                if (__builtin_expect(skw != nullptr, 0))
                {
                    SAVE_IP();
                    if (!bind_keyword_args(fn, &R[base + 1], &arg_count, skw, fiber->stack_end))
                        ERROR_EXIT();
                    skw = nullptr;
                }
                /* super().method<T>(...) has no dedicated syntax/opcode yet
                ** (compiler.cpp's super_expr() never parses <...>), so a
                ** generic parent method reached via plain super().method(x)
                ** must not silently bind x into T's register. */
                if (fn->generic_arity > 0)
                {
                    const char *mname = as_string(frame->func->constants[name_ki])->chars;
                    RT_ERROR("'%s' is generic and cannot be called via super() yet", mname);
                }
                /* super().gen(): the parent's generator method runs as the fiber, not here */
                if (fn->is_generator)
                {
                    SAVE_IP();
                    ObjFiber *gen = make_generator(cl, &R[base], &R[base + 1], arg_count);
                    if (!gen)
                        ERROR_EXIT();
                    R[base] = val_obj((Obj *)gen);
                    ip += 2; /* skip word2+word3 */
                    NEXT();
                }
                if (fn->arity < 0)
                {
                    int min_args = (-fn->arity) - 1;
                    if (arg_count < min_args - fn->default_count)
                    {
                        const char *mname = as_string(frame->func->constants[name_ki])->chars;
                        RT_ERROR("super.%s() expects at least %d args but got %d", mname, min_args - fn->default_count, arg_count);
                    }
                }
                else if (fn->default_count > 0)
                {
                    int required = fn->arity - fn->default_count;
                    if (arg_count < required)
                    {
                        const char *mname = as_string(frame->func->constants[name_ki])->chars;
                        RT_ERROR("super.%s() expects at least %d args but got %d", mname, required, arg_count);
                    }
                    if (arg_count > fn->arity)
                    {
                        const char *mname = as_string(frame->func->constants[name_ki])->chars;
                        RT_ERROR("super.%s() expects at most %d args but got %d", mname, fn->arity, arg_count);
                    }
                }
                else if (arg_count != fn->arity)
                {
                    const char *mname = as_string(frame->func->constants[name_ki])->chars;
                    RT_ERROR("super.%s() expects %d args but got %d", mname, fn->arity, arg_count);
                }
                if (fiber->frame_count >= kMaxFrames)
                {
                    RT_ERROR("stack overflow");
                }
                CHECK_STACK_SPACE(fiber, &R[base], fn->num_regs);
                ip += 3; /* skip all 3 words */
                SAVE_IP();
                CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
                new_frame->closure = cl;
                new_frame->constants = cl->func->constants;
                new_frame->upvalues = cl->upvalues;
                new_frame->func = fn;
                new_frame->ip = fn->code;
                new_frame->base = &R[base]; /* base[0]=self, base[1..]=args */
                new_frame->ret_reg = base;
                new_frame->ret_count = 1;
                fiber->stack_top = new_frame->base + fn->num_regs;

                /* Vararg parent method: pack the extras into the *args
                ** array, same as OP_INVOKE does (this was missing: the
                ** callee saw the first extra as its *args tuple). */
                if (fn->arity < 0)
                {
                    int min_args = (-fn->arity) - 1;
                    FILL_VARARG_DEFAULTS(fn, new_frame->base + 1, arg_count, min_args);
                    int extra = arg_count - min_args;
                    gc_pause(&gc_);
                    ObjArray *arr = new_array(&gc_);
                    if (extra > 0)
                        array_push_n(&gc_, arr, new_frame->base + 1 + min_args, extra);
                    new_frame->base[1 + min_args] = val_obj((Obj *)arr);
                    gc_resume(&gc_);
                }
                /* Fill in default values for missing args */
                else if (fn->default_count > 0 && arg_count < fn->arity)
                {
                    int required = fn->arity - fn->default_count;
                    for (int di = arg_count; di < fn->arity; di++)
                        new_frame->base[1 + di] = fn->defaults[di - required];
                }

                /* Clear unused regs: self(1) + params (the *args slot included) */
                {
                    int used = 1 + (fn->arity >= 0 ? fn->arity : (-fn->arity));
                    clear_new_regs(new_frame->base, used, fn->num_regs);
                }

                ENTER_FRAME(new_frame, fn, cl, &R[base]);
                DISPATCH();
            }
            else if (is_native(mval))
            {
                ObjNative *nat = as_native(mval);
                /* ClassBuilder convention: args[-1]=self, args[0..n-1]=arguments */
                SAVE_IP();
                int nret = __builtin_expect(skw != nullptr, 0)
                               ? call_native_kw(this, nat, &R[base + 1], arg_count, skw, fiber->stack_end)
                               : call_native(this, nat, &R[base + 1], arg_count);
                if (__builtin_expect(had_error_, 0))
                    ERROR_EXIT();
                if (nret > 0)
                    R[base] = R[base + 1];
                else if (nret == 0)
                    R[base] = val_nil_bare();
                else
                {
                    const char *mn = as_string(frame->func->constants[name_ki])->chars;
                    RT_ERROR("native method '%s' returned error", mn);
                }
            }
            else
            {
                const Value self = R[base];
                int count;
                SAVE_IP();
                if (prepare_call(mval, &self, &R[base], arg_count, skw, fiber->stack_end, &count))
                {
                    ip += 2;
                    call_a = base;
                    call_nargs = count;
                    call_nresults = 1;
                    goto op_call_shared;
                }
                if (had_error_)
                    ERROR_EXIT();
                const char *mname = as_string(frame->func->constants[name_ki])->chars;
                RT_ERROR("super.%s is not callable", mname);
            }
            ip += 2; /* skip word2+word3 */
            NEXT();
        }

        /* --- Classes --- */
        CASE(OP_NEWCLASS)
        {
            /* R[A] = new class; name from constants[B]; parent from R[C] (255=no parent) */
            uint32_t i = *ip;
            ObjString *name = as_string(K[ZEN_B(i)]);
            uint8_t c = ZEN_C(i);
            ObjClass *parent = nullptr;
            if (c != 255)
            {
                if (!is_class(R[c]))
                {
                    RT_ERROR("superclass must be a class");
                }
                parent = as_class(R[c]);
            }
            ObjClass *klass = new_class(&gc_, name, parent);
            /* Into the register first: the allocation below can trigger a
            ** collection, and until the class is in a register nothing roots
            ** it - it would be swept and its memory handed to the next
            ** object allocated. */
            R[ZEN_A(i)] = val_obj((Obj *)klass);
            /* Flatten the parent's field defaults into the subclass, the way
            ** the vtable is flattened: the compiler gives a subclass the
            ** parent's field indices, so a straight copy lines up, and the
            ** subclass's own OP_CLASSFIELDDEF then overwrites what it
            ** redeclares and extends the array for what it adds. */
            if (parent && parent->field_defaults && parent->num_field_defaults > 0)
            {
                const int32_t n = parent->num_field_defaults;
                klass->field_defaults = (Value *)zen_alloc(&gc_, sizeof(Value) * (size_t)n);
                for (int32_t fi = 0; fi < n; fi++)
                    klass->field_defaults[fi] = parent->field_defaults[fi];
                klass->num_field_defaults = n;
            }
            if (parent)
                klass->first_dynamic_field = parent->first_dynamic_field;
            NEXT();
        }
        CASE(OP_NEWINSTANCE)
        {
            /* R[A] = new instance of class R[B] */
            uint32_t i = *ip;
            if (!is_class(R[ZEN_B(i)]))
            {
                RT_ERROR("cannot instantiate non-class");
            }
            ObjClass *klass = as_class(R[ZEN_B(i)]);
            ObjInstance *inst = new_instance(&gc_, klass);
            R[ZEN_A(i)] = val_obj((Obj *)inst);
            NEXT();
        }
        CASE(OP_GETMETHOD)
        {
            /* R[A] = R[B].method(constants[C]) — bound method lookup */
            uint32_t i = *ip;
            Value receiver = R[ZEN_B(i)];
            ObjString *name = as_string(K[ZEN_C(i)]);
            if (is_instance(receiver))
            {
                ObjInstance *inst = as_instance(receiver);
                ObjClass *klass = inst->klass;
                Value method;
                if (find_method_in_chain(klass, name, &method))
                {
                    /* Same value OP_GETFIELD produces for a method name. */
                    R[ZEN_A(i)] = (is_closure(method) || is_native(method))
                                      ? val_obj((Obj *)new_bound_method(&gc_, receiver, method))
                                      : method;
                    NEXT();
                }
            }
            else if (is_class(receiver))
            {
                ObjClass *klass = as_class(receiver);
                bool found;
                Value method = map_get(klass->methods, val_obj((Obj *)name), &found);
                if (found)
                {
                    /* a @staticmethod / @classmethod takes the class in R0 */
                    R[ZEN_A(i)] = is_closure(method) && as_closure(method)->func->method_kind != 0
                                      ? val_obj((Obj *)new_bound_method(&gc_, receiver, method))
                                      : method;
                    NEXT();
                }
            }
            RT_ERROR("no method '%s' found", name->chars);
        }

        CASE(OP_CLASSFIELD)
        {
            /* as_class(R[A]).field_names[B] = as_string(K[C]) — pre-register field name */
            uint32_t i = *ip;
            ObjClass *klass = as_class(R[ZEN_A(i)]);
            int field_idx = ZEN_B(i);
            ObjString *fname = as_string(K[ZEN_C(i)]);
            if (field_idx >= klass->num_fields)
            {
                int old_n = klass->num_fields;
                int new_n = field_idx + 1;
                klass->field_names = (ObjString **)zen_realloc(
                    &gc_, klass->field_names,
                    sizeof(ObjString *) * old_n,
                    sizeof(ObjString *) * new_n);
                for (int fi = old_n; fi < new_n; fi++)
                    klass->field_names[fi] = nullptr;
                klass->num_fields = new_n;
            }
            klass->field_names[field_idx] = fname;
            /* the slot may have come from the parent as a field added at run time */
            if (__builtin_expect(field_idx >= klass->first_dynamic_field, 0))
            {
                klass->first_dynamic_field = field_idx + 1;
                if (field_idx < klass->num_field_defaults)
                    klass->field_defaults[field_idx] = val_unset_default();
            }
            NEXT();
        }

        CASE(OP_CLASSFIELDDEF)
        {
            /* as_class(R[A]).field_defaults[B] = K[C] — the value a class
            ** body assignment gave a field. Emitted right after the
            ** OP_CLASSFIELD run that registered the names, so the field
            ** index is already valid here. */
            uint32_t i = *ip;
            ObjClass *klass = as_class(R[ZEN_A(i)]);
            int field_idx = ZEN_B(i);
            if (field_idx >= klass->num_field_defaults)
            {
                int old_n = klass->num_field_defaults;
                int new_n = field_idx + 1;
                klass->field_defaults = (Value *)zen_realloc(
                    &gc_, klass->field_defaults,
                    sizeof(Value) * old_n,
                    sizeof(Value) * new_n);
                for (int fi = old_n; fi < new_n; fi++)
                    klass->field_defaults[fi] = val_unset_default();
                klass->num_field_defaults = new_n;
            }
            klass->field_defaults[field_idx] = K[ZEN_C(i)];
            NEXT();
        }

        CASE(OP_CLASSFIELD_R)
        {
            /* OP_CLASSFIELD with the name in R[C] (constant index past 255). */
            uint32_t i = *ip;
            ObjClass *klass = as_class(R[ZEN_A(i)]);
            int field_idx = ZEN_B(i);
            ObjString *fname = as_string(R[ZEN_C(i)]);
            if (field_idx >= klass->num_fields)
            {
                int old_n = klass->num_fields;
                int new_n = field_idx + 1;
                klass->field_names = (ObjString **)zen_realloc(
                    &gc_, klass->field_names,
                    sizeof(ObjString *) * old_n,
                    sizeof(ObjString *) * new_n);
                for (int fi = old_n; fi < new_n; fi++)
                    klass->field_names[fi] = nullptr;
                klass->num_fields = new_n;
            }
            klass->field_names[field_idx] = fname;
            /* the slot may have come from the parent as a field added at run time */
            if (__builtin_expect(field_idx >= klass->first_dynamic_field, 0))
            {
                klass->first_dynamic_field = field_idx + 1;
                if (field_idx < klass->num_field_defaults)
                    klass->field_defaults[field_idx] = val_unset_default();
            }
            NEXT();
        }

        CASE(OP_CLASSFIELDDEF_R)
        {
            /* as_class(R[A]).field_defaults[B] = K[C] — the value a class
            ** body assignment gave a field. Emitted right after the
            ** OP_CLASSFIELD run that registered the names, so the field
            ** index is already valid here. */
            uint32_t i = *ip;
            ObjClass *klass = as_class(R[ZEN_A(i)]);
            int field_idx = ZEN_B(i);
            if (field_idx >= klass->num_field_defaults)
            {
                int old_n = klass->num_field_defaults;
                int new_n = field_idx + 1;
                klass->field_defaults = (Value *)zen_realloc(
                    &gc_, klass->field_defaults,
                    sizeof(Value) * old_n,
                    sizeof(Value) * new_n);
                for (int fi = old_n; fi < new_n; fi++)
                    klass->field_defaults[fi] = val_unset_default();
                klass->num_field_defaults = new_n;
            }
            klass->field_defaults[field_idx] = R[ZEN_C(i)];
            NEXT();
        }

        CASE(OP_CLASSFLATTEN)
        {
            /* as_class(R[A]).flatten_vtable_from_parent() — see opcodes.h.
            ** Mirrors VM::ClassBuilder::end()'s "Flatten parent vtable" in
            ** vm.cpp, for script classes: without this, OP_INVOKE's vtable
            ** lookup on a subclass that doesn't override a given method
            ** finds a nil slot and must walk `->parent` at every single
            ** call to that inherited method, forever. Doing it once here —
            ** right after the class body's own OP_SETFIELDs may have grown
            ** its vtable — makes that walk a one-time cost instead of a
            ** per-call one. */
            uint32_t i = *ip;
            ObjClass *klass = as_class(R[ZEN_A(i)]);
            ObjClass *p = klass->parent;
            if (p)
            {
                /* __str__, __add__ and the other operator methods are inherited too */
                for (int si = 0; si < SLOT_OPERATOR_COUNT; si++)
                {
                    if (is_nil(klass->operator_slots[si]))
                        klass->operator_slots[si] = p->operator_slots[si];
                }
            }
            if (p && p->vtable_size > 0)
            {
                if (klass->vtable_size < p->vtable_size)
                {
                    int old_size = klass->vtable_size;
                    int new_size = p->vtable_size;
                    gc_pause(&gc_);
                    Value *new_vt = (Value *)zen_alloc(&gc_, sizeof(Value) * new_size);
                    for (int si = 0; si < old_size; si++)
                        new_vt[si] = klass->vtable[si];
                    for (int si = old_size; si < new_size; si++)
                        new_vt[si] = val_nil_bare();
                    if (klass->vtable)
                        zen_free(&gc_, klass->vtable, sizeof(Value) * old_size);
                    klass->vtable = new_vt;
                    klass->vtable_size = new_size;
                    gc_resume(&gc_);
                }
                for (int si = 0; si < p->vtable_size; si++)
                {
                    if (is_nil(klass->vtable[si]) && !is_nil(p->vtable[si]))
                        class_vtable_set(&gc_, klass, si, p->vtable[si]);
                }
            }
            NEXT();
        }

        CASE(OP_CLASSSEAL)
        {
            uint32_t i = *ip;
            ObjClass *klass = as_class(R[ZEN_A(i)]);
            if (ObjString *hidden = class_field_hiding_method(klass))
            {
                RT_ERROR("AttributeError: '%s.%s' is a method; zenpy instance attributes cannot hide methods",
                         klass->name->chars, hidden->chars);
            }
            klass->sealed = true;
            NEXT();
        }

        CASE(OP_INVOKE_VT_FAST)
        {
            /* The compiler has proved: receiver is an annotated instance,
            ** slot is present in its sealed class vtable, and this exact
            ** script signature consumes arg_count values. This is the
            ** game-loop path: no name/type/arity/default checks remain. */
            uint32_t i = *ip;
            uint8_t base = ZEN_A(i);
            uint8_t arg_count = ZEN_B(i);
            uint8_t slot = ZEN_C(i);
            ObjInstance *inst = as_instance(R[base]);
            ObjClosure *cl = as_closure(inst->klass->vtable[slot]);
            ObjFunc *fn = cl->func;
            if (fiber->frame_count >= kMaxFrames)
                RT_ERROR("stack overflow");
            CHECK_STACK_SPACE(fiber, &R[base], fn->num_regs);
            ++ip;
            SAVE_IP();
            CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
            new_frame->closure = cl;
            new_frame->constants = cl->func->constants;
            new_frame->upvalues = cl->upvalues;
            new_frame->func = fn;
            new_frame->ip = fn->code;
            new_frame->base = &R[base];
            new_frame->ret_reg = base;
            new_frame->ret_count = 1;
            fiber->stack_top = new_frame->base + fn->num_regs;
            clear_new_regs(new_frame->base, 1 + arg_count, fn->num_regs);
            ENTER_FRAME(new_frame, fn, cl, &R[base]);
            DISPATCH();
        }

        /* --- Misc --- */
        CASE(OP_BUILDSTR)
        {
            uint32_t i = *ip;
            const Value *parts = &R[ZEN_B(i)];
            const int n = ZEN_C(i);
            if (n == 1 && is_string(parts[0]))
            {
                R[ZEN_A(i)] = parts[0];
                NEXT();
            }
            char digits[kBuildStrMax][24];
            const char *text[kBuildStrMax];
            int len[kBuildStrMax];
            int64_t total = 0;
            if (n > kBuildStrMax)
                RT_ERROR("invalid f-string");
            for (int k = 0; k < n; k++)
            {
                const Value v = parts[k];
                if (__builtin_expect(is_string(v), 1))
                {
                    text[k] = as_string(v)->chars;
                    len[k] = as_string(v)->length;
                }
                else if (is_int(v))
                {
                    len[k] = int_to_cstr(v.as.integer, digits[k]);
                    text[k] = digits[k];
                }
                else
                    RT_ERROR("TypeError: __str__ returned non-string (type %s)", zen_type_name_of(v));
                total += len[k];
            }
            if (total > 0x7FFFFFFF)
                RT_ERROR("MemoryError: string concatenation too large");
            ObjString *result = new_string_uninit(&gc_, (int)total);
            char *out = result->chars;
            for (int k = 0; k < n; k++)
            {
                memcpy(out, text[k], (size_t)len[k]);
                out += len[k];
            }
            R[ZEN_A(i)] = val_obj((Obj *)result);
            ZEN_GC_SAFEPOINT();
            NEXT();
        }

        CASE(OP_STRADD)
        {
            uint32_t i = *ip;
            uint8_t a = ZEN_A(i);
            Value va = R[a], vb = R[ZEN_B(i)];
            if (is_string(va) && is_string(vb))
            {
                /* OP_STRADD is dead code (never emitted), but use safe path */
                ObjString *result = new_string_concat(&gc_, as_string(va), as_string(vb));
                R[a] = val_obj((Obj *)result);
            }
            else if (is_string(va) || is_string(vb))
            {
                /* At least one is string — coerce the other and concat */
                char buf[64], buf2[64];
                const char *sa;
                int la;
                const char *sb;
                int lb;
                if (is_string(va))
                {
                    sa = safe_string_chars(va);
                    la = safe_string_len(va);
                }
                else if (is_int(va))
                {
                    la = int_to_cstr(va.as.integer, buf);
                    sa = buf;
                }
                else if (is_float(va))
                {
                    la = c_snprintf(buf, sizeof(buf), "%g", va.as.number);
                    sa = buf;
                }
                else
                {
                    sa = "nil";
                    la = 3;
                }

                if (is_string(vb))
                {
                    sb = safe_string_chars(vb);
                    lb = safe_string_len(vb);
                }
                else if (is_int(vb))
                {
                    lb = int_to_cstr(vb.as.integer, buf2);
                    sb = buf2;
                }
                else if (is_float(vb))
                {
                    lb = c_snprintf(buf2, sizeof(buf2), "%g", vb.as.number);
                    sb = buf2;
                }
                else
                {
                    sb = "nil";
                    lb = 3;
                }

                ObjString *result = new_string_uninit(&gc_, la + lb);
                memcpy(result->chars, sa, la);
                memcpy(result->chars + la, sb, lb);
                result->obj.hash = hash_string(result->chars, la + lb);
                R[a] = val_obj((Obj *)result);
            }
            else
            {
                /* Both numeric — regular addition */
                if (is_int(va) && is_int(vb))
                    R[a] = val_int(va.as.integer + vb.as.integer);
                else
                {
                    double da = is_int(va) ? (double)va.as.integer : va.as.number;
                    double db = is_int(vb) ? (double)vb.as.integer : vb.as.number;
                    R[a] = val_float(da + db);
                }
            }
            NEXT();
        }

        CASE(OP_FSTRJMP)
        {
            uint32_t i = *ip;
            const Value v = R[ZEN_A(i)];
            if (!(is_int(v) || (ZEN_B(i) == 0 && is_string(v))))
                ++ip;
            NEXT();
        }

        CASE(OP_TOSTRING_OBJ)
        {
            uint32_t i = *ip;
            uint8_t dst = ZEN_A(i);
            Value result;
            SAVE_IP();
            if (!try_string_operator(this, R[ZEN_B(i)], &result))
            {
                LOAD_STATE();
                RT_ERROR("object does not implement __str__");
            }
            if (had_error_)
                ERROR_EXIT();
            LOAD_STATE();
            if (!is_string(result))
            {
                RT_ERROR("__str__ must return a string");
            }
            R[dst] = result;
            NEXT();
        }

        CASE(OP_LEN)
        {
            uint32_t i = *ip;
            Value v = R[ZEN_B(i)];
            if (is_string(v))
                R[ZEN_A(i)] = val_int(safe_string_len(v));
            else if (is_array(v))
                R[ZEN_A(i)] = val_int(arr_count(as_array(v)));
            else if (is_map(v))
                R[ZEN_A(i)] = val_int(as_map(v)->count);
            else if (is_set(v))
                R[ZEN_A(i)] = val_int(as_set(v)->count);
            else if (is_buffer(v))
                R[ZEN_A(i)] = val_int(as_buffer(v)->count);
            else if (is_range(v))
            {
                const uint64_t len = range_count(as_range(v));
                if (len > (uint64_t)INT64_MAX)
                {
                    RT_ERROR("OverflowError: range has more than 2**63 - 1 items");
                }
                R[ZEN_A(i)] = val_int((int64_t)len);
            }
            else if (is_instance(v))
            {
                Value result;
                SAVE_IP();
                if (!try_unary_operator(this, v, SLOT_LEN, &result))
                {
                    LOAD_STATE();
                    /* C=1: the compiler's own comprehension lowering, not a
                    ** script-level len(x) call (C=0) — see below. */
                    if (ZEN_C(i))
                    {
                        R[ZEN_A(i)] = val_int(0);
                        NEXT();
                    }
                    RT_ERROR("object of type '%s' has no len()",
                             as_instance(v)->klass->name->chars);
                }
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                if (!is_int(result))
                {
                    RT_ERROR("__len__ must return an int");
                }
                R[ZEN_A(i)] = result;
            }
            else if (ZEN_C(i))
            {
                /* Tolerant mode: `[x for x in it]` computes its loop bound
                ** with this same opcode, on a source expression the user
                ** wrote, not a literal len(...) call. Erroring here would
                ** turn "it turned out to be nil/not a container" into a
                ** crash instead of the empty result comprehensions have
                ** always produced for that case — keep that behavior; a
                ** genuine len(x) call (C=0) still raises below. */
                R[ZEN_A(i)] = val_int(0);
            }
            else
                RT_ERROR("object of type '%s' has no len()", val_type_str(v));
            NEXT();
        }

        CASE(OP_PRINT)
        {
            uint32_t i = *ip;
            if (ZEN_C(i) != 1)
            { /* C=0: value + separator/newline; C=2: value only (print(sep=, end=)) */
                SAVE_IP();
                print_value_py(this, R[ZEN_A(i)]);
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
            }
            if (ZEN_C(i) == 2)
                NEXT();
            if (ZEN_B(i))
                zen_writeln();
            else
                zen_writes(" ");
            NEXT();
        }

        /* --- Fused comparison + jump superinstructions (2-word) --- */
        CASE(OP_LTJMPIFNOT)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            bool less;
            bool at_jump_offset = false;
            if (__builtin_expect(vb.type == VAL_INT && vc.type == VAL_INT, 1))
                less = vb.as.integer < vc.as.integer;
            else if (is_numeric_like(vb) && is_numeric_like(vc))
                less = numbers_less(vb, vc, false);
            else
            {
                /* If an overloaded comparison enters script, resume after
                ** this fused instruction, at its jump-offset word. */
                ++ip;
                at_jump_offset = true;
                SAVE_IP();
                const int held = zen_order(this, vb, vc, false, ZEN_A(i) != 0);
                if (held < 0)
                    ERROR_EXIT();
                LOAD_STATE();
                less = held != 0;
            }
            if (!at_jump_offset)
                ++ip; /* normal path: advance to the sBx word */
            if (!less)
                ip += ZEN_SBX(*ip);
            NEXT();
        }

/* if !(R[B] == R[C]) / if !(R[B] != R[C]): same shape as OP_LTJMPIFNOT,
** same operand semantics as OP_EQ. */
#define ZEN_JMP_EQ(WANT_EQUAL)                                                        \
        {                                                                             \
            uint32_t i = *ip;                                                         \
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];                                 \
            bool eq;                                                                  \
            bool at_jump_offset = false;                                              \
            if (__builtin_expect(is_instance(vb) || is_instance(vc), 0))              \
            {                                                                         \
                ++ip;                                                                 \
                at_jump_offset = true;                                                \
                Value result;                                                         \
                SAVE_IP();                                                            \
                if (try_binary_operator(this, vb, vc, SLOT_EQ, SLOT_EQ, &result))     \
                {                                                                     \
                    if (had_error_)                                                   \
                        ERROR_EXIT();                                                       \
                    LOAD_STATE();                                                     \
                    eq = is_truthy_full(result);                                      \
                }                                                                     \
                else                                                                  \
                {                                                                     \
                    LOAD_STATE();                                                     \
                    eq = values_deep_equal(vb, vc);                                   \
                }                                                                     \
            }                                                                         \
            else if (vb.type == VAL_INT && vc.type == VAL_INT)                        \
                eq = vb.as.integer == vc.as.integer;                                  \
            else                                                                      \
            {                                                                         \
                SAVE_IP();                                                            \
                eq = values_deep_equal(vb, vc);                                       \
                ZEN_KEY_CHECK();                                                      \
            }                                                                         \
            if (!at_jump_offset)                                                      \
                ++ip;                                                                 \
            if (eq != (WANT_EQUAL))                                                   \
                ip += ZEN_SBX(*ip);                                                   \
            NEXT();                                                                   \
        }
        CASE(OP_EQJMPIFNOT) ZEN_JMP_EQ(true)
        CASE(OP_NEJMPIFNOT) ZEN_JMP_EQ(false)
#undef ZEN_JMP_EQ

        CASE(OP_LEJMPIFNOT)
        {
            uint32_t i = *ip;
            Value vb = R[ZEN_B(i)], vc = R[ZEN_C(i)];
            bool le;
            bool at_jump_offset = false;
            if (__builtin_expect(vb.type == VAL_INT && vc.type == VAL_INT, 1))
                le = vb.as.integer <= vc.as.integer;
            else if (is_numeric_like(vb) && is_numeric_like(vc))
                le = numbers_less(vb, vc, true);
            else
            {
                /* If an overloaded comparison enters script, resume after
                ** this fused instruction, at its jump-offset word. */
                ++ip;
                at_jump_offset = true;
                SAVE_IP();
                const int held = zen_order(this, vb, vc, true, ZEN_A(i) != 0);
                if (held < 0)
                    ERROR_EXIT();
                LOAD_STATE();
                le = held != 0;
            }
            if (!at_jump_offset)
                ++ip; /* normal path: advance to the sBx word */
            if (!le)
                ip += ZEN_SBX(*ip);
            NEXT();
        }

        /* --- Compare-with-immediate branches --- */
#define ZEN_CMPI_JMPIFNOT(IMM_LEFT, LE)                                                          \
        {                                                                                        \
            uint32_t i = *ip;                                                                    \
            Value vx = R[ZEN_B(i)];                                                              \
            int64_t imm = (int8_t)ZEN_C(i);                                                      \
            bool hold;                                                                           \
            bool at_jump_offset = false;                                                         \
            if (__builtin_expect(vx.type == VAL_INT, 1))                                         \
                hold = (IMM_LEFT) ? ((LE) ? imm <= vx.as.integer : imm < vx.as.integer)          \
                                  : ((LE) ? vx.as.integer <= imm : vx.as.integer < imm);         \
            else if (vx.type == VAL_FLOAT)                                                       \
                hold = (IMM_LEFT) ? ((LE) ? (double)imm <= vx.as.number : (double)imm < vx.as.number) \
                                  : ((LE) ? vx.as.number <= (double)imm : vx.as.number < (double)imm); \
            else                                                                             \
            {                                                                                \
                Value vi = val_int(imm);                                                     \
                Value vb = (IMM_LEFT) ? vi : vx;                                             \
                Value vc = (IMM_LEFT) ? vx : vi;                                             \
                ++ip;                                                                        \
                at_jump_offset = true;                                                       \
                SAVE_IP();                                                                   \
                const int held = zen_order(this, vb, vc, (LE), (IMM_LEFT));                  \
                if (held < 0)                                                                \
                    ERROR_EXIT();                                                            \
                LOAD_STATE();                                                                \
                hold = held != 0;                                                            \
            }                                                                                \
            if (!at_jump_offset)                                                                 \
                ++ip;                                                                            \
            if (!hold)                                                                           \
                ip += ZEN_SBX(*ip);                                                              \
            NEXT();                                                                              \
        }
        /* The same against a number constant: R[B] against K[C]. */
#define ZEN_CMPK_JMPIFNOT(K_LEFT, LE)                                                            \
        {                                                                                        \
            uint32_t i = *ip;                                                                    \
            Value vx = R[ZEN_B(i)];                                                              \
            const Value vk = K[ZEN_C(i)];                                                        \
            bool hold;                                                                           \
            bool at_jump_offset = false;                                                         \
            if (__builtin_expect(vx.type == VAL_FLOAT && vk.type == VAL_FLOAT, 1))               \
                hold = (K_LEFT) ? ((LE) ? vk.as.number <= vx.as.number : vk.as.number < vx.as.number) \
                                : ((LE) ? vx.as.number <= vk.as.number : vx.as.number < vk.as.number); \
            else if (vx.type == VAL_INT && vk.type == VAL_INT)                                   \
                hold = (K_LEFT) ? ((LE) ? vk.as.integer <= vx.as.integer : vk.as.integer < vx.as.integer) \
                                : ((LE) ? vx.as.integer <= vk.as.integer : vx.as.integer < vk.as.integer); \
            else if (is_numeric_like(vx))                                                        \
                hold = (K_LEFT) ? numbers_less(vk, vx, (LE)) : numbers_less(vx, vk, (LE));              \
            else                                                                                 \
            {                                                                                    \
                Value vb = (K_LEFT) ? vk : vx;                                                   \
                Value vc = (K_LEFT) ? vx : vk;                                                   \
                ++ip;                                                                            \
                at_jump_offset = true;                                                           \
                SAVE_IP();                                                                       \
                const int held = zen_order(this, vb, vc, (LE), (K_LEFT));                        \
                if (held < 0)                                                                    \
                    ERROR_EXIT();                                                                \
                LOAD_STATE();                                                                    \
                hold = held != 0;                                                                \
            }                                                                                    \
            if (!at_jump_offset)                                                                 \
                ++ip;                                                                            \
            if (!hold)                                                                           \
                ip += ZEN_SBX(*ip);                                                              \
            NEXT();                                                                              \
        }
        CASE(OP_LTKJMPIFNOT) ZEN_CMPK_JMPIFNOT(false, false)
        CASE(OP_LEKJMPIFNOT) ZEN_CMPK_JMPIFNOT(false, true)
        CASE(OP_GTKJMPIFNOT) ZEN_CMPK_JMPIFNOT(true, false)
        CASE(OP_GEKJMPIFNOT) ZEN_CMPK_JMPIFNOT(true, true)
#undef ZEN_CMPK_JMPIFNOT

        CASE(OP_LTIJMPIFNOT) ZEN_CMPI_JMPIFNOT(false, false)
        CASE(OP_LEIJMPIFNOT) ZEN_CMPI_JMPIFNOT(false, true)
        CASE(OP_GTIJMPIFNOT) ZEN_CMPI_JMPIFNOT(true, false)
        CASE(OP_GEIJMPIFNOT) ZEN_CMPI_JMPIFNOT(true, true)
#undef ZEN_CMPI_JMPIFNOT

        /* --- Equality against a literal, fused with the branch --- */
#define ZEN_EQI_JMPIFNOT(WANT_EQUAL)                                                             \
        {                                                                                        \
            uint32_t i = *ip;                                                                    \
            Value vx = R[ZEN_B(i)];                                                              \
            int64_t imm = (int8_t)ZEN_C(i);                                                      \
            bool eq;                                                                             \
            bool at_jump_offset = false;                                                         \
            if (__builtin_expect(vx.type == VAL_INT, 1))                                         \
                eq = vx.as.integer == imm;                                                       \
            else if (vx.type == VAL_FLOAT)                                                       \
                eq = vx.as.number == (double)imm;                                                \
            else if (is_instance(vx))                                                            \
            {                                                                                    \
                ++ip;                                                                            \
                at_jump_offset = true;                                                           \
                Value result;                                                                    \
                SAVE_IP();                                                                       \
                if (try_binary_operator(this, vx, val_int(imm), SLOT_EQ, SLOT_EQ, &result))      \
                {                                                                                \
                    if (had_error_)                                                              \
                        ERROR_EXIT();                                                                  \
                    LOAD_STATE();                                                                \
                    eq = is_truthy_full(result);                                                 \
                }                                                                                \
                else                                                                             \
                {                                                                                \
                    LOAD_STATE();                                                                \
                    eq = values_deep_equal(vx, val_int(imm));                                    \
                }                                                                                \
            }                                                                                    \
            else                                                                                 \
                eq = values_deep_equal(vx, val_int(imm));                                        \
            if (!at_jump_offset)                                                                 \
                ++ip;                                                                            \
            if (eq != (WANT_EQUAL))                                                              \
                ip += ZEN_SBX(*ip);                                                              \
            NEXT();                                                                              \
        }
        CASE(OP_EQIJMPIFNOT) ZEN_EQI_JMPIFNOT(true)
        CASE(OP_NEIJMPIFNOT) ZEN_EQI_JMPIFNOT(false)
#undef ZEN_EQI_JMPIFNOT

        /* --- Branches on None --- */
        CASE(OP_JMPIFNIL)
        {
            uint32_t i = *ip;
            if (R[ZEN_A(i)].type == VAL_NIL)
                ip += ZEN_SBX(i);
            NEXT();
        }
        CASE(OP_JMPIFNOTNIL)
        {
            uint32_t i = *ip;
            if (R[ZEN_A(i)].type != VAL_NIL)
                ip += ZEN_SBX(i);
            NEXT();
        }
#define ZEN_JMP_EQNIL(WANT_EQUAL)                                                                \
        {                                                                                        \
            uint32_t i = *ip;                                                                    \
            Value v = R[ZEN_A(i)];                                                               \
            bool eq;                                                                             \
            if (__builtin_expect(is_instance(v), 0))                                             \
            {                                                                                    \
                /* `x == None` on an instance consults __eq__, as OP_EQ does. */                  \
                Value result;                                                                    \
                SAVE_IP();                                                                       \
                if (try_binary_operator(this, v, val_nil_bare(), SLOT_EQ, SLOT_EQ, &result))          \
                {                                                                                \
                    if (had_error_)                                                              \
                        ERROR_EXIT();                                                                  \
                    LOAD_STATE();                                                                \
                    eq = is_truthy_full(result);                                                 \
                }                                                                                \
                else                                                                             \
                {                                                                                \
                    LOAD_STATE();                                                                \
                    eq = false;                                                                  \
                }                                                                                \
            }                                                                                    \
            else                                                                                 \
                eq = v.type == VAL_NIL;                                                          \
            if (eq == (WANT_EQUAL))                                                              \
                ip += ZEN_SBX(i);                                                                \
            NEXT();                                                                              \
        }
        CASE(OP_JMPIFEQNIL) ZEN_JMP_EQNIL(true)
        CASE(OP_JMPIFNEQNIL) ZEN_JMP_EQNIL(false)
#undef ZEN_JMP_EQNIL

        CASE(OP_FORPREP)
        {
            /* for R[A+3] in range(R[A], R[A+1], R[A+2]):
            **   R[A]   current value      R[A+1] stop → iterations left
            **   R[A+2] step               R[A+3] loop variable
            ** The iteration count is fixed here, on entry (the body may
            ** rebind the loop variable, never the schedule), which leaves
            ** FORLOOP a decrement, an add and a branch. Arguments coerce
            ** the way the range() builtin coerces them. Empty: skip. */
            uint32_t i = *ip;
            int a = ZEN_A(i);
            Value vs = R[a], vl = R[a + 1], vst = R[a + 2];
            int64_t start, stop, step;
            if (__builtin_expect(vs.type == VAL_INT && vl.type == VAL_INT && vst.type == VAL_INT, 1))
            {
                start = vs.as.integer;
                stop = vl.as.integer;
                step = vst.as.integer;
            }
            else
            {
                const Value *rv[3] = {&vs, &vl, &vst};
                for (int k = 0; k < 3; k++)
                    if (rv[k]->type != VAL_INT && rv[k]->type != VAL_BOOL)
                        RT_ERROR("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name_of(*rv[k]));
                start = to_integer(vs);
                stop = to_integer(vl);
                step = to_integer(vst);
            }
            if (step == 0)
                RT_ERROR("range(): step cannot be 0.");
            uint64_t count;
            if (step > 0)
                count = start < stop
                            ? ((uint64_t)stop - (uint64_t)start - 1) / (uint64_t)step + 1
                            : 0;
            else
                count = start > stop
                            ? ((uint64_t)start - (uint64_t)stop - 1) / ((uint64_t)(-(step + 1)) + 1) + 1
                            : 0;
            if (count == 0)
            {
                ip += ZEN_SBX(i);
                NEXT();
            }
            R[a] = val_int(start);
            R[a + 1] = val_int(count > (uint64_t)INT64_MAX ? INT64_MAX : (int64_t)count);
            R[a + 2] = val_int(step);
            R[a + 3] = val_int(start);
            NEXT();
        }

        CASE(OP_FORLOOP)
        {
            /* if --R[A+1] > 0: R[A] += R[A+2]; R[A+3] = R[A]; pc += sBx */
            uint32_t i = *ip;
            int a = ZEN_A(i);
            int64_t left = R[a + 1].as.integer - 1;
            if (left > 0)
            {
                ZEN_GC_SAFEPOINT();
                R[a + 1].as.integer = left;
                int64_t next = (int64_t)((uint64_t)R[a].as.integer + (uint64_t)R[a + 2].as.integer);
                R[a].as.integer = next;
                R[a + 3] = val_int(next);
                ip += ZEN_SBX(i);
            }
            NEXT();
        }

        /* --- Fused field+arith superinstructions (2-word) --- */
        CASE(OP_GETFIELD_MUL)
        {
            /* word1: GETFIELD_IDX  R[A] = R[B].fields[C]
               word2: MUL           R[A] = R[B] * R[C]
               Ints and floats take the fused path (not None, which counted as
               0, nor a field never assigned: bugs 178 and 134; a bool goes to
               the plain word, which keeps True * 3 an int).  For every other
               value, leave ip on the original MUL word and dispatch it so
               string repetition and overloaded __mul__ retain their normal
               semantics. */
            uint32_t i1 = *ip;
            ObjInstance *inst = as_instance(R[ZEN_B(i1)]);
            Value fv = inst->fields[ZEN_C(i1)];
            R[ZEN_A(i1)] = fv;
            ++ip;
            uint32_t i2 = *ip;
            Value vb = R[ZEN_B(i2)], vc = R[ZEN_C(i2)];
            if (__builtin_expect(ZEN_INT_OR_FLOAT(vb) && ZEN_INT_OR_FLOAT(vc), 1))
            {
                if (vb.type == VAL_INT && vc.type == VAL_INT)
                {
                    int64_t r;
                    ZEN_CHECKED(mul_overflow_i64, "*", vb.as.integer, vc.as.integer, r);
                    R[ZEN_A(i2)] = val_int(r);
                }
                else
                    R[ZEN_A(i2)] = val_float(to_number(vb) * to_number(vc));
            }
            else
            {
                /* slow path: a field never assigned (not a number) is tested here only (bug 134) */
                ZEN_FIELD_PRESENT(inst, ZEN_C(i1), fv);
                R[ZEN_A(i1)] = fv;
                DISPATCH();
            }
            NEXT();
        }

        CASE(OP_GETFIELD_SUB)
        {
            /* word1: GETFIELD_IDX  R[A] = R[B].fields[C]
               word2: SUB           R[A] = R[B] - R[C]    */
            uint32_t i1 = *ip;
            ObjInstance *inst = as_instance(R[ZEN_B(i1)]);
            Value fv = inst->fields[ZEN_C(i1)];
            R[ZEN_A(i1)] = fv;
            ++ip;
            uint32_t i2 = *ip;
            Value vb = R[ZEN_B(i2)], vc = R[ZEN_C(i2)];
            if (vb.type == VAL_INT && vc.type == VAL_INT)
                R[ZEN_A(i2)] = val_int((int64_t)((uint64_t)vb.as.integer - (uint64_t)vc.as.integer));
            else if (__builtin_expect(ZEN_INT_OR_FLOAT(vb) && ZEN_INT_OR_FLOAT(vc), 1))
                R[ZEN_A(i2)] = val_float(to_number(vb) - to_number(vc));
            else
            {
                /* vectors, strings, overloaded __sub__: the plain SUB word; a field never assigned is tested here */
                ZEN_FIELD_PRESENT(inst, ZEN_C(i1), fv);
                R[ZEN_A(i1)] = fv;
                DISPATCH();
            }
            NEXT();
        }

        CASE(OP_FIELD_MULADD)
        {
            /* Five words, emitted only for self.x = self.x + self.vx * dt:
            **   [0] original GETFIELD_IDX x, rewritten to this opcode
            **   [1] GETFIELD_MUL velocity, [2] MUL, [3] ADD, [4] SETFIELD
            ** All source operations remain immediately after us. For an
            ** object/string value, execute the original sequence from [1]
            ** after performing its original first load. */
            uint32_t load_x = ip[0];
            uint32_t load_v = ip[1];
            uint32_t mul = ip[2];
            ObjInstance *inst = as_instance(R[ZEN_B(load_x)]);
            Value x = inst->fields[ZEN_C(load_x)];
            Value v = inst->fields[ZEN_C(load_v)];
            Value dt = R[ZEN_C(mul)];
            if (__builtin_expect(ZEN_INT_OR_FLOAT(x) && ZEN_INT_OR_FLOAT(v) && ZEN_INT_OR_FLOAT(dt), 1))
            {
                Value product;
                if (v.type == VAL_INT && dt.type == VAL_INT)
                {
                    int64_t r;
                    ZEN_CHECKED(mul_overflow_i64, "*", v.as.integer, dt.as.integer, r);
                    product = val_int(r);
                }
                else
                    product = val_float(to_number(v) * to_number(dt));

                if (x.type == VAL_INT && product.type == VAL_INT)
                    inst->fields[ZEN_C(load_x)] = val_int((int64_t)((uint64_t)x.as.integer +
                                                                     (uint64_t)product.as.integer));
                else
                    inst->fields[ZEN_C(load_x)] = val_float(to_number(x) + to_number(product));
                ip += 4;
                NEXT();
            }

            /* Deopt: first instruction behaved as GETFIELD_IDX (a field never
            ** assigned is tested here; v is tested by the GETFIELD_MUL word
            ** that follows); the next four words are still the original
            ** dynamic bytecode. */
            ZEN_FIELD_PRESENT(inst, ZEN_C(load_x), x);
            R[ZEN_A(load_x)] = x;
            ++ip;
            DISPATCH();
        }

        CASE(OP_EVAL)
        {
            uint32_t i = *ip;
            int a = ZEN_A(i);
            int b = ZEN_B(i);
            SAVE_IP();

            Value src = R[b];
            if (!is_string(src))
            {
                RT_ERROR("eval() expects a string, got %s", val_type_str(src));
            }
            ObjString *code_str = as_string(src);

            /* Compile: try EVAL_MODE (single expression) first, silently.
            ** Fall back to full script mode (statements) if parse fails. */
            ObjFunc *fn = compile_eval_source(code_str->chars);
            if (!fn)
            {
                RT_ERROR("eval: compile error");
            }

            /* Root fn against GC by placing it in R[a] before any further allocation */
            R[a] = val_obj((Obj *)fn);

            /* Wrap fn in a no-upvalue closure */
            ObjClosure *cl = (ObjClosure *)gc_new_obj(&gc_, sizeof(ObjClosure), OBJ_CLOSURE);
            cl->func = fn;
            cl->upvalues = nullptr;
            cl->upvalue_count = 0;

            /* Push call frame: 0 args, result → R[a] */
            if (fiber->frame_count >= kMaxFrames)
            {
                RT_ERROR("stack overflow");
            }
            CHECK_STACK_SPACE(fiber, &R[a + 1], fn->num_regs);
            CallFrame *new_frame = &fiber->frames[fiber->frame_count++];
            new_frame->closure = cl;
            new_frame->constants = cl->func->constants;
            new_frame->upvalues = cl->upvalues;
            new_frame->func = fn;
            new_frame->ip = fn->code;
            new_frame->base = &R[a + 1]; /* args start after result slot */
            new_frame->ret_reg = a;
            new_frame->ret_count = 1;
            fiber->stack_top = new_frame->base + fn->num_regs;
            clear_new_regs(new_frame->base, 0, fn->num_regs);
            ++ip;
            SAVE_IP();
            ENTER_FRAME(new_frame, fn, cl, &R[a + 1]);
            DISPATCH();
        }

        CASE(OP_ASSERT)
        {
            uint32_t i = *ip;
            bool truth_;
            ZEN_TRUTH(truth_, R[ZEN_A(i)]);
            if (!truth_)
            {
                Value msg = R[ZEN_B(i)];
                if (is_string(msg))
                    RT_ERROR("AssertionError: %s", as_string(msg)->chars);
                else
                    RT_ERROR("AssertionError");
            }
            NEXT();
        }

        CASE(OP_HALT)
        {
            SAVE_IP();
            fiber->state = FIBER_DONE;
            return;
        }

        CASE(OP_IMPORT)
        {
            /* R[A] = module ObjMap for lib named constants[Bx]
            ** The map is cached as a global with the module name. */
            uint32_t i = *ip;
            ObjString *mod_name = as_string(K[ZEN_BX(i)]);
            int dest = ZEN_A(i);

            /* Check if already imported (global with same name exists as map) */
            int gidx = find_global(mod_name->chars);
            if (gidx >= 0 && is_map(globals_[gidx]))
            {
                R[dest] = globals_[gidx];
                NEXT();
            }

            /* Find lib in registry */
            const NativeLib *lib = find_lib(mod_name->chars);
            if (!lib)
            {
                /* Try loading as a .py script module */
                ObjMap *script_mod = import_script_module(mod_name->chars);
                if (script_mod)
                {
                    R[dest] = val_obj((Obj *)script_mod);
                    /* Cache as global */
                    if (gidx < 0)
                        gidx = def_global(mod_name->chars, R[dest]);
                    else
                        globals_[gidx] = R[dest];
                    remember_script_module(gidx);
                    NEXT();
                }
                /* No script of that name: a plugin, <name>.so in the working folder or a search path
                ** (what `using` and `from <name> import *` already load). */
                if (is_nil(pending_exception_) && !import_error_reported_)
                    lib = try_load_plugin(mod_name->chars);
            }
            if (!lib)
            {
                if (!is_nil(pending_exception_))
                {
                    SAVE_IP();
                    ERROR_EXIT();
                }
                if (import_error_reported_)
                {
                    import_error_reported_ = false;
                    RT_ERROR("ImportError: cannot import module '%s' (its own error is shown above)", mod_name->chars);
                }
                RT_ERROR("ModuleNotFoundError: No module named '%s'%s", mod_name->chars,
                         find_script_lib(mod_name->chars) ? " (left out of this build)" : missing_module_hint(mod_name->chars));
            }

            /* Build ObjMap: name_string → Value(native) */
            ObjMap *mod = new_map(&gc_);
            mod->is_module = true;
            /* Temporarily root it so GC doesn't collect it during construction */
            R[dest] = val_obj((Obj *)mod);

            /* Run init_fn first (may populate constants array) */
            if (lib->init_fn)
            {
                gc_pause(&gc_);
                import_module_ = as_map(R[dest]);
                lib->init_fn(this);
                import_module_ = nullptr;
                gc_resume(&gc_);
            }

            gc_pause(&gc_);
            for (int fi = 0; fi < lib->num_functions; fi++)
            {
                const char *fname = lib->functions[fi].name;
                int flen = (int)strlen(fname);
                ObjString *key = intern_string(&gc_, fname, flen, hash_string(fname, flen));
                ObjNative *nat = new_native(&gc_, lib->functions[fi].fn,
                                            lib->functions[fi].arity, key,
                                            lib->functions[fi].flags);
                map_set(&gc_, as_map(R[dest]), val_obj((Obj *)key), val_obj((Obj *)nat));
            }
            for (int ci = 0; ci < lib->num_constants; ci++)
            {
                const char *cname = lib->constants[ci].name;
                int clen = (int)strlen(cname);
                ObjString *key = intern_string(&gc_, cname, clen, hash_string(cname, clen));
                map_set(&gc_, as_map(R[dest]), val_obj((Obj *)key), lib->constants[ci].value);
            }
            gc_resume(&gc_);

            /* Cache as global with module name */
            if (gidx < 0)
                gidx = def_global(mod_name->chars, R[dest]);
            else
                globals_[gidx] = R[dest];

            NEXT();
        }

        CASE(OP_LOADNAME)
        {
            K[kFarConstantSlot] = K[ZEN_BX(*ip)];
            NEXT();
        }

#if ZEN_METERED
        op_meter:
        {
            SAVE_IP();
            if (!meter_refill())
                return;
            DISPATCH();
        }
#endif

        op_error:
        {
            if (__builtin_expect(is_nil(pending_exception_), 1))
                return;
            goto op_unwind;
        }

        op_unwind:
        {
            if (!unwind_to_handler(fiber))
            {
                if (fiber != main_fiber_)
                {
                    if (external_call_stop_depth_ < 0)
                        generator_stop_error(fiber);
                    fiber->state = FIBER_ERROR;
                }
                if (!fatal_error_ && !is_nil(pending_exception_) && !handler_in_reach())
                {
                    report_uncaught(pending_exception_);
                    pending_exception_ = val_nil_bare();
                    had_error_ = true;
                }
                return;
            }
            LOAD_STATE();
            DISPATCH();
        }

        CASE(OP_CHKDEF)
        {
            uint32_t i = *ip;
            if (__builtin_expect(is_undefined_global(R[ZEN_A(i)]), 0))
                UNDEFINED_GLOBAL_ERROR(ZEN_BX(i));
            NEXT();
        }

        CASE(OP_UNPACK)
        {
            uint32_t i = *ip;
            SAVE_IP();
            if (__builtin_expect(!zen_unpack_values(this, R[ZEN_B(i)], &R[ZEN_A(i)], ZEN_C(i), -1), 0))
                ERROR_EXIT();
            NEXT();
        }

        CASE(OP_UNPACK_STAR)
        {
            uint32_t i = *ip;
            const int64_t cfg = R[ZEN_C(i)].as.integer;
            SAVE_IP();
            if (!zen_unpack_values(this, R[ZEN_B(i)], &R[ZEN_A(i)], (int)(cfg >> 8), (int)(cfg & 0xFF)))
                ERROR_EXIT();
            NEXT();
        }

        CASE(OP_RAISE)
        {
            uint32_t i = *ip;
            SAVE_IP();
            raise_value(R[ZEN_A(i)], ZEN_B(i) != 0);
            ERROR_EXIT();
        }

        CASE(OP_COLD)
        {
            const uint32_t i = *ip;
            SAVE_IP();
            if (!cold_op(ZEN_C(i), &R[ZEN_A(i)], &R[ZEN_B(i)]))
                ERROR_EXIT();
            LOAD_STATE();
            NEXT();
        }

        CASE(OP_KWTAKE)
        {
            if (kw_extras_)
            {
                R[ZEN_A(*ip)] = val_obj((Obj *)kw_extras_);
                kw_extras_ = nullptr;
            }
            else if (frame->func->is_generator && is_map(R[ZEN_A(*ip)]))
            {
                /* make_generator put the names of the call there: the body starts long after it */
            }
            else if (ZEN_C(*ip)) /* only keyword-only parameters look at it */
                R[ZEN_A(*ip)] = val_nil();
            else
            {
                gc_pause(&gc_);
                R[ZEN_A(*ip)] = val_obj((Obj *)new_map(&gc_));
                gc_resume(&gc_);
            }
            NEXT();
        }

        /* =================================================================
        **  DISPATCH CLEANUP
        ** ================================================================= */

#ifdef ZEN_COMPUTED_GOTO
        /* Computed goto não precisa de close */
#else
        } /* switch */
    } /* for */
#endif

#undef DISPATCH
#undef CASE
#undef NEXT
#undef LOAD_STATE
#undef SAVE_IP
#undef NUM_BINOP
#undef BAD_OPERANDS
#undef BAD_NEG_OPERAND
    }

#undef ERROR_EXIT
#undef RT_ERROR
#undef ZEN_FIELD_PRESENT
#undef ZEN_INT_OR_FLOAT
#undef UNDEFINED_GLOBAL_ERROR
#undef FILL_VARARG_DEFAULTS
#undef ZEN_METER_TICK
