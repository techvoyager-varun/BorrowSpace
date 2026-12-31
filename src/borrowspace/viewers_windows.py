"""Use Windows' Open With registrations for one already-mounted file.

Shell association handlers understand packaged applications, desktop apps and
Explorer archives. Pass a single IDataObject to the chosen handler. Never run
the stored file, interpret a registry command line or change Windows defaults.
"""

import ctypes as c
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path, PureWindowsPath
from uuid import UUID

_UNAVAILABLE = "This app is no longer available for this file. Choose another app."
_FAILED = "Windows could not open this file in the selected app."
# Leave programs, shortcuts and installers to an explicitly selected viewer.
_ACTIVE = frozenset(
    ".exe .com .dll .sys .drv .scr .cpl .lnk .url .pif .scf .website .msi .msp .msix "
    ".msixbundle .appx .appxbundle .appref-ms .appinstaller .application .reg .msc .hta "
    ".jar .gadget .search-ms .library-ms .settingcontent-ms .sct".split()
)
_SCRIPTS = frozenset(
    ".bat .cmd .py .pyw .pyz .js .jse .mjs .cjs .vbs .vbe .wsf .wsh .ps1 .psm1 .psd1 "
    ".sh .rb .php .pl .ahk .lua .pyc .pyzw .pywz .ws .ps1xml".split()
)
_EDITORS = frozenset(
    "notepad.exe notepad++.exe code.exe code-insiders.exe cursor.exe sublime_text.exe "
    "wordpad.exe vim.exe gvim.exe devenv.exe".split()
)
_SHELLS = frozenset(
    "openwith.exe cmd.exe powershell.exe pwsh.exe wscript.exe cscript.exe mshta.exe "
    "rundll32.exe regsvr32.exe msiexec.exe".split()
)

if sys.platform == "win32":
    _ole = c.WinDLL("ole32")
    _ole.CoInitializeEx.argtypes = (c.c_void_p, c.c_ulong)
    _ole.CoUninitialize.restype = None
    _ole.CoTaskMemFree.argtypes = (c.c_void_p,)
    _ole.CoTaskMemFree.restype = None

    _out = c.POINTER(c.c_void_p)
    _shell = c.WinDLL("shell32")
    _shell.SHAssocEnumHandlers.argtypes = (c.c_wchar_p, c.c_int, _out)
    _shell.SHCreateItemFromParsingName.argtypes = (c.c_wchar_p, c.c_void_p, c.c_void_p, _out)
    _query = c.WinDLL("shlwapi").AssocQueryStringW
    _query.argtypes = (
        c.c_ulong,
        c.c_int,
        c.c_wchar_p,
        c.c_wchar_p,
        c.c_wchar_p,
        c.POINTER(c.c_ulong),
    )

    # COM vtable indexes from ShObjIdl_core.h, including IUnknown's three slots.
    _release = c.WINFUNCTYPE(c.c_ulong)(2, "Release")
    _next = c.WINFUNCTYPE(c.c_long, c.c_ulong, _out, c.POINTER(c.c_ulong))(3, "Next")
    _get_name = c.WINFUNCTYPE(c.c_long, c.POINTER(c.c_wchar_p))(3, "GetName")
    _get_label = c.WINFUNCTYPE(c.c_long, c.POINTER(c.c_wchar_p))(4, "GetUIName")
    _invoke = c.WINFUNCTYPE(c.c_long, c.c_void_p)(8, "Invoke")
    _bind = c.WINFUNCTYPE(c.c_long, c.c_void_p, c.c_void_p, c.c_void_p, _out)(3, "BindToHandler")
    _SHELL_ITEM = UUID("43826d1e-e718-42ee-bc55-a1e261c37bfe").bytes_le
    _DATA_HANDLER = UUID("b8c0bd9f-ed24-455c-83e6-d5390c4fe8c4").bytes_le
    _DATA_OBJECT = UUID("0000010e-0000-0000-c000-000000000046").bytes_le


