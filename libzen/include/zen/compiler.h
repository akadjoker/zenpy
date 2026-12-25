#ifndef ZEN_COMPILER_H
#define ZEN_COMPILER_H

#include "lexer.h"
#include "emitter.h"
#include "object.h"
#include "vm.h"
#include <cstdlib>

namespace zen
{

    /* =========================================================
    ** Compiler — Single-pass, recursive descent, register-based.
    **
    ** Philosophy:
    **   - ALL name resolution happens at compile time
    **   - Locals → register index (zero-cost at runtime)
    **   - Globals → global table index (OP_GETGLOBAL/OP_SETGLOBAL with Bx)
    **   - Upvalues → upvalue array index (OP_GETUPVAL/OP_SETUPVAL)
    **   - Fields → field index when class is known (OP_GETFIELD_IDX)
    **   - Methods → vtable slot (OP_INVOKE_VT, O(1) dispatch)
    **   - Constants → pool index (OP_LOADK with Bx)
    **
    ** The VM does ZERO string lookups at runtime.
    **
    ** Structure:
    **   compile() → top-level, produces ObjFunc* (the script body)
    **   declaration() → def, class, or statement
    **   statement() → if/while/for/return/break/continue/pass/print/expr
    **   expression() → Pratt parser with precedence climbing
    **
    ** Blocks: COLON + INDENT ... DEDENT (Python style)
    ** ========================================================= */

    /* =========================================================
    ** Operator precedence levels (low to high, Python order)
    ** ========================================================= */

    enum Precedence
    {
        PREC_NONE = 0,
        PREC_STATEMENT,     /* a whole statement: may assign and augment */
        PREC_ASSIGNMENT,    /* the right-hand side of `=`: may assign again (a = b = 0) */
        PREC_TERNARY,       /* x if cond else y */
        PREC_OR,            /* or */
        PREC_AND,           /* and */
        PREC_NOT,           /* not (unary) */
        PREC_COMPARISON,    /* == != < > <= >= is in */
        PREC_BITOR,         /* | */
        PREC_BITXOR,        /* ^ */
        PREC_BITAND,        /* & */
        PREC_SHIFT,         /* << >> */
        PREC_TERM,          /* + - */
        PREC_FACTOR,        /* * / % // */
        PREC_UNARY,         /* - ~ not */
        PREC_POWER,         /* ** */
        PREC_CALL,          /* () [] . */
        PREC_PRIMARY,
    };

    enum AssignLevel
    {
        kNoAssign,
        kChainAssign,    /* `=` only */
        kStatementAssign /* `=` and `+=` and friends */
    };

    /* `a > b` is `b < a` in the bytecode, under an opcode of its own. */
    inline bool is_greater_opcode(OpCode op) { return op == OP_LT_OBJ || op == OP_LE_OBJ; }
    inline OpCode order_opcode(OpCode op) { return op == OP_LT_OBJ ? OP_LT : op == OP_LE_OBJ ? OP_LE : op; }

    static const char *const kNoAssignHere = "'=' cannot assign here (use '==' to compare).";

    /* Maximum constants/locals/upvalues per function */
    static const int kMaxLocals = 200;
    static const int kMaxUpvalues = 200;
    static const int kMaxRegisters = 250;

    /* =========================================================
    ** Local variable (compile-time only, not stored at runtime)
    ** ========================================================= */

    /* A local as debuggers see it, gathered while its function compiles. */
    struct LocVarRecord
    {
        Token name;
        int reg;
        int start_pc;
        int end_pc; /* -1 while still in scope */
    };

    struct Local
    {
        Token name;
        int record = -1; /* its LocVarRecord */
        int depth;      /* scope depth (0 = function body) */
        int reg;        /* which register holds this local */
        bool captured;  /* true if captured by a closure */
        bool is_const;  /* true if declared with 'const' */
        bool late = false;  /* declared before its first assignment, for a nested function (declare_late_locals) */
        bool unset = false; /* late, and no assignment to it was compiled yet */
        /* Type hint: `param: TypeName` — used for OP_GETFIELD_IDX */
        bool has_type_hint;
        Token type_hint; /* type name token (if has_type_hint) */
        /* The hint came from `name = ClassName(...)` rather than from an
        ** annotation: any other assignment drops it again, and the value
        ** is an instance of exactly ClassName, never of a subclass. */
        bool type_inferred;
        bool type_exact;
        /* `Array[Type]`: the array itself remains dynamic, but an indexed
        ** element has this statically declared class. */
        bool has_array_element_type;
        Token array_element_type;
    };

    /* =========================================================
    ** Upvalue descriptor (compile-time, copied to ObjFunc)
    ** ========================================================= */

    struct Upvalue
    {
        int index;      /* local reg in parent, or upvalue index in grandparent */
        bool is_local;  /* true = from parent's locals, false = from parent's upvalues */
    };

    /* =========================================================
    ** Loop tracking (for break/continue)
    ** ========================================================= */

    struct LoopInfo
    {
        int start_offset;   /* bytecode offset of loop condition */
        int scope_depth;    /* scope depth at loop entry */
        int breaks[64];     /* patch offsets for break jumps */
        int break_count;
        int drop_reg; /* the iterable, made by a call: leaving the loop early closes a generator (COLD_DROP_ITER). -1: not one */
        /* A numeric for's step instruction sits after the body, so its
        ** `continue` is a forward jump patched once the body is done. */
        bool continue_forward;
        bool scoped; /* a `for`: its variables are a scope of their own */
        int continues[64];
        int continue_count;
    };

    /* =========================================================
    ** Call signature registry (compile-time only)
    **
    ** A pre-scan of the source records the parameter names of every
    ** top-level `def` and of every method, so a call site can rewrite
    **     f(a, b, flag=True)
    ** into the plain positional call the VM already knows how to run.
    ** Nothing here survives compilation: no bytecode, no ObjFunc field,
    ** no branch in the dispatch loop.
    ** ========================================================= */

    static const int kMaxCallArgs = 63; /* bits 0x40 and 0x80 of the count are flags */
    static const int kMaxSigParams = 64; /* the fill mask is a uint64_t */

    struct SigParam
    {
        const char *name;    /* points into the source buffer */
        int32_t name_len;
        bool has_default;
        bool default_negate; /* the literal was written as -N */
        bool default_dynamic; /* not a literal: the callee evaluates it (see Compiler::param_default) */
        Token default_tok;   /* the literal itself, valid if has_default */
    };

    struct FuncSig
    {
        const char *owner; /* class name, nullptr for a free function */
        int32_t owner_len;
        const char *name;
        int32_t name_len;
        int32_t param_start; /* first slot in the shared parameter pool */
        int32_t param_count;   /* VALUE params only — does NOT include generic_count */
        int32_t generic_count; /* type params declared as def f<T,U>(...): 2. 0 = not generic. */
        bool takes_keywords; /* false for *args, overloads, oversized lists */
        /* The method hands back its receiver: declared `-> Self` (or
        ** `-> OwnClass`), or every `return` in its body is `return self`
        ** and so is the body's final statement. Lets `a.m().n()` keep the
        ** receiver's static class across the chain. */
        bool returns_self;
        uint8_t decorated; /* kSigStatic... */
    };

