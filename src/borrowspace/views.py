"""Selectable file previews and the self-contained demonstration dataset."""

from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QProgressBar, QTableView

from .journal import Move, Session
from .planner import plan
from .widgets import amount

GB = 10**9


def sample():
    names = [
        "City walk.mp4",
        "Interview.mov",
        "Field notes.mp4",
        "Exhibition.mov",
        "Take 01.mp4",
        "Take 02.mp4",
    ]
    sizes = [7, 6, 4, 3, 2, 2]
    result = plan(sizes, [12, 12], 24)
    moves = tuple(
        Move(
            "Projects/" + names[i],
            "Drive " + ("A" if d == 0 else "B") + "/" + names[i],
            str(d),
            "Drive " + ("A" if d == 0 else "B"),
            sizes[i] * GB,
            0,
            "demo",
        )
        for i, d in sorted(result.items())
    )
    return Session("example", 0, "Projects", "example", "Laptop", 30 * GB, moves)


def meter(value, role=""):
    p = QProgressBar()
    p.setRange(0, 1000)
    p.setValue(round(1000 * value))
    p.setTextVisible(False)
    p.setObjectName(role)
    return p


class MoveModel(QAbstractTableModel):
    def __init__(self, job, review, parent=None):
        super().__init__(parent)
        self.job = job
        self.review = review
        self.cols = ["Original file", "Size", "Spare drive", "Status"]
        self.order = list(range(len(job.moves)))
        self.rows = self.order
        self.query = ""
        self._names = None

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 4

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.cols[section]
        return None

    def _folded_names(self):
        # Sessions are immutable. Only build search keys if a name sort or
        # filter needs them, then reuse them on subsequent keystrokes.
        if self._names is None:
            self._names = [m.src.casefold() for m in self.job.moves]
        return self._names

    def _visible_rows(self):
        if not self.query:
            return self.order
        names = self._folded_names()
        return [i for i in self.order if self.query in names[i]]

    def filter(self, query):
        query = query.casefold().strip()
        if query == self.query:
            return
        self.beginResetModel()
        self.query = query
        self.rows = self._visible_rows()
        self.endResetModel()

    def sort(self, col, order=Qt.AscendingOrder):
        if not 0 <= col < len(self.cols):
            return

        moves = self.job.moves
        names = self._folded_names() if col == 0 else None

        def key(i):
            if col == 0:
                return names[i]
            m = moves[i]
            if col == 1:
                return m.size
            if col == 2:
                return m.mount
            return not m.issue, m.state

        self.beginResetModel()
        self.order.sort(key=key, reverse=order == Qt.DescendingOrder)
        self.rows = self._visible_rows()
        self.endResetModel()

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        m = self.job.moves[self.rows[index.row()]]
        if role == Qt.ToolTipRole:
            return "\n".join(filter(None, (m.src, m.dst, m.issue)))
        if index.column() == 3 and role == Qt.ForegroundRole:
            return QColor("#ad3516" if m.issue else "#16684c")
        if role != Qt.DisplayRole:
            return None
        if index.column() == 0:
            return str(Path(m.src).relative_to(self.job.folder))
        if index.column() == 1:
            return amount(m.size)
        if index.column() == 2:
            return m.mount
        if m.issue:
            return "Needs attention"
        # A crash can occur after publishing a copy and before updating
        # its row. The saved digest lets Resume reconcile both locations.
        if (m.state == "pending" and m.digest) or (
            m.state == "parked" and self.job.phase == "restoring"
        ):
            return "Resume to verify"
        return {
            "home": "Restored",
            "untouched": "Never moved",
            "pending": "Ready" if self.review else "Waiting",
            "parked": "On spare drive",
        }[m.state]


class MoveTable(QTableView):
    def __init__(self, job, review):
        super().__init__()
        self.entries = MoveModel(job, review, self)
        self.setModel(self.entries)
        self.setAccessibleName("Planned files" if review else "Session files")
        self.setShowGrid(False)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setTextElideMode(Qt.ElideMiddle)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(39)
        header = self.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        self.setColumnWidth(1, 110)
        self.setColumnWidth(2, 145)
        self.setColumnWidth(3, 168)
        self.setMinimumHeight(142)
        # Enabling sorting immediately sorts by the header's current column.
        issues = any(m.issue for m in job.moves)
        header.setSortIndicator(
            3 if issues else 1, Qt.AscendingOrder if issues else Qt.DescendingOrder
        )
        self.setSortingEnabled(True)

    def selected_files(self):
        # Whole-row selections stay compact in Qt, even after Ctrl+A. Avoid
        # creating a QModelIndex for every file just to inspect the first one.
        moves, rows = self.entries.job.moves, self.entries.rows
        for block in self.selectionModel().selection():
            for row in range(block.top(), block.bottom() + 1):
                yield moves[rows[row]]
