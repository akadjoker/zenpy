import json
print(json.dumps({"a": [1.5, None, True], 1: "é"}), json.loads('{"a": 1}'))
