"""Render the simulated Virtual drive walkthrough using Borrow Space's Qt controls.

Run on Windows with FFmpeg on PATH. Pass --wireless-still for just the
Storage screenshot without FFmpeg. Only the hidden Qt widgets are rendered.
Drive paths, capacities, progress and file data are fictional. The example
cannot download a file, start a browser, or read the desktop.
"""

import argparse
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
)
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from borrowspace import storage
from borrowspace.journal import Journal
from borrowspace.pool import dialog
from borrowspace.pool.blocks import BLOCK, OVERHEAD, WIRELESS, Drive
from borrowspace.views import GB
from borrowspace.widgets import ASSETS
from borrowspace.window import Window

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT, FPS, DURATION = 1600, 900, 30, 21.4
APP = QRectF(454, 60, 1100, 780)
ORANGE = "#ff663b"
WHITE = "#f6f6f2"
MUTED = "#c7c9bf"
LAPTOP_LIMIT, HOST_LIMIT = 5 * GB, 16 * GB
STORAGE_ID = "a1b2c3d4" * 4
VIDEO = SimpleNamespace(
    name="Coastal walk.mp4",
    id="video",
    size=20 * GB,
    parts=math.ceil(20 * GB / BLOCK),
    drives=2,
    online=True,
)
FFMPEG = ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error"]


def offline(event, args):
    if event.startswith("socket."):
        raise RuntimeError("Network is disabled while recording the example.")


def ease(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


def font(size, bold=False, space=0):
    f = QFont("Segoe UI")
    f.setPixelSize(size)
    f.setWeight(QFont.Bold if bold else QFont.DemiBold)
    f.setLetterSpacing(QFont.AbsoluteSpacing, space)
    return f


def label(p, x, y, size, value, color=WHITE, bold=False, space=0, width=360):
    f = font(size, bold, space)
    assert QFontMetrics(f).horizontalAdvance(value) < width, (
        value,
        QFontMetrics(f).horizontalAdvance(value),
    )
    p.setPen(QColor(color))
    p.setFont(f)
    p.drawText(QPointF(x, y), value)


def box(p, x, y, w, h, r, c):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(c))
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def image(w):
    QApplication.processEvents()
    im = w.grab().toImage()
    im.setDevicePixelRatio(1)
    return im


def point(w, owner, area, x=0.5, y=0.5):
    pt = w.mapTo(owner, QPoint(round(w.width() * x), round(w.height() * y)))
    return QPointF(
        area.x() + pt.x() * area.width() / owner.width(),
        area.y() + pt.y() * area.height() / owner.height(),
    )


def floating(widget):
    widget.setAttribute(Qt.WA_DontShowOnScreen)
    widget.setAttribute(Qt.WA_ShowWithoutActivating)
    widget.show()
    QApplication.processEvents()
    area = QRectF(0, 0, widget.width() * 1.25, widget.height() * 1.25)
    area.moveCenter(APP.center())
    return area


class ExamplePool:
    """Alternate blocks between the two sample drives. Round only the on-screen meters."""

    def __init__(self, path):
        self.peers = {}
        self.folders = []
        self.ready = False

    def drives(self):
        first = (VIDEO.parts + 1) // 2
        on_laptop = min(first * BLOCK, VIDEO.size)
        sizes = [
            on_laptop + first * OVERHEAD,
            VIDEO.size - on_laptop + (VIDEO.parts - first) * OVERHEAD,
        ]
        drives = []
        for index, (folder, limit) in enumerate(self.folders):
            used = sizes[index] if self.ready else 0
            drives.append(
                SimpleNamespace(
                    id=index,
                    folder=folder,
                    online=True,
                    limit=limit,
                    used=used,
                    free=limit - used,
                    wireless=False,
                    label=str(folder),
                    vault_id="",
                )
            )
        return drives

    def items(self):
        return [VIDEO] if self.ready else []

    def pending_cleanup(self):
        return 0

    def close(self):
        pass

    def reader(self, item):
        return SimpleNamespace(read=lambda offset, length: b"", close=lambda: None)

    def affected(self, drive_id):
        return self.items()

    def add_drive(self, path, limit):
        self.folders.append((path, limit))
        return self.drives()[-1]


