"""Borrow Space native desktop workflow."""

import os
import sqlite3
import sys
import threading
from collections import Counter, deque
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QThread, QTimer, Slot
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QGraphicsOpacityEffect,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__, storage
from .engine import RESERVE, Engine, preview
from .transfer import Halt
from .views import GB, MoveTable, meter, sample
from .widgets import ASSETS, STYLE, FolderBox, amount, box, button, line, row, text


class Gigabytes(QDoubleSpinBox):
    def textFromValue(self, value):
        raw = super().textFromValue(value)
        sep = self.locale().decimalPoint()
        return raw.rstrip(self.locale().zeroDigit()).removesuffix(sep) if sep in raw else raw


class Worker(QThread):
    def __init__(self, work):
        super().__init__()
        self.stop = threading.Event()
        self.work = work
        self.result = self.error = None
        # A producer may finish thousands of tiny files between UI frames.
        # append and popleft are thread-safe, and no Qt signal is queued per file.
        self._latest = deque(maxlen=1)

    def take_progress(self):
        try:
            return self._latest.popleft()
        except IndexError:
            return None

    def run(self):
        try:
            self.result = self.work(self.stop.is_set, self._latest.append)
        except Exception as exc:
            self.error = exc


def picture(w):
    view = QLabel()
    view.setAlignment(Qt.AlignCenter)
    view.setPixmap(QPixmap(str(ASSETS / "stack.png")).scaledToWidth(w * 2, Qt.SmoothTransformation))
    px = view.pixmap()
    px.setDevicePixelRatio(2)
    view.setPixmap(px)
    view.setFixedHeight(round(w * 455 / 525))
    return view


def short(s, n=38):
    return s if len(s) <= n else s[:10] + "…" + s[-(n - 11) :]


def scroll(child):
    pane = QScrollArea()
    pane.setWidgetResizable(True)
    pane.setWidget(child)
    pane.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    return pane


