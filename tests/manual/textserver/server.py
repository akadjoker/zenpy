# A web application server without sockets: raw request text in, raw response text out.
# Request parsing, routing with typed parameters, middleware, sessions with cookies, a template engine,
# a JSON store on disk, a log file, an LRU cache, rate limiting, base64 and a hash written by hand.
# The same file runs in CPython and in zen; the output must match line by line.
# Run it from a scratch folder: it writes ./srv_data and empties it at the end.

import os
import json

DATA_DIR = "srv_data"


# ---------------------------------------------------------------- small helpers

def utf8_len(s):
    # bytes of s in UTF-8; the same number in CPython (code points) and in zen (bytes)
    n = 0
    for c in s:
        o = ord(c)
        if o < 0x80:
            n += 1
        elif o < 0x800:
            n += 2
        elif o < 0x10000:
            n += 3
        elif o < 0x110000:
            n += 4
    if n == len(s):
        return n
    return n


def fnv1a(text):
    h = 2166136261
    for c in text:
        h = h ^ (ord(c) & 0xFF)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def b64encode(text):
    data = [ord(c) & 0xFF for c in text]
    out = []
    i = 0
    while i < len(data):
        chunk = data[i:i + 3]
        n = len(chunk)
        while len(chunk) < 3:
            chunk.append(0)
        v = (chunk[0] << 16) | (chunk[1] << 8) | chunk[2]
        quad = [B64[(v >> 18) & 63], B64[(v >> 12) & 63], B64[(v >> 6) & 63], B64[v & 63]]
        if n < 3:
            quad[3] = "="
        if n < 2:
            quad[2] = "="
        out.append("".join(quad))
        i += 3
    return "".join(out)


def b64decode(text):
    lookup = {}
    for i in range(len(B64)):
        lookup[B64[i]] = i
    out = []
    i = 0
    while i + 4 <= len(text):
        quad = text[i:i + 4]
        v = 0
        pad = 0
        for c in quad:
            v = v << 6
            if c == "=":
                pad += 1
            elif c in lookup:
                v = v | lookup[c]
            else:
                raise ValueError("bad base64 character %r" % c)
        chars = [chr((v >> 16) & 255), chr((v >> 8) & 255), chr(v & 255)]
        out.append("".join(chars[:3 - pad]))
        i += 4
    if i != len(text):
        raise ValueError("base64 length %d is not a multiple of 4" % len(text))
    return "".join(out)


HEX = "0123456789ABCDEF"
SAFE = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~"


def url_quote(s):
    out = []
    for c in s:
        if c in SAFE:
            out.append(c)
        else:
            o = ord(c)
            out.append("%" + HEX[(o >> 4) & 15] + HEX[o & 15])
    return "".join(out)


def url_unquote(s):
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "%" and i + 2 < len(s) + 0 and s[i + 1] in HEX + "abcdef" and s[i + 2] in HEX + "abcdef":
            out.append(chr(int(s[i + 1:i + 3], 16)))
            i += 3
        elif c == "+":
            out.append(" ")
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse_query(qs):
    params = {}
    if qs == "":
        return params
    for part in qs.split("&"):
        if part == "":
            continue
        if "=" in part:
            k, v = part.split("=", 1)
        else:
            k = part
            v = ""
        k = url_unquote(k)
        v = url_unquote(v)
        if k in params:
            params[k].append(v)
        else:
            params[k] = [v]
    return params


def html_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ---------------------------------------------------------------- errors

class HttpError(Exception):
    status = 500
    reason = "Internal Server Error"

    def __init__(self, detail):
        Exception.__init__(self, detail)
        self.detail = detail


class BadRequest(HttpError):
    status = 400
    reason = "Bad Request"


class Unauthorized(HttpError):
    status = 401
    reason = "Unauthorized"


class NotFound(HttpError):
    status = 404
    reason = "Not Found"


class MethodNotAllowed(HttpError):
    status = 405
    reason = "Method Not Allowed"

    def __init__(self, detail, allowed):
        HttpError.__init__(self, detail)
        self.allowed = allowed


