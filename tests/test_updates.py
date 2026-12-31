"""Installer budgets and priority restores with a real journal and temporary files."""

from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton

from borrowspace import storage
from borrowspace.engine import Engine, preview
from borrowspace.journal import Journal
from borrowspace.transfer import Conflict
from borrowspace.updates import (
    Requirements,
    RestorePicker,
    UpdatePlan,
    forecast,
    review_return,
    smallest_first,
)
from borrowspace.views import GB, MoveTable
from borrowspace.window import Window


@pytest.mark.parametrize(
    ("free", "peak", "growth", "margin", "move", "short", "after"),
    [
        (8, 32, 11, 0, 24, 3, -3),
        (8, 32, 11, 2, 26, 5, -3),
        (8, 32, 8, 0, 24, 0, 0),
        (8, 32, 1, 2, 26, 0, 7),
        (8, 32, None, 0, 24, None, None),
        (9, 7, 2, 0, 0, 0, 7),
        (9, 9, 9, 1, 1, 1, 0),
    ],
)
def test_peak_and_permanent_requirements(free, peak, growth, margin, move, short, after):
    plan = forecast(free=free, total=100, peak=peak, growth=growth, margin=margin)
    assert plan.to_move == move and plan.return_gap == short
    assert plan.possible_peak and plan.after_return == after
    assert plan.after_install == (None if growth is None else free + move - growth)


def test_forecast_refuses_inconsistent_sizes():
    impossible = forecast(free=3, total=9, peak=8, margin=2, growth=3)
    assert not impossible.possible_peak and impossible.after_install is None
    for args in (dict(free=-1), dict(free=True), dict(margin=-1), dict(growth=10), dict(free=20)):
        with pytest.raises(ValueError):
            forecast(**dict({"free": 5, "total": 15, "peak": 9}, **args))


@pytest.fixture
def disks(monkeypatch, tmp_path):
    root = tmp_path.resolve()
    src, spare = root / "home-disk", root / "spare-disk"
    src.mkdir()
    spare.mkdir()
    disks = {
        path: storage.Volume(path, path.name, path.name, 8 * GB, 100 * GB, "test")
        for path in (src, spare)
    }

    def volume(path):
        return next(disk for drive, disk in disks.items() if path.is_relative_to(drive))

    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    monkeypatch.setattr(storage, "list_volumes", lambda: list(disks.values()))
    folder = src / "ordinary"
    folder.mkdir()
    return src, spare, folder, disks


def start(disks):
    src, spare, folder, _ = disks
    original = {}
    for n in range(1, 6):
        path = folder / f"part {n}.txt"
        original[path] = bytes([n]) * (n * 1000)
        path.write_bytes(original[path])
    plan = preview(
        folder, list(original), [spare], sum(map(len, original.values())), additional=True
    )
    db = Journal(src.parent / "journal.db")
    engine = Engine(db)
    engine.start(plan)
    parked = engine.run()
    assert parked.phase == "parked" and not parked.errors
    return db, parked, original


def test_partial_restore_survives_restart_and_keeps_map_until_completion(disks):
    db, parked, original = start(disks)
    events = []
    first = {1, 4}
    partial = Engine(db).restore_selected(parked, first, progress=events.append)
    assert partial.phase == "restoring" and not partial.errors
    assert events[-1].count == 2
    assert events[-1].completed == events[-1].total == sum(parked.moves[i].size for i in first)
    assert all(p.index in {1, 2} for p in events)
    for n, m in enumerate(partial.moves):
        if n in first:
            assert m.state == "home" and Path(m.src).read_bytes() == original[Path(m.src)]
            assert not Path(m.dst).exists()
        else:
            assert m.state == "parked" and not Path(m.src).exists()
            assert Path(m.dst).read_bytes() == original[Path(m.src)]
    assert list(disks[1].rglob("RESTORE.json"))
    assert not db.history()
    reopened = Engine(Journal(db.path))
    with pytest.raises(Conflict, match="changed"):
        reopened.restore_selected(parked, [0])
    with pytest.raises(Conflict, match="Select only"):
        reopened.restore_selected(partial, [1])
    partial = reopened.restore_selected(partial, [2])
    assert partial.phase == "restoring" and partial.moves[2].state == "home"
    result = reopened.run(restore=True)
    assert result.phase == "done" and not db.get()
    assert all(p.read_bytes() == raw for p, raw in original.items())
    assert not list(disks[1].iterdir())
    assert db.history() == [(parked.created, parked.size, 5)]