    /* What stands over a def, as the pre-scan sees it. Behind a decorator of the program the name holds whatever that
    ** decorator returned, so nothing about the parameters is known at the call. */
    enum : uint8_t { kSigStatic = 1, kSigClassMethod = 2, kSigDecorator = 4, kSigProperty = 8 };

    /* Class → parent, so `self.method()` can find a method the class
    ** inherited rather than declared. */
    struct SigClass
    {
        const char *name;
        int32_t name_len;
        const char *parent; /* nullptr if the class has no base */
        int32_t parent_len;
    };

    /* =========================================================
    ** CompilerState — one per function being compiled.
    ** Forms a linked list (parent) for nested functions.
    ** ========================================================= */

    struct CompilerState
    {
        CompilerState *parent;      /* enclosing function (NULL for script) */
        ObjFunc *function;          /* function being built */
        Emitter emitter;            /* bytecode emitter */

        /* Locals */
        Local locals[kMaxLocals];
        int local_count;
        int scope_depth;
        LocVarRecord *locvar_records = nullptr;
        bool reads_doc = false; /* the next block is the body of the function */
        int doc = 0;            /* ObjFunc::doc */
        int locvar_record_count = 0;
        int locvar_record_capacity = 0;

        /* Registers */
        int next_reg;               /* next free register */
        int max_reg;                /* high-water mark */
        /* Inside a loop max_reg counts from the entry of the outermost one; this keeps the
        ** mark from before it (see enter_loop_regs). */
        int max_reg_before_loop = 0;
        /* Registers kept for the names the outermost loop, try or with being compiled assigns,
        ** below every temporary and handler close_reg of it (see reserve_region_locals). */
        static const int kMaxReserved = 128;
        struct Reserved { Token name; int reg; };
        Reserved reserved[kMaxReserved];
        int reserved_count = 0;
        int reserve_depth = 0; /* loops, trys and withs around the code now compiled */
        int try_body_depth = 0; /* try bodies around the code now compiled */

        struct UnsureReads /* where they are in the source: see Compiler::FlowScan. Plain, as hosts read this file without ct */
        {
            const char **at = nullptr;
            int count = 0;
            UnsureReads() = default;
            UnsureReads(const UnsureReads &) = delete;
            UnsureReads &operator=(const UnsureReads &) = delete;
            ~UnsureReads() { free(at); }
        } unsure_reads;

        /* Upvalues */
        Upvalue upvalues[kMaxUpvalues];
        int upvalue_count;

        /* Loops (nested) */
        static const int kMaxLoopNest = 16;
        LoopInfo loops[kMaxLoopNest];
        int loop_depth;

        /* Global declarations: names marked with `global name` */
        static const int kMaxGlobals = 64;
        Token globals[kMaxGlobals];
        int global_count;

        /* try statements: the rows of ObjFunc::handlers, filled as each try closes
        ** (an inner try closes before the one around it, which is the order the VM reads them). */
        struct HandlerRec { int start, end, target, exc_reg, close_reg; };
        HandlerRec *handlers = nullptr;
        int handler_count = 0;
        int handler_capacity = 0;

        /* The try/finally statements being compiled around the code now emitted. A return,
        ** break or continue that leaves one stores what it wants done in act_reg (2 return,
        ** 3 break, 4 continue; 0 normal end, 1 exception in val_reg) and jumps to the finally
        ** body, which ends by carrying the action out. */
        struct FinallyCtx
        {
            int act_reg;
            int val_reg;
            int loop_depth;
            int jumps[64];
            int jump_count;
            bool saw_return, saw_break, saw_continue;
        };
        static const int kMaxFinally = 8;
        FinallyCtx finallies[kMaxFinally];
        int finally_depth = 0;
        /* The exception registers of the except clauses being compiled: a bare `raise` re-raises the innermost. */
        int except_regs[16];
        int except_depth = 0;

        /* Flags */
        bool is_method;             /* inside a class method? (self in reg 0) */
        bool eval_mode;             /* top-level: last expression becomes return value */
        bool had_eval_return;       /* expression_statement emitted a return in eval mode */
        bool is_generator;          /* function contains yield → mark as generator */
        bool calls_super_init = false; /* the body has super().__init__(...) */
        bool is_init = false; /* the body of __init__: every return gives self, and `return x` is a TypeError */
        bool receiver_not_self = false; /* @staticmethod/@classmethod: R0 is not an instance of the class */
        /* For the error that names the function: its name ("Class.method", "<lambda>",
        ** null at the top level of a file) and the line where its def starts. */
        const char *fn_name = nullptr;
        int start_line = 0;
        /* Names a function nested in this one read as globals because this function had not
        ** declared them yet. If a local of that name appears afterwards, the nested function
        ** was compiled against the wrong variable (Python would make it a closure over the
        ** local): add_local() reports it. */
        struct FreeRef
        {
            const CompilerState *origin; /* the function whose body read the name */
            char name[64]; /* a copy: the token's text may be a buffer that is gone by the time it is compared */
            int name_len;
            int line;
            char fn[48];
        };
        static const int kMaxFreeRefs = 24;
        FreeRef free_refs[kMaxFreeRefs];
        int free_ref_off[kMaxFreeRefs]; /* where in this function's code each was noted (see Emitter::watch_notes) */
        int free_ref_count = 0;
        /* Names this function bound itself that no local holds (an import binds a global): not reported. */
        static const int kMaxOwnNames = 16;
        char own_name[kMaxOwnNames][48];
        int own_len[kMaxOwnNames];
        int own_count = 0;
    };

    /* =========================================================
    ** Compiler class
    ** ========================================================= */

    class Compiler
    {
    public:
        Compiler() = default;
        ~Compiler();
        Compiler(const Compiler &) = delete;
        Compiler &operator=(const Compiler &) = delete;

        /* The host owns one keep of the returned function: it lives until the VM
        ** dies or the host calls VM::release_function, after it is done running it. */
        ObjFunc *compile(GC *gc, VM *vm, const char *source, const char *filename);
        /* A buffer of `length` bytes, terminator not needed. A NUL byte inside it is a compile
        ** error; the overload above stops at the first one, as any C string. */
        ObjFunc *compile(GC *gc, VM *vm, const char *source, size_t length, const char *filename);
        /* Each file's top-level variables its own. A name assigned at module
        ** level (in an if, a loop or not) or declared global in one of its
        ** functions becomes the global "<filename>:<name>", so two scripts
        ** with a `count` each keep their own; what the file does not assign
        ** (builtins, the host's natives) and what it binds with def, class,
        ** record, enum or import stays shared. Only compile() and the
        ** instructions' global indices change: the VM and the bytecode format
        ** are the same. Off by default. */
        void set_private_globals(bool on) { private_globals_ = on; }
        /* A module that is imported: as set_private_globals, but every name
        ** its top level binds is its own, def, class, record, enum and
        ** import included, as in a Python module. */
        void set_module_namespace(bool on)
        {
            module_namespace_ = on;
            private_globals_ = on;
        }
        /* For eval: the names file has of its own ("<file>:<name>") are found before the shared ones. */
        void set_eval_file(const char *file) { eval_file_ = file; }
        /* The dotted name an import gives the file, for `from . import x`. It must live as long as the compile. */
        void set_module_name(const char *name) { module_name_ = name; }
    private:
        friend class VM;
        /* compile() without keeping the result: for eval and import, which root
        ** it themselves before anything can collect. */
        ObjFunc *compile_unkept(GC *gc, VM *vm, const char *source, const char *filename,
                                size_t length = (size_t)-1);

