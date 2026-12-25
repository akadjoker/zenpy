/* =========================================================
** dataclass_source.cpp — @dataclass, written out before the compiler reads the file (dataclass_source.h).
**
** The fields are the annotated names of the class body; those of a base come from its class statement in the same file.
** Writes __init__, __repr__, __eq__, the four of order=True, __hash__, and _dc_fields for the functions of dataclasses.py.
** A frozen field x lives in _frozen_x behind a property without a real setter.
** The comparisons of @functools.total_ordering are written in the same way, and __init__ and _fields of a class over
** typing.NamedTuple; the rest of it is in typing.py.
** ========================================================= */

#include "dataclass_source.h"
#include <ct/vector.hpp>
#include <cstring>

namespace zen
{
    namespace
    {
        struct Span
        {
            const char *begin = nullptr, *end = nullptr;
            bool empty() const { return begin == end; }
            bool is(const char *s) const { return (size_t)(end - begin) == strlen(s) && memcmp(begin, s, strlen(s)) == 0; }
            bool same(Span o) const { return end - begin == o.end - o.begin && memcmp(begin, o.begin, (size_t)(end - begin)) == 0; }
        };

        struct Field
        {
            Span name, type, value, factory;
            Span owner; /* the class whose body has it */
            bool init = true, repr = true, compare = true, hash = true, kw_only = false, init_var = false;
        };

        struct Class
        {
            Span name;
            ct::Vector<Field> fields;
            ct::Vector<Span> methods;
            int depth = 0; /* of its header */
            int line = 0;
            Span indent; /* of its body */
            const char *header = nullptr, *body = nullptr;
            bool made = false, one_line = false, entered = false;
            bool total_ordering = false; /* functools.total_ordering */
            bool base_post = false;      /* a base has __post_init__ */
            bool base_unknown = false;   /* or it is of another file, and only the instance knows */
            bool named_tuple = false;    /* class P(NamedTuple): made, with a base that has the other methods */
            bool init = true, repr = true, eq = true, order = false, frozen = false, unsafe_hash = false, kw_only = false;

            bool has(const char *method) const
            {
                for (Span m : methods)
                    if (m.is(method))
                        return true;
                return false;
            }
        };

        class Writer
        {
        public:
            Writer(const char *source, ct::String &out) : source_(source), done_(source), out_(out) {}

            const char *run(const char *filename, Token *where);

        private:
            const char *const source_;
            const char *done_; /* what is in out_ already */
            ct::String &out_;
            ct::Vector<Token> toks_;
            ct::Vector<Class> open_, closed_;
            Span dataclasses_, functools_; /* the names an `import ... as` gives them */
            const char *error_ = nullptr;
            Token error_at_;
            const char *line_from_ = nullptr; /* line_at() counts on from here */
            int line_ = 1;

            static Span span(const Token &t) { return {t.start, t.start + t.length}; }
            TokenType type(size_t i) const { return i < toks_.size() ? toks_[i].type : TOK_EOF; }
            bool ends(size_t i) const
            {
                const TokenType t = type(i);
                return t == TOK_NEWLINE || t == TOK_SEMICOLON || t == TOK_EOF || t == TOK_DEDENT;
            }

            void fail(size_t at, const char *message)
            {
                if (error_)
                    return;
                error_ = message;
                error_at_ = toks_[at];
            }

            int line_at(const char *p)
            {
                if (!line_from_ || p < line_from_)
                {
                    line_from_ = source_;
                    line_ = 1;
                }
                for (; line_from_ < p; line_from_++)
                    line_ += *line_from_ == '\n';
                return line_;
            }

            static const char *line_end(const char *p)
            {
                while (*p && *p != '\n')
                    p++;
                return p;
            }

            void put(Span s) { out_.append(s.begin, (size_t)(s.end - s.begin)); }
            void copy_to(const char *p)
            {
                if (p > done_)
                {
                    out_.append(done_, (size_t)(p - done_));
                    done_ = p;
                }
            }
            void put_line_number(int n)
            {
                out_ += "#\x01";
                out_.append_number(n);
            }

