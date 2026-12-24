"""Files that only the student may read."""

import os
from contextlib import suppress
from pathlib import Path


def owner_only(path: Path) -> None:
    """Closes a file or folder to other accounts. On Windows, the user's own folders already are."""
    if os.name == "posix":
        with suppress(OSError):  # A folder that Docker mounts can belong to somebody else.
            path.chmod(0o700 if path.is_dir() else 0o600)
