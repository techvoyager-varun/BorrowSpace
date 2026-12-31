"""Record Borrow Space 0.6 on Windows with Qt and FFmpeg.

Run python tools/record_overview.py. Use --stills DIR for quick design checks.
Only hidden app widgets are captured. A disposable catalog uses generated data,
synthetic device labels and an in-memory peer. Verification and balancing use
the actual encrypted storage engine. The timing is illustrative.
"""

import argparse
import hashlib
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import record_virtual_drive as rv
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDoubleSpinBox,
    QLabel,
    QListWidget,
    QPushButton,
)
from record_virtual_drive import APP, MUTED, ORANGE, WHITE, box, ease, floating, image, label, point

from borrowspace import storage
from borrowspace.journal import Journal
from borrowspace.pool import dialog, mount_preferences, organize, tree
from borrowspace.pool.blocks import Drive
from borrowspace.pool.store import Pool
from borrowspace.window import Window

STORY = [
    (
        0,
        "OVERVIEW",
        ("Where is", "my file?"),
        ("One library across a laptop,", "an external drive and a", "computer on Wi-Fi."),
    ),
    (
        4,
        "DEVICE FILTER",
        ("Narrow", "the list."),
        ("Choose a device to find", "files with parts stored", "there. Search by name."),
    ),
    (
        8.5,
        "FILES",
        ("Check", "the file."),
        ("Choose Manage file, then", "Verify. Borrow Space checks", "the stored parts."),
    ),
    (
        13,
        "STORAGE",
        ("See what", "fits."),
        ("Select a location and open", "Manage storage to see its", "limit and available space."),
    ),
    (
        18,
        "BALANCE STORAGE",
        ("Make", "room."),
        ("Select the laptop and set", "a free-space target. Pick", "where parts can move."),
    ),
    (
        24.2,
        "REVIEW",
        ("Review", "the move."),
        ("Check the destination.", "New parts are verified", "before old ones go."),
    ),
    (
        29.5,
        "MOUNT SETTINGS",
        ("Keep", "one path."),
        ("Use the same folder path", "each time you mount.", "Keep the app running."),
    ),
    (
        34.4,
        "RECOVERY",
        ("Back up", "changes."),
        ("Save a fresh recovery kit.", "Keep separate copies of", "the actual files too."),
    ),
]


class MemoryPeer:
    """An isolated storage stand-in. No network, credentials or host filesystem."""

    vault_id = rv.STORAGE_ID
    free = 10**9
    closed = False

    def __init__(self):
        self.blobs = {}

    def put(self, key, length, pieces):
        assert key not in self.blobs
        self.blobs[key] = data = b"".join(pieces)
        assert len(data) == length
        return hashlib.sha256(data).hexdigest()

    def read(self, key, offset, size):
        return self.blobs[key][offset : offset + size]

    def remove(self, key, digest):
        assert hashlib.sha256(self.blobs[key]).hexdigest() == digest
        del self.blobs[key]

    def close(self):
        self.closed = True


def seed(root, folders):
    pool = Pool(root / "pool.sqlite")
    pool.add_drive(folders[0], 24_000_000)
    pool.create("Notes.txt")
    pool.write(pool.lookup("Notes.txt"), 0, b"Packing list\n" * 100)
    pool.add_drive(folders[1], 42_000_000)
    tree.mkdir(pool, "Trip")
    for name, size in [("Map.pdf", 714_000), ("Dunes.jpg", 3_140_000)]:
        pool.write(pool.create("Trip/" + name, nested=True), 0, b"x" * size)
    pool.add_wireless(MemoryPeer(), 32_000_000)
    for name, size in [("Ferry.jpg", 4_000_000), ("Bay.mp4", 30_000_000)]:
        pool.write(pool.create("Trip/" + name, nested=True), 0, b"y" * size)
    assert pool.lookup("Trip/Bay.mp4").drives == 3
    return pool


def chapter(p, t):
    for i, (start, title, headline, body) in enumerate(STORY):
        end = STORY[i + 1][0] if i + 1 < len(STORY) else OverviewFilm.duration
        x = 55 + 44 * i
        box(p, x, 810, 37, 6, 3, "#4b4e45")
        if t >= start:
            box(p, x, 810, max(3, 37 * min(1, (t - start) / (end - start))), 6, 3, ORANGE)
        if not start <= t < end:
            continue
        opacity = ease((t - start) / 0.27) if i else 1
        if i + 1 < len(STORY):
            opacity *= ease((end - t) / 0.18)
        p.save()
        try:
            p.setOpacity(opacity)
            p.translate(0, (1 - opacity) * 11)
            label(p, 54, 315, 17, title, "#ffa481", True, 1.6)
            for n, line in enumerate(headline):
                label(p, 51, 393 + n * 69, 65, line, WHITE, True, -2.5)
            for n, line in enumerate(body):
                label(p, 55, 537 + n * 35, 24, line, MUTED)
            label(p, 54, 785, 18, f"0{i + 1}   /   0{len(STORY)}", MUTED, True, 1.2)
        finally:
            p.restore()


