"""One portable file name and a bounded, read-only source of bytes."""

import re
from collections.abc import Callable

_INLINE = {
    "mp4": "video/mp4",
    "m4v": "video/mp4",
    "webm": "video/webm",
    "mov": "video/quicktime",
    "mkv": "video/x-matroska",
    "ogv": "video/ogg",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
    "flac": "audio/flac",
    "wav": "audio/wav",
    "ogg": "audio/ogg",
    "opus": "audio/ogg",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "avif": "image/avif",
    "bmp": "image/bmp",
    "txt": "text/plain; charset=utf-8",
    "log": "text/plain; charset=utf-8",
    "pdf": "application/pdf",
}


class FileView:
    """Share the same validation across private pipes and the optional local link."""

    def __init__(self, name: str, size: int, read: Callable[[int, int], bytes]):
        if (
            not isinstance(name, str)
            or not name
            or name in {".", ".."}
            or name.endswith((" ", "."))
            or re.search(r'[\x00-\x1f\x7f/\\:*?"<>|\u202a-\u202e\u2066-\u2069]', name)
            or re.fullmatch(
                r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", name.split(".")[0].rstrip(), re.I
            )
            or len(name.encode()) > 255
        ):
            raise ValueError("Expected a single portable file name.")
        if type(size) is not int or not 0 <= size < 2**63:
            raise ValueError("Invalid file size.")
        self.name = name
        self.size = size
        self.read = read
