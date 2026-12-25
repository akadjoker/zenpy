# urllib.parse: take addresses apart, put them together, and the %xx texts of them. See docs/zenpy_urllib_parse.md.
import re
from base64 import b16decode, b16encode
from collections import namedtuple

uses_relative = ["", "ftp", "http", "gopher", "nntp", "imap", "wais", "file", "https", "shttp", "mms", "prospero", "rtsp",
                 "rtsps", "rtspu", "sftp", "svn", "svn+ssh", "ws", "wss"]
uses_netloc = ["", "ftp", "http", "gopher", "nntp", "telnet", "imap", "wais", "file", "mms", "https", "shttp", "snews",
               "prospero", "rtsp", "rtsps", "rtspu", "rsync", "svn", "svn+ssh", "sftp", "nfs", "git", "git+ssh", "ws",
               "wss", "itms-services"]
uses_params = ["", "ftp", "hdl", "prospero", "http", "imap", "https", "shttp", "rtsp", "rtsps", "rtspu", "sip", "sips",
               "mms", "sftp", "tel"]

_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*:")
_ESCAPES = re.compile(r"(?:%[0-9A-Fa-f][0-9A-Fa-f])+")
_CONTROL = "".join([chr(i) for i in range(33)])


def _userinfo(netloc):
    user, at, host = netloc.rpartition("@")
    if not at:
        return None, None
    name, colon, password = user.partition(":")
    return name, password if colon else None


def _hostinfo(netloc):
    host = netloc.rpartition("@")[2]
    before, bracket, rest = host.partition("[")
    if bracket:
        name, _, port = rest.partition("]")
        port = port.partition(":")[2]
    else:
        name, _, port = host.partition(":")
    return name, port or None


def _hostname(netloc):
    name = _hostinfo(netloc)[0]
    if not name:
        return None
    name, percent, zone = name.partition("%")
    return name.lower() + percent + zone


def _port(netloc):
    port = _hostinfo(netloc)[1]
    if port is None:
        return None
    if not re.fullmatch("[0-9]+", port):
        raise ValueError(f"Port could not be cast to integer value as {port!r}")
    if len(port.lstrip("0")) > 5 or int(port) > 65535:
        raise ValueError("Port out of range 0-65535")
    return int(port)


class SplitResult(namedtuple("SplitResult", "scheme netloc path query fragment")):
    @property
    def username(self):
        return _userinfo(self.netloc)[0]

    @property
    def password(self):
        return _userinfo(self.netloc)[1]

    @property
    def hostname(self):
        return _hostname(self.netloc)

    @property
    def port(self):
        return _port(self.netloc)

    def geturl(self):
        return urlunsplit(self)


class ParseResult(namedtuple("ParseResult", "scheme netloc path params query fragment")):
    @property
    def username(self):
        return _userinfo(self.netloc)[0]

    @property
    def password(self):
        return _userinfo(self.netloc)[1]

    @property
    def hostname(self):
        return _hostname(self.netloc)

    @property
    def port(self):
        return _port(self.netloc)

    def geturl(self):
        return urlunparse(self)


class DefragResult(namedtuple("DefragResult", "url fragment")):
    def geturl(self):
        return self.url + "#" + self.fragment if self.fragment else self.url


def _check_brackets(netloc):
    if ("[" in netloc) != ("]" in netloc):
        raise ValueError("Invalid IPv6 URL")
    if "[" not in netloc:
        return
    before, _, rest = netloc.rpartition("@")[2].partition("[")
    name, _, port = rest.partition("]")
    if before or (port and not port.startswith(":")):
        raise ValueError("Invalid IPv6 URL")
    if name.startswith("v"):
        if not re.fullmatch(r"v[a-fA-F0-9]+\..+", name):
            raise ValueError("IPvFuture address is invalid")
    elif re.fullmatch(r"[0-9]+(\.[0-9]+){3}", name):
        raise ValueError("An IPv4 address cannot be in brackets")
    elif not re.fullmatch(r"[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*(%.+)?", name):
        raise ValueError(f"{name!r} does not appear to be an IPv4 or IPv6 address")


def urlsplit(url, scheme="", allow_fragments=True):
    url = url.lstrip(_CONTROL)
    scheme = scheme.strip(_CONTROL)
    for c in "\t\r\n":
        url = url.replace(c, "")
        scheme = scheme.replace(c, "")
    netloc = query = fragment = ""
    found = _SCHEME.match(url)
    if found:
        scheme = found.group()[:-1].lower()
        url = url[found.end():]
    if url[:2] == "//":
        end = re.search("[/?#]|$", url[2:]).start() + 2
        netloc, url = url[2:end], url[end:]
        _check_brackets(netloc)
    if allow_fragments:
        url, _, fragment = url.partition("#")
    url, _, query = url.partition("?")
    return SplitResult(scheme, netloc, url, query, fragment)