class ExampleLink:
    url = "mock:"

    def __init__(self, *args):
        pass

    def start(self):
        return self

    def close(self):
        pass


CAPTIONS = [
    (
        0,
        ("One video.", "Two drives."),
        ("Split a 20 GB video", "between your laptop", "and an external drive."),
    ),
    (
        2.28,
        ("Add both", "drives."),
        ("Choose one folder per drive.", "Leave a little extra room", "for encryption."),
    ),
    (
        6.07,
        ("Download", "directly."),
        ("Paste a direct HTTPS link", "and give the file a name.", "No full local copy needed."),
    ),
    (
        11.20,
        ("Open the", "whole file."),
        ("Keep both drives connected.", "Use Open in browser for", "supported videos."),
    ),
    (
        16.92,
        ("Back up", "the library."),
        (
            "The recovery kit saves keys",
            "and file locations. Keep a",
            "separate copy of your files.",
        ),
    ),
]


def base():
    back = QImage(WIDTH, HEIGHT, QImage.Format_RGB32)
    back.fill(QColor("#20221f"))
    p = QPainter(back)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    for i in range(28, 0, -1):
        box(
            p,
            APP.x() - i,
            APP.y() - i + 10,
            APP.width() + 2 * i,
            APP.height() + 2 * i,
            22 + i,
            QColor(0, 0, 0, 3),
        )
    p.drawImage(QRectF(53, 65, 52, 52), QImage(str(ASSETS / "icon.png")))
    label(p, 120, 104, 37, "Borrow Space", WHITE, True, -1.3)
    box(p, 54, 157, 225, 39, 9, "#373832")
    label(p, 69, 183, 16, "SIMULATED EXAMPLE", "#ffd3bb", True, 1.3)
    p.end()
    return back


def chapter(p, t):
    for i, (start, title, body) in enumerate(CAPTIONS):
        end = CAPTIONS[i + 1][0] if i + 1 < len(CAPTIONS) else 23
        opacity = ease((t - start) / 0.30) if i else 1
        fade_out = ease((t - end + 0.03) / 0.19)
        if opacity <= 0 or fade_out >= 1:
            continue
        p.save()
        p.setOpacity(opacity * (1 - fade_out))
        p.translate(0, (1 - opacity) * 12 - fade_out * 12)
        for j, line in enumerate(title):
            label(p, 51, 305 + j * 65, 61, line, WHITE, True, -2.3)
        for j, line in enumerate(body):
            label(p, 54, 435 + j * 34, 25, line, MUTED)
        p.restore()
    # Two illustrative quota meters, rounded for clarity.
    progress = ease(int(max(0, t - 9.92) * FPS) / 38)
    for index, (name, ts) in enumerate([("Laptop", 3.4), ("External drive", 4.94)]):
        y = 609 + index * 87
        ready = ease((t - ts) / 0.28)
        label(p, 55, y, 22, name)
        if ready:
            if t >= 9.92:
                value = f"{10 * progress:.1f} / 11 GB"
                if progress >= 1:
                    value = "10 / 11 GB"
            else:
                value = "11 GB limit"
        else:
            value = "Add folder"
        offset = QFontMetrics(font(20)).horizontalAdvance(value)
        label(p, 400 - offset, y, 20, value, "#ffab87" if ready else "#a5a79c")
        box(p, 55, y + 17, 345, 10, 5, "#41443d")
        if ready:
            box(p, 55, y + 17, 345 * ready, 10, 5, "#777b70")
        if progress > 0:
            box(p, 55, y + 17, max(4, 345 * progress * 10 / 11), 10, 5, ORANGE)
    for i, (start, _, _) in enumerate(CAPTIONS):
        end = CAPTIONS[i + 1][0] if i + 1 < len(CAPTIONS) else DURATION
        x = 55 + 70 * i
        box(p, x, 822, 62, 6, 3, "#484a42")
        if t >= start:
            box(p, x, 822, 62 * min(1, (t - start) / (end - start)), 6, 3, WHITE)


