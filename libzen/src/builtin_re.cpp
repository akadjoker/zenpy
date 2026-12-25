/* =========================================================
** builtin_re.cpp: "re" module for Zen
**
** Regular expressions with the API and the syntax of Python's `re`. Three parts:
**
**   1. Translator: reads a pattern exactly as CPython's Lib/re/_parser.py does (Tokenizer, _parse_sub, _parse,
**      _escape, _class_escape, _parse_flags), with its messages and positions, and writes the same pattern in a
**      plain form, which Reader turns into the nodes of the engine.
**   2. The engine: ct::detail::re of ct/regex.hpp (compiler and backtracking runner with a stack of its own).
**   3. The Zen side: Pattern, Match, the lazy iterator, re.error, a small cache of compiled patterns.
**
** Usage:
**   import re
**   m = re.search(r"(?P<key>\w+)=(\d+)", "size=42")
**   print(m.group("key"), m[2], m.span())
**
** Positions are byte offsets, as everywhere in Zen: s[m.start():m.end()] is the match. `.` and the negated classes
** take a whole UTF-8 character. \w, \d, \s, \b and IGNORECASE know ASCII only, as Python's re.ASCII does.
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include <ct/span.hpp>
#include <ct/string.hpp>
#include <ct/vector.hpp>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <new>

/* =========================================================
** The engine, with a ceiling on its backtracking stack
**
** ct::detail::re::Runner keeps its choices in a ct::Vector<Frame> that grows until malloc fails, and then the process
** aborts. Until the engine has a limit of its own, the module gives it another vector for Frame: the same interface,
** a first block inside the object (a short match allocates nothing), and a maximum. At the maximum it marks every
** instruction of the program invalid, so the run fails at the next step, and says so in `Ceiling::hit`.
**
** The namespace gets another name in this file: a host that uses ct::Regex itself has the plain Frame vector, and the
** two must not share symbols.
** ========================================================= */

#define re zen_re_engine

namespace ct
{
    namespace detail
    {
        namespace re
        {
            struct Frame;
            struct Program;

            struct Ceiling
            {
                std::size_t max_frames;
                Program *program;
                bool hit;
            };
            inline Ceiling *&ceiling()
            {
                static thread_local Ceiling *current = nullptr;
                return current;
            }
        }
    }

    template <>
    class Vector<detail::re::Frame, HeapAlloc>
    {
    public:
        Vector() noexcept;
        ~Vector();
        Vector(const Vector &) = delete;
        Vector &operator=(const Vector &) = delete;

        void reserve(std::size_t) noexcept {}
        void clear() noexcept;
        bool empty() const noexcept;
        std::size_t size() const noexcept;
        void resize(std::size_t n) noexcept; /* only ever shorter */
        detail::re::Frame &back() noexcept;
        void pop_back() noexcept;
        void push_back(const detail::re::Frame &f);
        detail::re::Frame &operator[](std::size_t i) noexcept;
        const detail::re::Frame &operator[](std::size_t i) const noexcept;

    private:
        static constexpr std::size_t kInlineBytes = 32 * (8 + 2 * sizeof(std::size_t));
        detail::re::Frame *data_;
        detail::re::Frame *end_;
        detail::re::Frame *cap_;
        alignas(std::size_t) unsigned char room_[kInlineBytes];

        bool grow();
    };
}

#include <ct/regex.hpp>

namespace ct
{
    using ReFrame = detail::re::Frame;

    inline Vector<ReFrame, HeapAlloc>::Vector() noexcept
        : data_(reinterpret_cast<ReFrame *>(room_)), end_(data_), cap_(data_ + kInlineBytes / sizeof(ReFrame))
    {
    }
    inline Vector<ReFrame, HeapAlloc>::~Vector()
    {
        if (static_cast<void *>(data_) != static_cast<void *>(room_))
            std::free(data_);
    }
    inline void Vector<ReFrame, HeapAlloc>::clear() noexcept { end_ = data_; }
    inline bool Vector<ReFrame, HeapAlloc>::empty() const noexcept { return end_ == data_; }
    inline std::size_t Vector<ReFrame, HeapAlloc>::size() const noexcept { return static_cast<std::size_t>(end_ - data_); }
    inline void Vector<ReFrame, HeapAlloc>::resize(std::size_t n) noexcept { end_ = data_ + n; }
    inline ReFrame &Vector<ReFrame, HeapAlloc>::back() noexcept { return end_[-1]; }
    inline void Vector<ReFrame, HeapAlloc>::pop_back() noexcept { --end_; }
    inline ReFrame &Vector<ReFrame, HeapAlloc>::operator[](std::size_t i) noexcept { return data_[i]; }
    inline const ReFrame &Vector<ReFrame, HeapAlloc>::operator[](std::size_t i) const noexcept { return data_[i]; }

    inline void Vector<ReFrame, HeapAlloc>::push_back(const ReFrame &f)
    {
        if (end_ == cap_)
        {
            const ReFrame copy = f;
            if (grow())
                *end_++ = copy;
            return;
        }
        *end_++ = f;
    }

    /* The ops of a program being stopped: no such instruction, so the runner takes its `default` and fails */
    constexpr unsigned char kReStopped = 0x80;

    ZEN_NOINLINE inline bool Vector<ReFrame, HeapAlloc>::grow()
    {
        static_assert(sizeof(ReFrame) == 8 + 2 * sizeof(std::size_t), "room_ is sized for the engine's Frame");
        detail::re::Ceiling *const top = detail::re::ceiling();
        const std::size_t n = size();
        std::size_t want = n * 2;
        if (want > top->max_frames)
            want = top->max_frames;
        ReFrame *block = nullptr;
        if (want > n)
        {
            const bool own = static_cast<void *>(data_) != static_cast<void *>(room_);
            block = static_cast<ReFrame *>(std::realloc(own ? data_ : nullptr, want * sizeof(ReFrame)));
            if (block && !own)
                std::memcpy(static_cast<void *>(block), room_, n * sizeof(ReFrame));
        }
        if (!block)
        {
            end_ = data_;
            if (!top->hit)
            {
                top->hit = true;
                Vector<detail::re::Inst> &code = top->program->code;
                for (std::size_t i = 0; i < code.size(); ++i)
                    code[i].op |= kReStopped;
            }
            return false;
        }
        data_ = block;
        end_ = block + n;
        cap_ = block + want;
        return true;
    }
}

namespace zen
{
    namespace engine = ct::detail::re;
}

#undef re

namespace zen
{
    namespace
    {
        /* =========================================================
        ** what a pattern compiles to
        ** ========================================================= */

        /* Python's flag values */
        enum
        {
            RE_TEMPLATE = 1,
            RE_I = 2,
            RE_L = 4,
            RE_M = 8,
            RE_S = 16,
            RE_U = 32,
            RE_X = 64,
            RE_DEBUG = 128,
            RE_A = 256
        };

        ZEN_SMALL_BEGIN
        struct Group
        {
            ct::String name;     /* "" when it has none */
            int32_t slot = 0;    /* its number in the engine */
            int32_t closes = -1; /* the order of its ')' among the groups; -1 while it is open */
        };

        struct ReError
        {
            enum Kind
            {
                NONE,
                RE,       /* re.error */
                OVERFLOW_, /* OverflowError */
                VALUE,    /* ValueError */
                INDEX     /* IndexError */
            };
            Kind kind = NONE;
            ct::String msg;
            size_t pos = 0;
            bool has_pos = false;
        };

        struct PatternData
        {
            engine::Program program;
            ct::Vector<Group> groups; /* groups[0] is the whole match */
            int64_t flags = 0;        /* as Pattern.flags gives them */
            int64_t asked = 0;        /* the flags argument it was compiled with: part of the cache key */
            bool looped = false;      /* a group sits inside a repeat, so groups may close in any order */
        };

        void append_repr(VM *vm, ct::String &out, const char *p, size_t n)
        {
            zen_append_value(vm, out, val_obj((Obj *)create_string(&vm->get_gc(), p, (int)n)), true);
        }

        void append_int(ct::String &out, int64_t v)
        {
            char buf[24];
            out.append(buf, (size_t)int_to_cstr(v, buf));
        }

        bool ascii_letter(unsigned char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }
        bool ascii_digit(unsigned char c) { return c >= '0' && c <= '9'; }
        bool octal_digit(unsigned char c) { return c >= '0' && c <= '7'; }
        bool pattern_space(unsigned char c)
        {
            return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\v' || c == '\f';
        }

        bool all_digits(ct::StringView s)
        {
            for (size_t i = 0; i < s.size(); i++)
                if (!ascii_digit((unsigned char)s[i]))
                    return false;
            return !s.empty();
        }

        /* str.isidentifier(); any character past ASCII counts as a letter */
        bool identifier(ct::StringView s)
        {
            for (size_t i = 0; i < s.size(); i++)
            {
                const unsigned char c = (unsigned char)s[i];
                if (!(c >= 0x80 || c == '_' || ascii_letter(c) || (i > 0 && ascii_digit(c))))
                    return false;
            }
            return !s.empty();
        }

        /* the value of a string of digits, saturated */
        uint64_t digits_value(ct::StringView s)
        {
            uint64_t v = 0;
            for (size_t i = 0; i < s.size(); i++)
                if (v < ((uint64_t)1 << 56))
                    v = v * 10 + (uint64_t)(s[i] - '0');
            return v;
        }

        /* =========================================================
        ** Tokenizer: one token of look-ahead, a character or a backslash with the character after it
        ** (_parser.py, class Tokenizer). The first error stays; after it every token is the end.
        ** ========================================================= */

        class Tokenizer
        {
        public:
            Tokenizer(VM *v, ct::StringView s, ReError *e) : vm(v), text(s), err(e) { advance(); }

            VM *vm;
            ct::StringView text;
            ReError *err;
            size_t at = 0;  /* tell(): where `next` starts */
            size_t len = 0; /* 0: the end */

            bool failed() const { return err->kind != ReError::NONE; }
            bool end() const { return len == 0; }
            bool is(char c) const { return len == 1 && text[at] == c; }
            unsigned char first() const { return len ? (unsigned char)text[at] : 0; }
            bool digit() const { return len == 1 && ascii_digit(first()); }
            bool octal() const { return len == 1 && octal_digit(first()); }

            void advance() { load(at + len); }
            void seek(size_t index) { load(index); }
            bool match(char c)
            {
                if (!is(c))
                    return false;
                advance();
                return true;
            }
            ct::StringView get()
            {
                const ct::StringView t = text.substr(at, len);
                advance();
                return t;
            }

            bool fail(size_t pos, const ct::String &msg, ReError::Kind kind = ReError::RE)
            {
                if (!failed())
                {
                    err->kind = kind;
                    err->msg = msg;
                    err->pos = pos;
                    err->has_pos = kind == ReError::RE;
                }
                len = 0;
                return false;
            }
            bool fail(size_t pos, const char *msg) { return fail(pos, ct::String(msg)); }
            bool fail_text(size_t pos, const char *msg, ct::StringView tail)
            {
                ct::String m(msg);
                m.append(tail.data(), tail.size());
                return fail(pos, m);
            }
            bool fail_repr(size_t pos, const char *msg, ct::StringView tail, ReError::Kind kind = ReError::RE)
            {
                ct::String m(msg);
                append_repr(vm, m, tail.data(), tail.size());
                return fail(pos, m, kind);
            }
            bool fail_int(size_t pos, const char *msg, int64_t v)
            {
                ct::String m(msg);
                append_int(m, v);
                return fail(pos, m);
            }

            /* getuntil(): the text up to `stop`, which is taken too */
            bool until(char stop, const char *what, ct::StringView *out)
            {
                const size_t start = at;
                for (;;)
                {
                    if (end())
                    {
                        if (failed())
                            return false;
                        if (at == start)
                            return fail_text(at, "missing ", ct::StringView(what, strlen(what)));
                        const char m[] = {'m', 'i', 's', 's', 'i', 'n', 'g', ' ', stop, 0};
                        ct::String msg(m);
                        msg += ", unterminated name";
                        return fail(start, msg);
                    }
                    if (is(stop))
                        break;
                    advance();
                }
                const size_t stop_at = at;
                advance();
                if (failed())
                    return false;
                if (stop_at == start)
                    return fail_text(start, "missing ", ct::StringView(what, strlen(what)));
                *out = text.substr(start, stop_at - start);
                return true;
            }

        private:
            static size_t char_length(ct::StringView s, size_t i)
            {
                std::uint32_t cp;
                return engine::utf8_decode(s.data(), s.size(), i, cp);
            }
            void load(size_t index)
            {
                at = index;
                len = 0;
                if (failed() || index >= text.size())
                    return;
                if (text[index] != '\\')
                {
                    len = char_length(text, index);
                    return;
                }
                if (index + 1 >= text.size())
                {
                    fail(text.size() - 1, "bad escape (end of pattern)");
                    return;
                }
                len = 1 + char_length(text, index + 1);
            }
        };

        unsigned engine_flags(int64_t f)
        {
            return (f & RE_I ? engine::F_IgnoreCase : 0u) | (f & RE_M ? engine::F_Multiline : 0u) |
                   (f & RE_S ? engine::F_DotAll : 0u);
        }

        /* =========================================================
        ** Translator: _parser.py's parse(), with its recursion on groups turned into a stack of levels.
        ** ========================================================= */

        class Translator
        {
        public:
            Translator(VM *vm, ct::StringView pattern, int64_t flags, PatternData *data, ReError *err)
                : src_(vm, pattern, err), flags_(flags), verbose_((flags & RE_X) != 0), data_(data)
            {
            }

            ct::String out;
            int64_t flags() const { return flags_; }
            bool has_conditions() const { return !conditions_.empty(); }