class OverviewFilm(rv.Walkthrough):
    duration = 38.5
    cursor_fade = 36.8
    chapter = staticmethod(chapter)
    cursor_start = QPointF(1150, 375)

    def change(self, t, duration=0.16, overlay=None):
        # The review popup runs in the worker's completion callback.
        if overlay is None:
            self.wait()
        self.check(self.drive)
        widget = image(self.drive).scaled(
            int(APP.width()), int(APP.height()), Qt.IgnoreAspectRatio, Qt.SmoothTransformation
        )
        self.shots.append((t, duration, widget, overlay))

    def check(self, widget):
        assert not self.errors, self.errors
        for field in widget.findChildren(QLabel):
            if field.isVisible():
                assert not any(
                    s in field.text() for s in (self.root.name, "Users", "AppData", "Temp", "http:")
                )

    def popup(self, t, form, rect):
        self.check(form)
        assert APP.contains(rect)
        overlay = image(form).scaledToWidth(round(rect.width()), Qt.SmoothTransformation)
        self.change(t, 0.14, (rect, overlay))

    def click(self, t, widget):
        assert widget.isVisible() and widget.isEnabled(), (widget.text(), t)
        self.move(t - 0.65, t, self.pt(widget, 0.61, 0.6), True)
        widget.click()
        self.change(t + 0.07)

    def device(self, t, index):
        table = self.drive.overview.drives
        row = table.visualRect(table.model().index(index, 0))
        target = self.pt(table.viewport(), 0.21, row.center().y() / table.viewport().height())
        self.move(t - 0.68, t, target, True)
        table.selectRow(index)
        self.change(t + 0.06)

    def balance(self, form):
        area = floating(form)
        if form.windowTitle().startswith("Balance storage"):
            floor = form.findChildren(QDoubleSpinBox)[0]
            self.popup(20.35, form, area)
            self.move(20.6, 21.12, point(floor, form, area, 0.42), True)
            floor.setValue(0.018)
            self.popup(21.24, form, area)
            choices = form.findChild(QListWidget)
            rect = choices.visualItemRect(choices.item(1))
            self.move(
                21.65,
                22.25,
                point(
                    choices.viewport(),
                    form,
                    area,
                    0.023,
                    rect.center().y() / choices.viewport().height(),
                ),
                True,
            )
            choices.item(1).setCheckState(Qt.Checked)
            self.popup(22.34, form, area)
            review = next(b for b in form.findChildren(QPushButton) if b.text() == "Review")
            self.move(23.33, 23.96, point(review, form, area), True)
        else:
            assert form.windowTitle().startswith("Review balance")
            self.popup(24.15, form, area)
            self.move(24.42, 25.08, point(form, form, area, 0.4, 0.48))
            self.move(26.15, 26.82, point(form.go, form, area), True)
        form.accept()
        return QDialog.Accepted

    def preferences(self, form):
        area = floating(form)
        self.popup(31.24, form, area)
        self.move(31.52, 32.07, point(form.fixed, form, area, 0.02), True)
        form.fixed.click()
        self.popup(32.14, form, area)
        save = next(b for b in form.findChildren(QPushButton) if b.text() == "Save settings")
        self.move(33.39, 33.92, point(save, form, area), True)
        form.accept()
        return QDialog.Accepted

    def scenes(self):
        d = self.drive
        o = d.overview
        self.wait()
        assert d.pages.currentIndex() == 4
        d.tabs.button(4).clearFocus()
        self.change(0)
        self.move(1.76, 2.44, self.pt(o.bar, 0.42, 0.54))
        self.device(4.65, 2)
        assert len(o.files.model().records) == 2
        self.move(5.7, 6.34, self.pt(o.find, 0.25), True)
        for i in range(1, 4):
            o.find.setText("bay"[:i])
            self.change(6.44 + i * 0.14, 0)
        assert len(o.files.model().records) == 1 and o.files.selected().name == "Trip/Bay.mp4"
        self.move(7.15, 7.83, self.pt(o.info, 0.28, 0.55))
        self.click(9.12, o.open)
        self.click(11.1, d.check)
        assert "Verified" in d.note.text(), d.note.text()
        self.move(11.36, 12.01, self.pt(d.note, 0.32))
        self.click(13.4, d.tabs.button(4))
        self.device(14.42, 0)
        self.click(15.56, o.device)
        self.move(15.8, 16.49, self.pt(d.locations, 0.68, 0.25))
        self.click(18.22, d.tabs.button(4))
        self.move(19.61, 20.24, self.pt(o.balance), True)
        with patch.object(organize.Form, "exec", lambda form: self.balance(form)):
            o.balance.click()
            self.change(27.15)
        assert "Moved and verified" in d.note.text(), d.note.text()
        assert d.drives[0].free >= 18_000_000
        item = d.pool.lookup("Trip/Bay.mp4")
        assert d.pool.read(item, 0, item.size) == b"y" * item.size
        self.move(27.55, 28.25, self.pt(d.note, 0.32))
        self.click(29.94, d.tabs.button(3))
        self.move(30.42, 31.12, self.pt(d.mount_settings), True)
        with (
            patch.object(
                mount_preferences.MountSettings, "exec", lambda form: self.preferences(form)
            ),
            patch.object(
                mount_preferences,
                "stable_path",
                return_value=Path("C:/Example/BorrowSpace-mount/Borrow Space"),
            ),
        ):
            d.mount_settings.click()
            self.change(34.05)
        assert d.remount.mode == "fixed"
        self.click(35.05, d.tabs.button(2))
        self.move(35.95, 36.6, self.pt(d.back_up, 0.7, 0.55))
        assert not self.errors


