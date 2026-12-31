"""One view of the live virtual library, with no second catalog or saved paths."""

from collections import defaultdict
from html import escape

from PySide6.QtCore import QRectF, QSignalBlocker
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QLineEdit, QSizePolicy, QWidget

from ..widgets import amount, box, button, row, text
from . import availability
from .store import file_capacity


def members(pool):
    """Include extra copies in device filters. Never scan the disks or decrypt content."""
    result = defaultdict(set)
    with pool._db() as db:
        for table in ("coverage", "copies"):
            for disk, ident in db.execute(f"SELECT DISTINCT disk,file_id FROM {table}"):
                result[disk].add(ident)
    return dict(result)


class Capacity(QWidget):
    def __init__(self):
        super().__init__()
        self.values = ()
        self.setFixedHeight(10)
        self.setAccessibleName("Storage on connected devices")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 5, 5)
        painter.setClipPath(clip)
        painter.fillRect(self.rect(), QColor("#e5e8df"))
        full = sum(self.values)
        if full:
            x = 0
            for size, color in zip(self.values[:2], ("#30352f", "#e55326"), strict=True):
                width = self.width() * size / full
                painter.fillRect(QRectF(x, 0, width, self.height()), QColor(color))
                x += width
        painter.end()


class Overview:
    def __init__(self, panel):
        from .. import open_with
        from .balance_ui import replace_device
        from .dialog import _Table

        self.panel = panel
        self.by_device = {}
        page, layout = box(gap=10)
        panel.pages.addWidget(page)
        metrics, top = box(role="panel", pad=(16, 10, 16, 12), gap=7)
        self.free = text("", "section")
        self.usage = text("", "muted")
        self.bar = Capacity()
        top.addWidget(row(self.free, None, self.usage))
        top.addWidget(self.bar)
        self.health = text("", "muted", True)
        top.addWidget(self.health)
        layout.addWidget(metrics)
        left, devices = box(gap=6)
        self.all = button("Show all", self.clear, "mini")
        devices.addWidget(row(text("Locations", "strong"), None, self.all))
        self.drives = _Table(
            "Overview locations",
            ["Location", "Free", "Status"],
            lambda d: (
                d.label,
                amount(d.free) if d.online else "—",
                "Offline" if not d.online else "Wi-Fi" if d.wireless else "Local",
            ),
        )
        devices.addWidget(self.drives, 1)
        self.device = button("Manage storage", self.manage, "outline")
        self.replace = button("Replace device", lambda: replace_device(panel), "outline")
        devices.addWidget(row(self.device, self.replace, gap=6))
        right, files = box(gap=6)
        self.count = text("Files", "strong")
        self.find = QLineEdit()
        self.find.setAccessibleName("Filter overview files")
        self.find.setClearButtonEnabled(True)
        self.find.setPlaceholderText("Find a file")
        files.addWidget(row(self.count, (self.find, 1)))
        self.files = _Table(
            "Overview files",
            ["File", "Size", "Access"],
            lambda f: (
                f.name,
                amount(f.size),
                availability.status(f, panel.history.get(f.id, ()), panel.connected),
            ),
        )
        for table in (self.files, self.drives):
            table.setMinimumSize(100, 76)
            table.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        files.addWidget(self.files, 1)
        self.open = button("Manage file", self.manage_file, "dark", "arrow")
        self.check = button("Check access", self.manage_access)
        files.addWidget(row(self.open, self.check, gap=6))
        layout.addWidget(row((left, 1), (right, 1), gap=14), 1)
        self.info = text("", "muted", True)
        layout.addWidget(self.info)
        self.balance = button("Balance storage", panel.balancing.configure)
        self.jobs = button("Transfers", panel.jobs_action.click)
        self.kit = button("Recovery", lambda: panel.pages.setCurrentIndex(2))
        layout.addWidget(row(self.balance, self.jobs, self.kit, (panel.balancing.status, 1), gap=6))
        self.find.textChanged.connect(self.filter)
        self.drives.selectionModel().selectionChanged.connect(self.filter)
        self.files.selectionModel().selectionChanged.connect(self.details)
        self.drives.doubleClicked.connect(self.manage)
        open_with.attach(
            self.files,
            lambda: self.open_file(automatic=True),
            self.open_file,
            lambda: bool(self.files.selected() and self.files.selected().online),
        )

    def update(self, mapping, pending, stale, paused, *, select_id=None):
        self.by_device = mapping
        panel = self.panel
        panel.balancing.sync()
        online = [d for d in panel.drives if d.online]
        free = sum(d.free for d in online)
        local = sum(d.used for d in online if not d.wireless)
        remote = sum(d.used for d in online if d.wireless)
        self.bar.values = (local, remote, free)
        self.bar.update()
        self.free.setText(f"{amount(free)} available")
        self.usage.setText(f"{amount(local)} on drives   /   {amount(remote)} on computers")
        self.bar.setAccessibleDescription(f"{self.usage.text()}. {self.free.text()}.")
        offline = sum(not item.online for item in panel.items)
        notes = [f"{len(online)} of {len(panel.drives)} locations online"]
        if online:
            notes.append(f"Up to {amount(file_capacity(d.free for d in online))} per new file")
        else:
            notes.append("Open Manage storage to add or reconnect a device")
        if offline:
            notes.append(f"{offline:,} files offline")
        if pending:
            notes.append(f"{pending:,} parts awaiting cleanup")
        self.health.setText("   ·   ".join(notes))
        self.jobs.setText(f"Transfers · {paused:,}" if paused else "Transfers")
        self.kit.setText("Update recovery kit" if stale else "Recovery")
        self.replace.setEnabled(len(panel.drives) > 1)
        selected = self.drives.selected()
        # An explicit destination after an import or verification should be
        # visible in both tabs. A background refresh must keep existing filters.
        target = next((f for f in panel.items if f.id == select_id), None) if select_id else None
        if target:
            if selected and select_id not in mapping.get(selected.id, ()):
                selected = None
            if self.find.text().casefold().strip() not in target.name.casefold():
                with QSignalBlocker(self.find):
                    self.find.clear()
        with QSignalBlocker(self.drives.selectionModel()):
            self.drives.model().replace(panel.drives)
            if selected:
                for i, drive in enumerate(panel.drives):
                    if drive.id == selected.id:
                        self.drives.selectRow(i)
        self.filter(target=target)

    def clear(self):
        self.drives.clearSelection()
        self.find.clear()

    def filter(self, *, target=None):
        drive = self.drives.selected()
        self.all.setEnabled(bool(drive or self.find.text()))
        query = self.find.text().casefold().strip()
        subset = self.by_device.get(drive.id, set()) if drive else None
        rows = [
            item
            for item in self.panel.items
            if (subset is None or item.id in subset) and query in item.name.casefold()
        ]
        self.count.setText(f"Files · {len(rows):,}")
        current = target or self.files.selected()
        with QSignalBlocker(self.files.selectionModel()):
            self.files.model().replace(rows)
            if rows:
                self.files.selectRow(
                    next((i for i, f in enumerate(rows) if current and current.id == f.id), 0)
                )
        self.details()

    def details(self):
        file = self.files.selected()
        self.open.setEnabled(file is not None)
        self.check.setEnabled(file is not None)
        if file:
            locations = [
                d.label for d in self.panel.drives if file.id in self.by_device.get(d.id, ())
            ]
            names = "   ·   ".join(locations) or "Empty file"
            compact = (
                "   ·   ".join(
                    d.label if d.wireless else (d.folder.name or d.label)
                    for d in self.panel.drives
                    if file.id in self.by_device.get(d.id, ())
                )
                or names
            )
            self.info.setText(
                "Stored on   " + (compact if len(compact) < 92 else compact[:88] + "…")
            )
            self.info.setToolTip("<qt>" + escape(names) + "</qt>")
        else:
            self.info.setText("No matching files. Choose a location or use Transfers to add files.")
            self.info.setToolTip("")

    def manage(self):
        panel = self.panel
        drive = self.drives.selected()
        panel.pages.setCurrentIndex(1)
        if drive:
            panel.locations.selectRow(panel.drives.index(drive))

    def manage_file(self):
        item = self.files.selected()
        if item:
            panel = self.panel
            panel.query.clear()
            panel.display_files("", item.id)
            panel.pages.setCurrentIndex(0)

    def manage_access(self):
        if self.files.selected():
            self.manage_file()
            self.panel.access_check.click()

    def open_file(self, *, automatic=False):
        self.manage_file()
        self.panel.choose_app(automatic=automatic)
