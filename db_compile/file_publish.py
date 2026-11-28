"""Same-volume publication with a short Windows access-denied retry."""
from __future__ import annotations

import os
import time
from pathlib import Path


_REPLACE_DELAYS = (0.05, 0.15)


def replace_with_retry(source: Path, destination: Path) -> None:
    """Retry transient Win32 access denied without moving the old destination."""
    for attempt in range(len(_REPLACE_DELAYS) + 1):
        try:
            source.replace(destination)
            return
        except PermissionError as exc:
            if (os.name != "nt" or type(exc.errno) is not int or exc.errno != 13
                    or type(getattr(exc, "winerror", None)) is not int
                    or exc.winerror != 5 or attempt == len(_REPLACE_DELAYS)):
                raise
            time.sleep(_REPLACE_DELAYS[attempt])
