#ifndef ZEN_OPCODES_H
#define ZEN_OPCODES_H

/*
** opcodes.h — Todas as instruções da VM.
**
** Formato: 32 bits  [ opcode(8) | A(8) | B(8) | C(8) ]
** ou:      32 bits  [ opcode(8) | A(8) | Bx(16) ]       para constantes
** ou:      32 bits  [ opcode(8) | A(8) | sBx(16) ]      para jumps
**
** A  = registo destino
** B  = registo fonte ou índice curto
** C  = registo fonte 2
** Bx = índice 16-bit (constantes, globais)
** sBx = signed 16-bit offset (jumps)
*/

namespace zen
{

    static constexpr int kBuildStrMax = 8; /* most pieces one OP_BUILDSTR joins */
    static constexpr int kArrayLiteralInline = 8; /* a list literal up to this many items keeps them inside the list */

    enum OpCode : uint8_t
    {
        /* --- Load/Store --- */
        OP_LOADNIL,  /* R[A] = nil                              */
        OP_LOADBOOL, /* R[A] = (bool)B; se C: pc++              */
        OP_LOADK,    /* R[A] = constants[Bx]                    */
        OP_LOADI,    /* R[A] = (int)sBx                         */
        OP_MOVE,     /* R[A] = R[B]                             */

        /* --- Globals (indexados) --- */
        OP_GETGLOBAL, /* R[A] = globals[Bx]                      */
        OP_SETGLOBAL, /* globals[Bx] = R[A]                      */

        /* --- Aritmética --- */
        OP_ADD, /* R[A] = R[B] + R[C]                      */
        OP_SUB, /* R[A] = R[B] - R[C]                      */
        OP_MUL, /* R[A] = R[B] * R[C]                      */
        OP_DIV, /* R[A] = R[B] / R[C]                      */
        OP_IDIV, /* R[A] = R[B] // R[C]  (floor division)   */
        OP_MOD, /* R[A] = R[B] % R[C]                      */
        OP_POW, /* R[A] = R[B] ** R[C]                     */
        OP_NEG, /* R[A] = -R[B]                            */

        /* --- Object operator overloads (compiler-selected cold path) --- */
        OP_ADD_OBJ, /* never emitted; runs as OP_ADD (kept for numbering) */
        OP_SUB_OBJ, /* never emitted; runs as OP_SUB (kept for numbering) */
        OP_MUL_OBJ, /* never emitted; runs as OP_MUL (kept for numbering) */
        OP_DIV_OBJ, /* never emitted; runs as OP_DIV (kept for numbering) */
        OP_MOD_OBJ, /* never emitted; runs as OP_MOD (kept for numbering) */
        OP_NEG_OBJ, /* never emitted; runs as OP_NEG (kept for numbering) */
        OP_EQ_OBJ,  /* never emitted; runs as OP_EQ (kept for numbering) */
        OP_LT_OBJ,  /* `c > b`: runs as OP_LT, and says > in an error */
        OP_LE_OBJ,  /* `c >= b`: runs as OP_LE, and says >= in an error */

        /* --- Aritmética imediata (superinstruções) --- */
        OP_ADDI, /* R[A] = R[B] + (signed)C                 */
        OP_SUBI, /* R[A] = R[B] - (signed)C                 */

        /* --- Bitwise --- */
        OP_BAND, /* R[A] = R[B] & R[C]                      */
        OP_BOR,  /* R[A] = R[B] | R[C]                      */
        OP_BXOR, /* R[A] = R[B] ^ R[C]                      */
        OP_BNOT, /* R[A] = ~R[B]                            */
        OP_SHL,  /* R[A] = R[B] << R[C]                     */
        OP_SHR,  /* R[A] = R[B] >> R[C]                     */

        /* --- Comparação (result em R[A]) --- */
        OP_EQ,  /* R[A] = (R[B] == R[C])                   */
        OP_LT,  /* R[A] = (R[B] <  R[C])                   */
        OP_LE,  /* R[A] = (R[B] <= R[C])                   */
        OP_NOT, /* R[A] = !R[B]                            */
        OP_CONTAINS, /* R[A] = (R[B] in R[C])                  */
        OP_IS,  /* R[A] = (R[B] is R[C])  (identity check)    */

