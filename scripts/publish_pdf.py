"""Publish a verified candidate to a new file without overwriting an existing path."""
import os
from pathlib import Path
import shutil
import stat


def publish_new(candidate: Path, destination: Path, *, mode=None):
    """Use exclusive creation, honor umask and clean up an interrupted copy."""
    candidate, destination = Path(candidate), Path(destination)
    if mode is None:
        mode = stat.S_IMODE(candidate.stat().st_mode)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    with candidate.open("rb") as source:
        fd = os.open(destination, flags, mode & 0o666)
        created = os.fstat(fd)
        try:
            with os.fdopen(fd, "wb") as target:
                shutil.copyfileobj(source, target, length=1024 * 1024)
        except BaseException:
            try:
                if os.path.samestat(created, destination.lstat()):
                    destination.unlink()
            except FileNotFoundError:
                pass
            raise
