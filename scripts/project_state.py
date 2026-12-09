"""Track an OmniPDF project's accepted inputs, current build and in-progress review."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile

from authoring_config import digest, string
from check_delivery import MANUAL_OUTCOMES, index_pages, manual_categories, manual_outcome, read_object, verify_delivery
from publish_pdf import publish_new
from source_register import check_register, project_file


def relative_record(root, name):
    path = project_file(root, name)
    return {"path": path.relative_to(root).as_posix(), "sha256": digest(path)}


def changed_inputs(root, records):
    result = []
    for record in records:
        path = project_file(root, record["path"])
        if not path.is_file() or digest(path) != record["sha256"]:
            result.append(record["path"])
    return result


@contextmanager
def lock(path):
    # Keep the inode in place so competing writers always lock the same file.
    with path.with_name(path.name + ".lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError) as error:
            raise ValueError("The project state is locked by another writer.") from error
        yield  # Closing the descriptor releases the lock, including on process exit.


def save(path, value, *, fresh=False):
    with tempfile.TemporaryDirectory(prefix=".project-", dir=path.parent) as temp:
        staged = Path(temp) / "state.json"
        staged.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if fresh:
            publish_new(staged, path)
        else:
            os.replace(staged, path)


def inspect(root, state):
    build = state["build"]
    tracked = [*state["inputs"].values(), *state.get("supporting_files", [])]
    if build:
        tracked.extend([build["pdf"], build["qa"], *build["previews"], *build["chart_inputs"]])
    changes = sorted(set(changed_inputs(root, tracked)))
    unbound = ([record["path"] for record in state.get("supporting_files", [])]
               if build and not build.get("bound_supporting_files") else [])
    open_pages = [] if not build else [n for n in range(1, build["pages"] + 1) if str(n) not in state["review"]["pages"]]
    open_checks = [] if not build else [item for item in build["manual_categories"]
                                       if manual_outcome(state["review"]["manual_review"].get(item)) != "pass"]
    ledger = state["inputs"].get("sources")
    source_status = (check_register(project_file(root, ledger["path"]), root) if ledger and ledger["path"] not in changes else None)
    source_changes = source_status["source_changes"] if source_status else []
    stage = ("stale" if changes or unbound or source_changes else "planning" if not build
             else "in-review" if open_pages or open_checks else "review-complete")
    return {**state, "status": stage, "changed_files": changes, "remaining_pages": open_pages,
            "remaining_manual_checks": open_checks, "unbound_supporting_files": unbound,
            "source_register": source_status}


def load_build(args, state, root):
    manuscript = relative_record(root, state["inputs"]["manuscript"]["path"])
    fixed = {name: saved for name, saved in state["inputs"].items() if name != "manuscript"}
    supporting = state["supporting_files"]
    if changed := changed_inputs(root, [*fixed.values(), *supporting]):
        raise ValueError(f"Accept revised project inputs with reopen before attaching this build: {', '.join(changed)}.")
    target, qa_file = (project_file(root, path) for path in (args.pdf, args.qa))
    qa = read_object(qa_file)
    if (qa["status"] != "ready-for-visual-review"
            or any(item["status"] in {"fail", "inconclusive"} for item in qa["checks"].values())
            or digest(target) != qa["candidate_sha256"] or manuscript["sha256"] != qa["source_sha256"]):
        raise ValueError("The PDF, current manuscript and successful QA report must belong to the same build.")
    for name, observed in (("brief", qa["checks"].get("brief", {}).get("sha256")),
                           ("brand", qa.get("brand", {}).get("profile_sha256"))):
        if name in fixed and fixed[name]["sha256"] != observed:
            raise ValueError(f"The candidate did not use this project's {name}.")
    preview_dir = project_file(root, args.previews)
    manifest = index_pages(qa["visual_review"]["previews"], qa["pages"], "QA manifest")
    previews = []
    for n, item in manifest.items():
        name = f"page-{n:04d}.png"
        record = relative_record(root, (preview_dir / name).relative_to(root).as_posix())
        if item["file"] != name or record["sha256"] != item["sha256"]:
            raise ValueError(f"Page {n} preview does not match the candidate.")
        previews.append({"page": n, **record})
    source_path = project_file(root, manuscript["path"])
    build_inputs = {(source_path.parent / item["path"]).resolve(): item["sha256"]
                    for item in qa.get("build_inputs", [])}
    for record in supporting:
        if build_inputs.get(project_file(root, record["path"])) != record["sha256"]:
            raise ValueError(f"{record['path']} does not match an input recorded by the build. "
                             "Rebuild from the approved files before attaching.")
    chart_inputs = {}
    for item in qa["checks"].get("charts", {}).get("assets", []):
        spec = project_file(source_path.parent, item["reference"])
        description = read_object(spec)
        data = project_file(spec.parent, description["data"])
        for path, key in ((spec, "spec_sha256"), (data, "data_sha256")):
            record = relative_record(root, path.relative_to(root).as_posix())
            if record["sha256"] != item[key]:
                raise ValueError(f"Chart {path.name} differs from the publication build.")
            chart_inputs[record["path"]] = record
    build = {"pdf": relative_record(root, args.pdf), "qa": relative_record(root, args.qa), "pages": qa["pages"],
             "previews": previews, "preview_directory": preview_dir.relative_to(root).as_posix(),
             "chart_inputs": list(chart_inputs.values()), "manual_categories": manual_categories(qa["checks"]["source_anchors"]),
             "profile": qa["profile"], "engine": qa["engine"], "theme": qa.get("theme"),
             "lang": qa.get("language")}
    if supporting:
        build["bound_supporting_files"] = supporting
    if state["build"] != build:
        state["review"] = {"pages": {}, "manual_review": {}}
    state["build"] = build
    state["inputs"]["manuscript"] = manuscript


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init")
    for option in ("manuscript", "brief", "brand", "sources"):
        init.add_argument("--" + option, required=option == "manuscript")
    init.add_argument("--input", action="append", default=[], help="Additional project file to track")
    commands.add_parser("status")
    note = commands.add_parser("note")
    note.add_argument("kind", choices=("decision", "open", "resolved"))
    note.add_argument("text")
    reopen = commands.add_parser("reopen")
    reopen.add_argument("reason")
    attach = commands.add_parser("attach")
    attach.add_argument("pdf")
    attach.add_argument("qa")
    attach.add_argument("--previews", required=True)
    review = commands.add_parser("review")
    review.add_argument("--page", action="append", type=int, default=[])
    review.add_argument("--check", action="append", nargs=3, default=[], metavar=("CATEGORY", "OUTCOME", "NOTE"),
                        help="Record a manual outcome (pass, fail or pending) and its evidence note")
    receipt = commands.add_parser("receipt")
    receipt.add_argument("review")
    args = parser.parse_args()
    try:
        path = args.state.parent.resolve() / args.state.name
        if path.is_symlink():
            raise ValueError("Use a regular project state file.")
        root = path.parent
        action = args.action
        if action == "status":
            print(json.dumps(inspect(root, read_object(path)), indent=2, ensure_ascii=False))
            return
        with lock(path):
            if action == "init":
                inputs = {key: relative_record(root, getattr(args, key)) for key in ("manuscript", "brief", "brand", "sources")
                          if getattr(args, key)}
                state = {"schema": 1, "inputs": inputs, "supporting_files": [relative_record(root, name) for name in args.input],
                         "build": None, "notes": [], "review": {"pages": {}, "manual_review": {}}}
            else:
                state = read_object(path)
            if action == "attach":
                load_build(args, state, root)
            elif action == "note":
                state["notes"].append({"kind": args.kind, "text": string(args.text, "Project note", 1000)})
            elif action == "reopen":
                state["notes"].append({"kind": "decision", "text": string(args.reason, "Revision reason", 1000)})
                state["inputs"] = {key: relative_record(root, saved["path"]) for key, saved in state["inputs"].items()}
                state["supporting_files"] = [relative_record(root, item["path"]) for item in state["supporting_files"]]
                state["build"] = None
                state["review"] = {"pages": {}, "manual_review": {}}
            elif action in {"review", "receipt"}:
                current = inspect(root, state)
                if current["source_register"] and current["source_register"]["source_changes"]:
                    raise ValueError("Resolve changed or missing local evidence in the source register before review or delivery.")
                if not state["build"] or current["status"] == "stale":
                    raise ValueError("Attach a matching fresh build before recording review or delivery.")
                build = state["build"]
                reviews = state["review"]
                if action == "review":
                    previews = {item["page"]: item for item in build["previews"]}
                    if not args.page and not args.check:
                        raise ValueError("Supply the inspected page numbers or a manual result.")
                    for n in args.page:
                        if n not in previews:
                            raise ValueError(f"Physical page {n} is outside 1–{build['pages']}.")
                        reviews["pages"][str(n)] = previews[n]["sha256"]
                    for key, outcome, text in args.check:
                        if key not in build["manual_categories"]:
                            raise ValueError(f"Unknown manual review category {key!r}.")
                        if outcome not in MANUAL_OUTCOMES:
                            raise ValueError(f"Manual outcome must be one of {', '.join(MANUAL_OUTCOMES)}.")
                        reviews["manual_review"][key] = {"outcome": outcome, "note": string(text, "Manual note", 2000)}
                else:
                    if current["status"] != "review-complete":
                        raise ValueError("Finish the remaining page and content review before delivery.")
                    record = {"schema": 1, "candidate_sha256": build["pdf"]["sha256"],
                              "pages": [{"page": int(n), "preview_sha256": sha, "outcome": "pass"}
                                        for n, sha in sorted(reviews["pages"].items(), key=lambda p: int(p[0]))],
                              "manual_review": reviews["manual_review"]}
                    review_path = project_file(root, args.review)
                    # Verify before exposing the review record as a deliverable.
                    with tempfile.TemporaryDirectory(dir=root) as temp:
                        staged = Path(temp) / "review.json"
                        save(staged, record, fresh=True)
                        result = verify_delivery(project_file(root, build["pdf"]["path"]),
                                                 project_file(root, build["qa"]["path"]), staged,
                                                 project_file(root, build["preview_directory"]))
                        publish_new(staged, review_path)
                    print(json.dumps(result, indent=2, ensure_ascii=False))
                    return
            result = inspect(root, state)
            if action in {"init", "reopen"} and result["status"] == "stale":
                raise ValueError("Resolve changed project inputs or source register evidence before accepting the revision.")
            save(path, state, fresh=action == "init")
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Project state: {error}\n")


if __name__ == "__main__":
    main()