        /* --- Jumps --- */
        OP_JMP,      /* pc += sBx                               */
        OP_JMPIF,    /* se truthy(R[A]): pc += sBx              */
        OP_JMPIFNOT, /* se !truthy(R[A]): pc += sBx             */

        /* --- Funções --- */
        OP_CALL,       /* R[A](R[A+1]..R[A+B]) → R[A]..R[A+C-1]  */
        OP_CALLGLOBAL, /* globals[Bx(word2)](R[A+1]..+B) → R[A]..+C — 2 words */
        OP_RETURN,     /* return R[A]..R[A+B-1] (B=nresults)       */

        /* --- Closures / Upvalues --- */
        OP_CLOSURE,  /* R[A] = closure(constants[Bx])            */
        OP_GETUPVAL, /* R[A] = upvalues[B]                       */
        OP_SETUPVAL, /* upvalues[B] = R[A]                       */
        OP_CLOSE,    /* close upvalues >= R[A] (ao sair de scope)*/

        /* --- Fibers --- */
        OP_NEWFIBER, /* R[A] = Fiber.new(R[B])  (B=closure)     */
        OP_RESUME,   /* R[A] = R[B].resume(R[C])                 */
        OP_YIELD,    /* R[A] = yield R[B] (yield B, receive into A) */
        OP_AWAIT,    /* R[A] = await R[B] (resume B until done)  */

        /* --- Iteration --- */
        OP_FOR_ITER, /* R[A] = next(R[B]); if done pc += sBx (2-word) */

        /* --- Objects --- */
        OP_NEWARRAY,  /* R[A] = []; B > 0: room for B values inside the list (a literal of B items) */
        OP_NEWMAP,    /* R[A] = {}                               */
        OP_NEWSET,    /* R[A] = set()                            */
        OP_NEWBUFFER, /* R[A] = TypedArray(R[B]); C=BufferType   */
        OP_APPEND,    /* R[A].push(R[B])                         */
        OP_SETADD,    /* R[A].add(R[B])  (set add)               */
        OP_GETFIELD, /* R[A] = R[B].constants[C]  (field name)  */
        OP_SETFIELD, /* R[A].constants[B] = R[C]                */
        OP_GETFIELD_IDX, /* R[A] = R[B].fields[C]  (direct index, O(1)) */
        OP_SETFIELD_IDX, /* R[A].fields[B] = R[C]  (direct index, O(1)) */
        OP_GETINDEX,  /* R[A] = R[B][R[C]]                       */
        OP_SETINDEX,  /* R[A][R[B]] = R[C]                       */
        OP_DELINDEX,  /* del R[A][R[B]]                           */
        OP_GETSLICE,  /* R[A] = R[B][R[C]:R[C+1]:R[C+2]]        */
        OP_INVOKE,   /* R[A].method(R[A+1]..R[A+B]) → R[A]; C=name_idx (2-word: word2=name_ki) */
        OP_INVOKE_VT, /* R[A].vtable[C](R[A+1]..R[A+B]) → R[A]; single-word, O(1) */
        OP_SUPER_INVOKE, /* like OP_INVOKE but dispatches on parent class vtable (2-word) */

        /* --- Classes --- */
        OP_NEWCLASS,    /* R[A] = new class (nome em constants[B]) */
        OP_NEWINSTANCE, /* R[A] = klass.new()                      */
        OP_GETMETHOD,   /* R[A] = R[B]:method(constants[C])        */
        OP_CLASSFIELD,  /* as_class(R[A]).field_names[B] = K[C]    */

        /* --- Misc --- */
        OP_BUILDSTR, /* R[A] = text of R[B .. B+C-1], each a str or an int (f-strings) */
        OP_STRADD,   /* R[A] = R[A] + R[B]  (in-place append)  */
        OP_FSTRJMP,  /* runs the next word (a jump past the conversion call) if R[A] is an int, or a str and B == 0; else skips it */
        OP_TOSTRING_OBJ, /* R[A] = R[B].__str__()                */
        OP_LEN,      /* R[A] = #R[B]; C=1: tolerant (comprehension bound: nil/no length -> 0 instead of erroring) */
        OP_PRINT,    /* print R[A]; B=1 → newline               */

        /* --- Fused comparison + jump (2-word) --- */
        OP_LTJMPIFNOT, /* if !(R[B] < R[C]): pc += sBx(next_word)  */
        OP_LEJMPIFNOT, /* if !(R[B] <= R[C]): pc += sBx(next_word) */