def _extension(name: str) -> str:
    suffix = PureWindowsPath(name).suffix.casefold()
    if suffix in _ACTIVE or "\0" in name or name.endswith((" ", ".")):
        return ""
    return suffix


def _viewer(extension, identifier):
    app = PureWindowsPath(identifier).name.casefold()
    # Some executable classes report the file placeholder as the "application".
    if not app or app in {"%1", "%l", "%*"}:
        return False
    return app not in _SHELLS and (extension not in _SCRIPTS or app in _EDITORS)


def _text(method, handler):
    value = c.c_wchar_p()
    try:
        if method(handler, c.byref(value)) == 0 and value.value:
            return value.value
        return ""
    finally:
        _ole.CoTaskMemFree(value)


@contextmanager
def _registered(extension):
    """Keep every COM pointer inside its creating apartment, including on errors."""
    with ExitStack() as stack:
        status = _ole.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
        if status >= 0:
            stack.callback(_ole.CoUninitialize)
        elif status != -2147417850:  # RPC_E_CHANGED_MODE, already initialized by caller
            raise OSError(_FAILED)

        enum = c.c_void_p()
        if _shell.SHAssocEnumHandlers(extension, 1, c.byref(enum)) or not enum:
            raise OSError(_UNAVAILABLE)
        stack.callback(_release, enum)
        result = {}
        while True:
            handler = c.c_void_p()
            count = c.c_ulong()
            if _next(enum, 1, c.byref(handler), c.byref(count)) or not handler:
                break
            stack.callback(_release, handler)
            identifier = _text(_get_name, handler)
            if identifier and _viewer(extension, identifier):
                label = _text(_get_label, handler) or PureWindowsPath(identifier).stem
                result.setdefault(identifier, (label, handler))
        yield result


def handlers(name: str) -> list[tuple[str, str]]:
    """List recommended Windows apps without reading or disclosing file contents."""
    extension = _extension(name)
    if extension:
        try:
            with _registered(extension) as apps:
                return [(key, label) for key, (label, _) in apps.items()]
        except OSError:
            pass
    return []


def _association(extension, field):
    value = c.create_unicode_buffer(32768)
    length = c.c_ulong(len(value))
    if _query(0, field, extension, None, value, c.byref(length)) == 0:
        return value.value
    return ""


def default_handler(name: str) -> str | None:
    """Return the registered default only if it is also an available viewer."""
    extension = _extension(name)
    if not extension or extension in _SCRIPTS:
        return None
    apps = handlers(name)
    if apps:
        # ASSOCSTR_EXECUTABLE is often empty for a packaged app. In that
        # case Windows can identify it by ASSOCSTR_FRIENDLYAPPNAME instead.
        executable = _association(extension, 2)
        if executable:
            return next((key for key, _ in apps if key.casefold() == executable.casefold()), None)
        friendly = _association(extension, 4)
        matches = [key for key, label in apps if label == friendly]
        if len(matches) == 1:
            return matches[0]
    return None


def _open(handler, path):
    with ExitStack() as stack:
        item = c.c_void_p()
        if (
            _shell.SHCreateItemFromParsingName(str(path), None, _SHELL_ITEM, c.byref(item))
            or not item
        ):
            raise OSError(_FAILED)
        stack.callback(_release, item)
        data = c.c_void_p()
        if _bind(item, None, _DATA_HANDLER, _DATA_OBJECT, c.byref(data)) or not data:
            raise OSError(_FAILED)
        stack.callback(_release, data)
        if _invoke(handler, data):
            raise OSError(_FAILED)


def launch(handler: str, path: Path) -> None:
    """Re-check the association, then let that specific app open a single file."""
    extension = _extension(path.name)
    if not extension or not path.is_absolute() or not path.is_file() or path.is_symlink():
        raise OSError(_FAILED)
    with _registered(extension) as apps:
        if handler not in apps:
            raise OSError(_UNAVAILABLE)
        _open(apps[handler][1], path)
