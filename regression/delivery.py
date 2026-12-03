"""Test publication and delivery receipts against omitted content and stale bytes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).resolve().parent / "delivery-fixture"


def invoke(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, encoding="utf-8", timeout=90)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_trial(work):
    bad, final, review_path = [work / name for name in ("draft.pdf", "final.pdf", "review.json")]
    command = [ROOT / "scripts/typeset.py", FIXTURE / "manuscript.md"]
    options = ["--engine", "weasyprint", "--profile", "report", "--quality", "publication"]
    rejected = invoke(*command, bad, *options, "--css", FIXTURE / "draft.css")
    assert rejected.returncode == 1 and not bad.exists(), rejected.stderr
    bad_qa = bad.with_suffix(".qa.json")
    failed = read(bad_qa)
    assert failed["status"] == "checks-failed" and failed["checks"]["layout"]["status"] == "pass"
    assert any("£24,500" in item["expected"] for item in failed["checks"]["source_anchors"]["findings"])

    fixed = invoke(*command, final, *options)
    assert fixed.returncode == 0, fixed.stderr
    qa_path = final.with_suffix(".qa.json")
    report = read(qa_path)
    assert report["status"] == "ready-for-visual-review" and report["visual_review"]["status"] == "pending"
    sha = hashlib.sha256(final.read_bytes()).hexdigest()
    assert report["candidate_sha256"] == sha
    assert report["checks"]["source_anchors"]["checked"]["simple table rows"] == 4

    # Synthetic attestations exercise validation only. The live example is reviewed separately.
    review = {"schema": 1, "candidate_sha256": sha,
              "pages": [{"page": f["page"], "preview_sha256": f["sha256"], "outcome": "pass"}
                        for f in report["visual_review"]["previews"]],
              "manual_review": {category: "Synthetic fixture review"
                                for category in report["checks"]["source_anchors"].get("manual_review", {})}}
    delivery = [ROOT / "scripts/check_delivery.py", final, qa_path, "--review", review_path]
    review_path.write_text(json.dumps(review), encoding="utf-8")
    verified = invoke(*delivery)
    assert verified.returncode == 0, verified.stderr
    assert json.loads(verified.stdout)["pdf_sha256"] == sha
    stale = work / "stale.pdf"
    stale.write_bytes(final.read_bytes() + b"\n% stale candidate\n")
    probe = invoke(delivery[0], stale, *delivery[2:])
    assert probe.returncode == 1 and "hash differs" in probe.stderr, probe.stderr
    probe = invoke(delivery[0], final, bad_qa, *delivery[3:])
    assert probe.returncode == 1 and "successful publication build" in probe.stderr, probe.stderr
    preview = Path(report["visual_review"]["preview_directory"]) / report["visual_review"]["previews"][0]["file"]
    original = preview.read_bytes()
    preview.write_bytes(original + b"changed")
    probe = invoke(*delivery)
    assert probe.returncode == 1 and "preview differs" in probe.stderr, probe.stderr
    preview.write_bytes(original)
    incomplete = {**review, "pages": []}
    review_path.write_text(json.dumps(incomplete), encoding="utf-8")
    probe = invoke(*delivery)
    assert probe.returncode == 1 and "each physical page" in probe.stderr, probe.stderr
    review_path.write_text(json.dumps({**review, "manual_review": {}}), encoding="utf-8")
    probe = invoke(*delivery)
    assert probe.returncode == 1 and "required manual checks" in probe.stderr, probe.stderr
    return "Hidden option blocked; repaired PDF checked; stale bytes, failed QA, changed previews and incomplete review rejected"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    missing = [exe for exe in ("weasyprint", "pandoc", "qpdf", "pdfinfo", "pdffonts", "pdftotext")
               if not shutil.which(os.environ.get("OMNIPDF_" + exe.upper(), exe))]
    if missing:
        status, detail = "skip", "Missing " + ", ".join(missing)
    else:
        try:
            with tempfile.TemporaryDirectory(prefix="omnipdf-delivery-") as temp:
                status, detail = "pass", run_trial(Path(temp))
        except (OSError, ValueError, AssertionError, KeyError, subprocess.SubprocessError) as error:
            status, detail = "fail", f"{type(error).__name__}: {error}"
    row = {"name": "publication repair and delivery binding", "status": status, "detail": detail}
    print(json.dumps([row], indent=2) if args.json else f"{status.upper()} {row['name']}: {detail}")
    return {"pass": 0, "fail": 1, "skip": 2}[status]


if __name__ == "__main__":
    sys.exit(main())
