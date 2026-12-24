# csv: reader, writer, DictReader, DictWriter and dialects. See docs/zenpy_csv.md.

QUOTE_MINIMAL = 0
QUOTE_ALL = 1
QUOTE_NONNUMERIC = 2
QUOTE_NONE = 3

_END = ["<end>"]
_UNSET = ["<unset>"]
_field_limit = 131072


class Error(Exception):
    pass


class Dialect:
    delimiter = ","
    quotechar = '"'
    escapechar = None
    doublequote = True
    skipinitialspace = False
    lineterminator = "\r\n"
    quoting = 0
    strict = False


class excel(Dialect):
    pass


class excel_tab(excel):
    delimiter = "\t"


class unix_dialect(excel):
    lineterminator = "\n"
    quoting = 1


_dialects = {"excel": excel, "excel-tab": excel_tab, "unix": unix_dialect}


def field_size_limit(new_limit=_UNSET):
    global _field_limit
    old = _field_limit
    if new_limit is not _UNSET:
        if not isinstance(new_limit, int):
            raise TypeError("limit must be an integer")
        _field_limit = new_limit
    return old


def register_dialect(name, dialect=None, **kw):
    if not isinstance(name, str):
        raise TypeError("dialect name must be a string")
    _dialects[name] = _Format(dialect, kw)


def unregister_dialect(name):
    if name not in _dialects:
        raise Error("unknown dialect")
    del _dialects[name]


def get_dialect(name):
    if name not in _dialects:
        raise Error("unknown dialect")
    return _Format(_dialects[name], {})


def list_dialects():
    return list(_dialects.keys())


def _one_char(value):
    # one character, which may take more than one byte
    return isinstance(value, str) and len(value) > 0 and len(value.ljust(2)) == len(value) + 1


_NAMES = ["delimiter", "quotechar", "escapechar", "doublequote", "skipinitialspace",
          "lineterminator", "quoting", "strict"]


class _Format:
    def __init__(self, dialect, options):
        if isinstance(dialect, str):
            if dialect not in _dialects:
                raise Error("unknown dialect")
            dialect = _dialects[dialect]
        for name in options:
            if name not in _NAMES:
                raise TypeError("'" + name + "' is an invalid keyword argument for this function")
        values = [",", '"', None, True, False, "\r\n", None, False]
        for i in range(8):
            name = _NAMES[i]
            if name in options:
                values[i] = options[name]
            elif dialect is not None:
                values[i] = getattr(dialect, name, values[i])
        self.delimiter = values[0]
        self.quotechar = values[1]
        self.escapechar = values[2]
        self.doublequote = bool(values[3])
        self.skipinitialspace = bool(values[4])
        self.lineterminator = values[5]
        self.quoting = values[6]
        self.strict = bool(values[7])
        if self.quoting is None:
            self.quoting = QUOTE_NONE if self.quotechar is None else QUOTE_MINIMAL
        if not isinstance(self.quoting, int) or self.quoting < 0 or self.quoting > 3:
            raise TypeError('bad "quoting" value')
        if not _one_char(self.delimiter):
            raise TypeError('"delimiter" must be a 1-character string')
        if self.escapechar is not None and not _one_char(self.escapechar):
            raise TypeError('"escapechar" must be a 1-character string')
        if self.quotechar is not None and not _one_char(self.quotechar):
            raise TypeError('"quotechar" must be a 1-character string')
        if self.quotechar is None and self.quoting != QUOTE_NONE:
            raise TypeError("quotechar must be set if quoting enabled")
        if not isinstance(self.lineterminator, str):
            raise TypeError('"lineterminator" must be a string')


# Parser states.
_START_RECORD = 0
_START_FIELD = 1
_ESCAPED = 2
_IN_FIELD = 3
_IN_QUOTED = 4
_ESCAPE_IN_QUOTED = 5
_QUOTE_IN_QUOTED = 6
_EAT_CRNL = 7
_AFTER_ESCAPED_CRNL = 8


def _find_from(line, what, start, size):
    j = line.find(what, start)
    if j < 0:
        return size
    return j


