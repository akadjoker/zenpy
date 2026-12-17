# zwv in zenpy: a web page drawn offscreen (the script owns the loop), a Python function called from JavaScript.
#
#   cd build-release/bin && GLIBC_TUNABLES=glibc.rtld.optional_static_tls=262144 DISPLAY=:73 \
#       ./zen ../../plugins/zwv/examples/offscreen_bind.py [out-dir]
#
# GLIBC_TUNABLES: libzwv.so has initial-exec TLS (zenjs's stack limit), so glibc wants its whole TLS block (~130 KB) in the
# static TLS room, which a dlopen'ed library does not get by default ("cannot allocate memory in static TLS block").
#
# The page has a button; the script clicks it (zwv.click), the page calls the bound Python function add(2, 3), shows the
# answer and turns its panel green. The script waits for the title, reads the panel back with eval_async, checks a pixel
# and writes the surface as a PNG.
import zwv
import json
import sys
import time

out = sys.argv[1] if len(sys.argv) > 1 else "."

PAGE = """<!doctype html><html><head><style>
body { margin: 0; font-family: sans-serif; background: #ffffff }
#panel { position: absolute; left: 20px; top: 20px; width: 300px; height: 100px; background: #c03030; color: white;
         font-size: 22px; padding: 12px }
#go { position: absolute; left: 20px; top: 170px; width: 200px; height: 48px; font-size: 18px }
</style></head><body>
<div id=panel>zenpy + zwv</div>
<button id=go>ask Python: 2 + 3</button>
<script>
document.getElementById('go').addEventListener('click', function () {
  add(2, 3).then(function (r) {
    var panel = document.getElementById('panel');
    panel.textContent = 'Python says ' + r;
    panel.style.background = '#20a040';
    document.title = 'sum ' + r;
  });
});
</script></body></html>"""

state = {"loaded": False, "title": "", "panel": None}


def on_load(event, url, error):
    if event == zwv.LOAD_FINISH:
        state["loaded"] = True


def on_title(title):
    print("zenpy: title " + title)
    state["title"] = title


def on_console(level, message, source, line):
    print("console: " + message)


def add(id, req):
    args = json.loads(req)
    print("zenpy: add(" + req + ") called from JavaScript")
    return json.dumps(args[0] + args[1])


def on_panel(status, value):
    state["panel"] = value


def pump(v, ms, done):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end and not done():
        zwv.update(v)
        time.sleep(0.004)


v = zwv.create(zwv.OFFSCREEN, 480, 320)
zwv.on_load(v, on_load)
zwv.on_title(v, on_title)
zwv.on_console(v, on_console)
zwv.bind(v, "add", add)
zwv.set_html(v, PAGE)
pump(v, 10000, lambda: state["loaded"])
pump(v, 300, lambda: False)
zwv.write_png(v, out + "/zwv_zenpy_1.png")
before = zwv.pixel(v, 60, 60)

zwv.click(v, 120, 194)
pump(v, 3000, lambda: state["title"].startswith("sum"))
pump(v, 200, lambda: False)
zwv.eval_async(v, "document.getElementById('panel').textContent", on_panel)
pump(v, 3000, lambda: state["panel"] != None)
after = zwv.pixel(v, 60, 60)
zwv.write_png(v, out + "/zwv_zenpy_2.png")
zwv.destroy(v)

print("zenpy: panel " + str(state["panel"]) + ", colour before " + hex(before) + " after " + hex(after))
ok = state["title"] == "sum 5" and state["panel"] == "\"Python says 5\"" and before == 0xc03030 and after == 0x20a040
print("OK" if ok else "FAIL")
sys.exit(0 if ok else 1)
