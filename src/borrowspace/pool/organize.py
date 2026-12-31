"""Select storage, see exact consequences, then opt into an operation."""

from contextlib import ExitStack
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QVBoxLayout,
)

from ..views import GB
from ..widgets import amount, button, row, text
from ..wireless.dialog import confirm
from . import mobility, relocate
from .rescue import Rescue
from .store import _members


class Form(QDialog):
    def __init__(self, parent, title, detail):
        super().__init__(parent)
        self.setWindowTitle(title + " · Borrow Space")
        self.setMinimumWidth(500)
        self.resize(586, 440)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(22, 20, 22, 20)
        self.body.setSpacing(12)
        self.body.addWidget(text(title, "section"))
        self.body.addWidget(text(detail, "muted", True))

    def finish(self, action):
        self.go = button(action, self.accept, "dark")
        self.body.addWidget(row(button("Cancel", self.reject), None, self.go))

    def chooser(self, label, objects, describe, current=None):
        combo = QComboBox()
        combo.setAccessibleName(label)
        combo.setMinimumContentsLength(12)
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for i, obj in enumerate(objects):
            combo.addItem(describe(obj), obj)
            if current == obj:
                combo.setCurrentIndex(i)
        self.body.addWidget(row(text(label, "strong"), (combo, 1)))
        return combo

    def checklist(self, label, objects, describe, checked):
        self.body.addWidget(text(label, "strong"))
        choices = QListWidget()
        choices.setAccessibleName(label)
        choices.setMinimumHeight(96)
        for obj in objects:
            entry = QListWidgetItem(describe(obj), choices)
            entry.setData(Qt.UserRole, obj)
            entry.setCheckState(Qt.Checked if checked(obj) else Qt.Unchecked)
        self.body.addWidget(choices, 1)
        return choices


def _selected(choices):
    return [
        choices.item(i).data(Qt.UserRole)
        for i in range(choices.count())
        if choices.item(i).checkState() == Qt.Checked and choices.item(i).flags() & Qt.ItemIsEnabled
    ]


def _locations(drives):
    return {d.id: d.label for d in drives}


def _describe(d):
    return d.label + "   ·   " + amount(d.free) + " available"


def _file(f):
    return f.name + "   ·   " + amount(f.size)


def _cancelled(parent):
    parent.note.setText("Cancelled. No changes made.")