class Window(QMainWindow):
    def __init__(self, db, animate=True):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(ASSETS / "icon.png")))
        self.resize(1080, 758)
        self.setMinimumSize(830, 620)
        self.setStyleSheet(STYLE)
        self.db = db
        self.engine = Engine(db)
        self.animate = animate
        self.busy = False
        self.worker = None
        self.progress_timer = QTimer(self)
        self.progress_timer.setInterval(50)
        self.progress_timer.timeout.connect(self.on_progress)
        self.folder = None
        self.source_key = None
        self.space = 10.0
        self.update_requirements = None
        self.return_margin = None
        self.selected = {}
        self.excluded = set()
        self.demo = False
        self.current = None
        self.base = QWidget()
        self.base.setObjectName("base")
        self.setCentralWidget(self.base)
        self.layout_root = QVBoxLayout(self.base)
        self.layout_root.setSpacing(0)
        self.layout_root.setContentsMargins(0, 0, 0, 0)
        self.nav, bar = box(False, "nav", gap=5, pad=(20, 14, 20, 14))
        logo = QLabel()
        logo.setPixmap(self.windowIcon().pixmap(36, 36))
        bar.addWidget(logo)
        bar.addSpacing(4)
        bar.addWidget(text(APP_NAME, "brand"))
        bar.addStretch()
        self.tabs = []
        for title, fn in [
            ("Make space", self.home),
            ("Restore", self.restore_page),
            ("History", self.history),
        ]:
            b = button(title, fn, "tab")
            b.setCheckable(True)
            self.tabs.append(b)
            bar.addWidget(b)
        bar.addStretch()
        bar.addWidget(button("Virtual drive", self.virtual_drive, "outline"))
        bar.addWidget(button("Wireless", self.wireless, "outline"))
        from .app_updates import UpdateBanner, Updates

        self.guide_button = button("Guide", self.guide, "ghost", "help")
        bar.addWidget(self.guide_button)
        self.updates = Updates(self)
        self.layout_root.addWidget(self.nav)
        self.update_banner = UpdateBanner(self.updates)
        self.layout_root.addWidget(self.update_banner)
        if db.has_active():
            self.restore_page()
        else:
            self.home()

    def page(self, tab=0):
        for i, t in enumerate(self.tabs):
            t.setChecked(i == tab)
        self.tabs[1].setText("Restore  •" if self.db.has_active() else "Restore")
        self.current, self.body = box(gap=13, pad=(34, 18, 34, 16))
        if hasattr(self, "viewport"):
            self.layout_root.removeWidget(self.viewport)
            self.viewport.hide()
            self.viewport.deleteLater()
        self.viewport = scroll(self.current)
        self.layout_root.addWidget(self.viewport, 1)
        if self.animate and self.isVisible():
            fade = QGraphicsOpacityEffect(self.current)
            self.current.setGraphicsEffect(fade)
            anim = QPropertyAnimation(fade, b"opacity", self.current)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.setDuration(200)
            anim.setStartValue(0.33)
            anim.setEndValue(1.0)
            widget = self.current
            anim.finished.connect(
                lambda: widget.setGraphicsEffect(None) if self.current is widget else None
            )
            self.fade = anim
            anim.start()

    def heading(self, title, subtitle, action=None):
        lead, layout = box(gap=3)
        layout.addWidget(text(title, "title"))
        layout.addWidget(text(subtitle, "muted", True))
        self.body.addWidget(row((lead, 1), action) if action else lead)

    def warn(self, message):
        box_ = QMessageBox(self)
        box_.setWindowTitle(APP_NAME)
        box_.setTextFormat(Qt.PlainText)
        box_.setText(str(message))
        box_.setIcon(QMessageBox.Warning)
        box_.exec()

    def home(self):
        if self.db.has_active():
            self.restore_page()
            return
        self.demo = False
        self.page()
        self.heading(
            "Make space",
            "Move files to spare drives temporarily. Bring them back when you’re ready.",
            button("Try a sample", self.start_demo, "outline", "play"),
        )
        left, lhs = box(role="panel", pad=20, gap=10)
        lhs.addWidget(text("Source folder", "section"))
        self.choose = FolderBox()
        self.choose.clicked.connect(self.pick_folder)
        self.choose.dropped.connect(self.set_folder)
        lhs.addWidget(self.choose)
        lhs.addWidget(line())
        self.calculator = button("Update calculator", self.update_calculator, "mini")
        self.calculator.setToolTip("Estimate space to install an update and restore files")
        lhs.addWidget(row(text("Space to free", "section"), None, self.calculator))
        self.target = Gigabytes()
        self.target.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.target.setAccessibleName("Additional gigabytes to free")
        self.target.setDecimals(3)
        self.target.setRange(0.001, 99999)
        self.target.setSuffix(" GB")
        self.target.setValue(self.space)
        self.target.setMinimumWidth(140)
        self.target.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.target.valueChanged.connect(self.goal_changed)
        shortcuts = [
            button(f"{n} GB", lambda n=n: self.target.setValue(n), "mini") for n in (5, 10, 25)
        ]
        lhs.addWidget(row((self.target, 1), *shortcuts, gap=4))
        self.space_hint = text("Choose the additional space you need.", "muted", True)
        lhs.addWidget(self.space_hint)
        lhs.addWidget(line())
        lhs.addWidget(
            row(
                text("Spare drives", "section"),
                None,
                button("Refresh", self.refresh, "mini", "refresh"),
            )
        )
        self.drives, self.drive_layout = box(gap=6)
        self.drive_layout.setAlignment(Qt.AlignTop)
        self.listing = scroll(self.drives)
        self.listing.setMinimumHeight(96)
        lhs.addWidget(self.listing, 1)
        lhs.addWidget(
            row(button("Use a folder on another drive", self.add_spare, "mini", "plus"), None)
        )
        right, rhs = box(role="art", pad=22, gap=4)
        rhs.addWidget(text("STORAGE PLAN", "eyebrow"))
        rhs.addStretch()
        rhs.addWidget(picture(228))
        rhs.addStretch()
        self.goal_text = text("", "number")
        rhs.addWidget(self.goal_text)
        self.spaces = meter(0)
        rhs.addSpacing(6)
        rhs.addWidget(self.spaces)
        rhs.addSpacing(6)
        self.summary = text("", "muted", True)
        rhs.addWidget(self.summary)
        rhs.addSpacing(12)
        rhs.addWidget(line())
        rhs.addSpacing(10)
        rhs.addWidget(text("Review before moving", "strong"))
        rhs.addWidget(
            text(
                "Only files you approve will move. Keep a separate backup of anything important.",
                "muted",
                True,
            )
        )
        self.body.addWidget(row((left, 12), (right, 9), gap=18), 1)
        self.plan_button = button("Preview moves", self.build_plan, "main")
        footer = [text("Files stay on your drives", "muted"), None]
        if self.excluded:
            footer.append(button("Reset exclusions", self.clear_exclusions))
        self.body.addWidget(row(*footer, self.plan_button))
        self.refresh()

    def clear_exclusions(self):
        self.excluded.clear()
        self.home()

    def goal_changed(self, value):
        self.space = value
        self.update_requirements = None
        self.update_summary()

    def update_calculator(self):
        from .updates import UpdatePlan

        if not self.folder:
            self.pick_folder()
        if self.folder:
            dialog = UpdatePlan(self)
            if dialog.exec() and dialog.goal:
                self.refresh()
                if self.folder and self.source_key == dialog.source_key:
                    self.target.setValue(dialog.goal / GB)
                    self.update_requirements = dialog.requirements
            dialog.deleteLater()

    def pick_folder(self):
        path = QFileDialog.getExistingDirectory(
            self,
            "Choose a source folder",
            "",
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
        )
        if path:
            self.set_folder(path)

    def set_folder(self, path):
        try:
            p = Path(path)
            storage.validate_path(p)
            vol = storage.volume(p)
            if not p.is_dir() or p == vol.root:
                raise ValueError("Choose a folder inside a drive.")
            self.folder = p
            self.source_key = vol.key
            self.update_requirements = None
            self.excluded.clear()
            self.refresh()
        except (OSError, ValueError) as err:
            self.warn(err)

    def add_spare(self):
        selected = QFileDialog.getExistingDirectory(
            self,
            "Choose a folder on a spare drive",
            "",
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
        )
        if not selected:
            return
        try:
            p = Path(selected)
            storage.validate_path(p)
            vol = storage.volume(p)
            if self.origin and self.origin.key == vol.key:
                raise ValueError("Select a different volume from the source.")
            self.selected[vol.key] = p
            self.refresh()
        except (ValueError, OSError) as err:
            self.warn(err)

    def refresh(self):
        self.origin = None
        if self.folder:
            try:
                storage.validate_path(self.folder)
                if not self.folder.is_dir():
                    raise ValueError("Folder unavailable. Please select it again.")
                self.origin = storage.volume(self.folder)
                if self.origin.key != self.source_key:
                    raise ValueError("The source drive changed. Choose your folder again.")
                self.choose.name.setText(short(self.folder.name, 27))
                self.choose.hint.setText(short(str(self.folder), 34))
                self.choose.setToolTip(str(self.folder))
                self.selected.pop(self.origin.key, None)
            except (ValueError, OSError) as err:
                self.folder = None
                self.home()
                self.warn(err)
                return
        while self.drive_layout.count():
            w = self.drive_layout.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self.volumes = {v.key: v for v in storage.list_volumes()}
        for key, p in list(self.selected.items()):
            try:
                storage.validate_path(p)
                v = storage.volume(p)
                if not p.is_dir() or v.key != key or v.free <= RESERVE:
                    raise ValueError
                self.volumes[key] = v
            except (ValueError, OSError):
                self.selected.pop(key)
        available = 0
        for v in self.volumes.values():
            if self.origin and v.key == self.origin.key:
                continue
            path = self.selected.get(v.key, v.root)
            if os.name != "nt" and not os.access(path, os.W_OK | os.X_OK):
                self.selected.pop(v.key, None)
                continue
            available += 1
            label = (
                str(path)
                if path != v.root
                else (
                    f"{v.label}  ({v.root})" if v.label != v.root.drive else f"Drive {v.root.drive}"
                )
            )
            cb = QCheckBox(short(label, 23))
            cb.setAccessibleName(str(path))
            cb.setToolTip(str(path))
            cb.setChecked(v.key in self.selected)
            cb.setEnabled(v.free > RESERVE)
            cb.toggled.connect(lambda checked, k=v.key, p=path: self.toggle(k, p, checked))
            self.drive_layout.addWidget(row((cb, 1), text(amount(v.free) + " free", "muted")))
        if not available:
            self.drive_layout.addWidget(
                text(
                    "Connect a second drive, then refresh. You can explore the sample without one.",
                    "muted",
                    True,
                )
            )
        self.update_summary()

    def toggle(self, key, path, enabled):
        if enabled:
            self.selected[key] = path
        else:
            self.selected.pop(key, None)
        self.update_summary()

    def update_summary(self):
        cap = sum(max(0, self.volumes[k].free - RESERVE) for k in self.selected)
        goal = round(self.space * GB)
        self.goal_text.setText(amount(goal) + " to free")
        self.spaces.setValue(min(1000, round(cap / goal * 1000)))
        self.summary.setText(
            (
                f"{amount(cap)} available on {len(self.selected)} selected drive{'s' if len(self.selected) != 1 else ''}"
                if self.selected
                else "Select spare drives to check capacity."
            )
            + (f" · {amount(goal - cap)} short" if self.selected and goal > cap else "")
        )
        self.summary.setToolTip("64 MiB stays free on each spare drive.")
        self.space_hint.setText(
            f"{amount(self.origin.free)} free now  →  {amount(self.origin.free + goal)} estimated"
            if self.origin
            else "Choose the additional space you need."
        )
        self.plan_button.setEnabled(bool(self.folder and cap >= goal))

    def build_plan(self):
        from .updates import review_return

        folder = self.folder
        source_key = self.source_key
        spares = dict(self.selected)
        space = round(self.space * GB)
        requirements = self.update_requirements
        ignored = set(self.excluded)

        def scan(cancel, report):
            if storage.volume(folder).key != source_key or any(
                storage.volume(path).key != key for key, path in spares.items()
            ):
                raise ValueError("A selected drive changed. Check the drives and try again.")
            result = storage.scan(folder, cancel)
            files = [f for f in result.files if f not in ignored] if ignored else result.files
            if cancel():
                raise InterruptedError("Scan cancelled")
            if not files:
                raise ValueError(
                    "No eligible files remain. Choose a different folder or reset exclusions."
                )
            job = preview(folder, files, list(spares.values()), space, cancel, additional=True)
            if job.source_volume != source_key:
                raise ValueError("A drive changed during the scan. Review your selection.")
            for m in job.moves:
                if cancel():
                    raise InterruptedError("Scan cancelled")
                if m.volume not in spares or Path(m.dst).parents[2] != spares[m.volume]:
                    raise ValueError("A drive changed during the scan. Review your selection.")
            estimate = review_return(job, requirements, job.target - space) if requirements else ""
            return job, result, estimate

        self.task("Scanning your folder", scan, self.review_result, scanning=True)

    def review_result(self, value):
        plan, result, estimate = value
        note = f"{short(plan.folder, 48)} · {result.skipped:,} skipped"
        if self.excluded:
            note += f" · {len(self.excluded):,} excluded"
        if result.truncated:
            note += " · Scan limit reached"
        if estimate:
            note += "\n" + estimate
        self.review(plan, note)

    def start_demo(self):
        self.demo = True
        self.review(sample(), "Demo only. No files on your computer will change.")

    def review(self, job, note):
        self.page()
        self.heading(
            "Review moves" if not self.demo else "Sample move",
            note,
            button("Back", self.home, "outline", "back"),
        )
        self.metrics(job)
        table = MoveTable(job, True)
        find = QLineEdit()
        find.setClearButtonEnabled(True)
        find.setPlaceholderText("Filter by file or folder")
        find.setAccessibleName("Filter files")
        find.textChanged.connect(table.entries.filter)
        tools = [(find, 1)]
        if not self.demo:

            def exclude():
                self.excluded.update(Path(m.src) for m in table.selected_files())
                self.build_plan()

            exclude_button = button("Exclude selected", exclude)
            exclude_button.setEnabled(False)
            selection = table.selectionModel()
            selection.selectionChanged.connect(
                lambda *_: exclude_button.setEnabled(selection.hasSelection())
            )
            table.entries.modelReset.connect(lambda: exclude_button.setEnabled(False))
            tools.append(exclude_button)
            if self.excluded:
                tools.append(button("Reset exclusions", self.reset))
        self.body.addWidget(row(*tools))
        self.body.addWidget(table, 1)
        if self.demo:
            self.body.addWidget(
                row(
                    text("6 GB free now  →  30 GB after moving", "strong"),
                    None,
                    button("Simulate move", lambda: self.simulate(False), "main"),
                )
            )
            return
        self.body.addWidget(
            text(
                "Each original is removed after its copy is verified. Your spare drives hold readable files and relative paths. Keep those drives private.",
                "notice",
                True,
            )
        )
        confirm = QCheckBox("I have a separate backup and approve all listed moves.")
        count = len(job.moves)
        go = button(
            f"Move {count:,} file{'s' if count != 1 else ''}",
            lambda: self.transfer(False, job),
            "main",
        )
        go.setEnabled(False)
        confirm.toggled.connect(go.setEnabled)

        def filtered(query):
            # Never ask someone to approve a list containing hidden moves.
            confirm.setChecked(False)
            confirm.setEnabled(not query)
            confirm.setText(
                "Clear the filter to review and approve all files."
                if query
                else "I have a separate backup and approve all listed moves."
            )

        find.textChanged.connect(filtered)
        self.body.addWidget(row(confirm, None, go))

    def reset(self):
        self.excluded.clear()
        self.build_plan()

    def metrics(self, job):
        totals = Counter()
        for m in job.moves:
            if job.phase == "restoring" and m.state in ("home", "untouched"):
                continue
            totals[m.mount] += m.size
        count = sum(
            job.phase != "restoring" or m.state not in ("home", "untouched") for m in job.moves
        )
        values = [
            (
                {"restoring": "REMAINING", "parked": "ON SPARES"}.get(job.phase, "SELECTED"),
                f"{amount(sum(totals.values()))}   ·   {count:,} file{'s' if count != 1 else ''}",
            )
        ]
        if len(totals) <= 3:
            values.extend((short(k, 15), amount(v)) for k, v in sorted(totals.items()))
        else:
            values.append(("SPARE DRIVES", str(len(totals))))
        cells = []
        for title, val in values:
            w, layout = box(role="panel", pad=(18, 12, 18, 12), gap=3)
            layout.addWidget(text(title, "eyebrow"))
            layout.addWidget(text(val, "section"))
            cells.append((w, 1))
        self.body.addWidget(row(*cells))

    def restore_page(self):
        self.demo = False
        job = self.db.get()
        if not job:
            self.empty("Nothing to restore", "Files you move to spare drives will appear here.")
            return
        self.session(job)

    def session(self, job, *, saved=None):
        from .engine import _drive

        self.page(1)
        ready = job.phase == "parked"
        can_return = job.phase in ("parked", "restoring") and not self.demo
        title = (
            "Files on spare drives"
            if ready
            else ("Restore paused" if job.phase == "restoring" else "Move paused")
        )
        if self.demo:
            title = "Sample files moved"
        message = "Reconnect the listed drives and resolve any conflicts before continuing."
        if self.demo:
            message = "This was a simulation. Your real files and storage are unchanged."
        elif can_return:
            # Clones and snapshots can keep blocks allocated after we move the file.
            # Show the actual remaining bytes, not the sum of verified file sizes.
            message = "Reconnect the original drive and check its free space before restoring."
            try:
                origin = storage.volume(Path(job.source_mount))
                if origin.key != job.source_volume:
                    origin = storage.volume(_drive(job.source_mount, job.source_volume))
            except (OSError, ValueError):
                message = "Reconnect the original drive and choose Refresh to check free space."
            else:
                if origin.key == job.source_volume:
                    message = (
                        f"{amount(origin.free)} free on the original drive. "
                        f"Your planned total was {amount(job.target)}."
                    )
                    remaining = sum(
                        m.size for m in job.moves if m.state not in ("home", "untouched")
                    )
                    if origin.free < remaining:
                        message += (
                            f" Free at least {amount(remaining - origin.free)} more to restore."
                            if ready
                            else f" Remaining files total {amount(remaining)}. Resume to verify locations."
                        )
                    elif not ready:
                        message += " Resume to verify the remaining files."
                    else:
                        message += (
                            " The parked files appear to fit. Reconnect your spare drives and "
                            "choose Restore files when you’re ready."
                        )
        table = MoveTable(job, False)
        actions = None
        if can_return:

            def suggest():
                from .updates import RestorePicker

                previous = self.return_margin
                margin = previous[1] if previous and previous[0] == job.id else 0
                picker = RestorePicker(self, job, margin)
                if picker.exec():
                    self.return_margin = (job.id, round(picker.margin.value() * GB))
                    picker.select_rows(table)
                picker.deleteLater()

            actions = row(
                button("What fits?", suggest, "mini"),
                button("Refresh", self.restore_page, "mini", "refresh"),
            )
        self.heading(title, message, actions)
        self.metrics(job)
        errors = job.errors
        if errors:
            self.body.addWidget(
                text(
                    f"{len(errors)} need attention. {short(errors[0].issue, 135)}",
                    "notice",
                    True,
                )
            )
        self.body.addWidget(table, 1)
        hint = "Select a file to see its original and temporary locations."
        if can_return:
            hint = "Select priority files to bring them back first. Other files stay on their spare drives."
        if saved:
            hint = f"Verified copy saved to {saved}. Open it in your usual app. The parked file is unchanged."
        detail = text(hint, "muted", True)
        detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        save = None
        priority = None

        def selected_index():
            ranges = table.selectionModel().selection()
            if len(ranges) == 1 and ranges[0].top() == ranges[0].bottom():
                return table.entries.rows[ranges[0].top()]
            return None

        def selection():
            chosen = table.selected_files()
            m = next(chosen, None)
            single = selected_index() is not None
            if save is not None:
                save.setEnabled(single)
            if priority is not None:
                eligible = bool(m and m.state == "parked" and m.digest)
                if m and not single:
                    count, size = 1, m.size
                    for other in chosen:
                        count += 1
                        size += other.size
                        if other.state != "parked" or not other.digest:
                            eligible = False
                    priority.setEnabled(eligible)
                    detail.setText(
                        f"{count:,} files selected · {amount(size)}. "
                        + (
                            "Check the highlighted rows before restoring."
                            if eligible
                            else "Select only files that still need to be restored."
                        )
                    )
                    return
                priority.setEnabled(eligible)
            if m is None:
                detail.setText(hint)
            elif self.demo:
                detail.setText("\n".join((m.src, m.dst)))
            else:
                lines = (f"Original    {m.src}", f"Spare       {m.dst}", m.issue)
                detail.setText("\n".join(filter(None, lines)))

        table.selectionModel().selectionChanged.connect(selection)
        table.entries.modelReset.connect(selection)
        self.body.addWidget(detail)
        if self.demo:
            self.body.addWidget(
                row(
                    button("Exit sample", self.home),
                    None,
                    button("Simulate restore", lambda: self.simulate(True), "main"),
                )
            )
            return
        buttons = [None]
        if ready:

            def copy_selected():
                index = selected_index()
                if index is None:
                    return
                folder = QFileDialog.getExistingDirectory(
                    self,
                    "Choose a private folder for the copy",
                    "",
                    QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
                )
                if folder:
                    self.task(
                        "Saving a verified copy",
                        lambda cancel, report: self.engine.save_copy(
                            index, Path(folder), cancel=cancel, progress=report
                        ),
                        lambda path: self.session(job, saved=path),
                        restore=True,
                        copying=True,
                    )

            save = button("Save a copy", copy_selected, "outline")
            save.setEnabled(False)
            buttons.append(save)
        if can_return:

            def restore_selected():
                indices = {
                    table.entries.rows[i]
                    for block in table.selectionModel().selection()
                    for i in range(block.top(), block.bottom() + 1)
                }
                if not indices or any(
                    job.moves[i].state != "parked" or not job.moves[i].digest for i in indices
                ):
                    self.warn("Select only files that still need to be restored.")
                    return
                self.task(
                    "Restoring selected files",
                    lambda cancel, report: self.engine.restore_selected(
                        job, indices, cancel=cancel, progress=report
                    ),
                    self.after,
                    restore=True,
                )

            priority = button("Restore selected", restore_selected, "outline")
            priority.setEnabled(False)
            buttons.append(priority)
        if job.phase == "parking":
            buttons.extend(
                (
                    button("Undo moves", lambda: self.transfer(True)),
                    button("Resume move", lambda: self.transfer(False), "main"),
                )
            )
        else:
            buttons.append(
                button(
                    "Restore files" if ready else "Resume restore",
                    lambda: self.transfer(True),
                    "main",
                )
            )
        self.body.addWidget(row(*buttons))

    def transfer(self, restore, job=None):
        requirements = self.update_requirements if job is not None and not restore else None
        if requirements:
            self.return_margin = (job.id, requirements.margin)

        def execute(cancel, report):
            if job:
                if requirements:
                    from .updates import review_return

                    review_return(job, requirements, storage.volume(Path(job.folder)).free)
                self.engine.start(job)
            return self.engine.run(restore=restore, cancel=cancel, progress=report)

        self.task(
            "Restoring files" if restore else "Moving files", execute, self.after, restore=restore
        )

    def after(self, job):
        if job.phase == "done":
            self.excluded.clear()
            self.update_requirements = self.return_margin = None
            untouched = sum(m.state == "untouched" for m in job.moves)
            if untouched:
                self.empty(
                    "Move undone",
                    f"Restored {len(job.moves) - untouched:,} of {len(job.moves):,} planned files. "
                    f"{APP_NAME} never moved or verified the other {untouched:,}. Check your original folder.",
                )
                return
            self.empty(
                "Files back in place",
                "The session is complete. Your original files are in their folders.",
            )
        else:
            self.session(job)

    def task_page(self, title, restore=False):
        self.busy = True
        self.nav.setEnabled(False)
        self.page(1 if restore else 0)
        self.body.addStretch()
        self.body.addWidget(picture(212))
        for w in [text(title, "title"), text("Preparing…", "muted")]:
            w.setAlignment(Qt.AlignCenter)
            self.body.addWidget(w)
        self.status = w
        self.bar = meter(0)
        self.bar.setRange(0, 0)
        self.body.addWidget(self.bar)
        self.body.addStretch()

    def task(self, title, work, on_done, restore=False, scanning=False, copying=False):
        self.task_page(title, restore)
        worker = Worker(work)
        self.worker = worker

        def cancel():
            worker.stop.set()
            cancel_button.setEnabled(False)
            self.status.setText("Stopping after the current operation…")

        label = "Cancel copy" if copying else ("Cancel scan" if scanning else "Pause")
        cancel_button = button(label, cancel, "outline", "pause")
        self.body.addWidget(row(None, cancel_button, None))

        self.on_done = on_done
        worker.finished.connect(self.on_finished, Qt.QueuedConnection)
        self.progress_timer.start()
        worker.start()

    @Slot()
    def on_progress(self):
        if self.worker is None or self.worker.stop.is_set():
            return
        event = self.worker.take_progress()
        if event is None:
            return
        if self.bar.maximum() == 0:
            self.bar.setRange(0, 1000)
        # Leave the last segment empty until all bytes have been reported.
        self.bar.setValue(min(1000, 1000 * event.completed // max(1, event.total)))
        self.status.setText(
            f"{event.stage}  ·  {short(event.file, 44)}  ·  {event.index:,} of {event.count:,}"
        )

    @Slot()
    def on_finished(self):
        self.progress_timer.stop()
        self.on_progress()  # Finish may arrive before the next timer tick.
        worker, self.worker = self.worker, None
        on_done, self.on_done = self.on_done, None
        self.nav.setEnabled(True)
        self.busy = False
        worker.deleteLater()
        if worker.error:
            self.home()
            if not isinstance(worker.error, (Halt, InterruptedError)):
                self.warn(worker.error)
        else:
            on_done(worker.result)

    def simulate(self, restore):
        from dataclasses import replace

        self.task_page("Simulating restore" if restore else "Simulating move", restore)
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        job = sample()
        timer = QTimer(self)

        def step():
            t = min(1000, self.bar.value() + (40 if self.animate else 1000))
            self.bar.setValue(t)
            self.status.setText(f"Sample only  ·  {round(t / 10)}%")
            if t == 1000:
                timer.stop()
                timer.deleteLater()
                self.busy = False
                self.nav.setEnabled(True)
                if restore:
                    self.empty(
                        "Sample complete",
                        "All six sample files are back. Your real drives were never changed.",
                    )
                else:
                    self.session(
                        replace(
                            job,
                            phase="parked",
                            moves=tuple(replace(m, state="parked") for m in job.moves),
                        )
                    )

        timer.timeout.connect(step)
        timer.start(40)

    def empty(self, title, subtitle):
        self.page(1)
        self.body.addStretch()
        self.body.addWidget(picture(255))
        for w in (text(title, "title"), text(subtitle, "muted", True)):
            w.setAlignment(Qt.AlignCenter)
            self.body.addWidget(w)
        self.body.addWidget(row(None, button("Make space", self.home, "main"), None))
        self.body.addStretch()

    def history(self):
        self.page(2)
        entries = self.db.history()
        self.heading(
            "History", "Up to 20 completed sessions. File names and folder paths are omitted."
        )
        if entries:
            panel, lines = box(gap=8)
            for date, size, count in entries:
                entry, items = box(role="panel", gap=5, pad=16)
                items.addWidget(
                    row(
                        text(amount(size), "strong"),
                        None,
                        text(f"{count} file{'s' if count != 1 else ''}", "muted"),
                    )
                )
                items.addWidget(
                    text(datetime.fromtimestamp(date).strftime("%d %b %Y  ·  %H:%M"), "tiny")
                )
                lines.addWidget(entry)
            lines.addStretch()
            self.body.addWidget(scroll(panel), 1)

            def clear():
                if (
                    QMessageBox.question(
                        self,
                        "Clear history?",
                        "Forget completed sessions? Files and active transfers will stay in place.",
                    )
                    == QMessageBox.Yes
                ):
                    self.db.forget_completed()
                    self.history()

            self.body.addWidget(row(None, button("Clear history", clear)))
        else:
            self.body.addWidget(text("No completed sessions yet.", "section"))
            self.body.addStretch()

    def virtual_drive(self):
        from .pool.dialog import VirtualDrive

        try:
            dialog = VirtualDrive(self)
        except (OSError, ValueError, sqlite3.Error):
            self.warn("Could not open the virtual drive library. Keep the data folder in place.")
            return
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
        if not self.busy and self.current.findChild(FolderBox) is not None:
            self.refresh()
        elif self.tabs[1].isChecked() and not self.demo and self.db.has_active():
            self.restore_page()

    def wireless(self):
        from .wireless.dialog import show_wireless

        show_wireless(self)

    def guide(self):
        self.page(-1)
        self.heading(
            "How it works",
            f"{APP_NAME} {__version__}   /   Local drives, virtual drive and wireless storage",
            button("Back", self.home, "outline", "back"),
        )
        self.body.addWidget(
            row(
                text("Check for a new version or manage update settings.", "muted", True),
                None,
                button("App updates", self.updates.show),
            )
        )
        if sys.platform == "linux" and getattr(sys, "frozen", False):
            self.menu_shortcut()
        for title, copy in [
            (
                "Open a stored file in your own app",
                "In Virtual drive → Files or Wireless, select a file and choose Open with… "
                "For a stored folder, select a file inside its snapshot. Direct stream uses "
                "a private local link. Windows can supply a temporary read-only file without "
                "WinFsp and may cache the whole file. Close the viewer before ending access. "
                "Save and open… keeps a separate unencrypted copy in the folder you choose.",
            ),
            (
                "See every location",
                "Open Virtual drive → Overview. Select a location to find files stored there. "
                "Check access before unplugging a drive. Use Tools to choose mount settings. "
                "To pair nearby computers, make the host visible for two minutes and compare codes.",
            ),
            (
                "One file across drives and computers",
                "In Virtual drive → Storage, add local folders. For Wi-Fi, choose Wireless → "
                "Share space on the other computer and Add computer here. Import a copy or "
                "download from a direct HTTPS link. Keep all drives connected and back up the "
                "library and files separately.",
            ),
            (
                "Whole files on a second computer",
                "Open Wireless on both computers. Choose Share space on the host and enter "
                "its private invitation on the borrower. Store files, back up your keys and "
                "choose Free space only after making a separate backup. Use Read to open "
                "a wireless file while connected.",
            ),
            (
                "1    Choose a folder",
                "Use backed-up, replaceable personal files. Close other apps using them. Some system folders, links, cloud content and files with extra data streams are skipped.",
            ),
            (
                "2    Choose spare drives",
                "For Make space, each file must fit on a single spare drive. The planner keeps 64 MiB free per destination. Use Virtual drive to split a file across drives.",
            ),
            (
                "3    Read the preview",
                "Each copy is checked before the original is removed. File bytes and modification times are copied. Permissions and other metadata may change. The spare drive can become the only working copy.",
            ),
            (
                "4    Use one file",
                "After the move, select one row in Restore and choose Save a copy. Pick a private working folder, then open the verified copy in your usual app. Edits to this copy stay separate.",
            ),
            (
                "5    Bring your files back",
                "Open Restore after your update. If interrupted, reconnect the same drives and resume. If a new file occupies the original path, move it aside first. If the app is unavailable, each storage folder has a RESTORE.json map and ordinary files.",
            ),
        ]:
            frame, content = box(role="panel", pad=16, gap=4)
            content.addWidget(text(title, "section"))
            content.addWidget(text(copy, "muted", True))
            self.body.addWidget(frame)
        self.body.addStretch()

    def menu_shortcut(self):
        from PySide6.QtCore import QStandardPaths

        from .launcher import Launcher

        try:
            menu = QStandardPaths.writableLocation(QStandardPaths.ApplicationsLocation)
            launcher = Launcher(Path(menu), Path(sys.executable), ASSETS / "icon.png")
            installed = launcher.installed()
        except (OSError, ValueError) as error:
            self.body.addWidget(text(str(error), "muted", True))
            return

        def change():
            try:
                if installed:
                    launcher.remove()
                else:
                    launcher.add()
            except (OSError, ValueError) as error:
                self.warn(error)
                return
            self.guide()

        label = "Remove from Applications" if installed else "Add to Applications"
        hint = (
            "Remove the shortcut before moving this folder."
            if installed
            else f"Find {APP_NAME} in your desktop’s app menu."
        )
        self.body.addWidget(row(text(hint, "muted", True), None, button(label, change, "outline")))

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
            if getattr(self, "worker", None):
                self.worker.stop.set()
                self.status.setText("Pausing safely. Close the window after the transfer stops.")
        else:
            if getattr(self, "background_sharing", None) is not None:
                from .wireless.dialog import hide_while_sharing

                if hide_while_sharing(self):
                    event.ignore()
                    return
            if not self.updates.request_close():
                event.ignore()
                return
            event.accept()
