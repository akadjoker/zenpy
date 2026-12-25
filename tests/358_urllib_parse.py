# urllib.parse against CPython. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import urllib.parse
import urllib.parse as up
from urllib import parse
from urllib.parse import (parse_qs, parse_qsl, quote, quote_plus, unquote, unquote_plus, urldefrag, urlencode, urljoin,
                          urlparse, urlsplit)


def t(f, *a, **k):
    try: r = f(*a, **k)
    except Exception as e: r = type(e).__name__ + ": " + str(e)
    if hasattr(r, "netloc"):
        try: port = r.port
        except ValueError as e: port = str(e)
        out(f.__name__, a, r, r.username, r.password, r.hostname, port, r.geturl())
    else: out(f.__name__, a, r)
urls = ["", "http://a/b/c/d;p?q", "HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f", "//h", "a:b", "http://[::1]:80/", "http://[1.2.3.4]/",
        "http://[v1.x]/", "http://h:99999/", "http://h:ab/", "http://h:/", "mailto:me@x.y", "g;x=1/../y", "../../g", "./g/.", "#s",
        "?y", "http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z", "file:///tmp/a b", "x/%zz%4", "1a://b", " http://h/ ", "http://]a[", "a\nb"]
for u in urls:
    t(urlsplit, u)
    t(urlparse, u)
    t(urlsplit, u, "ftp", False)
    t(urldefrag, u)
    for f in (quote, quote_plus, unquote, unquote_plus, parse_qsl):
        t(f, u)
    t(parse_qs, u, True)
    t(parse_qsl, u, False, True)
    for base in ("http://a/b/c/d;p?q", "a/b", "http://h", "mailto:x"):
        t(urljoin, base, u)
t(urlencode, {"a": 1, "b c": "d&é", "l": [1, 2]})
t(urlencode, {"a": [1, "x y"], "s": "ab", "n": 3, "e": []}, True)
t(urlencode, [("a", 1), ("a", 2)])
t(urlencode, "ab")
t(urlencode, {"p": "a/b c"}, safe="/", quote_via=quote)
t(parse_qs, "a=1;b=2&c=3", separator=";")
t(parse_qsl, "a=1&b=2", max_num_fields=1)
out(urlsplit("http://a/b")._replace(scheme="https", path="/z").geturl(), up.quote("x y"), parse.quote("x/y", safe=""))
out(urllib.parse.quote("a b/ç"), urllib.parse.urlparse("http://h:8/p").port)

