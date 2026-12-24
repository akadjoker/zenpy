"""A job scheduler: a priority queue, simulated time, retries, recurring jobs and working hours."""
import heapq
import itertools
import logging
import sys
from datetime import datetime, time, timedelta

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(levelname)-7s %(name)s: %(message)s")
log = logging.getLogger("jobs")


class JobFailed(RuntimeError):
    def __init__(self, reason, *, retry=True):
        super().__init__(reason)
        self.reason = reason
        self.retry = retry


class Clock:
    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now

    def jump(self, when):
        if when < self.now:
            raise ValueError("time does not go back")
        self.now = when


class Job:
    PRIORITIES = {"low": 9, "normal": 5, "high": 1}
    _ids = itertools.count(1)

    def __init__(self, name, action, *, priority="normal", every=None, retries=2, args=(), kwargs=None):
        self.ident = next(self._ids)
        self.name = name
        self.action = action
        self.priority = self.PRIORITIES[priority]
        self.every = every
        self.retries = retries
        self.args = args
        self.kwargs = kwargs or {}
        self.runs = self.failures = 0

    def __call__(self):
        self.runs += 1
        return self.action(*self.args, **self.kwargs)

    def __str__(self):
        return f"{self.name}#{self.ident}"


class Scheduler:
    def __init__(self, clock, opening=time(8, 0), closing=time(18, 30)):
        self.clock = clock
        self.opening, self.closing = opening, closing
        self._queue = []
        self._order = itertools.count()
        self._cancelled = set()
        self.history = []

    def __len__(self):
        return sum(1 for *_, job in self._queue if job.ident not in self._cancelled)

    def next_working_time(self, when):
        while True:
            if when.weekday() >= 5:
                when = datetime.combine(when.date() + timedelta(days=7 - when.weekday()), self.opening)
            elif when.time() < self.opening:
                when = datetime.combine(when.date(), self.opening)
            elif when.time() >= self.closing:
                when = datetime.combine(when.date() + timedelta(days=1), self.opening)
            else:
                return when

    def schedule(self, job, delay=timedelta(0), *, at=None):
        when = self.next_working_time(at if at is not None else self.clock() + delay)
        heapq.heappush(self._queue, (when, job.priority, next(self._order), job))
        return when

    def cancel(self, job):
        self._cancelled.add(job.ident)

    def run(self, until=None, limit=100):
        while self._queue and limit > 0:
            when, _, _, job = self._queue[0]
            if until is not None and when > until:
                break
            heapq.heappop(self._queue)
            if job.ident in self._cancelled:
                log.info("%s was cancelled", job)
                continue
            limit -= 1
            self.clock.jump(max(when, self.clock()))
            self._run_one(job)

    def _run_one(self, job):
        started = self.clock()
        try:
            took = job() or timedelta(minutes=1)
        except JobFailed as err:
            job.failures += 1
            outcome = "failed"
            if err.retry and job.failures <= job.retries:
                pause = timedelta(minutes=5 * 2 ** (job.failures - 1))
                again = self.schedule(job, pause)
                log.warning("%s: %s, again at %s", job, err, again.strftime("%H:%M"))
            else:
                log.error("%s gave up after %d failure%s: %s", job, job.failures, "s" * (job.failures != 1), err.reason)
        except Exception as err:
            outcome = "crashed"
            log.error("%s crashed: %s: %s", job, type(err).__name__, err)
        else:
            outcome = "done"
            self.clock.jump(started + took)
            if job.every:
                self.schedule(job, at=started + job.every)
        finally:
            self.history.append((started, str(job), outcome))


def flaky(failures):
    left = iter(range(failures))

    def action(target, *, loud=False):
        for n in left:
            raise JobFailed(f"{target} did not answer ({n + 1})")
        if loud:
            log.info("%s answered", target.upper())
        return timedelta(minutes=12, seconds=30)

    return action


def report(history):
    history = sorted(history, key=lambda h: h[0])
    for day, rows in itertools.groupby(history, key=lambda h: h[0].date()):
        rows = list(rows)
        print(f"{day:%A %d %B}: {len(rows)} run{'s' if len(rows) > 1 else ''}")
        for started, name, outcome in rows:
            print(f"   {started:%H:%M:%S} {name:<12}{outcome}")


def main():
    clock = Clock(datetime(2026, 12, 24, 17, 50))
    s = Scheduler(clock)
    backup = Job("backup", lambda: timedelta(minutes=25), every=timedelta(days=1), priority="low")
    mail = Job("mail", flaky(2), args=("smtp.example",), kwargs={"loud": True})
    hopeless = Job("sync", flaky(9), args=("mirror",), retries=1, priority="high")
    broken = Job("resize", lambda: 1 / 0)
    never = Job("never", print, args=("this must not run",))
    fatal = Job("fatal", lambda: (_ for _ in ()).throw(JobFailed("disk full", retry=False)))
    for job in (backup, mail, hopeless, broken, never, fatal):
        s.schedule(job)
    s.schedule(Job("party", lambda: log.debug("not shown")), at=datetime(2026, 12, 26, 23, 0))
    s.cancel(never)
    print(len(s), "jobs waiting")
    s.run(until=datetime(2026, 12, 30))
    report(s.history)
    print("still waiting:", len(s), "mail runs:", mail.runs, "now", clock().isoformat(sep=" "))
    try:
        clock.jump(datetime.min)
    except ValueError as err:
        print("clock:", err)
    print(heapq.nsmallest(2, [5, 1, 4]), heapq.nlargest(2, s.history, key=lambda h: h[0])[0][1])
    a, b = timedelta(hours=1, minutes=15), timedelta(minutes=30)
    print(a // b, a % b, a / b, -b, abs(-b), str(timedelta(days=1, seconds=1)))


if __name__ == "__main__":
    main()
