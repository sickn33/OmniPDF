"""Build the bundled report with the current interpreter and verify the result."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=Path("first-report.pdf"))
    args = parser.parse_args()
    scripts = Path(__file__).resolve().parent
    example = scripts.parent / "examples" / "first-report.md"
    try:
        subprocess.run([sys.executable, scripts / "doctor.py", "--route", "typeset-typst",
                        "--route", "publication"], check=True, timeout=120)
        subprocess.run([sys.executable, scripts / "typeset.py", example, args.output, "--profile", "report",
                        "--engine", "typst", "--quality", "publication", "--expect-pages", "1"],
                       check=True, timeout=180)
    except subprocess.CalledProcessError as error:
        return error.returncode
    except (OSError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Could not finish the first report. {error}\n")
    print(f"Review {args.output.with_suffix('.qa.json')} and the pages in {args.output.with_suffix('.qa-pages')}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