    public:
        ObjFunc *compile_eval(GC *gc, VM *vm, const char *source, const char *filename, bool silent = false);
        bool had_error() const { return had_error_; }

        /* --- Error capture (POD, no destructors) --- */
        struct ErrorInfo { int line; int offset; };
        static const int kMaxErrorInfos = 16;
        static const int kErrorBufSize  = 4096;

        int          error_info_count() const { return err_count_; }
        int          error_line(int i)    const { return err_info_[i].line; }
        const char*  error_message(int i) const { return err_buf_ + err_info_[i].offset; }
        const char*  error_buffer()       const { return err_buf_; }

    private:
        /* --- Lexing interface --- */
        void advance();
        void consume(TokenType type, const char *msg);
        bool check(TokenType type) const;
        bool match(TokenType type);

        /* --- Error handling --- */
        void error(const char *msg);
        void error_field_hides_method(const Token &name);
        /* Errors out when the function just compiled needed an operand the
        ** 8-bit ABC fields cannot hold (more than 256 constants or registers). */
        void check_operands();
        void error_at_current(const char *msg);
        void error_at(const Token &token, const char *msg);

        /* --- Declarations --- */
        void declaration();
        void call_decorators(const int *regs, int count, int value, int line);
        void fun_declaration(bool force_async = false);
        void param_type_hint(int param_reg);
        void end_statement();
        /* `(n := expr)` inside a function makes n a local of that function: found by reading ahead over the body, before it compiles. */
        bool has_walrus_ = false;
        bool has_nonlocal_ = false; /* the word is in the source */
        bool has_nested_ = false; /* a def, class or lambda somewhere below the top level */
        void declare_late_locals();
        struct FlowScan;
        void find_unsure_reads();
        void declare_late(const Token &name, bool unset);
        bool is_unsure_read(const Token &name) const;
        void has_value(int reg);
        bool upvalue_is_late(const CompilerState *state, int upval) const;
        void need_value(int reg, const Token &name, int kind);
        const char *src_begin_ = nullptr; /* the source being compiled, to show the line an error is on */
        const char *src_end_ = nullptr;
        const char *current_fn_name_ = nullptr; /* the def being compiled, for error messages */
        void declare_walrus_locals();
        struct LoopBody { bool closure = false; bool rebinds = false; };
        LoopBody scan_loop_body(const Token *names, int name_count);
        /* Names a def compiled so far in this file declares `global`: a top-level loop over one of them keeps the
        ** variable itself, so a call that sets it in the body is seen. */
        static const int kMaxFnGlobals = 64;
        Token fn_globals_[kMaxFnGlobals];
        int fn_globals_count_ = 0;
        bool fn_globals_full_ = false; /* more names than fit: every top-level loop keeps its variable */
        bool declared_global_by_def(const Token &name) const;
        /* A parameter default that is not a plain literal (a tuple, a list, a name, a call...).
        ** Python evaluates it once, when the def runs: it is evaluated here in the enclosing
        ** function into a hidden variable, the function's defaults array holds a marker, and
        ** the function's first instructions copy the variable in when the marker arrives. */
        struct DynamicDefault
        {
            Token hidden;
            int param_reg;
            int outer_reg; /* the hidden local's register in the function that holds the def/lambda; -1: a global */
        };
        static const int kMaxDynamicDefaults = 32;
        bool simple_default(Value &value, bool &is_string_constant);
        void param_default(Value &value, bool &is_string_constant, int param_reg,
                           DynamicDefault *dyn, int &dyn_count);
        void emit_default_prologue(const DynamicDefault *dyn, int dyn_count, int line);
        int default_marker_constant();
        struct ParamList
        {
            int arity = 0;
            bool is_vararg = false;
            bool has_kwargs = false;
            int kw_reg = -1;
            ObjString *names[kMaxLocals];
            int name_count = 0;
            Value default_vals[kMaxLocals];
            /* default_vals[i] is a string-constant index, not the value itself */
            bool default_is_strk[kMaxLocals];
            int default_count = 0;
            DynamicDefault dyn[kMaxDynamicDefaults];
            int dyn_count = 0;
            /* Parameters only a keyword reaches that cannot be plain ones: after *args, or a required one after a
            ** default. They are locals the function fills from the names of its call (emit_parameters). */
            struct KeywordOnly
            {
                Token name;
                int reg;
                Value value;
                bool is_strk;
                bool required;
            };
            static const int kMaxKeywordOnly = 32;
            KeywordOnly kwonly[kMaxKeywordOnly];
            int kwonly_count = 0;
        };
        void parameter_list(ParamList &p, bool lambda = false);
        void emit_parameters(ParamList &p, int line);
        /* receiver: the method becomes a function that takes it as its first parameter, of that name. */
        void close_defaults(const ParamList &p);
        void store_parameters(ObjFunc *fn, const ParamList &p, const Token *receiver = nullptr);
        Token hidden_name(char kind);
        void class_declaration(const Token *nested = nullptr);
        void end_class_item();
        int class_parent(Token &parent_name, int &keywords);
        void script_module_class(int reg, const char *module, const char *name, int line);
        int builtin_base_method(const Token &type, int dest);
        void register_by_annotation(int decorator);
        bool ne_is_not_eq();
        Token nested_class_name(const char *owner, int owner_len, const Token &name);
        void skip_brackets();
        struct MethodDecorators
        {
            int kind = 0;     /* 1 @staticmethod, 2 @classmethod */
            int property = 0; /* 1 @property, 2 @name.setter */
            bool abstract = false; /* @abstractmethod */
            Token property_name = {TOK_IDENTIFIER, 0, nullptr, 0};
            int regs[8]; /* the decorators of the program, in a row */
            int count = 0;
        };
        bool method_decorators(MethodDecorators &d);
        void nested_class(const MethodDecorators &deco);
        bool several_fields(const Token &first);
        bool method_alias(const Token &name, int class_reg);
        bool property_call(const Token &name, int class_reg);
        void decorated_class();
        void struct_declaration();
        void enum_declaration();
        void const_declaration();
        void import_statement();
        void forget_free_refs(const Token &name);
        void refuse_shadowed_module(const char *name);
        void emit_import(int reg, const char *path, int len, int line);
        bool match_as(); /* `as` is a plain identifier everywhere else */
        void using_statement();
        void from_import_statement();