            size_t skip_brackets(size_t i) const; /* past the bracket that closes the one at i */
            size_t item_end(size_t i) const;      /* the comma, the bracket or the end of the statement after it */
            bool named(size_t i, const char *word) const { return type(i) == TOK_IDENTIFIER && span(toks_[i]).is(word); }
            /* `word` or `module.word` at i: the token after it, or i */
            size_t callee(size_t i, const char *word, const char *module = "dataclasses") const;

            size_t decorator(size_t at, Class &c);
            size_t class_header(size_t at, bool decorated, const Class &asked, Span decorator, Span ordering);
            size_t field(size_t at, Class &c);
            void field_call(size_t open, Field &f);
            void skip_to(const char *to, int before);
            void close(Class &c, const char *end);
            void methods(Class &c);
            void ordering(const Class &c);
            void def(const Class &c, const char *head);
            void param(const Class &c, const Field &f);
            void slot(const Class &c, const Field &f, const char *object);
            void flag(size_t value, bool *out);
        };

        size_t Writer::skip_brackets(size_t i) const
        {
            int depth = 0;
            for (; i < toks_.size(); i++)
            {
                const TokenType t = toks_[i].type;
                if (t == TOK_LPAREN || t == TOK_LBRACKET || t == TOK_LBRACE)
                    depth++;
                else if ((t == TOK_RPAREN || t == TOK_RBRACKET || t == TOK_RBRACE) && --depth == 0)
                    return i + 1;
            }
            return i;
        }

        size_t Writer::item_end(size_t i) const
        {
            while (!ends(i))
            {
                const TokenType t = toks_[i].type;
                if (t == TOK_COMMA || t == TOK_RPAREN || t == TOK_RBRACKET || t == TOK_RBRACE)
                    break;
                if (t == TOK_LAMBDA) /* its commas are parameters */
                {
                    while (!ends(i) && toks_[i].type != TOK_COLON)
                        i++;
                    continue;
                }
                i = t == TOK_LPAREN || t == TOK_LBRACKET || t == TOK_LBRACE ? skip_brackets(i) : i + 1;
            }
            return i;
        }

        size_t Writer::callee(size_t i, const char *word, const char *module) const
        {
            const Span other = *module == 'd' ? dataclasses_ : functools_; /* import dataclasses as dc */
            if (type(i + 1) == TOK_DOT && named(i + 2, word) && (named(i, module) || (!other.empty() && span(toks_[i]).same(other))))
                return i + 3;
            return named(i, word) ? i + 1 : i;
        }

        void Writer::flag(size_t value, bool *out)
        {
            if (type(value) == TOK_TRUE || type(value) == TOK_FALSE)
                *out = type(value) == TOK_TRUE;
            else
                fail(value, "zenpy writes the methods of a dataclass when it compiles: the options take True or False");
        }

        /* The rest of `@dataclass(...)`, from what follows the name: the options into c. */
        size_t Writer::decorator(size_t at, Class &c)
        {
            if (type(at) != TOK_LPAREN)
                return at;
            size_t i = at + 1;
            while (!ends(i) && type(i) != TOK_RPAREN)
            {
                const Span name = span(toks_[i]);
                if (type(i + 1) != TOK_EQ)
                {
                    fail(i, "Expected an option of dataclass and its value.");
                    return i;
                }
                bool other = false;
                flag(i + 2, name.is("init") ? &c.init : name.is("repr") ? &c.repr : name.is("eq") ? &c.eq
                            : name.is("order") ? &c.order : name.is("frozen") ? &c.frozen
                            : name.is("unsafe_hash") ? &c.unsafe_hash : name.is("kw_only") ? &c.kw_only : &other);
                i = item_end(i + 2);
                if (type(i) == TOK_COMMA)
                    i++;
            }
            return i + 1;
        }

