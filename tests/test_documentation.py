"""Check the links and download instructions that ship with the repository."""

import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from borrowspace import __version__

ROOT = Path(__file__).resolve().parents[1]
DOCS = sorted([*ROOT.glob("*.md"), *ROOT.glob("docs/*.md"), *ROOT.glob(".github/**/*.md")])
LINK = re.compile(r'(?:\]\(|(?:href|src)=")([^")\s]+)')


def test_guides_link_to_existing_files_and_sections():
    for page in DOCS:
        for href in LINK.findall(page.read_text(encoding="utf-8")):
            link = urlsplit(href)
            if link.scheme:
                assert link.scheme == "https", (page.name, href)
                continue
            target = (page.parent / unquote(link.path)).resolve() if link.path else page
            assert target.is_relative_to(ROOT) and target.exists(), (page.name, href)
            if link.fragment and target.suffix == ".md":
                headings = re.findall(
                    r"^#+ (.*)$", target.read_text(encoding="utf-8"), re.MULTILINE
                )
                anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
                assert link.fragment in anchors, (page.name, href)


def test_downloads_match_published_site_and_build_outputs_match_source():
    stable = json.loads((ROOT / "site/package.json").read_text(encoding="utf-8"))["version"]
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    # During preview development users must still be directed to real downloads.
    assert re.search(r"^## \[([\d.]+)\]", changelog, re.M)[1] == stable
    if changelog.split("## ", 2)[1].startswith("Unreleased\n"):
        # An ordinary maintenance build must still accept the next stable
        # update. Reserving its version early would suppress the update.
        assert __version__ == stable
    if stable != __version__:
        assert changelog.split("## ", 2)[1].startswith(f"{__version__} · Unreleased\n")
        assert tuple(map(int, stable.split("."))) < tuple(map(int, __version__.split(".")))
    release = f"/releases/download/v{stable}/"
    for suffix in (
        "windows-x64-setup.exe",
        "windows-x64.zip",
        "linux-x64.tar.gz",
        "macos-universal2.zip",
    ):
        name = f"BorrowSpace-{stable}-{suffix}"
        for file in ("README.md", "docs/INSTALL.md", "site/index.html"):
            assert release + name in (ROOT / file).read_text(encoding="utf-8"), file
        build = (ROOT / "docs/BUILD.md").read_text(encoding="utf-8")
        assert name in build
        assert f"BorrowSpace-{__version__}-{suffix}" in build.split("## App names")[0]
    guide = (ROOT / "docs/INSTALL.md").read_text(encoding="utf-8")
    assert release + "SHA256SUMS.txt" in guide
    assert "#verify" in guide and "Check my download" in guide
    assert "powershell" not in guide.lower() and "```" not in guide
    assert guide.index("windows-x64-setup.exe") < guide.index("windows-x64.zip")
    assert f"/releases/tag/v{stable}" in changelog


def test_guides_refer_to_existing_site_sections_and_downloadable_videos():
    """Catch missing fragment targets, which an HTTP status check cannot detect."""
    site = ROOT / "site"
    html = (site / "index.html").read_text(encoding="utf-8")
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    for page in DOCS:
        for href in LINK.findall(page.read_text(encoding="utf-8")):
            link = urlsplit(href)
            if link.netloc != "techvoyager-varun.github.io":
                continue
            assert link.path.startswith("/BorrowSpace/"), (page.name, href)
            path = link.path.removeprefix("/BorrowSpace/")
            if path:
                assert (site / "public" / path).is_file(), (page.name, href)
            elif link.fragment:
                assert link.fragment in ids, (page.name, href)

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name in ("demo", "virtual-drive", "wireless-drive", "offline", "overview", "open-with"):
        video = f"{name}.mp4"
        section = "demo" if name == "demo" else f"{name}-demo"
        assert f"/BorrowSpace/#{section}" in readme
        assert f"/BorrowSpace/{video}" in readme
        assert f'href="./{video}"' in html
        with (site / "public" / video).open("rb") as stream:
            assert stream.read(8)[4:] == b"ftyp"

    for name in ("overview", "open-with"):
        with (site / f"public/{name}.webp").open("rb") as stream:
            assert stream.read(12)[8:] == b"WEBP"


def test_current_downloads_stay_on_the_same_release():
    stable = json.loads((ROOT / "site/package.json").read_text(encoding="utf-8"))["version"]
    prefix = f"https://github.com/techvoyager-varun/BorrowSpace/releases/download/v{stable}/"
    expected = {"SHA256SUMS.txt"} | {
        f"BorrowSpace-{stable}-{suffix}"
        for suffix in (
            "windows-x64-setup.exe",
            "windows-x64.zip",
            "macos-universal2.zip",
            "linux-x64.tar.gz",
        )
    }
    for file in ("README.md", "docs/INSTALL.md", "site/index.html"):
        links = LINK.findall((ROOT / file).read_text(encoding="utf-8"))
        downloads = {href for href in links if "/releases/download/" in href}
        signature = prefix + "SHA256SUMS.txt.sig"
        required = {prefix + name for name in expected}
        if file != "README.md" or signature in downloads:
            required.add(signature)
        assert downloads == required, file


def test_website_checks_the_same_release_key_as_the_app():
    from borrowspace.release_check import PUBLIC_KEY

    script = (ROOT / "site/scripts/verify-release.mjs").read_text(encoding="utf-8")
    assert f"Buffer.from('{PUBLIC_KEY.hex()}', 'hex')" in script
    workflow = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
    assert "SHA256SUMS.txt{,.sig}" in workflow
    assert "node scripts/verify-release.mjs" in workflow


def test_site_guide_links_have_real_documents_and_section_titles():
    html = (ROOT / "site/index.html").read_text(encoding="utf-8")
    prefix = "https://github.com/techvoyager-varun/BorrowSpace/blob/main/docs/"
    for link in LINK.findall(html):
        if not link.startswith(prefix):
            continue
        parsed = urlsplit(link.removeprefix(prefix))
        page = ROOT / "docs" / parsed.path
        assert page.is_file(), link
        if parsed.fragment:
            headings = re.findall(r"^#+ (.*)$", page.read_text(encoding="utf-8"), re.MULTILINE)
            anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
            assert parsed.fragment in anchors, link