def capture(app, root):
    folders = [root / "Laptop", root / "Travel USB"]
    for f in folders:
        f.mkdir()

    def volume(path):
        disk = next((d for d in folders if path.is_relative_to(d)), root)
        return storage.Volume(disk, disk.name, disk.name, 10**9, 10**10, "test")

    def label_for(d):
        if d.wireless:
            return "Computer · " + d.vault_id[:8]
        return ("Laptop", "Travel USB")[folders.index(d.folder)]

    with (
        patch.object(storage, "list_volumes", return_value=[]),
        patch.object(storage, "volume", volume),
        patch.object(storage, "volume_key", lambda p: volume(p).key),
        patch.object(Drive, "label", property(label_for)),
    ):
        pool = seed(root, folders)
        window = Window(Journal(root / "sessions.sqlite"), animate=False)
        window.setAttribute(Qt.WA_DontShowOnScreen)
        errors = []
        window.warn = errors.append
        with patch.object(dialog, "Pool", return_value=pool):
            drive = dialog.VirtualDrive(window)
        drive.resize(970, 688)
        floating(drive)
        film = OverviewFilm(drive)
        film.errors, film.root = errors, root
        try:
            film.scenes()
            assert film.shots == sorted(film.shots, key=lambda item: item[0])
        finally:
            drive.reject()
            app.processEvents()
            film.wait()
            window.close()
            app.processEvents()
        return film


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stills", type=Path)
    parser.add_argument("--output-dir", type=Path, default=rv.ROOT / "site/public")
    args = parser.parse_args()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    # Supersample widget text once per shot before animating the cursor.
    os.environ["QT_SCALE_FACTOR"] = "2"
    sys.addaudithook(rv.offline)
    app = QApplication([])
    for name in ("segoeui", "seguisb", "segoeuib", "seguisym", "consola"):
        font = Path(os.environ["WINDIR"]) / "Fonts" / f"{name}.ttf"
        if QFontDatabase.addApplicationFont(str(font)) < 0:
            raise SystemExit(f"Install {font.name} on Windows.")
    app.setStyle("Fusion")
    app.setPalette(QPalette(app.style().standardPalette()))
    app.setFont(QFont("Segoe UI", 10))
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        film = capture(app, folder)
        if args.stills:
            args.stills.mkdir(parents=True, exist_ok=True)
            for t in (0, 5, 8, 12, 16, 19, 23, 25, 28, 30.3, 33, 37):
                assert film.frame(t).save(str(args.stills / f"{t}.png"))
            return
        movie = folder / "overview.mp4"
        still = folder / "overview.webp"
        assert film.frame(0).save(str(still), "WEBP", 95)
        film.render(movie)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for source in (movie, still):
            (args.output_dir / source.name).write_bytes(source.read_bytes())


if __name__ == "__main__":
    main()
