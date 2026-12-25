# platform: the few answers zenpy knows. See docs/zenpy_small_modules.md.
import sys


def system():
    return {"linux": "Linux", "win32": "Windows", "darwin": "Darwin", "freebsd": "FreeBSD",
            "emscripten": "Emscripten"}.get(sys.platform, sys.platform)


def python_version():
    return ".".join([str(n) for n in sys.version_info[:3]])


def python_version_tuple():
    return tuple([str(n) for n in sys.version_info[:3]])


def python_implementation():
    return "zenpy"


def platform(aliased=False, terse=False):
    return system()