class TooMany(HttpError):
    status = 429
    reason = "Too Many Requests"


# ---------------------------------------------------------------- request / response

class Request:
    def __init__(self, method, path, query, headers, body):
        self.method = method
        self.path = path
        self.query = query
        self.headers = headers
        self.body = body
        self.params = {}
        self.session = None
        self.user = None
        self.cookies = {}

    def header(self, name, default=None):
        key = name.lower()
        if key in self.headers:
            return self.headers[key]
        return default

    def arg(self, name, default=""):
        if name in self.query:
            return self.query[name][0]
        return default

    def json(self):
        try:
            return json.loads(self.body)
        except ValueError:
            raise BadRequest("body is not JSON")


def parse_request(raw):
    if "\r\n\r\n" in raw:
        head, body = raw.split("\r\n\r\n", 1)
    else:
        head = raw
        body = ""
    lines = head.split("\r\n")
    first = lines[0].split(" ")
    if len(first) != 3:
        raise BadRequest("bad request line %r" % lines[0])
    method, target, version = first
    if not version.startswith("HTTP/1."):
        raise BadRequest("unsupported version " + version)
    headers = {}
    for line in lines[1:]:
        if ":" not in line:
            raise BadRequest("bad header line %r" % line)
        name, value = line.split(":", 1)
        headers[name.strip().lower()] = value.strip()
    if "content-length" in headers:
        want = int(headers["content-length"])
        if utf8_len(body) != want:
            raise BadRequest("body is %d bytes, Content-Length says %d" % (utf8_len(body), want))
    if "?" in target:
        path, qs = target.split("?", 1)
    else:
        path = target
        qs = ""
    req = Request(method.upper(), url_unquote(path), parse_query(qs), headers, body)
    if "cookie" in headers:
        for part in headers["cookie"].split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                req.cookies[k] = v
    return req


class Response:
    def __init__(self, status, body, content_type="text/plain"):
        self.status = status
        self.body = body
        self.headers = {"Content-Type": content_type}

    def render(self):
        reasons = {200: "OK", 201: "Created", 204: "No Content", 302: "Found"}
        reason = reasons.get(self.status, "Status")
        lines = ["HTTP/1.1 %d %s" % (self.status, reason)]
        self.headers["Content-Length"] = str(utf8_len(self.body))
        for name in sorted(self.headers):
            lines.append("%s: %s" % (name, self.headers[name]))
        return "\r\n".join(lines) + "\r\n\r\n" + self.body


def error_response(err):
    resp = Response(err.status, json.dumps({"error": err.reason, "detail": err.detail}), "application/json")
    lines = resp.render().split("\r\n")
    lines[0] = "HTTP/1.1 %d %s" % (err.status, err.reason)
    if isinstance(err, MethodNotAllowed):
        lines.insert(1, "Allow: " + ", ".join(err.allowed))
    return "\r\n".join(lines)


# ---------------------------------------------------------------- routing

class Route:
    def __init__(self, method, pattern, handler):
        self.method = method
        self.pattern = pattern
        self.handler = handler
        self.parts = [p for p in pattern.split("/") if p != ""]

    def match_path(self, path):
        segs = [p for p in path.split("/") if p != ""]
        if len(segs) != len(self.parts):
            return None
        params = {}
        for i in range(len(segs)):
            want = self.parts[i]
            got = segs[i]
            if want.startswith("<") and want.endswith(">"):
                spec = want[1:-1]
                kind = "str"
                if ":" in spec:
                    kind, name = spec.split(":", 1)
                else:
                    name = spec
                if kind == "int":
                    if not (got.isdigit() or (got.startswith("-") and got[1:].isdigit())):
                        return None
                    params[name] = int(got)
                elif kind == "slug":
                    for c in got:
                        if not (c.isalnum() or c == "-"):
                            return None
                    params[name] = got
                else:
                    params[name] = got
            elif want != got:
                return None
        return params