def test_selected_restore_rejects_invalid_rows_and_can_be_paused(disks):
    db, parked, original = start(disks)
    engine = Engine(db)
    for indices in ([], [-1], [100], [1.1], [True]):
        with pytest.raises(Conflict):
            engine.restore_selected(parked, indices)
    assert db.get() == parked
    paused = engine.restore_selected(parked, [1, 3], cancel=lambda: True)
    assert paused.phase == "restoring" and paused.moves == parked.moves
    all_done = engine.restore_selected(paused, range(5))
    assert all_done.phase == "done"
    assert all(p.read_bytes() == raw for p, raw in original.items())


def test_priority_restore_failed_then_resumed(disks):
    db, parked, original = start(disks)
    engine = Engine(db)
    src, _, _, volumes = disks
    volumes[src] = replace(volumes[src], free=0)
    failed = engine.restore_selected(parked, [4])
    assert len(failed.errors) == 1 and failed.moves[4].issue
    assert failed.moves[4].state == "parked"
    assert all(not f.exists() for f in original)
    volumes[src] = replace(volumes[src], free=parked.size)
    assert engine.run(restore=True).phase == "done"
    assert all(p.read_bytes() == raw for p, raw in original.items())


def test_calculator_rounds_up_measures_changes_and_applies_without_moving(
    qtbot, disks, monkeypatch
):
    src, _, folder, volumes = disks
    volumes[src] = replace(volumes[src], free=8 * GB - 1)
    window = Window(Journal(src.parent / "app.db"), animate=False)
    qtbot.addWidget(window)
    window.set_folder(str(folder))
    panel = UpdatePlan(window)
    qtbot.addWidget(panel)
    panel.peak.setValue(32)
    assert panel.goal == 24 * GB + 1_000_000
    assert "uncertain" in panel.returning.text()
    panel.known.setChecked(True)
    panel.growth.setValue(11)
    assert "3 GB" in panel.returning.text()
    volumes[src] = replace(volumes[src], free=10 * GB)
    panel.apply.click()
    assert panel.goal == 22 * GB and not panel.result()
    assert "changed" in panel.space.text()
    assert "1 GB" in panel.returning.text()
    volumes[src] = replace(volumes[src], key="another")
    panel.measure()
    assert not panel.apply.isEnabled()
    volumes[src] = replace(volumes[src], key=src.name)

    def choose(dialog):
        dialog.peak.setValue(40)
        dialog.use()
        return dialog.result()

    monkeypatch.setattr(UpdatePlan, "exec", choose)
    window.calculator.click()
    assert window.target.value() == 30
    assert not window.db.get() and not list(folder.iterdir())


def test_sorted_ui_restores_only_selected_then_reports_remaining(qtbot, disks):
    db, parked, original = start(disks)
    window = Window(db, animate=False)
    qtbot.addWidget(window)
    window.show()

    def get(label):
        return next(b for b in window.current.findChildren(QPushButton) if b.text() == label)

    table = window.current.findChild(MoveTable)
    table.sortByColumn(0, Qt.DescendingOrder)
    table.selectRow(0)
    selected = next(table.selected_files())
    assert get("Restore selected").isEnabled()
    get("Restore selected").click()
    qtbot.waitUntil(lambda: not window.busy, timeout=30000)
    assert Path(selected.src).read_bytes() == original[Path(selected.src)]
    assert sum(p.exists() for p in original) == 1
    assert db.get().phase == "restoring"
    get("Refresh").click()
    assert any(label.text() == "REMAINING" for label in window.current.findChildren(QLabel))
    get("Resume restore").click()
    qtbot.waitUntil(lambda: not window.busy, timeout=30000)
    assert not db.get()
    assert all(p.read_bytes() == data for p, data in original.items())


