# expect: RecursionError|ValueError
import json
json.loads('{"a":' * 100000)
