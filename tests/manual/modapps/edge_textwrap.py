import textwrap

text = ("The well-known e-mail--as they say--arrived at 10-12 h.  Ação, coração e "
        "órgãos: supercalifragilisticexpialidocious!\tTab\nnew line.")
for w in [1, 5, 11, 24]:
    print(w, textwrap.wrap(text, w))
print(textwrap.fill(text, 30, initial_indent="* ", subsequent_indent="  "))
print(textwrap.wrap(text, 12, break_long_words=False))
print(textwrap.wrap(text, 12, break_on_hyphens=False))
print(textwrap.wrap(text, 16, max_lines=3))
print(textwrap.wrap(text, 16, max_lines=2, placeholder="…"))
print(textwrap.wrap("  a   b  ", 3, drop_whitespace=False), textwrap.wrap(""), textwrap.wrap("    "), repr(textwrap.fill("")))
print(textwrap.TextWrapper(width=9).fill("éééé éééé éééé ééééééééééééé"))
print(repr(textwrap.shorten("Hello  world this is long", 15)), repr(textwrap.shorten("Hello world", 11)))
print(repr(textwrap.shorten("Hello world", 8)), repr(textwrap.shorten("Hello world", 10, placeholder="...")))
for t in ["    a\n      b\n    c", "\ta\n\tb", "  a\n\n   \n  b\n", "a\n  b", "", "   ", " \ta\n  b", "  é\n  ü"]:
    print(repr(textwrap.dedent(t)), repr(textwrap.indent(t, "> ")))
print(repr(textwrap.indent("a\n\nb\r\nc", "+", lambda line: True)))
for f in [lambda: textwrap.wrap("a", 0), lambda: textwrap.shorten("hello world", 3)]:
    try:
        f()
    except ValueError as e:
        print(e)
