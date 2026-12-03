"""
file_attributes.py
------------------
The Windows file-attribute bits the scanner cares about, in one place, so the
folder scan (windows_scanner.py) and the shell thumbnail request
(shell_icons.py) agree with each other.

The important ones: a OneDrive "Files On-Demand" cloud file looks like an
ordinary file, but reading its contents - or asking Windows to make a
thumbnail of it - silently downloads it. Scanning must never cause a
download, so anything carrying one of those bits is left alone: no icon, no
word count, never opened.
"""

from __future__ import annotations

from pathlib import Path
from typing import Union

FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4
FILE_ATTRIBUTE_OFFLINE = 0x00001000  # a cloud placeholder with no local contents
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000  # OneDrive: hydrates when the file is opened
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000  # OneDrive: hydrates when the data is read

# Any of these means "the contents are not on this disk right now".
ONLINE_ONLY_FLAGS = (
    FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)

# "Always keep on this device" / "Free up space" state, NOT an online-only flag.
FILE_ATTRIBUTE_PINNED = 0x00080000
FILE_ATTRIBUTE_UNPINNED = 0x00100000


def online_only_attributes(attributes: int) -> bool:
    """True if these Windows attribute bits mark a cloud placeholder."""
    return bool(attributes & ONLINE_ONLY_FLAGS)


def path_attributes(path: Union[str, Path]) -> int:
    """
    The Windows attribute bits for `path`, or 0 anywhere else / if it vanished.

    Reading attributes is a metadata call: it never opens the file and never
    downloads a placeholder.
    """
    try:
        stat = Path(path).stat()
    except OSError:
        return 0
    return int(getattr(stat, "st_file_attributes", 0))  # only exists on Windows


def is_online_only(path: Union[str, Path]) -> bool:
    """True if reading `path` would make OneDrive download it first."""
    return online_only_attributes(path_attributes(path))
