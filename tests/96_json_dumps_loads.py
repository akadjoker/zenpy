# json.loads and json.dumps, with the names and the output Python has. parse/stringify stay as they were.
import json

assert json.loads('{"a": [1, 2.5, null, true]}') == {'a': [1, 2.5, None, True]}
assert json.loads(' [1, 2] ') == [1, 2]
assert json.loads('"x"') == 'x'

# one line: ", " between items and ": " after a key, as Python's dumps
assert json.dumps({'a': 1, 'b': [1, 2]}) == '{"a": 1, "b": [1, 2]}'
assert json.dumps([1, 2.0, 0.1, None, True, "x/y"]) == '[1, 2.0, 0.1, null, true, "x/y"]'
assert json.dumps({}) == '{}' and json.dumps([]) == '[]'
assert json.dumps({'a': [1]}, indent=None) == '{"a": [1]}'

# indent=N: N spaces per level, empty containers stay {} and []
assert json.dumps({'a': 1, 'b': [1, 2], 'c': {}, 'd': []}, indent=2) == \
    '{\n  "a": 1,\n  "b": [\n    1,\n    2\n  ],\n  "c": {},\n  "d": []\n}'
assert json.dumps([1, 2], indent=0) == '[\n1,\n2\n]'
assert json.dumps({'k': 1}, 4) == '{\n    "k": 1\n}'

# a round trip
data = {'name': 'zen', 'list': [1, 2.5, {'x': None}], 'ok': False}
assert json.loads(json.dumps(data)) == data
assert json.loads(json.dumps(data, indent=3)) == data

# errors say what is wrong
def raises(code, *words):
    try:
        eval(code)
    except Exception as e:
        text = str(e)
        for w in words:
            assert w in text, (code, text)
        return
    assert False, code + ' did not raise'

raises("json.loads(1)", "the JSON object must be str")
raises("json.loads('{')", "line 1 column 2 (char 1)")
raises("json.dumps({}, no_such=1)", "no_such")
raises("json.dumps(len)", "is not JSON serializable")

# the old names are still there
assert json.parse('[1]') == [1]
assert json.stringify({'a': 1}) == '{"a":1}'
print("json dumps/loads OK")