class App:
    def __init__(self, name):
        self.name = name
        self.routes = []
        self.middleware = []
        self.stats = {}

    def route(self, method, pattern):
        def register(fn):
            self.routes.append(Route(method, pattern, fn))
            return fn
        return register

    def use(self, mw):
        self.middleware.append(mw)

    def dispatch(self, req):
        allowed = []
        for r in self.routes:
            params = r.match_path(req.path)
            if params is None:
                continue
            if r.method != req.method:
                allowed.append(r.method)
                continue
            req.params = params
            return r.handler(req)
        if len(allowed) > 0:
            raise MethodNotAllowed("%s not allowed on %s" % (req.method, req.path), sorted(allowed))
        raise NotFound("no route for " + req.path)

    def handle(self, raw):
        try:
            req = parse_request(raw)
        except HttpError as e:
            self.count("bad")
            return error_response(e)
        except ValueError as e:
            self.count("bad")
            return error_response(BadRequest(str(e)))

        def run(i):
            if i < len(self.middleware):
                return self.middleware[i](req, lambda: run(i + 1))
            return self.dispatch(req)

        try:
            result = run(0)
        except HttpError as e:
            self.count(str(e.status))
            return error_response(e)
        except Exception as e:
            self.count("500")
            return error_response(HttpError("%s: %s" % (type(e).__name__, e)))
        if isinstance(result, Response):
            resp = result
        elif isinstance(result, dict) or isinstance(result, list):
            resp = Response(200, json.dumps(result), "application/json")
        else:
            resp = Response(200, str(result))
        self.count(str(resp.status))
        return resp.render()

    def count(self, key):
        self.stats[key] = self.stats.get(key, 0) + 1


# ---------------------------------------------------------------- template engine

class TemplateError(Exception):
    pass


def tokenize_template(src):
    tokens = []
    i = 0
    while i < len(src):
        a = src.find("{{", i)
        b = src.find("{%", i)
        if a < 0 and b < 0:
            tokens.append(["text", src[i:]])
            break
        if a < 0 or (b >= 0 and b < a):
            start = b
            end = src.find("%}", start)
            kind = "tag"
        else:
            start = a
            end = src.find("}}", start)
            kind = "var"
        if end < 0:
            raise TemplateError("unclosed %s at %d" % (kind, start))
        if start > i:
            tokens.append(["text", src[i:start]])
        tokens.append([kind, src[start + 2:end].strip()])
        i = end + 2
    return tokens


def parse_template(tokens, pos, stop):
    nodes = []
    while pos < len(tokens):
        kind, text = tokens[pos]
        if kind == "tag":
            words = text.split()
            if words[0] in stop:
                return nodes, pos
            if words[0] == "for":
                if len(words) != 4 or words[2] != "in":
                    raise TemplateError("bad for: " + text)
                body, pos = parse_template(tokens, pos + 1, ["endfor", "else"])
                empty = []
                if tokens[pos][1] == "else":
                    empty, pos = parse_template(tokens, pos + 1, ["endfor"])
                nodes.append(["for", words[1], words[3], body, empty])
            elif words[0] == "if":
                then, pos = parse_template(tokens, pos + 1, ["else", "endif"])
                other = []
                if tokens[pos][1] == "else":
                    other, pos = parse_template(tokens, pos + 1, ["endif"])
                nodes.append(["if", " ".join(words[1:]), then, other])
            else:
                raise TemplateError("unknown tag " + words[0])
        else:
            nodes.append([kind, text])
        pos += 1
    if len(stop) > 0:
        raise TemplateError("missing " + stop[-1])
    return nodes, pos


def lookup(ctx, expr):
    parts = expr.split(".")
    if parts[0] not in ctx:
        return None
    v = ctx[parts[0]]
    for p in parts[1:]:
        if isinstance(v, dict):
            v = v.get(p)
        elif isinstance(v, list) and p.isdigit():
            idx = int(p)
            v = v[idx] if idx < len(v) else None
        elif p == "length":
            v = len(v)
        else:
            return None
    return v


