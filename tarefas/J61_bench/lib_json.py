# J61: json both ways
import json

rows = [{"id": i, "name": "item %d" % i, "price": i * 1.25, "tags": ["a", "b", str(i)], "ok": i % 2 == 0, "none": None} for i in range(400)]
total = 0
for _ in range(40):
    text = json.dumps(rows)
    total += len(json.loads(text)) + len(text)
print(total)