class reader:
    def __init__(self, csvfile, dialect="excel", **kw):
        self.dialect = _Format(dialect, kw)
        self.line_num = 0
        if not isinstance(csvfile, str) and hasattr(csvfile, "read"):
            # A zen file is not iterable: read the rest of it and split, keeping the line ends.
            self._lines = iter(csvfile.read().splitlines(True))
        else:
            self._lines = iter(csvfile)
        d = self.dialect
        self._delim = d.delimiter
        self._escape = d.escapechar
        self._quote = None if d.quoting == QUOTE_NONE else d.quotechar
        self._numbers = d.quoting == QUOTE_NONNUMERIC
        self._skip = d.skipinitialspace
        # split() cannot do it when spaces are both skipped and the delimiter
        self._plain = not (d.skipinitialspace and d.delimiter == " ")
        # one byte delimiter and quote, doubled quotes: _quoted_line() can read it
        self._quick = (self._plain and self._quote is not None and d.doublequote
                       and not self._numbers and len(d.delimiter) == 1 and len(self._quote) == 1
                       and d.delimiter != self._quote)

    def __iter__(self):
        return self

    def _next_line(self):
        line = next(self._lines, _END)
        if line is not _END:
            if not isinstance(line, str):
                raise Error("iterator should return strings, not " + _type_name(line)
                            + " (the file should be opened in text mode)")
            self.line_num += 1
        return line

    def __next__(self):
        line = self._next_line()
        if line is _END:
            raise StopIteration
        quote = self._quote
        escape = self._escape
        if (self._plain and (quote is None or line.find(quote) < 0)
                and (escape is None or line.find(escape) < 0)):
            body = line.rstrip("\r\n")
            if body.find("\n") < 0 and body.find("\r") < 0:
                if body == "":
                    return []
                fields = body.split(self._delim)
                if self._skip:
                    fields = [f.lstrip(" ") for f in fields]
                if len(body) > _field_limit:
                    for f in fields:
                        self._check_size(f)
                if self._numbers:
                    for i in range(len(fields)):
                        if fields[i] != "":
                            fields[i] = float(fields[i])
                return fields
        elif self._quick and escape is None:
            fields = self._quoted_line(line.rstrip("\r\n"))
            if fields is not None:
                return fields
        return self._parse(line)

    # The usual quoted line: whole in one piece, quotes doubled. None for anything else,
    # which the state machine then reads from the start.
    def _quoted_line(self, body):
        size = len(body)
        if size == 0 or size > _field_limit or body.find("\n") >= 0 or body.find("\r") >= 0:
            return None
        delim = self._delim
        quote = self._quote
        skip = self._skip
        fields = []
        i = 0
        while True:
            if skip:
                while i < size and body[i] == " ":
                    i += 1
            if i < size and body[i] == quote:
                i += 1
                j = body.find(quote, i)
                if j < 0:
                    return None
                field = body[i:j]
                j += 1
                while j < size and body[j] == quote:
                    k = body.find(quote, j + 1)
                    if k < 0:
                        return None
                    field += body[j:k]
                    j = k + 1
                fields.append(field)
                if j == size:
                    return fields
                if body[j] != delim:
                    return None
                i = j + 1
            else:
                j = body.find(delim, i)
                if j < 0:
                    fields.append(body[i:])
                    return fields
                fields.append(body[i:j])
                i = j + 1

    def _check_size(self, field):
        if len(field) > _field_limit:
            raise Error("field larger than field limit (" + str(_field_limit) + ")")

    def _parse(self, line):
        delim = self._delim
        quote = self._quote
        escape = self._escape
        skip = self._skip
        strict = self.dialect.strict
        doublequote = self.dialect.doublequote
        numbers = self._numbers
        dlen = len(delim)
        qlen = 0 if quote is None else len(quote)
        elen = 0 if escape is None else len(escape)
        fields = []
        parts = []
        numeric = False
        state = _START_RECORD
        # As in CPython, a field that went on after an escaped line break does not
        # end at the end of a line: only a delimiter or a line break ends it.
        open_ended = False
        while True:
            size = len(line)
            i = 0
            # cached position of the next special character, -1 = not looked for yet
            at_delim = -1
            at_cr = -1
            at_lf = -1
            at_escape = size if escape is None else -1
            at_quote = size if quote is None else -1
            at_quoted_escape = at_escape
            while i < size:
                if state == _IN_QUOTED:
                    if at_quote < i:
                        at_quote = _find_from(line, quote, i, size) if quote is not None else size
                    if at_quoted_escape < i:
                        at_quoted_escape = _find_from(line, escape, i, size)
                    j = at_quote if at_quote < at_quoted_escape else at_quoted_escape
                    if j > i:
                        parts.append(line[i:j])
                    if j >= size:
                        break
                    if j == at_quote:
                        state = _QUOTE_IN_QUOTED if doublequote else _IN_FIELD
                        i = j + qlen
                    else:
                        state = _ESCAPE_IN_QUOTED
                        i = j + elen
                    continue
                if state == _IN_FIELD:
                    if at_delim < i:
                        at_delim = _find_from(line, delim, i, size)
                    if at_cr < i:
                        at_cr = _find_from(line, "\r", i, size)
                    if at_lf < i:
                        at_lf = _find_from(line, "\n", i, size)
                    if at_escape < i:
                        at_escape = _find_from(line, escape, i, size)
                    j = at_delim
                    if at_cr < j:
                        j = at_cr
                    if at_lf < j:
                        j = at_lf
                    if at_escape < j:
                        j = at_escape
                    if j > i:
                        parts.append(line[i:j])
                    if j >= size:
                        break
                    open_ended = False
                    if j == at_escape:
                        state = _ESCAPED
                        i = j + elen
                        continue
                    field = "".join(parts)
                    self._check_size(field)
                    if numeric:
                        field = float(field)
                        numeric = False
                    fields.append(field)
                    parts = []
                    if j == at_delim:
                        state = _START_FIELD
                        i = j + dlen
                    else:
                        state = _EAT_CRNL
                        i = j + 1
                    continue

                c = line[i]
                if state == _START_RECORD:
                    if c == "\n" or c == "\r":
                        state = _EAT_CRNL
                        i += 1
                    else:
                        state = _START_FIELD
                elif state == _START_FIELD:
                    if c == "\n" or c == "\r":
                        fields.append("")
                        state = _EAT_CRNL
                        i += 1
                    elif quote is not None and line[i:i + qlen] == quote:
                        state = _IN_QUOTED
                        i += qlen
                    elif escape is not None and line[i:i + elen] == escape:
                        state = _ESCAPED
                        i += elen
                    elif c == " " and skip:
                        i += 1
                    elif line[i:i + dlen] == delim:
                        fields.append("")
                        i += dlen
                    else:
                        if numbers:
                            numeric = True
                        state = _IN_FIELD
                elif state == _ESCAPED:
                    parts.append(c)
                    state = _AFTER_ESCAPED_CRNL if c == "\n" or c == "\r" else _IN_FIELD
                    i += 1
                elif state == _AFTER_ESCAPED_CRNL:
                    state = _IN_FIELD
                    open_ended = True
                elif state == _ESCAPE_IN_QUOTED:
                    parts.append(c)
                    state = _IN_QUOTED
                    i += 1
                elif state == _QUOTE_IN_QUOTED:
                    if quote is not None and line[i:i + qlen] == quote:
                        parts.append(quote)
                        state = _IN_QUOTED
                        i += qlen
                    elif line[i:i + dlen] == delim or c == "\n" or c == "\r":
                        field = "".join(parts)
                        self._check_size(field)
                        if numeric:
                            field = float(field)
                            numeric = False
                        fields.append(field)
                        parts = []
                        if c == "\n" or c == "\r":
                            state = _EAT_CRNL
                            i += 1
                        else:
                            state = _START_FIELD
                            i += dlen
                    elif not strict:
                        state = _IN_FIELD
                        parts.append(c)
                        i += 1
                    else:
                        raise Error("'" + delim + "' expected after '" + self.dialect.quotechar + "'")
                else:
                    if c != "\n" and c != "\r":
                        raise Error("new-line character seen in unquoted field - do you need to"
                                    " open the file with newline=''?")
                    i += 1

            # the end of the line
            if (state == _START_FIELD or state == _QUOTE_IN_QUOTED
                    or (state == _IN_FIELD and not open_ended)):
                field = "".join(parts)
                self._check_size(field)
                if numeric:
                    field = float(field)
                    numeric = False
                fields.append(field)
                parts = []
                state = _START_RECORD
            elif state == _ESCAPED:
                parts.append("\n")
                state = _IN_FIELD
            elif state == _ESCAPE_IN_QUOTED:
                parts.append("\n")
                state = _IN_QUOTED
            elif state == _EAT_CRNL:
                state = _START_RECORD
            if state == _START_RECORD:
                return fields

            line = self._next_line()
            if line is _END:
                field = "".join(parts)
                if len(field) > 0 or state == _IN_QUOTED:
                    if strict:
                        raise Error("unexpected end of data")
                    if numeric:
                        field = float(field)
                    fields.append(field)
                    return fields
                raise StopIteration