        /* --- Numeric for loop (superinstruction) --- */
        OP_FORPREP, /* range(R[A],R[A+1],R[A+2]) → count in R[A+1], R[A+3]=R[A]; empty: pc+=sBx */
        OP_FORLOOP, /* if --R[A+1]>0: R[A]+=R[A+2]; R[A+3]=R[A]; pc+=sBx (loop)  */

        /* --- Fused field+arith (2-word superinstructions) --- */
        OP_GETFIELD_MUL, /* word1: R[A]=R[B].fields[C]; word2: R[A]=R[B]*R[C] */
        OP_GETFIELD_SUB, /* word1: R[A]=R[B].fields[C]; word2: R[A]=R[B]-R[C] */

        /* --- Iteration (foreach) --- */
        OP_ITER_ELEM, /* R[A] = iter_elem(R[B], R[C]) — ordinal access for foreach */

        /* --- Eval --- */
        OP_EVAL, /* compile+run string R[B]; result → R[A]  */

        /* --- Assert --- */
        OP_ASSERT, /* if !truthy(R[A]): AssertionError(R[B])   */

        OP_HALT,

        /* --- Modules --- */
        OP_IMPORT,     /* R[A] = import(constants[Bx]); module as ObjMap */

        /* as_class(R[A]).field_defaults[B] = K[C] — the value a class body
        ** assignment gave a field, copied into every new instance. Added
        ** last on purpose: the opcode numbering is part of the bytecode
        ** format, so existing ones must keep their values. */
        OP_CLASSFIELDDEF,
        /* The augmented-assignment pair for globals: g += expr compiles to
        ** GETGLOBAL_AUG r / <rhs> / ADD r,r,rhs / SETGLOBAL_AUG r. Neither
        ** marks OBJ_FLAG_SHARED, so a global string accumulator stays
        ** unshared and ADD's in-place append applies — the difference
        ** between O(n) and O(n²) for `s += "x"` at top level. Sound because
        ** every OTHER route a global takes into a register or slot does
        ** mark: plain GETGLOBAL, SETGLOBAL, call arguments, yields, pushes.
        ** An unshared global string therefore has exactly one holder — the
        ** slot this pair reads and rewrites. */
        OP_GETGLOBAL_AUG,
        OP_SETGLOBAL_AUG,

        /* --- Reified generics: f<T,U>(args) / obj.m<T>(args) ---
        ** Type args and value args are counted separately (unlike the old
        ** f<T>(x) == f(T,x) sugar). Registers are still contiguous, no
        ** allocation: [T0,T1,...,arg0,arg1,...] right after the callee
        ** (or after 'self' for a method). See ObjFunc::generic_arity. */
        OP_CALL_GENERIC,   /* word1: R[A](gT..gT+B2-1 | args..) ABC=base,nargs,nresults (2-word)
                            ** word2: ngeneric (16-bit, low half) — generic arg count */
        OP_INVOKE_GENERIC, /* like OP_INVOKE, plus a 3rd word carrying ngeneric (3-word) */

        /* as_class(R[A]).flatten_vtable_from_parent() — copies every nil
        ** slot in R[A]'s vtable from its parent's vtable (recursively
        ** already-flattened, since a class always compiles/runs before its
        ** subclasses), so OP_INVOKE's vtable lookup finds an inherited,
        ** non-overridden method in O(1) instead of walking the parent
        ** chain. Emitted once, right after a script class body finishes
        ** (after every OP_SETFIELD that could have added a method) — see
        ** ClassBuilder::end()'s "Flatten parent vtable" in vm.cpp for the
        ** equivalent native-class path this mirrors. No-op if R[A] has no
        ** parent or the parent's vtable is empty. */
        OP_CLASSFLATTEN,

        /* Marks a completed class immutable. Emitted once at the end of a
        ** script class body; ClassBuilder::end() does the native equivalent. */
        OP_CLASSSEAL,

        /* Fully static script-method call. The compiler emits it only for
        ** an explicitly typed receiver with an exact, non-generic arity. */
        OP_INVOKE_VT_FAST,

        /* Five-word movement update fusion. The following four words retain
        ** the original GETFIELD_MUL/MUL/ADD/SETFIELD_IDX sequence so the VM
        ** can deopt without changing language semantics. */
        OP_FIELD_MULADD,

