"""Resolve OmniPDF executables and read version evidence without blocking a working tool."""
import errno
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


VERSION_OPTIONS = {
    **dict.fromkeys(("pdftoppm", "pdfinfo", "pdfimages", "pdffonts", "pdftotext"), "-v"),
    "java": "-version",
    # This CLI's documented argument parser does not expose a version option.
    "opendataloader-pdf": "--help",
}
VERSION_PATTERN = re.compile(r"(?<![\w.])(\d+\.\d+(?:\.\d+)*)(?![\w.])")


def executable_path(name, override=None):
    executable = shutil.which(override or os.environ.get("OMNIPDF_" + name.upper()) or name)
    return os.path.abspath(executable) if executable else None


def probe(command, *, env=None):
    try:
        result = subprocess.run(command, cwd=Path(__file__).parent, stdin=subprocess.DEVNULL, env=env,
                                capture_output=True, encoding="utf-8", errors="replace", timeout=15)
    except subprocess.TimeoutExpired:
        return None, "probe timed out after 15 seconds"
    except OSError as error:
        reasons = {
            errno.ENOENT: "executable or its interpreter was not found",
            errno.EACCES: "executable permission denied",
            errno.ENOEXEC: "unsupported executable format",
        }
        return None, reasons.get(error.errno, f"could not start the executable (OS error {error.errno})")
    if result.returncode:
        output = result.stderr.lower()
        for markers, reason in (
                (("modulenotfounderror:",), "a required Python module is missing"),
                (("importerror:",), "Python could not load a required API or native library"),
                (("wrong architecture", "bad cpu type"), "wrong executable architecture")):
            if any(marker in output for marker in markers):
                return result.returncode, reason
        return result.returncode, f"probe returned exit {result.returncode}"
    return 0, (result.stdout + "\n" + result.stderr).strip()


def probe_version(name, executable, *, env=None):
    """Return the probe status and the first line with a reported version."""
    status, output = probe([executable, VERSION_OPTIONS.get(name, "--version")], env=env)
    if status != 0:
        return status, output
    if name != "opendataloader-pdf":
        for line in output.splitlines():
            if version_number(name, line):
                return 0, line.strip()
    return 0, None


def version_number(name, banner):
    if not banner:
        return None
    matches = VERSION_PATTERN.search(banner)
    if name == "java" and not matches:
        # Feature-only Java version strings are valid, for example 'openjdk 25'.
        matches = re.search(r'\b(?:openjdk|version)\s+"?(\d+)(?:\s|"|$)', banner)
    return matches[1] if matches else None


def weasy_environment():
    env = os.environ.copy()
    if sys.platform == "darwin" and "DYLD_FALLBACK_LIBRARY_PATH" not in env:
        brew = shutil.which("brew")
        if brew:
            status, prefix = probe([os.path.abspath(brew), "--prefix"])
            if status == 0 and prefix:
                env["DYLD_FALLBACK_LIBRARY_PATH"] = str(Path(prefix.splitlines()[0]) / "lib")
    return env
