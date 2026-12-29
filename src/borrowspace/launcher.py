"""Opt-in application menu entry for the extracted Linux download."""

from pathlib import Path

from . import APP_ID, APP_NAME


def desktop_entry(executable: Path, icon: Path) -> str:
    """Quote an Exec field per the Desktop Entry Specification, without a shell."""
    for path in (executable, icon):
        if not path.is_absolute() or any(ord(c) < 32 for c in str(path)):
            raise ValueError("Choose an absolute application path without control characters.")
    if "=" in str(executable):
        raise ValueError("Move the app to a folder without an equals sign first.")

    # Desktop clients unescape the string value first, then parse the quoted argument.
    command = "".join("\\" + c if c in '"`$\\' else c for c in str(executable))
    command = command.replace("\\", "\\\\").replace("%", "%%")
    # GIO checks the first word as a literal path before expanding %% to %.
    # For these paths, pass the filename as an argument to env without a shell.
    prefix = "/usr/bin/env -- " if "%" in str(executable) else ""
    image = str(icon).replace("\\", "\\\\")
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        f'Exec={prefix}"{command}"\n'
        f"Icon={image}\n"
        "Terminal=false\n"
        "Categories=Utility;FileTools;\n"
        "Keywords=BorrowSpace;Storage;Files;\n"
    )


class Launcher:
    def __init__(self, menu: Path, executable: Path, icon: Path):
        if not menu.is_absolute():
            raise ValueError("Could not locate your Applications menu.")
        self.path = menu / f"{APP_ID}.desktop"
        self.contents = desktop_entry(executable, icon).encode("utf-8")

    def installed(self) -> bool:
        if self.path.is_symlink():
            return False
        return (
            self.path.is_file()
            and self.path.stat().st_size == len(self.contents)
            and self.path.read_bytes() == self.contents
        )

    def add(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.path.open("xb") as stream:
                stream.write(self.contents)
        except FileExistsError as error:
            raise ValueError(
                "An Applications entry already exists. Remove the previous shortcut first."
            ) from error

    def remove(self):
        if not self.installed():
            raise ValueError("The shortcut changed. It was left in place.")
        self.path.unlink()
