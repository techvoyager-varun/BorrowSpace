"""Direct browser handoff never starts a real browser or changes OS associations."""

from contextlib import closing
from pathlib import PurePosixPath
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from borrowspace import viewers
from borrowspace.journal import Journal
from borrowspace.wireless.access import Access


@pytest.fixture
def journal(tmp_path, monkeypatch):
    monkeypatch.setattr(viewers.desktop, "handlers", lambda name: [])
    monkeypatch.setattr(viewers.desktop, "default_handler", lambda name: None)
    return Journal(tmp_path / "sessions.sqlite")


@pytest.fixture
def edge(tmp_path, monkeypatch):
    monkeypatch.setattr(viewers, "sys", SimpleNamespace(platform="win32"))
    for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        monkeypatch.setenv(variable, str(tmp_path))
    path = tmp_path / "Microsoft/Edge/Application/msedge.exe"
    path.parent.mkdir(parents=True)
    path.touch(mode=0o700)
    return path


@pytest.mark.parametrize("suffix", [".pdf", ".png", ".txt", ".log", ".mp4", ".webm", ".mp3"])
def test_browser_stream_receives_only_one_local_url(journal, edge, monkeypatch, suffix):
    name = "Résumé & photos #1" + suffix.upper()
    browser = viewers.program(edge, suffix)
    assert browser.browser and browser.streams
    assert viewers.options(journal, name).apps == [browser]
    process = Mock()
    monkeypatch.setattr(viewers, "QProcess", lambda: process)
    with closing(Access(name, 3, Mock()).start()) as file:
        viewers.launch(browser, file, None)
        process.setProgram.assert_called_once_with(str(edge))
        process.setArguments.assert_called_once_with([file.url])
        file.read.assert_not_called()


def test_browser_default_and_legacy_choices_require_explicit_link_consent(
    journal, edge, monkeypatch
):
    key = str(edge).upper()
    monkeypatch.setattr(viewers.desktop, "handlers", lambda name: [(key, "Microsoft Edge")])
    monkeypatch.setattr(viewers.desktop, "default_handler", lambda name: key)
    options = viewers.options(journal, "report.pdf")
    assert options.apps == [options.default] and options.default.browser
    assert options.automatic(".pdf") is None
    for kind in ("program", "desktop"):
        viewers.remember(journal, ".pdf", viewers.Viewer(kind, str(edge), "Microsoft Edge"))
        assert viewers.options(journal, "report.pdf").automatic(".pdf") is None
    viewers.remember(journal, ".pdf", options.default)
    assert viewers.options(journal, "next.PDF").automatic(".pdf") == options.default
    assert viewers.options(journal, "notes.txt").automatic(".txt") is None
    edge.unlink()
    assert viewers.options(journal, "next.pdf").automatic(".pdf") is None


@pytest.mark.parametrize("suffix", [".cmd", ".svg", ".html", ".zip", ".docx", ".unknown", ""])
def test_attachment_and_active_types_never_sent_to_browser(journal, edge, monkeypatch, suffix):
    assert viewers.options(journal, "file" + suffix).apps == []
    assert not viewers.program(edge, suffix).streams
    launch = Mock()
    monkeypatch.setattr(viewers, "_start", launch)
    with pytest.raises(ValueError):
        viewers.launch(viewers.program(edge, ".pdf"), SimpleNamespace(name="file" + suffix), None)
    launch.assert_not_called()


def test_executable_name_or_browser_label_alone_cannot_receive_links(journal, edge, monkeypatch):
    fake = edge.parents[3] / "msedge.exe"
    fake.touch(mode=0o700)
    key = str(fake)
    monkeypatch.setattr(viewers.desktop, "handlers", lambda name: [(key, "Microsoft Edge")])
    options = viewers.options(journal, "report.pdf")
    assert [app.key for app in options.apps if app.streams] == [str(edge)]
    assert not viewers.program(fake, ".pdf").streams
    forged = viewers.Viewer("browser", key, "Microsoft Edge")
    viewers.remember(journal, ".pdf", forged)
    assert viewers.options(journal, "report.pdf").preferred is None
    with pytest.raises(ValueError):
        viewers.launch(forged, SimpleNamespace(name="report.pdf"), None)


@pytest.mark.parametrize(
    ("platform", "path", "handler"),
    [
        ("darwin", "/Applications/Safari.app", "/Applications/Safari.app"),
        ("darwin", "/Applications/Brave Browser.app", "/Applications/Brave Browser.app"),
        ("linux", "/usr/bin/google-chrome", "google-chrome.desktop"),
        ("linux", "/usr/bin/firefox", "firefox_firefox.desktop"),
        ("linux", "/usr/bin/microsoft-edge", "microsoft-edge.desktop"),
        ("linux", "/usr/bin/brave-browser", "brave-browser.desktop"),
    ],
)
def test_unix_browser_association_and_discovery_share_one_entry(
    journal, monkeypatch, platform, path, handler
):
    monkeypatch.setattr(viewers, "sys", SimpleNamespace(platform=platform))
    paths = Mock(side_effect=PurePosixPath)
    paths.home.return_value = PurePosixPath("/Users/example")
    monkeypatch.setattr(viewers, "Path", paths)
    installed = {path, path.replace("/usr/bin/", "/snap/bin/")}
    monkeypatch.setattr(viewers, "_program", lambda app: str(app) in installed)
    monkeypatch.setattr(viewers.desktop, "handlers", lambda name: [(handler, "Web browser")])
    monkeypatch.setattr(viewers.desktop, "default_handler", lambda name: handler)
    options = viewers.options(journal, "report.pdf")
    assert options.apps == [options.default]
    assert options.default.browser and options.default.key == path
    assert options.automatic(".pdf") is None
    viewers.remember(journal, ".pdf", options.default)
    assert viewers.options(journal, "next.PDF").automatic(".pdf") == options.default
