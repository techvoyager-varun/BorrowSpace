"""Storage rules and a reviewed device switch inside the library dialog."""

from weakref import ref

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QListWidget,
)

from ..views import GB
from ..widgets import amount, button, row, text
from ..wireless.dialog import confirm
from . import balance, replacement
from .organize import Form, _describe, _locations, _selected


def _gb(label, value):
    box = QDoubleSpinBox()
    box.setButtonSymbols(QAbstractSpinBox.NoButtons)
    box.setDecimals(6)
    box.setRange(0, 999999)
    box.setSuffix(" GB")
    box.setValue(value / GB)
    box.setAccessibleName(label)
    return box


def _result(plan):
    if not plan.needed:
        return "The source already has enough available space."
    if not plan.moved:
        return "No eligible parts fit. Check drive limits, reserves and protected files."
    noun = "file" if plan.files == 1 else "files"
    status = f"Moved and verified {amount(plan.moved)} across {plan.files:,} {noun}."
    if plan.moved < plan.needed:
        return status + f" About {amount(plan.needed - plan.moved)} still needed."
    return status + " Check available space before using the drive."


def _progress(tick):
    def report(done, total):
        second = done > total // 2
        phase = "Checking destination" if second else "Copying and verifying"
        tick(done, total, phase=phase)
        if total and done == total:
            tick(done, total, phase="Saving the library map", committed=True)

    return report