EXPECTED = r"""
urlsplit ('',) SplitResult(scheme='', netloc='', path='', query='', fragment='') None None None None 
urlparse ('',) ParseResult(scheme='', netloc='', path='', params='', query='', fragment='') None None None None 
urlsplit ('', 'ftp', False) SplitResult(scheme='ftp', netloc='', path='', query='', fragment='') None None None None ftp://
urldefrag ('',) DefragResult(url='', fragment='')
quote ('',) 
quote_plus ('',) 
unquote ('',) 
unquote_plus ('',) 
parse_qsl ('',) []
parse_qs ('', True) {}
parse_qsl ('', False, True) []
urljoin ('http://a/b/c/d;p?q', '') http://a/b/c/d;p?q
urljoin ('a/b', '') a/b
urljoin ('http://h', '') http://h
urljoin ('mailto:x', '') mailto:x
urlsplit ('http://a/b/c/d;p?q',) SplitResult(scheme='http', netloc='a', path='/b/c/d;p', query='q', fragment='') None None a None http://a/b/c/d;p?q
urlparse ('http://a/b/c/d;p?q',) ParseResult(scheme='http', netloc='a', path='/b/c/d', params='p', query='q', fragment='') None None a None http://a/b/c/d;p?q
urlsplit ('http://a/b/c/d;p?q', 'ftp', False) SplitResult(scheme='http', netloc='a', path='/b/c/d;p', query='q', fragment='') None None a None http://a/b/c/d;p?q
urldefrag ('http://a/b/c/d;p?q',) DefragResult(url='http://a/b/c/d;p?q', fragment='')
quote ('http://a/b/c/d;p?q',) http%3A//a/b/c/d%3Bp%3Fq
quote_plus ('http://a/b/c/d;p?q',) http%3A%2F%2Fa%2Fb%2Fc%2Fd%3Bp%3Fq
unquote ('http://a/b/c/d;p?q',) http://a/b/c/d;p?q
unquote_plus ('http://a/b/c/d;p?q',) http://a/b/c/d;p?q
parse_qsl ('http://a/b/c/d;p?q',) []
parse_qs ('http://a/b/c/d;p?q', True) {'http://a/b/c/d;p?q': ['']}
parse_qsl ('http://a/b/c/d;p?q', False, True) ValueError: bad query field: 'http://a/b/c/d;p?q'
urljoin ('http://a/b/c/d;p?q', 'http://a/b/c/d;p?q') http://a/b/c/d;p?q
urljoin ('a/b', 'http://a/b/c/d;p?q') http://a/b/c/d;p?q
urljoin ('http://h', 'http://a/b/c/d;p?q') http://a/b/c/d;p?q
urljoin ('mailto:x', 'http://a/b/c/d;p?q') http://a/b/c/d;p?q
urlsplit ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f',) SplitResult(scheme='http', netloc='User:Pw@Host.Com:8080', path='/p;x/y;z', query='q=1', fragment='f') User Pw host.com 8080 http://User:Pw@Host.Com:8080/p;x/y;z?q=1#f
urlparse ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f',) ParseResult(scheme='http', netloc='User:Pw@Host.Com:8080', path='/p;x/y', params='z', query='q=1', fragment='f') User Pw host.com 8080 http://User:Pw@Host.Com:8080/p;x/y;z?q=1#f
urlsplit ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f', 'ftp', False) SplitResult(scheme='http', netloc='User:Pw@Host.Com:8080', path='/p;x/y;z', query='q=1#f', fragment='') User Pw host.com 8080 http://User:Pw@Host.Com:8080/p;x/y;z?q=1#f
urldefrag ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f',) DefragResult(url='http://User:Pw@Host.Com:8080/p;x/y;z?q=1', fragment='f')
quote ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f',) HTTP%3A//User%3APw%40Host.Com%3A8080/p%3Bx/y%3Bz%3Fq%3D1%23f
quote_plus ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f',) HTTP%3A%2F%2FUser%3APw%40Host.Com%3A8080%2Fp%3Bx%2Fy%3Bz%3Fq%3D1%23f
unquote ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f',) HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f
unquote_plus ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f',) HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f
parse_qsl ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f',) [('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q', '1#f')]
parse_qs ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f', True) {'HTTP://User:Pw@Host.Com:8080/p;x/y;z?q': ['1#f']}
parse_qsl ('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f', False, True) [('HTTP://User:Pw@Host.Com:8080/p;x/y;z?q', '1#f')]
urljoin ('http://a/b/c/d;p?q', 'HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f') http://User:Pw@Host.Com:8080/p;x/y;z?q=1#f
urljoin ('a/b', 'HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f') HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f
urljoin ('http://h', 'HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f') http://User:Pw@Host.Com:8080/p;x/y;z?q=1#f
urljoin ('mailto:x', 'HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f') HTTP://User:Pw@Host.Com:8080/p;x/y;z?q=1#f
urlsplit ('//h',) SplitResult(scheme='', netloc='h', path='', query='', fragment='') None None h None //h
urlparse ('//h',) ParseResult(scheme='', netloc='h', path='', params='', query='', fragment='') None None h None //h
urlsplit ('//h', 'ftp', False) SplitResult(scheme='ftp', netloc='h', path='', query='', fragment='') None None h None ftp://h
urldefrag ('//h',) DefragResult(url='//h', fragment='')
quote ('//h',) //h
quote_plus ('//h',) %2F%2Fh
unquote ('//h',) //h
unquote_plus ('//h',) //h
parse_qsl ('//h',) []
parse_qs ('//h', True) {'//h': ['']}
parse_qsl ('//h', False, True) ValueError: bad query field: '//h'
urljoin ('http://a/b/c/d;p?q', '//h') http://h
urljoin ('a/b', '//h') //h
urljoin ('http://h', '//h') http://h
urljoin ('mailto:x', '//h') //h
urlsplit ('a:b',) SplitResult(scheme='a', netloc='', path='b', query='', fragment='') None None None None a:b
urlparse ('a:b',) ParseResult(scheme='a', netloc='', path='b', params='', query='', fragment='') None None None None a:b
urlsplit ('a:b', 'ftp', False) SplitResult(scheme='a', netloc='', path='b', query='', fragment='') None None None None a:b
urldefrag ('a:b',) DefragResult(url='a:b', fragment='')
quote ('a:b',) a%3Ab
quote_plus ('a:b',) a%3Ab
unquote ('a:b',) a:b
unquote_plus ('a:b',) a:b
parse_qsl ('a:b',) []
parse_qs ('a:b', True) {'a:b': ['']}
parse_qsl ('a:b', False, True) ValueError: bad query field: 'a:b'
urljoin ('http://a/b/c/d;p?q', 'a:b') a:b
urljoin ('a/b', 'a:b') a:b
urljoin ('http://h', 'a:b') a:b
urljoin ('mailto:x', 'a:b') a:b
urlsplit ('http://[::1]:80/',) SplitResult(scheme='http', netloc='[::1]:80', path='/', query='', fragment='') None None ::1 80 http://[::1]:80/
urlparse ('http://[::1]:80/',) ParseResult(scheme='http', netloc='[::1]:80', path='/', params='', query='', fragment='') None None ::1 80 http://[::1]:80/
urlsplit ('http://[::1]:80/', 'ftp', False) SplitResult(scheme='http', netloc='[::1]:80', path='/', query='', fragment='') None None ::1 80 http://[::1]:80/
urldefrag ('http://[::1]:80/',) DefragResult(url='http://[::1]:80/', fragment='')
quote ('http://[::1]:80/',) http%3A//%5B%3A%3A1%5D%3A80/
quote_plus ('http://[::1]:80/',) http%3A%2F%2F%5B%3A%3A1%5D%3A80%2F
unquote ('http://[::1]:80/',) http://[::1]:80/
unquote_plus ('http://[::1]:80/',) http://[::1]:80/
parse_qsl ('http://[::1]:80/',) []
parse_qs ('http://[::1]:80/', True) {'http://[::1]:80/': ['']}
parse_qsl ('http://[::1]:80/', False, True) ValueError: bad query field: 'http://[::1]:80/'
urljoin ('http://a/b/c/d;p?q', 'http://[::1]:80/') http://[::1]:80/
urljoin ('a/b', 'http://[::1]:80/') http://[::1]:80/
urljoin ('http://h', 'http://[::1]:80/') http://[::1]:80/
urljoin ('mailto:x', 'http://[::1]:80/') http://[::1]:80/
urlsplit ('http://[1.2.3.4]/',) ValueError: An IPv4 address cannot be in brackets
urlparse ('http://[1.2.3.4]/',) ValueError: An IPv4 address cannot be in brackets
urlsplit ('http://[1.2.3.4]/', 'ftp', False) ValueError: An IPv4 address cannot be in brackets
urldefrag ('http://[1.2.3.4]/',) DefragResult(url='http://[1.2.3.4]/', fragment='')
quote ('http://[1.2.3.4]/',) http%3A//%5B1.2.3.4%5D/
quote_plus ('http://[1.2.3.4]/',) http%3A%2F%2F%5B1.2.3.4%5D%2F
unquote ('http://[1.2.3.4]/',) http://[1.2.3.4]/
unquote_plus ('http://[1.2.3.4]/',) http://[1.2.3.4]/
parse_qsl ('http://[1.2.3.4]/',) []
parse_qs ('http://[1.2.3.4]/', True) {'http://[1.2.3.4]/': ['']}
parse_qsl ('http://[1.2.3.4]/', False, True) ValueError: bad query field: 'http://[1.2.3.4]/'
urljoin ('http://a/b/c/d;p?q', 'http://[1.2.3.4]/') ValueError: An IPv4 address cannot be in brackets
urljoin ('a/b', 'http://[1.2.3.4]/') ValueError: An IPv4 address cannot be in brackets
urljoin ('http://h', 'http://[1.2.3.4]/') ValueError: An IPv4 address cannot be in brackets
urljoin ('mailto:x', 'http://[1.2.3.4]/') ValueError: An IPv4 address cannot be in brackets
urlsplit ('http://[v1.x]/',) SplitResult(scheme='http', netloc='[v1.x]', path='/', query='', fragment='') None None v1.x None http://[v1.x]/
urlparse ('http://[v1.x]/',) ParseResult(scheme='http', netloc='[v1.x]', path='/', params='', query='', fragment='') None None v1.x None http://[v1.x]/
urlsplit ('http://[v1.x]/', 'ftp', False) SplitResult(scheme='http', netloc='[v1.x]', path='/', query='', fragment='') None None v1.x None http://[v1.x]/
urldefrag ('http://[v1.x]/',) DefragResult(url='http://[v1.x]/', fragment='')
quote ('http://[v1.x]/',) http%3A//%5Bv1.x%5D/
quote_plus ('http://[v1.x]/',) http%3A%2F%2F%5Bv1.x%5D%2F
unquote ('http://[v1.x]/',) http://[v1.x]/
unquote_plus ('http://[v1.x]/',) http://[v1.x]/
parse_qsl ('http://[v1.x]/',) []
parse_qs ('http://[v1.x]/', True) {'http://[v1.x]/': ['']}
parse_qsl ('http://[v1.x]/', False, True) ValueError: bad query field: 'http://[v1.x]/'
urljoin ('http://a/b/c/d;p?q', 'http://[v1.x]/') http://[v1.x]/
urljoin ('a/b', 'http://[v1.x]/') http://[v1.x]/
urljoin ('http://h', 'http://[v1.x]/') http://[v1.x]/
urljoin ('mailto:x', 'http://[v1.x]/') http://[v1.x]/
urlsplit ('http://h:99999/',) SplitResult(scheme='http', netloc='h:99999', path='/', query='', fragment='') None None h Port out of range 0-65535 http://h:99999/
urlparse ('http://h:99999/',) ParseResult(scheme='http', netloc='h:99999', path='/', params='', query='', fragment='') None None h Port out of range 0-65535 http://h:99999/
urlsplit ('http://h:99999/', 'ftp', False) SplitResult(scheme='http', netloc='h:99999', path='/', query='', fragment='') None None h Port out of range 0-65535 http://h:99999/
urldefrag ('http://h:99999/',) DefragResult(url='http://h:99999/', fragment='')
quote ('http://h:99999/',) http%3A//h%3A99999/
quote_plus ('http://h:99999/',) http%3A%2F%2Fh%3A99999%2F
unquote ('http://h:99999/',) http://h:99999/
unquote_plus ('http://h:99999/',) http://h:99999/
parse_qsl ('http://h:99999/',) []
parse_qs ('http://h:99999/', True) {'http://h:99999/': ['']}
parse_qsl ('http://h:99999/', False, True) ValueError: bad query field: 'http://h:99999/'
urljoin ('http://a/b/c/d;p?q', 'http://h:99999/') http://h:99999/
urljoin ('a/b', 'http://h:99999/') http://h:99999/
urljoin ('http://h', 'http://h:99999/') http://h:99999/
urljoin ('mailto:x', 'http://h:99999/') http://h:99999/
urlsplit ('http://h:ab/',) SplitResult(scheme='http', netloc='h:ab', path='/', query='', fragment='') None None h Port could not be cast to integer value as 'ab' http://h:ab/
urlparse ('http://h:ab/',) ParseResult(scheme='http', netloc='h:ab', path='/', params='', query='', fragment='') None None h Port could not be cast to integer value as 'ab' http://h:ab/
urlsplit ('http://h:ab/', 'ftp', False) SplitResult(scheme='http', netloc='h:ab', path='/', query='', fragment='') None None h Port could not be cast to integer value as 'ab' http://h:ab/
urldefrag ('http://h:ab/',) DefragResult(url='http://h:ab/', fragment='')
quote ('http://h:ab/',) http%3A//h%3Aab/
quote_plus ('http://h:ab/',) http%3A%2F%2Fh%3Aab%2F
unquote ('http://h:ab/',) http://h:ab/
unquote_plus ('http://h:ab/',) http://h:ab/
parse_qsl ('http://h:ab/',) []
parse_qs ('http://h:ab/', True) {'http://h:ab/': ['']}
parse_qsl ('http://h:ab/', False, True) ValueError: bad query field: 'http://h:ab/'
urljoin ('http://a/b/c/d;p?q', 'http://h:ab/') http://h:ab/
urljoin ('a/b', 'http://h:ab/') http://h:ab/
urljoin ('http://h', 'http://h:ab/') http://h:ab/
urljoin ('mailto:x', 'http://h:ab/') http://h:ab/
urlsplit ('http://h:/',) SplitResult(scheme='http', netloc='h:', path='/', query='', fragment='') None None h None http://h:/
urlparse ('http://h:/',) ParseResult(scheme='http', netloc='h:', path='/', params='', query='', fragment='') None None h None http://h:/
urlsplit ('http://h:/', 'ftp', False) SplitResult(scheme='http', netloc='h:', path='/', query='', fragment='') None None h None http://h:/
urldefrag ('http://h:/',) DefragResult(url='http://h:/', fragment='')
quote ('http://h:/',) http%3A//h%3A/
quote_plus ('http://h:/',) http%3A%2F%2Fh%3A%2F
unquote ('http://h:/',) http://h:/
unquote_plus ('http://h:/',) http://h:/
parse_qsl ('http://h:/',) []
parse_qs ('http://h:/', True) {'http://h:/': ['']}
parse_qsl ('http://h:/', False, True) ValueError: bad query field: 'http://h:/'
urljoin ('http://a/b/c/d;p?q', 'http://h:/') http://h:/
urljoin ('a/b', 'http://h:/') http://h:/
urljoin ('http://h', 'http://h:/') http://h:/
urljoin ('mailto:x', 'http://h:/') http://h:/
urlsplit ('mailto:me@x.y',) SplitResult(scheme='mailto', netloc='', path='me@x.y', query='', fragment='') None None None None mailto:me@x.y
urlparse ('mailto:me@x.y',) ParseResult(scheme='mailto', netloc='', path='me@x.y', params='', query='', fragment='') None None None None mailto:me@x.y
urlsplit ('mailto:me@x.y', 'ftp', False) SplitResult(scheme='mailto', netloc='', path='me@x.y', query='', fragment='') None None None None mailto:me@x.y
urldefrag ('mailto:me@x.y',) DefragResult(url='mailto:me@x.y', fragment='')
quote ('mailto:me@x.y',) mailto%3Ame%40x.y
quote_plus ('mailto:me@x.y',) mailto%3Ame%40x.y
unquote ('mailto:me@x.y',) mailto:me@x.y
unquote_plus ('mailto:me@x.y',) mailto:me@x.y
parse_qsl ('mailto:me@x.y',) []
parse_qs ('mailto:me@x.y', True) {'mailto:me@x.y': ['']}
parse_qsl ('mailto:me@x.y', False, True) ValueError: bad query field: 'mailto:me@x.y'
urljoin ('http://a/b/c/d;p?q', 'mailto:me@x.y') mailto:me@x.y
urljoin ('a/b', 'mailto:me@x.y') mailto:me@x.y
urljoin ('http://h', 'mailto:me@x.y') mailto:me@x.y
urljoin ('mailto:x', 'mailto:me@x.y') mailto:me@x.y
urlsplit ('g;x=1/../y',) SplitResult(scheme='', netloc='', path='g;x=1/../y', query='', fragment='') None None None None g;x=1/../y
urlparse ('g;x=1/../y',) ParseResult(scheme='', netloc='', path='g;x=1/../y', params='', query='', fragment='') None None None None g;x=1/../y
urlsplit ('g;x=1/../y', 'ftp', False) SplitResult(scheme='ftp', netloc='', path='g;x=1/../y', query='', fragment='') None None None None ftp:///g;x=1/../y
urldefrag ('g;x=1/../y',) DefragResult(url='g;x=1/../y', fragment='')
quote ('g;x=1/../y',) g%3Bx%3D1/../y
quote_plus ('g;x=1/../y',) g%3Bx%3D1%2F..%2Fy
unquote ('g;x=1/../y',) g;x=1/../y
unquote_plus ('g;x=1/../y',) g;x=1/../y
parse_qsl ('g;x=1/../y',) [('g;x', '1/../y')]
parse_qs ('g;x=1/../y', True) {'g;x': ['1/../y']}
parse_qsl ('g;x=1/../y', False, True) [('g;x', '1/../y')]
urljoin ('http://a/b/c/d;p?q', 'g;x=1/../y') http://a/b/c/y
urljoin ('a/b', 'g;x=1/../y') a/y
urljoin ('http://h', 'g;x=1/../y') http://h/y
urljoin ('mailto:x', 'g;x=1/../y') g;x=1/../y
urlsplit ('../../g',) SplitResult(scheme='', netloc='', path='../../g', query='', fragment='') None None None None ../../g
urlparse ('../../g',) ParseResult(scheme='', netloc='', path='../../g', params='', query='', fragment='') None None None None ../../g
urlsplit ('../../g', 'ftp', False) SplitResult(scheme='ftp', netloc='', path='../../g', query='', fragment='') None None None None ftp:///../../g
urldefrag ('../../g',) DefragResult(url='../../g', fragment='')
quote ('../../g',) ../../g
quote_plus ('../../g',) ..%2F..%2Fg
unquote ('../../g',) ../../g
unquote_plus ('../../g',) ../../g
parse_qsl ('../../g',) []
parse_qs ('../../g', True) {'../../g': ['']}
parse_qsl ('../../g', False, True) ValueError: bad query field: '../../g'
urljoin ('http://a/b/c/d;p?q', '../../g') http://a/g
urljoin ('a/b', '../../g') g
urljoin ('http://h', '../../g') http://h/g
urljoin ('mailto:x', '../../g') ../../g
urlsplit ('./g/.',) SplitResult(scheme='', netloc='', path='./g/.', query='', fragment='') None None None None ./g/.
urlparse ('./g/.',) ParseResult(scheme='', netloc='', path='./g/.', params='', query='', fragment='') None None None None ./g/.
urlsplit ('./g/.', 'ftp', False) SplitResult(scheme='ftp', netloc='', path='./g/.', query='', fragment='') None None None None ftp:///./g/.
urldefrag ('./g/.',) DefragResult(url='./g/.', fragment='')
quote ('./g/.',) ./g/.
quote_plus ('./g/.',) .%2Fg%2F.
unquote ('./g/.',) ./g/.
unquote_plus ('./g/.',) ./g/.
parse_qsl ('./g/.',) []
parse_qs ('./g/.', True) {'./g/.': ['']}
parse_qsl ('./g/.', False, True) ValueError: bad query field: './g/.'
urljoin ('http://a/b/c/d;p?q', './g/.') http://a/b/c/g/
urljoin ('a/b', './g/.') a/g/
urljoin ('http://h', './g/.') http://h/g/
urljoin ('mailto:x', './g/.') ./g/.
urlsplit ('#s',) SplitResult(scheme='', netloc='', path='', query='', fragment='s') None None None None #s
urlparse ('#s',) ParseResult(scheme='', netloc='', path='', params='', query='', fragment='s') None None None None #s
urlsplit ('#s', 'ftp', False) SplitResult(scheme='ftp', netloc='', path='#s', query='', fragment='') None None None None ftp:///#s
urldefrag ('#s',) DefragResult(url='', fragment='s')
quote ('#s',) %23s
quote_plus ('#s',) %23s
unquote ('#s',) #s
unquote_plus ('#s',) #s
parse_qsl ('#s',) []
parse_qs ('#s', True) {'#s': ['']}
parse_qsl ('#s', False, True) ValueError: bad query field: '#s'
urljoin ('http://a/b/c/d;p?q', '#s') http://a/b/c/d;p?q#s
urljoin ('a/b', '#s') a/b#s
urljoin ('http://h', '#s') http://h#s
urljoin ('mailto:x', '#s') #s
urlsplit ('?y',) SplitResult(scheme='', netloc='', path='', query='y', fragment='') None None None None ?y
urlparse ('?y',) ParseResult(scheme='', netloc='', path='', params='', query='y', fragment='') None None None None ?y
urlsplit ('?y', 'ftp', False) SplitResult(scheme='ftp', netloc='', path='', query='y', fragment='') None None None None ftp://?y
urldefrag ('?y',) DefragResult(url='?y', fragment='')
quote ('?y',) %3Fy
quote_plus ('?y',) %3Fy
unquote ('?y',) ?y
unquote_plus ('?y',) ?y
parse_qsl ('?y',) []
parse_qs ('?y', True) {'?y': ['']}
parse_qsl ('?y', False, True) ValueError: bad query field: '?y'
urljoin ('http://a/b/c/d;p?q', '?y') http://a/b/c/d;p?y
urljoin ('a/b', '?y') a/b?y
urljoin ('http://h', '?y') http://h?y
urljoin ('mailto:x', '?y') ?y
urlsplit ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z',) SplitResult(scheme='http', netloc='h', path='/p%20q', query='a=1&b=%C3%A9+x&c=&d', fragment='z') None None h None http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z
urlparse ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z',) ParseResult(scheme='http', netloc='h', path='/p%20q', params='', query='a=1&b=%C3%A9+x&c=&d', fragment='z') None None h None http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z
urlsplit ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z', 'ftp', False) SplitResult(scheme='http', netloc='h', path='/p%20q', query='a=1&b=%C3%A9+x&c=&d#z', fragment='') None None h None http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z
urldefrag ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z',) DefragResult(url='http://h/p%20q?a=1&b=%C3%A9+x&c=&d', fragment='z')
quote ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z',) http%3A//h/p%2520q%3Fa%3D1%26b%3D%25C3%25A9%2Bx%26c%3D%26d%23z
quote_plus ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z',) http%3A%2F%2Fh%2Fp%2520q%3Fa%3D1%26b%3D%25C3%25A9%2Bx%26c%3D%26d%23z
unquote ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z',) http://h/p q?a=1&b=é+x&c=&d#z
unquote_plus ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z',) http://h/p q?a=1&b=é x&c=&d#z
parse_qsl ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z',) [('http://h/p q?a', '1'), ('b', 'é x')]
parse_qs ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z', True) {'http://h/p q?a': ['1'], 'b': ['é x'], 'c': [''], 'd#z': ['']}
parse_qsl ('http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z', False, True) ValueError: bad query field: 'd#z'
urljoin ('http://a/b/c/d;p?q', 'http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z') http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z
urljoin ('a/b', 'http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z') http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z
urljoin ('http://h', 'http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z') http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z
urljoin ('mailto:x', 'http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z') http://h/p%20q?a=1&b=%C3%A9+x&c=&d#z
urlsplit ('file:///tmp/a b',) SplitResult(scheme='file', netloc='', path='/tmp/a b', query='', fragment='') None None None None file:///tmp/a b
urlparse ('file:///tmp/a b',) ParseResult(scheme='file', netloc='', path='/tmp/a b', params='', query='', fragment='') None None None None file:///tmp/a b
urlsplit ('file:///tmp/a b', 'ftp', False) SplitResult(scheme='file', netloc='', path='/tmp/a b', query='', fragment='') None None None None file:///tmp/a b
urldefrag ('file:///tmp/a b',) DefragResult(url='file:///tmp/a b', fragment='')
quote ('file:///tmp/a b',) file%3A///tmp/a%20b
quote_plus ('file:///tmp/a b',) file%3A%2F%2F%2Ftmp%2Fa+b
unquote ('file:///tmp/a b',) file:///tmp/a b
unquote_plus ('file:///tmp/a b',) file:///tmp/a b
parse_qsl ('file:///tmp/a b',) []
parse_qs ('file:///tmp/a b', True) {'file:///tmp/a b': ['']}
parse_qsl ('file:///tmp/a b', False, True) ValueError: bad query field: 'file:///tmp/a b'
urljoin ('http://a/b/c/d;p?q', 'file:///tmp/a b') file:///tmp/a b
urljoin ('a/b', 'file:///tmp/a b') file:///tmp/a b
urljoin ('http://h', 'file:///tmp/a b') file:///tmp/a b
urljoin ('mailto:x', 'file:///tmp/a b') file:///tmp/a b
urlsplit ('x/%zz%4',) SplitResult(scheme='', netloc='', path='x/%zz%4', query='', fragment='') None None None None x/%zz%4
urlparse ('x/%zz%4',) ParseResult(scheme='', netloc='', path='x/%zz%4', params='', query='', fragment='') None None None None x/%zz%4
urlsplit ('x/%zz%4', 'ftp', False) SplitResult(scheme='ftp', netloc='', path='x/%zz%4', query='', fragment='') None None None None ftp:///x/%zz%4
urldefrag ('x/%zz%4',) DefragResult(url='x/%zz%4', fragment='')
quote ('x/%zz%4',) x/%25zz%254
quote_plus ('x/%zz%4',) x%2F%25zz%254
unquote ('x/%zz%4',) x/%zz%4
unquote_plus ('x/%zz%4',) x/%zz%4
parse_qsl ('x/%zz%4',) []
parse_qs ('x/%zz%4', True) {'x/%zz%4': ['']}
parse_qsl ('x/%zz%4', False, True) ValueError: bad query field: 'x/%zz%4'
urljoin ('http://a/b/c/d;p?q', 'x/%zz%4') http://a/b/c/x/%zz%4
urljoin ('a/b', 'x/%zz%4') a/x/%zz%4
urljoin ('http://h', 'x/%zz%4') http://h/x/%zz%4
urljoin ('mailto:x', 'x/%zz%4') x/%zz%4
urlsplit ('1a://b',) SplitResult(scheme='', netloc='', path='1a://b', query='', fragment='') None None None None 1a://b
urlparse ('1a://b',) ParseResult(scheme='', netloc='', path='1a://b', params='', query='', fragment='') None None None None 1a://b
urlsplit ('1a://b', 'ftp', False) SplitResult(scheme='ftp', netloc='', path='1a://b', query='', fragment='') None None None None ftp:///1a://b
urldefrag ('1a://b',) DefragResult(url='1a://b', fragment='')
quote ('1a://b',) 1a%3A//b
quote_plus ('1a://b',) 1a%3A%2F%2Fb
unquote ('1a://b',) 1a://b
unquote_plus ('1a://b',) 1a://b
parse_qsl ('1a://b',) []
parse_qs ('1a://b', True) {'1a://b': ['']}
parse_qsl ('1a://b', False, True) ValueError: bad query field: '1a://b'
urljoin ('http://a/b/c/d;p?q', '1a://b') http://a/b/c/1a:/b
urljoin ('a/b', '1a://b') a/1a:/b
urljoin ('http://h', '1a://b') http://h/1a:/b
urljoin ('mailto:x', '1a://b') 1a://b
urlsplit (' http://h/ ',) SplitResult(scheme='http', netloc='h', path='/ ', query='', fragment='') None None h None http://h/ 
urlparse (' http://h/ ',) ParseResult(scheme='http', netloc='h', path='/ ', params='', query='', fragment='') None None h None http://h/ 
urlsplit (' http://h/ ', 'ftp', False) SplitResult(scheme='http', netloc='h', path='/ ', query='', fragment='') None None h None http://h/ 
urldefrag (' http://h/ ',) DefragResult(url=' http://h/ ', fragment='')
quote (' http://h/ ',) %20http%3A//h/%20
quote_plus (' http://h/ ',) +http%3A%2F%2Fh%2F+
unquote (' http://h/ ',)  http://h/ 
unquote_plus (' http://h/ ',)  http://h/ 
parse_qsl (' http://h/ ',) []
parse_qs (' http://h/ ', True) {' http://h/ ': ['']}
parse_qsl (' http://h/ ', False, True) ValueError: bad query field: ' http://h/ '
urljoin ('http://a/b/c/d;p?q', ' http://h/ ') http://h/ 
urljoin ('a/b', ' http://h/ ')  http://h/ 
urljoin ('http://h', ' http://h/ ') http://h/ 
urljoin ('mailto:x', ' http://h/ ')  http://h/ 
urlsplit ('http://]a[',) ValueError: Invalid IPv6 URL
urlparse ('http://]a[',) ValueError: Invalid IPv6 URL
urlsplit ('http://]a[', 'ftp', False) ValueError: Invalid IPv6 URL
urldefrag ('http://]a[',) DefragResult(url='http://]a[', fragment='')
quote ('http://]a[',) http%3A//%5Da%5B
quote_plus ('http://]a[',) http%3A%2F%2F%5Da%5B
unquote ('http://]a[',) http://]a[
unquote_plus ('http://]a[',) http://]a[
parse_qsl ('http://]a[',) []
parse_qs ('http://]a[', True) {'http://]a[': ['']}
parse_qsl ('http://]a[', False, True) ValueError: bad query field: 'http://]a['
urljoin ('http://a/b/c/d;p?q', 'http://]a[') ValueError: Invalid IPv6 URL
urljoin ('a/b', 'http://]a[') ValueError: Invalid IPv6 URL
urljoin ('http://h', 'http://]a[') ValueError: Invalid IPv6 URL
urljoin ('mailto:x', 'http://]a[') ValueError: Invalid IPv6 URL
urlsplit ('a\nb',) SplitResult(scheme='', netloc='', path='ab', query='', fragment='') None None None None ab
urlparse ('a\nb',) ParseResult(scheme='', netloc='', path='ab', params='', query='', fragment='') None None None None ab
urlsplit ('a\nb', 'ftp', False) SplitResult(scheme='ftp', netloc='', path='ab', query='', fragment='') None None None None ftp:///ab
urldefrag ('a\nb',) DefragResult(url='a\nb', fragment='')
quote ('a\nb',) a%0Ab
quote_plus ('a\nb',) a%0Ab
unquote ('a\nb',) a
b
unquote_plus ('a\nb',) a
b
parse_qsl ('a\nb',) []
parse_qs ('a\nb', True) {'a\nb': ['']}
parse_qsl ('a\nb', False, True) ValueError: bad query field: 'a\nb'
urljoin ('http://a/b/c/d;p?q', 'a\nb') http://a/b/c/ab
urljoin ('a/b', 'a\nb') a/ab
urljoin ('http://h', 'a\nb') http://h/ab
urljoin ('mailto:x', 'a\nb') a
b
urlencode ({'a': 1, 'b c': 'd&é', 'l': [1, 2]},) a=1&b+c=d%26%C3%A9&l=%5B1%2C+2%5D
urlencode ({'a': [1, 'x y'], 's': 'ab', 'n': 3, 'e': []}, True) a=1&a=x+y&s=ab&n=3
urlencode ([('a', 1), ('a', 2)],) a=1&a=2
urlencode ('ab',) TypeError: not a valid non-string sequence or mapping object
urlencode ({'p': 'a/b c'},) p=a/b%20c
parse_qs ('a=1;b=2&c=3',) {'a': ['1'], 'b': ['2&c=3']}
parse_qsl ('a=1&b=2',) ValueError: Max number of fields exceeded
https://a/z x%20y x%2Fy
a%20b/%C3%A7 8
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
