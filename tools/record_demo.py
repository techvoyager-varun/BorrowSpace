"""Render the built-in simulation using real Qt widgets, fictional drives and FFmpeg.

Run on Windows with the usual Qt platform plugin. The window is never shown.
The wireless example uses loopback and generated files in a temporary folder.
No desktop pixels, microphone, user profile, network settings or personal files are captured.
"""

import os
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QPushButton

from borrowspace import APP_NAME, storage
from borrowspace.journal import Journal, Move, Session
from borrowspace.views import GB, MoveTable
from borrowspace.window import Window
from borrowspace.wireless.dialog import Wireless
from borrowspace.wireless.peer import Host, Peer

ROOT = Path(__file__).resolve().parents[1]
MOVIE = ROOT / "site/public/demo.mp4"
PREVIEW = ROOT / "docs/images/walkthrough.gif"
ASSETS = ROOT / "src/borrowspace/assets"
FPS = 24
WIDTH, HEIGHT = 1440, 1080
APP = QRectF(55, 104, 1330, 928)
ORANGE = "#ff592b"
INK = "#1a1b18"


def font(px, weight=QFont.DemiBold):
    style = QFont("Segoe UI")
    style.setPixelSize(px)
    style.setWeight(weight)
    return style


def render_header():
    """Use the desktop app's own brand assets for the repository header."""
    image = QImage(1960, 432, QImage.Format_RGB32)
    image.fill(QColor("#f6f5ef"))
    painter = QPainter(image)
    painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    painter.drawImage(QRectF(96, 103, 130, 130), QImage(str(ASSETS / "icon.png")))
    title = font(112, QFont.Bold)
    title.setLetterSpacing(QFont.AbsoluteSpacing, -5)
    painter.setFont(title)
    painter.setPen(QColor(INK))
    painter.drawText(QPointF(258, 205), APP_NAME)
    painter.setFont(font(46, QFont.DemiBold))
    painter.drawText(QPointF(96, 314), "Make room for an update. Get your files back.")
    painter.drawImage(QRectF(1360, -8, 534, 463), QImage(str(ASSETS / "stack.png")))
    painter.end()
    if not image.save(str(PREVIEW.with_name("header.png"))):
        raise OSError("Failed to save header")


def render_working_copy():
    """Show a sorted selection using invented filenames and disconnected data."""
    fixtures = [
        ("Events/Poster.pdf", 3, "D"),
        ("School/Poster.pdf", 8, "E"),
        ("Summer/Trip.mp4", 2400, "D"),
        ("School/Photos/Class.jpg", 6, "E"),
        ("Events/Budget.xlsx", 1, "D"),
    ]
    moves = tuple(
        Move(
            str(Path("C:/Projects") / name),
            str(Path(f"{drive}:/BorrowSpace-example/{i:05}") / Path(name).name),
            drive,
            f"{drive}:/",
            size * 10**6,
            0,
            "demo",
            "sample",
            "parked",
        )
        for i, (name, size, drive) in enumerate(fixtures)
    )
    job = Session("example", 0, "C:/Projects", "C", "C:/", 30 * GB, moves, phase="parked")
    disk = storage.Volume(Path("C:/"), "C", "Laptop", 30 * GB, 128 * GB, "NTFS")
    with (
        tempfile.TemporaryDirectory() as directory,
        patch.object(storage, "list_volumes", return_value=[]),
        patch.object(storage, "volume", return_value=disk),
    ):
        window = Window(Journal(Path(directory) / "example.sqlite"), animate=False)
        window.resize(1080, 744)
        window.session(job)
        window.ensurePolished()
        window.grab()
        table = window.current.findChild(MoveTable)
        table.selectRow(table.entries.rows.index(1))
        QApplication.processEvents()
        if not window.grab().save(str(PREVIEW.with_name("working-copy.png"))):
            raise OSError("Failed to save working copy illustration.")
        window.close()


def still(window, filename):
    window.ensurePolished()
    QApplication.processEvents()
    if not window.grab().save(str(PREVIEW.with_name(filename))):
        raise OSError(f"Failed to render {filename}")


def render_examples(drives):
    system = storage.Volume(Path("C:/"), "C", "Laptop", 6 * GB, 128 * GB, "NTFS")
    volumes = {v.key: v for v in [system, *drives]}
    with (
        tempfile.TemporaryDirectory() as scratch,
        patch.object(storage, "volume", side_effect=lambda path: volumes[path.drive[0]]),
        patch.object(storage, "validate_path"),
    ):
        window = Window(Journal(Path(scratch) / "example.sqlite"), animate=False)
        window.resize(1040, 740)
        window.folder = Path("C:/Media/Film projects")
        window.source_key = system.key
        window.space = 24
        window.selected = {v.key: v.root for v in drives}
        with patch.object(Path, "is_dir", return_value=True):
            window.home()
        still(window, "make-space.png")
        window.start_demo()
        still(window, "sample-move.png")
        window.close()


