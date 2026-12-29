"""Verify three CI artifacts and assemble the four Borrow Space downloads."""

import argparse
import hashlib
import shutil
import tomllib
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "linux-x64": (".tar.gz",),
    "macos-universal2": (".zip",),
    "windows-x64": ("-setup.exe", ".zip"),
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


def manifest(files: dict[Path, str]) -> str:
    ordered = sorted(files, key=lambda path: path.name)
    return "".join(f"{files[path]}  {path.name}\n" for path in ordered)


def verify(source: Path) -> dict[Path, str]:
    with (ROOT / "pyproject.toml").open("rb") as project:
        version = tomllib.load(project)["project"]["version"]
    check_directory(source, {f"BorrowSpace-{target}" for target in TARGETS})
    downloads = {}
    for target, suffixes in TARGETS.items():
        folder = source / f"BorrowSpace-{target}"
        files = [folder / f"BorrowSpace-{version}-{target}{suffix}" for suffix in suffixes]
        sums = folder / SUMS
        check_directory(folder, {file.name for file in files} | {SUMS})
        for file in [*files, sums]:
            if file.is_symlink() or not file.is_file() or not file.stat().st_size:
                raise ValueError(f"Expected a nonempty regular file at {file}")
        checksums = {file: sha256(file) for file in files}
        if sums.read_text(encoding="ascii") != manifest(checksums):
            raise ValueError(
                f"{folder.name}/{SUMS} must list the exact checksums in filename order"
            )
        for file, digest in checksums.items():
            if digest in downloads.values():
                raise ValueError(f"Duplicate download contents for {file.name}")
            downloads[file] = digest
    return downloads


def assemble(source: Path, output: Path) -> int:
    if output.resolve().is_relative_to(source.resolve()):
        raise ValueError("Choose an output directory outside the downloaded artifacts.")
    downloads = verify(source)
    # Create exclusively and clean up only files we created if a copy fails.
    with ExitStack() as cleanup:
        output.mkdir()
        cleanup.callback(output.rmdir)
        for file, digest in downloads.items():
            copy = output / file.name
            with file.open("rb") as src, copy.open("xb") as dst:
                cleanup.callback(copy.unlink, missing_ok=True)
                shutil.copyfileobj(src, dst)
            if sha256(copy) != digest:
                raise ValueError(f"Copy verification failed for {file.name}")
        sums = output / SUMS
        with sums.open("x", encoding="ascii", newline="\n") as stream:
            cleanup.callback(sums.unlink, missing_ok=True)
            stream.write(manifest(downloads))
        cleanup.pop_all()
    return len(downloads)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="directory from gh run download RUN_ID -D INPUT")
    parser.add_argument("--output", type=Path, required=True, help="new release directory")
    args = parser.parse_args(argv)
    try:
        count = assemble(args.input, args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Verified {count} downloads and wrote {args.output / SUMS}")


if __name__ == "__main__":
    main()