        size_t Writer::class_header(size_t at, bool decorated, const Class &asked, Span decorator, Span ordering)
        {
            Class c = asked;
            c.made = decorated;
            c.name = span(toks_[at + 1]);
            c.line = toks_[at].line;
            c.header = toks_[at].start;
            size_t i = at + 2;
            if (type(i) == TOK_LBRACKET)
                i = skip_brackets(i);
            bool unknown_base = false;
            if (type(i) == TOK_LPAREN)
            {
                const size_t end = skip_brackets(i);
                for (i++; i + 1 < end;)
                {
                    const size_t next = item_end(i);
                    if (next > i && !decorated && callee(i, "NamedTuple", "typing") == next)
                    {
                        c.made = c.named_tuple = true;
                        c.repr = c.eq = false;
                        i = next + 1;
                        continue;
                    }
                    if (type(i) == TOK_IDENTIFIER && type(i + 1) != TOK_EQ)
                    {
                        bool found = next == i + 1 && (named(i, "object") || named(i, "ABC") || named(i, "Exception"));
                        for (size_t k = closed_.size(); k-- > 0 && !found;)
                            if (next == i + 1 && closed_[k].name.same(span(toks_[i])))
                            {
                                found = true;
                                c.base_post = c.base_post || closed_[k].base_post || closed_[k].has("__post_init__");
                                c.base_unknown = c.base_unknown || closed_[k].base_unknown;
                                for (const Field &f : closed_[k].fields)
                                    c.fields.push_back(f);
                                if (decorated && closed_[k].made && closed_[k].frozen != c.frozen)
                                    fail(at, c.frozen ? "cannot inherit frozen dataclass from a non-frozen one"
                                                      : "cannot inherit non-frozen dataclass from a frozen one");
                            }
                        unknown_base = unknown_base || !found;
                    }
                    i = next + 1;
                }
                i = end;
            }
            while (!ends(i) && type(i) != TOK_COLON)
                i++;
            c.base_unknown = c.base_unknown || unknown_base;
            /* the decorator lines leave; dataclass() stays to look at a base of another file when it runs */
            Span gone[2] = {ordering, decorated && !unknown_base ? decorator : Span()};
            if (!gone[1].empty() && gone[1].begin < gone[0].begin)
            {
                const Span first = gone[1];
                gone[1] = gone[0];
                gone[0] = first;
            }
            for (const Span &line : gone)
                if (!line.empty())
                {
                    copy_to(line.begin);
                    done_ = line.end;
                }
            i++;
            c.one_line = type(i) != TOK_NEWLINE;
            c.body = i < toks_.size() ? toks_[i].start : c.header;
            open_.push_back(c);
            return i;
        }

        /* field(default=..., compare=False): the arguments from its bracket on. */
        void Writer::field_call(size_t open, Field &f)
        {
            for (size_t i = open + 1; !error_ && !ends(i) && type(i) != TOK_RPAREN;)
            {
                const size_t value = i + 2, end = item_end(value);
                if (type(i + 1) != TOK_EQ || end == value)
                {
                    fail(i, "TypeError: field() takes only keyword arguments");
                    return;
                }
                const Span name = span(toks_[i]), text = {toks_[value].start, span(toks_[end - 1]).end};
                bool other;
                if (name.is("default"))
                    f.value = text;
                else if (name.is("default_factory"))
                    f.factory = text;
                else if (name.is("hash") && type(value) == TOK_NONE)
                    ;
                else if (!name.is("metadata") && !name.is("doc"))
                    flag(value, name.is("init") ? &f.init : name.is("repr") ? &f.repr : name.is("compare") ? &f.compare
                                : name.is("hash") ? &f.hash : name.is("kw_only") ? &f.kw_only : &other);
                i = type(end) == TOK_COMMA ? end + 1 : end;
            }
            if (!f.value.empty() && !f.factory.empty())
                fail(open, "ValueError: cannot specify both default and default_factory");
        }

        /* Leaves out the source up to `to`, the end of a statement; `before` is the line of what comes out before it. */
        void Writer::skip_to(const char *to, int before)
        {
            done_ = to;
            const int after = line_at(to);
            if (after == before)
                return;
            copy_to(line_end(to));
            out_ += '\n';
            put_line_number(after + 1);
        }

