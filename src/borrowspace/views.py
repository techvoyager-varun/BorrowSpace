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
    def __init__(self, job, review):
        super().__init__()
        self.job = job
        self.review = review
        self.cols = ["Original file", "Size", "Spare drive", "Status"]
        self.rows = list(range(len(job.moves)))
        self.order = list(self.rows)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 4

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.cols[section]
        return None

    def filter(self, query):
        self.beginResetModel()
        q = query.casefold().strip()
        self.rows = [i for i in self.order if q in self.job.moves[i].src.casefold()]
        self.endResetModel()

    def sort(self, col, order=Qt.AscendingOrder):
        if col < 0:
            return

        def key(i):
            m = self.job.moves[i]
            return (m.src.casefold(), m.size, m.mount, (not m.issue, m.state))[col]

        self.beginResetModel()
        self.order.sort(key=key, reverse=order == Qt.DescendingOrder)
        self.rows.sort(key=key, reverse=order == Qt.DescendingOrder)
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
        state = (
            "Needs attention"
            if m.issue
            else {
                "home": "Restored",
                "untouched": "Never moved",
                "pending": "Ready" if self.review else "Waiting",
                "parked": "On spare drive",
            }[m.state]
        )
        return (str(Path(m.src).relative_to(self.job.folder)), amount(m.size), m.mount, state)[
            index.column()
        ]


class MoveTable(QTableView):
    def __init__(self, job, review):
        super().__init__()
        self.entries = MoveModel(job, review)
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
        self.setSortingEnabled(True)
        self.sortByColumn(
            3 if job.errors else 1, Qt.AscendingOrder if job.errors else Qt.DescendingOrder
        )

    def selected_files(self):
        return [
            self.entries.job.moves[self.entries.rows[i.row()]]
            for i in self.selectionModel().selectedRows()
        ]