        /* --- Statements --- */
        void statement();
        void if_statement();
        void match_statement();
        void while_statement();
        int loop_ended();
        void loop_else(int to_else);
        void for_statement();
        /* True when the tokens ahead are `range(` naming the builtin (no
        ** local, `global`, def or class shadows it) with positional
        ** arguments only and nothing before the colon — the shape for_statement lowers to FORPREP/FORLOOP. */
        bool builtin_range_call_ahead();
        bool name_is_rebound(const Token &name);
        int builtin_zip_call_ahead(bool *counts, bool comprehension);
        int zip_call_arguments(int zip_n, bool zip_counts);
        void return_statement();
        void try_statement();
        void with_statement();
        void class_docstring(int class_reg);
        void type_alias_statement();
        void with_item(int line, bool bracketed);
        void emit_invoke_named(int base, int nargs, const char *name, int line);
        void finally_dispatch(const CompilerState::FinallyCtx &ctx, int act_reg, int val_reg, int line);
        void raise_statement();
        bool try_has_finally();
        void add_handler(int start, int end, int target, int exc_reg, int close_reg);
        bool finally_crossing() const;
        void finally_jump(int action, int line);
        void emit_break(int line);
        void emit_continue(int line);
        void emit_return_value(int val_reg, int line);
        void emit_init_return(int val_reg, int line);
        void break_statement();
        void drop_iterators(int from_loop, int line);
        void continue_statement();
        void pass_statement();
        void assert_statement();
        void del_statement();
        void del_target();
        void del_nonlocal(const Token &name);
        bool write_through_dict(int obj, int reg);
        bool del_name();
        const char *del_stop_at_ = nullptr; /* `del a.b` / `del a[k]`: the parse of `a` stops at this `.` or `[` */
        void print_statement();
        bool print_statement_ahead();
        void expression_statement();
        void assignment_or_expr();

        /* --- Multi-assign targets: `a, obj.b, xs[i], (c, d.e) = ...` ---
        ** The right-hand side is compiled first, then each target is
        ** compiled left to right from the source text again, with the
        ** value already sitting in a register (see inject_reg_). */
        bool assignment_ahead();
        int fresh_local_reg_ = -1; /* the register of a new local whose first value is being compiled: a call may use it as its base */
        int chain_assign_kind(int *equals_out);
        void chain_assignment(int equals);
        bool tuple_needs_list(int max_items);
        Token peek_token();
        bool target_group_ahead();
        bool group_assign_ahead();
        void skip_target();
        /* declare: kTargetsKeep leaves the names alone, kTargetsFunctionLocals
        ** makes new names inside a function locals (assignment),
        ** kTargetsLoopLocals gives every name a fresh local (for loop),
        ** kTargetsFresh makes every name a new local (comprehension). */
        enum { kTargetsKeep, kTargetsFunctionLocals, kTargetsLoopLocals, kTargetsFresh };
        int scan_target_list(int declare, bool *declared);
        int star_index_ = -1; /* position of the starred target found by the last scan_target_list, or -1 */
        int target_depth_ = 0;
        int unpack_to_temps(int src, int count, int star = -1);
        void store_target_list(int src_base);
        void store_one_target(int src); /* a name, an attribute, an index or a bracketed list of them */
        bool for_targets_complex();
        void skip_for_targets();
        void store_target(int src);
        bool inject_here() const;
        bool match_assign();
        int assigned_value();
        bool match_name_assign(const Token &name, AssignLevel can_assign, bool &walrus);
        int chain_expression(int dest);
        int tuple_expression(int dest);
        int tuple_items(int first, int dest, bool parens);
        bool tuple_ends() const;
        int display_item(int list);
        int list_items(int list);
        void dict_items(int map);
        void set_items(int set);
        int statement_expression(int dest);

        /* --- Block parsing --- */
        void block();           /* consume INDENT, parse until DEDENT */
        void colon_block();     /* consume ':', expect NEWLINE+INDENT, parse block */

        /* --- Expressions (Pratt parser) --- */
        int expression(int dest = -1);
        int parse_precedence(int prec, int dest);
        int parse_precedence_inner(int prec, int dest);
        int prefix_rule(Token token, int dest, AssignLevel can_assign);
        /* Where an operand began, in both the token stream and the emitted
        ** code — ternary_expr() rewinds to it to move `a` inside the branch
        ** that actually wants it. */
        struct OperandSnapshot
        {
            LexerState lex;
            Token prev;
            Token curr;
            int code_offset;
        };

        int infix_rule(Token op, int left, int dest, const OperandSnapshot *snap, AssignLevel can_assign = kNoAssign);
        int number(Token token, int dest);
        int string_literal(Token token, int dest);
        /* The constant index of a string token: raw or escaped, single or triple quotes. */
        int string_token_constant(Token token);
        int fstring_literal(Token token, int dest);
        void fstring_literal_one(Token token, int reg);
        void adjacent_strings(int reg);
        /* The pieces of an f-string body (also the nested fields of a format spec), concatenated into `reg`. */
        void fstring_body(const char *raw, int raw_len, int line, int reg, bool verbatim = false);
        int literal(Token token, int dest);
        int variable(Token token, int dest, AssignLevel can_assign);
        int unary(Token token, int dest);
        int binary(Token op, int left, int dest);
        int matmul(Token op, int left, int dest);
        int comparison(Token op, int left, int dest);
        bool comparison_follows();
        void chain_comparisons(int reg, int right, int line, int first, bool first_single);
        void emit_comparison(TokenType op, bool negated, int reg, int lhs, int rhs, int line);
        int logical_and(int left, int dest);
        int logical_or(int left, int dest);
        int ternary_expr(int true_val, int dest, const OperandSnapshot *snap);
        /* True when current_ continues the same postfix chain (`.`, `(`,
        ** `[`, `?.`) — see the definition in compiler_expressions.cpp for
        ** why this lets a call adjourn its own move-into-dest to whichever
        ** link in the chain turns out to be the last one. */
        bool chain_continues() const;
        /* True when the identifier about to be read is an uncaptured local
        ** and the token after it is a binary operator, `.` or `[`: the
        ** operator/access writes `dest` itself and may read the local in
        ** place, so no copy into `dest` is needed first. */
        bool local_operand_reads_in_place(const Token &name) const;
        int call_expr(int callee, int dest);
        int generic_call_expr(int callee, int dest);
        int dot_expr(int obj, int dest, AssignLevel can_assign);
        /* Where a field-assignment receiver was read from, so a store into a
        ** value-type receiver (Vec2/Vec3 live in the register, not on the
        ** heap) can be written back: `a.b.x = v` is `t = a.b; t.x = v;
        ** a.b = t`. See capture_receiver_origin(). */
        struct ReceiverOrigin
        {
            enum Kind : uint8_t { NONE, FIELD, FIELD_IDX, FIELD_IDXC, GLOBAL, UPVAL, INDEX };
            Kind kind = NONE;
            int parent = 0;  /* register the receiver was read from       */
            int c = 0;       /* name constant / field index / index reg   */
            int name_ki = 0; /* FIELD_IDXC: by-name fallback constant     */
            int bx = 0;      /* GLOBAL: slot, UPVAL: upvalue index        */
        };
        void capture_receiver_origin(int obj, ReceiverOrigin &o) const;
        void emit_receiver_writeback(const ReceiverOrigin &o, int obj, int line);
        /* The 8-bit operand for a name constant: past slot 255 this first emits
        ** the OP_LOADNAME that puts the name there, so the instruction using
        ** the operand has to come right after. */
        int name_operand(int name_ki, int line);
        int safe_dot_expr(int obj, int dest);
        int null_coalesce(int left, int dest);
        int subscript_expr(int obj, int dest, AssignLevel can_assign);
        int subscript_tuple_tail(int index);
        int slice_parts(int start_reg);
        int slice_object(int start_reg);
        bool slice_in_tuple_ahead();
        static const char *builtin_base_class(const Token &type);
        int result_reg(int dest, int left);
        int result_reg_after(int dest, int left, int right);
        int slice_operands(int start_reg);
        int slice_expr(int obj, int dest, int start_reg, AssignLevel can_assign);
        int array_literal(int dest);
        int paren_expr(int dest);
        int only_argument();
        int generator_expression(int dest, bool as_list, const LexerState &body_lex, Token body_cur, Token body_prev);
        bool reads_all_of_argument(const Token &callee);
        int map_literal(int dest);
        int lambda_expr(int dest);
        bool function_nesting_too_deep();
        bool loop_nesting_too_deep();
        int64_t int_literal(const Token &t, bool negate); /* errors when it does not fit in 64 bits */
        int yield_expr(int dest);
        int await_expr(int dest);
        int super_expr(int dest);