def cursor(p, x, y, click):
    p.save()
    p.translate(x, y)
    if click:
        halo = QColor(ORANGE)
        halo.setAlphaF(0.85 * (1 - click))
        p.setPen(QPen(halo, 4))
        p.setBrush(Qt.NoBrush)
        radius = 8 + click * 35
        p.drawEllipse(QPointF(), radius, radius)
    shape = QPainterPath()
    for x, y in [(0, 0), (1, 31), (9, 23), (15, 36), (22, 32), (16, 20), (28, 20)]:
        shape.lineTo(x, y)
    shape.closeSubpath()
    p.setPen(QPen(QColor("#ffffff"), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor("#161714"))
    p.drawPath(shape)
    p.restore()


def backdrop():
    image = QImage(WIDTH, HEIGHT, QImage.Format_RGB32)
    image.fill(QColor("#e9e9e1"))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(23, 26, 17, 3))
    for spread in range(1, 24):
        p.drawRoundedRect(
            APP.adjusted(-spread, 10 - spread, spread, 10 + spread), 20 + spread, 20 + spread
        )
    p.end()
    return image


class Film:
    def __init__(self, window, pipe):
        self.window = window
        self.pipe = pipe
        self.background = backdrop()
        self.pos = QPointF(730, 480)
        self.capture()

    def capture(self):
        self.image = self.window.grab().toImage()
        self.image.setDevicePixelRatio(1)

    def draw(self, click=None):
        out = self.background.copy()
        p = QPainter(out)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(INK))
        p.drawRoundedRect(QRectF(55, 32, 74, 46), 23, 23)
        p.setFont(font(23, QFont.Bold))
        p.setPen(QColor("white"))
        p.drawText(QRectF(55, 31, 74, 46), Qt.AlignCenter, f"{self.step:02}")
        p.setPen(QColor(INK))
        p.setFont(font(32, QFont.Bold))
        p.drawText(QPointF(151, 66), self.title)
        p.setPen(Qt.NoPen)
        for i in range(7):
            p.setBrush(QColor(ORANGE if i < self.step else "#c6c8bf"))
            p.drawRoundedRect(QRectF(1113 + i * 40, 51, 32, 8), 4, 4)
        frame = QPainterPath()
        frame.addRoundedRect(APP, 20, 20)
        p.setClipPath(frame)
        p.drawImage(APP, self.image)
        cursor(p, self.pos.x(), self.pos.y(), click)
        p.end()
        self.pipe.write(out.constBits())

    def scene(self, n, title):
        self.step, self.title = n, title
        self.capture()

    def hold(self, seconds):
        for _ in range(round(seconds * FPS)):
            self.draw()

    def point(self, widget, point=None):
        pt = widget.mapTo(self.window, point or widget.rect().center())
        return QPointF(
            APP.x() + pt.x() * APP.width() / self.window.width(),
            APP.y() + pt.y() * APP.height() / self.window.height(),
        )

    def move(self, target, seconds):
        start = self.pos
        count = round(seconds * FPS)
        for i in range(1, count + 1):
            t = i / count
            ease = t * t * (3 - 2 * t)
            self.pos = start + (target - start) * ease + QPointF(22, -24) * 4 * t * (1 - t)
            self.draw()

    def press(self, label, seconds=0.85):
        widget = next(b for b in self.window.current.findChildren(QPushButton) if b.text() == label)
        self.click(widget, seconds)

    def click(self, widget, seconds):
        self.move(self.point(widget), seconds)
        self.hold(0.24)
        widget.setDown(True)
        self.capture()
        for j in range(7):
            self.draw((j + 1) / 7)
        widget.setDown(False)
        widget.click()

    def simulate(self):
        timer = next(
            t for t in self.window.findChildren(QTimer) if t.isActive() and t.interval() == 40
        )
        timer.stop()
        for _ in range(25):
            timer.timeout.emit()
            self.capture()
            self.draw()

    def record(self):
        self.scene(1, "Try the sample without touching your files")
        self.hold(1.05)
        self.press("Try a sample")
        self.scene(2, "Review six files across two drives")
        self.hold(0.65)
        table = self.window.current.findChild(MoveTable)
        self.move(self.point(table.viewport(), QPoint(215, 64)), 0.8)
        self.hold(0.55)
        self.press("Simulate move", 1.0)
        self.simulate()
        self.scene(3, "Select a file to see both locations")
        self.hold(0.65)
        table = self.window.current.findChild(MoveTable)
        self.move(self.point(table.viewport(), QPoint(154, 19)), 0.9)
        table.selectRow(0)
        self.capture()
        for i in range(8):
            self.draw((i + 1) / 8)
        self.hold(0.8)
        self.scene(4, "Restore the files to their original folders")
        self.press("Simulate restore", 1.05)
        self.simulate()
        self.hold(1.8)
        wireless = next(b for b in self.window.findChildren(QPushButton) if b.text() == "Wireless")
        self.move(self.point(wireless), 0.75)
        for i in range(7):
            self.draw((i + 1) / 7)
        with (
            tempfile.TemporaryDirectory() as scratch,
            patch(
                "borrowspace.wireless.dialog.interfaces", return_value={"192.168.1.5": "Home Wi-Fi"}
            ),
        ):
            self.wireless(Path(scratch).resolve())

    def wireless(self, folder):
        # Never display a real invitation, local path, adapter or device capacity.
        dialog = Wireless(self.window)
        self.window = dialog
        still(dialog, "wireless.png")
        self.scene(5, "Pair two computers on your private Wi-Fi")
        self.move(self.point(dialog.share), 0.8)
        self.hold(0.6)
        self.move(self.point(dialog.code), 0.85)
        self.hold(0.65)
        host = Host(folder, "127.0.0.1", loopback=True, limit=10 * GB).start()
        try:
            peer = Peer.connect(host.invite, loopback=True)
            dialog.connected(peer)
            notes = (
                b"Coastal walk  /  Saturday\n\n"
                b"08:30    Meet at the station\n"
                b"09:00    Take the bus to Harbor Road\n"
                b"10:15    Walk to the lighthouse\n"
                b"12:30    Picnic at the cove\n\n"
                b"Pack water, a jacket and the trail map."
            )
            for name in ("Trail map.pdf", "Lighthouse.jpg", "Route.gpx", "Trip notes.txt"):
                file = folder / name
                file.write_bytes(notes if name.endswith(".txt") else bytes(2**20))
                dialog.library.store(peer, file)
            dialog.refresh("Back up your keys before freeing space on this computer.")
            row = next(i for i, item in enumerate(dialog.items) if item.name == "Trip notes.txt")
            dialog.table.selectRow(row)
            dialog.detail.setText("Coastal walk / Trip notes.txt")
            dialog.summary.setText("4 files  ·  10 GB available")
            self.scene(6, "Select a stored file on the connected computer")
            cell = dialog.table.visualItemRect(dialog.table.item(row, 0))
            self.move(self.point(dialog.table.viewport(), cell.center()), 0.8)
            self.hold(0.8)
            self.click(dialog.open_button, 0.9)
            deadline = time.monotonic() + 10
            while dialog.job is not None and time.monotonic() < deadline:
                QApplication.processEvents()
                time.sleep(0.005)
            if dialog.job is not None or dialog.body.toPlainText() != notes.decode():
                raise RuntimeError("Wireless demo could not verify the stored notes.")
            still(dialog, "wireless-read.png")
            self.scene(7, "Read it without restoring the file")
            self.move(self.point(dialog.body, QPoint(390, 188)), 0.9)
            self.hold(2.2)
            dialog.close_file()
        finally:
            dialog.reject()
            host.close()


