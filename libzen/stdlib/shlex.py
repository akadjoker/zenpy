# shlex: split, join and quote, as a POSIX shell reads a line. See docs/zenpy_small_modules.md.


def split(s, comments=False, posix=True):
    words = []
    word = None         # None between two words
    mark = ""           # the quotation mark we are in
    i = 0
    while i < len(s):
        c = s[i]
        i += 1
        if mark:
            if c == mark:
                mark = ""
            elif c == "\\" and mark == "\"" and i < len(s) and s[i] in "\"\\":
                word += s[i]
                i += 1
            else:
                word += c
        elif c in " \t\r\n":
            if word is not None:
                words.append(word)
            word = None
        elif c == "#" and comments and word is None:
            while i < len(s) and s[i] != "\n":
                i += 1
        else:
            word = word or ""
            if c in "'\"":
                mark = c
            elif c == "\\":
                if i == len(s):
                    raise ValueError("No escaped character")
                word += s[i]
                i += 1
            else:
                word += c
    if mark:
        raise ValueError("No closing quotation")
    if word is not None:
        words.append(word)
    return words


def quote(s):
    if s and all([c.isalnum() and c < "\x7f" or c in "@%+=:,./-_" for c in s]):
        return s
    return "'" + s.replace("'", "'\"'\"'") + "'"


def join(words):
    return " ".join([quote(word) for word in words])
