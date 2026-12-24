# J61: re over log lines: search with groups, findall, sub
import re

lines = ["2026-12-24 21:%02d:%02d ERROR [worker-%d] request /api/v%d/items took %d ms" % (i // 60 % 60, i % 60, i % 7, i % 3, i * 37 % 5000) for i in range(3000)]
p = re.compile(r"(\d+):(\d+):(\d+) (\w+) \[([\w-]+)\] request (\S+) took (\d+) ms")
total = 0
for _ in range(3):
    for line in lines:
        m = p.search(line)
        total += int(m.group(7)) + len(m.group(6))
    total += len(re.findall(r"\b\d+\b", "\n".join(lines)))
    total += len(re.sub(r"\d+", "#", "\n".join(lines)))
print(total)
