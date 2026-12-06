"""Shared by run.py, mutate.py and reduce.py: run a program through CPython and zenpy and compare."""
import os
import re
import resource
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ZEN = os.environ.get("ZEN", os.path.join(ROOT, "build_release", "bin", "zen"))
ZEN_STRESS = os.environ.get("ZEN_STRESS", os.path.join(ROOT, "bin", "zen"))
TMP = os.environ.get("FUZZ_TMP") or os.environ.get("TMPDIR") or "/tmp"


class Res:
    def __init__(self, out, rc, err, timeout=False):
        self.out = out
        self.rc = rc
        self.err = err
        self.timeout = timeout
        self.kind = "ok"
        self.cls = None
        self.line = None
        self.msg = ""

    def brief(self):
        if self.kind == "ok":
            return "ok"
        if self.kind == "exc":
            return "%s@%s" % (self.cls, self.line)
        return self.kind


def _limit():
    resource.setrlimit(resource.RLIMIT_AS, (1536 * 1024 * 1024, 1536 * 1024 * 1024))


def _run(cmd, timeout, limit=True):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, cwd=TMP,
                           preexec_fn=_limit if limit else None)
        return Res(p.stdout.decode("utf-8", "replace"), p.returncode, p.stderr.decode("utf-8", "replace"))
    except subprocess.TimeoutExpired as e:
        return Res((e.stdout or b"").decode("utf-8", "replace"), None, "", True)


def run_cpython(path, timeout=20):
    r = _run([sys.executable, "-I", "-W", "ignore", path], timeout)
    if r.timeout:
        r.kind = "hang"
    elif r.rc != 0:
        lines = [l for l in r.err.strip().split("\n") if l.strip()]
        r.kind = "exc"
        frames = [int(m.group(1)) for m in re.finditer(r'File "[^"]*", line (\d+)', r.err)]
        r.line = frames[-1] if frames else None
        last = lines[-1] if lines else ""
        m = re.match(r"([A-Za-z_][A-Za-z_0-9.]*)(?::|$)", last)
        r.cls = m.group(1).split(".")[-1] if m else "?"
        r.msg = last
        if "SyntaxError" in r.err:
            r.kind = "syntax"
    return r


def classify_zen(r):
    if r.timeout:
        r.kind = "hang"
        return r
    if r.rc is not None and (r.rc < 0 or r.rc >= 124) or "AddressSanitizer" in r.err or "runtime error:" in r.err and "[zen runtime error]" not in r.err.split("runtime error:")[0][-20:]:
        r.kind = "crash"
        return r
    if r.rc == 0:
        return r
    m = re.search(r"\[zen runtime error\] ([A-Za-z_][A-Za-z_0-9]*):? ?(.*)", r.err)
    if m:
        r.kind = "exc"
        r.cls = m.group(1)
        r.msg = m.group(0)
        f = re.search(r'File "[^"]*", line (\d+)', r.err)
        r.line = int(f.group(1)) if f else None
        return r
    if "compilation failed" in r.err or re.search(r"\[line \d+\] Error", r.err):
        r.kind = "compile"
        r.msg = r.err.strip().split("\n")[0][:200]
        return r
    r.kind = "other"
    r.msg = r.err.strip()[:200]
    return r


def run_zen(path, binary=None, strict=True, timeout=20):
    cmd = [binary or ZEN] + (["--strict"] if strict else []) + [path]
    return classify_zen(_run(cmd, timeout, limit=binary is None))


def run_zen_bytecode(path, binary=None, strict=True, timeout=20):
    zbc = path + ".zbc"
    d = classify_zen(_run([binary or ZEN, "--dump", zbc, path], timeout))
    if d.kind != "ok":
        d.msg = "dump: " + d.msg
        return d
    r = classify_zen(_run([binary or ZEN] + (["--strict"] if strict else []) + [zbc], timeout))
    try:
        os.remove(zbc)
    except OSError:
        pass
    return r


def compare(cp, z, with_line=False):
    """None when zenpy agrees with CPython; else the kind of difference."""
    if z.kind == "hang":
        return "hang"
    if z.kind == "crash":
        return "crash"
    if z.kind == "compile":
        return "compile"
    if z.kind == "other":
        return "other"
    if cp.kind == "ok" and z.kind == "exc":
        return "zen-raises"
    if cp.kind == "exc" and z.kind == "ok":
        return "zen-silent"
    if cp.out != z.out and " at 0x" not in cp.out:
        return "stdout"
    if cp.kind == "exc" and z.kind == "exc":
        if cp.cls != z.cls:
            return "class"
        if with_line and cp.line != z.line:
            return "line"
    return None


def first_diff(a, b):
    la, lb = a.split("\n"), b.split("\n")
    for i in range(max(len(la), len(lb))):
        x = la[i] if i < len(la) else "<missing>"
        y = lb[i] if i < len(lb) else "<missing>"
        if x != y:
            return "line %d: cpython %r | zenpy %r" % (i + 1, x[:120], y[:120])
    return "no difference"