def offline(parent, protect=False, *, selection=None, destinations=None):
    if not parent.items:
        parent.parent().warn("Add a file to the virtual drive first.")
        return
    pool = parent.pool
    form = Form(
        parent,
        "Protect selected files" if protect else "Take files offline",
        "Choose destinations for an extra copy of every block on a different storage location. Choose independent physical devices. Keep separate backups."
        if protect
        else "Choose the files you need and the devices you’ll carry with this laptop. Borrow Space can copy only the missing parts.",
    )
    selected = selection or parent.files.selected()
    files = form.checklist("Files", parent.items, _file, lambda f: selected and f.id == selected.id)
    devices = form.checklist(
        "Copy destinations" if protect else "Devices to carry",
        [d for d in parent.drives if d.online and (protect or not d.wireless)],
        _describe,
        lambda d: destinations is None or d.id in destinations,
    )
    form.finish("Review")
    form.resize(610, 515)
    ok = form.exec()
    items = _selected(files)
    ids = {d.id for d in _selected(devices)}
    form.deleteLater()
    if not ok:
        return
    if not items or not ids:
        parent.parent().warn("Select files and at least one connected destination.")
        return
    labels = _locations(parent.drives)

    def preview(tick):
        with pool._db() as db:
            drives = _members(db, pool.peers)
            result = []
            for index, item in enumerate(items):
                tick(index, len(items))
                plan, _ = mobility._plan(db, drives, item, ids, protect)
                result.append(plan)
                for disk, n in plan.allocations:
                    drives[disk] = replace(drives[disk], free=drives[disk].free - n)
            return result

    def review(plans):
        need = sum(p.extra for p in plans)
        short = sum(p.shortfall for p in plans)
        title = "Check independent copies" if protect else "Check offline access"
        msg = f"{len(items)} selected   ·   {need:,} bytes to store including overhead"
        if short:
            msg += f"\nShort by at least {short:,} bytes. Increase limits or choose more locations."
        panel = Form(parent, title, msg)
        results = QListWidget()
        results.setAccessibleName("File dependencies")
        for item, plan in zip(items, plans, strict=True):
            sources = ", ".join(f"{labels[d]} ({amount(n)})" for d, n in plan.dependencies)
            dest = ", ".join(f"{labels[d]} ({amount(n)})" for d, n in plan.allocations)
            desc = (
                "Needs more space"
                if plan.shortfall
                else ("Copy to " + dest if dest else "Ready to test")
            )
            results.addItem(f"{item.name}  ·  {desc}\nOriginal parts on {sources or 'no storage'}")
        panel.body.addWidget(results, 1)
        panel.body.addWidget(
            text(
                "New copies are read-only. Preparing them upgrades this library and its backup format. Keep an independent file backup. Test reads directly from your chosen locations.",
                "muted",
                True,
            )
        )
        release = button("Release copies", lambda: panel.done(2))
        release.setEnabled(any(p.copies for p in plans))
        action = button(
            "Prepare and test" if need else ("Test copies" if protect else "Test offline"),
            panel.accept,
            "dark",
        )
        action.setEnabled(not short and all(f.online for f in items))
        panel.body.addWidget(row(button("Close", panel.reject), release, None, action))
        choice = panel.exec()
        panel.deleteLater()
        if not choice:
            return
        if choice == 2 and not confirm(
            parent,
            "Release all extra copies?",
            "This removes all offline and protection copies for the selected files after checking the originals. You may need to reconnect their original drives to open them again.",
        ):
            return

        def run(tick):
            for i, item in enumerate(items, 1):

                def progress(done, total, index=i):
                    tick(done, total, index, len(items))

                if choice == 2:
                    mobility.release_copies(pool, item, progress)
                elif need:
                    mobility.prepare(pool, item, ids, protect=protect, tick=progress)
                else:
                    mobility.verify_set(pool, item, ids, protect=protect, tick=progress)

        names = ", ".join(labels[d] for d in labels if d in ids)
        status = (
            "Released extra copies."
            if choice == 2
            else (
                "Verified two locations per block." if protect else "Verified offline with " + names
            )
        )
        parent.work(
            "Checking selected files", run, lambda _: parent.refresh(status), cancellable=True
        )

    parent.work("Checking placement", preview, review, cancellable=True)


def give_back(parent):
    online = [d for d in parent.drives if d.online]
    if len(online) < 2 or not any(d.used for d in online):
        parent.parent().warn("Connect the source and another storage location first.")
        return
    form = Form(
        parent,
        "Give space back",
        "Relocate only the necessary encrypted parts. The new storage locations become required to open these files.",
    )
    source = form.chooser(
        "Return space on",
        [d for d in online if d.used],
        lambda d: d.label + " · " + amount(d.used) + " used",
        parent.locations.selected(),
    )
    value = QDoubleSpinBox()
    value.setButtonSymbols(QAbstractSpinBox.NoButtons)
    value.setDecimals(9)
    value.setRange(0, 999999)
    value.setSpecialValueText("All eligible space")
    value.setSuffix(" GB")
    value.setAccessibleName("Return amount in GB")
    form.body.addWidget(row(text("Return", "strong"), (value, 1)))
    choices = form.checklist("Move parts to", online, _describe, lambda d: True)
    hint = text("", "muted", True)
    form.body.addWidget(hint)

    def update():
        current = source.currentData()
        requested = getattr(current.peer, "requested_bytes", 0)
        value.setValue(min(requested, current.used) / GB)
        hint.setText(
            f"Host requested {requested:,} bytes back. Use 0 to return all eligible space."
            if requested
            else "Use 0 to return all eligible space. Paused transfers and offline copies need separate review."
        )
        for index, d in enumerate(online):
            choices.item(index).setHidden(d.id == current.id)

    source.currentIndexChanged.connect(update)
    update()
    form.finish("Review")
    ok = form.exec()
    src = source.currentData()
    goal = (
        min(src.used, round(value.value() * GB))
        if value.value() <= src.used / GB
        else round(value.value() * GB)
    )
    ids = {d.id for d in _selected(choices) if d.id != src.id}
    form.deleteLater()
    if not ok:
        return

    def review(plan):
        labels = _locations(parent.drives)
        if plan.shortfall:
            parent.parent().warn(
                f"Cannot meet the request. {plan.shortfall:,} bytes still needed. {plan.blocked:,} bytes belong to transfers or files with extra copies. Check storage limits and keep every original."
            )
            return
        destinations = "\n".join(f"{labels[d]} · {n:,} bytes" for d, n in plan.destinations)
        if not confirm(
            parent,
            "Return this space?",
            f"Release {plan.released:,} bytes on {src.label} across {plan.files} files.\n{destinations}\n\nAfter verifying the new parts, Borrow Space removes the old ones. Keep a separate backup.",
        ):
            return

        def run(tick):
            return relocate.give_back(parent.pool, src.id, ids, goal, expected=plan, tick=tick)

        parent.work(
            "Returning space",
            run,
            lambda _: parent.refresh(
                f"Returned {amount(plan.released)}. Refresh storage to check remaining host requests."
            ),
            cancellable=True,
        )

    parent.work(
        "Planning return",
        lambda tick: relocate.preview_return(parent.pool, src.id, ids, goal),
        review,
    )