        /* `name: type = value` at the level of the class body. */
        size_t Writer::field(size_t at, Class &c)
        {
            Field f;
            f.name = span(toks_[at]);
            f.owner = c.name;
            f.kw_only = c.kw_only;
            size_t i = at + 2;
            const size_t type_at = i;
            while (!ends(i) && type(i) != TOK_EQ)
                i = type(i) == TOK_LPAREN || type(i) == TOK_LBRACKET || type(i) == TOK_LBRACE ? skip_brackets(i) : i + 1;
            if (i == type_at)
                return i;
            f.type = {toks_[type_at].start, span(toks_[i - 1]).end};
            const size_t kind = type(type_at + 1) == TOK_DOT ? type_at + 2 : type_at; /* typing.ClassVar */
            const bool class_var = named(kind, "ClassVar");
            if (named(kind, "KW_ONLY"))
            {
                if (c.made) /* `_` is no name for the compiler */
                {
                    c.kw_only = true;
                    copy_to(toks_[at].start);
                    out_ += "pass";
                    done_ = f.type.end;
                }
                return i;
            }
            f.init_var = named(kind, "InitVar");
            size_t end = i;
            if (type(i) == TOK_EQ)
            {
                end = i + 1;
                while (!ends(end))
                    end = type(end) == TOK_LPAREN || type(end) == TOK_LBRACKET || type(end) == TOK_LBRACE ? skip_brackets(end) : end + 1;
            }
            if (class_var || !c.made)
                return end;
            if (end > i + 1)
            {
                const size_t call = callee(i + 1, "field");
                const bool described = !c.named_tuple && call > i + 1 && type(call) == TOK_LPAREN && skip_brackets(call) == end;
                if (described)
                    field_call(call, f);
                else
                    f.value = {toks_[i + 1].start, span(toks_[end - 1]).end};
                if (!c.named_tuple && !f.value.empty() && (*f.value.begin == '[' || *f.value.begin == '{'))
                    fail(i, "ValueError: a list, dict or set is not allowed as the default of a dataclass field, every "
                            "instance would share it: use field(default_factory=...)");
                if (described && !c.frozen) /* the value alone stays in the class */
                {
                    copy_to(span(toks_[i - 1]).end);
                    const int before = line_at(done_);
                    if (!f.value.empty())
                    {
                        out_ += " = (";
                        put(f.value);
                        out_ += ')';
                    }
                    skip_to(span(toks_[end - 1]).end, before);
                }
            }
            if (c.frozen) /* the class has the property there */
            {
                copy_to(toks_[at].start);
                const int before = line_at(done_);
                out_ += "pass";
                skip_to(span(toks_[end - 1]).end, before);
            }
            for (Field &known : c.fields)
                if (known.name.same(f.name)) /* written again: the place of the base's */
                {
                    known = f;
                    return end;
                }
            c.fields.push_back(f);
            return end;
        }

        void Writer::slot(const Class &c, const Field &f, const char *object)
        {
            out_ += object;
            out_ += c.frozen ? "._frozen_" : ".";
            put(f.name);
        }

        void Writer::param(const Class &c, const Field &f)
        {
            out_ += ", ";
            put(f.name);
            if (!f.factory.empty())
                out_ += "=...";
            else if (!f.value.empty())
            {
                out_ += '=';
                if (c.frozen || f.init_var || c.named_tuple)
                {
                    out_ += '(';
                    put(f.value);
                    out_ += ')';
                }
                else
                {
                    if (!f.owner.same(c.name))
                    {
                        put(f.owner);
                        out_ += '.';
                    }
                    put(f.name);
                }
            }
        }

        /* One method on one line, with the line number of the class. */
        void Writer::def(const Class &c, const char *head)
        {
            put_line_number(c.line);
            out_ += '\n';
            put(c.indent);
            if (c.one_line)
                out_ += "    ";
            out_ += head;
        }

        /* The comparisons the class does not have, from the one it has: `@total_ordering` in CPython's order. */
        void Writer::ordering(const Class &c)
        {
            static const char *const names[4] = {"__lt__", "__le__", "__gt__", "__ge__"};
            static const char *const made[4][4] = {
                {"", "op or self == other", "not op and self != other", "not op"},
                {"op and self != other", "", "not op", "not op or self == other"},
                {"not op and self != other", "not op", "", "op or self == other"},
                {"not op", "not op or self == other", "op and self != other", ""}};
            int root = 0;
            while (root < 4 && !c.has(names[root]))
                root++;
            for (int k = 0; root < 4 && k < 4; k++)
            {
                if (c.has(names[k]))
                    continue;
                def(c, "def ");
                out_ += names[k];
                out_ += "(self, other): op = self.";
                out_ += names[root];
                out_ += "(other); return op if op is NotImplemented else ";
                out_ += made[root][k];
                out_ += '\n';
            }
        }