def inside(p, frame):
    _, _, app, pop = frame
    p.drawImage(APP, app)
    if pop:
        rect, dialog_image = pop
        p.fillRect(APP, QColor(17, 18, 15, 106))
        p.save()
        for i in range(15, 0, -1):
            box(
                p,
                rect.x() - i,
                rect.y() - i + 5,
                rect.width() + i * 2,
                rect.height() + i * 2,
                12 + i,
                QColor(0, 0, 0, 7),
            )
        mask = QPainterPath()
        mask.addRoundedRect(rect, 12, 12)
        p.setClipPath(mask)
        p.drawImage(rect, dialog_image)
        p.restore()


class Walkthrough:
    stem = "virtual-drive"
    duration = DURATION
    chapter = staticmethod(chapter)
    pool_type = ExamplePool
    cursor_start = QPointF(1130, 570)
    cursor_fade = 20.04

    def __init__(self, drive):
        self.drive = drive
        self.moves = []
        self.clicks = []
        self.shots = []
        self.back = base()

    def pt(self, w, x=0.5, y=0.5):
        d = self.drive
        return point(w, d, APP, x, y)

    def wait(self, panel=None):
        d = panel or self.drive
        deadline = time.monotonic() + 8
        while d.job and time.monotonic() < deadline:
            QApplication.processEvents()
            time.sleep(0.003)
        if d.job:
            raise RuntimeError("Virtual drive did not finish updating before capture.")
        QApplication.processEvents()

    def change(self, t, duration=0.16, overlay=None):
        self.wait()
        self.shots.append((t, duration, image(self.drive), overlay))

    def wireless_still(self, target):
        """Show a fictional Storage panel without a real host, invitation or network."""
        self.wait()
        d = self.drive
        d.resize(938, 656)
        d.limit.setValue(HOST_LIMIT / GB)
        local = Drive(
            "1" * 32, Path("C:/Laptop space"), LAPTOP_LIMIT, 0, LAPTOP_LIMIT, True, "local"
        )
        remote = Drive("2" * 32, None, HOST_LIMIT, 0, HOST_LIMIT, True, WIRELESS + STORAGE_ID)
        with patch.object(d.pool, "drives", return_value=[local, remote]):
            d.refresh(
                "Computer connected. Back up your updated library in Recovery.", drive_id=remote.id
            )
            self.wait()
        d.tabs.button(1).clearFocus()
        assert d.locations.selected() == remote and d.connection.isVisible()
        if not image(d).save(str(target)):
            raise OSError("Failed to render wireless-drive.png")

    def move(self, start, end, point, click=False):
        self.moves.append((start, end, point))
        if click:
            self.clicks.append(end)

    def scenes(self):
        d = self.drive
        d.limit.setValue(11)
        self.wait()
        d.tabs.button(1).clearFocus()
        self.change(0)
        self.move(1.6, 2.28, self.pt(d.limit))
        self.move(2.62, 3.28, self.pt(d.add, 0.72, 0.67), True)
        with patch.object(
            QFileDialog,
            "getExistingDirectory",
            side_effect=["C:/Laptop space", "E:/External drive"],
        ):
            d.add.click()
            self.change(3.4)
            self.move(3.47, 4.03, self.pt(d.locations, 0.23, 0.32))
            self.move(4.23, 4.83, self.pt(d.add, 0.72, 0.67), True)
            d.add.click()
            self.change(4.94)
        self.move(5.03, 5.6, self.pt(d.locations, 0.25, 0.49))
        self.move(5.73, 6.34, self.pt(d.tabs.button(0), 0.63, 0.68), True)
        d.tabs.button(0).click()
        self.change(6.43)
        self.move(6.52, 7.24, self.pt(d.download_button, 0.7, 0.68), True)
        # Real form, only a reserved dummy input. The downloader is never invoked.
        f = dialog.Download(d)
        area = floating(f)
        f.submit.clearFocus()
        self.change(7.33, 0.16, (area, image(f)))
        self.move(7.38, 7.87, point(f.link, f, area, 0.35))
        f.link.setText("https://example.invalid/sample")
        f.link.clearFocus()
        self.change(7.95, 0.04, (area, image(f)))
        self.move(7.99, 8.30, point(f.filename, f, area, 0.34))
        for i in range(1, len(VIDEO.name) + 1):
            f.filename.setText(VIDEO.name[:i])
            self.change(8.31 + i * 0.054, 0, (area, image(f)))
        assert f.submit.isEnabled()
        self.move(9.28, 9.82, point(f.submit, f, area, 0.75, 0.7), True)
        f.reject()
        d.controls.setEnabled(False)
        d.stop.setText("Stop")
        d.bar.show()
        d.bar.setRange(0, 1000)
        # Compressed animation of a simulated storage operation. No throughput claims.
        for n in range(39):
            frac = ease(n / 38)
            d.bar.setValue(int(1000 * frac))
            d.note.setText("Downloading   ·   " + dialog.amount(int(20 * GB * frac)) + " of 20 GB")
            self.change(9.92 + n / FPS, 0.12 if n == 0 else 0)
        d.pool.ready = True
        d.added(VIDEO)
        self.change(11.28, 0.15)
        self.move(10.06, 10.78, self.pt(d.bar, 0.74))
        self.move(11.35, 11.98, self.pt(d.files, 0.88, 0.21))
        self.move(12.58, 13.35, self.pt(d.browser, 0.77, 0.72), True)

        # Capture the app's own confirmation with no real browser or local bridge.
        def confirm(msg):
            area = floating(msg)
            self.change(13.45, 0.15, (area, image(msg)))
            self.move(14.39, 15.06, point(msg.button(QMessageBox.Yes), msg, area, 0.68, 0.62), True)
            msg.close()
            return QMessageBox.Yes

        with (
            patch.object(QMessageBox, "exec", confirm),
            patch.object(dialog, "Access", ExampleLink),
            patch.object(dialog.QDesktopServices, "openUrl", return_value=True),
        ):
            d.browser.click()
            self.change(15.15, 0.15)
            assert d.bridge
            self.move(15.54, 16.28, self.pt(d.stop, 0.7, 0.67), True)
            d.stop.click()
            self.change(16.37)
        self.move(16.5, 17.3, self.pt(d.tabs.button(2), 0.65, 0.68), True)
        d.tabs.button(2).click()
        self.change(17.4, 0.15)
        self.move(17.88, 18.65, self.pt(d.back_up, 0.77, 0.71))
        self.move(19.7, 20.25, self.pt(d.back_up, 1.22, 1.32))

    def cursor(self, p, t):
        position = QPointF(self.cursor_start)
        pulse = 0
        for start, end, target in sorted(self.moves, key=lambda x: x[0]):
            if t < start:
                break
            k = ease((t - start) / (end - start))
            delta = target - position
            position += delta * k + QPointF(delta.y() * 0.075, -abs(delta.x()) * 0.06) * 4 * k * (
                1 - k
            )
        p.save()
        p.setOpacity(ease((t - 1.42) / 0.28) * (1 - ease((t - self.cursor_fade) / 0.26)))
        p.translate(position)
        for ts in self.clicks:
            if 0 <= t - ts < 0.4:
                frac = (t - ts) / 0.4
                c = QColor(ORANGE)
                c.setAlphaF(0.9 * (1 - frac))
                p.setPen(QPen(c, 4))
                p.setBrush(Qt.NoBrush)
                radius = 6 + 35 * ease(frac)
                p.drawEllipse(QPointF(), radius, radius)
                pulse = math.sin(frac * math.pi)
        p.scale(1 - 0.16 * pulse, 1 - 0.16 * pulse)
        shape = QPainterPath()
        for x, y in [(0, 0), (2, 31), (10, 23), (16, 36), (23, 33), (17, 20), (28, 20)]:
            shape.lineTo(x, y)
        shape.closeSubpath()
        p.setPen(QPen(QColor("white"), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("#171813"))
        p.drawPath(shape)
        p.restore()

    def frame(self, t):
        canvas = self.back.copy()
        p = QPainter(canvas)
        try:
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            self.chapter(p, t)
            p.save()
            mask = QPainterPath()
            mask.addRoundedRect(APP, 21, 21)
            p.setClipPath(mask)
            n = max(i for i, shot in enumerate(self.shots) if shot[0] <= t)
            start, duration = self.shots[n][:2]
            if n and duration and t < start + duration:
                inside(p, self.shots[n - 1])
                p.setOpacity(ease((t - start) / duration))
            inside(p, self.shots[n])
            p.restore()
            self.cursor(p, t)
        finally:
            p.end()
        return canvas

    def render(self, movie):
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
            "-preset",
            "veryfast",
            "-crf",
            "15",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "3",
            "-movflags",
            "+faststart",
            str(movie),
        ]
        with subprocess.Popen(FFMPEG + args, stdin=subprocess.PIPE) as encoder:
            for n in range(round(self.duration * FPS)):
                frame = self.frame(n / FPS)
                encoder.stdin.write(frame.constBits())
        if encoder.returncode:
            raise SystemExit(encoder.returncode)


