"""Compare sets of connected storage locations without unplugging anything."""

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QVBoxLayout,
)

from ..widgets import amount, box, button, row, text
from . import availability, mobility


@dataclass(frozen=True)
class _Entry:
    file: availability.Dependencies
    result: availability.Prediction

    @property
    def online(self):
        return not self.result.missing

    def fields(self):
        if self.result.missing:
            access = amount(self.result.missing) + " missing"
        elif self.result.resilient and self.file.item.size:
            access = "Two or more copies"
        else:
            access = "All parts present"
        return self.file.item.name, amount(self.file.item.size), access


class CheckAccess(QDialog):
    def __init__(self, parent, drives, files, current=None):
        from .dialog import _Table

        super().__init__(parent)
        self.setWindowTitle("Check access · Borrow Space")
        self.resize(900, 606)
        self.files = files
        self.current = current
        self.drives = drives
        self.labels = {d.id: d.label for d in drives}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        self.summary = text("", "section")
        layout.addWidget(self.summary)
        layout.addWidget(
            text(
                "Uncheck a location to see which files would stop opening. This preview uses your library map. Nothing is disconnected or moved.",
                "muted",
                True,
            )
        )
        left, locations = box(gap=8)
        locations.addWidget(text("Devices to keep", "strong"))
        self.devices = QListWidget()
        self.devices.setAccessibleName("Devices to keep")
        self.devices.setTextElideMode(Qt.ElideMiddle)
        for d in drives:
            name = d.label + ("" if d.online else "   ·   Offline")
            entry = QListWidgetItem(name, self.devices)
            entry.setToolTip(name)
            entry.setCheckState(Qt.Checked if d.online else Qt.Unchecked)
            if not d.online:
                entry.setFlags(Qt.NoItemFlags)
        locations.addWidget(self.devices, 1)
        locations.addWidget(
            row(
                button("Connected", lambda: self.preset(False)),
                button("Local only", lambda: self.preset(True)),
            )
        )
        right, contents = box(gap=8)
        self.query = QLineEdit()
        self.query.setAccessibleName("Filter files")
        self.query.setPlaceholderText("Find a file")
        self.query.setClearButtonEnabled(True)
        self.missing = QCheckBox("Missing parts only")
        contents.addWidget(row((self.query, 1), self.missing))
        self.table = _Table(
            "File access preview", ["File", "Size", "With these devices"], _Entry.fields
        )
        contents.addWidget(self.table, 1)
        layout.addWidget(row((left, 2), (right, 3)), 1)
        self.detail = QPlainTextEdit()
        self.detail.setAccessibleName("Selected file requirements")
        self.detail.setReadOnly(True)
        self.detail.setFixedHeight(94)
        self.detail.setStyleSheet(
            "QPlainTextEdit {background:#fff;color:#20251e;border:1px solid #d1d4ce;border-radius:6px;padding:5px;}"
        )
        layout.addWidget(self.detail)
        self.hint = text("", "muted", True)
        self.action = button("Test offline", self.accept, "dark")
        layout.addWidget(row((self.hint, 1), button("Close", self.reject), self.action))
        self.table.selectionModel().selectionChanged.connect(self.select)
        self.devices.itemChanged.connect(self.refresh)
        self.query.textChanged.connect(self.refresh)
        self.missing.toggled.connect(self.refresh)
        self.refresh()

    def preset(self, local):
        self.devices.blockSignals(True)
        try:
            for i, drive in enumerate(self.drives):
                use = drive.online and not (local and drive.wireless)
                self.devices.item(i).setCheckState(Qt.Checked if use else Qt.Unchecked)
        finally:
            self.devices.blockSignals(False)
        self.refresh()

    def refresh(self):
        self.chosen = {
            d.id
            for i, d in enumerate(self.drives)
            if d.online and self.devices.item(i).checkState() == Qt.Checked
        }
        query = self.query.text().casefold().strip()
        rows = []
        available = 0
        for file in self.files:
            result = file.predict(self.chosen)
            available += not result.missing
            if query not in file.item.name.casefold() or (
                self.missing.isChecked() and not result.missing
            ):
                continue
            rows.append(_Entry(file, result))
        self.summary.setText(
            f"Complete files · {available:,} of {len(self.files):,}      Incomplete · {len(self.files) - available:,}"
        )
        self.table.model().replace(rows)
        if rows:
            self.table.selectRow(
                next((i for i, r in enumerate(rows) if r.file.item.id == self.current), 0)
            )
        self.select()

    def names(self, keys, separator):
        return separator.join(label for key, label in self.labels.items() if key in keys)

    def select(self):
        entry = self.table.selected()
        self.action.setEnabled(False)
        if not entry:
            self.detail.clear()
            self.hint.setText("No matching files. Change the search or device selection.")
            return
        file = entry.file
        self.current = file.item.id
        result = entry.result
        details = [file.item.name]
        if result.missing:
            details.append(
                f"{result.missing:,} bytes missing. For each group, reconnect one location."
            )
            details.extend("• " + self.names(group, " or ") for group in result.alternatives)
        elif not file.item.size:
            details.append("This empty file has no stored blocks.")
        elif result.resilient:
            details.append(
                "Each part has at least two locations in this selection. Check that they are on separate physical devices."
            )
        else:
            details.append("Keep connected · " + self.names(result.required, " and "))
        for locations, size in file.groups:
            if len(locations) > 1:
                details.append(f"{amount(size)} on any of " + self.names(locations, " or "))
        self.detail.setPlainText("\n".join(details))
        self.action.setText("Prepare offline" if result.missing else "Test offline")
        if not self.chosen or any(d.wireless and d.id in self.chosen for d in self.drives):
            hint = "Choose only local drives to prepare or test a file for travel."
        elif not file.item.online:
            hint = "Reconnect missing locations and refresh before preparing this file."
        else:
            self.action.setEnabled(True)
            hint = (
                "Review the space needed for missing parts before copying."
                if result.missing
                else "Test reads every part from the selected drives only."
            )
        self.hint.setText(hint)


def open_check(parent):
    from .organize import offline

    current = parent.files.selected()

    def display(snapshot):
        drives, files = snapshot
        panel = CheckAccess(parent, drives, files, current.id if current else None)
        try:
            if not panel.exec() or not panel.action.isEnabled():
                return
            entry = panel.table.selected()
            item = entry.file.item
            devices = panel.chosen
        finally:
            panel.deleteLater()
        if entry.result.missing:
            offline(parent, selection=item, destinations=devices)
        else:
            parent.work(
                "Testing offline access",
                lambda tick: mobility.verify_set(parent.pool, item, devices, tick=tick),
                lambda _: parent.refresh(
                    "Verified offline on the selected drives.", select_id=item.id
                ),
                cancellable=True,
            )

    parent.work(
        "Checking file dependencies",
        lambda tick: availability.snapshot(parent.pool, tick),
        display,
        cancellable=True,
    )