        /* --- Compare-with-immediate branches (2-word: sBx in the next word)
        ** if !(R[B] <op> C), C a signed 8-bit literal — the `i < 10`,
        ** `hp <= 0`, `n > 2` shape of loop bounds and guards, without a
        ** LOADI per test. Operand types behave exactly as in LTJMPIFNOT
        ** with the literal in a register (numbers, strings, __lt__/__le__). */
        OP_LTIJMPIFNOT, /* if !(R[B] <  C): pc += sBx(next word) */
        OP_LEIJMPIFNOT, /* if !(R[B] <= C)                        */
        OP_GTIJMPIFNOT, /* if !(R[B] >  C), i.e. !(C <  R[B])     */
        OP_GEIJMPIFNOT, /* if !(R[B] >= C), i.e. !(C <= R[B])     */

        /* --- Branches on None (1-word, A + sBx) ---
        ** `if x is None:` / `if x == None:` and their negations branch on
        ** R[A] directly instead of LOADNIL + EQ/IS + JMPIFNOT. The EQ pair
        ** still honours a class's __eq__; the IS pair is pure identity. */
        OP_JMPIFNIL,    /* if R[A] is None:      pc += sBx  (`x is not None:`) */
        OP_JMPIFNOTNIL, /* if R[A] is not None:  pc += sBx  (`x is None:`)     */
        OP_JMPIFEQNIL,  /* if R[A] == None:      pc += sBx  (`x != None:`)     */
        OP_JMPIFNEQNIL, /* if R[A] != None:      pc += sBx  (`x == None:`)     */

        /* --- for-each step at the bottom of the loop (2-word) ---
        ** word1: A = loop variable, B = iterable (R[B+1] is the cursor);
        ** word2: signed offset back to the body. If R[B] has a next element
        ** it goes to R[A] and pc += offset; otherwise fall through. The loop
        ** is entered by a JMP to this instruction, so one dispatch per
        ** iteration replaces FOR_ITER + JMP. */
        OP_FOR_NEXT,

        /* --- Checked direct field access (2-word) ---
        ** For a receiver whose class the compiler knows statically but
        ** cannot vouch for (an annotated parameter, an inferred local, an
        ** Array[T] element): word1 carries the field index, word2 is the
        ** ordinary by-name GETFIELD/SETFIELD. If the instance's class has
        ** that very field name at that index the access is O(1) and word2
        ** is skipped; otherwise word2 runs as it always would. */
        OP_GETFIELD_IDXC, /* word1: R[A] = R[B].fields[C] if names match; word2: GETFIELD A,B,name */
        OP_SETFIELD_IDXC, /* word1: R[A].fields[B] = R[C] if names match; word2: SETFIELD A,name,C */

        /* Equality against an 8-bit literal, fused with the branch (2-word,
        ** like LTIJMPIFNOT): `if x == 0:` / `if n != 1:`. Same operand
        ** semantics as EQ with the literal in a register (int/float
        ** cross-type equality, __eq__ on instances). */
        OP_EQIJMPIFNOT, /* if !(R[B] == C): pc += sBx(next word) */
        OP_NEIJMPIFNOT, /* if !(R[B] != C): pc += sBx(next word) */

        /* Method call whose receiver is a local variable (`b.m()`,
        ** `self.m()`): the VM copies R[C] into R[A] itself instead of a
        ** separate MOVE. Word 2 as in OP_INVOKE / OP_INVOKE_VT; the result
        ** count is always 1 (multi-assign keeps the two-instruction form). */
        OP_INVOKE_R,    /* R[A] = R[C]; R[A] = R[A].method(R[A+1]..R[A+B]) (2-word) */
        OP_INVOKE_VT_R, /* same, trying the vtable slot first like OP_INVOKE_VT (2-word) */

        /* Register-register equality fused with the branch (2-word, like
        ** LTJMPIFNOT): `if cur == goal:` / `while a != b:`. Same operand
        ** semantics as OP_EQ (deep equality, __eq__ on instances). */
        OP_EQJMPIFNOT, /* if !(R[B] == R[C]): pc += sBx(next word) */
        OP_NEJMPIFNOT, /* if !(R[B] != R[C]): pc += sBx(next word) */

