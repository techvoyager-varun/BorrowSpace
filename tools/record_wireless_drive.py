"""Render the simulated two-computer Virtual drive walkthrough on Windows.

Run python tools/record_wireless_drive.py with FFmpeg on PATH.
Only hidden Qt widgets, sample paths and fictional credentials appear.
No drives, real adapters, browser, network service or desktop are captured.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import record_virtual_drive as rv
from PySide6.QtCore import QPointF
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QFileDialog, QMessageBox
from record_virtual_drive import (
    APP,
    FPS,
    GB,
    MUTED,
    ORANGE,
    VIDEO,
    WHITE,
    box,
    ease,
    floating,
    font,
    image,
    label,
    point,
)

from borrowspace.pool import dialog
from borrowspace.pool.blocks import BLOCK, OVERHEAD, WIRELESS, Drive
from borrowspace.wireless import dialog as wireless

DURATION = 37.2
START, STEPS = 24.2, 50
VAULT = rv.STORAGE_ID
HOST_CODE = "BS1." + ".".join(["•" * 12] * 6)
URL = "https://example.invalid/coastal-walk.mp4"
LOCAL, REMOTE = rv.LAPTOP_LIMIT, rv.HOST_LIMIT
LOCAL_PARTS = LOCAL // (BLOCK + OVERHEAD)
LOCAL_USED = LOCAL_PARTS * (BLOCK + OVERHEAD)
REMOTE_USED = VIDEO.size + VIDEO.parts * OVERHEAD - LOCAL_USED
assert LOCAL_USED <= LOCAL and REMOTE_USED < REMOTE
assert VIDEO.size == 20 * GB

STORY = [
    (
        0,
        ("Two PCs.", "One file."),
        ("Store a 20 GB video across", "two computers on the", "same private Wi-Fi."),
    ),
    (
        2.7,
        ("Share", "16 GB."),
        ("Open Wireless on the host.", "Choose Share space and", "pick a private folder."),
    ),
    (
        5.9,
        ("Private", "invitation."),
        ("Send the one-use code", "only to your laptop. Keep", "both computers awake."),
    ),
    (
        9.1,
        ("Add local", "storage."),
        ("On the laptop, open Virtual", "drive → Storage. Set 5 GB", "and choose Add folder."),
    ),
    (
        12.6,
        ("Connect", "the host."),
        ("Set 16 GB, choose Add", "computer and paste the", "private invitation."),
    ),
    (
        17.7,
        ("Leave", "headroom."),
        ("The two limits total 21 GB.", "A 20 GB file needs extra", "room for encryption."),
    ),
    (
        20.7,
        ("Download", "to both."),
        ("Enter a direct HTTPS link", "and a file name. The laptop", "encrypts each part."),
    ),
    (
        26.0,
        ("Open the", "video."),
        ("Select Open in browser", "for a supported video.", "Keep both apps connected."),
    ),
    (
        30.2,
        ("Close", "the link."),
        ("End access when done.", "Your browser may keep", "history or cached data."),
    ),
    (
        33.4,
        ("Keep a", "backup."),
        ("Back up the library and", "the file separately. Use a", "fresh code to reconnect."),
    ),
]


def chapter(p, t):
    for i, (start, title, lines) in enumerate(STORY):
        end = STORY[i + 1][0] if i + 1 < len(STORY) else DURATION + 0.5
        fade = ease((t - start) / 0.30) if i else 1
        leave = ease((t - end + 0.12) / 0.18)
        if fade <= 0 or leave >= 1:
            continue
        p.save()
        try:
            p.setOpacity(fade * (1 - leave))
            p.translate(0, (1 - fade) * 12 - leave * 12)
            label(p, 55, 237, 16, "HOST COMPUTER" if i < 3 else "LAPTOP", "#ffab87", True, 1.4)
            for j, line in enumerate(title):
                label(p, 51, 306 + j * 64, 61, line, WHITE, True, -2.3)
            for j, line in enumerate(lines):
                label(p, 54, 432 + j * 34, 25, line, MUTED)
        finally:
            p.restore()
    progress = ease(max(0, round((t - START) * FPS)) / STEPS)
    # The real round-robin reaches the laptop quota after about 10 GB transferred.
    written = min(5.0, 10.0 * progress)
    for k, (name, limit, used, ts) in enumerate(
        [
            ("Laptop", 5, written, 11.95),
            ("Wi-Fi host", 16, 20 * progress - written, 17.65),
        ]
    ):
        y = 586 + k * 88
        ready = ease((t - ts) / 0.3)
        label(p, 55, y, 22, name)
        if progress > 0:
            value = f"{used:.1f} / {limit} GB" if progress < 1 else f"≈ {used:.0f} / {limit} GB"
        else:
            value = f"{limit} GB limit"
        width = QFontMetrics(font(20)).horizontalAdvance(value)
        label(p, 400 - width, y, 20, value, "#ffab87" if ready else "#c7c9bf")
        box(p, 55, y + 17, 345, 10, 5, "#41443d")
        if ready:
            box(p, 55, y + 17, max(3, ready * 345), 10, 5, "#777b70")
        if used:
            box(p, 55, y + 17, max(4, used / limit * 345), 10, 5, ORANGE)
    label(p, 55, 773, 17, "Fictional data · Time compressed", "#b5b9ad")
    for i, (start, _, _) in enumerate(STORY):
        end = STORY[i + 1][0] if i + 1 < len(STORY) else DURATION
        x = 55 + 35 * i
        box(p, x, 822, 30, 6, 3, "#484a42")
        if t > start:
            box(p, x, 822, max(2, 30 * min(1, (t - start) / (end - start))), 6, 3, WHITE)


class PreviewPool(rv.ExamplePool):
    paired = False

    def drives(self):
        records = []
        if self.folders:
            used = LOCAL_USED if self.ready else 0
            records.append(
                Drive("1" * 32, Path("C:/Laptop space"), LOCAL, used, LOCAL - used, True, "example")
            )
        if self.paired:
            used = REMOTE_USED if self.ready else 0
            records.append(
                Drive("2" * 32, None, REMOTE, used, REMOTE - used, True, WIRELESS + VAULT)
            )
        return records

    def add_wireless(self, peer, limit):
        assert peer.vault_id == VAULT and limit == REMOTE
        self.paired = True
        return self.drives()[-1]


class WirelessWalkthrough(rv.Walkthrough):
    stem = "wireless-drive"
    duration = DURATION
    chapter = staticmethod(chapter)
    pool_type = PreviewPool
    cursor_start = QPointF(1040, 566)
    cursor_fade = 35.8

    def scenes(self):
        self.wait()
        with patch.object(wireless, "interfaces", return_value={"192.168.1.20": "Home Wi-Fi"}):
            host = wireless.Wireless(self.drive.parent())
            host.resize(880, 624)
            floating(host)
            try:
                self.share_space(host)
            finally:
                host.reject()
        self.join_and_download()

    def share_space(self, host):
        def hp(w, x=0.5, y=0.5):
            return point(w, host, APP, x, y)

        host.network.clearFocus()
        self.shots.append((0, 0, image(host), None))
        self.move(1.6, 2.45, hp(host.limit, 0.62))
        host.limit.setValue(16)
        self.shots.append((2.78, 0.12, image(host), None))
        self.move(3.75, 5.1, hp(host.share, 0.63, 0.64), True)
        fake = SimpleNamespace(
            status="Waiting", invite=HOST_CODE, vault_id=VAULT, close=lambda: None
        )
        fake.start = lambda: fake
        with (
            patch.object(QFileDialog, "getExistingDirectory", return_value="D:/Shared space"),
            patch.object(wireless, "Host", return_value=fake),
        ):
            host.share.click()
            self.wait(host)
        assert host.host and host.pages.currentIndex() == 1
        self.shots.append((5.23, 0.22, image(host), None))
        self.move(5.75, 6.75, hp(host.invite, 0.44, 0.56))
        host.invite.selectAll()
        self.shots.append((6.9, 0.12, image(host), None))
        self.move(7.6, 8.63, hp(host.invite, 0.74, 0.91))

    def join_and_download(self):
        d = self.drive
        d.tabs.button(1).clearFocus()
        self.change(9.1, 0.3)
        self.move(9.43, 10.16, self.pt(d.limit, 0.65))
        d.limit.setValue(5)
        self.change(10.22, 0.12)
        self.move(10.62, 11.84, self.pt(d.add, 0.69, 0.69), True)
        with patch.object(QFileDialog, "getExistingDirectory", return_value="C:/Laptop space"):
            d.add.click()
            self.change(11.95)
        self.move(12.25, 12.98, self.pt(d.limit, 0.69))
        d.limit.setValue(16)
        self.change(13.04, 0.13)
        self.move(13.46, 14.37, self.pt(d.computer, 0.73, 0.59), True)

        def invite(form):
            area = floating(form)
            self.change(14.47, 0.17, (area, image(form)))
            self.move(14.78, 15.45, point(form.code, form, area, 0.31))
            form.code.setText("Fictional invitation")
            form.code.clearFocus()
            self.change(15.62, 0.08, (area, image(form)))
            self.move(16.52, 17.48, point(form.submit, form, area, 0.76, 0.64), True)
            form.hide()
            return dialog.QDialog.Accepted

        peer = SimpleNamespace(vault_id=VAULT, close=lambda: None)
        with (
            patch.object(dialog.Invitation, "exec", invite),
            patch.object(dialog, "_connect", return_value=peer),
        ):
            d.computer.click()
            self.change(17.65)
            assert d.locations.selected().wireless
        self.move(17.95, 18.8, self.pt(d.locations, 0.75, 0.45))
        self.move(19.38, 20.22, self.pt(d.tabs.button(0), 0.67, 0.61), True)
        d.tabs.button(0).click()
        self.change(20.32)
        self.move(20.43, 21.3, self.pt(d.download_button, 0.73, 0.7), True)
        form = dialog.Download(d)
        area = floating(form)
        self.change(21.4, 0.16, (area, image(form)))
        self.move(21.5, 21.95, point(form.link, form, area, 0.36))
        form.link.setText(URL)
        form.link.clearFocus()
        self.change(22.04, 0.08, (area, image(form)))
        self.move(22.14, 22.58, point(form.filename, form, area, 0.37))
        for i in range(1, len(VIDEO.name) + 1):
            form.filename.setText(VIDEO.name[:i])
            self.change(22.64 + i * 0.047, 0, (area, image(form)))
        assert form.submit.isEnabled()
        self.move(23.53, 24.06, point(form.submit, form, area, 0.76, 0.66), True)
        form.reject()
        d.controls.setEnabled(False)
        d.stop.setText("Stop")
        d.bar.show()
        d.bar.setRange(0, 1000)
        for n in range(STEPS + 1):
            frac = ease(n / STEPS)
            d.bar.setValue(int(1000 * frac))
            d.note.setText(
                "Downloading   ·   " + dialog.amount(int(VIDEO.size * frac)) + " of 20 GB"
            )
            self.change(START + n / FPS, 0.13 if not n else 0)
        self.move(24.33, 25.34, self.pt(d.bar, 0.78))
        d.pool.ready = True
        d.added(VIDEO)
        self.change(25.98, 0.14)
        assert d.files.selected().drives == 2
        self.move(26.08, 26.86, self.pt(d.files, 0.87, 0.23))
        self.move(27.0, 27.95, self.pt(d.browser, 0.72, 0.71), True)

        def confirm(msg):
            area = floating(msg)
            self.change(28.05, 0.15, (area, image(msg)))
            self.move(28.86, 29.85, point(msg.button(QMessageBox.Yes), msg, area, 0.69, 0.68), True)
            msg.close()
            return QMessageBox.Yes

        with (
            patch.object(QMessageBox, "exec", confirm),
            patch.object(dialog, "Access", rv.ExampleLink),
            patch.object(dialog.QDesktopServices, "openUrl", return_value=True),
        ):
            d.browser.click()
            self.change(29.95, 0.16)
            assert d.bridge
            self.move(30.36, 31.75, self.pt(d.stop, 0.72, 0.64), True)
            d.stop.click()
            self.change(31.87)
        self.move(32.4, 33.48, self.pt(d.tabs.button(2), 0.62, 0.66), True)
        d.tabs.button(2).click()
        self.change(33.59, 0.16)
        self.move(34.0, 34.78, self.pt(d.back_up, 0.79, 0.69))
        self.move(35.37, 35.98, self.pt(d.back_up, 1.27, 1.32))


if __name__ == "__main__":
    rv.main(WirelessWalkthrough, __doc__)