def animated_preview(movie, preview):
    """Compute a shared palette first so FFmpeg needn't buffer the whole film in RAM."""
    scale = "fps=10,scale=960:-1:flags=lanczos"
    palette = preview.with_suffix(".palette.png")
    source = FFMPEG + ["-protocol_whitelist", "file", "-f", "mov", "-i", str(movie)]
    subprocess.run(
        source
        + [
            "-vf",
            scale + ",palettegen",
            "-frames:v",
            "1",
            "-update",
            "1",
            str(palette),
        ],
        check=True,
    )
    subprocess.run(
        source
        + [
            "-i",
            str(palette),
            "-filter_complex_threads",
            "2",
            "-filter_complex",
            f"[0:v]{scale}[v];[v][1:v]paletteuse=dither=none:diff_mode=rectangle",
            "-loop",
            "0",
            str(preview),
        ],
        check=True,
    )


def capture(film_type, folder, *, still=None):
    if os.name != "nt":
        raise SystemExit("Render the walkthrough on Windows with Segoe UI installed.")
    app = QApplication([])
    if app.platformName() == "offscreen":
        # The Qt offscreen backend on Windows does not discover system fonts.
        fonts = Path(os.environ["WINDIR"]) / "Fonts"
        for name in ("segoeui", "seguisb", "segoeuib", "seguisym", "consola"):
            if QFontDatabase.addApplicationFont(str(fonts / f"{name}.ttf")) < 0:
                raise SystemExit(f"Missing Windows font {name}.ttf.")
    app.setStyle("Fusion")
    app.setPalette(QPalette(app.style().standardPalette()))
    app.setFont(QFont("Segoe UI", 10))
    with (
        patch.object(storage, "list_volumes", return_value=[]),
        patch.object(dialog, "Pool", film_type.pool_type),
    ):
        window = Window(Journal(folder / "journal.sqlite"), animate=False)
        window.setAttribute(Qt.WA_DontShowOnScreen)
        drive = dialog.VirtualDrive(window)
        drive.resize(880, 624)
        floating(drive)
        film = film_type(drive)
        try:
            if still is not None:
                film.wireless_still(still)
                return
            film.scenes()
            film.wait()
            assert drive.pages.currentIndex() == 2 and not drive.bridge
            assert film.shots == sorted(film.shots, key=lambda item: item[0])
        finally:
            drive.reject()
            window.close()
            app.processEvents()
        film.render(folder / f"{film.stem}.mp4")


