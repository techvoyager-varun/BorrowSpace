"""Discovery tests use isolated loopback listeners and generated public certificates."""

import socket
import time
from contextlib import ExitStack, closing

import pytest

from borrowspace.wireless import nearby
from borrowspace.wireless.peer import Host, Peer, PoolPeer, _parse

ADAPTER = nearby.Adapter("127.0.0.1", 8, loopback=True)


def wait_for(condition, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.02)
    pytest.fail("Timed out waiting for nearby connection")


@pytest.fixture
def handoff(tmp_path, monkeypatch):
    with ExitStack() as stack:
        host = stack.enter_context(closing(Host(tmp_path, ADAPTER.address, loopback=True).start()))
        # Inject the advertisement into the parser so CI never relies on multicast routing.
        packets = []
        monkeypatch.setattr(socket.socket, "sendto", lambda s, data, address: packets.append(data))
        offer = stack.enter_context(closing(nearby.Offer(host, ADAPTER).start()))
        wait_for(lambda: packets)
        assert offer.packet == packets[0]
        roster = nearby.Roster(ADAPTER, False)
        roster.record(offer.packet, ADAPTER.address, time.monotonic())
        (entry,) = roster.poll()
        assert entry.port == offer.port and entry.label == offer.label
        address, _, pin, token = _parse(host.invite, True)
        assert address == ADAPTER.address
        assert bytes.fromhex(host.vault_id) not in offer.packet
        assert pin not in offer.packet and token not in offer.packet
        assert host.invite.encode() not in offer.packet
        assert len(offer.packet) == nearby._PACKET.size
        request = stack.enter_context(closing(nearby.Request(ADAPTER, entry).start()))
        wait_for(lambda: request.approval.code and offer.approval and offer.approval.code)
        assert request.approval.code == offer.approval.code
        assert len(request.approval.code.split()) == 8
        yield host, offer, request


@pytest.mark.parametrize("peer_type", [Peer, PoolPeer])
def test_only_both_approvals_release_working_invitation(handoff, peer_type):
    host, offer, request = handoff
    assert not request.invite
    assert not offer.approval.confirm("wrong")
    assert offer.approval.confirm(offer.approval.code)
    assert not request.done.wait(0.2)
    assert not request.invite
    assert request.approval.confirm(request.approval.code)
    assert request.done.wait(5) and request.invite == host.invite
    assert offer.stopped.wait(5)
    with closing(peer_type.connect(request.invite, loopback=True)) as peer:
        assert peer.vault_id == host.vault_id and not host.invite


@pytest.mark.parametrize("stop", ["deny", "share", "request"])
def test_abort_never_sends_a_code(handoff, stop):
    host, offer, request = handoff
    if stop == "request":
        offer.approval.confirm(offer.approval.code)
        request.close()
    else:
        request.approval.confirm(request.approval.code)
        if stop == "deny":
            offer.approval.close()
        else:
            host.close()
            offer.approval.confirm(offer.approval.code)
    assert request.done.wait(5)
    assert not request.invite
    if stop != "share":
        assert host.status == "Waiting" and host.invite


def test_picker_rejects_other_links_and_limits_entries(monkeypatch):
    roster = nearby.Roster(nearby.Adapter("192.168.1.8", 24), False)

    def packet(tag, kind=0, port=12345):
        return nearby._PACKET.pack(nearby._MAGIC, tag.to_bytes(8, "big"), kind, port)

    for addr in (
        "0.0.0.0",
        "127.0.0.1",
        "8.8.8.8",
        "10.0.0.1",
        "192.168.1.0",
        "192.168.1.8",
        "192.168.1.255",
        "192.168.5.1",
    ):
        roster.record(packet(1), addr, 0)
    for data in (b"", packet(1, 1), packet(2, 0, 443), packet(3) + b"more", packet(4)[:-1]):
        roster.record(data, "192.168.1.5", 0)
    assert not roster.entries
    for i in range(100):
        roster.record(packet(i), "192.168.1.5", 0)
    assert len(roster.entries) == nearby._MAX_ROWS
    monkeypatch.setattr(nearby.time, "monotonic", lambda: 10)
    assert not roster.poll()


def test_trusted_addresses_are_only_hints():
    roster = nearby.Roster(nearby.Adapter("10.1.1.3", 24), True)
    for kind, port in ((1, 12345), (0, nearby.PORT), (1, nearby.PORT)):
        roster.record(
            nearby._PACKET.pack(nearby._MAGIC, b"testonly", kind, port),
            "10.1.1.2",
            time.monotonic(),
        )
    (item,) = roster.poll()
    assert item.trusted and item.port == nearby.PORT
    with pytest.raises(ValueError):
        nearby.Request(roster.adapter, item)


def test_discovery_expires_without_closing_manual_invitation(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(socket.socket, "sendto", lambda s, data, addr: sent.append(data))
    monkeypatch.setattr(nearby, "_LIFETIME", 0)
    with closing(Host(tmp_path, ADAPTER.address, loopback=True).start()) as host:
        with closing(nearby.Offer(host, ADAPTER).start()) as offer:
            assert offer.stopped.wait(3)
            assert not sent and host.invite
            with closing(Peer.connect(host.invite, loopback=True)) as peer:
                assert peer.vault_id == host.vault_id