        /* --- Argument list --- */
        int argument_list(int base, int initial_nargs = 0, const FuncSig *sig = nullptr);
        /* Parses <T,U>(args) after `base`. Type args land at R[base+1..],
        ** value args right after them. Returns total register count
        ** (ngeneric + nvalue, same convention as argument_list/OP_CALL);
        ** *out_ngeneric receives the type-arg count alone so the caller can
        ** emit it as the generic opcode's extra operand. */
        int generic_argument_list(int base, const FuncSig *sig, int *out_ngeneric);
        /* `callee_is_generic` must already be known true — either a script
        ** FuncSig was resolved (callee_signature()/method_signature()) or a
        ** native class method's generic_arity was found
        ** (native_generic_method_arity()). False always returns false, no
        ** lookahead performed. This is what keeps a plain variable followed
        ** by `<X>(y)` from ever being read as a generic call: punctuation
        ** alone cannot tell it apart from chained comparisons written
        ** without spaces. */
        bool generic_call_ahead(bool callee_is_generic);

        /* --- Keyword arguments (compile-time, see FuncSig) --- */
        void prescan_signatures(const char *source, const char *filename);
        Token scan_signature(Lexer &scan, const char *owner, int owner_len,
                             const Token &name, uint8_t decorated = 0);
        /* The decorator that starts at the '@' just read: a kSig flag. On return t is the first token after what was read. */
        uint8_t scan_decorator(Lexer &scan, Token &t);
        static bool token_is(const Token &t, const char *text);
        static bool is_marker_decorator(const Token &t);
        static bool is_marker_base(const Token &name, const Token &next);
        void scan_parent(Lexer &scan, Token &t, const char *&parent, int32_t &parent_len);
        void alias_signature(const char *owner, int owner_len, const Token &alias, const Token &method);
        bool sig_reserve(int extra_sigs, int extra_params);
        void free_signatures();
        const FuncSig *find_signature(const char *owner, int owner_len,
                                      const char *name, int name_len) const;
        const SigClass *find_sig_class(const char *name, int name_len) const;
        const FuncSig *callee_signature();
        const FuncSig *method_signature(int recv_reg, const Token &method, bool *guessed = nullptr) const;
        const FuncSig *unique_method_signature(const Token &method) const;
        const FuncSig *super_signature(const Token &method) const;
        bool receiver_class(int reg, const char *&name, int32_t &len, bool *exact = nullptr) const;
        /* Record a class annotation (`name: ClassName [= expr]`) so a later
        ** obj.method<T>(...) on that variable can be recognised as a generic
        ** call. Locals reuse Local::type_hint; globals get their own small
        ** table since global slots carry no compile-time metadata otherwise.
        ** This is annotation-only — there is no inference from `x = C()`
        ** without the annotation, and no tracking of reassignment narrowing
        ** the type away again (the hint is a promise the annotation makes,
        ** same as any other type hint in this compiler). */
        void set_local_type_hint(int reg, const Token &type_tok);
        /* After a type name: consume an optional `?` or `| None`. The hint
        ** stays a plain class hint — checked field/method forms already
        ** fall back on a None receiver, so nullable adds nothing at run
        ** time; the annotation is for the reader. */
        bool skip_nullable_suffix(); /* true when a non-None union member followed */
        void skip_type_atom();
        void skip_return_type();
        void skip_annotation_rest();
        void param_name(const char *expected);
        void set_global_type_hint(int gidx, const Token &type_tok);
        void set_local_array_element_type(int reg, const Token &type_tok);
        void set_global_array_element_type(int gidx, const Token &type_tok);
        bool global_type_hint(int gidx, const char *&name, int32_t &len, bool *exact = nullptr) const;
        bool array_element_class(int reg, const char *&name, int32_t &len) const;
        /* receiver_class() plus the global-annotation table, via
        ** pending_receiver_ — the one extra source of "the receiver's
        ** static class name" a plain `obj.method(...)` dot_expr call has
        ** available that receiver_class() alone (locals/self only) doesn't. */
        bool receiver_static_class(int reg, const char *&name, int32_t &len, bool *exact = nullptr) const;
        /* --- Class inference from constructor calls ---
        ** `x = ClassName(...)` proves x's class as surely as an annotation
        ** would, for as long as x is not assigned anything else. call_expr()
        ** leaves the class of a bare, unshadowed constructor call in
        ** last_expr_ctor_*; the assignment paths consume it through these. */
        bool known_script_class(const Token &name);
        void infer_assigned_class_local(int reg);
        void infer_assigned_class_global(int gidx);
        /* A global assigned from inside any function can change behind the
        ** module code's back, so it is never inferred (and loses an
        ** inferred class it already had). */
        void note_global_written_in_function(int gidx);
        const FuncSig *find_method_in_chain(const char *cls, int32_t cls_len, const Token &method) const;
        /* Index of `fname` in the field layout of an already-compiled class
        ** of this file (class_registry_), or -1. */
        int registry_field_index(const char *cls, int32_t cls_len, ObjString *fname) const;
        /* Is `fname` a field (class variable or `self.x`) of the script class `cls` compiled in this file? */
        bool script_class_field(const char *cls, int32_t cls_len, ObjString *fname) const;
        /* Is `fname` a native property (ClassBuilder::property) of class
        ** `cls` or of an ancestor? Walks this file's script classes up to the
        ** first class the VM already knows (an engine class) and asks it. */
        bool native_property_of(const char *cls, int32_t cls_len, ObjString *fname) const;
        /* `self.field = <expr>` in the class body: fold the expression's
        ** class (a constructor call, None, or anything else) into the
        ** field's guessed class. */
        void note_field_class(int fidx, bool rhs_is_none);
        /* The guessed class of field `fidx` of class `cls` (the one being
        ** compiled or one in the registry), if it is known. */
        bool field_class_guess(const char *cls, int32_t cls_len, int fidx, Token &out) const;
        bool method_overridden_below(const char *cls, int32_t cls_len, const Token &method) const;
        /* True if `cls_name.method` is a NATIVE class method registered via
        ** ClassBuilder::generic_method() (never a script def — those go
        ** through FuncSig/method_signature instead). On true, out_arity
        ** receives ObjNative::generic_arity. Looks the class up as a VM
        ** global by name, so it only sees classes def_class()'d before this
        ** script compiles — the same ordering embedding code already
        ** requires for a native class to be usable from script at all. */
        bool native_generic_method_arity(const char *cls_name, int32_t cls_len,
                                          const Token &method, int &out_arity) const;
        /* `x.m<T>(...)` with no static class for `x`: true when some native
        ** class registered `m` as a generic method, so the glued `<T>(` form
        ** is a generic call and not two comparisons. */
        bool native_generic_method_any(const Token &method, int &out_arity) const;
        int sig_param_index(const FuncSig *sig, const Token &name) const;
        void emit_sig_default(const SigParam &p, int reg);
        bool next_is_keyword_arg();