class BalanceController(QObject):
    """A rule and its revocable consent live only in this open library."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.rule = None
        self._kit = None
        self.status = text("", "muted", True)
        self.status.setAccessibleName("Storage balancing status")
        self.status.hide()
        self.timer = QTimer(self)
        self.timer.setInterval(60_000)
        self.timer.timeout.connect(self.check)
        panel.finished.connect(self.stop)

    def stop(self):
        self.rule = None
        self._kit = None
        self.timer.stop()
        self.status.hide()

    def _arm(self, rule):
        self.rule = rule
        # Never keep an unlocked recovery password alive after kits are stopped.
        self._kit = ref(self.panel.pool.automatic)
        self.status.setText(f"Automatic balance on · Keep {amount(rule.floor)} free")
        self.status.show()
        self.timer.start()

    def sync(self):
        if not self.rule:
            return
        panel = self.panel
        online = {d.id for d in panel.drives if d.online}
        if (
            not panel.pool.automatic
            or panel.pool.kit_error
            or self._kit() is not panel.pool.automatic
            or self.rule.source not in online
            or not self.rule.destinations <= online
        ):
            self.stop()
            self.status.setText("Balance stopped · Check storage and versioned kits")
            self.status.show()

    def check(self):
        panel = self.panel
        # Mount startup sets panel.job immediately. A pending remount alone
        # can be waiting indefinitely for an unrelated offline location.
        if (
            not self.rule
            or not panel.isVisible()
            or panel.job
            or panel.bridge
            or panel.mount
            or not panel.controls.isEnabled()
            or not panel.pages.isEnabled()
            or QApplication.activeModalWidget() not in (None, panel)
            or QApplication.activePopupWidget() is not None
            or QApplication.mouseButtons()
            or getattr(getattr(panel, "reconnect", None), "attempt", None)
        ):
            return
        self.sync()
        if self.rule:
            self._run(self.rule, automatic=True)

    def _run(self, rule, *, automatic, expected=None):
        panel = self.panel
        pool = panel.pool
        # A stop or error cannot schedule another mutation. Only a successful
        # worker completion can re-arm this rule.
        self.stop()
        previous = panel.note.text()

        def finished(plan):
            if automatic and pool.automatic and not pool.kit_error:
                self._arm(rule)
            if automatic and not plan.needed:
                panel.note.setText(previous)
            else:
                panel.refresh(_result(plan))

        def run(tick):
            if automatic and expected is None:
                # Mere checks should not trigger cleanup or other writer actions.
                plan = balance.preview(pool, rule, automatic=True)
                if not plan.moved:
                    return plan
            return balance.apply(
                pool, rule, automatic=automatic, expected=expected, tick=_progress(tick)
            )

        panel.work(
            "Balancing storage",
            run,
            finished,
            cancellable=True,
        )

    def configure(self):
        panel = self.panel
        drives = [d for d in panel.drives if d.online]
        if len(drives) < 2:
            if self.rule:
                self.stop()
                panel.note.setText(
                    "Automatic balance stopped. Connect two locations to start again."
                )
            else:
                panel.parent().warn("Connect at least two storage locations first.")
            return
        current = self.rule
        form = Form(
            panel,
            "Balance storage",
            "Move encrypted parts to keep room on one location. Available space already accounts "
            "for limits and the local drive safety reserve.",
        )
        selected = panel.overview.drives.selected() or panel.locations.selected()
        if current:
            selected = next((d for d in drives if d.id == current.source), selected)
        source = form.chooser("Make room on", drives, _describe, selected)
        floor = _gb("Keep available on source", current.floor if current else GB)
        reserve = _gb("Leave on each destination", current.reserve if current else 0)
        form.body.addWidget(row(text("Keep available", "strong"), (floor, 1)))
        choices = form.checklist(
            "Allowed destinations",
            drives,
            _describe,
            lambda d: current is not None and d.id in current.destinations,
        )
        form.body.addWidget(row(text("Leave on each destination", "strong"), (reserve, 1)))

        def source_changed():
            drive = source.currentData()
            for i, d in enumerate(drives):
                choices.item(i).setHidden(d.id == drive.id)
            if not current:
                floor.setValue(min(GB, drive.limit or GB) / GB)

        source.currentIndexChanged.connect(source_changed)
        source_changed()
        auto = QCheckBox("Balance automatically while Virtual drive is open")
        auto.setChecked(bool(current))
        form.body.addWidget(auto)
        form.body.addWidget(
            text(
                "Automatic checks run once a minute while idle. Turn on Versioned kits in Tools first.",
                "muted",
                True,
            )
        )
        disable = button("Turn off rule", lambda: form.done(2))
        disable.setVisible(bool(current))
        form.body.addWidget(
            row(button("Cancel", form.reject), disable, None, button("Review", form.accept, "dark"))
        )
        form.resize(596, 545)
        response = form.exec()
        src = source.currentData()
        targets = {d.id for d in _selected(choices) if d.id != src.id}
        automatic = auto.isChecked()
        goal, extra = round(floor.value() * GB), round(reserve.value() * GB)
        form.deleteLater()
        if not response:
            return
        if response == 2:
            self.stop()
            panel.note.setText("Automatic balance off.")
            return
        if automatic and (not panel.pool.automatic or panel.pool.kit_error):
            panel.parent().warn(
                "Enable Versioned kits in Tools first, or choose a one-time balance."
            )
            return
        try:
            rule = balance.Rule(src.id, targets, goal, extra)
        except ValueError as exc:
            panel.parent().warn(str(exc))
            return

        def review(plan):
            if not automatic and not plan.moved:
                panel.note.setText(_result(plan))
                return
            labels = _locations(panel.drives)
            intro = f"Keep {amount(rule.floor)} available on {src.label}. Leave {amount(rule.reserve)} extra on each destination."
            form = Form(panel, "Review automatic balance" if automatic else "Review balance", intro)
            targets = QListWidget()
            targets.setAccessibleName("Proposed destinations")
            allocations = dict(plan.allocations)
            for key in labels:
                if key in rule.destinations:
                    targets.addItem(
                        f"{labels[key]}  ·  {amount(allocations.get(key, 0))} this pass"
                    )
            form.body.addWidget(targets, 1)
            form.body.addWidget(
                text(
                    f"Move {plan.moved:,} bytes now. Files affected · {plan.files:,}. "
                    f"Estimated shortfall · {max(plan.needed - plan.moved, 0):,} bytes.",
                    "body",
                    True,
                )
            )
            form.body.addWidget(
                text(
                    "A moved file can require these destinations to open. Old parts are removed only "
                    "after verification. Paused transfers, protected files and current offline tests stay in place. "
                    "Keep independent backups.",
                    "body",
                    True,
                )
            )
            if automatic:
                form.body.addWidget(
                    text(
                        "Includes future imports. Up to 1 GiB per minute without another prompt. "
                        "Stop from Balance storage or close Virtual drive.",
                        "muted",
                        True,
                    )
                )
            elif current:
                form.body.addWidget(
                    text("Running once will turn off the previous rule.", "muted", True)
                )
            form.finish("Enable rule" if automatic else "Balance once")
            ok = form.exec()
            form.deleteLater()
            if ok:
                self._run(rule, automatic=automatic, expected=plan)
            else:
                panel.note.setText("Balance cancelled. Your previous settings are unchanged.")

        panel.work(
            "Reviewing balance",
            lambda _: balance.preview(panel.pool, rule, automatic=automatic),
            review,
        )


def replace_device(panel):
    sources = [d for d in panel.drives if d.used]
    destinations = [d for d in panel.drives if d.online]
    if not sources or not any(s.id != d.id for s in sources for d in destinations):
        panel.parent().warn(
            "In Storage, connect a replacement alongside the location that holds your files."
        )
        return
    form = Form(
        panel,
        "Replace device",
        "Add the new location in Storage first. Choose which drive or computer to retire. "
        "A missing device can be replaced only if every part has another readable copy.",
    )
    source = form.chooser(
        "Old device",
        sources,
        lambda d: f"{d.label}  ·  {amount(d.used)} used" + ("" if d.online else "  ·  Offline"),
        panel.overview.drives.selected() or panel.locations.selected(),
    )
    target = form.chooser("New device", destinations, _describe)

    def choose_target():
        target.clear()
        for d in destinations:
            if d.id != source.currentData().id:
                target.addItem(_describe(d), d)
        form.go.setEnabled(target.count() > 0)

    form.body.addWidget(
        text(
            "A file may need this device to open. Use separate physical devices for duplicate protection. "
            "Keep independent backups of your files and save a current recovery kit.",
            "muted",
            True,
        )
    )
    form.finish("Review")
    source.currentIndexChanged.connect(choose_target)
    choose_target()
    form.resize(575, 335)
    ok = form.exec()
    src, dst = source.currentData(), target.currentData()
    form.deleteLater()
    if not ok or dst is None:
        return

    def review(plan):
        detail = (
            "After verification, Borrow Space will retire the old encrypted parts and remove the old location."
            if plan.connected
            else "The old location is offline. Its encrypted data will stay there. Borrow Space will rebuild "
            "from surviving copies, remove the old location and forget its pending cleanup."
        )
        if not confirm(
            panel,
            "Replace this device?",
            f"From {src.label}\nTo {dst.label}\n\n{plan.required:,} bytes across {plan.files:,} files "
            f"and {plan.transfers:,} transfers, including {plan.copies:,} extra parts.\n\n"
            f"{detail}\n\nThis stops automatic balancing. Save a fresh recovery kit and test offline access again.",
        ):
            panel.note.setText("Device replacement cancelled.")
            return
        panel.balancing.stop()
        panel.work(
            "Replacing and verifying storage",
            lambda tick: replacement.replace_device(panel.pool, plan, tick=_progress(tick)),
            lambda _: panel.refresh(
                "Device replaced. Save a new kit, verify the files and test offline access again.",
                drive_id=dst.id,
            ),
            cancellable=True,
        )

    panel.work(
        "Reviewing replacement", lambda _: replacement.preview(panel.pool, src.id, dst.id), review
    )