def main(film_type=Walkthrough, description=__doc__):
    sys.addaudithook(offline)
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Write all outputs here instead of the repository media paths",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--gif-from", type=Path, metavar="MP4", help="Only make the GIF using an existing local MP4"
    )
    if film_type is Walkthrough:
        mode.add_argument(
            "--wireless-still", action="store_true", help="Only render wireless-drive.png"
        )
    args = parser.parse_args()
    images = args.output_dir or ROOT / "docs/images"
    movies = args.output_dir or ROOT / "site/public"
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        if getattr(args, "wireless_still", False):
            still = folder / "wireless-drive.png"
            capture(film_type, folder, still=still)
            (images / still.name).write_bytes(still.read_bytes())
            return
        if args.gif_from:
            movie = args.gif_from.resolve()
            if not movie.is_file() or movie.suffix.lower() != ".mp4":
                parser.error("--gif-from requires a local MP4 file.")
        else:
            capture(film_type, folder)
            movie = folder / f"{film_type.stem}.mp4"
        preview = folder / f"{film_type.stem}.gif"
        animated_preview(movie, preview)
        # Finish encoding before replacing any tracked media.
        if not args.gif_from:
            (movies / movie.name).write_bytes(movie.read_bytes())
        (images / preview.name).write_bytes(preview.read_bytes())


if __name__ == "__main__":
    main()