            /* Second reading of a pattern with (?(1)...): the groups they ask about get a mark (see open_condition). */
            void mark_groups(const Translator &before)
            {
                marked_.resize(before.data_->groups.size(), 0);
                for (size_t i = 0; i < before.conditions_.size(); i++)
                    marked_[(size_t)before.conditions_[i].group] = 1;
            }

            bool run()
            {
                data_->groups.clear();
                data_->groups.push_back(Group());
                data_->looped = false;
                for (;;)
                {
                    if (src_.failed())
                        return false;
                    if (src_.end() || src_.is(')'))
                    {
                        if (levels_.empty())
                            break;
                        if (src_.end())
                            return src_.fail(levels_.back().start, "missing ), unterminated subpattern");
                        src_.advance();
                        close_level();
                        continue;
                    }
                    if (src_.is('|'))
                    {
                        branch();
                        continue;
                    }
                    item();
                }
                return finish();
            }

        private:
            enum Last
            {
                NOTHING,
                AT, /* an anchor: cannot repeat */
                REPEAT,
                OTHER
            };
            enum Kind
            {
                GROUP,
                PLAIN,
                LOOK,
                COND
            };
            struct Level
            {
                Kind kind;
                bool verbose;     /* of the level around */
                bool in_behind;   /* this level starts the lookbehind */
                bool second;      /* COND: past its '|' */
                int32_t group;    /* GROUP: its number; COND: the one it asks about */
                size_t start;     /* of its '(' in the pattern */
                size_t item_out;  /* of its '(' in the output */
                size_t item_groups;
            };
            struct Condition
            {
                int64_t group;
                size_t pos; /* npos: by name, nothing more to check */
            };

            Tokenizer src_;
            int64_t flags_;
            bool verbose_;
            PatternData *data_;
            ct::Vector<Level> levels_;
            ct::Vector<Condition> conditions_;
            ct::Vector<unsigned char> marked_;
            ct::Vector<int32_t> marks_; /* per group: the engine's number of its mark */
            int32_t slots_ = 0;         /* groups opened in the engine */
            int32_t closed_ = 0;
            int32_t behind_ = -1; /* inside a lookbehind: how many groups there were at its start, counting group 0 */
            Last last_ = NOTHING;
            size_t last_out_ = 0;      /* where the last item starts in `out` */
            size_t last_groups_ = 0;   /* how many groups there were before it */
            bool first_branch_ = true; /* still in the first alternative of the whole pattern */

            void begin_item(Last kind)
            {
                last_ = kind;
                last_out_ = out.size();
                last_groups_ = data_->groups.size();
            }

            void put_number(std::uint32_t v) { out.append((const char *)&v, sizeof v); }
            void put_char(std::uint32_t cp)
            {
                out += 'L';
                put_number(cp);
            }

            static std::uint32_t code_point(ct::StringView token, size_t from)
            {
                std::uint32_t cp = 0;
                engine::utf8_decode(token.data(), token.size(), from, cp);
                return cp;
            }

            /* ---- escapes ---- */

            struct Escape
            {
                enum
                {
                    CHAR,
                    CLASS,
                    ANCHOR,
                    BACKREF
                } kind;
                std::uint32_t cp;
                char letter;
                int32_t group;
            };

            /* _escape and _class_escape. `token` is already taken; `start` is where it is. */
            bool escape(ct::StringView token, size_t start, bool in_class, Escape *e)
            {
                const unsigned char c = (unsigned char)token[1];
                e->kind = Escape::CHAR;
                e->letter = (char)c;
                if (token.size() == 2)
                {
                    static const char kNames[] = "abfnrtv\\";
                    static const char kValues[] = "\a\b\f\n\r\t\v\\";
                    const char *simple = (const char *)memchr(kNames, c, 8);
                    if (simple && (in_class || c != 'b'))
                    {
                        e->cp = (unsigned char)kValues[simple - kNames];
                        return true;
                    }
                    if (memchr("dDsSwW", c, 6))
                    {
                        e->kind = Escape::CLASS;
                        return true;
                    }
                    if (!in_class && memchr("AbBZ", c, 4))
                    {
                        e->kind = Escape::ANCHOR;
                        return true;
                    }
                }
                if (c == 'x')
                    return hex_escape(start, 2, e);
                if (c == 'u')
                    return hex_escape(start, 4, e);
                if (c == 'U')
                    return hex_escape(start, 8, e);
                if (c == 'N')
                {
                    if (!src_.match('{'))
                        return src_.fail(src_.at, "missing {");
                    ct::StringView name;
                    if (!src_.until('}', "character name", &name))
                        return false;
                    return src_.fail(start, "\\N{...} is not supported: write the character or its \\u escape");
                }
                if (in_class ? octal_digit(c) : c == '0')
                {
                    std::uint32_t v = (std::uint32_t)(c - '0');
                    for (int i = 0; i < 2 && src_.octal(); i++, src_.advance())
                        v = v * 8 + (std::uint32_t)(src_.first() - '0');
                    if (src_.failed())
                        return false;
                    if (v > 0377)
                        return bad_octal(start);
                    e->cp = v;
                    return true;
                }
                if (!in_class && ascii_digit(c))
                {
                    int32_t v = c - '0';
                    if (src_.digit())
                    {
                        const unsigned char d = src_.first();
                        src_.advance();
                        if (octal_digit(c) && octal_digit(d) && src_.octal())
                        {
                            e->cp = (std::uint32_t)((c - '0') * 64 + (d - '0') * 8 + (src_.first() - '0'));
                            src_.advance();
                            if (src_.failed())
                                return false;
                            return e->cp <= 0377 || bad_octal(start);
                        }
                        v = v * 10 + (d - '0');
                    }
                    if (src_.failed())
                        return false;
                    if ((size_t)v >= data_->groups.size())
                        return src_.fail_int(start + 1, "invalid group reference ", v);
                    if (data_->groups[(size_t)v].closes < 0)
                        return src_.fail(start, "cannot refer to an open group");
                    if (!check_behind(v))
                        return false;
                    e->kind = Escape::BACKREF;
                    e->group = v;
                    return true;
                }
                if (token.size() == 2 && !ascii_letter(c) && !ascii_digit(c))
                {
                    e->cp = c;
                    return true;
                }
                if (c >= 0x80)
                {
                    e->cp = code_point(token, 1);
                    return true;
                }
                return bad_escape(start);
            }

            bool bad_escape(size_t start)
            {
                return !src_.failed() && src_.fail_text(start, "bad escape ", src_.text.substr(start, src_.at - start));
            }
            bool bad_octal(size_t start)
            {
                ct::String m("octal escape value ");
                m.append(src_.text.data() + start, src_.at - start);
                m += " outside of range 0-0o377";
                return src_.fail(start, m);
            }
            bool hex_escape(size_t start, int digits, Escape *e)
            {
                std::uint32_t v = 0;
                int n = 0;
                for (; n < digits && src_.len == 1 && engine::hex_value(src_.first()) >= 0; n++, src_.advance())
                    v = (v << 4) | (std::uint32_t)engine::hex_value(src_.first());
                if (src_.failed())
                    return false;
                if (n < digits)
                    return src_.fail_text(start, "incomplete escape ", src_.text.substr(start, src_.at - start));
                if (v > 0x10FFFF)
                    return bad_escape(start);
                e->cp = v;
                return true;
            }

            /* State.checklookbehindgroup */
            bool check_behind(int64_t group)
            {
                if (behind_ < 0)
                    return true;
                if ((size_t)group >= data_->groups.size() || data_->groups[(size_t)group].closes < 0)
                    return src_.fail(src_.at, "cannot refer to an open group");
                if (group >= behind_)
                    return src_.fail(src_.at, "cannot refer to group defined in the same lookbehind subpattern");
                return true;
            }

            void put_backref(int32_t slot)
            {
                out += 'R';
                put_number((std::uint32_t)slot);
            }

            void put_group_open()
            {
                ++slots_;
                out += "(c";
            }

            /* ---- one item of a sequence ---- */

            void item()
            {
                const size_t start = src_.at;
                const ct::StringView t = src_.get();
                if (src_.failed())
                    return;
                const char c = t[0];
                if (verbose_)
                {
                    if (pattern_space((unsigned char)c))
                        return;
                    if (c == '#')
                    {
                        while (!src_.end())
                            if (src_.get()[0] == '\n')
                                break;
                        return;
                    }
                }
                switch (c)
                {
                case '\\':
                {
                    Escape e;
                    if (!escape(t, start, false, &e))
                        return;
                    begin_item(e.kind == Escape::ANCHOR ? AT : OTHER);
                    if (e.kind == Escape::CHAR)
                        put_char(e.cp);
                    else if (e.kind == Escape::BACKREF)
                        put_backref(data_->groups[(size_t)e.group].slot);
                    else
                    {
                        out += '\\';
                        out += e.letter;
                    }
                    return;
                }
                case '[':
                    begin_item(OTHER);
                    char_class(start);
                    return;
                case '*':
                case '+':
                case '?':
                case '{':
                    repeat(c, start);
                    return;
                case '.':
                    begin_item(OTHER);
                    out += '.';
                    return;
                case '^':
                case '$':
                    begin_item(AT);
                    out += c;
                    return;
                case '(':
                    open(start);
                    return;
                default:
                    begin_item(OTHER);
                    put_char(code_point(t, 0));
                    return;
                }
            }

            bool class_member(ct::StringView t, size_t start, Escape *e)
            {
                if (t[0] == '\\')
                    return escape(t, start, true, e);
                e->kind = Escape::CHAR;
                e->cp = code_point(t, 0);
                return true;
            }
            void put_member(const Escape &e)
            {
                if (e.kind == Escape::CHAR)
                    put_char(e.cp);
                else
                {
                    out += '\\';
                    out += e.letter;
                }
            }

            void char_class(size_t here)
            {
                out += src_.match('^') ? '!' : '[';
                for (bool any = false;; any = true)
                {
                    const size_t start = src_.at;
                    const ct::StringView t = src_.get();
                    if (src_.failed())
                        return;
                    if (t.empty())
                    {
                        src_.fail(here, "unterminated character set");
                        return;
                    }
                    if (t[0] == ']' && any)
                        break;
                    Escape lo;
                    if (!class_member(t, start, &lo))
                        return;
                    if (!src_.match('-'))
                    {
                        if (src_.failed())
                            return;
                        put_member(lo);
                        continue;
                    }
                    const size_t hi_start = src_.at;
                    const ct::StringView that = src_.get();
                    if (src_.failed())
                        return;
                    if (that.empty())
                    {
                        src_.fail(here, "unterminated character set");
                        return;
                    }
                    if (that[0] == ']')
                    {
                        put_member(lo);
                        put_char('-');
                        break;
                    }
                    Escape hi;
                    if (!class_member(that, hi_start, &hi))
                        return;
                    if (lo.kind != Escape::CHAR || hi.kind != Escape::CHAR || hi.cp < lo.cp)
                    {
                        /* the message shows the first two characters of an escape, and counts back only those */
                        ct::String m("bad character range ");
                        m.append(t.data(), t.size());
                        m += '-';
                        m.append(that.data(), that.size());
                        src_.fail(src_.at - (t.size() + 1 + that.size()), m);
                        return;
                    }
                    out += '-';
                    put_number(lo.cp);
                    put_number(hi.cp);
                }
                out += ']';
            }

            /* Repeats past this many copies of the item: the engine never unrolls them (its kMaxUnroll). It finds that
            ** out with a product in `long`, which overflows where long has 32 bits; an item that may be empty is not
            ** unrolled at all, so the item gets a second alternative that never matches. */
            static constexpr uint64_t kUnroll = 2048;

            void repeat(char c, size_t start)
            {
                const uint64_t kMaxRepeat = 4294967295u; /* MAXREPEAT */
                const size_t here = src_.at;
                uint64_t min = 0, max = kMaxRepeat;
                if (c == '?')
                    max = 1;
                else if (c == '+')
                    min = 1;
                else if (c == '{')
                {
                    if (src_.is('}'))
                    {
                        begin_item(OTHER);
                        put_char('{');
                        return;
                    }
                    const size_t lo_at = src_.at;
                    while (src_.digit())
                        src_.advance();
                    const ct::StringView lo = src_.text.substr(lo_at, src_.at - lo_at);
                    ct::StringView hi = lo;
                    if (src_.match(','))
                    {
                        const size_t hi_at = src_.at;
                        while (src_.digit())
                            src_.advance();
                        hi = src_.text.substr(hi_at, src_.at - hi_at);
                    }
                    if (!src_.match('}'))
                    {
                        if (src_.failed())
                            return;
                        begin_item(OTHER);
                        put_char('{');
                        src_.seek(here);
                        return;
                    }
                    if (src_.failed())
                        return;
                    if (!lo.empty())
                        min = digits_value(lo);
                    if (!hi.empty())
                        max = digits_value(hi);
                    if ((!lo.empty() && min >= kMaxRepeat) || (!hi.empty() && max >= kMaxRepeat))
                    {
                        src_.fail(0, "the repetition number is too large", ReError::OVERFLOW_);
                        return;
                    }
                    if (max < min)
                    {
                        src_.fail(here, "min repeat greater than max repeat");
                        return;
                    }
                }
                if (last_ == NOTHING || last_ == AT)
                {
                    src_.fail(start, "nothing to repeat");
                    return;
                }
                if (last_ == REPEAT)
                {
                    src_.fail(start, "multiple repeat");
                    return;
                }
                last_ = REPEAT;
                if (max > 1 && data_->groups.size() > last_groups_)
                    data_->looped = true;

                /* the engine counts to 2**31 - 1: no text has more characters */
                const uint64_t kMost = 0x7FFFFFFF;
                const bool open_end = max > kMost;
                const uint64_t copies = open_end ? min : max;
                /* x{2,}+ never goes back into a finished copy of x, not even to reach the minimum; the engine's one
                ** does. It only shows when the item is a group. */
                if (min > 1 && src_.is('+') && out[last_out_] == '(')
                {
                    out.insert(last_out_, "(>");
                    out += ')';
                }
                if (copies > kUnroll)
                {
                    if (behind_ < 0)
                    {
                        out.insert(last_out_, "(:");
                        out += "|(1))";
                    }
                    else if (copies > 65535)
                    {
                        src_.fail(0, "the repetition number is too large", ReError::OVERFLOW_);
                        return;
                    }
                }
                out += '{';
                put_number((std::uint32_t)(min > kMost ? kMost : min));
                put_number(open_end ? 0xFFFFFFFFu : (std::uint32_t)max);
                const char mode = src_.match('?') ? engine::R_Lazy : src_.match('+') ? engine::R_Possessive : engine::R_Greedy;
                out += mode;
            }

