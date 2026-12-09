"""Bind a PDF and the reported visual review to a successful publication run."""
import argparse
import json
from pathlib import Path
import sys

from authoring_config import digest

MANUAL_OUTCOMES = ("pass", "fail", "pending")


def read_object(path):
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or type(value.get("schema")) is not int or value["schema"] != 1:
        raise ValueError(f"{path.name} must be a schema 1 JSON object.")
    return value


def index_pages(entries, count, label):
    if (not isinstance(entries, list) or type(count) is not int or count < 1 or len(entries) != count
            or any(not isinstance(entry, dict) or type(entry.get("page")) is not int for entry in entries)):
        raise ValueError(f"{label} must contain one entry for each physical page.")
    pages = {entry["page"]: entry for entry in entries}
    if set(pages) != set(range(1, count + 1)):
        raise ValueError(f"{label} has missing, duplicated or invalid page numbers.")
    return pages


def manual_categories(anchors):
    categories = anchors.get("manual_review", {})
    if not isinstance(categories, dict):
        raise ValueError("The publication report must identify manual review categories in an object.")
    if anchors["status"] in ("partial", "manual-review") and not categories:
        return ["native source fidelity"]
    return sorted(categories)


def manual_outcome(entry):
    if isinstance(entry, dict) and entry.get("outcome") in MANUAL_OUTCOMES:
        note = entry.get("note")
        if isinstance(note, str) and note.strip():
            return entry["outcome"]
    # Legacy notes and malformed entries need a new attestation.
    return "pending"


def verify_delivery(pdf, qa_path, review_path, preview_dir=None):
    qa = read_object(qa_path)
    review = read_object(review_path)
    checks = qa["checks"]
    allowed = {
        "pdf_structure": ("pass",),
        "layout": ("pass",),
        "page_count": ("pass", "not-requested"),
        "pdf_ua_1": ("pass", "not-requested"),
        "source_anchors": ("pass", "partial", "manual-review", "not-applicable"),
    }
    if qa["status"] != "ready-for-visual-review" or not allowed.keys() <= checks.keys():
        raise ValueError("The PDF requires a successful publication build before delivery.")
    for name, check in checks.items():
        if check.get("status") not in allowed.get(name, ("pass",)):
            raise ValueError(f"The PDF requires a successful publication build. Check {name} has an invalid status.")
    sha = digest(pdf)
    if sha != qa["candidate_sha256"] or sha != review["candidate_sha256"]:
        raise ValueError("The PDF hash differs from the publication report or review. Review the current PDF.")
    preview_path = preview_dir or Path(qa["visual_review"]["preview_directory"])
    count = qa["pages"]
    previews = index_pages(qa["visual_review"]["previews"], count, "Preview manifest")
    reviewed = index_pages(review["pages"], count, "Review record")
    for page, preview in previews.items():
        name = f"page-{page:04d}.png"
        if preview["file"] != name or digest(preview_path / name) != preview["sha256"]:
            raise ValueError(f"Page {page} preview differs from the publication report.")
        entry = reviewed[page]
        if entry.get("preview_sha256") != preview["sha256"] or entry.get("outcome") != "pass":
            raise ValueError(f"Page {page} needs a passing review of the matching preview.")
    required = manual_categories(checks["source_anchors"])
    manual = review.get("manual_review", {})
    if not isinstance(manual, dict):
        raise ValueError("Manual review must be an object with an outcome and note for each checked category.")
    outcomes = {key: manual_outcome(manual.get(key)) for key in sorted(set(required) | manual.keys())}
    incomplete = [f"{key} ({outcome})" for key, outcome in outcomes.items() if outcome != "pass"]
    if incomplete:
        raise ValueError("Record passing outcomes for the required manual checks: " + ", ".join(incomplete))
    return {"schema": 1, "status": "verified-delivery", "pdf_sha256": sha,
            "qa_sha256": digest(qa_path), "review_sha256": digest(review_path),
            "pages": count, "manual_categories_reported": required,
            "review_basis": "Reviewer attestation bound to the PDF and previews by SHA-256"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--review", type=Path, required=True, help="review record written after inspecting the PDF")
    parser.add_argument("--preview-dir", type=Path, help="directory with the original PNGs after relocation")
    args = parser.parse_args()
    try:
        result = verify_delivery(args.pdf, args.report, args.review, args.preview_dir)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.exit(1, f"Delivery incomplete. {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