def exchange(parent):
    drives = [d for d in parent.drives if d.online]
    items = [f for f in parent.items if f.online and f.size]
    if len(drives) < 2 or len(items) < 2:
        parent.parent().warn("Connect two storage locations with two nonempty virtual files.")
        return
    form = Form(
        parent,
        "Swap files",
        "Choose each file’s final home. Only files stored on these two locations are eligible. For a stopped exchange, repeat the same choices to finish.",
    )
    first = form.chooser("File A", items, _file, parent.files.selected())
    to_b = form.chooser("Move A to", drives, _describe, drives[1])
    second = form.chooser("File B", items, _file, items[1])
    to_a = form.chooser("Move B to", drives, _describe)
    form.finish("Review")
    ok = form.exec()
    args = (
        parent.pool,
        first.currentData(),
        second.currentData(),
        to_a.currentData().id,
        to_b.currentData().id,
    )
    form.deleteLater()
    if not ok:
        return

    def review(amounts):
        labels = _locations(drives)
        if not confirm(
            parent,
            "Swap file locations?",
            f"Move {args[1].name} to {labels[args[4]]} and {args[2].name} to {labels[args[3]]}. {sum(amounts.values()):,} encrypted bytes will move.\n\nVerified batches remain moved after stopping. Keep separate backups.",
        ):
            return
        parent.work(
            "Exchanging parts",
            lambda tick: relocate.swap(*args, tick=tick),
            lambda _: parent.refresh("Files exchanged. Check your recovery kit."),
            cancellable=True,
        )

    parent.work("Checking space", lambda tick: relocate.preview_swap(*args), review)


def auto_backup(parent):
    if parent.pool.automatic:
        parent.pool.automatic = None
        parent.refresh("Automatic library backups turned off.")
        return
    folder = QFileDialog.getExistingDirectory(
        parent,
        "Keep versioned kits on separate private storage",
        "",
        QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
    )
    if not folder:
        return
    key, ok = QInputDialog.getText(
        parent, "Versioned kits", "Password · 12 characters minimum", QLineEdit.Password
    )
    if not ok:
        return
    again, ok = QInputDialog.getText(
        parent, "Versioned kits", "Repeat your password", QLineEdit.Password
    )
    if not ok:
        return
    if key != again or len(key) < 12:
        parent.parent().warn("Enter matching passwords of at least 12 characters.")
        return
    if confirm(
        parent,
        "Enable versioned kits for this session?",
        "Save a new encrypted recovery kit after library changes until you close Virtual drive. Old kits are kept. Allow room for several snapshots. Back up actual files separately.",
    ):
        parent.work(
            "Saving recovery kit",
            lambda tick: parent.pool.enable_backups(folder, key),
            lambda _: parent.refresh("Versioned recovery kits on for this session."),
        )


