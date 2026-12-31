"""Discover viewers by name alone. Give only the selected app a mounted file."""

import ctypes as ct
import os
import subprocess
import sys
from functools import cache
from pathlib import Path

from .viewer_env import launch_env

_PTR = ct.c_void_p
_STR = ct.c_char_p
_FAILED = "Could not open this file. Check that the app is installed or choose another one."
_PROGRAMS = frozenset(
    ".app .appimage .bundle .class .com .deb .dll .dmg .exe .jar .lnk .msi .pkg .rpm "
    ".run .shortcut .workflow".split()
)
_SCRIPT_TEXT = frozenset(
    ".applescript .bash .bat .cgi .cjs .cmd .command .desktop .fish .js .ksh .lua .mjs "
    ".php .pl .ps1 .py .pyw .rb .sh .url .vbs .webloc .zsh".split()
)


def _bind(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype = result
    function.argtypes = arguments
    return function


class _List(ct.Structure):
    """GLib GList, shared by the app list and our single input file."""


_List._fields_ = [("data", _PTR), ("next", ct.POINTER(_List)), ("prev", ct.POINTER(_List))]


@cache
def _gio():
    lib = ct.CDLL("libgio-2.0.so.0")
    _bind(lib, "g_content_type_guess", _PTR, _STR, _PTR, ct.c_size_t, _PTR)
    _bind(lib, "g_app_info_get_all_for_type", ct.POINTER(_List), _PTR)
    _bind(lib, "g_app_info_get_default_for_type", _PTR, _PTR, ct.c_int)
    _bind(lib, "g_app_info_get_id", _STR, _PTR)
    _bind(lib, "g_app_info_get_display_name", _STR, _PTR)
    _bind(lib, "g_desktop_app_info_new", _PTR, _STR)
    _bind(lib, "g_file_new_for_path", _PTR, _STR)
    _bind(lib, "g_app_launch_context_new", _PTR)
    _bind(lib, "g_app_launch_context_setenv", None, _PTR, _STR, _STR)
    _bind(lib, "g_app_launch_context_unsetenv", None, _PTR, _STR)
    _bind(lib, "g_app_info_launch", ct.c_int, _PTR, ct.POINTER(_List), _PTR, _PTR)
    _bind(lib, "g_object_unref", None, _PTR)
    _bind(lib, "g_list_free_full", None, ct.POINTER(_List), _PTR)
    _bind(lib, "g_free", None, _PTR)
    return lib


def _desktop_id(value):
    # Accept stable desktop IDs only, never paths to downloaded .desktop files.
    return (
        value.endswith(".desktop")
        and not value.startswith(".")
        and not any(c in value for c in "/\\\0")
    )


def _linux_handlers(name, default):
    lib = _gio()
    mime = lib.g_content_type_guess(os.fsencode(name), None, 0, None)
    if not mime:
        return []
    try:
        if default:
            app = lib.g_app_info_get_default_for_type(mime, False)
            applications = ct.pointer(_List(app)) if app else None
        else:
            applications = lib.g_app_info_get_all_for_type(mime)
    finally:
        lib.g_free(mime)
    if not applications:
        return []
    try:
        found = {}
        node = applications
        while node:
            item = node.contents.data
            key = (lib.g_app_info_get_id(item) or b"").decode()
            label = lib.g_app_info_get_display_name(item)
            if _desktop_id(key) and label:
                found[key] = label.decode()
            node = node.contents.next
        return list(found.items())
    finally:
        if default:
            lib.g_object_unref(app)
        else:
            lib.g_list_free_full(applications, lib.g_object_unref)


def _linux_launch(handler, path):
    if not _desktop_id(handler):
        raise OSError(_FAILED)
    lib = _gio()
    app = lib.g_desktop_app_info_new(handler.encode())
    if not app:
        raise OSError(_FAILED)
    # GIO interprets the installed app's field codes and D-Bus activation.
    # A filename is passed as a GFile, never interpolated into an Exec line.
    file = lib.g_file_new_for_path(os.fsencode(path))
    context = lib.g_app_launch_context_new()
    try:
        env = launch_env()
        for key in os.environ.keys() - env.keys():
            lib.g_app_launch_context_unsetenv(context, os.fsencode(key))
        for key, value in env.items():
            if value != os.environ.get(key):
                lib.g_app_launch_context_setenv(context, os.fsencode(key), os.fsencode(value))
        if not lib.g_app_info_launch(app, ct.byref(_List(file)), context, None):
            raise OSError(_FAILED)
    finally:
        lib.g_object_unref(context)
        lib.g_object_unref(file)
        lib.g_object_unref(app)


@cache
def _objc():
    # Load these frameworks explicitly, including in non-Qt worker processes.
    for framework in ("AppKit", "UniformTypeIdentifiers"):
        ct.CDLL(f"/System/Library/Frameworks/{framework}.framework/{framework}")
    lib = ct.CDLL("/usr/lib/libobjc.A.dylib")
    _bind(lib, "objc_getClass", _PTR, _STR)
    _bind(lib, "sel_registerName", _PTR, _STR)
    return lib


def _message(receiver, selector, *args, result=_PTR, argument=_PTR):
    # Use the exact non-variadic signature on both Intel and Apple silicon.
    lib = _objc()
    signature = ct.CFUNCTYPE(result, _PTR, _PTR, *([argument] * len(args)))
    send = signature(("objc_msgSend", lib))
    return send(receiver, lib.sel_registerName(selector), *args)


def _mac_handlers(name, default):
    suffix = Path(name).suffix[1:]
    if not suffix:
        return []
    lib = _objc()
    pool = _message(lib.objc_getClass(b"NSAutoreleasePool"), b"new")
    try:
        workspace = _message(lib.objc_getClass(b"NSWorkspace"), b"sharedWorkspace")
        method = (
            b"URLForApplicationToOpenContentType:"
            if default
            else b"URLsForApplicationsToOpenContentType:"
        )
        if not _message(
            workspace, b"respondsToSelector:", lib.sel_registerName(method), result=ct.c_bool
        ):
            return []
        extension = _message(
            lib.objc_getClass(b"NSString"), b"stringWithUTF8String:", suffix.encode(), argument=_STR
        )
        content = _message(lib.objc_getClass(b"UTType"), b"typeWithFilenameExtension:", extension)
        if not content:
            return []
        response = _message(workspace, method, content)
        if not response:
            return []
        urls = (
            [response]
            if default
            else [
                _message(response, b"objectAtIndex:", index, argument=ct.c_size_t)
                for index in range(_message(response, b"count", result=ct.c_size_t))
            ]
        )
        found = {}
        for url in urls:
            path = _message(_message(url, b"path"), b"UTF8String", result=_STR)
            if path:
                bundle = Path(path.decode())
                if bundle.is_absolute() and bundle.suffix.lower() == ".app":
                    found[str(bundle)] = bundle.stem
        return list(found.items())
    finally:
        _message(pool, b"drain", result=None)


def _lookup(name, default):
    if not name or "\0" in name:
        return []
    extension = Path(name).suffix.casefold()
    if extension in _PROGRAMS:
        return []
    if extension in _SCRIPT_TEXT:
        # The script's normal association may run it. Offer the user's text
        # viewers instead, and always make them choose explicitly.
        if default:
            return []
        name = "document.txt"
    try:
        if sys.platform == "darwin":
            return _mac_handlers(name, default)
        if sys.platform.startswith("linux"):
            return _linux_handlers(name, default)
    except (OSError, AttributeError, ValueError):
        # Keep the manual app picker usable on minimal desktops.
        pass
    return []


def handlers(name: str) -> list[tuple[str, str]]:
    """Return (bundle path or desktop ID, label) in system preference order."""
    return _lookup(name, False)


def default_handler(name: str) -> str | None:
    apps = _lookup(name, True)
    return apps[0][0] if apps else None


def launch(handler: str, path: Path) -> None:
    """Ask a specific desktop app to read this one absolute local path."""
    try:
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise OSError(_FAILED)
        if sys.platform.startswith("linux"):
            _linux_launch(handler, path)
            return
        bundle = Path(handler)
        if (
            sys.platform != "darwin"
            or not bundle.is_absolute()
            or bundle.suffix.lower() != ".app"
            or not bundle.is_dir()
        ):
            raise OSError(_FAILED)
        subprocess.run(
            ["/usr/bin/open", "-a", str(bundle), str(path)],
            check=True,
            timeout=10,
            env=launch_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, AttributeError, ValueError, subprocess.SubprocessError):
        raise OSError(_FAILED) from None