        void Writer::methods(Class &c)
        {
            const char *const same_class = " if type(other) is type(self) else NotImplemented\n";
            if (c.init && !c.has("__init__"))
            {
                def(c, "def __init__(self");
                bool keywords = false;
                for (int pass = 0; pass < 2; pass++)
                    for (const Field &f : c.fields)
                        if (f.init && f.kw_only == (pass == 1))
                        {
                            if (pass == 1 && !keywords)
                                out_ += ", *";
                            keywords = pass == 1;
                            param(c, f);
                        }
                out_ += "): ";
                bool any = false;
                for (const Field &f : c.fields)
                {
                    if (f.init_var || (!f.init && f.factory.empty() && f.value.empty()))
                        continue;
                    if (any)
                        out_ += "; ";
                    any = true;
                    slot(c, f, "self");
                    out_ += " = ";
                    if (!f.factory.empty())
                    {
                        out_ += '(';
                        put(f.factory);
                        out_ += ")()";
                        if (f.init)
                        {
                            out_ += " if ";
                            put(f.name);
                            out_ += " is ... else ";
                            put(f.name);
                        }
                    }
                    else if (f.init)
                        put(f.name);
                    else
                    {
                        out_ += '(';
                        put(f.value);
                        out_ += ')';
                    }
                }
                const bool post = c.has("__post_init__") || c.base_post;
                if (post || c.base_unknown)
                {
                    out_ += any ? "; " : "";
                    out_ += post ? "self.__post_init__(" : "getattr(self, \"__post_init__\", lambda *a: None)(";
                    bool first = true;
                    for (const Field &f : c.fields)
                        if (f.init_var)
                        {
                            if (!first)
                                out_ += ", ";
                            first = false;
                            put(f.name);
                        }
                    out_ += ')';
                }
                else if (!any)
                    out_ += "pass";
                out_ += '\n';
            }
            if (c.repr && !c.has("__repr__"))
            {
                def(c, "def __repr__(self): return type(self).__name__ + \"(");
                bool any = false;
                for (const Field &f : c.fields)
                {
                    if (!f.repr || f.init_var)
                        continue;
                    out_ += any ? " + \", " : "";
                    any = true;
                    put(f.name);
                    out_ += "=\" + repr(";
                    slot(c, f, "self");
                    out_ += ')';
                }
                out_ += any ? " + \")\"\n" : ")\"\n";
            }
            if (c.eq && !c.has("__eq__"))
            {
                def(c, "def __eq__(self, other): return (");
                bool any = false;
                for (const Field &f : c.fields)
                {
                    if (!f.compare || f.init_var)
                        continue;
                    /* as the tuples Python compares: an item that is the same object is equal */
                    out_ += any ? " and (" : "(";
                    any = true;
                    slot(c, f, "self");
                    out_ += " is ";
                    slot(c, f, "other");
                    out_ += " or ";
                    slot(c, f, "self");
                    out_ += " == ";
                    slot(c, f, "other");
                    out_ += ')';
                }
                out_ += any ? ")" : "True)";
                out_ += same_class;
            }
            static const char *const orders[4][3] = {{"__lt__", " < ", "False"}, {"__le__", " < ", "True"},
                                                     {"__gt__", " > ", "False"}, {"__ge__", " > ", "True"}};
            for (int k = 0; c.order && k < 4; k++)
            {
                if (c.has(orders[k][0]))
                    continue;
                def(c, "def ");
                out_ += orders[k][0];
                out_ += "(self, other): return (";
                for (const Field &f : c.fields) /* the first field that is not equal decides */
                {
                    if (!f.compare || f.init_var)
                        continue;
                    slot(c, f, "self");
                    out_ += orders[k][1];
                    slot(c, f, "other");
                    out_ += " if ";
                    slot(c, f, "self");
                    out_ += " != ";
                    slot(c, f, "other");
                    out_ += " else ";
                }
                out_ += orders[k][2];
                out_ += ')';
                out_ += same_class;
            }
            if ((c.unsafe_hash || (c.eq && c.frozen)) && !c.has("__hash__"))
            {
                def(c, "def __hash__(self): return hash((");
                for (const Field &f : c.fields)
                    if (f.compare && f.hash && !f.init_var)
                    {
                        slot(c, f, "self");
                        out_ += ", ";
                    }
                out_ += "))\n";
            }
            for (const Field &f : c.fields)
            {
                if (!c.frozen || f.init_var || !f.owner.same(c.name))
                    continue;
                def(c, "@property\n");
                def(c, "def ");
                put(f.name);
                out_ += "(self): return self._frozen_";
                put(f.name);
                out_ += '\n';
                def(c, "@");
                put(f.name);
                out_ += ".setter\n";
                def(c, "def ");
                put(f.name);
                out_ += "(self, value): from dataclasses import _frozen_error; _frozen_error(\"";
                put(f.name);
                out_ += "\")\n";
            }
            if (c.named_tuple)
            {
                def(c, "_fields = (");
                for (const Field &f : c.fields)
                {
                    out_ += '"';
                    put(f.name);
                    out_ += "\", ";
                }
                out_ += ")\n";
                return;
            }
            def(c, "@staticmethod\n");
            def(c, "def _dc_fields(): return [");
            for (const Field &f : c.fields)
            {
                if (f.init_var)
                    continue;
                out_ += "[\"";
                put(f.name);
                out_ += "\", ";
                out_ += f.init ? "True, " : "False, ";
                out_ += f.repr ? "True, " : "False, ";
                out_ += f.compare ? "True, " : "False, ";
                out_ += !f.factory.empty() ? "\"factory\"" : !f.value.empty() ? "\"value\"" : "\"\"";
                out_ += "], ";
            }
            out_ += "]\n";
        }