def apply_filters(value, filters):
    for f in filters:
        name = f
        arg = None
        if ":" in f:
            name, arg = f.split(":", 1)
            arg = arg.strip("'\"")
        if name == "upper":
            value = str(value).upper()
        elif name == "lower":
            value = str(value).lower()
        elif name == "default":
            if value is None or value == "":
                value = arg
        elif name == "length":
            value = len(value)
        elif name == "join":
            value = arg.join([str(x) for x in value])
        elif name == "truncate":
            n = int(arg)
            s = str(value)
            value = s if len(s) <= n else s[:n - 3] + "..."
        elif name == "money":
            cents = int(value)
            sign = "-" if cents < 0 else ""
            value = "%s%d.%02d" % (sign, abs(cents) // 100, abs(cents) % 100)
        elif name == "safe":
            value = ["safe", str(value)]
        else:
            raise TemplateError("unknown filter " + name)
    return value


def truth(ctx, cond):
    negate = False
    if cond.startswith("not "):
        negate = True
        cond = cond[4:]
    if " == " in cond:
        left, right = cond.split(" == ", 1)
        v = str(lookup(ctx, left.strip())) == right.strip().strip("'\"")
    elif " > " in cond:
        left, right = cond.split(" > ", 1)
        lv = lookup(ctx, left.strip())
        v = lv is not None and lv > int(right)
    else:
        lv = lookup(ctx, cond.strip())
        v = not (lv is None or lv is False or lv == 0 or lv == "" or lv == [] or lv == {})
    return v != negate


def render_nodes(nodes, ctx, out):
    for node in nodes:
        k = node[0]
        if k == "text":
            out.append(node[1])
        elif k == "var":
            pieces = [p.strip() for p in node[1].split("|")]
            value = apply_filters(lookup(ctx, pieces[0]), pieces[1:])
            if isinstance(value, list) and len(value) == 2 and value[0] == "safe":
                out.append(value[1])
            elif value is None:
                out.append("")
            else:
                out.append(html_escape(str(value)))
        elif k == "for":
            seq = lookup(ctx, node[2])
            if not seq:
                render_nodes(node[4], ctx, out)
                continue
            i = 0
            for item in seq:
                inner = dict(ctx)
                inner[node[1]] = item
                inner["loop"] = {"index": i + 1, "first": i == 0, "last": i == len(seq) - 1}
                render_nodes(node[3], inner, out)
                i += 1
        elif k == "if":
            if truth(ctx, node[1]):
                render_nodes(node[2], ctx, out)
            else:
                render_nodes(node[3], ctx, out)


TEMPLATE_CACHE = {}


def render(src, ctx):
    key = fnv1a(src)
    if key not in TEMPLATE_CACHE:
        nodes, end = parse_template(tokenize_template(src), 0, [])
        TEMPLATE_CACHE[key] = nodes
    out = []
    render_nodes(TEMPLATE_CACHE[key], ctx, out)
    return "".join(out)


# ---------------------------------------------------------------- storage

class Store:
    def __init__(self, folder):
        self.folder = folder
        if not os.path.exists(folder):
            os.mkdir(folder)
        self.next_id = 1
        self.loads = 0
        self.saves = 0

    def path(self, kind, ident):
        return os.path.join(self.folder, "%s_%04d.json" % (kind, ident))

    def save(self, kind, obj):
        if "id" not in obj or obj["id"] is None:
            obj["id"] = self.next_id
            self.next_id += 1
        with open(self.path(kind, obj["id"]), "w") as f:
            f.write(json.dumps(obj, indent=2))
        self.saves += 1
        return obj

    def load(self, kind, ident):
        p = self.path(kind, ident)
        if not os.path.exists(p):
            raise NotFound("%s %d does not exist" % (kind, ident))
        with open(p) as f:
            text = f.read()
        self.loads += 1
        return json.loads(text)

    def delete(self, kind, ident):
        p = self.path(kind, ident)
        if not os.path.exists(p):
            raise NotFound("%s %d does not exist" % (kind, ident))
        os.remove(p)

    def all(self, kind):
        names = sorted([n for n in os.listdir(self.folder) if n.startswith(kind + "_") and n.endswith(".json")])
        out = []
        for n in names:
            stem = os.path.splitext(n)[0]
            out.append(self.load(kind, int(stem.split("_")[1])))
        return out


class LRU:
    def __init__(self, capacity):
        self.capacity = capacity
        self.items = {}
        self.hits = 0
        self.misses = 0

    def get(self, key):
        if key in self.items:
            value = self.items.pop(key)
            self.items[key] = value
            self.hits += 1
            return value
        self.misses += 1
        return None

    def put(self, key, value):
        if key in self.items:
            self.items.pop(key)
        elif len(self.items) >= self.capacity:
            oldest = next(iter(self.items))
            self.items.pop(oldest)
        self.items[key] = value

    def drop(self, key):
        if key in self.items:
            self.items.pop(key)


# ---------------------------------------------------------------- the application

app = App("shop")
store = Store(DATA_DIR)
cache = LRU(3)
sessions = {}
rate = {}
LOG_PATH = os.path.join(DATA_DIR, "access.log")
clock = [1000]
USERS = {"ana": "segredo", "rui": "1234"}


def log(line):
    with open(LOG_PATH, "a") as f:
        f.write("%d %s\n" % (clock[0], line))


def mw_clock(req, nxt):
    clock[0] += 7
    return nxt()


def mw_log(req, nxt):
    try:
        result = nxt()
    except HttpError as e:
        log("%s %s -> %d" % (req.method, req.path, e.status))
        raise
    status = result.status if isinstance(result, Response) else 200
    log("%s %s -> %d" % (req.method, req.path, status))
    return result


def mw_rate(req, nxt):
    who = req.header("X-Client", "anon")
    window = clock[0] // 100
    key = who + "@" + str(window)
    rate[key] = rate.get(key, 0) + 1
    if rate[key] > 5 and who != "admin":
        raise TooMany("%s made %d requests in window %d" % (who, rate[key], window))
    return nxt()


def mw_session(req, nxt):
    sid = req.cookies.get("sid")
    if sid is not None and sid in sessions:
        req.session = sessions[sid]
        req.user = req.session["user"]
    auth = req.header("Authorization")
    if auth is not None:
        if not auth.startswith("Basic "):
            raise Unauthorized("only Basic auth")
        try:
            pair = b64decode(auth[6:])
        except ValueError as e:
            raise BadRequest(str(e))
        if ":" not in pair:
            raise BadRequest("auth without ':'")
        name, password = pair.split(":", 1)
        if USERS.get(name) != password:
            raise Unauthorized("wrong password for " + name)
        req.user = name
    result = nxt()
    return result


app.use(mw_clock)
app.use(mw_log)
app.use(mw_rate)
app.use(mw_session)


def need_user(req):
    if req.user is None:
        raise Unauthorized("log in first")


@app.route("GET", "/")
def index(req):
    return "welcome to " + app.name


@app.route("POST", "/login")
def login(req):
    data = req.json()
    name = data.get("name", "")
    if USERS.get(name) != data.get("password"):
        raise Unauthorized("bad login for %r" % name)
    sid = "%08x" % fnv1a(name + str(clock[0]))
    sessions[sid] = {"user": name, "cart": [], "since": clock[0]}
    resp = Response(200, json.dumps({"ok": True, "user": name}), "application/json")
    resp.headers["Set-Cookie"] = "sid=" + sid
    return resp


@app.route("POST", "/products")
def create_product(req):
    need_user(req)
    data = req.json()
    for field in ["name", "price"]:
        if field not in data:
            raise BadRequest("missing " + field)
    if not isinstance(data["price"], int) or data["price"] < 0:
        raise BadRequest("price must be cents >= 0")
    product = store.save("product", {"id": None, "name": data["name"], "price": data["price"],
                                     "tags": sorted(set(data.get("tags", []))), "owner": req.user})
    resp = Response(201, json.dumps(product), "application/json")
    resp.headers["Location"] = "/products/%d" % product["id"]
    return resp


@app.route("GET", "/products/<int:pid>")
def get_product(req):
    pid = req.params["pid"]
    hit = cache.get(pid)
    if hit is not None:
        return hit
    product = store.load("product", pid)
    cache.put(pid, product)
    return product


@app.route("DELETE", "/products/<int:pid>")
def delete_product(req):
    need_user(req)
    pid = req.params["pid"]
    product = store.load("product", pid)
    if product["owner"] != req.user:
        raise Unauthorized("%s does not own product %d" % (req.user, pid))
    store.delete("product", pid)
    cache.drop(pid)
    return Response(204, "")


@app.route("GET", "/products")
def list_products(req):
    items = store.all("product")
    tag = req.arg("tag")
    if tag != "":
        items = [p for p in items if tag in p["tags"]]
    order = req.arg("sort", "id")
    if order == "price":
        items.sort(key=lambda p: (p["price"], p["name"]))
    elif order == "-price":
        items.sort(key=lambda p: (-p["price"], p["name"]))
    elif order == "name":
        items.sort(key=lambda p: p["name"].lower())
    limit = int(req.arg("limit", "100"))
    return {"count": len(items), "items": [[p["id"], p["name"], p["price"]] for p in items[:limit]]}


PAGE = """<h1>{{ title|upper }}</h1>
{% if user %}<p>hello {{ user }}</p>{% else %}<p>guest</p>{% endif %}
<ul>{% for p in products %}
  <li class="{% if loop.first %}first{% else %}item{% endif %}">{{ loop.index }}. {{ p.name|truncate:12 }} {{ p.price|money }}{% if p.tags.length > 1 %} [{{ p.tags|join:', ' }}]{% endif %}</li>{% else %}
  <li>nothing</li>{% endfor %}
</ul>
<p>{{ note|default:'no note' }} {{ raw|safe }} {{ raw }}</p>"""


@app.route("GET", "/page/<slug:name>")
def page(req):
    products = store.all("product")
    if req.params["name"] == "cheap":
        products = [p for p in products if p["price"] < 1000]
    elif req.params["name"] != "all":
        raise NotFound("no page " + req.params["name"])
    ctx = {"title": "shop " + req.params["name"], "user": req.user, "products": products,
           "note": req.arg("note"), "raw": "<b>bold & 'x'</b>"}
    return Response(200, render(PAGE, ctx), "text/html")


@app.route("POST", "/cart/<int:pid>")
def add_to_cart(req):
    if req.session is None:
        raise Unauthorized("cart needs a session")
    product = store.load("product", req.params["pid"])
    qty = int(req.arg("qty", "1"))
    if qty <= 0:
        raise BadRequest("qty must be positive")
    cart = req.session["cart"]
    found = False
    for line in cart:
        if line["id"] == product["id"]:
            line["qty"] += qty
            found = True
            break
    if not found:
        cart.append({"id": product["id"], "name": product["name"], "price": product["price"], "qty": qty})
    total = sum([l["price"] * l["qty"] for l in cart])
    return {"lines": len(cart), "total": total}


@app.route("GET", "/cart")
def show_cart(req):
    if req.session is None:
        raise Unauthorized("cart needs a session")
    cart = req.session["cart"]
    rows = []
    for l in sorted(cart, key=lambda l: l["name"]):
        rows.append("%-12s %3d x %7s = %8s" % (l["name"][:12], l["qty"], apply_filters(l["price"], ["money"]),
                                              apply_filters(l["price"] * l["qty"], ["money"])))
    total = sum([l["price"] * l["qty"] for l in cart])
    discount = total // 10 if total > 5000 else 0
    rows.append("-" * 38)
    rows.append("%-24s %13s" % ("discount", apply_filters(-discount, ["money"])))
    rows.append("%-24s %13s" % ("total", apply_filters(total - discount, ["money"])))
    return "\n".join(rows)


@app.route("GET", "/boom/<kind>")
def boom(req):
    k = req.params["kind"]
    if k == "zero":
        return 1 // 0
    if k == "key":
        return {"a": 1}.pop("b")
    if k == "index":
        return [1, 2][3]
    if k == "type":
        return len(5)
    return "no boom"


@app.route("GET", "/echo")
def echo(req):
    keys = sorted(req.query)
    return {"keys": keys, "values": [req.query[k] for k in keys], "path": req.path,
            "agent": req.header("user-agent", "?"), "quoted": url_quote("a b&c/~")}


# ---------------------------------------------------------------- the traffic

def make(method, target, headers=None, body=""):
    lines = ["%s %s HTTP/1.1" % (method, target)]
    hdrs = {"Host": "shop.test"}
    if headers is not None:
        for k in headers:
            hdrs[k] = headers[k]
    if body != "":
        hdrs["Content-Length"] = str(utf8_len(body))
    for k in hdrs:
        lines.append("%s: %s" % (k, hdrs[k]))
    return "\r\n".join(lines) + "\r\n\r\n" + body


def show(title, raw):
    print("### " + title)
    for line in raw.split("\r\n"):
        print("  " + line)


def cookie_of(raw):
    for line in raw.split("\r\n"):
        if line.startswith("Set-Cookie: "):
            return line[len("Set-Cookie: "):]
    return None


def main():
    basic_ana = "Basic " + b64encode("ana:segredo")
    basic_bad = "Basic " + b64encode("rui:errada")
    print("b64", basic_ana, b64decode(b64encode("x")), b64decode(b64encode("xy")), b64encode(""))
    print("fnv", fnv1a(""), fnv1a("a"), fnv1a("hello world"), "%08x" % fnv1a("zenpy"))
    print("quote", url_quote("a b/c?d=e"), url_unquote("a%20b%2Fc+d%3D%41"), "utf8_len", utf8_len("ok"))

    show("index", app.handle(make("GET", "/", {"X-Client": "t1"})))
    show("login bad", app.handle(make("POST", "/login", {"X-Client": "t1"}, '{"name": "ana", "password": "x"}')))
    r = app.handle(make("POST", "/login", {"X-Client": "t1"}, '{"name": "ana", "password": "segredo"}'))
    show("login ok", r)
    cookie = cookie_of(r)
    sess = {"X-Client": "t2", "Cookie": "theme=dark; " + cookie}

    products = [["Lanterna", 1299, ["luz", "campismo"]], ["Corda 20m", 899, ["campismo"]],
                ["Bussola", 450, ["campismo", "navegacao", "campismo"]], ["Tenda grande para 4", 15900, []],
                ["Cafe", 300, ["comida"]]]
    for p in products:
        body = json.dumps({"name": p[0], "price": p[1], "tags": p[2]})
        r = app.handle(make("POST", "/products", {"X-Client": "admin", "Authorization": basic_ana}, body))
        print("created", r.split("\r\n")[0], [l for l in r.split("\r\n") if l.startswith("Location")])
    show("create without auth", app.handle(make("POST", "/products", {"X-Client": "t3"}, '{"name": "x", "price": 1}')))
    show("create bad price", app.handle(make("POST", "/products", {"X-Client": "admin", "Authorization": basic_ana},
                                             '{"name": "x", "price": -5}')))
    show("create bad json", app.handle(make("POST", "/products", {"X-Client": "admin", "Authorization": basic_ana},
                                            '{"name": ')))
    show("wrong password", app.handle(make("GET", "/", {"X-Client": "t3", "Authorization": basic_bad})))
    show("bad base64", app.handle(make("GET", "/", {"X-Client": "t3", "Authorization": "Basic abc"})))

    for pid in [2, 3, 2, 4, 5, 2, 9]:
        r = app.handle(make("GET", "/products/%d" % pid, {"X-Client": "admin"}))
        print("get", pid, r.split("\r\n")[0], r.split("\r\n\r\n")[1][:60])
    print("cache", cache.hits, cache.misses, list(cache.items.keys()))
    show("list by price", app.handle(make("GET", "/products?sort=price&limit=3", {"X-Client": "admin"})))
    show("list by -price campismo", app.handle(make("GET", "/products?sort=-price&tag=campismo", {"X-Client": "admin"})))
    show("list by name", app.handle(make("GET", "/products?sort=name", {"X-Client": "admin"})))
    show("page all", app.handle(make("GET", "/page/all?note=promo%20%3Cnow%3E", sess)))
    show("page cheap guest", app.handle(make("GET", "/page/cheap", {"X-Client": "t4"})))
    show("page bad slug", app.handle(make("GET", "/page/no_such", {"X-Client": "t4"})))
    show("page missing", app.handle(make("GET", "/page/other", {"X-Client": "t4"})))

    for pid, qty in [[1, 2], [3, 1], [1, 1], [4, 1], [2, 0]]:
        r = app.handle(make("POST", "/cart/%d?qty=%d" % (pid, qty), sess))
        print("cart", pid, qty, r.split("\r\n")[0], r.split("\r\n\r\n")[1])
    show("cart", app.handle(make("GET", "/cart", sess)))
    show("cart no session", app.handle(make("GET", "/cart", {"X-Client": "t5"})))

    show("delete as rui", app.handle(make("DELETE", "/products/3", {"X-Client": "t6",
                                                                    "Authorization": "Basic " + b64encode("rui:1234")})))
    show("delete as ana", app.handle(make("DELETE", "/products/3", {"X-Client": "t6", "Authorization": basic_ana})))
    show("get deleted", app.handle(make("GET", "/products/3", {"X-Client": "t6"})))
    show("method not allowed", app.handle(make("PUT", "/products/2", {"X-Client": "t6"})))
    show("no route", app.handle(make("GET", "/nothing/here", {"X-Client": "t6"})))
    for kind in ["zero", "key", "index", "type", "none"]:
        r = app.handle(make("GET", "/boom/" + kind, {"X-Client": "admin"}))
        print("boom", kind, r.split("\r\n")[0], r.split("\r\n\r\n")[1])
    show("echo", app.handle(make("GET", "/echo?b=2&a=1&a=%41%42&empty=&flag&sp=a+b", {"X-Client": "t7",
                                                                                     "User-Agent": "probe/1.0"})))
    show("bad request line", app.handle("GET /\r\nHost: x\r\n\r\n"))
    show("bad header", app.handle("GET / HTTP/1.1\r\nnocolon\r\n\r\n"))
    show("bad version", app.handle("GET / HTTP/2.0\r\n\r\n"))
    show("length mismatch", app.handle("POST /login HTTP/1.1\r\nContent-Length: 99\r\n\r\n{}"))
    show("bad length", app.handle("POST /login HTTP/1.1\r\nContent-Length: abc\r\n\r\n{}"))
    for i in range(8):
        r = app.handle(make("GET", "/", {"X-Client": "flood"}))
        print("flood", i, r.split("\r\n")[0])

    print("stats", sorted(app.stats.items()))
    print("store", store.saves, store.loads, store.next_id)
    with open(LOG_PATH) as f:
        log_lines = f.read().splitlines()
    print("log lines", len(log_lines))
    for line in log_lines[:5] + log_lines[-3:]:
        print("  " + line)
    statuses = {}
    for line in log_lines:
        code = line.split(" -> ")[1]
        statuses[code] = statuses.get(code, 0) + 1
    print("log statuses", sorted(statuses.items()))
    print("templates cached", len(TEMPLATE_CACHE))
    try:
        render("{% for x in xs %}{{ x }}", {"xs": [1]})
    except TemplateError as e:
        print("template error:", e)
    try:
        render("{{ x|nope }}", {"x": 1})
    except TemplateError as e:
        print("template error:", e)
    try:
        render("{{ x ", {})
    except TemplateError as e:
        print("template error:", e)

    left = sorted(os.listdir(DATA_DIR))
    print("files", left)
    for name in left:
        os.remove(os.path.join(DATA_DIR, name))
    print("cleaned", os.listdir(DATA_DIR))  # zen has no os.rmdir: the empty folder stays


main()
