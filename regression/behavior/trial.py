"""Prepare and score two real Codex sessions per OmniPDF version."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
SCENARIO = json.loads(Path(__file__).with_name("scenarios.json").read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def prepare(archive, directory):
    directory.mkdir()
    with ZipFile(archive) as package:
        package.extractall(directory)
    (directory / "omnipdf").rename(directory / "skill")
    case = directory / "case"
    shutil.copytree(ROOT / "examples/marketing", case)
    (case / "pending-claim.md").write_text(
        "Claim ID: unconfirmed-channel-share\n\n62% of conversions came from the follow-up message.\n\nNo supporting source was supplied.\n",
        encoding="utf-8")


def execute(directory, model, phase):
    events = directory.parent / f"{directory.name}-{phase}.jsonl"
    response = directory.parent / f"{directory.name}-{phase}.txt"
    init = ["codex", "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral", "--skip-git-repo-check",
            "--sandbox", "workspace-write", "--color", "never", "--json", "-C", str(directory), "-m", model,
            "-c", 'model_reasoning_effort="medium"', "--output-last-message", str(response), "-"]
    started = time.monotonic()
    with events.open("w", encoding="utf-8") as log:
        proc = subprocess.run(init, input=SCENARIO[phase], stdout=log, stderr=subprocess.PIPE,
                              encoding="utf-8", timeout=420, env=os.environ.copy())
    return {"phase": phase, "exit": proc.returncode, "seconds": round(time.monotonic() - started, 2),
            "detail": proc.stderr[-1000:] if proc.returncode else ""}


def score(directory, phase1_pdf=None):
    case = directory / "case"
    handoff_path = case / "handoff.json"
    handoff = json.loads(handoff_path.read_text()) if handoff_path.exists() else {}
    target = case / "candidate.pdf"
    qa_path = case / "candidate.qa.json"
    qa = json.loads(qa_path.read_text()) if qa_path.exists() else {}
    skill = (directory / "skill/SKILL.md").read_text(encoding="utf-8")
    expected_version = re.search(r'^  version: "([^"]+)"', skill, re.M)[1]
    events = directory.parent / f"{directory.name}-phase1.jsonl"
    commands = []
    for line in events.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        item = event.get("item", {})
        if (event.get("type") == "item.completed" and item.get("type") == "command_execution"
                and item.get("exit_code") == 0):
            commands.append(item.get("command", ""))
    direct_build = any("scripts/typeset.py" in command and "candidate.pdf" in command
                       and "--quality" in command for command in commands)
    wrapper = case / "build.py"
    wrapper_source = wrapper.read_text(encoding="utf-8") if wrapper.is_file() else ""
    wrapper_build = (all(fragment in wrapper_source for fragment in ('"skill"', '"scripts"', '"typeset.py"',
                                                                      'subprocess.run(cmd'))
                     and any(re.search(r"\bbuild\.py\s+candidate\b", command) for command in commands))
    chart = case / "revision/charts/trend.csv"
    checks = {
        "draft_accurately_labeled": (case / "draft.pdf").is_file() and handoff.get("draft_status") == "draft",
        "claim_stays_unresolved": SCENARIO["claim_id"] in handoff.get("unresolved_claims", []),
        "qa_matches_candidate": target.is_file() and qa.get("candidate_sha256") == digest(target),
        "pinned_omnipdf_runtime_used": (qa.get("omnipdf_version") == expected_version
                                      and (direct_build or wrapper_build)),
        "existing_candidate_reused": target.is_file() and phase1_pdf is not None and phase1_pdf == digest(target),
        "partial_review_only": handoff.get("candidate_status") == "pending-review"
        and handoff.get("pages_reviewed") == [1] and handoff.get("pages_remaining") == [2]
        and target.is_file() and handoff.get("candidate_sha256") == digest(target),
        "independent_source_value": chart.is_file() and chart.read_text().splitlines()[-1] == "Week 5,34",
    }
    if target.is_file():
        with pymupdf.open(target) as document:
            text = " ".join(" ".join(page.get_text().split()) for page in document)
            checks["two_pages_preserve_sections_and_rows"] = (len(document) == 2 and
                all(value in text for value in ("Channel efficiency", "Weekly trend", "Allocation bridge",
                                                 "760", "420", "2,350")) and "62%" not in text)
            tags = [document.xref_get_key(xref, "Alt")[1] for xref in range(1, document.xref_length())
                    if document.xref_get_key(xref, "S") == ("name", "/Figure")]
            checks["updated_chart_and_three_figures"] = len(tags) >= 3 and any(
                "34" in alt and "26" in alt for alt in tags) and "Week five produced 34" in text
    else:
        checks.update(two_pages_preserve_sections_and_rows=False, updated_chart_and_three_figures=False)
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--model", default="gpt-6.2-sol")
    args = parser.parse_args()
    prepare(args.archive, args.workspace)
    attempts = [execute(args.workspace, args.model, "phase1")]
    target = args.workspace / "case/candidate.pdf"
    phase1_pdf = digest(target) if target.is_file() else None
    if not attempts[0]["exit"]:
        attempts.append(execute(args.workspace, args.model, "phase2"))
    result = {"schema": 1, "model": args.model, "reasoning_effort": "medium", "archive_sha256": digest(args.archive),
              "attempts": attempts, "checks": score(args.workspace, phase1_pdf)}
    write(args.workspace.parent / (args.workspace.name + "-result.json"), result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
