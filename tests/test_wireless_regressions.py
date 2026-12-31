"""Recover from interrupted discovery, address changes and damaged look-ahead data."""

from contextlib import closing
from threading import Event, Thread
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QDialog

from borrowspace.journal import Journal
from borrowspace.window import Window
from borrowspace.wireless import dialog, nearby, nearby_ui, reconnect, trust_ui
from borrowspace.wireless.library import BLOCK, CACHE_BLOCKS, TAG, Library, Reader
from borrowspace.wireless.peer import Host, Peer

LOCAL = "127.0.0.1"
ADAPTER = nearby.Adapter(LOCAL, 8, loopback=True)


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(dialog, "interfaces", lambda: {})
    app = Window(Journal(tmp_path / "profile" / "sessions.sqlite"), animate=False)
    qtbot.addWidget(app)
    return app


def test_discovery_rechecks_network_after_wifi_returns(window, qtbot, monkeypatch):
    devices = []
    monkeypatch.setattr(nearby_ui, "adapters", lambda: devices)
    monkeypatch.setattr(nearby.Roster, "start", lambda self: self)
    picker = nearby_ui.Picker(window, True)
    qtbot.addWidget(picker)
    picker.show()
    assert picker.roster is None and picker.refresh.isVisible()
    devices.append((ADAPTER, "Wi-Fi"))
    picker.refresh.click()
    assert picker.roster.adapter == ADAPTER and picker.timer.isActive()
    picker.reject()


def test_declined_request_allows_retry_without_reopening_picker(window, qtbot, monkeypatch):
    monkeypatch.setattr(nearby_ui, "adapters", lambda: [(ADAPTER, "Wi-Fi")])
    monkeypatch.setattr(nearby.Roster, "start", lambda self: self)
    monkeypatch.setattr(nearby.Request, "start", lambda self: self)
    picker = nearby_ui.Picker(window, False)
    qtbot.addWidget(picker)
    picker.show()
    packet = nearby._PACKET.pack(nearby._MAGIC, b"nearby01", 0, 12345)
    picker.roster.record(packet, LOCAL, nearby.time.monotonic())
    picker.poll()
    picker.devices.setCurrentRow(0)
    picker.next.click()
    request = picker.request
    request.approval.code = "comparison"
    picker.poll()
    assert picker.code.isVisible()
    request.done.set()
    picker.poll()
    assert picker.refresh.isVisible() and picker.network.isEnabled()
    assert request.approval.cancelled.is_set() and picker.request is None
    assert not picker.code.text() and not picker.devices.count()
    picker.refresh.click()
    assert picker.roster and picker.timer.isActive()
    assert picker.next.isVisible() and not picker.next.isEnabled()
    assert picker.next.text() == "Request access"
    picker.roster.record(packet, LOCAL, nearby.time.monotonic())
    picker.poll()
    picker.devices.setCurrentRow(0)
    picker.next.click()
    assert picker.request and picker.request is not request
    picker.reject()


def test_expired_announcement_does_not_connect_between_poll_ticks(window, qtbot, monkeypatch):
    monkeypatch.setattr(nearby_ui, "adapters", lambda: [(ADAPTER, "Wi-Fi")])
    monkeypatch.setattr(nearby.Roster, "start", lambda self: self)
    picker = nearby_ui.Picker(window, True)
    qtbot.addWidget(picker)
    picker.show()
    packet = nearby._PACKET.pack(nearby._MAGIC, b"trusted!", 1, nearby.PORT)
    picker.roster.record(packet, LOCAL, nearby.time.monotonic())
    picker.poll()
    picker.devices.setCurrentRow(0)
    picker.until = 0
    picker.next.click()
    assert picker.result_value is None and picker.refresh.isVisible()
    picker.reject()


@pytest.fixture
def damaged_tail(tmp_path):
    root = tmp_path.resolve()
    store = root / "lender"
    store.mkdir()
    library = Library(root / "profile" / "wireless.sqlite")
    source = root / "recording.bin"
    source.write_bytes(b"z" * (36 * BLOCK))
    with closing(Host(store, LOCAL, loopback=True).start()) as host:
        with closing(Peer.connect(host.invite, loopback=True)) as peer:
            item = library.store(peer, source)
            with next(store.rglob("*.bsw")).open("r+b") as file:
                file.seek(34 * (BLOCK + TAG))
                first = file.read(1)
                file.seek(-1, 1)
                file.write(bytes([first[0] ^ 1]))
            with closing(Reader(peer, item)) as reader:
                yield reader


def test_damaged_lookahead_does_not_fail_earlier_verified_range(damaged_tail):
    reader = damaged_tail
    assert reader.read(0, BLOCK) == b"z" * BLOCK
    assert reader.read(BLOCK, 16 * BLOCK) == b"z" * (16 * BLOCK)
    assert reader.read(17 * BLOCK, 16 * BLOCK) == b"z" * (16 * BLOCK)
    assert len(reader.cache) <= CACHE_BLOCKS
    with pytest.raises(ValueError, match="verification failed"):
        reader.read(34 * BLOCK, 1)
    assert 34 not in reader.cache


def test_failed_read_does_not_grow_plaintext_cache(damaged_tail):
    reader = damaged_tail
    for index in reversed(range(0, CACHE_BLOCKS, 2)):
        reader.read(index * BLOCK, BLOCK * 2)
    assert len(reader.cache) == CACHE_BLOCKS
    with pytest.raises(ValueError, match="verification failed"):
        reader.read(32 * BLOCK, BLOCK * 3)
    assert len(reader.cache) <= CACHE_BLOCKS


