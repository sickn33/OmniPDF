"""Find an existing Python runtime that can import OmniPDF's PyMuPDF API."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def find_pymupdf(preferred=None, skip_current=False):
    """Probe explicit, active, then PATH runtimes; keep distinct virtual environments."""
    names = [preferred, sys.executable]
    for folder in os.get_exec_path():
        directory = Path(folder)
        try:
            entries = sorted(directory.glob('python*'))
        except OSError:
            continue
        names.extend(entry.absolute() for entry in entries
                     if re.fullmatch(r'python(?:3(?:\.\d+)?)?(?:\.exe)?', entry.name, re.I))

    seen = {os.path.normcase(os.path.abspath(sys.executable))} if skip_current else set()
    for name in names:
        executable = shutil.which(os.fspath(name)) if name else None
        if not executable:
            continue
        # Resolving symlinks would conflate venvs that share their base binary.
        executable = os.path.abspath(executable)
        key = os.path.normcase(executable)
        if key in seen:
            continue
        seen.add(key)
        try:
            probe = subprocess.run([executable, '-c', 'import sys; from pymupdf import open; sys.exit(sys.version_info < (3, 8))'],
                                   cwd=Path(__file__).parent, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0:
            return executable
    return None
