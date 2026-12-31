"""Packaged integration check. Synthetic data, loopback only, no desktop account state."""

import os
from contextlib import closing

from ..pool.blocks import BLOCK as POOL_BLOCK
from ..pool.blocks import OVERHEAD
from ..pool.store import Pool
from .dialog import Wireless
from .library import BLOCK, Library, Reader
from .peer import Host, Peer, PoolPeer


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
            if library.items(peer.vault_id) or source.read_bytes() != data:
                return False
    return _mixed(folder)


def _mixed(folder):
    """Exercise the bundled pool protocol, reader and (where enabled) driver relay."""
    data = os.urandom(2 * POOL_BLOCK + 21)
    source = folder / "mixed.pdf"
    source.write_bytes(data)
    pool = Pool(folder / "mixed.sqlite")
    pool.add_drive(folder, POOL_BLOCK + OVERHEAD)
    with closing(Host(folder, "127.0.0.1", loopback=True).start()) as host:
        with closing(PoolPeer.connect(host.invite, loopback=True)) as peer:
            pool.add_wireless(peer)
            item = pool.store(source)
            if item.drives != 2:
                return False
            with closing(pool.reader(item)) as reader:
                if reader.read(POOL_BLOCK - 3, 7) != data[POOL_BLOCK - 3 : POOL_BLOCK + 4]:
                    return False
            if os.getenv("BORROWSPACE_TEST_POOL_MOUNT") == "1":
                from ..pool.mount import DriveMount

                mount = DriveMount(pool).start()
                try:
                    if (mount.path / item.name).read_bytes() != data:
                        return False
                finally:
                    mount.close()
            pool.delete(item)
            return source.read_bytes() == data and not pool.pending_cleanup()