def main():
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and os.name == "nt":
        raise SystemExit("Use Qt's Windows platform for system fonts.")
    app = QApplication([])
    app.setStyle("Fusion")
    render_header()
    if os.name == "nt":
        app.setFont(QFont("Segoe UI", 10))
        render_working_copy()
    drives = [
        storage.Volume(Path(letter + ":/"), letter, name, space * GB, 128 * GB, "NTFS")
        for letter, name, space in [("D", "Travel SSD", 14), ("E", "USB drive", 13)]
    ]
    with (
        tempfile.TemporaryDirectory() as scratch,
        patch.object(storage, "list_volumes", return_value=drives),
    ):
        if os.name == "nt":
            render_examples(drives)
        w = Window(Journal(Path(scratch) / "demo.sqlite"))
        w.resize(1064, 742)
        w.ensurePolished()
        app.processEvents()
        w.grab()
        film = Path(scratch) / "demo.mp4"
        preview = Path(scratch) / "walkthrough.gif"
        ffmpeg = ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error"]
        args = [
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgra",
            "-s",
            f"{WIDTH}x{HEIGHT}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "2",
            "-movflags",
            "+faststart",
            str(film),
        ]
        with subprocess.Popen(ffmpeg + args, stdin=subprocess.PIPE) as encoder:
            Film(w, encoder.stdin).record()
        if encoder.returncode:
            raise SystemExit(encoder.returncode)
        assert not w.db.get() and not w.db.history()
        w.close()
        filters = "fps=10,scale=936:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
        subprocess.run(
            ffmpeg
            + [
                "-i",
                str(film),
                "-filter_complex_threads",
                "2",
                "-filter_complex",
                filters,
                "-loop",
                "0",
                str(preview),
            ],
            check=True,
        )
        MOVIE.write_bytes(film.read_bytes())
        PREVIEW.write_bytes(preview.read_bytes())


if __name__ == "__main__":
    main()
