"""Publish a verified candidate to a new file without overwriting an existing path."""
import errno
import os
from pathlib import Path
import shutil
import stat
import tempfile


def copy_exclusive(candidate, destination, mode):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    with candidate.open("rb") as source:
        fd = os.open(destination, flags, mode & 0o666)
        created = os.fstat(fd)
        try:
            with os.fdopen(fd, "wb") as target:
                shutil.copyfileobj(source, target, length=1024 * 1024)
                target.flush()
                os.fsync(target.fileno())
        except BaseException:
            try:
                if os.path.samestat(created, destination.lstat()):
                    destination.unlink()
            except FileNotFoundError:
                pass
            raise


def publish_new(candidate: Path, destination: Path, *, mode=None):
    """Expose the completed file under a fresh name on the destination volume."""
    candidate, destination = Path(candidate), Path(destination)
    if mode is None:
        mode = stat.S_IMODE(candidate.stat().st_mode)
    with tempfile.TemporaryDirectory(prefix=".omnipdf-publish-", dir=destination.parent) as work:
        staged = Path(work) / "complete"
        copy_exclusive(candidate, staged, mode)
        if os.name == "nt":
            # Unlike POSIX rename, Windows rename fails if the destination exists.
            staged.rename(destination)
            return
        try:
            os.link(staged, destination)
        except OSError as error:
            if error.errno not in {errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EPERM}:
                raise
            # Some destination filesystems, including FAT, cannot create a hard link.
            copy_exclusive(staged, destination, mode)
