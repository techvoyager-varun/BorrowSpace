"""Read-only browser for virtual and exported folder snapshots."""

from pathlib import Path

from PySide6.QtCore import QAbstractItemModel, QModelIndex, Qt, QTimer, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QHeaderView,
    QInputDialog,
    QProgressBar,
    QPushButton,
    QTreeView,
    QVBoxLayout,
)

from .. import APP_NAME, open_with
from ..transfer import Halt
from ..widgets import amount, box, button, line, row, text
from ..window import Worker, short
from . import folders, jobs


class _Tree(QAbstractItemModel):
    """Create Qt rows on demand, including for folders with thousands of files."""

    def __init__(self, parent):
        super().__init__(parent)
        self.nodes = []
        self.children = {None: []}

    def replace(self, entries):
        self.beginResetModel()
        self.nodes.clear()
        self.children = {None: []}
        directories = {}
        for i, entry in enumerate(entries):
            path, _, leaf = entry.path.rpartition("/")
            parent = directories.get(path)
            siblings = self.children[parent]
            self.nodes.append((entry, leaf, parent, len(siblings)))
            siblings.append(i)
            if entry.size is None:
                self.children[i] = []
                directories[entry.path] = i
        self.endResetModel()

    def _children(self, parent):
        if not parent.isValid():
            return self.children[None]
        if parent.column() != 0:
            return []
        return self.children.get(parent.internalId(), [])

    def rowCount(self, parent=QModelIndex()):
        return len(self._children(parent))

    def columnCount(self, parent=QModelIndex()):
        return 2

    def index(self, row, column, parent=QModelIndex()):
        children = self._children(parent)
        if 0 <= row < len(children) and 0 <= column < 2:
            return self.createIndex(row, column, children[row])
        return QModelIndex()

    def parent(self, index):
        if index.isValid():
            parent = self.nodes[index.internalId()][2]
            if parent is not None:
                return self.createIndex(self.nodes[parent][3], 0, parent)
        return QModelIndex()

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole and 0 <= section < 2:
            return ("Name", "Size")[section]

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return
        entry, name, _, _ = self.nodes[index.internalId()]
        if role == Qt.ToolTipRole:
            return entry.path
        if role == Qt.DisplayRole:
            if index.column() == 0:
                return name
            return "Folder" if entry.size is None else amount(entry.size)


