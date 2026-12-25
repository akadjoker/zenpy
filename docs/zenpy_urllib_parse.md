# Zen `urllib.parse` Library Reference

Written in zen (`libzen/stdlib/urllib.parse.py`), with the names and results of Python 3.12. `urllib` has only `parse`:
to fetch an address, use [`http`](zenpy_http.md).

```python
from urllib.parse import urlparse, urljoin, urlencode, parse_qs, quote

u = urlparse("http://user@host:8080/a/b?x=1&x=2#top")
u.hostname, u.port, u.path                 # ('host', 8080, '/a/b')
parse_qs(u.query)                          # {'x': ['1', '2']}
urljoin("http://h/a/b", "../c")            # 'http://h/c'
"?" + urlencode({"q": "a b", "n": 3})      # '?q=a+b&n=3'
quote("a b/ç")                             # 'a%20b/%C3%A7'
```

| Function | |
|----------|---|
| `urlsplit`, `urlparse` | the parts, with `username`, `password`, `hostname`, `port` and `geturl()` |
| `urlunsplit`, `urlunparse`, `urljoin`, `urldefrag` | |
| `quote`, `quote_plus`, `unquote`, `unquote_plus`, `quote_from_bytes`, `unquote_to_bytes` | bytes are `str` |
| `urlencode`, `parse_qs`, `parse_qsl` | |

Differences: `encoding` of `quote` and `urlencode` is not read (text is UTF-8); an address between `[` and `]` is checked
only for its characters; a host whose characters change under Unicode normalization is not refused.