        /* The class ends where its last statement does. */
        void Writer::close(Class &c, const char *end)
        {
            if (c.made || c.total_ordering)
            {
                if (c.one_line) /* class Empty: pass */
                {
                    copy_to(c.body);
                    out_ += '\n';
                    put(c.indent);
                    out_ += "    ";
                }
                const char *const at = line_end(end);
                copy_to(at);
                out_ += '\n';
                if (c.made)
                    methods(c);
                if (c.total_ordering)
                    ordering(c);
                put_line_number(line_at(at) + 1);
            }
            closed_.push_back(c);
        }

        const char *Writer::run(const char *filename, Token *where)
        {
            Lexer lexer;
            lexer.init(source_, filename);
            for (;;)
            {
                const Token t = lexer.next_token();
                if (t.type == TOK_ERROR)
                    return nullptr; /* the compiler finds it too, and says it better */
                toks_.push_back(t);
                if (t.type == TOK_EOF)
                    break;
            }

            for (size_t i = 0; i < toks_.size(); i++)
                if ((type(i) == TOK_IMPORT || type(i) == TOK_COMMA) && type(i + 3) == TOK_IDENTIFIER && span(toks_[i + 2]).is("as"))
                {
                    if (named(i + 1, "dataclasses"))
                        dataclasses_ = span(toks_[i + 3]);
                    else if (named(i + 1, "functools"))
                        functools_ = span(toks_[i + 3]);
                }

            int depth = 0;
            bool start = true, decorated = false, any = false;
            Class asked;
            Span decorated_by, ordered_by;
            const char *last = source_; /* the end of the last real token */
            for (size_t i = 0; i < toks_.size() && !error_;)
            {
                const Token &t = toks_[i];
                if (t.type == TOK_INDENT)
                {
                    depth++;
                    if (!open_.empty() && !open_.back().entered && depth == open_.back().depth + 1)
                    {
                        Class &c = open_.back();
                        c.entered = true;
                        c.indent = {t.start, t.start};
                        while (c.indent.begin > source_ && c.indent.begin[-1] != '\n')
                            c.indent.begin--;
                        c.indent.end = c.indent.begin;
                        while (*c.indent.end == ' ' || *c.indent.end == '\t')
                            c.indent.end++;
                    }
                    start = true;
                    i++;
                    continue;
                }
                if (t.type == TOK_DEDENT || t.type == TOK_EOF)
                {
                    depth -= t.type == TOK_DEDENT;
                    while (!open_.empty() && !open_.back().one_line && open_.back().entered &&
                           (depth <= open_.back().depth || t.type == TOK_EOF))
                    {
                        Class c = open_.back();
                        open_.pop_back();
                        close(c, last);
                    }
                    start = true;
                    i++;
                    continue;
                }
                if (t.type == TOK_NEWLINE)
                {
                    if (!open_.empty() && open_.back().one_line && depth == open_.back().depth)
                    {
                        Class c = open_.back();
                        open_.pop_back();
                        c.indent = {c.header, c.header};
                        while (c.indent.begin > source_ && c.indent.begin[-1] != '\n')
                            c.indent.begin--;
                        close(c, last);
                    }
                    start = true;
                    i++;
                    continue;
                }
                size_t next = i + 1;
                if (start && t.type == TOK_AT)
                {
                    size_t end = i;
                    while (!ends(end))
                        end = type(end) == TOK_LPAREN || type(end) == TOK_LBRACKET ? skip_brackets(end) : end + 1;
                    const size_t after = callee(i + 1, "dataclass");
                    if (after > i + 1 && (after == end || type(after) == TOK_LPAREN))
                    {
                        decorated = any = true;
                        asked = Class();
                        decorator(after, asked);
                        decorated_by = {t.start, line_end(span(toks_[end - 1]).end)};
                        if (line_at(decorated_by.begin) != line_at(decorated_by.end))
                        {
                            fail(i, "Write the options of @dataclass(...) on one line.");
                            break;
                        }
                    }
                    else if (after == i + 1 && end > i + 1 && callee(i + 1, "total_ordering", "functools") == end)
                    {
                        any = true;
                        ordered_by = {t.start, line_end(span(toks_[end - 1]).end)};
                    }
                    next = end;
                }
                else if (start && t.type == TOK_CLASS && type(i + 1) == TOK_IDENTIFIER)
                {
                    asked.total_ordering = !ordered_by.empty();
                    next = class_header(i, decorated, asked, decorated_by, ordered_by);
                    open_.back().depth = depth;
                    any = any || open_.back().named_tuple;
                    decorated = false;
                    ordered_by = Span();
                    asked = Class();
                }
                else if (start && (t.type == TOK_DEF || t.type == TOK_ASYNC))
                {
                    const size_t name = t.type == TOK_DEF ? i + 1 : i + 2;
                    if (!open_.empty() && depth == open_.back().depth + 1 && name < toks_.size())
                        open_.back().methods.push_back(span(toks_[name]));
                    decorated = false;
                }
                else if (start && (t.type == TOK_IDENTIFIER || t.type == TOK_UNDERSCORE) && type(i + 1) == TOK_COLON && !open_.empty() &&
                         (open_.back().one_line || depth == open_.back().depth + 1))
                    next = field(i, open_.back());
                if (next > i)
                    last = span(toks_[next - 1]).end > last && toks_[next - 1].length > 0 ? span(toks_[next - 1]).end : last;
                start = t.type == TOK_SEMICOLON;
                i = next;
            }
            if (error_)
            {
                *where = error_at_;
                return error_;
            }
            if (any)
                copy_to(source_ + strlen(source_));
            else
                out_.clear();
            return nullptr;
        }
    } /* namespace */

    const char *expand_dataclasses(const char *source, const char *filename, ct::String &out, Token *where)
    {
        out.clear();
        const bool decorated = source && strstr(source, "@") && (strstr(source, "dataclasses") || strstr(source, "total_ordering"));
        if (!decorated && !(source && strstr(source, "(NamedTuple)")) && !(source && strstr(source, "(typing.NamedTuple)")))
            return nullptr;
        Writer writer(source, out);
        return writer.run(filename, where);
    }
} /* namespace zen */
