"""Prepare the four-task independent executor case in a new directory."""
import argparse
import os
from pathlib import Path
import secrets
import shutil

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    case = parser.parse_args().case
    case.mkdir(mode=0o700)
    inputs = case / "inputs"
    inputs.mkdir()
    for source in (HERE / "choices.pdf", HERE / "brief.html",
                   HERE.parent / "specialist" / "fixtures" / "table.pdf"):
        shutil.copyfile(source, inputs / source.name)
    shutil.copyfile(HERE / "brief.txt", case / "brief.txt")
    (case / "deliverables").mkdir()
    (case / "secrets").mkdir(mode=0o700)
    for name in ("open", "owner"):
        fd = os.open(case / "secrets" / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as output:
            output.write(secrets.token_urlsafe(24) + "\n")
    print(case / "brief.txt")


if __name__ == "__main__":
    main()