def urlparse(url, scheme="", allow_fragments=True):
    scheme, netloc, path, query, fragment = urlsplit(url, scheme, allow_fragments)
    params = ""
    if scheme in uses_params:
        at = path.find(";", max(path.rfind("/"), 0))
        if at >= 0:
            path, params = path[:at], path[at + 1:]
    return ParseResult(scheme, netloc, path, params, query, fragment)


def urlunsplit(components):
    scheme, netloc, url, query, fragment = components
    if netloc or (scheme and scheme in uses_netloc and url[:2] != "//"):
        if url and url[:1] != "/":
            url = "/" + url
        url = "//" + (netloc or "") + url
    if scheme:
        url = scheme + ":" + url
    if query:
        url = url + "?" + query
    if fragment:
        url = url + "#" + fragment
    return url


def urlunparse(components):
    scheme, netloc, url, params, query, fragment = components
    if params:
        url = url + ";" + params
    return urlunsplit((scheme, netloc, url, query, fragment))


def urljoin(base, url, allow_fragments=True):
    if not base:
        return url
    if not url:
        return base
    base_scheme, base_netloc, base_path, base_params, base_query, _ = urlparse(base, "", allow_fragments)
    scheme, netloc, path, params, query, fragment = urlparse(url, base_scheme, allow_fragments)
    if scheme != base_scheme or scheme not in uses_relative:
        return url
    if scheme in uses_netloc:
        if netloc:
            return urlunparse((scheme, netloc, path, params, query, fragment))
        netloc = base_netloc
    if not path and not params:
        return urlunparse((scheme, netloc, base_path, base_params, query or base_query, fragment))
    parts = path.split("/")
    if path[:1] != "/":
        above = base_path.split("/")
        if above[-1] != "":
            above.pop()
        parts = above + parts
        parts = parts[:1] + [p for p in parts[1:-1] if p] + parts[-1:] if len(parts) > 1 else parts
    out = []
    for part in parts:
        if part == "..":
            if out:
                out.pop()
        elif part != ".":
            out.append(part)
    if parts[-1] in (".", ".."):
        out.append("")
    return urlunparse((scheme, netloc, "/".join(out) or "/", params, query, fragment))


def urldefrag(url):
    if "#" not in url:
        return DefragResult(url, "")
    scheme, netloc, path, params, query, fragment = urlparse(url)
    return DefragResult(urlunparse((scheme, netloc, path, params, query, "")), fragment)


def quote(string, safe="/", encoding=None, errors=None):
    if not isinstance(string, str):
        raise TypeError("quote_from_bytes() expected bytes")
    out, keep = [], "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~" + safe
    for c in string:  # each one is a byte: a str is UTF-8
        out.append(c if c in keep else "%" + b16encode(c))
    return "".join(out)


quote_from_bytes = quote


def quote_plus(string, safe="", encoding=None, errors=None):
    if " " not in string:
        return quote(string, safe)
    return quote(string, safe + " ").replace(" ", "+")


def unquote_to_bytes(string):
    return _ESCAPES.sub(lambda found: b16decode(found.group().replace("%", "").upper()), string)


def unquote(string, encoding="utf-8", errors="replace"):
    if "%" not in string:
        return string
    return _ESCAPES.sub(lambda found: b16decode(found.group().replace("%", "").upper()).decode(
        encoding or "utf-8", errors or "replace"), string)


def unquote_plus(string, encoding="utf-8", errors="replace"):
    return unquote(string.replace("+", " "), encoding, errors)


def urlencode(query, doseq=False, safe="", encoding=None, errors=None, quote_via=quote_plus):
    if hasattr(query, "items"):
        query = query.items()
    elif not isinstance(query, (list, tuple)) or (query and not isinstance(query[0], tuple)):
        raise TypeError("not a valid non-string sequence or mapping object")
    out = []
    for name, value in query:
        name = quote_via(str(name), safe) + "="
        try:
            many = doseq and not isinstance(value, str) and len(value) >= 0
        except TypeError:
            many = False
        for one in value if many else [value]:
            out.append(name + quote_via(str(one), safe))
    return "&".join(out)


def parse_qsl(qs, keep_blank_values=False, strict_parsing=False, encoding="utf-8", errors="replace", max_num_fields=None,
              separator="&"):
    if not separator or not isinstance(separator, str):
        raise ValueError("Separator must be of type string or bytes.")
    if not qs:
        return []
    if max_num_fields is not None and max_num_fields < 1 + qs.count(separator):
        raise ValueError("Max number of fields exceeded")
    out = []
    for field in qs.split(separator):
        if not field and not strict_parsing:
            continue
        name, equals, value = field.partition("=")
        if not equals and strict_parsing:
            raise ValueError(f"bad query field: {field!r}")
        if value or keep_blank_values:
            out.append((unquote_plus(name, encoding, errors), unquote_plus(value, encoding, errors)))
    return out


def parse_qs(qs, keep_blank_values=False, strict_parsing=False, encoding="utf-8", errors="replace", max_num_fields=None,
             separator="&"):
    out = {}
    for name, value in parse_qsl(qs, keep_blank_values, strict_parsing, encoding, errors, max_num_fields, separator):
        out.setdefault(name, []).append(value)
    return out
