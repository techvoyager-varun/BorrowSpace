"""Render the silent Open with example on Windows with Qt and FFmpeg.

Run python tools/record_open_with.py or use --stills DIR to check key frames.
The existing Overview fixture provides a disposable library and fictional devices.
Only offscreen Qt widgets are captured. No viewer, mount or server is started.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import record_overview as overview
import record_virtual_drive as rv
from PySide6.QtCore import QPointF
from PySide6.QtGui import QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication
from record_virtual_drive import MUTED, ORANGE, WHITE, box, ease, floating, label, point

from borrowspace import open_with, viewers
from borrowspace.pool import dialog

STORY = [
    (
        0,
        "VIRTUAL DRIVE",
        ("Open with", "an app."),
        ("In Files, select a PDF.", "Choose Open with…"),
    ),
    (
        3.6,
        "PDF   /   READ ONLY",
        ("Choose", "a reader."),
        ("Pick an installed app.", "You can save this choice", "for PDFs in Borrow Space."),
    ),
    (
        8.6,
        "PDF   /   READ ONLY",
        ("Unmount", "safely."),
        ("Keep Borrow Space open.", "Close the PDF in the reader,", "then choose Unmount."),
    ),
    (
        12.8,
        "VIRTUAL DRIVE",
        ("Try a", "video."),
        ("Select the MP4 and", "choose Open with…"),
    ),
    (
        15.6,
        "MP4   /   DIRECT STREAM",
        ("Pick a", "player."),
        ("Choose VLC or mpv marked", "Direct stream. The player", "gets a temporary local link."),
    ),
    (
        19.6,
        "MP4   /   DIRECT STREAM",
        ("End", "access."),
        ("Close the video in the", "player first. Then choose", "Close link in Borrow Space."),
    ),
]


def chapter(p, t):
    for i, (start, title, headline, body) in enumerate(STORY):
        end = STORY[i + 1][0] if i + 1 < len(STORY) else OpenWithFilm.duration
        x = 55 + 59 * i
        box(p, x, 810, 52, 6, 3, "#4b4e45")
        if t >= start:
            box(p, x, 810, max(3, 52 * min(1, (t - start) / (end - start))), 6, 3, ORANGE)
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


class OpenWithFilm(overview.OverviewFilm):
    duration = 24
    cursor_start = QPointF(1090, 430)
    cursor_fade = 23.2
    chapter = staticmethod(chapter)

    def select(self, t, name):
        table = self.drive.files
        index = next(i for i, file in enumerate(table.model().records) if file.name == name)
        row = table.visualRect(table.model().index(index, 0))
        assert table.viewport().rect().contains(row.center())
        target = self.pt(table.viewport(), 0.16, row.center().y() / table.viewport().height())
        self.move(t - 0.65, t, target, True)
        table.selectRow(index)
        self.change(t + 0.07)
        assert table.selected().name == name and self.drive.open_with_button.isEnabled()

    def picker(self, form, start, end, remember):
        area = floating(form)
        self.popup(start, form, area)
        apps = form.list
        row = apps.visualItemRect(apps.item(1))
        target = point(
            apps.viewport(), form, area, 0.6, row.center().y() / apps.viewport().height()
        )
        self.move(start + 0.55, start + 1.18, target, True)
        apps.setCurrentRow(1)
        self.popup(start + 1.25, form, area)
        if remember:
            self.move(start + 2.05, start + 2.7, point(form.always, form, area, 0.02), True)
            form.always.click()
            self.popup(start + 2.77, form, area)
        self.move(end - 0.7, end, point(form.open, form, area, 0.65), True)
        form.open.click()
        return form.result()

    def choose(self, start, end, options, *, remember=False):
        d = self.drive
        self.move(start - 0.75, start - 0.08, self.pt(d.open_with_button, 0.65, 0.6), True)
        with (
            patch.object(viewers, "options", return_value=options),
            patch.object(open_with, "_driver_detected", return_value=False),
            patch.object(open_with, "_windows_available", return_value=True),
            patch.object(
                open_with.AppPicker, "exec", lambda form: self.picker(form, start, end, remember)
            ),
            patch.object(open_with, "WindowsView"),
            patch.object(dialog.Access, "start"),
            patch.object(viewers, "launch") as launch,
            patch.object(viewers, "remember", wraps=viewers.remember) as save,
        ):
            d.open_with_button.click()
            self.change(end + 0.09)
            launch.assert_called_once_with(options.apps[1], d.bridge, d.mount)
            if remember:
                save.assert_called_once_with(d.parent().db, ".pdf", options.apps[1])
            else:
                save.assert_not_called()
        assert d.bridge and options.apps[1].label in d.note.text()

    def scenes(self):
        d = self.drive
        self.wait()
        d.tabs.button(0).click()
        d.tabs.button(4).clearFocus()
        self.change(0)

        self.select(2.18, "Trip/Map.pdf")
        edge = viewers.Viewer("browser", "edge", "Microsoft Edge")
        reader = viewers.Viewer("desktop", "reader", "Adobe Acrobat Reader")
        self.choose(3.6, 8.48, viewers.Options([edge, reader], None, edge), remember=True)
        assert d.mount and d.stop.text() == "Unmount"
        self.move(9.0, 9.7, self.pt(d.note, 0.37, 0.82))
        self.click(12.1, d.stop)
        assert not d.bridge and not d.mount

        self.select(13.8, "Trip/Bay.mp4")
        player = viewers.Viewer("desktop", "player", "Media Player")
        vlc = viewers.Viewer("stream", "vlc", "VLC media player")
        mpv = viewers.Viewer("stream", "mpv", "mpv")
        self.choose(15.6, 19.48, viewers.Options([mpv, vlc, player], None, player))
        assert not d.mount and d.stop.text() == "Close link"
        self.move(20, 20.7, self.pt(d.note, 0.37, 0.82))
        self.click(22.85, d.stop)
        assert not d.bridge and not d.mount and not self.errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stills", type=Path)
    parser.add_argument("--output-dir", type=Path, default=rv.ROOT / "site/public")
    args = parser.parse_args()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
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
        with patch.object(overview, "OverviewFilm", OpenWithFilm):
            film = overview.capture(app, folder)
        if args.stills:
            args.stills.mkdir(parents=True, exist_ok=True)
            for t in (0, 3, 4, 5.5, 7, 10, 12.5, 14, 16, 18, 21, 23.6):
                if not film.frame(t).save(str(args.stills / f"{t}.png")):
                    raise OSError(f"Could not save still at {t}s.")
            return
        movie = folder / "open-with.mp4"
        still = folder / "open-with.webp"
        if not film.frame(5.5).save(str(still), "WEBP", 95):
            raise OSError("Could not save the Open with poster.")
        film.render(movie)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for source in (movie, still):
            (args.output_dir / source.name).write_bytes(source.read_bytes())


if __name__ == "__main__":
    main()
