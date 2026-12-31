"""Exercise the rule picker, scheduling and replacement with the real Qt worker."""

from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QListWidget

from borrowspace import storage
from borrowspace.journal import Journal
from borrowspace.pool import balance_ui, dialog
from borrowspace.pool.blocks import BLOCK, OVERHEAD
from borrowspace.pool.organize import Form
from borrowspace.window import Window

UNIT = BLOCK + OVERHEAD


@pytest.fixture
def ui(qtbot, monkeypatch, tmp_path):
    root = tmp_path.resolve()
    folders = [root / name for name in ("source", "target", "other")]
    for folder in folders:
        folder.mkdir()

    def volume(path):
        folder = next((d for d in folders if path.is_relative_to(d)), root)
        return storage.Volume(folder, folder.name, folder.name, 10**9, 10**10, "test")

    monkeypatch.setattr(storage, "list_volumes", lambda: [])
    monkeypatch.setattr(storage, "volume", volume)
    monkeypatch.setattr(storage, "volume_key", lambda path: volume(path).key)
    window = Window(Journal(root / "profile" / "sessions.sqlite"), animate=False)
    errors = []
    monkeypatch.setattr(window, "warn", lambda msg: errors.append(str(msg)))
    qtbot.addWidget(window)
    panel = dialog.VirtualDrive(window)
    qtbot.addWidget(panel)
    panel.show()

    def finish():
        qtbot.waitUntil(lambda: panel.job is None, timeout=20000)
        assert not errors

    finish()
    drives = [panel.pool.add_drive(folder, 4 * UNIT) for folder in folders]
    panel.pool.set_policy("local")
    file = root / "video.dat"
    file.write_bytes(b"x" * (2 * BLOCK))
    item = panel.pool.store(file)
    panel.refresh()
    finish()
    return SimpleNamespace(
        panel=panel,
        drives=drives,
        file=file,
        item=item,
        root=root,
        errors=errors,
        finish=finish,
        controller=panel.balancing,
    )


def _forms(monkeypatch, *, automatic, accept=True):
    seen = []

    def review(form):
        seen.append(form.windowTitle().split(" · ")[0])
        if seen[-1] == "Balance storage":
            combo = form.findChild(QComboBox)
            choices = form.findChild(QListWidget)
            combo.setCurrentIndex(0)
            assert choices.item(0).isHidden() and not choices.item(1).isHidden()
            choices.item(1).setCheckState(Qt.Checked)
            floor = next(
                s for s in form.findChildren(QDoubleSpinBox) if "source" in s.accessibleName()
            )
            floor.setValue(0.003)
            form.findChild(QCheckBox).setChecked(automatic)
            return 1
        assert form.findChild(QListWidget).count() == 1
        return int(accept)

    monkeypatch.setattr(Form, "exec", review)
    return seen


def test_rule_review_and_kit_gate(ui, monkeypatch):
    seen = _forms(monkeypatch, automatic=True)
    ui.panel.overview.balance.click()
    assert "Versioned kits" in ui.errors.pop()
    assert seen == ["Balance storage"] and not ui.controller.timer.isActive()
    seen = _forms(monkeypatch, automatic=False, accept=False)
    ui.controller.configure()
    ui.finish()
    assert seen == ["Balance storage", "Review balance"]
    assert ui.panel.pool.drives()[0].used == 2 * UNIT
    _forms(monkeypatch, automatic=False)
    ui.controller.configure()
    ui.finish()
    assert [d.used for d in ui.panel.pool.drives()] == [UNIT, UNIT, 0]
    assert not ui.controller.timer.isActive()


def test_rule_waits_for_idle_and_stops_on_close(ui, qtbot, monkeypatch):
    panel = ui.panel
    controller = ui.controller
    panel.pool.enable_backups(ui.root, "disposable kit password")
    seen = _forms(monkeypatch, automatic=True)
    controller.configure()
    ui.finish()
    assert seen == ["Balance storage", "Review automatic balance"]
    assert controller.timer.isActive()
    assert [d.used for d in panel.pool.drives()] == [UNIT, UNIT, 0]
    extra = ui.root / "another.dat"
    extra.write_bytes(b"b" * BLOCK)
    panel.pool.store(extra)
    for field in ("mount", "bridge", "job"):
        with monkeypatch.context() as patch:
            sentinel = object()
            patch.setattr(panel, field, sentinel)
            controller.check()
            assert controller.timer.isActive() and getattr(panel, field) is sentinel
    popup = QDialog(panel)
    popup.setModal(True)
    popup.show()
    qtbot.waitUntil(popup.isVisible)
    controller.check()
    assert controller.timer.isActive() and not panel.job
    popup.close()
    controller.check()
    ui.finish()
    assert [d.used for d in panel.pool.drives()] == [UNIT, 2 * UNIT, 0]
    assert not panel.pool.needs_backup() and controller.timer.isActive()
    panel.reject()
    assert not controller.rule and not controller.timer.isActive()


def test_pending_remount_for_unrelated_device_does_not_suspend_rule(ui, monkeypatch):
    panel = ui.panel
    other = ui.drives[2]
    other.root.rename(other.folder / "detached")
    panel.remount.pending = True
    panel.pool.enable_backups(ui.root, "disposable kit password")
    panel.refresh()
    ui.finish()
    assert panel.remount.pending and not panel.drives[2].online
    _forms(monkeypatch, automatic=True)
    ui.controller.configure()
    ui.finish()
    assert ui.controller.timer.isActive()
    extra = ui.root / "second.dat"
    extra.write_bytes(b"x" * BLOCK)
    panel.pool.store(extra)
    ui.controller.check()
    ui.finish()
    assert panel.remount.pending and not panel.mount
    assert [d.used for d in panel.pool.drives()] == [UNIT, 2 * UNIT, 0]
    assert ui.controller.timer.isActive()


def test_rule_stops_if_kit_changes(ui, monkeypatch):
    panel = ui.panel
    panel.pool.enable_backups(ui.root, "disposable kit password")
    _forms(monkeypatch, automatic=True)
    ui.controller.configure()
    ui.finish()
    assert ui.controller.timer.isActive()
    panel.pool.enable_backups(ui.root, "new disposable kit password")
    ui.controller.check()
    assert not ui.controller.timer.isActive() and not ui.controller.rule
    assert not panel.job


def test_replace_requires_confirmation(ui, monkeypatch):
    panel = ui.panel
    messages = []

    def choose(form):
        source, dest = form.findChildren(QComboBox)
        source.setCurrentIndex(0)
        assert dest.count() == 2 and dest.currentData().id == ui.drives[1].id
        return 1

    def confirm(*args):
        messages.append(args[-1])
        return len(messages) > 1

    monkeypatch.setattr(Form, "exec", choose)
    monkeypatch.setattr(balance_ui, "confirm", confirm)
    panel.overview.replace.click()
    ui.finish()
    assert len(messages) == 1 and panel.pool.drives()[0].used == 2 * UNIT
    panel.overview.replace.click()
    ui.finish()
    assert len(messages) == 2 and len(panel.pool.drives()) == 2
    current = panel.pool.get(ui.item.id)
    assert panel.pool.read(current, 0, current.size) == ui.file.read_bytes()
    assert not panel.pool.pending_cleanup()