            /* ---- groups ---- */

            void push_level(Kind kind, size_t start, int32_t group = 0)
            {
                Level l;
                l.kind = kind;
                l.verbose = verbose_;
                l.in_behind = false;
                l.second = false;
                l.group = group;
                l.start = start;
                l.item_out = last_out_;
                l.item_groups = last_groups_;
                levels_.push_back(l);
                last_ = NOTHING;
            }

            void close_level()
            {
                const Level l = levels_.back();
                levels_.pop_back();
                if (l.kind == GROUP)
                {
                    Group &g = data_->groups[(size_t)l.group];
                    g.closes = closed_++;
                    if ((size_t)l.group < marked_.size() && marked_[(size_t)l.group])
                    {
                        out += ')';
                        put_group_open();
                        marks_.resize(data_->groups.size(), 0);
                        marks_[(size_t)l.group] = slots_;
                        out += ')';
                    }
                }
                else if (l.kind == COND && !l.second)
                    put_condition_else(l.group);
                out += ')';
                if (l.in_behind)
                    behind_ = -1;
                verbose_ = l.verbose;
                last_ = OTHER;
                last_out_ = l.item_out;
                last_groups_ = l.item_groups;
            }

            void branch()
            {
                if (!levels_.empty() && levels_.back().kind == COND)
                {
                    Level &l = levels_.back();
                    if (l.second)
                    {
                        src_.fail(src_.at, "conditional backref with more than two branches");
                        return;
                    }
                    l.second = true;
                    put_condition_else(l.group);
                }
                else
                    out += '|';
                src_.advance();
                last_ = NOTHING;
                if (levels_.empty())
                {
                    verbose_ = (flags_ & RE_X) != 0;
                    first_branch_ = false;
                }
            }

            bool check_name(ct::StringView name, size_t start)
            {
                return identifier(name) || src_.fail_repr(start, "bad character in group name ", name);
            }
            int32_t group_named(ct::StringView name) const
            {
                for (size_t g = 1; g < data_->groups.size(); g++)
                    if (ct::StringView(data_->groups[g].name) == name)
                        return (int32_t)g;
                return -1;
            }

            void open_group(ct::StringView name, size_t name_at, size_t start)
            {
                const int32_t gid = (int32_t)data_->groups.size();
                if (!name.empty())
                {
                    const int32_t was = group_named(name);
                    if (was >= 0)
                    {
                        ct::String m("redefinition of group name ");
                        append_repr(src_.vm, m, name.data(), name.size());
                        m += " as group ";
                        append_int(m, gid);
                        m += "; was group ";
                        append_int(m, was);
                        src_.fail(name_at, m);
                        return;
                    }
                }
                begin_item(OTHER);
                put_group_open();
                if ((size_t)gid < marked_.size() && marked_[(size_t)gid])
                    out += "(:";
                Group g;
                g.name = ct::String(name.data(), name.size());
                g.slot = slots_;
                data_->groups.push_back(g);
                push_level(GROUP, start, gid);
            }

            void open(size_t start)
            {
                if (!src_.match('?'))
                {
                    if (!src_.failed())
                        open_group(ct::StringView(), 0, start);
                    return;
                }
                const size_t option_at = src_.at;
                const ct::StringView t = src_.get();
                if (src_.failed())
                    return;
                if (t.empty())
                {
                    src_.fail(src_.at, "unexpected end of pattern");
                    return;
                }
                switch (t[0])
                {
                case 'P':
                    open_python(start);
                    return;
                case ':':
                    begin_item(OTHER);
                    out += "(:";
                    push_level(PLAIN, start);
                    return;
                case '>':
                    begin_item(OTHER);
                    out += "(>";
                    push_level(PLAIN, start);
                    return;
                case '#':
                    for (;;)
                    {
                        if (src_.end())
                        {
                            src_.fail(start, "missing ), unterminated comment");
                            return;
                        }
                        if (src_.get()[0] == ')')
                            return;
                    }
                case '=':
                case '!':
                    open_look(start, t[0], false);
                    return;
                case '<':
                {
                    const size_t at = src_.at;
                    const ct::StringView side = src_.get();
                    if (src_.failed())
                        return;
                    if (side.empty())
                        src_.fail(src_.at, "unexpected end of pattern");
                    else if (side[0] != '=' && side[0] != '!')
                        src_.fail_text(at - 2, "unknown extension ?<", side);
                    else
                        open_look(start, side[0], true);
                    return;
                }
                case '(':
                    open_condition(start);
                    return;
                default:
                    if (t[0] == '-' || flag_of(t))
                        open_flags(start, t);
                    else
                        src_.fail_text(option_at - 1, "unknown extension ?", t);
                    return;
                }
            }

            void open_look(size_t start, char side, bool behind)
            {
                begin_item(OTHER);
                out += '(';
                out += (char)('0' + (behind ? 2 : 0) + (side == '!'));
                push_level(LOOK, start);
                if (behind && behind_ < 0)
                {
                    behind_ = (int32_t)data_->groups.size();
                    levels_.back().in_behind = true;
                }
            }

            void open_python(size_t start)
            {
                if (src_.match('<'))
                {
                    const size_t name_at = src_.at;
                    ct::StringView name;
                    if (src_.until('>', "group name", &name) && check_name(name, name_at))
                        open_group(name, name_at, start);
                    return;
                }
                if (src_.match('='))
                {
                    const size_t name_at = src_.at;
                    ct::StringView name;
                    if (!src_.until(')', "group name", &name) || !check_name(name, name_at))
                        return;
                    const int32_t g = group_named(name);
                    if (g < 0)
                        src_.fail_repr(name_at, "unknown group name ", name);
                    else if (data_->groups[(size_t)g].closes < 0)
                        src_.fail(name_at, "cannot refer to an open group");
                    else if (check_behind(g))
                    {
                        begin_item(OTHER);
                        put_backref(data_->groups[(size_t)g].slot);
                    }
                    return;
                }
                const size_t at = src_.at;
                const ct::StringView t = src_.get();
                if (src_.failed())
                    return;
                if (t.empty())
                    src_.fail(src_.at, "unexpected end of pattern");
                else
                    src_.fail_text(at - 2, "unknown extension ?P", t);
            }

            /* (?(1)yes|no). The engine has no such test. A group asked about gets a second one after its text, `()`,
            ** which has matched exactly when the group has; `\N` of an empty group matches nothing and goes on, and
            ** fails when the group has not matched: (?:\Nyes|(?!\N)no). */
            void open_condition(size_t start)
            {
                const size_t name_at = src_.at;
                ct::StringView name;
                if (!src_.until(')', "group name", &name))
                    return;
                Condition cond;
                cond.pos = (size_t)-1;
                if (!all_digits(name))
                {
                    if (!check_name(name, name_at))
                        return;
                    cond.group = group_named(name);
                    if (cond.group < 0)
                    {
                        src_.fail_repr(name_at, "unknown group name ", name);
                        return;
                    }
                }
                else
                {
                    const uint64_t n = digits_value(name);
                    if (n == 0)
                    {
                        src_.fail(name_at, "bad group number");
                        return;
                    }
                    if (n >= 1073741823u) /* MAXGROUPS */
                    {
                        ct::String m("invalid group reference ");
                        size_t zeros = 0;
                        while (name[zeros] == '0')
                            zeros++;
                        m.append(name.data() + zeros, name.size() - zeros);
                        src_.fail(name_at, m);
                        return;
                    }
                    cond.group = (int64_t)n;
                    cond.pos = name_at;
                }
                if (!check_behind(cond.group))
                    return;
                begin_item(OTHER);
                out += "(:";
                if (!marked_.empty())
                {
                    if ((size_t)cond.group >= marks_.size() || marks_[(size_t)cond.group] == 0)
                    {
                        src_.fail(start, "a condition on a group that closes after it is not supported");
                        return;
                    }
                    put_backref(marks_[(size_t)cond.group]);
                }
                conditions_.push_back(cond);
                push_level(COND, start, (int32_t)cond.group);
            }
            void put_condition_else(int32_t group)
            {
                out += "|(1";
                if (!marked_.empty())
                    put_backref(marks_[(size_t)group]);
                out += ')';
            }

            static int64_t flag_of(ct::StringView t)
            {
                if (t.size() != 1)
                    return 0;
                switch (t[0])
                {
                case 'i':
                    return RE_I;
                case 'L':
                    return RE_L;
                case 'm':
                    return RE_M;
                case 's':
                    return RE_S;
                case 'x':
                    return RE_X;
                case 'a':
                    return RE_A;
                case 'u':
                    return RE_U;
                case 't':
                    return RE_TEMPLATE;
                default:
                    return 0;
                }
            }
            /* str.isalpha(), near enough to choose between two messages: past ASCII everything is a
               letter except the blocks of signs, arrows, symbols and emoji */
            static bool alpha(ct::StringView t)
            {
                uint32_t cp = 0;
                engine::utf8_decode(t.data(), t.size(), 0, cp);
                if (cp < 0x80)
                    return ascii_letter((unsigned char)cp);
                if (cp < 0xC0)
                    return cp == 0xAA || cp == 0xB5 || cp == 0xBA;
                return !(cp == 0xD7 || cp == 0xF7 || (cp >= 0x2000 && cp <= 0x2070) || (cp >= 0x20A0 && cp <= 0x20FF) ||
                         (cp >= 0x2190 && cp <= 0x2BFF) || (cp >= 0x1F000 && cp <= 0x1FAFF));
            }

            /* _parse_flags, and what _parse does with its answer */
            void open_flags(size_t start, ct::StringView t)
            {
                int64_t add = 0, del = 0;
                size_t at = src_.at;
                if (t[0] != '-')
                {
                    for (;;)
                    {
                        const int64_t flag = flag_of(t);
                        if (flag == RE_L)
                        {
                            src_.fail(src_.at, "bad inline flags: cannot use 'L' flag with a str pattern");
                            return;
                        }
                        add |= flag;
                        if ((flag & (RE_A | RE_U)) && (add & (RE_A | RE_U)) != flag)
                        {
                            src_.fail(src_.at, "bad inline flags: flags 'a', 'u' and 'L' are incompatible");
                            return;
                        }
                        at = src_.at;
                        t = src_.get();
                        if (src_.failed())
                            return;
                        if (t.empty())
                        {
                            src_.fail(src_.at, "missing -, : or )");
                            return;
                        }
                        if (t[0] == ')' || t[0] == '-' || t[0] == ':')
                            break;
                        if (!flag_of(t))
                        {
                            src_.fail(at, alpha(t) ? "unknown flag" : "missing -, : or )");
                            return;
                        }
                    }
                }
                if (t[0] == ')')
                {
                    flags_ |= add;
                    if (!levels_.empty() || !first_branch_ || last_ != NOTHING)
                    {
                        src_.fail(start, "global flags not at the start of the expression");
                        return;
                    }
                    verbose_ = (flags_ & RE_X) != 0;
                    return;
                }
                if (add & RE_TEMPLATE)
                {
                    src_.fail(src_.at - 1, "bad inline flags: cannot turn on global flag");
                    return;
                }
                if (t[0] == '-')
                {
                    at = src_.at;
                    t = src_.get();
                    if (src_.failed())
                        return;
                    if (t.empty())
                    {
                        src_.fail(src_.at, "missing flag");
                        return;
                    }
                    if (!flag_of(t))
                    {
                        src_.fail(at, alpha(t) ? "unknown flag" : "missing flag");
                        return;
                    }
                    for (;;)
                    {
                        const int64_t flag = flag_of(t);
                        if (flag & (RE_A | RE_U | RE_L))
                        {
                            src_.fail(src_.at, "bad inline flags: cannot turn off flags 'a', 'u' and 'L'");
                            return;
                        }
                        del |= flag;
                        at = src_.at;
                        t = src_.get();
                        if (src_.failed())
                            return;
                        if (t.empty())
                        {
                            src_.fail(src_.at, "missing :");
                            return;
                        }
                        if (t[0] == ':')
                            break;
                        if (!flag_of(t))
                        {
                            src_.fail(at, alpha(t) ? "unknown flag" : "missing :");
                            return;
                        }
                    }
                }
                if (del & RE_TEMPLATE)
                {
                    src_.fail(src_.at - 1, "bad inline flags: cannot turn off global flag");
                    return;
                }
                if (add & del)
                {
                    src_.fail(src_.at - 1, "bad inline flags: flag turned on and off");
                    return;
                }
                begin_item(OTHER);
                out += "(f";
                out += (char)engine_flags(add);
                out += (char)engine_flags(del);
                push_level(PLAIN, start);
                verbose_ = (verbose_ || (add & RE_X)) && !(del & RE_X);
            }
            /* fix_flags, then what parse() checks once everything is read */
            bool finish()
            {
                if (flags_ & RE_L)
                    return src_.fail(0, "cannot use LOCALE flag with a str pattern", ReError::VALUE);
                if (!(flags_ & RE_A))
                    flags_ |= RE_U;
                else if (flags_ & RE_U)
                    return src_.fail(0, "ASCII and UNICODE flags are incompatible", ReError::VALUE);
                if (!src_.end())
                    return src_.fail(src_.at, "unbalanced parenthesis");
                for (size_t i = 0; i < conditions_.size(); i++)
                    if (conditions_[i].pos != (size_t)-1 && (size_t)conditions_[i].group >= data_->groups.size())
                        return src_.fail_int(conditions_[i].pos, "invalid group reference ", conditions_[i].group);
                return true;
            }
        };

