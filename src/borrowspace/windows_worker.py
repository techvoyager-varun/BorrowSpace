"""Keep the Windows provider out of the GUI process and revoke it on pipe EOF."""

import os
import time
from contextlib import suppress

from .file_view import FileView
from .windows_file import ViewerBusy, WindowsFile


def _close_after_eof(view):
    # The parent can no longer supply data. A viewer may keep an already
    # hydrated file open for hours. Wait only while the same file is in use.
    delay = 1
    while True:
        try:
            view.close()
            return
        except ViewerBusy:
            time.sleep(delay)
            delay = min(10, delay * 2)


def serve(path, channel, name, size):
    file = FileView(name, size, channel.read_range)
    parent = path.parent.lstat()
    channel.start({})
    view = WindowsFile(file, path=path).start()
    acknowledged = False
    try:
        channel.send(b"R")
        while channel.wait_close():
            try:
                view.close()
            except ViewerBusy:
                # A viewer still has the document open. Keep the registration
                # alive until the user closes that viewer and retries.
                channel.send(b"B")
            except OSError:
                # An unrelated file or a changed placeholder cannot be
                # removed by waiting for the viewer. End the session so the
                # parent can report the retained folder instead of looping.
                break
            else:
                channel.send(b"S")
                acknowledged = True
                return 0
    except OSError:
        pass
    finally:
        if not acknowledged:
            _close_after_eof(view)
            with suppress(OSError):
                os.chdir(path.parent.parent)
                if path.parent.name.startswith("BorrowSpace-") and os.path.samestat(
                    parent, path.parent.lstat()
                ):
                    path.parent.rmdir()
    return 0