        /* `return` with no value and the implicit end of a function:
        ** LOADNIL R[0] + RETURN R[0] as one dispatch (R[0] is dead here). */
        OP_NEXT,     /* R[A] = next(R[B]) — advance a generator/fiber one step */
        OP_RETURNNIL,
        /* A class body field whose name or default sits past constant 255,
        ** where OP_CLASSFIELD / OP_CLASSFIELDDEF cannot reach (8-bit C): the
        ** compiler first loads the constant into R[C] with OP_LOADK. Added
        ** after OP_RETURNNIL so no existing opcode changes its number. */
        OP_CLASSFIELD_R,    /* as_class(R[A]).field_names[B] = as_string(R[C]) */
        OP_CLASSFIELDDEF_R, /* as_class(R[A]).field_defaults[B] = R[C] */
        /* An 8-bit operand cannot name a constant past 255, so a function that
        ** big keeps constant 255 free (kFarConstantSlot) and copies the name
        ** there right before the instruction that reads it. The by-name
        ** handlers stay exactly as they are; code under 256 constants never
        ** runs this. */
        OP_LOADNAME, /* constants[255] = constants[Bx]. */

        /* R[A] = the keyword arguments this call did not match to a named
        ** parameter (a fresh {} when there were none). Opens every function
        ** declared with **kw; bind_keyword_args() leaves the map in the VM. */
        OP_KWTAKE,

        /* raise R[A]: an exception instance, or an exception class (instantiated
        ** without arguments). B=1 re-raises a caught exception: its traceback is
        ** kept. The handlers are not code but a table (ObjFunc::handlers): an
        ** error looks its frame's ranges up, so a try costs nothing until
        ** something is raised. */
        OP_RAISE,

        /* NameError if R[A], just read from globals[Bx], is a global nobody has defined. Only a
        ** compile with set_strict(true) or set_sandbox(true) emits it. */
        OP_CHKDEF,

        /* R[A..A+C-1] = the items of the iterable R[B] (`a, b = seq`). ValueError
        ** when the count differs, TypeError when R[B] is not iterable. */
        OP_UNPACK,

        /* The same with one starred target: R[C] holds count*256 + star index. The
        ** starred slot gets a list of the items between. */
        OP_UNPACK_STAR,

        /* OP_INVOKE with C = nresults >= 2 (`a, b = obj.m()`), two words like
        ** OP_INVOKE. Only the compiler's multi-assign patch emits it, in place
        ** of OP_INVOKE: a builtin method's one result is unpacked at the end
        ** of this opcode, so the plain OP_INVOKE has no such test.
        ** OP_INVOKE_VT stays as it is and sends a receiver that is not an
        ** instance to the same unpacking. */
        OP_INVOKE_N,

        /* R[A] = iter(R[B]): VM::iter_of. An opcode and not a native because a
        ** native takes a global slot, and the slots of a .zbc file are numbered. */
        OP_ITER,

        /* R[A] = R[B] += R[C]. OP_ADD's handler: only a list on the left tells
        ** them apart, it is extended in place. */
        OP_ADD_AUG,