        /* What the Translator writes, read into the engine's nodes. It is no pattern any more, so nothing in it can be
        ** wrong but its depth, and it takes a tenth of the code of the engine's own parser:
        **   L cp        a character                \ letter    an anchor or a class (\b, \d); . ^ $ stand as they are
        **   [ or !      a class (!: negated): L cp, - lo hi, \ letter, and then ]
        **   { min max mode   the item before it, repeated; max -1: no end
        **   R slot      the text of a group        |   the next alternative
        **   ( kind ... )     c: captures  : plain  > atomic  0 to 3: engine::LookKind  f on off: flags
        ** The numbers are four bytes. */
        class Reader
        {
        public:
            const char *error = nullptr;

            Reader(const char *text, unsigned flags, engine::Program &program, ct::Vector<engine::Node> &nodes)
                : p_(text), flags_(flags), program_(program), nodes_(nodes)
            {
            }

            /* The node of what stands up to a ')' or the end, or -1 with `error` set. */
            int alternatives()
            {
                if (++depth_ > 200)
                    return fail("pattern nesting too deep");
                int all = sequence();
                if (all >= 0 && *p_ == '|')
                {
                    int last = all;
                    all = node(engine::N_Alt);
                    nodes_[(size_t)all].child = last;
                    while (*p_ == '|')
                    {
                        ++p_;
                        const int next = sequence();
                        if (next < 0)
                            return -1;
                        nodes_[(size_t)last].next = next;
                        last = next;
                    }
                    all = one_class(all);
                }
                --depth_;
                return all;
            }

        private:
            const char *p_;
            unsigned flags_;
            engine::Program &program_;
            ct::Vector<engine::Node> &nodes_;
            int depth_ = 0;

            int fail(const char *message)
            {
                error = message;
                return -1;
            }
            int32_t number()
            {
                int32_t v;
                memcpy(&v, p_, sizeof v);
                p_ += sizeof v;
                return v;
            }
            int node(std::uint8_t kind, int32_t a = 0, int32_t b = 0, std::uint8_t flag = 0)
            {
                engine::Node n;
                n.kind = kind;
                n.flag = flag;
                n.a = a;
                n.b = b;
                n.child = -1;
                n.next = -1;
                nodes_.push_back(n);
                return (int)nodes_.size() - 1;
            }
            int class_node(engine::CharClass &c)
            {
                program_.classes.push_back(static_cast<engine::CharClass &&>(c));
                return node(engine::N_Class, (int32_t)program_.classes.size() - 1);
            }

            int sequence()
            {
                const int all = node(engine::N_Concat);
                int last = -1;
                while (*p_ && *p_ != ')' && *p_ != '|')
                {
                    int one = atom();
                    if (one < 0)
                        return -1;
                    if (*p_ == '{')
                    {
                        ++p_;
                        const int32_t min = number(), max = number();
                        const int again = node(engine::N_Repeat, min, max, (std::uint8_t)*p_++);
                        nodes_[(size_t)again].child = one;
                        one = again;
                    }
                    if (last < 0)
                        nodes_[(size_t)all].child = one;
                    else
                        nodes_[(size_t)last].next = one;
                    last = one;
                }
                return all;
            }

            int atom()
            {
                const std::uint8_t fold = (flags_ & engine::F_IgnoreCase) != 0;
                const bool lines = (flags_ & engine::F_Multiline) != 0;
                const char c = *p_++;
                switch (c)
                {
                case 'L':
                    return node(engine::N_Char, number(), 0, fold);
                case 'R':
                    return node(engine::N_Backref, number(), 0, fold);
                case '.':
                    return node(engine::N_Any, 0, 0, (flags_ & engine::F_DotAll) != 0);
                case '^':
                    return node(engine::N_Assert, lines ? engine::As_BolMulti : engine::As_Bol);
                case '[':
                case '!':
                    return char_class(c == '!');
                case '$':
                    return node(engine::N_Assert, lines ? engine::As_EolMulti : engine::As_Eol);
                case '\\':
                {
                    static const char kAnchors[] = "AZbB"; /* in the order of the engine: As_Begin, As_End, As_WordB, ... */
                    const char *anchor = (const char *)memchr(kAnchors, *p_, 4);
                    if (anchor)
                    {
                        ++p_;
                        return node(engine::N_Assert, engine::As_Begin + (int32_t)(anchor - kAnchors));
                    }
                    engine::CharClass one;
                    add_letter(one);
                    return class_node(one);
                }
                default:
                    return group();
                }
            }

            int group()
            {
                const unsigned before = flags_;
                const char c = *p_++;
                std::uint8_t kind = engine::N_Group;
                int32_t a = -1, width_of = 0;
                if (c == 'c')
                {
                    a = (int32_t)++program_.ngroups;
                    if (a >= 1 << 15)
                        return fail("too many groups");
                }
                else if (c == 'f')
                {
                    flags_ |= (unsigned char)p_[0];
                    flags_ &= ~(unsigned)(unsigned char)p_[1];
                    p_ += 2;
                }
                else if (c == '>')
                {
                    kind = engine::N_Atomic;
                    a = 0;
                }
                else if (c != ':')
                {
                    kind = engine::N_Look;
                    a = c - '0';
                }
                const int body = alternatives();
                if (body < 0)
                    return -1;
                ++p_; /* the ')' */
                flags_ = before;
                if (kind == engine::N_Look && a >= engine::L_Behind)
                {
                    width_of = width(body);
                    if (width_of < 0)
                        return fail("look-behind requires fixed-width pattern");
                }
                const int n = node(kind, a, width_of);
                nodes_[(size_t)n].child = body;
                return n;
            }

            void add_letter(engine::CharClass &out)
            {
                const char c = *p_++;
                switch (c)
                {
                case 'd':
                    out.add_digit();
                    return;
                case 'D':
                    out.add_not_digit();
                    return;
                case 'w':
                    out.add_word();
                    return;
                case 'W':
                    out.add_not_word();
                    return;
                case 's':
                    out.add_space();
                    return;
                default:
                    out.add_not_space();
                    return;
                }
            }

            int char_class(bool negated)
            {
                engine::CharClass out;
                out.negated = negated;
                for (;;)
                {
                    const char c = *p_++;
                    if (c == ']')
                        break;
                    if (c == '\\')
                    {
                        add_letter(out);
                        continue;
                    }
                    const std::uint32_t lo = (std::uint32_t)number();
                    out.add(lo, c == '-' ? (std::uint32_t)number() : lo);
                }
                if (flags_ & engine::F_IgnoreCase)
                    out.fold_case();
                return class_node(out);
            }

            /* a|b|[cd]: one class does the work of the alternatives, without a choice to come back to. */
            int one_class(int all)
            {
                engine::CharClass merged;
                for (int c = nodes_[(size_t)all].child; c >= 0; c = nodes_[(size_t)c].next)
                {
                    const int item = nodes_[(size_t)c].child;
                    if (item < 0 || nodes_[(size_t)item].next >= 0)
                        return all;
                    const engine::Node &n = nodes_[(size_t)item];
                    if (n.kind == engine::N_Char && n.a < 128)
                    {
                        const std::uint32_t a = (std::uint32_t)n.a;
                        merged.add(a, a);
                        if (n.flag && ascii_letter((unsigned char)a))
                            merged.add(a ^ 32, a ^ 32);
                    }
                    else if (n.kind == engine::N_Class && !program_.classes[(size_t)n.a].negated)
                    {
                        const engine::CharClass &from = program_.classes[(size_t)n.a];
                        for (int i = 0; i < 8; i++)
                            merged.bits[i] |= from.bits[i];
                        for (size_t i = 0; i < from.ranges.size(); i++)
                            merged.ranges.push_back(from.ranges[i]);
                    }
                    else
                        return all;
                }
                return class_node(merged);
            }

            /* The characters it always takes, or -1 when that varies. */
            int width(int at) const
            {
                const engine::Node &n = nodes_[(size_t)at];
                const int64_t most = 0x7FFFFFFF;
                int64_t total = 0;
                switch (n.kind)
                {
                case engine::N_Char:
                case engine::N_Any:
                case engine::N_Class:
                    return 1;
                case engine::N_Concat:
                case engine::N_Alt:
                    for (int c = n.child; c >= 0; c = nodes_[(size_t)c].next)
                    {
                        const int w = width(c);
                        if (w < 0 || (n.kind == engine::N_Alt && c != n.child && w != total))
                            return -1;
                        total = n.kind == engine::N_Alt ? w : total + w;
                        if (total > most)
                            total = most;
                    }
                    return (int)total;
                case engine::N_Repeat:
                    total = width(n.child);
                    if (n.a != n.b || total < 0)
                        return -1;
                    total *= n.a;
                    return (int)(total > most ? most : total);
                case engine::N_Group:
                case engine::N_Atomic:
                    return width(n.child);
                case engine::N_Backref:
                    return -1;
                default:
                    return 0;
                }
            }
        };

        ZEN_NOINLINE bool compile_pattern(VM *vm, ct::StringView pattern, int64_t flags, PatternData *data, ReError *err)
        {
            Translator first(vm, pattern, flags, data, err);
            if (!first.run())
                return false;
            data->flags = first.flags();
            data->asked = flags;
            const ct::String *text = &first.out;
            Translator second(vm, pattern, flags, data, err);
            if (first.has_conditions())
            {
                second.mark_groups(first);
                if (!second.run())
                    return false;
                text = &second.out;
            }

            ct::Vector<engine::Node> nodes;
            nodes.reserve(text->size() / 5 + 4);
            Reader reader(text->c_str(), engine_flags(data->flags), data->program, nodes);
            const int root = reader.alternatives();
            if (root < 0)
            {
                err->kind = ReError::RE;
                err->msg = reader.error;
                err->has_pos = false;
                return false;
            }
            engine::Compiler compiler(data->program, nodes);
            compiler.compile(root);
            return true;
        }

        /* =========================================================
        ** Matcher: the engine's runner over one text
        ** ========================================================= */

        size_t stack_ceiling(VM *vm)
        {
            size_t bytes = sizeof(size_t) >= 8 ? (size_t)1 << 30 : (size_t)1 << 28;
            const GC &gc = vm->get_gc();
            if (gc.limit)
            {
                const size_t left = gc.limit > gc.bytes_allocated ? gc.limit - gc.bytes_allocated : 0;
                if (left < bytes)
                    bytes = left;
            }
            return bytes / sizeof(engine::Frame);
        }

        ZEN_SMALL_END
        class Matcher
        {
        public:
            enum Mode
            {
                SEARCH,
                MATCH,
                FULLMATCH
            };

            Matcher(PatternData *p, const char *s, size_t n) : program_(p->program), runner_(p->program, ct::StringView(s, n))
            {
            }

            /* 1: found (caps() has it), 0: not, -1: an error is raised and the Matcher is spent. `must_advance`: an
            ** empty match at `from` does not count (the one before ended there). */
            int run(VM *vm, Mode mode, size_t from, bool must_advance)
            {
                engine::Ceiling top;
                top.max_frames = stack_ceiling(vm);
                top.program = &program_;
                top.hit = false;
                engine::ceiling() = &top;
                bool found;
                if (mode == SEARCH)
                {
                    size_t start, end;
                    found = runner_.search(from, must_advance, start, end);
                }
                else
                    found = runner_.exec(from, mode == FULLMATCH, must_advance, from);
                engine::ceiling() = nullptr;
                if (top.hit)
                {
                    for (size_t i = 0; i < program_.code.size(); i++)
                        program_.code[i].op &= (std::uint8_t)~ct::kReStopped;
                    vm->runtime_error("MemoryError: this match needs more than %d MB to backtrack",
                                      (int)(top.max_frames * sizeof(engine::Frame) >> 20));
                    return -1;
                }
                return found ? 1 : 0;
            }
            const size_t *caps() const { return runner_.caps().data(); }

        private:
            engine::Program &program_;
            engine::Runner runner_;
        };

        const size_t kNoPos = (size_t)-1;

        /* =========================================================
        ** the module's state: one hidden global per VM, a list with the classes and the cache
        ** ========================================================= */

        const char kStateName[] = "__zen_re_state";
        enum
        {
            ST_PATTERN,
            ST_MATCH,
            ST_ITERATOR,
            ST_ERROR,
            ST_CACHE,
            kCacheSlots = 128, /* power of two; an entry lives in a pair of slots */
            ST_COUNT = ST_CACHE + kCacheSlots
        };

        ZEN_SMALL_BEGIN
        ObjArray *state_of(VM *vm)
        {
            /* where it was last time: right for as long as one VM runs on the thread, checked by name */
            static thread_local int hint = -1;
            const char *name = hint >= 0 && hint < vm->num_globals() ? vm->global_name(hint) : nullptr;
            if (!name || strcmp(name, kStateName) != 0)
                hint = vm->find_global(kStateName);
            const Value v = hint >= 0 ? vm->get_global(hint) : val_nil();
            if (is_array(v) && arr_count(as_array(v)) == ST_COUNT)
                return as_array(v);
            vm->runtime_error("RuntimeError: the state of the re module is gone");
            return nullptr;
        }

