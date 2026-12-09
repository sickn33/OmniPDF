"""Test publication and delivery receipts against omitted content and stale bytes."""

if not __debug__:
    raise SystemExit("Run regressions without -O or PYTHONOPTIMIZE so all checks execute.")

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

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
              "manual_review": {category: {"outcome": "pass", "note": "Synthetic fixture review"}
                                for category in report["checks"]["source_anchors"].get("manual_review", {})}}
    delivery = [ROOT / "scripts/check_delivery.py", final, qa_path, "--review", review_path]
    review_path.write_text(json.dumps(review), encoding="utf-8")
    verified = invoke(*delivery)
    assert verified.returncode == 0, verified.stderr
    assert json.loads(verified.stdout)["pdf_sha256"] == sha
    invalid_path = work / "invalid-qa.json"
    for name in report["checks"]:
        checks = {**report["checks"], name: {"status": "pending"}}
        invalid_path.write_text(json.dumps({**report, "checks": checks}), encoding="utf-8")
        probe = invoke(delivery[0], final, invalid_path, *delivery[3:])
        assert probe.returncode == 1 and name in probe.stderr, probe.stderr
    checks = dict(report["checks"])
    del checks["page_count"]
    invalid_path.write_text(json.dumps({**report, "checks": checks}), encoding="utf-8")
    probe = invoke(delivery[0], final, invalid_path, *delivery[3:])
    assert probe.returncode == 1 and "successful publication build" in probe.stderr, probe.stderr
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
    manual = review["manual_review"]
    category = next(iter(manual))
    for rejected_manual in ({}, {**manual, category: "Legacy review note"},
                            {**manual, category: {"outcome": "pass", "note": " "}},
                            {**manual, category: {"outcome": "fail", "note": "Mismatch found"}},
                            {**manual, category: {"outcome": "pending", "note": "Further checking needed"}}):
        review_path.write_text(json.dumps({**review, "manual_review": rejected_manual}), encoding="utf-8")
        probe = invoke(*delivery)
        assert probe.returncode == 1 and "required manual checks" in probe.stderr and category in probe.stderr, probe.stderr
    return "Repaired PDF checked; stale bytes, failed QA, changed previews and nonpassing manual review rejected"


def validator_reports():
    sys.path.insert(0, str(ROOT / "scripts"))
    from typeset import verify_ua

    profile = {"profileName": "PDF/UA-1 validation profile", "jobEndStatus": "normal", "compliant": True}

    def report(*results):
        return json.dumps({"report": {"jobs": [{"validationResult": list(results)}]}})

    def check(response, status=0, expected=None):
        with patch("typeset.subprocess.run", return_value=subprocess.CompletedProcess(
                [], status, stdout=response, stderr="")) as run:
            try:
                verify_ua("candidate.pdf", "verapdf")
            except ValueError as error:
                assert expected and expected in str(error), error
            else:
                assert expected is None, expected
            assert run.call_args.kwargs["timeout"] > 0

    check(report(profile))
    check(report(profile), status=1, expected="exited with status 1")
    check(report({**profile, "compliant": "false"}), expected="readable validation result")
    check(report({**profile, "compliant": False, "details": {"ruleSummaries": [
        {"ruleStatus": "FAILED", "clause": "7.1", "testNumber": 1, "description": "Fixture rule"}]}}),
          expected="7.1 test 1: Fixture rule")
    check(report({**profile, "profileName": "PDF/UA-2 validation profile"}), expected="unexpected validation profile")
    check(report({**profile, "jobEndStatus": "out of memory"}), expected="did not finish normally")
    for malformed in ("invalid JSON", "null", '{"report": {"jobs": [null]}}', report([]), report(profile, profile)):
        check(malformed, expected="readable validation result")
    with patch("typeset.subprocess.run", side_effect=subprocess.TimeoutExpired("verapdf", 180)):
        try:
            verify_ua("candidate.pdf", "verapdf")
        except ValueError as error:
            assert "timed out after 180 seconds" in str(error), error
        else:
            raise AssertionError("A timed-out validator was accepted.")
    return "Confirmed the exact PDF/UA-1 profile, boolean result, normal completion and timeout handling"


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
    rows = [{"name": "publication repair and delivery binding", "status": status, "detail": detail}]
    try:
        status, detail = "pass", validator_reports()
    except (ValueError, AssertionError, KeyError) as error:
        status, detail = "fail", f"{type(error).__name__}: {error}"
    rows.append({"name": "PDF/UA-1 validator report and timeout", "status": status, "detail": detail})
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print(f"{row['status'].upper()} {row['name']}: {row['detail']}")
    return 1 if any(row["status"] == "fail" for row in rows) else 2 if any(row["status"] == "skip" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
