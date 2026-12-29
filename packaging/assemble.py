"""Verify the three artifacts from gh run download and assemble a local release."""

import argparse
import hashlib
import shutil
import tomllib
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "linux-x64": "tar.gz",
    "macos-universal2": "zip",
    "windows-x64": "zip",
}
SUMS = "SHA256SUMS.txt"


def check_directory(folder: Path, expected: set[str]) -> None:
    if folder.is_symlink() or folder.is_junction() or not folder.is_dir():
        raise ValueError(f"Expected an artifact directory at {folder}")
    names = {path.name for path in folder.iterdir()}
    if names != expected:
        missing = ", ".join(sorted(expected - names)) or "none"
        extra = ", ".join(sorted(names - expected)) or "none"
        raise ValueError(f"{folder.name}: missing {missing}, unexpected {extra}")


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(source: Path) -> dict[Path, str]:
    with (ROOT / "pyproject.toml").open("rb") as project:
        version = tomllib.load(project)["project"]["version"]
    check_directory(source, {f"BorrowSpace-{target}" for target in TARGETS})
    archives = {}
    for target, suffix in sorted(TARGETS.items()):
        folder = source / f"BorrowSpace-{target}"
        name = f"BorrowSpace-{version}-{target}.{suffix}"
        check_directory(folder, {name, SUMS})
        archive, sums = folder / name, folder / SUMS
        for file in (archive, sums):
            if file.is_symlink() or not file.is_file() or not file.stat().st_size:
                raise ValueError(f"Expected a nonempty regular file at {file}")
        digest = sha256(archive)
        if sums.read_text(encoding="ascii") != f"{digest}  {name}\n":
            raise ValueError(f"{folder.name}/{SUMS} must contain exactly the checksum for {name}")
        if digest in archives.values():
            raise ValueError(f"Duplicate archive contents for {name}")
        archives[archive] = digest
    return archives


def assemble(source: Path, output: Path) -> None:
    if output.resolve().is_relative_to(source.resolve()):
        raise ValueError("Choose an output directory outside the downloaded artifacts.")
    archives = verify(source)
    # Create exclusively and clean up only files we created if a copy fails.
    with ExitStack() as cleanup:
        output.mkdir()
        cleanup.callback(output.rmdir)
        records = []
        for archive, digest in archives.items():
            copy = output / archive.name
            with archive.open("rb") as src, copy.open("xb") as dst:
                cleanup.callback(copy.unlink, missing_ok=True)
                shutil.copyfileobj(src, dst)
            if sha256(copy) != digest:
                raise ValueError(f"Copy verification failed for {archive.name}")
            records.append(f"{digest}  {archive.name}\n")
        sums = output / SUMS
        with sums.open("x", encoding="ascii", newline="\n") as stream:
            cleanup.callback(sums.unlink, missing_ok=True)
            stream.writelines(records)
        cleanup.pop_all()


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="directory from gh run download RUN_ID -D INPUT")
    parser.add_argument("--output", type=Path, required=True, help="new release directory")
    args = parser.parse_args(argv)
    try:
        assemble(args.input, args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Verified {len(TARGETS)} archives and wrote {args.output / SUMS}")


if __name__ == "__main__":
    main()