        ObjInstance *new_object(VM *vm, int which)
        {
            ObjArray *state = state_of(vm);
            if (!state)
                return nullptr;
            const Value k = state->data[which];
            if (!is_class(k))
            {
                vm->runtime_error("RuntimeError: the state of the re module is gone");
                return nullptr;
            }
            return new_instance(&vm->get_gc(), as_class(k));
        }

        /* A string kept in an object: `s += x` must copy it, not grow it in place. */
        Value shared(Value v)
        {
            if (is_string(v))
                v.as.obj->flags |= OBJ_FLAG_SHARED;
            return v;
        }

        /* =========================================================
        ** re.error
        ** ========================================================= */

        enum
        {
            ER_ARGS,
            ER_TRACE,
            ER_MSG,
            ER_PATTERN,
            ER_POS,
            ER_LINENO,
            ER_COLNO
        };

        /* error.__init__(msg, pattern=None, pos=None); the caller has the collector paused */
        void fill_error(VM *vm, ObjInstance *inst, Value msg, Value pattern, Value pos)
        {
            GC *gc = &vm->get_gc();
            Value text = msg, line = val_nil(), col = val_nil();
            if (is_string(pattern) && is_int(pos))
            {
                const char *s = as_string(pattern)->chars;
                const int64_t n = as_string(pattern)->length;
                const int64_t at = pos.as.integer < 0 ? 0 : pos.as.integer > n ? n : pos.as.integer;
                int64_t lines = 1, start = -1;
                for (int64_t i = 0; i < at; i++)
                    if (s[i] == '\n')
                    {
                        lines++;
                        start = i;
                    }
                line = val_int(lines);
                col = val_int(pos.as.integer - start);
                ct::String full;
                zen_append_value(vm, full, msg, false);
                full += " at position ";
                append_int(full, pos.as.integer);
                if (memchr(s, '\n', (size_t)n))
                {
                    full += " (line ";
                    append_int(full, lines);
                    full += ", column ";
                    append_int(full, col.as.integer);
                    full += ')';
                }
                text = val_obj((Obj *)create_string(gc, full.data(), (int)full.size()));
            }
            ObjArray *args = new_tuple(gc, 1);
            array_push(gc, args, text);
            const Value fields[] = {val_obj((Obj *)args), val_nil(), shared(msg), shared(pattern), pos, line, col};
            for (int i = 0; i < 7; i++)
                if (i != ER_TRACE)
                {
                    inst->fields[i] = fields[i];
                    if (is_obj(fields[i]))
                        gc_write_barrier(gc, (Obj *)inst, fields[i].as.obj);
                }
        }

        int error_init(VM *vm, Value *args, int nargs)
        {
            if (nargs < 1 || nargs > 3)
            {
                vm->runtime_error(nargs < 1 ? "TypeError: error.__init__() missing 1 required positional argument: 'msg'"
                                            : "TypeError: error.__init__() takes from 2 to 4 positional arguments");
                return -1;
            }
            fill_error(vm, as_instance(args[-1]), args[0], nargs > 1 ? args[1] : val_nil(), nargs > 2 ? args[2] : val_nil());
            return 0;
        }

        int raise_re_error(VM *vm, const ReError &e, Value pattern)
        {
            switch (e.kind)
            {
            case ReError::OVERFLOW_:
                vm->runtime_error("OverflowError: %s", e.msg.c_str());
                return -1;
            case ReError::VALUE:
                vm->runtime_error("ValueError: %s", e.msg.c_str());
                return -1;
            case ReError::INDEX:
                vm->runtime_error("IndexError: %s", e.msg.c_str());
                return -1;
            default:
                break;
            }
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            ObjInstance *inst = new_object(vm, ST_ERROR);
            if (inst)
            {
                const Value msg = val_obj((Obj *)create_string(gc, e.msg.data(), (int)e.msg.size()));
                fill_error(vm, inst, msg, pattern, e.has_pos ? val_int((int64_t)e.pos) : val_nil());
                vm->raise_value(val_obj((Obj *)inst), false);
            }
            gc_resume(gc);
            return -1;
        }

        /* =========================================================
        ** arguments
        ** ========================================================= */

        /* Puts positional and keyword arguments in their places, with CPython's messages: those of a def for the
        ** module's functions, those of a C function for the methods. */
        struct Signature
        {
            const char *name;
            const char *params[5];
            int count;
            int required;
            bool is_def;
        };

        int count_keywords(ObjMap *kw) { return kw ? kw->count : 0; }

        bool bind(VM *vm, const Signature &sig, Value *args, int nargs, Value *out, bool *given)
        {
            ObjMap *kw = vm->kwargs();
            for (int i = 0; i < sig.count; i++)
            {
                out[i] = i < nargs ? args[i] : val_nil();
                given[i] = i < nargs;
            }
            if (sig.is_def ? nargs > sig.count : nargs + count_keywords(kw) > sig.count)
            {
                if (sig.is_def)
                    vm->runtime_error("TypeError: %s() takes from %d to %d positional arguments but %d were given", sig.name,
                                      sig.required, sig.count, nargs);
                else
                    vm->runtime_error("TypeError: %s() takes at most %d argument%s (%d given)", sig.name, sig.count,
                                      sig.count == 1 ? "" : "s", nargs + count_keywords(kw));
                return false;
            }
            for (int32_t i = 0; kw && i < kw->capacity; i++)
            {
                if (kw->nodes[i].hash == 0xFFFFFFFFu)
                    continue;
                const Value key = kw->nodes[i].key;
                int at = -1;
                for (int k = 0; k < sig.count && is_string(key); k++)
                    if (strcmp(sig.params[k], as_string(key)->chars) == 0)
                        at = k;
                const char *shown = is_string(key) ? as_string(key)->chars : "?";
                if (at < 0)
                {
                    if (sig.is_def)
                        vm->runtime_error("TypeError: %s() got an unexpected keyword argument '%s'", sig.name, shown);
                    else
                        vm->runtime_error("TypeError: '%s' is an invalid keyword argument for %s()", shown, sig.name);
                    return false;
                }
                if (given[at])
                {
                    if (sig.is_def)
                        vm->runtime_error("TypeError: %s() got multiple values for argument '%s'", sig.name, shown);
                    else
                        vm->runtime_error("TypeError: argument for %s() given by name ('%s') and position (%d)", sig.name, shown,
                                          at + 1);
                    return false;
                }
                out[at] = kw->nodes[i].value;
                given[at] = true;
            }
            int missing[5], n = 0;
            for (int i = 0; i < sig.required; i++)
                if (!given[i])
                    missing[n++] = i;
            if (n == 0)
                return true;
            if (!sig.is_def)
            {
                vm->runtime_error("TypeError: %s() missing required argument '%s' (pos %d)", sig.name, sig.params[missing[0]],
                                  missing[0] + 1);
                return false;
            }
            ct::String names;
            for (int i = 0; i < n; i++)
            {
                if (i)
                    names += n == 2 ? " and " : i == n - 1 ? ", and " : ", ";
                names += '\'';
                names += sig.params[missing[i]];
                names += '\'';
            }
            vm->runtime_error("TypeError: %s() missing %d required positional argument%s: %s", sig.name, n, n == 1 ? "" : "s",
                              names.c_str());
            return false;
        }

        bool int_arg(VM *vm, Value v, int64_t *out)
        {
            if (is_int(v))
                *out = v.as.integer;
            else if (is_bool(v))
                *out = is_truthy_full(v) ? 1 : 0;
            else
            {
                vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(v));
                return false;
            }
            return true;
        }

        bool subject_arg(VM *vm, Value v)
        {
            if (is_string(v))
                return true;
            vm->runtime_error("TypeError: expected string or bytes-like object, got '%s'", zen_type_name(v));
            return false;
        }

        /* =========================================================
        ** Pattern: made, found in the cache
        ** ========================================================= */

        enum
        {
            PF_PATTERN,
            PF_GROUPINDEX,
            PF_COUNT
        };

        void pattern_dtor(VM *, void *data) { delete (PatternData *)data; }

        PatternData *pattern_data(Value v)
        {
            if (!is_instance(v))
                return nullptr;
            ObjInstance *inst = as_instance(v);
            return inst->klass->native_dtor == pattern_dtor ? (PatternData *)inst->native_data : nullptr;
        }
        ObjString *pattern_text(Value pattern) { return as_string(as_instance(pattern)->fields[PF_PATTERN]); }

        /* Nil with the error set. The result is not rooted. */
        Value new_pattern(VM *vm, Value text, int64_t flags)
        {
            GC *gc = &vm->get_gc();
            const ObjString *s = as_string(text);
            PatternData *data = new (std::nothrow) PatternData;
            if (!data)
            {
                vm->runtime_error("MemoryError: out of memory");
                return val_nil();
            }
            ReError err;
            Value result = val_nil();
            gc_pause(gc);
            if (!compile_pattern(vm, ct::StringView(s->chars, (size_t)s->length), flags, data, &err))
            {
                delete data;
                raise_re_error(vm, err, text);
            }
            else if (ObjInstance *inst = new_object(vm, ST_PATTERN))
            {
                inst->native_data = data;
                inst->fields[PF_PATTERN] = shared(text);
                ObjMap *index = new_map(gc);
                inst->fields[PF_GROUPINDEX] = val_obj((Obj *)index);
                for (size_t g = 1; g < data->groups.size(); g++)
                    if (!data->groups[g].name.empty())
                        map_set(gc, index,
                                val_obj((Obj *)vm->make_string(data->groups[g].name.data(), (int)data->groups[g].name.size())),
                                val_int((int64_t)g));
                result = val_obj((Obj *)inst);
            }
            else
                delete data;
            gc_resume(gc);
            return result;
        }

        /* re._compile: a pattern as it is, a string through the cache. Nil with the error set. */
        Value pattern_of(VM *vm, Value v, Value flags_value)
        {
            int64_t flags = 0;
            if (!is_nil(flags_value) && !int_arg(vm, flags_value, &flags))
                return val_nil();
            if (pattern_data(v))
            {
                if (flags)
                {
                    vm->runtime_error("ValueError: cannot process flags argument with a compiled pattern");
                    return val_nil();
                }
                return v;
            }
            if (!is_string(v))
            {
                vm->runtime_error("TypeError: first argument must be string or compiled pattern");
                return val_nil();
            }
            ObjArray *state = state_of(vm);
            if (!state)
                return val_nil();
            const ObjString *s = as_string(v);
            const uint32_t at = ((value_key_hash(v) ^ (uint32_t)flags * 31u) & (kCacheSlots / 2 - 1)) * 2;
            for (int i = 0; i < 2; i++)
            {
                const Value hit = state->data[ST_CACHE + at + (uint32_t)i];
                const PatternData *d = pattern_data(hit);
                if (!d || d->asked != flags)
                    continue;
                const ObjString *t = pattern_text(hit);
                if (t == s || (t->length == s->length && memcmp(t->chars, s->chars, (size_t)s->length) == 0))
                    return hit;
            }
            const Value made = new_pattern(vm, v, flags);
            if (!is_nil(made))
            {
                /* the newer of the pair is first */
                GC *gc = &vm->get_gc();
                array_set(gc, state, (int32_t)(ST_CACHE + at + 1), state->data[ST_CACHE + at]);
                array_set(gc, state, (int32_t)(ST_CACHE + at), made);
            }
            return made;
        }

        /* =========================================================
        ** Match
        ** ========================================================= */

        enum
        {
            MF_RE,
            MF_STRING,
            MF_COUNT
        };

        struct MatchData
        {
            int64_t pos;
            int64_t endpos;
            int32_t last; /* lastindex; 0 for none */
            int32_t groups; /* counting group 0 */
            size_t span[2]; /* two per group: the block is as long as it needs to be */
        };

        void match_dtor(VM *, void *data) { free(data); }

        ZEN_SMALL_END
        MatchData *match_data(Value v)
        {
            if (!is_instance(v))
                return nullptr;
            ObjInstance *inst = as_instance(v);
            return inst->klass->native_dtor == match_dtor ? (MatchData *)inst->native_data : nullptr;
        }
        MatchData *match_self(VM *vm, Value *args)
        {
            MatchData *m = match_data(args[-1]);
            if (!m)
                vm->runtime_error("TypeError: not a Match object");
            return m;
        }
        PatternData *match_pattern(Value m) { return pattern_data(as_instance(m)->fields[MF_RE]); }
        ObjString *match_text(Value m) { return as_string(as_instance(m)->fields[MF_STRING]); }

        /* The group that closed last: the last ')' in the pattern among the groups that matched, or, when groups
        ** repeat, the one that ends furthest. */
        int32_t last_group(const PatternData *p, const size_t *span)
        {
            int32_t best = 0;
            for (size_t g = 1; g < p->groups.size(); g++)
            {
                if (span[2 * g + 1] == kNoPos)
                    continue;
                const size_t end = span[2 * g + 1], best_end = span[2 * (size_t)best + 1];
                const bool later = p->groups[g].closes > p->groups[(size_t)best].closes;
                if (best == 0 || (p->looped && end != best_end ? end > best_end : later))
                    best = (int32_t)g;
            }
            return best;
        }