def _rescue_selection(parent, findings):
    verified = sum(r.verified for r in findings)
    missing = sum(r.category == "Needs storage" for r in findings)
    unreadable = len(findings) - verified - missing
    form = Form(
        parent,
        "Rescue intact files",
        f"{verified:,} verified   ·   {missing:,} need storage   ·   {unreadable:,} unreadable\n"
        "Export only checked files in the current view. Your library and existing files stay in place.",
    )
    form.resize(710, 554)
    query = QLineEdit()
    query.setPlaceholderText("Find a file or storage location")
    query.setAccessibleName("Filter rescue results")
    query.setClearButtonEnabled(True)
    category = QComboBox()
    category.setAccessibleName("Recovery status")
    category.addItems(["All files", "Verified", "Needs storage", "Unreadable"])
    form.body.addWidget(row((query, 1), category))
    listing = form.checklist(
        "Files in this kit",
        findings,
        lambda r: f"{r.name}  ·  {amount(r.size)}  ·  {r.category}",
        lambda r: r.verified,
    )
    detail = QPlainTextEdit()
    detail.setAccessibleName("File recovery details")
    detail.setReadOnly(True)
    detail.setFixedHeight(72)
    form.body.addWidget(detail)
    for i, result in enumerate(findings):
        entry = listing.item(i)
        entry.setToolTip(result.status)
        if not result.verified:
            entry.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            entry.setData(Qt.CheckStateRole, None)

    def chosen():
        return [
            r
            for i, r in enumerate(findings)
            if r.verified
            and not listing.item(i).isHidden()
            and listing.item(i).checkState() == Qt.Checked
        ]

    def count():
        n = len(chosen())
        form.go.setText(f"Export selected · {n:,}")
        form.go.setEnabled(n > 0)

    def select_all(state):
        listing.blockSignals(True)
        try:
            for i, r in enumerate(findings):
                if r.verified and not listing.item(i).isHidden():
                    listing.item(i).setCheckState(state)
        finally:
            listing.blockSignals(False)
        count()

    def update():
        needle = query.text().strip().casefold()
        first = -1
        for i, r in enumerate(findings):
            matched = (not category.currentIndex() or r.category == category.currentText()) and (
                needle in r.name.casefold() or needle in r.status.casefold()
            )
            listing.item(i).setHidden(not matched)
            if matched and first == -1:
                first = i
        listing.setCurrentRow(first)
        count()

    def describe(index):
        detail.setPlainText(findings[index].status if index >= 0 else "No matching files.")

    form.body.addWidget(
        row(
            button("Select verified", lambda: select_all(Qt.Checked)),
            button("Clear selection", lambda: select_all(Qt.Unchecked)),
            None,
        )
    )
    form.finish("Export selected")
    listing.currentRowChanged.connect(describe)
    listing.itemChanged.connect(count)
    category.currentIndexChanged.connect(update)
    query.textChanged.connect(update)
    update()
    try:
        return chosen() if form.exec() else []
    finally:
        form.deleteLater()


def rescue(parent):
    from .dialog import _connect

    path, _ = QFileDialog.getOpenFileName(
        parent,
        "Choose a trusted recovery kit",
        "",
        "Virtual drive backup (*.bspool)",
        options=QFileDialog.DontResolveSymlinks,
    )
    if not path:
        return
    key, ok = QInputDialog.getText(
        parent, "Rescue intact files", "Backup password", QLineEdit.Password
    )
    if not ok:
        return

    def connect(vaults):
        codes = {}
        peers = {k: p for k, p in parent.pool.peers.items() if not p.closed and k in vaults}
        for vault in vaults:
            if vault not in peers and confirm(
                parent,
                "Connect a shared folder?",
                f"Use an invitation for storage {vault[:8]}? You can skip this computer to rescue files from remaining storage.",
            ):
                code = parent.invitation(vault=vault, recovering=True)
                if code:
                    codes[vault] = code

        def inspect(tick):
            with ExitStack() as stack:
                for vault, code in codes.items():
                    peer = _connect(code, vault)
                    stack.callback(peer.close)
                    peers[vault] = peer
                source = Rescue(path, key, peers)
                findings = source.inspect(tick)
                return source, findings, stack.pop_all()

        parent.work("Verifying recoverable files", inspect, show, cancellable=True)

    def show(result):
        source, findings, connections = result
        chosen = _rescue_selection(parent, findings)
        folder = (
            QFileDialog.getExistingDirectory(
                parent,
                "Choose an empty private folder",
                "",
                QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
            )
            if chosen
            else ""
        )
        if not folder:
            connections.close()
            return

        def export(tick):
            with connections:
                for i, r in enumerate(chosen, 1):
                    source.export(
                        r.ident,
                        folder,
                        lambda done, total, index=i: tick(done, total, index, len(chosen)),
                    )

        parent.work(
            "Exporting verified files",
            export,
            lambda _: parent.refresh(f"Exported {len(chosen)} verified files."),
            cancellable=True,
        )

    parent.work(
        "Opening recovery kit", lambda tick: parent.pool.recovery_vaults(path, key), connect
    )
