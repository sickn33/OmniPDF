"""Flag editorial review points in a manuscript and compare protected revision details."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from source_register import check_register


PROTECTED = re.compile(
    r"\[@[^\]]+\]|\bhttps?://[^\s)>]+"
    r"|(?<!\w)(?:[+\-−](?=[€$£\d.,]))?(?:[€$£]\s*[+\-−]?)?"
    r"(?:\d+(?:(?:[.,:/\-]\d+)|(?:[\u00a0\u202f]\d{3}(?!\d)))*|[.,]\d+)"
    r"(?:[eE][+\-−]?\d+)?(?:\s*[%‰]|\b)"
)
CHECKS = [
    "Clarify the point and the requested action for the intended reader.",
    "Use consistent terms and remove redundant sentences.",
    "Check claims and numbers against the cited passages. Record unresolved sources.",
    "Preserve amounts, dates, findings and citations when revising.",
]


def review(original, revised=None, register=None, terms=None):
    text = revised if revised is not None else original
    duplicate = Counter(block.strip() for block in re.split(r"\n\s*\n", text) if len(block.strip()) >= 80)
    observations = [{"category": "redundancy", "text": item[:160], "occurrences": count}
                    for item, count in duplicate.items() if count > 1]
    observations.extend({"category": "clarity", "text": line[:160]} for line in re.split(r"(?<=[.!?])\s+", text)
                        if len(line.split()) >= 42 and not line.startswith(("|", chr(96)*3)))
    for alternative, preferred in (terms or []):
        if re.search(r"(?<!\w)" + re.escape(alternative) + r"(?!\w)", text, re.I):
            observations.append({"category": "terminology", "observed": alternative, "preferred": preferred})
    if revised is not None:
        before, after = (Counter(match.group() for match in PROTECTED.finditer(value)) for value in (original, text))
        if before != after:
            observations.append({"category": "protected-details", "removed": dict(before-after), "added": dict(after-before)})
    if register:
        observations.extend({"category": "source", **item} for item in register["claims"] if item["issues"])
    return {"status": "editorial-review", "checklist": CHECKS, "observations": observations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manuscript", type=Path)
    parser.add_argument("--revision", type=Path)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--term", action="append", nargs=2, metavar=("VARIANT", "PREFERRED"))
    args = parser.parse_args()
    try:
        result = review(args.manuscript.read_text(encoding="utf-8"),
                        args.revision.read_text(encoding="utf-8") if args.revision else None,
                        check_register(args.sources) if args.sources else None, args.term)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Editorial review: {error}\n")


if __name__ == "__main__":
    main()