        /* Nil with the error set. The result is not rooted; nothing here collects. */
        Value new_match(VM *vm, Value pattern, Value text, const size_t *caps, int64_t pos, int64_t endpos)
        {
            const PatternData *p = pattern_data(pattern);
            const size_t n = p->groups.size();
            MatchData *m = (MatchData *)malloc(sizeof(MatchData) + sizeof(size_t) * 2 * (n - 1));
            ObjInstance *inst = m ? new_object(vm, ST_MATCH) : nullptr;
            if (!inst)
            {
                if (!m)
                    vm->runtime_error("MemoryError: out of memory");
                free(m);
                return val_nil();
            }
            m->pos = pos;
            m->endpos = endpos;
            m->groups = (int32_t)n;
            for (size_t g = 0; g < n; g++)
            {
                const size_t slot = (size_t)p->groups[g].slot;
                m->span[2 * g] = caps[2 * slot];
                m->span[2 * g + 1] = caps[2 * slot + 1];
                if (m->span[2 * g + 1] == kNoPos)
                    m->span[2 * g] = kNoPos;
            }
            m->last = last_group(p, m->span);
            inst->native_data = m;
            inst->fields[MF_RE] = pattern;
            inst->fields[MF_STRING] = shared(text);
            return val_obj((Obj *)inst);
        }

        Value piece(VM *vm, const char *s, size_t a, size_t b)
        {
            GC *gc = &vm->get_gc();
            if (b - a == 1)
                return val_obj((Obj *)char_string(gc, (uint8_t)s[a]));
            return val_obj((Obj *)create_string(gc, s + a, (int)(b - a)));
        }

        Value group_value(VM *vm, Value self, const MatchData *m, int32_t g, Value none)
        {
            const size_t a = m->span[2 * g], b = m->span[2 * g + 1];
            return a == kNoPos ? none : piece(vm, match_text(self)->chars, a, b);
        }

        /* match_getindex: a number or a name; -1 with the error set */
        int32_t group_arg(VM *vm, Value self, const MatchData *m, Value v)
        {
            if (is_int(v) || is_bool(v))
            {
                const int64_t g = is_int(v) ? v.as.integer : is_truthy_full(v) ? 1 : 0;
                if (g >= 0 && g < m->groups)
                    return (int32_t)g;
            }
            else if (is_string(v))
            {
                const PatternData *p = match_pattern(self);
                const ct::StringView name(as_string(v)->chars, (size_t)as_string(v)->length);
                for (size_t g = 1; g < p->groups.size() && !name.empty(); g++)
                    if (ct::StringView(p->groups[g].name) == name)
                        return (int32_t)g;
            }
            vm->runtime_error("IndexError: no such group");
            return -1;
        }

        int match_group(VM *vm, Value *args, int nargs)
        {
            const MatchData *m = match_self(vm, args);
            if (!m)
                return -1;
            const Value self = args[-1];
            if (nargs <= 1)
            {
                const int32_t g = nargs ? group_arg(vm, self, m, args[0]) : 0;
                if (g < 0)
                    return -1;
                args[0] = group_value(vm, self, m, g, val_nil());
                return 1;
            }
            GC *gc = &vm->get_gc();
            ObjArray *list = new_tuple(gc, nargs);
            for (int i = 0; i < nargs; i++)
            {
                const int32_t g = group_arg(vm, self, m, args[i]);
                if (g < 0)
                    return -1;
                array_push(gc, list, group_value(vm, self, m, g, val_nil()));
            }
            args[0] = val_obj((Obj *)list);
            return 1;
        }

        ZEN_SMALL_BEGIN
        int match_groups(VM *vm, Value *args, int nargs)
        {
            static const Signature sig = {"groups", {"default"}, 1, 0, false};
            Value none;
            bool given;
            const MatchData *m = match_self(vm, args);
            if (!m || !bind(vm, sig, args, nargs, &none, &given))
                return -1;
            GC *gc = &vm->get_gc();
            ObjArray *list = new_tuple(gc, m->groups - 1);
            for (int32_t g = 1; g < m->groups; g++)
                array_push(gc, list, group_value(vm, args[-1], m, g, none));
            args[0] = val_obj((Obj *)list);
            return 1;
        }

        int match_groupdict(VM *vm, Value *args, int nargs)
        {
            static const Signature sig = {"groupdict", {"default"}, 1, 0, false};
            Value none;
            bool given;
            const MatchData *m = match_self(vm, args);
            if (!m || !bind(vm, sig, args, nargs, &none, &given))
                return -1;
            GC *gc = &vm->get_gc();
            const PatternData *p = match_pattern(args[-1]);
            ObjMap *map = new_map(gc);
            for (int32_t g = 1; g < m->groups; g++)
            {
                const ct::String &name = p->groups[(size_t)g].name;
                if (!name.empty())
                    map_set(gc, map, val_obj((Obj *)vm->make_string(name.data(), (int)name.size())),
                            group_value(vm, args[-1], m, g, none));
            }
            args[0] = val_obj((Obj *)map);
            return 1;
        }

        /* start, end and span: one optional group */
        const MatchData *one_group(VM *vm, const char *name, Value *args, int nargs, int32_t *g)
        {
            const MatchData *m = match_self(vm, args);
            if (!m)
                return nullptr;
            if (nargs > 1)
            {
                vm->runtime_error("TypeError: %s expected at most 1 argument, got %d", name, nargs);
                return nullptr;
            }
            *g = nargs ? group_arg(vm, args[-1], m, args[0]) : 0;
            return *g < 0 ? nullptr : m;
        }
        Value offset(size_t pos) { return val_int(pos == kNoPos ? -1 : (int64_t)pos); }

        int match_start(VM *vm, Value *args, int nargs)
        {
            int32_t g;
            const MatchData *m = one_group(vm, "start", args, nargs, &g);
            if (!m)
                return -1;
            args[0] = offset(m->span[2 * g]);
            return 1;
        }
        int match_end(VM *vm, Value *args, int nargs)
        {
            int32_t g;
            const MatchData *m = one_group(vm, "end", args, nargs, &g);
            if (!m)
                return -1;
            args[0] = offset(m->span[2 * g + 1]);
            return 1;
        }
        int match_span(VM *vm, Value *args, int nargs)
        {
            int32_t g;
            const MatchData *m = one_group(vm, "span", args, nargs, &g);
            if (!m)
                return -1;
            GC *gc = &vm->get_gc();
            ObjArray *list = new_tuple(gc, 2);
            array_push(gc, list, offset(m->span[2 * g]));
            array_push(gc, list, offset(m->span[2 * g + 1]));
            args[0] = val_obj((Obj *)list);
            return 1;
        }

        int match_getitem(VM *vm, Value *args, int nargs)
        {
            const MatchData *m = match_self(vm, args);
            if (!m)
                return -1;
            const int32_t g = nargs == 1 ? group_arg(vm, args[-1], m, args[0]) : -1;
            if (g < 0)
                return -1;
            args[0] = group_value(vm, args[-1], m, g, val_nil());
            return 1;
        }

        int match_str(VM *vm, Value *args, int)
        {
            const MatchData *m = match_self(vm, args);
            if (!m)
                return -1;
            ct::String text, out("<re.Match object; span=(");
            append_int(out, (int64_t)m->span[0]);
            out += ", ";
            append_int(out, (int64_t)m->span[1]);
            out += "), match=";
            append_repr(vm, text, match_text(args[-1])->chars + m->span[0], m->span[1] - m->span[0]);
            /* "%.50R": fifty characters of the repr */
            size_t cut = 0;
            for (int i = 0; i < 50 && cut < text.size(); i++)
            {
                std::uint32_t cp;
                cut += engine::utf8_decode(text.data(), text.size(), cut, cp);
            }
            out.append(text.data(), cut);
            out += '>';
            args[0] = val_obj((Obj *)create_string(&vm->get_gc(), out.data(), (int)out.size()));
            return 1;
        }

        int match_get_string(VM *vm, Value *args, int)
        {
            if (!match_self(vm, args))
                return -1;
            args[0] = as_instance(args[-1])->fields[MF_STRING];
            return 1;
        }
        int match_get_re(VM *vm, Value *args, int)
        {
            if (!match_self(vm, args))
                return -1;
            args[0] = as_instance(args[-1])->fields[MF_RE];
            return 1;
        }
        int match_get_pos(VM *vm, Value *args, int)
        {
            const MatchData *m = match_self(vm, args);
            if (!m)
                return -1;
            args[0] = val_int(m->pos);
            return 1;
        }
        int match_get_endpos(VM *vm, Value *args, int)
        {
            const MatchData *m = match_self(vm, args);
            if (!m)
                return -1;
            args[0] = val_int(m->endpos);
            return 1;
        }
        int match_get_lastindex(VM *vm, Value *args, int)
        {
            const MatchData *m = match_self(vm, args);
            if (!m)
                return -1;
            args[0] = m->last ? val_int(m->last) : val_nil();
            return 1;
        }
        int match_get_lastgroup(VM *vm, Value *args, int)
        {
            const MatchData *m = match_self(vm, args);
            if (!m)
                return -1;
            const ct::String &name = match_pattern(args[-1])->groups[(size_t)m->last].name;
            args[0] = name.empty() ? val_nil() : val_obj((Obj *)vm->make_string(name.data(), (int)name.size()));
            return 1;
        }

        /* =========================================================
        ** replacement templates (_parser.py, parse_template)
        ** ========================================================= */

        struct Template
        {
            struct Part
            {
                int32_t group; /* -1: text */
                size_t from, to; /* of `text` */
            };
            ct::Vector<Part> parts;
            ct::String text;

            bool parse(VM *vm, ct::StringView source, const PatternData *p, ReError *err)
            {
                Tokenizer s(vm, source, err);
                size_t from = 0;
                while (!s.end())
                {
                    const size_t start = s.at;
                    const ct::StringView t = s.get();
                    if (s.failed())
                        return false;
                    if (t[0] != '\\')
                    {
                        text.append(t.data(), t.size());
                        continue;
                    }
                    const unsigned char c = (unsigned char)t[1];
                    if (c == 'g')
                    {
                        if (!s.match('<'))
                            return s.fail(s.at, "missing <");
                        const size_t name_at = s.at;
                        ct::StringView name;
                        if (!s.until('>', "group name", &name))
                            return false;
                        int64_t g = -1;
                        if (all_digits(name))
                        {
                            const uint64_t n = digits_value(name);
                            if (n >= p->groups.size())
                            {
                                size_t zeros = 0;
                                while (name[zeros] == '0')
                                    zeros++;
                                return s.fail_text(name_at, "invalid group reference ", name.substr(zeros, name.size() - zeros));
                            }
                            g = (int64_t)n;
                        }
                        else
                        {
                            if (!identifier(name))
                                return s.fail_repr(name_at, "bad character in group name ", name);
                            for (size_t i = 1; i < p->groups.size() && g < 0; i++)
                                if (ct::StringView(p->groups[i].name) == name)
                                    g = (int64_t)i;
                            if (g < 0)
                                return s.fail_repr(name_at, "unknown group name ", name, ReError::INDEX);
                        }
                        add_group((int32_t)g, &from);
                        continue;
                    }
                    if (c == '0')
                    {
                        std::uint32_t v = 0;
                        for (int i = 0; i < 2 && s.octal(); i++, s.advance())
                            v = v * 8 + (std::uint32_t)(s.first() - '0');
                        put(v);
                        continue;
                    }
                    if (ascii_digit(c))
                    {
                        int32_t v = c - '0';
                        if (s.digit())
                        {
                            const unsigned char d = s.first();
                            s.advance();
                            if (octal_digit(c) && octal_digit(d) && s.octal())
                            {
                                const std::uint32_t o =
                                    (std::uint32_t)((c - '0') * 64 + (d - '0') * 8 + (s.first() - '0'));
                                s.advance();
                                if (o > 0377 && !s.failed())
                                {
                                    ct::String m("octal escape value ");
                                    m.append(source.data() + start, s.at - start);
                                    m += " outside of range 0-0o377";
                                    return s.fail(start, m);
                                }
                                put(o);
                                continue;
                            }
                            v = v * 10 + (d - '0');
                        }
                        if (s.failed())
                            return false;
                        if ((size_t)v >= p->groups.size())
                            return s.fail_int(start + 1, "invalid group reference ", v);
                        add_group(v, &from);
                        continue;
                    }
                    static const char kNames[] = "abfnrtv\\";
                    static const char kValues[] = "\a\b\f\n\r\t\v\\";
                    if (const char *simple = (const char *)memchr(kNames, c, 8))
                        text += kValues[simple - kNames];
                    else if (ascii_letter(c))
                        return s.fail_text(start, "bad escape ", t);
                    else
                        text.append(t.data(), t.size());
                }
                if (s.failed())
                    return false;
                end_text(&from);
                return true;
            }

            void expand(ct::String &out, const char *subject, const PatternData *p, const size_t *caps, bool by_slot) const
            {
                for (size_t i = 0; i < parts.size(); i++)
                {
                    const Part &part = parts[i];
                    if (part.group < 0)
                    {
                        out.append(text.data() + part.from, part.to - part.from);
                        continue;
                    }
                    const size_t g = (size_t)(by_slot ? p->groups[(size_t)part.group].slot : part.group);
                    if (caps[2 * g + 1] != kNoPos)
                        out.append(subject + caps[2 * g], caps[2 * g + 1] - caps[2 * g]);
                }
            }

        private:
            void put(std::uint32_t cp)
            {
                char buf[4];
                text.append(buf, engine::utf8_encode(cp, buf));
            }
            void end_text(size_t *from)
            {
                if (text.size() > *from)
                    parts.push_back(Part{-1, *from, text.size()});
                *from = text.size();
            }
            void add_group(int32_t g, size_t *from)
            {
                end_text(from);
                parts.push_back(Part{g, 0, 0});
            }
        };

        /* The template of `repl`, or the error raised with `repl` as its pattern. */
        ZEN_NOINLINE bool make_template(VM *vm, Value repl, const PatternData *p, Template *t)
        {
            if (!is_string(repl))
            {
                vm->runtime_error("TypeError: decoding to str: need a bytes-like object, %s found", zen_type_name(repl));
                return false;
            }
            const ObjString *s = as_string(repl);
            ReError err;
            if (t->parse(vm, ct::StringView(s->chars, (size_t)s->length), p, &err))
                return true;
            raise_re_error(vm, err, repl);
            return false;
        }

