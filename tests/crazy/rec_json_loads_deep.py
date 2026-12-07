# expect: RecursionError|ValueError
import json
json.loads("[" * 100000)
