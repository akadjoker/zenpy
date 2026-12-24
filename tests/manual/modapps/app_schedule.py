# A day's task schedule: kept sorted with bisect, undo with deepcopy, a wrapped report.
import copy
import textwrap
from bisect import bisect_left, bisect_right, insort

NOTES = ("Check the well-known sensors before the morning shift; the e-mail with the list of rooms "
         "arrived late and the programação of the pumps still has to be confirmed by the maintenance team.")


def clock(minutes):
    return "%02d:%02d" % (minutes // 60, minutes % 60)


class Schedule:
    def __init__(self):
        self.tasks = []         # [start, length, name, tags], sorted by start
        self.history = []

    def save(self):
        self.history.append(copy.deepcopy(self.tasks))

    def undo(self):
        self.tasks = self.history.pop()

    def free_at(self, start, length):
        i = bisect_left(self.tasks, start, key=lambda t: t[0])
        if i > 0 and self.tasks[i - 1][0] + self.tasks[i - 1][1] > start:
            return False
        return i == len(self.tasks) or start + length <= self.tasks[i][0]

    def add(self, name, start, length, tags):
        while not self.free_at(start, length):
            start += 15
        self.save()
        insort(self.tasks, [start, length, name, tags])
        return start

    def after(self, minute):
        return self.tasks[bisect_right(self.tasks, minute, key=lambda t: t[0]):]


day = Schedule()
shared = ["pumps"]
for name, start, length, tags in [["inspect pumps", 9 * 60, 45, shared], ["meeting", 9 * 60, 30, []],
                                  ["calibrate sensors", 8 * 60, 90, ["sensors"]], ["lunch", 12 * 60, 60, []],
                                  ["write report", 9 * 60 + 30, 120, ["office"]], ["clean filters", 8 * 60, 30, shared]]:
    got = day.add(name, start, length, tags)
    print("%-18s wanted %s got %s" % (name, clock(start), clock(got)))

snapshot = copy.deepcopy(day.tasks)
for task in day.tasks:
    if "pumps" in task[3]:
        task[3].append("urgent")
        break
print("tags now:     ", [t[3] for t in day.tasks])
print("tags snapshot:", [t[3] for t in snapshot])

day.undo()
print("after one undo:", [t[2] for t in day.tasks])
day.undo()
day.undo()
print("after three undos:", [t[2] for t in day.tasks], "history", len(day.history))
print("after 09:00:", ", ".join([t[2] for t in day.after(9 * 60)]))

print("=" * 40)
print(textwrap.fill(NOTES, 40))
print("-" * 40)
for start, length, name, tags in snapshot:
    head = "%s-%s " % (clock(start), clock(start + length))
    body = "%s (%s)" % (name, ", ".join(tags) if tags else "no tags")
    print(textwrap.fill(body, 30, initial_indent=head, subsequent_indent=" " * len(head)))
print(textwrap.shorten(NOTES, 60, placeholder=" ..."))
print(textwrap.indent(textwrap.dedent("""
    End of report.
      Printed by the scheduler.
"""), "> "))