        Value text_result(VM *vm, const ct::String &out)
        {
            if (out.size() > 0x7FFFFFFFu)
            {
                vm->runtime_error("MemoryError: the result is too large");
                return val_nil();
            }
            if (!vm->check_alloc(out.size()))
                return val_nil();
            return val_obj((Obj *)create_string(&vm->get_gc(), out.data(), (int)out.size()));
        }

        int match_expand(VM *vm, Value *args, int nargs)
        {
            static const Signature sig = {"expand", {"template"}, 1, 1, false};
            Value repl;
            bool given;
            const MatchData *m = match_self(vm, args);
            if (!m || !bind(vm, sig, args, nargs, &repl, &given))
                return -1;
            const PatternData *p = match_pattern(args[-1]);
            Template t;
            if (!make_template(vm, repl, p, &t))
                return -1;
            ct::String out;
            t.expand(out, match_text(args[-1])->chars, p, m->span, false);
            args[0] = text_result(vm, out);
            return is_nil(args[0]) ? -1 : 1;
        }

        /* =========================================================
        ** the operations: `pattern` and `text` are checked and reachable by the collector
        ** ========================================================= */

        struct Range
        {
            size_t from;
            size_t to;
        };

        ZEN_SMALL_END
        /* state_init: pos and endpos cut to the text. False: nothing can match (pos after endpos). */
        bool range_of(const ObjString *s, int64_t pos, int64_t endpos, Range *r)
        {
            const int64_t n = s->length;
            pos = pos < 0 ? 0 : pos > n ? n : pos;
            endpos = endpos < 0 ? 0 : endpos > n ? n : endpos;
            r->from = (size_t)pos;
            r->to = (size_t)endpos;
            return pos <= endpos;
        }

        int do_match(VM *vm, Value *args, Matcher::Mode mode, Value pattern, Value text, int64_t pos, int64_t endpos)
        {
            const ObjString *s = as_string(text);
            Range r;
            if (!range_of(s, pos, endpos, &r))
                return 0;
            Matcher run(pattern_data(pattern), s->chars, r.to);
            const int found = run.run(vm, mode, r.from, false);
            if (found <= 0)
                return found;
            args[0] = new_match(vm, pattern, text, run.caps(), (int64_t)r.from, (int64_t)r.to);
            return is_nil(args[0]) ? -1 : 1;
        }

        /* The walk of findall, sub and split: match after match, an empty one never where the one before ended. */
        struct Walk
        {
            Matcher run;
            size_t at;
            bool must_advance = false;

            Walk(PatternData *p, const ObjString *s, const Range &r) : run(p, s->chars, r.to), at(r.from) {}
            int next(VM *vm)
            {
                const int found = run.run(vm, Matcher::SEARCH, at, must_advance);
                if (found > 0)
                {
                    must_advance = run.caps()[0] == run.caps()[1];
                    at = run.caps()[1];
                }
                return found;
            }
        };

        Value capture(VM *vm, const PatternData *p, const char *s, const size_t *caps, size_t g, Value none)
        {
            const size_t slot = (size_t)p->groups[g].slot;
            return caps[2 * slot + 1] == kNoPos ? none : piece(vm, s, caps[2 * slot], caps[2 * slot + 1]);
        }

        ZEN_SMALL_BEGIN
        int do_findall(VM *vm, Value *args, Value pattern, Value text, int64_t pos, int64_t endpos)
        {
            GC *gc = &vm->get_gc();
            const ObjString *s = as_string(text);
            PatternData *p = pattern_data(pattern);
            ObjArray *list = new_array(gc);
            Range r;
            if (range_of(s, pos, endpos, &r))
            {
                const Value empty = val_obj((Obj *)vm->make_string("", 0));
                const size_t groups = p->groups.size() - 1;
                Walk walk(p, s, r);
                int found;
                while ((found = walk.next(vm)) > 0)
                {
                    const size_t *caps = walk.run.caps();
                    if (groups <= 1)
                    {
                        array_push(gc, list, capture(vm, p, s->chars, caps, groups, empty));
                        continue;
                    }
                    ObjArray *row = new_tuple(gc, (int32_t)groups);
                    for (size_t g = 1; g <= groups; g++)
                        array_push(gc, row, capture(vm, p, s->chars, caps, g, empty));
                    array_push(gc, list, val_obj((Obj *)row));
                }
                if (found < 0)
                    return -1;
            }
            args[0] = val_obj((Obj *)list);
            return 1;
        }

        int do_split(VM *vm, Value *args, Value pattern, Value text, int64_t maxsplit)
        {
            GC *gc = &vm->get_gc();
            const ObjString *s = as_string(text);
            PatternData *p = pattern_data(pattern);
            ObjArray *list = new_array(gc);
            size_t last = 0;
            Walk walk(p, s, Range{0, (size_t)s->length});
            for (int64_t n = 0; maxsplit == 0 || n < maxsplit; n++)
            {
                const int found = walk.next(vm);
                if (found < 0)
                    return -1;
                if (!found)
                    break;
                const size_t *caps = walk.run.caps();
                array_push(gc, list, piece(vm, s->chars, last, caps[0]));
                for (size_t g = 1; g < p->groups.size(); g++)
                    array_push(gc, list, capture(vm, p, s->chars, caps, g, val_nil()));
                last = caps[1];
            }
            array_push(gc, list, piece(vm, s->chars, last, (size_t)s->length));
            args[0] = val_obj((Obj *)list);
            return 1;
        }

        bool callable(Value v) { return is_closure(v) || is_native(v) || is_class(v) || is_bound_method(v); }

        /* sub and subn. The collector runs while the function in `repl` does: the three values are rooted here, as the
        ** cache may let go of the pattern meanwhile. */
        int do_sub(VM *vm, Value *args, Value pattern, Value repl, Value text, int64_t count, bool with_count)
        {
            if (!vm->root(pattern) || !vm->root(repl) || !vm->root(text))
                return -1;
            const ObjString *s = as_string(text);
            PatternData *p = pattern_data(pattern);
            shared(text); /* the function could grow it in place */

            const bool calls = callable(repl);
            Template t;
            if (!calls)
            {
                if (is_string(repl) && !memchr(as_string(repl)->chars, '\\', (size_t)as_string(repl)->length))
                {
                    t.text.append(as_string(repl)->chars, (size_t)as_string(repl)->length);
                    t.parts.push_back(Template::Part{-1, 0, t.text.size()});
                }
                else if (!make_template(vm, repl, p, &t))
                    return -1;
            }

            ct::String out;
            size_t last = 0;
            int64_t n = 0;
            int pieces = 0; /* as CPython counts them, for its message */
            Walk walk(p, s, Range{0, (size_t)s->length});
            for (; count == 0 || n < count; n++)
            {
                const int found = walk.next(vm);
                if (found < 0)
                    return -1;
                if (!found)
                    break;
                const size_t *caps = walk.run.caps();
                if (n == 0)
                    out.reserve((size_t)s->length + 16);
                if (caps[0] > last)
                {
                    out.append(s->chars + last, caps[0] - last);
                    pieces++;
                }
                last = caps[1];
                if (!calls)
                    t.expand(out, s->chars, p, caps, true);
                else
                {
                    Value m = new_match(vm, pattern, text, caps, 0, s->length);
                    if (is_nil(m))
                        return -1;
                    const Value got = vm->call_fn(repl, &m, 1);
                    if (vm->had_error())
                        return -1;
                    if (is_string(got))
                    {
                        out.append(as_string(got)->chars, (size_t)as_string(got)->length);
                        pieces++;
                    }
                    else if (!is_nil(got))
                    {
                        vm->runtime_error("TypeError: sequence item %d: expected str instance, %s found", pieces,
                                          zen_type_name(got));
                        return -1;
                    }
                }
                if (out.size() > 0x7FFFFFFFu)
                {
                    vm->runtime_error("MemoryError: the result is too large");
                    return -1;
                }
            }
            Value result = text;
            if (n > 0)
            {
                out.append(s->chars + last, (size_t)s->length - last);
                result = text_result(vm, out);
                if (is_nil(result))
                    return -1;
            }
            if (with_count)
            {
                GC *gc = &vm->get_gc();
                ObjArray *pair = new_tuple(gc, 2);
                array_push(gc, pair, shared(result));
                array_push(gc, pair, val_int(n));
                result = val_obj((Obj *)pair);
            }
            args[0] = result;
            return 1;
        }

        /* =========================================================
        ** finditer: the matches one at a time
        ** ========================================================= */

        enum
        {
            IF_RE,
            IF_STRING
        };

        struct IterData
        {
            Walk walk;
            int64_t pos;
            int64_t endpos;
            bool done;

            IterData(PatternData *p, const ObjString *s, const Range &r, bool nothing)
                : walk(p, s, r), pos((int64_t)r.from), endpos((int64_t)r.to), done(nothing)
            {
            }
        };

        void iter_dtor(VM *, void *data) { delete (IterData *)data; }

        int do_finditer(VM *vm, Value *args, Value pattern, Value text, int64_t pos, int64_t endpos)
        {
            const ObjString *s = as_string(text);
            Range r;
            const bool some = range_of(s, pos, endpos, &r);
            IterData *it = new (std::nothrow) IterData(pattern_data(pattern), s, r, !some);
            ObjInstance *inst = it ? new_object(vm, ST_ITERATOR) : nullptr;
            if (!inst)
            {
                if (!it)
                    vm->runtime_error("MemoryError: out of memory");
                delete it;
                return -1;
            }
            inst->native_data = it;
            inst->fields[IF_RE] = pattern;
            inst->fields[IF_STRING] = shared(text);
            args[0] = val_obj((Obj *)inst);
            return 1;
        }

        int give_self(VM *, Value *args, int)
        {
            args[0] = args[-1];
            return 1;
        }

        int iter_next(VM *vm, Value *args, int)
        {
            ObjInstance *self = is_instance(args[-1]) ? as_instance(args[-1]) : nullptr;
            IterData *it = self && self->klass->native_dtor == iter_dtor ? (IterData *)self->native_data : nullptr;
            if (!it)
            {
                vm->runtime_error("TypeError: not an iterator of re.finditer");
                return -1;
            }
            const int found = it->done ? 0 : it->walk.next(vm);
            if (found <= 0)
            {
                it->done = true;
                if (found == 0)
                    vm->runtime_error("StopIteration: ");
                return -1;
            }
            args[0] = new_match(vm, self->fields[IF_RE], self->fields[IF_STRING], it->walk.run.caps(), it->pos, it->endpos);
            return is_nil(args[0]) ? -1 : 1;
        }

        /* =========================================================
        ** the methods of Pattern
        ** ========================================================= */

        PatternData *pattern_self(VM *vm, Value *args)
        {
            PatternData *p = pattern_data(args[-1]);
            if (!p)
                vm->runtime_error("TypeError: not a Pattern object");
            return p;
        }

        const int64_t kEnd = INT64_MAX;

        /* (string, pos=0, endpos=sys.maxsize) */
        bool scan_args(VM *vm, const char *name, Value *args, int nargs, Value *text, int64_t *pos, int64_t *endpos)
        {
            const Signature sig = {name, {"string", "pos", "endpos"}, 3, 1, false};
            Value v[3];
            bool given[3];
            *pos = 0;
            *endpos = kEnd;
            if (!pattern_self(vm, args) || !bind(vm, sig, args, nargs, v, given) || (given[1] && !int_arg(vm, v[1], pos)) ||
                (given[2] && !int_arg(vm, v[2], endpos)) || !subject_arg(vm, v[0]))
                return false;
            *text = v[0];
            return true;
        }

        int pattern_match_mode(VM *vm, const char *name, Matcher::Mode mode, Value *args, int nargs)
        {
            Value text;
            int64_t pos, endpos;
            if (!scan_args(vm, name, args, nargs, &text, &pos, &endpos))
                return -1;
            return do_match(vm, args, mode, args[-1], text, pos, endpos);
        }
        int pattern_match(VM *vm, Value *args, int nargs)
        {
            return pattern_match_mode(vm, "match", Matcher::MATCH, args, nargs);
        }
        int pattern_fullmatch(VM *vm, Value *args, int nargs)
        {
            return pattern_match_mode(vm, "fullmatch", Matcher::FULLMATCH, args, nargs);
        }
        int pattern_search(VM *vm, Value *args, int nargs)
        {
            return pattern_match_mode(vm, "search", Matcher::SEARCH, args, nargs);
        }
        int pattern_findall(VM *vm, Value *args, int nargs)
        {
            Value text;
            int64_t pos, endpos;
            if (!scan_args(vm, "findall", args, nargs, &text, &pos, &endpos))
                return -1;
            return do_findall(vm, args, args[-1], text, pos, endpos);
        }
        int pattern_finditer(VM *vm, Value *args, int nargs)
        {
            Value text;
            int64_t pos, endpos;
            if (!scan_args(vm, "finditer", args, nargs, &text, &pos, &endpos))
                return -1;
            return do_finditer(vm, args, args[-1], text, pos, endpos);
        }
        int pattern_split(VM *vm, Value *args, int nargs)
        {
            static const Signature sig = {"split", {"string", "maxsplit"}, 2, 1, false};
            Value v[2];
            bool given[2];
            int64_t maxsplit = 0;
            if (!pattern_self(vm, args) || !bind(vm, sig, args, nargs, v, given) ||
                (given[1] && !int_arg(vm, v[1], &maxsplit)) || !subject_arg(vm, v[0]))
                return -1;
            return do_split(vm, args, args[-1], v[0], maxsplit);
        }
        int pattern_sub_mode(VM *vm, const char *name, Value *args, int nargs, bool with_count)
        {
            const Signature sig = {name, {"repl", "string", "count"}, 3, 2, false};
            Value v[3];
            bool given[3];
            int64_t count = 0;
            if (!pattern_self(vm, args) || !bind(vm, sig, args, nargs, v, given) ||
                (given[2] && !int_arg(vm, v[2], &count)) || !subject_arg(vm, v[1]))
                return -1;
            return do_sub(vm, args, args[-1], v[0], v[1], count, with_count);
        }
        int pattern_sub(VM *vm, Value *args, int nargs) { return pattern_sub_mode(vm, "sub", args, nargs, false); }
        int pattern_subn(VM *vm, Value *args, int nargs) { return pattern_sub_mode(vm, "subn", args, nargs, true); }

