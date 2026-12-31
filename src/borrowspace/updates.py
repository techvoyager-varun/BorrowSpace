"""Read-only update staging forecast. Never inspect an installer or choose files here."""

from dataclasses import dataclass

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
        self.resize(620, 545)
        self.setMinimumWidth(530)
        self.setWindowTitle(f"Update calculator · {APP_NAME}")
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(12)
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
        panel.setMinimumHeight(118)
        self.temporary = text("", "section", True)
        self.returning = text("", "body", True)
        result.addWidget(self.temporary)
        result.addWidget(self.returning)
        root.addWidget(panel)
        root.addWidget(
            text(
                "After the update, open Restore and refresh the original drive. "
                "You can bring priority files back first.",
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
                peak=round(self.peak.value() * GB),
                growth=round(self.growth.value() * GB) if self.known.isChecked() else None,
                margin=round(self.margin.value() * GB),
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
        if plan.return_gap is None:
            message = "Return space is uncertain. Check actual space after updating."
        elif plan.return_gap:
            message = (
                f"Allow {amount(plan.return_gap)} more permanent space to restore all files "
                "and keep your margin. A larger temporary move won’t close this gap."
            )
        else:
            message = (
                f"You’ll have about {amount(plan.after_return)} free after restoring all files."
            )
        self.returning.setText(message)

    def use(self):
        before = self.goal
        self.measure()
        if self.apply.isEnabled() and before == self.goal:
            self.accept()
        elif self.apply.isEnabled():
            self.space.setText(self.space.text() + "   ·   Free space changed. Review again.")
