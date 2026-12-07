"""Private temporary workspaces for AI CLIs that tolerate Windows file locks."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import tempfile
import time


# A CLI can exit while a helper it started (policy hook, indexer, language
# server) or an endpoint scanner still holds a handle inside the workspace.
# On Windows that makes deletion fail with WinError 32 even though the CLI
# already returned a valid answer, so cleanup must never decide the result.
_RETRY_DELAYS = (0.1, 0.25, 0.5, 1.0)
_STALE_AFTER_SECONDS = 6 * 60 * 60


def _remove(path: Path, delays=_RETRY_DELAYS) -> bool:
    for delay in (*delays, None):
        try:
            shutil.rmtree(path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            if delay is None:
                return False
            time.sleep(delay)
    return False


def _sweep_stale(prefix: str, now: float | None = None) -> None:
    """Remove leftovers from earlier runs whose locks have since been released."""
    now = time.time() if now is None else now
    root = Path(tempfile.gettempdir())
    try:
        candidates = [entry for entry in root.iterdir() if entry.name.startswith(prefix)]
    except OSError:
        return
    for entry in candidates:
        try:
            if not entry.is_dir() or entry.is_symlink():
                continue
            if now - entry.stat().st_mtime < _STALE_AFTER_SECONDS:
                continue
        except OSError:
            continue
        _remove(entry, delays=())


@contextmanager
def private_workspace(prefix: str) -> Iterator[str]:
    _sweep_stale(prefix)
    path = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield os.fspath(path)
    finally:
        # A directory that is still locked is left for a later sweep.
        _remove(path)