        /* --- Name resolution (the core of compile-time work) --- */
        int resolve_local(CompilerState *state, const Token &name);
        int resolve_upvalue(CompilerState *state, const Token &name);
        int add_upvalue(CompilerState *state, int index, bool is_local);

        /* --- Variable declaration/assignment --- */
        int declare_local(const Token &name);
        int add_local(const Token &name, int reg = -1, bool of_comprehension = false);
        /* add_local() for a name that belongs to the whole function (Python has no block scope). */
        int add_function_local(const Token &name);
        /* A debugger sees the local from here on, once its value is in. */
        void start_local(int local);
        /* The function's named locals, from the records, into fn. */
        void store_locvars(ObjFunc *fn);
        bool local_changes_ahead(int reg, const Token &name);
        int named_variable(const Token &name, int dest, AssignLevel can_assign);
        bool sandbox_refuses(const Token &name) const;
        bool augmented_ahead() const { return current_.type >= TOK_PLUS_EQ && current_.type <= TOK_RSHIFT_EQ; }
        void augment_unbound(const Token &name);

        /* --- Scope management --- */
        void begin_scope();
        void end_scope();
        void close_captured_locals();
        void store_to_lhs(const Token &name, int src_reg);
        /* Inside a function, a name assigned without `global`/`nonlocal` that
        ** is not a local yet becomes one, as `name = expr` does. Returns true
        ** when it declared one. */
        bool declare_function_local(const Token &name);
        /* The jumps of a case that go to the next one. */
        struct MatchFails
        {
            static const int kMax = 64;
            int jumps[kMax];
            int count = 0;
            void add(Compiler &compiler, int jump);
        };
        struct SequenceShape
        {
            int count = 0;
            int star = -1; /* the item with a '*' */
            bool comma = false;
        };
        /* The names of the pattern being compiled. A value waits in a register of its own, or in the subject's, until the
        ** whole pattern has matched: a case that fails binds nothing, and no name is written over what is compared. */
        struct MatchCaptures
        {
            static const int kMax = 64;
            Token names[kMax];
            int waits[kMax]; /* the register store_captures() takes the value from */
            int count = 0;
            int subject;
        };
        MatchCaptures *captures_ = nullptr;
        void declare_captures();
        void capture(const Token &name, int from);
        void store_captures();
        SequenceShape sequence_shape(bool bracket);
        void sequence_pattern(int subject, const SequenceShape &shape, MatchFails &fails);
        void mapping_pattern(int subject, MatchFails &fails);
        void class_pattern(int subject, MatchFails &fails);
        void match_pattern(int subject, MatchFails &fails);
        void match_closed_pattern(int subject, MatchFails &fails);

        /* --- Register allocation --- */
        int alloc_reg();
        void free_reg(int reg);
        void emit_move(int dst, int src);
        bool is_local_reg(int reg) const;
        /* next_reg = top, but never below a live local's register (see compiler.cpp). */
        void release_regs_to(int top);
        /* Around a loop body (see compiler.cpp). */
        void enter_loop_regs();
        void leave_loop_regs();
        void skip_regs_used_in_loop();
        /* Around a loop, a try or a with (see reserve_region_locals). */
        void enter_reserve_region(bool is_try);
        void leave_reserve_region();
        void reserve_region_locals(bool is_try);
        /* `dst = <expr>` where the expression's value sits in temporary
        ** `src`: instead of a MOVE, make the instruction that produced the
        ** value write `dst` directly. Only when that instruction is the
        ** single-word last one of a straight-line RHS (no branch can reach
        ** past it with the value elsewhere) and is a pure producer that
        ** reads its operands before writing A. Returns true if done. */
        bool retarget_last_producer(int rhs_start, int jumps_before, int src, int dst);
        /* The code from `start` is one load of a number into the temporary `reg`. */
        bool number_load(int start, int reg, Value *out) const;
        /* The constant-operand form of `op` for the constant `k`, if it has one. */
        bool constant_form(OpCode op, Value k, bool k_left, OpCode *form, int *operand);
        void emit_constant_arith(OpCode form, int operand, OpCode op, int dst, int x, int s, bool k_left, int line);
        /* `dst = x op rhs`, rhs compiled from rhs_start. */
        void emit_arith(OpCode op, int dst, int x, int rhs, int rhs_start, int line);
        /* Branch-on-condition for if/while: fuses a trailing LT/LE into the
        ** two-word compare-and-jump. Returns the offset to patch; `fused`
        ** says which patch routine to use. */
        void comprehension_into(int reg, int kind, const LexerState &body_lex, Token body_cur, Token body_prev, int line,
                                const OperandSnapshot *first_iter = nullptr);
        void comprehension_targets(const LexerState &lex, Token cur, Token prev, int src);
        int emit_cond_jump(int cond, bool &fused);
        void patch_cond_jump(int offset, bool fused);
        /* emit_cond_jump plus: a condition that is exactly `not x` branches
        ** on x with the sense inverted (the NOT is dropped). Frees `reg`. */
        int cond_false_jump(int reg, bool &fused);
        /* The condition of if/elif/while. A plain expression: returns its
        ** register and n == 0 — the caller branches on it. A top-level
        ** `and`/`or` chain: compiled as jumps (no boolean is ever built, no
        ** MOVE to unify the operands), returns -1; the fall-through is the
        ** true path and jumps[0..n) must be patched to the false target. */
        struct CondJump { int offset; bool fused; };
        static const int kMaxCondJumps = 32;
        int condition(CondJump *jumps, int &n);
        void patch_cond_jumps(const CondJump *jumps, int n);