        /* Arithmetic with a constant operand (2-word). word1: A = result, B = the other operand,
        ** C = an int8 literal (the I forms) or a constant index (K). word2 is the ordinary
        ** instruction, reading the constant from a temporary register. Numbers are computed by
        ** word1, which skips word2; for anything else word1 puts the constant in that register
        ** and word2 runs, with its errors, dunders and string rules. MODI/IDIVI literals and
        ** MODK/IDIVK/DIVK constants are never 0 (nor -1 for MOD and IDIV ints). */
        OP_MULI,
        OP_MODI,
        OP_IDIVI,
        OP_ADDK,
        OP_SUBK,
        OP_MULK,
        OP_MODK,
        OP_IDIVK,
        OP_DIVK,
        OP_RSUBK, /* R[A] = K[C] - R[B] */
        OP_DELFIELD, /* del R[A].K[Bx] */
        /* Ahead of an OP_INVOKE / OP_INVOKE_R (A, B as in it; C = the receiver's register): when R[C] holds a module (`math.sqrt(x)`) and the
        ** name is a native function, call it here and skip the OP_INVOKE; else run that OP_INVOKE. */
        OP_CALLMOD,
        /* The compare-with-immediate branches for a number constant K[C] (C <= 255): 2 words, the second the jump. */
        OP_LTKJMPIFNOT, /* if !(R[B] <  K[C]) */
        OP_LEKJMPIFNOT, /* if !(R[B] <= K[C]) */
        OP_GTKJMPIFNOT, /* if !(R[B] >  K[C]) */
        OP_GEKJMPIFNOT, /* if !(R[B] >= K[C]) */
        /* `-=`, `&=`, `|=`, `^=`: the handlers of OP_SUB, OP_BAND, OP_BOR, OP_BXOR. Only a set on the left tells
        ** them apart, it is changed in place and stays the value of R[A]. */
        OP_SUB_AUG,
        OP_BAND_AUG,
        OP_BOR_AUG,
        OP_BXOR_AUG,
        /* The step of `for ... in zip(...)` / `enumerate(...)`: 2 words, the second the back offset. B: the first of
        ** 3n slots (n sources, n positions, n items), C: n | ZIP_COUNTS | ZIP_SPREAD, A: the pair, or with ZIP_SPREAD
        ** the first of n names. The arguments are stepped as the loop runs, so a list the body changes is seen. */
        OP_ZIPNEXT,
        /* `*=`, `/=`, `//=`, `%=`, `**=`, `<<=`, `>>=`, `x += 7` and `x -= 7`: the handlers of the plain operators. Only
        ** an instance on the left tells them apart: its __imul__ and friends are asked before __mul__. */
        OP_MUL_AUG,
        OP_DIV_AUG,
        OP_IDIV_AUG,
        OP_MOD_AUG,
        OP_POW_AUG,
        OP_SHL_AUG,
        OP_SHR_AUG,
        OP_ADDI_AUG,
        OP_SUBI_AUG,
        /* One opcode for the rare work that needs the VM but no speed: C is a ColdOp, A and B its registers. */
        OP_COLD,
        OP_NEWTUPLE, /* OP_NEWARRAY for a tuple */
        /* After `parent.f.x = v` and `parent[k].x = v`: the value `parent.f` gave goes back to it, for the values that are
        ** copies (a Vec). The handlers of OP_SETFIELD and OP_SETINDEX, whose failure branches tell them apart: a property
        ** without a setter or a __setitem__ is not asked to store an object back. */
        OP_SETFIELD_BACK,
        OP_SETINDEX_BACK,
        OP_LAST = OP_SETINDEX_BACK, /* s_opnames (debug.cpp) and dispatch_table (vm_execute.inl) are sized
                            ** against this one and static_assert on it. Add new opcodes above,
                            ** and their entry to both tables. */
    };

