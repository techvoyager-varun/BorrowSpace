"""Read-only update staging forecast. Never inspect an installer or choose files here."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QItemSelection, QItemSelectionModel
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QDialog,
    QPushButton,
    QVBoxLayout,
)

from . import APP_NAME, storage
from .views import GB
from .widgets import amount, box, button, line, row, text

MB = GB // 1000


@dataclass(frozen=True)
class Forecast:
    to_move: int
    return_gap: int | None
    after_return: int | None
    possible_peak: bool
    after_install: int | None


@dataclass(frozen=True)
class Requirements:
    peak: int
    growth: int | None
    margin: int


def forecast(*, free, total, peak, growth=None, margin=0):
    """All inputs are bytes. Peak already includes permanent growth."""
    if any(type(v) is not int or v < 0 for v in (free, total, peak, margin)) or free > total:
        raise ValueError("Check the disk and installer sizes.")
    if growth is not None and (type(growth) is not int or not 0 <= growth <= peak):
        raise ValueError("Peak free space must include the permanent increase.")
    required = peak + margin
    moved = max(0, required - free)
    # Returning the same files consumes all temporary space we freed, even
    # if the move plan rounded up to the next whole file.
    remaining = None if growth is None else free - growth
    return Forecast(
        moved,
        None if remaining is None else max(0, margin - remaining),
        remaining,
        required <= total,
        None if remaining is None or required > total else remaining + moved,
    )


def smallest_first(moves, available, *, preview=False):
    """Maximize whole-file count for a byte budget. Never infer personal importance."""
    if type(available) is not int or available < 0:
        raise ValueError("Check free space on the original drive.")
    ranked = sorted(
        (m.size, i)
        for i, m in enumerate(moves)
        if preview or (m.state == "parked" and m.digest and not m.issue)
    )
    chosen = []
    for size, index in ranked:
        if size > available:
            break
        available -= size
        chosen.append(index)
    return tuple(chosen)


def review_return(job, budget, free):
    """Recalculate using the actual set of whole files, including overshoot."""
    before_install = free + job.size
    if before_install < budget.peak + budget.margin:
        raise ValueError("Free space changed. Run the update calculator again before moving.")
    if budget.growth is None:
        return "Permanent growth is unknown. Check available space in Restore after updating."
    after = before_install - budget.growth
    chosen = smallest_first(job.moves, after - budget.margin, preview=True)
    margin = f" with {amount(budget.margin)} kept free" if budget.margin else ""
    return (
        f"Expect about {amount(after)} free after updating. "
        f"Starting with smaller files, you could restore {len(chosen):,} of {len(job.moves):,}{margin}."
    )


class UpdatePlan(QDialog):
    """Translate installer requirements into a temporary move and a return check."""

    def __init__(self, parent):
        from .window import Gigabytes, short

        super().__init__(parent)
        self.folder = parent.folder
        self.source_key = parent.source_key
        self.disk = None
        self.goal = 0
        self.setObjectName("updatePlan")
        self.setStyleSheet(
            "QDialog#updatePlan { background: #f6f6f2; }"
            "QDoubleSpinBox { font-size: 15px; }"
            "QDoubleSpinBox:disabled { color: #71736e; background: #eee; }"
            "QPushButton#dark:disabled { background: #e3e6df; color: #767b74; }"
        )
        self.resize(620, 575)
        self.setMinimumWidth(530)
        self.setWindowTitle(f"Update calculator · {APP_NAME}")
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(10)
        root.addWidget(text("Will everything fit?", "title"))
        root.addWidget(
            text(
                "Use the installer’s space requirements for the drive containing this folder. "
                "Figures are estimates. Download size alone does not tell you the peak.",
                "muted",
                True,
            )
        )
        self.space = text("", "strong", True)
        self.space.setToolTip(str(self.folder))
        root.addWidget(row((self.space, 1), button("Refresh", self.measure, "mini", "refresh")))
        root.addWidget(line())

        def field(label):
            spin = Gigabytes()
            spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin.setAccessibleName(label)
            spin.setDecimals(3)
            spin.setRange(0, 99999)
            spin.setSuffix(" GB")
            spin.setMinimumWidth(147)
            spin.valueChanged.connect(self.recalculate)
            return spin

        self.peak = field("Total free space needed during update")
        self.growth = field("Permanent increase after update")
        self.margin = field("Extra free space to keep")
        self.known = QCheckBox("I know the permanent increase")
        self.growth.setEnabled(False)
        self.known.toggled.connect(self.growth.setEnabled)
        self.known.toggled.connect(self.recalculate)
        root.addWidget(row(text("Total free space needed during update"), None, self.peak))
        root.addWidget(row(self.known, None, self.growth))
        root.addWidget(row(text("Extra free space to keep throughout"), None, self.margin))
        panel, result = box(role="panel", pad=17, gap=8)
        panel.setMinimumHeight(104)
        self.temporary = text("", "section", True)
        self.returning = text("", "body", True)
        result.addWidget(self.temporary)
        result.addWidget(self.returning)
        root.addWidget(panel)
        root.addWidget(
            text(
                "Preview moves to estimate how many files you can restore.",
                "muted",
                True,
            )
        )
        self.apply = button("Set space to free", self.use, "dark")
        root.addWidget(row(None, button("Close", self.reject), self.apply))
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.label = short(str(self.folder), 37)
        self.measure()

    def measure(self):
        try:
            storage.validate_path(self.folder)
            disk = storage.volume(self.folder)
            if not self.folder.is_dir() or disk.key != self.source_key:
                raise ValueError("Reconnect the original drive and choose Refresh.")
        except (OSError, ValueError):
            self.disk = None
            self.space.setText("Reconnect the original drive and choose Refresh.")
        else:
            self.disk = disk
            self.space.setText(f"{self.label}   ·   {amount(disk.free)} free")
        self.recalculate()

    def recalculate(self):
        self.apply.setEnabled(False)
        self.goal = 0
        self.requirements = Requirements(
            round(self.peak.value() * GB),
            round(self.growth.value() * GB) if self.known.isChecked() else None,
            round(self.margin.value() * GB),
        )
        self.returning.clear()
        if self.disk is None:
            self.temporary.setText("Drive unavailable")
            return
        if not self.peak.value():
            self.temporary.setText("Enter the peak free space needed.")
            return
        try:
            plan = forecast(
                free=self.disk.free,
                total=self.disk.total,
                peak=self.requirements.peak,
                growth=self.requirements.growth,
                margin=self.requirements.margin,
            )
        except ValueError as exc:
            self.temporary.setText(str(exc))
            return
        if not plan.possible_peak:
            self.temporary.setText("The peak and extra space exceed this drive’s capacity.")
            return
        # The home control accepts decimal GB to three places. Always round up.
        self.goal = ((plan.to_move + MB - 1) // MB) * MB
        if self.goal and self.goal <= 99999 * GB and self.disk.free + self.goal <= self.disk.total:
            number = f"{self.goal / GB:,.3f}".rstrip("0").rstrip(".")
            self.temporary.setText(f"Free an additional {number} GB")
            self.apply.setEnabled(True)
        elif self.goal:
            self.temporary.setText("This target exceeds the move planner’s limit.")
        else:
            self.temporary.setText("No temporary move needed for this estimate.")
        if plan.after_install is None:
            message = "Return space is uncertain. Check actual space after updating."
        elif plan.return_gap:
            message = (
                f"About {amount(plan.after_install)} free after installing. "
                f"Free {amount(plan.return_gap)} more permanently to bring everything back "
                "and keep your margin."
            )
        else:
            message = (
                f"About {amount(plan.after_install)} free after installing "
                f"and {amount(plan.after_return)} free after restoring all files."
            )
        self.returning.setText(message)

    def use(self):
        before = self.goal
        self.measure()
        if self.apply.isEnabled() and before == self.goal:
            self.accept()
        elif self.apply.isEnabled():
            self.space.setText(self.space.text() + "   ·   Free space changed. Review again.")


class RestorePicker(QDialog):
    """Offer a reversible selection based on live free space, never start a restore."""

    def __init__(self, parent, job, margin=0):
        from .window import Gigabytes

        super().__init__(parent)
        self.job = job
        self.chosen = ()
        self.free = None
        self.setWindowTitle(f"What fits? · {APP_NAME}")
        self.setObjectName("restorePicker")
        self.setStyleSheet(
            "QDialog#restorePicker { background: #f6f6f2; }"
            "QDoubleSpinBox { font-size: 15px; }"
            "QPushButton#dark:disabled { background: #e3e6df; color: #767b74; }"
        )
        self.resize(530, 370)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(13)
        layout.addWidget(text("What fits on the original drive?", "section"))
        self.space = text("", "strong", True)
        layout.addWidget(row((self.space, 1), button("Refresh", self.measure, "mini", "refresh")))
        self.margin = Gigabytes()
        self.margin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.margin.setDecimals(3)
        self.margin.setRange(0, 99999)
        self.margin.setValue(margin / GB)
        self.margin.setSuffix(" GB")
        self.margin.setAccessibleName("Extra space to keep free")
        self.margin.valueChanged.connect(self.calculate)
        layout.addWidget(row(text("Extra space to keep free"), None, self.margin))
        panel, result = box(role="panel", pad=16, gap=5)
        self.estimate = text("", "strong", True)
        self.detail = text("", "body", True)
        result.addWidget(self.estimate)
        result.addWidget(self.detail)
        layout.addWidget(panel)
        layout.addWidget(
            text(
                "Choosing smaller files first lets you restore more of them. Files needing attention "
                "are skipped. Review the new selection before choosing Restore selected.",
                "muted",
                True,
            )
        )
        self.apply = button("Select files", self.choose, "dark")
        layout.addWidget(row(None, button("Cancel", self.reject), self.apply))
        for control in self.findChildren(QPushButton):
            control.setAutoDefault(False)
        self.measure()

    def measure(self):
        from .engine import _drive

        try:
            drive = storage.volume(_drive(self.job.source_mount, self.job.source_volume))
            if drive.key != self.job.source_volume:
                raise ValueError("Drive changed.")
        except (OSError, ValueError):
            self.free = None
            self.space.setText("Reconnect the original drive and choose Refresh.")
        else:
            self.free = drive.free
            self.space.setText(f"{amount(self.free)} free on the original drive")
        self.calculate()

    def calculate(self):
        from .window import short

        self.apply.setEnabled(False)
        self.detail.clear()
        self.chosen = ()
        if self.free is None:
            self.estimate.setText("Original drive unavailable")
            return
        usable = self.free - round(self.margin.value() * GB)
        moves = self.job.moves
        if usable >= 0:
            self.chosen = smallest_first(moves, usable)
        if not self.chosen:
            self.estimate.setText("No eligible files fit this estimate.")
            self.detail.setText("Check the margin, free space and any files needing attention.")
            return
        used = sum(moves[i].size for i in self.chosen)
        count = len(self.chosen)
        self.estimate.setText(
            f"{count:,} file{'s' if count != 1 else ''} · {amount(used)} · about {amount(self.free - used)} left"
        )
        first = "  ·  ".join(short(Path(moves[i].src).name, 32) for i in self.chosen[:3])
        self.detail.setText(first + ("  …" if len(self.chosen) > 3 else ""))
        self.apply.setEnabled(True)

    def choose(self):
        before = self.chosen
        self.measure()
        if self.chosen and self.chosen == before:
            self.accept()
        elif self.chosen:
            self.space.setText("Free space changed. Review the new selection.")

    def select_rows(self, table):
        # Work in contiguous view ranges, not one selection event per file.
        chosen = set(self.chosen)
        model = table.entries
        selection = QItemSelection()
        start = None
        for row_index, index in enumerate(model.rows):
            if index in chosen:
                if start is None:
                    start = row_index
            elif start is not None:
                selection.select(model.index(start, 0), model.index(row_index - 1, 3))
                start = None
        if start is not None:
            selection.select(model.index(start, 0), model.index(len(model.rows) - 1, 3))
        table.selectionModel().select(selection, QItemSelectionModel.ClearAndSelect)
        if selection:
            table.scrollTo(selection[0].topLeft())