def _type_name(value):
    if value is None:
        return "NoneType"
    t = type(value)
    if isinstance(t, str):
        return t
    return t.__name__


class writer:
    def __init__(self, csvfile, dialect="excel", **kw):
        if not hasattr(csvfile, "write"):
            raise TypeError('argument 1 must have a "write" method')
        self._file = csvfile
        self.dialect = _Format(dialect, kw)
        d = self.dialect
        specials = []
        candidates = [d.delimiter, d.quotechar, d.escapechar, "\n", "\r"] + list(d.lineterminator)
        for c in candidates:
            if c is not None and c not in specials:
                specials.append(c)
        self._specials = specials

    def writerows(self, rows):
        for row in rows:
            self.writerow(row)

    def writerow(self, row):
        if row is None or isinstance(row, (int, float)):
            raise Error("iterable expected, not " + _type_name(row))
        d = self.dialect
        quoting = d.quoting
        out = []
        for value in row:
            if isinstance(value, str):
                text = value
            elif value is None:
                text = ""
            else:
                text = str(value)
            quoted = quoting == QUOTE_ALL or (quoting == QUOTE_NONNUMERIC
                                              and not isinstance(value, (int, float)))
            special = False
            for c in self._specials:
                if text.find(c) >= 0:
                    special = True
                    break
            if special:
                escape = d.escapechar
                quote = d.quotechar
                if quoting == QUOTE_NONE:
                    if escape is None:
                        raise Error("need to escape, but no escapechar set")
                    # the escape character first, so that the ones added are not escaped again
                    if text.find(escape) >= 0:
                        text = text.replace(escape, escape + escape)
                    for c in self._specials:
                        if c != escape and text.find(c) >= 0:
                            text = text.replace(c, escape + c)
                else:
                    for c in self._specials:
                        if c != quote and c != escape and text.find(c) >= 0:
                            quoted = True
                            break
                    if escape is not None and text.find(escape) >= 0:
                        text = text.replace(escape, escape + escape)
                    if text.find(quote) >= 0:
                        if d.doublequote:
                            text = text.replace(quote, quote + quote)
                            quoted = True
                        elif escape is None:
                            raise Error("need to escape, but no escapechar set")
                        elif quote != escape:
                            text = text.replace(quote, escape + quote)
            if text == "" and d.delimiter == " " and d.skipinitialspace:
                if quoting == QUOTE_NONE:
                    raise Error("empty field must be quoted if delimiter is a space and"
                                " skipinitialspace is true")
                quoted = True
            if quoted:
                text = d.quotechar + text + d.quotechar
            out.append(text)
        line = d.delimiter.join(out)
        if line == "" and len(out) == 1:
            if quoting == QUOTE_NONE:
                raise Error("single empty field record must be quoted")
            line = d.quotechar + d.quotechar
        return self._file.write(line + d.lineterminator)