    /* What OP_COLD does (VM::cold_op). The numbers are saved in .zbc files: add at the end. */
    enum ColdOp
    {
        COLD_INIT_RETURN, /* `return R[A]` in an __init__: only None may be returned */
        COLD_EXTEND,      /* list R[A] takes the items of the iterable R[B] */
        COLD_SET_UPDATE,  /* set R[A] takes the items of the iterable R[B] */
        COLD_MAP_UPDATE,  /* dict R[A] takes the pairs of the mapping R[B] */
        COLD_SET_SLICE,   /* R[A][R[B]:R[B+1]:R[B+2]] = R[B+3] */
        COLD_DEL_SLICE,   /* del R[A][R[B]:R[B+1]:R[B+2]] */
        COLD_PROP_GET,    /* class R[A]: R[B+1] is the getter of the property named R[B] */
        COLD_PROP_SET,    /* class R[A]: R[B+1] is the setter of the property named R[B] */
        COLD_FREE_METHOD, /* R[B] = what a decorator returned, as a method: the receiver is its first argument */
        COLD_FREE_STATIC, /* the same under @staticmethod: no receiver */
        COLD_FREE_CLASSMETHOD, /* the same under @classmethod: the class first */
        COLD_DELEGATE,    /* yield from: one step of the iterable R[B] (position R[B+1], value sent R[B+2]) into R[B+3];
                          ** R[A] = whether there was one, and if not R[B+3] is what the generator returned */
        COLD_KW_TAKE,     /* a keyword-only parameter: R[A] = the entry R[B] of the dict (or None) R[B+2], which loses it;
                          ** without one, the default R[B+1] */
        COLD_KW_NEED,     /* the same for one without a default: a TypeError when it is not there */
        COLD_KW_END,      /* the dict (or None) R[B] must have no entry left: a keyword no parameter has */
        COLD_SUPER_GET,   /* R[A] = super().name: R[A] is self, R[B] the parent class, R[B+1] the name */
        COLD_MATMUL,      /* R[A] = R[B] @ R[B+1]: __matmul__, then __rmatmul__ */
        COLD_UNBOUND,     /* UnboundLocalError: the local named R[B] has no value */
        COLD_METHOD,      /* R[A] = the method named R[B] of the class R[A], as the class keeps it */
        COLD_UNSET,       /* R[A] = no value yet: a local a nested function reads and that is assigned further down */
        COLD_NEED_LOCAL,  /* UnboundLocalError when R[A] has no value yet; R[B] is its name */
        COLD_NEED_FREE,   /* the same for a variable of a function around: NameError */
        COLD_ABSTRACT,    /* the method R[A] is under @abstractmethod */
        COLD_CLASS_DOC,   /* the class R[A] begins with the string R[B] */
        COLD_EXC_INFO,    /* R[A], R[A+1], R[A+2] = the class of the exception R[B], itself, its trace: what __exit__ gets */
        COLD_MATCH_SEQ,   /* R[A] = R[B] is a list of R[A] items (of -R[A] - 1 or more when R[A] < 0) */
        COLD_MATCH_MAP,   /* R[A] = R[B] is a dict */
        COLD_MATCH_REST,  /* R[A] = a copy of the dict R[B] */
        COLD_MATCH_CLASS, /* R[A] = isinstance(R[B], R[A]) */
        COLD_MATCH_ATTR,  /* R[A], R[A+1] = what the class R[A] calls R[A+1] (a name, or a position) in R[B], was it there */
        COLD_CLASS_SHARE, /* the class variable R[B] (a name) of the class R[A] belongs to the class: ObjClass::shared */
        COLD_VARS_UPDATE, /* R[A].__dict__.update(R[B]) */
        COLD_VARS_SET,    /* R[A].__dict__[R[B]] = R[B+1] */
        COLD_CAUSE,       /* R[A].__cause__ = R[B], for `raise R[A] from R[B]` */
        COLD_MAKE_SLICE,  /* R[A] = slice(R[B], R[B+1], R[B+2]), for m[:, 1:] */
        COLD_BY_ANNOTATION, /* R[A] = R[B] is the register() of a singledispatch */
        COLD_DROP_ITER,   /* a loop over R[A] is left early: a generator that only the loop holds is closed */
        COLD_POS,         /* R[A] = +R[B] */
        COLD_IMPORT_OUTER, /* import a.b.c, before the module itself: the packages around R[B] (the dotted name) run */
        COLD_IMPORT_LINK, /* R[A] is the module a.b.c: each package gets the next name as an attribute, R[A] = a */
        COLD_IMPORT_FROM, /* `from pk import x`: R[B] is "pk.x"; when pk has no x, the module pk.x runs and becomes one (R[A] is lost) */
        COLD_FILE,        /* R[A] = __file__, from the root on: R[B] is the path the file was read by */
        COLD_COUNT
    };

    enum ZipFlags
    {
        ZIP_COUNT_MASK = 0x0F,
        ZIP_COUNTS = 0x10, /* enumerate: slot 0 holds the count, not a source */
        ZIP_SPREAD = 0x20, /* the items go to n consecutive registers, no pair is built */
    };

/* Encode/Decode — ABC format */
#define ZEN_ENCODE(op, a, b, c) ((uint32_t)((op) << 24) | ((a) << 16) | ((b) << 8) | (c))
#define ZEN_OP(i) ((uint8_t)(((i) >> 24) & 0xFF))
#define ZEN_A(i) ((uint8_t)(((i) >> 16) & 0xFF))
#define ZEN_B(i) ((uint8_t)(((i) >> 8) & 0xFF))
#define ZEN_C(i) ((uint8_t)((i) & 0xFF))

/* Encode/Decode — ABx format (16-bit unsigned operand) */
#define ZEN_ENCODE_BX(op, a, bx) ((uint32_t)((op) << 24) | ((a) << 16) | ((bx) & 0xFFFF))
#define ZEN_BX(i) ((uint16_t)((i) & 0xFFFF))

/* Encode/Decode — AsBx format (16-bit signed offset) */
#define ZEN_ENCODE_SBX(op, a, sbx) ((uint32_t)((op) << 24) | ((a) << 16) | (((sbx) + 32768) & 0xFFFF))
#define ZEN_SBX(i) ((int)((int)((i) & 0xFFFF) - 32768))

} /* namespace zen */

#endif /* ZEN_OPCODES_H */