def test_estimate_uses_actual_whole_files_and_keeps_extra_space(disks):
    _, job, _ = start(disks)
    # The plan moves 15 KB even though the estimate needed 14 KB.
    budget = Requirements(peak=20_000, growth=15_000, margin=2_000)
    result = review_return(job, budget, free=8_000)
    assert "8 KB" in result and "3 of 5" in result
    assert "unknown" in review_return(job, replace(budget, growth=None), free=8_000)
    with pytest.raises(ValueError, match="Free space changed"):
        review_return(job, budget, free=6_000)
    assert not smallest_first(job.moves, 999)
    order = smallest_first(job.moves, 6_000)
    assert [job.moves[i].size for i in order] == [1_000, 2_000, 3_000]
    altered = tuple(
        replace(m, state="home")
        if m.size == 1000
        else replace(m, issue="Paused")
        if m.size == 2000
        else m
        for m in job.moves
    )
    assert [altered[i].size for i in smallest_first(altered, 6_000)] == [3000]


def test_review_shows_count_and_stale_drive_blocks_approval(qtbot, disks, monkeypatch):
    src, spare, folder, volumes = disks
    for n in (1, 2):
        (folder / f"part {n}.txt").write_bytes(b"x" * n * 1_000_000)
    window = Window(Journal(src.parent / "app.db"), animate=False)
    qtbot.addWidget(window)
    window.set_folder(str(folder))
    window.toggle(spare.name, spare, True)
    errors = []
    monkeypatch.setattr(window, "warn", lambda error: errors.append(str(error)))

    def choose(dialog):
        dialog.peak.setValue(8.003)
        dialog.known.setChecked(True)
        dialog.growth.setValue(8.001)
        assert "2 MB" in dialog.returning.text()
        dialog.use()
        return dialog.result()

    monkeypatch.setattr(UpdatePlan, "exec", choose)
    window.calculator.click()
    window.build_plan()
    qtbot.waitUntil(lambda: not window.busy, timeout=30000)
    assert not errors
    assert any("1 of 2" in label.text() for label in window.current.findChildren(QLabel))
    reviewed = window.current.findChild(MoveTable).entries.job
    volumes[src] = replace(volumes[src], free=8 * GB - 1)
    window.transfer(False, reviewed)
    qtbot.waitUntil(lambda: not window.busy, timeout=30000)
    assert "Free space changed" in errors[0]
    assert not window.db.get() and len(list(folder.iterdir())) == 2
    window.target.setValue(2)
    assert window.update_requirements is None


def test_picker_rechecks_space_and_only_selects_correct_sorted_rows(qtbot, disks, monkeypatch):
    db, job, originals = start(disks)
    src, _, _, volumes = disks
    volumes[src] = replace(volumes[src], free=6000)
    window = Window(db, animate=False)
    qtbot.addWidget(window)
    window.show()
    table = window.current.findChild(MoveTable)
    table.sortByColumn(0, Qt.DescendingOrder)
    panel = RestorePicker(window, job)
    qtbot.addWidget(panel)
    assert len(panel.chosen) == 3
    panel.margin.setValue(0.001)
    assert not panel.apply.isEnabled()
    panel.margin.setValue(0)
    volumes[src] = replace(volumes[src], free=3000)
    panel.apply.click()
    assert not panel.result() and len(panel.chosen) == 2 and "changed" in panel.space.text()
    volumes[src] = replace(volumes[src], key="replacement")
    panel.measure()
    assert not panel.apply.isEnabled() and not panel.chosen
    volumes[src] = replace(volumes[src], key=src.name)

    def click(picker):
        picker.apply.click()
        return picker.result()

    monkeypatch.setattr(RestorePicker, "exec", click)
    buttons = {b.text(): b for b in window.current.findChildren(QPushButton)}
    buttons["What fits?"].click()
    assert sorted(m.size for m in table.selected_files()) == [1000, 2000]
    assert any(
        "2 files selected · 3 KB" in label.text() for label in window.current.findChildren(QLabel)
    )
    assert not any(file.exists() for file in originals)
    buttons["Restore selected"].click()
    qtbot.waitUntil(lambda: not window.busy, timeout=30000)
    assert all(file.exists() == (len(raw) <= 2000) for file, raw in originals.items())
    assert db.get().phase == "restoring"
    window.current.findChild(MoveTable).selectAll()
    new_buttons = {b.text(): b for b in window.current.findChildren(QPushButton)}
    assert not new_buttons["Restore selected"].isEnabled()
