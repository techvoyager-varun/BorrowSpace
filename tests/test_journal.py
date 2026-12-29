from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from borrowspace.journal import Journal, Move, Session


def test_journal_reopens_and_protects_pending_sessions(tmp_path):
    db = tmp_path / "sessions.sqlite"
    j = Journal(db)
    assert j.get() is None
    move = Move("Résumé/文件.mov", "dst", "B", "/disk", 25, 123, str(2**94))
    s = Session.new(Path("work"), SimpleNamespace(key="A", root="/"), 50, [move])
    j.begin(s)
    with pytest.raises(ValueError, match="active"):
        j.begin(replace(s, id="other"))
    j.record(s.id, 0, replace(move, state="parked", digest="sample"))
    reloaded = Journal(db)
    reloaded.forget_completed()
    assert reloaded.get().parked == 25
    assert reloaded.get().moves[0].src == move.src
    reloaded.change(s.id, "done")
    assert j.get() is None
    assert j.get(s.id).phase == "done"
    assert j.history()[0][2] == 1
    j.forget_completed()
    assert not j.history()
    assert j.get(s.id) is None