        /* --- Global resolution (compile-time lookup) --- */
        int require_global_slot(const char *name, int len);
        void global_slot_name(const char *name, int len, char *buf) const;
        int find_global_slot(const char *name, int len) const;
        int find_or_add_global(const char *name, int len);

        /* --- Operator precedence --- */
        int get_precedence(TokenType type) const;
        bool is_right_associative(TokenType type) const;

        /* --- Helpers --- */
        bool identifiers_equal(const Token &a, const Token &b) const;
        ObjString *token_string(const Token &t);
        bool is_declared_global(const Token &name) const; /* or nonlocal: no local of this function */
        bool is_nonlocal(const Token &name) const;
        bool store_nonlocal(const Token &name, int reg);

        /* --- State --- */
        GC *gc_;
        VM *vm_;
        Lexer lexer_;
        Token current_;
        Token previous_;
        CompilerState *state_;  /* current function state */
        bool had_error_;
        bool panic_mode_;
        /* Expression nesting depth — the recursive-descent parser otherwise
        ** turns `((((...` into a C stack overflow. See parse_precedence. */
        int expr_depth_ = 0;
        /* Set for the argument list about to be read: its callee reads an iterable to the end at once, so a generator
        ** expression may be the list of its items; and the '(' of such an argument, when it is written in parentheses. */
        bool eager_args_ = false;
        const char *eager_generator_at_ = nullptr;
        const char *minus_operand_ = nullptr; /* the token right after a unary minus: 2**63 may stand there */
        bool int_min_pending_ = false;        /* that 2**63 was loaded as INT64_MIN: the minus has to fold it */
        bool silent_;          /* suppress error output (for try-compile) */
        int error_count_;      /* number of reported compile errors */
        Token module_doc_ = {}; /* the string the file begins with, what `__doc__` reads; no text: None */
        int annotations_read_ = -1; /* does the file say __annotations__? -1: not looked yet */
        void store_annotations(int fn, const LexerState &at, const Token &open);
        bool module_doc_read_ = false; /* the file does not assign __doc__ itself so far */
        bool abort_parse_;     /* stop parsing early after too many errors */
        static const int kMaxCompileErrors = 12;
        const char *current_file_;

        const char *module_name_ = nullptr;
        bool private_globals_ = false;
        bool module_namespace_ = false;
        const char *eval_file_ = nullptr;
        static const int kMaxModuleNames = 512;
        Token module_vars_[kMaxModuleNames];
        int module_var_count_ = 0;
        void scan_module_vars(const char *source);
        template <typename Add>
        void own_star_names(const Token &module, const Add &add);
        bool is_module_var(const char *name, int len) const;
        /* The class variables this file writes through a class (`Enemy.count += 1`, `cls.count = 0`, `type(self).n = 1`,
        ** `setattr(Enemy, "n", 1)`): found by reading the text once, when the first class body gives a value. */
        struct TextSpan { const char *start; int length; };
        static const int kMaxClassWritten = 64; /* with more, every class variable of the file is taken as written */
        TextSpan class_written_[kMaxClassWritten];
        int class_written_count_ = 0;
        bool class_written_known_ = false;
        bool written_through_class(const char *name, int len);

        /* Error capture buffer (POD) */
        char      err_buf_[kErrorBufSize];
        int       err_buf_used_;
        ErrorInfo err_info_[kMaxErrorInfos];
        int       err_count_;

        /* Class compilation context */
        /* A class inside a method, a function in a class body...: its fields are put away while the inner class compiles. */
        class ClassTables;
        Token current_class_;       /* name token of class being compiled */
        Token current_class_parent_; /* parent class name token (if any) */
        bool in_class_;             /* true while compiling a class body */
        bool class_has_parent_;     /* true if current class has a parent */
        /* The parent was imported or computed, so its field slots are unknown here: `self.x` goes by name and the
        ** class variables are placed when the class is made. */
        bool class_layout_open_ = false;
        /* The class compiled now inherits, through the parents this file declares, from this class of the running VM */
        ObjClass *class_vm_root_ = nullptr;
        bool class_has_method(const Token &name);
        /* The class body being compiled, for the names it already defined: the function it is in, the register of the
        ** class, how far its methods are done (a place in the source), and whether a comprehension hides the names. */
        CompilerState *class_body_state_ = nullptr;
        int class_body_reg_ = -1;
        const char *class_body_done_ = nullptr;
        const char *class_body_from_ = nullptr; /* where the class whose body is read has its name in the source */
        bool class_names_hidden_ = false;
        int class_body_field(const Token &name);
        bool class_body_method(const Token &name) const;

        /* Decorator context — filled by declaration() before fun/class */
        static const int kMaxDecorators = 8;
        int pending_decorator_regs_[kMaxDecorators];
        int pending_decorator_count_;

        /* Class field index table — built as we see self.field = ... in methods.
        ** Enables OP_GETFIELD_IDX / OP_SETFIELD_IDX (O(1) field access).
        ** Also used for params annotated with the current class type. */
        static const int kMaxClassFields = 256;

        ObjString *class_field_table_[kMaxClassFields]; /* indexed by field order */
        int class_field_count_;
        /* Per field of the class being compiled: the class of the
        ** constructor calls assigned to it (`self.left = Tree(...)`) when
        ** every non-None assignment seen so far agreed. A hint only — its
        ** users (OP_INVOKE_VT, OP_GETFIELD_IDXC) fall back when wrong. */
        Token class_field_class_[kMaxClassFields];
        uint8_t class_field_class_state_[kMaxClassFields]; /* 0 unknown, 1 inferred, 2 conflicting, 3 annotated */

        /* Values a class body gave its fields ("class A:" then "speed = 5.0").
        ** Held until the body closes so they can be emitted after the run of
        ** OP_CLASSFIELD that registers the names. */
        struct ClassFieldDefault
        {
            int field_index;
            int const_index; /* slot in the enclosing function's constant pool */
            int reg;         /* >= 0: the value was computed into this register by the class body */
        };
        ClassFieldDefault class_field_defaults_[kMaxClassFields];
        int class_field_default_count_;

        /* Per-class field registry — saved after each class is compiled.
        ** Allows subclasses to inherit parent field indices. */
        struct ClassFieldRegistry
        {
            Token name;
            ObjString *fields[kMaxClassFields];
            Token field_class[kMaxClassFields];
            uint8_t field_class_state[kMaxClassFields];
            int count;
            bool open; /* the slots are not known at compile time */
            ObjClass *vm_root;
        };
        ClassFieldRegistry *class_registry_ = nullptr; /* heap: a Compiler lives on the stack */
        int class_registry_capacity_ = 0;
        int class_registry_count_;

        /* Global class-type annotations: `name: ClassName = ...` at global
        ** scope. Small fixed table — this is a rare, deliberate annotation,
        ** not something every global carries. See set_global_type_hint(). */
        static const int kMaxGlobalTypeHints = 64;
        struct GlobalTypeHint
        {
            int gidx;
            Token type_tok;
            bool has_class_type;
            bool has_array_element_type;
            Token array_element_type;
            bool inferred; /* from `name = ClassName(...)`, see Local */
            bool exact;
        };
        GlobalTypeHint global_type_hints_[kMaxGlobalTypeHints];
        int global_type_hint_count_;

