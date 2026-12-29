"""Packaged integration check. Synthetic data, loopback only, no desktop account state."""

import os
from contextlib import closing

from .dialog import Wireless
from .library import BLOCK, Library, Reader
from .peer import Host, Peer


def check(window, folder):
    dialog = Wireless(window)
    dialog.grab()
    dialog.reject()
    source = folder / "example.bin"
    data = os.urandom(3 * BLOCK + 153)
    source.write_bytes(data)
    library = Library(folder / "wireless.sqlite")
    with closing(Host(folder, "127.0.0.1", loopback=True).start()) as host:
        with closing(Peer.connect(host.invite, loopback=True)) as peer:
            item = library.store(peer, source)
            with closing(Reader(peer, item)) as reader:
                if reader.read(BLOCK - 1, 7) != data[BLOCK - 1 : BLOCK + 6]:
                    return False
            library.release(peer, item, source)
            return not library.items(peer.vault_id) and source.read_bytes() == data