class Folders(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.pool = parent.pool
        self.source = self.snapshot = self.job = self.after = None
        self.open_request = None
        self.imported = None
        self.importing = None
        self.changed = False
        self.setWindowTitle(f"Folder snapshots · {APP_NAME}")
        self.setStyleSheet(
            "QComboBox, QComboBox QAbstractItemView { background: white; color: #20221f; }"
            "QComboBox QAbstractItemView { selection-background-color: #ffe1d6;"
            "selection-color: #20221f; }"
        )
        self.resize(800, 565)
        self.setMinimumSize(670, 470)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        self.controls, panel = box(gap=12)
        layout.addWidget(self.controls, 1)
        self.add = button("Import folder", self.choose_folder, "dark", "plus")
        panel.addWidget(row(text("Folder snapshots", "title"), None, self.add))
        with self.pool._db() as db:
            if db.execute("PRAGMA user_version").fetchone()[0] < 3:
                panel.addWidget(
                    text(
                        "Importing a folder upgrades the library. Borrow Space 0.4.0 cannot reopen it.",
                        "notice",
                        True,
                    )
                )
        panel.addWidget(
            text(
                "Keep an encrypted, read-only copy of a folder in the virtual drive. "
                "Originals stay in place. Exported files and .bsfolder copies are readable by others with access.",
                "muted",
                True,
            )
        )
        self.paused = QComboBox()
        self.paused.setAccessibleName("Paused folder imports")
        self.paused.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.paused.setMinimumContentsLength(12)
        self.resume = button("Resume", self.resume_folder, "outline", "play")
        self.resume.setToolTip("Choose the original folder to verify and continue")
        self.pending = row(text("Paused", "strong"), (self.paused, 1), self.resume)
        panel.addWidget(self.pending)
        self.refresh_paused()
        self.choices = QComboBox()
        self.choices.setAccessibleName("Folder snapshot in the virtual drive")
        self.choices.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.choices.setMinimumContentsLength(12)
        self.choices.addItem("Choose a folder in the library")
        chosen = parent.files.selected()
        for item in parent.items:
            if item.name.casefold().endswith(folders.EXTENSION):
                self.choices.addItem(short(item.name, 56), item)
                if chosen and item.id == chosen.id:
                    self.choices.setCurrentIndex(self.choices.count() - 1)
        self.choices.activated.connect(self.open_item)
        panel.addWidget(row((self.choices, 1), button("Open local copy", self.open_copy)))
        self.tree = QTreeView()
        self.tree.setAccessibleName("Snapshot contents")
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.setTextElideMode(Qt.ElideMiddle)
        self.tree.setStyleSheet(
            "QTreeView { background: white; border: 1px solid #dedfd8; }"
            "QTreeView::item { height: 26px; }"
            "QTreeView::item:selected { color: #20221f; background: #ffe1d6; }"
        )
        self.model = _Tree(self.tree)
        self.tree.setModel(self.model)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Fixed)
        self.tree.header().resizeSection(1, 126)
        panel.addWidget(self.tree, 1)
        self.open_with_button = button("Open with…", self.choose_app, "outline", "open")
        self.open_with_button.setToolTip("Choose an app to read the selected file")
        open_with.attach(
            self.tree,
            lambda: self.choose_app(automatic=True),
            self.choose_app,
            self.open_with_button.isEnabled,
        )
        self.one = button("Save selected", lambda: self.export(True))
        self.all = button("Save all", self.export, "dark", "folder")
        self.meta = text("", "strong", True)
        panel.addWidget(row((self.meta, 1), self.open_with_button, self.one, self.all))
        self.tree.selectionModel().selectionChanged.connect(self.selection)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        layout.addWidget(self.bar)
        layout.addWidget(line())
        self.note = text("Choose a snapshot to browse files, or import a folder.", "muted", True)
        self.note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.stop = button("Close", self.reject)
        layout.addWidget(row((self.note, 1), self.stop))
        self.timer = QTimer(self)
        self.timer.setInterval(90)
        self.timer.timeout.connect(self.poll)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.reset_view()
        if self.choices.currentIndex():
            self.open_item()

    def selected(self):
        rows = self.tree.selectionModel().selectedRows()
        if rows:
            return self.model.nodes[rows[0].internalId()][0]

    def selection(self):
        entry = self.selected()
        self.one.setEnabled(entry is not None)
        self.open_with_button.setEnabled(entry is not None and entry.size is not None)

    def choose_app(self, *, automatic=False):
        entry = self.selected()
        if self.job or not self.snapshot or entry is None or entry.size is None:
            return
        file = folders.SnapshotFile(self.source, self.snapshot, entry)
        if not file.online:
            self.note.setText("Reconnect the storage locations and reopen the snapshot.")
            return
        choice = open_with.choose(self.parent(), file.name, automatic=automatic)
        if choice and not self.job and self.snapshot is file.snapshot and self.selected() is entry:
            self.open_request = file, choice
            self.accept()

    def refresh_paused(self, name=None):
        self.paused.clear()
        selected = None
        for record in jobs.pending(self.pool):
            if record.folder:
                label = (
                    f"{short(record.name, 42)}   ·   {amount(record.done)} of {amount(record.size)}"
                )
                self.paused.addItem(label, record)
                if record.name == name:
                    self.paused.setCurrentIndex(self.paused.count() - 1)
                    selected = record
        self.pending.setVisible(bool(self.paused.count()))
        return selected

    def reset_view(self):
        self.source = self.snapshot = None
        self.model.replace([])
        self.meta.clear()
        self.selection()
        self.all.setEnabled(False)

    def open_item(self):
        self.load(self.choices.currentData())

    def open_copy(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a trusted snapshot",
            "",
            "Borrow Space folder (*.bsfolder)",
            options=QFileDialog.DontResolveSymlinks,
        )
        if path:
            self.choices.setCurrentIndex(0)
            self.load(Path(path))

    def load(self, source):
        self.reset_view()
        if source is None:
            self.note.setText("Select a snapshot or import a folder.")
            return

        def loaded(snapshot):
            self.snapshot, self.source = snapshot, source
            self.model.replace(snapshot.entries)
            self.tree.expand(self.model.index(0, 0))
            self.meta.setText(f"{snapshot.files:,} files  ·  {amount(snapshot.payload)}")
            self.all.setEnabled(True)
            self.note.setText(
                "This local copy is unencrypted. Open or save only trusted files."
                if isinstance(source, Path)
                else "Select a file to open it read-only, or save a copy to a new destination."
            )

        self.start("Reading folder index", lambda tick: folders.browse(self.pool, source), loaded)

    def choose_folder(self):
        path = self.choose_directory("Choose a folder of ordinary, closed files")
        if not path:
            return
        name, ok = QInputDialog.getText(
            self, "Import folder", "Snapshot name in the library (.bsfolder)", text=path.name
        )
        if not ok or not name.strip():
            return
        if not name.casefold().endswith(folders.EXTENSION):
            name += folders.EXTENSION
        self.import_source(path, name)

    def resume_folder(self):
        record = self.paused.currentData()
        if record:
            path = self.choose_directory("Choose the original, unchanged folder")
            if path:
                self.import_source(path, record.name, record)

    def import_source(self, path, name, record=None):
        self.importing = name
        self.changed = True

        def action(tick):
            if record:
                return folders.resume_folder(self.pool, record, path, tick)
            return folders.import_folder(self.pool, path, tick, name=name)

        def imported(item):
            self.imported = item.id
            self.choices.addItem(short(item.name, 56), item)
            self.choices.setCurrentIndex(self.choices.count() - 1)
            self.load(item)

        self.start("Resuming folder" if record else "Importing folder", action, imported)

    def choose_directory(self, title):
        path = QFileDialog.getExistingDirectory(
            self,
            title,
            "",
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks,
        )
        return Path(path) if path else None

    def export(self, selected=False):
        if not self.snapshot:
            return
        key = None
        if selected:
            entry = self.selected()
            if entry is None:
                return
            key = entry.path
        directory = self.choose_directory("Save a readable copy in a private folder")
        if directory:
            self.start(
                "Saving and verifying",
                lambda tick: folders.export_folder(
                    self.pool,
                    self.source,
                    directory,
                    tick,
                    selected=key,
                    expected=self.snapshot.index_digest,
                ),
                lambda path: self.note.setText(f"Verified copy saved to {short(str(path), 110)}"),
            )

    def start(self, title, operation, done):
        if self.job:
            return

        def work(cancel, report):
            def tick(stage, done, total):
                if cancel():
                    raise Halt
                report((stage, done, total))

            return operation(tick)

        self.note.setText(title + "…")
        self.controls.setEnabled(False)
        self.stop.setText("Pause" if self.importing else "Stop")
        self.bar.setRange(0, 0)
        self.bar.show()
        self.after = done
        self.job = Worker(work)
        self.job.finished.connect(self.finished_job, Qt.QueuedConnection)
        self.timer.start()
        self.job.start()

    def poll(self):
        if self.job is None or self.job.stop.is_set():
            return
        progress = self.job.take_progress()
        if progress:
            phase, done, total = progress
            scanned = phase in ("Checking folder", "Rechecking folder")
            quantity = f"{done:,} entries" if scanned else amount(done)
            if total and not scanned:
                quantity += f" of {amount(total)}"
            self.note.setText(f"{phase}   ·   {quantity}")
            if total:
                self.bar.setRange(0, 1000)
                self.bar.setValue(min(1000, 1000 * done // total))

    @Slot()
    def finished_job(self):
        job, self.job = self.job, None
        callback, self.after = self.after, None
        self.timer.stop()
        self.bar.hide()
        self.stop.setText("Close")
        self.stop.setEnabled(True)
        self.controls.setEnabled(True)
        job.work = None
        error, job.error = job.error, None
        job.deleteLater()
        importing, self.importing = self.importing, None
        paused = self.refresh_paused(importing) if importing else None
        if paused and error:
            message = (
                f"Paused. {amount(paused.done)} checked. Choose Resume with the original "
                "folder or discard the import in Tools → Transfers."
            )
            self.note.setText(message)
            if not isinstance(error, Halt):
                detail = str(error) if isinstance(error, (OSError, ValueError)) else message
                self.parent().parent().warn(detail)
        elif importing and isinstance(error, Halt):
            self.note.setText(
                "Stopped before a checkpoint was created. Choose Import folder again."
            )
        elif isinstance(error, Halt):
            self.note.setText(
                "Stopped. Originals are unchanged. Check the destination for incomplete folders."
            )
        elif error is not None:
            self.note.setText("Unable to finish. Check the folder and storage locations.")
            self.parent().parent().warn(
                str(error) if isinstance(error, (OSError, ValueError)) else self.note.text()
            )
        else:
            callback(job.result)

    def done(self, result):
        if self.job:
            self.job.stop.set()
            self.stop.setEnabled(False)
            self.note.setText(
                "Pausing after the current batch…"
                if self.importing
                else "Stopping after the current file…"
            )
            return
        super().done(result)


def open_folders(parent):
    if parent.job or parent.mount or parent.bridge:
        return
    dialog = Folders(parent)
    if dialog.exec() and dialog.open_request:
        # The drive owns access and refreshes after closing it, including new imports.
        entry, choice = dialog.open_request
        parent.open_file(as_folder=False, choice=choice, entry=entry)
    elif dialog.imported:
        parent.refresh("Folder stored. Back up the updated library.", select_id=dialog.imported)
    elif dialog.changed:
        parent.refresh()
    dialog.deleteLater()