        /* Signature registry, heap-allocated: the Compiler already carries
        ** several kilobytes of fixed tables on the stack. Freed by compile(). */
        FuncSig *sigs_;
        int sig_count_;
        int sig_cap_;
        SigParam *sig_params_;
        int sig_param_count_;
        int sig_param_cap_;
        SigClass *sig_classes_;
        int sig_class_count_;
        int sig_class_cap_;

        /* The identifier a bare `name(...)` call was written with — set by
        ** the Pratt loop, the only place that still knows it. */
        Token pending_callee_;
        bool pending_callee_valid_;

        /* The identifier a bare `name.field` was written with — same idea,
        ** for dot_expr() to resolve a global class-type annotation when the
        ** receiver isn't a local (see set_global_type_hint()). */
        Token pending_receiver_;
        bool pending_receiver_valid_;
        Token pending_subscript_receiver_;
        bool pending_subscript_receiver_valid_;

        /* A subscript result's type is only valid until the following dot
        ** expression consumes it; keeping this ephemeral avoids assigning
        ** type metadata to arbitrary reusable temporaries. */
        int typed_subscript_reg_;
        Token typed_subscript_class_;
        /* Result register of a self-returning method call whose receiver
        ** class was known — valid only for the dot that follows at once. */
        int typed_call_reg_;
        Token typed_call_class_;
        bool typed_call_exact_;
        /* True while the right-hand side of `a, b = expr` is compiled: the
        ** call found there gets its result count patched into C, so it has
        ** to be the plain OP_INVOKE / OP_INVOKE_VT form (C = nresults),
        ** never OP_INVOKE_R / OP_INVOKE_VT_R (C = receiver register). */
        bool multi_assign_rhs_;
        /* While a multi-assign target is compiled: the register holding the
        ** value it receives, and the token that ends the target. The store
        ** paths of dot_expr()/subscript_expr() take that value instead of
        ** reading `= expr` ahead, but only where the target ends, so a
        ** sub-expression such as the `x.y` in `f(x.y, z)` is left alone. */
        int inject_reg_;
        const char *inject_end_;
        static OpCode augmented_opcode(TokenType op);
        /* The shape of the most recent simple comparison, left by
        ** comparison() for emit_cond_jump(): valid only while nothing else
        ** has been emitted since (end_offset == current offset). Lets
        ** `x < 2` / `x == None` branch without materialising the literal
        ** or the boolean. */
        struct LastCmp
        {
            bool valid;
            int end_offset;   /* offset right after the comparison's code */
            int load_offset;  /* the LOADI/LOADNIL of the literal operand  */
            int reg;          /* the boolean's register                    */
            int lhs;          /* the non-literal operand's register        */
            int rhs;          /* the literal's temporary                   */
            TokenType op;     /* TOK_LT/GT/LTEQ/GTEQ/EQEQ/BANGEQ/IS          */
            bool negated;     /* `is not` (op == TOK_IS only)               */
            int imm_kind;     /* 1 = int8 literal, 2 = None                 */
            int imm;
        };
        LastCmp last_cmp_;
        /* Offset right after a chained comparison (`a < b < c`): its
        ** short-circuit jump lands there expecting the boolean already in
        ** its register, so no branch fusion may replace the last compare. */
        int cmp_chain_end_;
        /* The last two-link chain (`a <= b < c`): the offset of its first compare (the JMPIFNOT follows),
        ** the offset after it, and its boolean's register. */
        struct CmpChain
        {
            bool valid;
            int first;
            int end;
            int reg;
        };
        CmpChain cmp_chain_ = {false, 0, 0, 0};
        /* What is remembered about the last code emitted is about one function: its offsets and registers mean
        ** nothing in another. Live while another function's code is compiled, this puts it away, and brings it back. */
        class OtherFunction
        {
        public:
            explicit OtherFunction(Compiler &c)
                : c_(c), last_cmp_(c.last_cmp_), cmp_chain_end_(c.cmp_chain_end_), cmp_chain_(c.cmp_chain_),
                  typed_subscript_reg_(c.typed_subscript_reg_),
                  typed_call_reg_(c.typed_call_reg_), fresh_local_reg_(c.fresh_local_reg_),
                  last_expr_ctor_valid_(c.last_expr_ctor_valid_)
            {
                c.last_cmp_.valid = false;
                c.cmp_chain_end_ = -1;
                c.cmp_chain_.valid = false;
                c.typed_subscript_reg_ = -1;
                c.typed_call_reg_ = -1;
                c.fresh_local_reg_ = -1;
                c.last_expr_ctor_valid_ = false;
            }
            ~OtherFunction()
            {
                c_.last_cmp_ = last_cmp_;
                c_.cmp_chain_end_ = cmp_chain_end_;
                c_.cmp_chain_ = cmp_chain_;
                c_.typed_subscript_reg_ = typed_subscript_reg_;
                c_.typed_call_reg_ = typed_call_reg_;
                c_.fresh_local_reg_ = fresh_local_reg_;
                c_.last_expr_ctor_valid_ = last_expr_ctor_valid_;
            }
            OtherFunction(const OtherFunction &) = delete;
            OtherFunction &operator=(const OtherFunction &) = delete;

        private:
            Compiler &c_;
            LastCmp last_cmp_;
            int cmp_chain_end_;
            CmpChain cmp_chain_;
            int typed_subscript_reg_;
            int typed_call_reg_;
            int fresh_local_reg_;
            bool last_expr_ctor_valid_;
        };
        /* Globals that `import name` bound in this unit: a call through one is a module call (OP_CALLMOD). */
        static const int kMaxImportedGlobals = 32;
        int imported_globals_[kMaxImportedGlobals] = {};
        int imported_global_count_ = 0;
        bool is_imported_global(int gidx) const;
        bool chain_cond_jumps(int reg, CondJump *jumps, int &n);
        /* Set by call_expr() when the expression just parsed was exactly a
        ** `ClassName(...)` constructor call; cleared by every other rule. */
        bool last_expr_ctor_valid_;
        Token last_expr_ctor_class_;
        static const int kMaxFnWrittenGlobals = 64;
        int fn_written_globals_[kMaxFnWrittenGlobals];
        bool fn_written_globals_full_ = false;
        int fn_written_global_count_;

        int lookup_class_field(ObjString *name) const;
        int add_class_field(ObjString *name);
        /* Reads one literal as the value of a class body field and puts it in
        ** the constant pool. False if what follows is not a literal. */
        bool class_field_literal(int &out_const_index);
        int declare_param(const Token &name);
        bool is_current_class_instance(int reg) const; /* true if reg is self or typed param */
        void save_class_fields(Token class_name);
        bool inherit_class_fields(Token parent_name);
        void note_imported_class(Token name);
    };

} /* namespace zen */

#endif /* ZEN_COMPILER_H */