        int pattern_str(VM *vm, Value *args, int)
        {
            const PatternData *p = pattern_self(vm, args);
            if (!p)
                return -1;
            static const struct
            {
                int64_t bit;
                const char *name;
            } kFlags[] = {{RE_TEMPLATE, "re.TEMPLATE"}, {RE_I, "re.IGNORECASE"}, {RE_L, "re.LOCALE"}, {RE_M, "re.MULTILINE"},
                          {RE_S, "re.DOTALL"},          {RE_U, "re.UNICODE"},    {RE_X, "re.VERBOSE"}, {RE_DEBUG, "re.DEBUG"},
                          {RE_A, "re.ASCII"}};
            ct::String text, out("re.compile(");
            const ObjString *s = pattern_text(args[-1]);
            append_repr(vm, text, s->chars, (size_t)s->length);
            size_t cut = 0;
            for (int i = 0; i < 200 && cut < text.size(); i++) /* "%.200R" */
            {
                std::uint32_t cp;
                cut += engine::utf8_decode(text.data(), text.size(), cut, cp);
            }
            out.append(text.data(), cut);
            int64_t flags = p->flags;
            if ((flags & (RE_L | RE_A | RE_U)) == RE_U)
                flags &= ~(int64_t)RE_U;
            const char *sep = ", ";
            for (const auto &f : kFlags)
                if (flags & f.bit)
                {
                    out += sep;
                    out += f.name;
                    sep = "|";
                    flags &= ~f.bit;
                }
            if (flags)
            {
                char buf[32];
                snprintf(buf, sizeof buf, "%s0x%llx", sep, (unsigned long long)flags);
                out += buf;
            }
            out += ')';
            args[0] = val_obj((Obj *)create_string(&vm->get_gc(), out.data(), (int)out.size()));
            return 1;
        }

        int pattern_get_pattern(VM *vm, Value *args, int)
        {
            if (!pattern_self(vm, args))
                return -1;
            args[0] = as_instance(args[-1])->fields[PF_PATTERN];
            return 1;
        }
        int pattern_get_groupindex(VM *vm, Value *args, int)
        {
            if (!pattern_self(vm, args))
                return -1;
            args[0] = as_instance(args[-1])->fields[PF_GROUPINDEX];
            return 1;
        }
        int pattern_get_flags(VM *vm, Value *args, int)
        {
            const PatternData *p = pattern_self(vm, args);
            if (!p)
                return -1;
            args[0] = val_int(p->flags);
            return 1;
        }
        int pattern_get_groups(VM *vm, Value *args, int)
        {
            const PatternData *p = pattern_self(vm, args);
            if (!p)
                return -1;
            args[0] = val_int((int64_t)p->groups.size() - 1);
            return 1;
        }

        /* =========================================================
        ** the functions of the module
        ** ========================================================= */

        int nat_compile(VM *vm, Value *args, int nargs)
        {
            static const Signature sig = {"compile", {"pattern", "flags"}, 2, 1, true};
            Value v[2];
            bool given[2];
            if (!bind(vm, sig, args, nargs, v, given))
                return -1;
            args[0] = pattern_of(vm, v[0], v[1]);
            return is_nil(args[0]) ? -1 : 1;
        }

        /* (pattern, string, flags=0) */
        bool find_args(VM *vm, const char *name, Value *args, int nargs, Value *pattern, Value *text)
        {
            const Signature sig = {name, {"pattern", "string", "flags"}, 3, 2, true};
            Value v[3];
            bool given[3];
            if (!bind(vm, sig, args, nargs, v, given))
                return false;
            *pattern = pattern_of(vm, v[0], v[2]);
            *text = v[1];
            return !is_nil(*pattern) && subject_arg(vm, *text);
        }
        int nat_match_mode(VM *vm, const char *name, Matcher::Mode mode, Value *args, int nargs)
        {
            Value pattern, text;
            if (!find_args(vm, name, args, nargs, &pattern, &text))
                return -1;
            return do_match(vm, args, mode, pattern, text, 0, kEnd);
        }
        int nat_match(VM *vm, Value *args, int nargs) { return nat_match_mode(vm, "match", Matcher::MATCH, args, nargs); }
        int nat_fullmatch(VM *vm, Value *args, int nargs)
        {
            return nat_match_mode(vm, "fullmatch", Matcher::FULLMATCH, args, nargs);
        }
        int nat_search(VM *vm, Value *args, int nargs) { return nat_match_mode(vm, "search", Matcher::SEARCH, args, nargs); }
        int nat_findall(VM *vm, Value *args, int nargs)
        {
            Value pattern, text;
            if (!find_args(vm, "findall", args, nargs, &pattern, &text))
                return -1;
            return do_findall(vm, args, pattern, text, 0, kEnd);
        }
        int nat_finditer(VM *vm, Value *args, int nargs)
        {
            Value pattern, text;
            if (!find_args(vm, "finditer", args, nargs, &pattern, &text))
                return -1;
            return do_finditer(vm, args, pattern, text, 0, kEnd);
        }
        int nat_split(VM *vm, Value *args, int nargs)
        {
            static const Signature sig = {"split", {"pattern", "string", "maxsplit", "flags"}, 4, 2, true};
            Value v[4];
            bool given[4];
            if (!bind(vm, sig, args, nargs, v, given))
                return -1;
            const Value pattern = pattern_of(vm, v[0], v[3]);
            int64_t maxsplit = 0;
            if (is_nil(pattern) || (given[2] && !int_arg(vm, v[2], &maxsplit)) || !subject_arg(vm, v[1]))
                return -1;
            return do_split(vm, args, pattern, v[1], maxsplit);
        }
        int nat_sub_mode(VM *vm, const char *name, Value *args, int nargs, bool with_count)
        {
            const Signature sig = {name, {"pattern", "repl", "string", "count", "flags"}, 5, 3, true};
            Value v[5];
            bool given[5];
            if (!bind(vm, sig, args, nargs, v, given))
                return -1;
            /* new_pattern pauses the collector itself and do_sub roots what it gets */
            const Value pattern = pattern_of(vm, v[0], v[4]);
            int64_t count = 0;
            if (is_nil(pattern) || (given[3] && !int_arg(vm, v[3], &count)) || !subject_arg(vm, v[2]))
                return -1;
            return do_sub(vm, args, pattern, v[1], v[2], count, with_count);
        }
        int nat_sub(VM *vm, Value *args, int nargs) { return nat_sub_mode(vm, "sub", args, nargs, false); }
        int nat_subn(VM *vm, Value *args, int nargs) { return nat_sub_mode(vm, "subn", args, nargs, true); }

        int nat_escape(VM *vm, Value *args, int nargs)
        {
            static const Signature sig = {"escape", {"pattern"}, 1, 1, true};
            Value v;
            bool given;
            if (!bind(vm, sig, args, nargs, &v, &given))
                return -1;
            if (!is_string(v))
            {
                vm->runtime_error("TypeError: decoding to str: need a bytes-like object, %s found", zen_type_name(v));
                return -1;
            }
            const ObjString *s = as_string(v);
            ct::String out;
            out.reserve((size_t)s->length + 8);
            for (int32_t i = 0; i < s->length; i++)
            {
                const char c = s->chars[i];
                if (c && strchr("()[]{}?*+-|^$\\.&~# \t\n\r\v\f", c))
                    out += '\\';
                out += c;
            }
            args[0] = text_result(vm, out);
            return is_nil(args[0]) ? -1 : 1;
        }

        int nat_purge(VM *vm, Value *, int)
        {
            ObjArray *state = state_of(vm);
            if (!state)
                return -1;
            for (int i = 0; i < kCacheSlots; i++)
                state->data[ST_CACHE + i] = val_nil();
            return 0;
        }

        /* =========================================================
        ** registration
        ** ========================================================= */

        void define_state(VM *vm)
        {
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            ObjArray *state = new_array_inline(gc, ST_COUNT);
            for (int i = 0; i < ST_COUNT; i++)
                array_push(gc, state, val_nil());
            vm->def_global(kStateName, val_obj((Obj *)state));
            {
                VM::ClassBuilder b = vm->def_class("Pattern");
                b.field("__pattern")
                    .field("__groupindex")
                    .dtor(pattern_dtor)
                    .constructable(false)
                    .method("match", pattern_match, -1)
                    .method("fullmatch", pattern_fullmatch, -1)
                    .method("search", pattern_search, -1)
                    .method("findall", pattern_findall, -1)
                    .method("finditer", pattern_finditer, -1)
                    .method("split", pattern_split, -1)
                    .method("sub", pattern_sub, -1, ZEN_NATIVE_GC_SAFE)
                    .method("subn", pattern_subn, -1, ZEN_NATIVE_GC_SAFE)
                    .method("__str__", pattern_str, 1)
                    .method("__repr__", pattern_str, 1)
                    .method("__copy__", give_self, 1)
                    .method("__deepcopy__", give_self, 2)
                    .property("pattern", pattern_get_pattern)
                    .property("flags", pattern_get_flags)
                    .property("groups", pattern_get_groups)
                    .property("groupindex", pattern_get_groupindex);
                array_set(gc, state, ST_PATTERN, val_obj((Obj *)b.end(false)));
            }
            {
                VM::ClassBuilder b = vm->def_class("Match");
                b.field("__re")
                    .field("__string")
                    .dtor(match_dtor)
                    .constructable(false)
                    .method("group", match_group, -1)
                    .method("groups", match_groups, -1)
                    .method("groupdict", match_groupdict, -1)
                    .method("start", match_start, -1)
                    .method("end", match_end, -1)
                    .method("span", match_span, -1)
                    .method("expand", match_expand, -1)
                    .method("__getitem__", match_getitem, 2)
                    .method("__str__", match_str, 1)
                    .method("__repr__", match_str, 1)
                    .method("__copy__", give_self, 1)
                    .method("__deepcopy__", give_self, 2)
                    .property("re", match_get_re)
                    .property("string", match_get_string)
                    .property("pos", match_get_pos)
                    .property("endpos", match_get_endpos)
                    .property("lastindex", match_get_lastindex)
                    .property("lastgroup", match_get_lastgroup);
                array_set(gc, state, ST_MATCH, val_obj((Obj *)b.end(false)));
            }
            {
                VM::ClassBuilder b = vm->def_class("callable_iterator");
                b.field("__re")
                    .field("__string")
                    .dtor(iter_dtor)
                    .constructable(false)
                    .method("__iter__", give_self, 1)
                    .method("__next__", iter_next, 1);
                array_set(gc, state, ST_ITERATOR, val_obj((Obj *)b.end(false)));
            }
            {
                VM::ClassBuilder b = vm->def_class("error");
                b.parent("Exception")
                    .field("args")
                    .field("__traceback__")
                    .field("msg")
                    .field("pattern")
                    .field("pos")
                    .field("lineno")
                    .field("colno")
                    .method("__init__", error_init, -1);
                array_set(gc, state, ST_ERROR, val_obj((Obj *)b.end(false)));
            }
            gc_resume(gc);
        }

        void re_init(VM *vm)
        {
            if (vm->find_global(kStateName) < 0)
                define_state(vm);
            ObjArray *state = state_of(vm);
            if (!state)
                return;
            vm->module_define("Pattern", state->data[ST_PATTERN]);
            vm->module_define("Match", state->data[ST_MATCH]);
            vm->module_define("error", state->data[ST_ERROR]);
        }
        ZEN_SMALL_END

        const NativeReg re_functions[] = {
            {"compile", nat_compile, -1, 0},
            {"match", nat_match, -1, 0},
            {"fullmatch", nat_fullmatch, -1, 0},
            {"search", nat_search, -1, 0},
            {"findall", nat_findall, -1, 0},
            {"finditer", nat_finditer, -1, 0},
            {"split", nat_split, -1, 0},
            {"sub", nat_sub, -1, ZEN_NATIVE_GC_SAFE},
            {"subn", nat_subn, -1, ZEN_NATIVE_GC_SAFE},
            {"escape", nat_escape, -1, 0},
            {"purge", nat_purge, 0, 0},
        };

        const NativeConst re_constants[] = {
            {"NOFLAG", val_int(0)}, {"A", val_int(RE_A)},          {"ASCII", val_int(RE_A)},
            {"I", val_int(RE_I)},   {"IGNORECASE", val_int(RE_I)}, {"L", val_int(RE_L)},
            {"LOCALE", val_int(RE_L)}, {"M", val_int(RE_M)},       {"MULTILINE", val_int(RE_M)},
            {"S", val_int(RE_S)},   {"DOTALL", val_int(RE_S)},     {"U", val_int(RE_U)},
            {"UNICODE", val_int(RE_U)}, {"X", val_int(RE_X)},      {"VERBOSE", val_int(RE_X)},
            {"DEBUG", val_int(RE_DEBUG)},
        };
    } /* namespace */

    extern const NativeLib zen_lib_re = {
        "re",
        re_functions,
        (int)(sizeof(re_functions) / sizeof(re_functions[0])),
        re_constants,
        (int)(sizeof(re_constants) / sizeof(re_constants[0])),
        re_init,
    };

} /* namespace zen */
