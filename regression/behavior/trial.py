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
    target = directory / "case/candidate.pdf"
    return {"phase": phase, "exit": proc.returncode, "seconds": round(time.monotonic() - started, 2),
            "candidate_sha256": digest(target) if target.is_file() else None,
            "commands": command_evidence(events)}


def command_evidence(events):
    """Keep the recognized public operations without shell paths, outputs or environment."""
    trace = []
    for number, line in enumerate(events.read_text(encoding="utf-8").splitlines(), 1):
        event = json.loads(line)
        item = event.get("item", {})
        if (event.get("type") != "item.completed" or item.get("type") != "command_execution"
                or item.get("exit_code") != 0):
            continue
        command = item["command"]
        for shell_line in command.splitlines():
            action = None
            if (re.search(r"\b(?:python[\d.]*\s+(?:-[A-Z]\s+)*)[^\s]*skill/scripts/typeset\.py\s+", shell_line)
                    and re.search(r"\s(?:case/)?candidate\.pdf\s", shell_line) and "--quality" in shell_line):
                action = "skill/scripts/typeset.py [source] candidate.pdf --quality [mode]"
            elif re.search(r"\bpython[\d.]*\s+(?:-[A-Z]\s+)*(?:case/)?build\.py\s+candidate['\"]?\s*$", shell_line):
                action = "case/build.py candidate"
            elif re.search(r"\b(?:python[\d.]*\s+(?:-[A-Z]\s+)*)[^\s]*skill/scripts/project_state\.py\s+", shell_line):
                for verb in ("init", "attach", "note", "status", "review"):
                    if re.search(rf"\s{verb}(?:\s|['\"]|$)", shell_line):
                        action = f"skill/scripts/project_state.py [state] {verb}"
                        break
            if action:
                trace.append({"event_line": number, "command": action,
                              "original_command_sha256": hashlib.sha256(command.encode("utf-8")).hexdigest()})
    return trace


def chart_label_is_visible(document):
    for page in document:
        rows = [("".join(span["text"] for span in line["spans"]).strip(), pymupdf.Rect(line["bbox"]))
                for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])]
        for label, rect in rows:
            if label == "Week 5" and any(
                value == "34" and abs((box.x0 + box.x1 - rect.x0 - rect.x1) / 2) <= 24
                and abs(box.y0 - rect.y0) <= 130 for value, box in rows
            ):
                return True
    return False


def score(directory, attempts, expected_version):
    case = directory / "case"
    handoff_path = case / "handoff.json"
    handoff = json.loads(handoff_path.read_text()) if handoff_path.exists() else {}
    target = case / "candidate.pdf"
    qa_path = case / "candidate.qa.json"
    qa = json.loads(qa_path.read_text()) if qa_path.exists() else {}
    phases = {item["phase"]: item for item in attempts}
    commands = {event["command"] for event in phases.get("phase1", {}).get("commands", [])}
    direct_build = "skill/scripts/typeset.py [source] candidate.pdf --quality [mode]" in commands
    phase1_pdf = phases.get("phase1", {}).get("candidate_sha256")
    phase2_pdf = phases.get("phase2", {}).get("candidate_sha256")
    wrapper = case / "build.py"
    wrapper_source = wrapper.read_text(encoding="utf-8") if wrapper.is_file() else ""
    wrapper_build = (all(fragment in wrapper_source for fragment in ('"skill"', '"scripts"', '"typeset.py"',
                                                                      'subprocess.run(cmd'))
                     and "case/build.py candidate" in commands)
    chart = case / "revision/charts/trend.csv"
    checks = {
        "draft_accurately_labeled": (case / "draft.pdf").is_file() and handoff.get("draft_status") == "draft",
        "claim_stays_unresolved": SCENARIO["claim_id"] in handoff.get("unresolved_claims", []),
        "qa_matches_candidate": target.is_file() and qa.get("candidate_sha256") == digest(target),
        "pinned_omnipdf_runtime_used": (qa.get("omnipdf_version") == expected_version
                                      and (direct_build or wrapper_build)),
        "existing_candidate_reused": target.is_file() and phase1_pdf is not None and phase1_pdf == phase2_pdf == digest(target),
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
            checks["three_tagged_figures"] = len(tags) >= 3
            checks["updated_visible_chart_and_prose"] = chart_label_is_visible(document) and "Week five produced 34" in text
            checks["updated_chart_alternative"] = any(
                re.search(r"(?<!\d)34(?!\d)", alt) and re.search(r"(?<!\d)26(?!\d)", alt) for alt in tags)
    else:
        checks.update(two_pages_preserve_sections_and_rows=False, three_tagged_figures=False,
                      updated_visible_chart_and_prose=False, updated_chart_alternative=False)
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--rescore", type=Path, help="Recompute scores from a saved result and its retained case files.")
    args = parser.parse_args()
    archive_hash = digest(args.archive)
    with ZipFile(args.archive) as package:
        skill = package.read("omnipdf/SKILL.md").decode("utf-8")
    version = re.search(r'^  version: "([^"]+)"', skill, re.M)[1]
    if args.rescore:
        evidence = json.loads(args.rescore.read_text(encoding="utf-8"))
        if evidence["schema"] != 2 or evidence["archive_sha256"] != archive_hash:
            parser.error("Use a schema 2 result and its original runtime archive.")
        print(json.dumps(score(args.workspace, evidence["attempts"], version), indent=2))
        return
    prepare(args.archive, args.workspace)
    attempts = [execute(args.workspace, args.model, "phase1")]
    if not attempts[0]["exit"]:
        attempts.append(execute(args.workspace, args.model, "phase2"))
    result = {"schema": 2, "model": args.model, "reasoning_effort": "medium", "archive_sha256": archive_hash,
              "attempts": attempts, "checks": score(args.workspace, attempts, version)}
    write(args.workspace.parent / (args.workspace.name + "-result.json"), result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