class DictReader:
    def __init__(self, f, fieldnames=None, restkey=None, restval=None, dialect="excel", **kw):
        self.restkey = restkey
        self.restval = restval
        self.reader = reader(f, dialect, **kw)
        self.dialect = dialect
        # read now: there are no properties to read the header on first use
        if fieldnames is None:
            fieldnames = next(self.reader, None)
        self.fieldnames = fieldnames
        self.line_num = self.reader.line_num

    def __iter__(self):
        return self

    def __next__(self):
        row = next(self.reader, _END)
        while row is not _END and len(row) == 0:
            row = next(self.reader, _END)
        self.line_num = self.reader.line_num
        if row is _END or self.fieldnames is None:
            raise StopIteration
        names = self.fieldnames
        have = len(row)
        want = len(names)
        out = {}
        for i in range(want if want < have else have):
            out[names[i]] = row[i]
        if want < have:
            out[self.restkey] = row[want:]
        else:
            for i in range(have, want):
                out[names[i]] = self.restval
        return out


class DictWriter:
    def __init__(self, f, fieldnames, restval="", extrasaction="raise", dialect="excel", **kw):
        if extrasaction.lower() != "raise" and extrasaction.lower() != "ignore":
            raise ValueError("extrasaction (" + extrasaction + ") must be 'raise' or 'ignore'")
        self.fieldnames = list(fieldnames)
        self.restval = restval
        self.extrasaction = extrasaction.lower()
        self.writer = writer(f, dialect, **kw)

    def writeheader(self):
        return self.writer.writerow(self.fieldnames)

    def writerow(self, rowdict):
        if self.extrasaction == "raise":
            wrong = [repr(k) for k in rowdict if k not in self.fieldnames]
            if wrong:
                raise ValueError("dict contains fields not in fieldnames: " + ", ".join(wrong))
        return self.writer.writerow([rowdict.get(name, self.restval) for name in self.fieldnames])

    def writerows(self, rowdicts):
        for rowdict in rowdicts:
            self.writerow(rowdict)