def test_shorter_host_file_can_still_return_the_verified_prefix(damaged_tail, tmp_path):
    reader = damaged_tail
    with next((tmp_path / "lender").rglob("*.bsw")).open("r+b") as file:
        file.truncate(2 * (BLOCK + TAG))
    assert reader.read(0, BLOCK) == b"z" * BLOCK
    assert reader.read(BLOCK, BLOCK) == b"z" * BLOCK
    with pytest.raises(OSError):
        reader.read(2 * BLOCK, 1)


def test_browser_launch_failure_releases_only_the_new_file_link(
    window, qtbot, damaged_tail, monkeypatch
):
    panel = dialog.Wireless(window)
    qtbot.addWidget(panel)
    panel.reader = damaged_tail
    errors = []
    monkeypatch.setattr(window, "warn", errors.append)
    monkeypatch.setattr(dialog, "confirm", lambda *_: True)
    monkeypatch.setattr(dialog.QDesktopServices, "openUrl", lambda *_: False)
    try:
        panel.open_browser()
        assert errors and panel.bridge is None
        panel.start_bridge()
        previous = panel.bridge
        panel.open_browser()
        assert panel.bridge is previous
        assert damaged_tail.read(0, 3) == b"zzz"
    finally:
        panel.end_read()
    assert damaged_tail.closed and not damaged_tail.cache


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("cancel", [False, True])
def test_failed_or_cancelled_folder_preserves_the_reader_and_any_active_stream(
    window, qtbot, damaged_tail, monkeypatch, cancel, existing
):
    panel = dialog.Wireless(window)
    qtbot.addWidget(panel)
    panel.reader = damaged_tail
    panel.data = b"z"
    panel.offset = 0
    panel.pages.setCurrentIndex(3)
    errors = []
    monkeypatch.setattr(window, "warn", errors.append)
    if existing:
        panel.start_bridge()
    previous = panel.bridge
    monkeypatch.setattr(dialog.Access, "start", lambda *_: pytest.fail("Unexpected link"))

    def start(self):
        if cancel:
            return SimpleNamespace(close=lambda: None)
        raise OSError("No mount driver")

    monkeypatch.setattr(dialog.open_with, "_driver_detected", lambda: True)
    monkeypatch.setattr(dialog.open_with.FileMount, "start", start)
    try:
        panel.open_folder()
        if cancel:
            panel.stop_or_close()
        qtbot.waitUntil(lambda: not panel.job, timeout=10000)
        assert panel.bridge is previous and panel.reader is damaged_tail
        if existing:
            assert previous._server and previous.read(0, 3) == b"zzz"
        assert bool(errors) != cancel
    finally:
        panel.end_read()


def test_reader_close_does_not_wait_for_host_and_drops_late_data(damaged_tail, monkeypatch):
    reader = damaged_tail
    start, resume, done = Event(), Event(), Event()
    read = reader.peer.read
    outcome = []

    def delayed(*args):
        start.set()
        assert resume.wait(10)
        return read(*args)

    def work():
        try:
            outcome.append(reader.read(0, 3))
        except ValueError:
            outcome.append("closed")

    def close():
        reader.close()
        done.set()

    monkeypatch.setattr(reader.peer, "read", delayed)
    worker = Thread(target=work)
    worker.start()
    assert start.wait(5)
    closer = Thread(target=close)
    closer.start()
    try:
        assert done.wait(1)
    finally:
        resume.set()
        worker.join(5)
        closer.join(5)
    assert outcome == ["closed"] and not reader.cache


def test_failed_seek_keeps_previous_page_at_its_original_offset(
    window, qtbot, damaged_tail, monkeypatch
):
    panel = dialog.Wireless(window)
    qtbot.addWidget(panel)
    errors = []
    monkeypatch.setattr(window, "warn", errors.append)
    panel.reader = damaged_tail
    panel.plain = True
    panel.pages.setCurrentIndex(3)
    panel.read_at(0)
    qtbot.waitUntil(lambda: not panel.job, timeout=5000)
    assert not errors
    panel.read_at(34 * BLOCK)
    qtbot.waitUntil(lambda: not panel.job, timeout=5000)
    assert errors and panel.data == b"z" * 4096
    panel.toggle_mode()
    assert panel.offset == 0 and panel.position.text() == "0"
    assert panel.location.text().startswith("Bytes 0 ")
    assert panel.body.toPlainText().startswith("00000000")


def test_active_reconnect_can_follow_host_after_address_change(window, qtbot, monkeypatch):
    panel = QDialog(window)
    qtbot.addWidget(panel)
    panel.job = panel.bridge = panel.mount = None
    panel.locations = SimpleNamespace(selected=lambda: None)
    vault = "e" * 32
    drive = SimpleNamespace(vault_id=vault, wireless=True, online=False, used=0, limit=20000)
    panel.drives = [drive]
    panel.note = dialog.text("")
    panel.pool = SimpleNamespace(peers={})
    panel.reconnect = reconnect.Reconnect(panel)
    controller = panel.reconnect
    panel.show()
    old = "192.168.0.9"
    changed = "192.168.0.11"
    identity = object()
    controller.active[vault] = reconnect._Grant(identity, old, due=99999999, delay=60)
    controller.timer.start()
    monkeypatch.setattr(trust_ui.TrustStore, "saved", lambda *args: [vault])
    monkeypatch.setattr(trust_ui, "find_nearby", lambda *args, **kwargs: changed)

    def select(form):
        assert not form.address_row.isHidden()
        form.find.click()
        assert form.address.text() == changed
        form.primary.click()
        return form.result()

    monkeypatch.setattr(trust_ui._Chooser, "exec", select)
    trust_ui.manage_computer(panel)
    grant = controller.active[vault]
    assert grant.identity is identity and grant.address == changed
    assert grant.delay == 2 and grant.due == 0
    assert controller.timer.isActive()
    controller.stop()
