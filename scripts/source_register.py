"""Check source locations, consultation status and fingerprints for a research manuscript."""

import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from authoring_config import digest, string
from check_delivery import read_object


def project_file(root, name):
    relative = Path(string(name, "Project path", 500))
    target = (root / relative).resolve()
    if relative.is_absolute() or "\\" in name or ".." in relative.parts or not target.is_relative_to(root):
        raise ValueError(f"Use a project-relative path: {name!r}.")
    return target


def check_register(path, root=None):
    root = root or path.parent.resolve()
    register = read_object(path)
    for key in ("sources", "claims"):
        entries = register.get(key)
        if not isinstance(entries, list) or not all(isinstance(item, dict) for item in entries):
            raise ValueError(f"{key} must be a list of objects.")
    sources, problems, claims, seen = {}, [], [], set()
    for entry in register["sources"]:
        name = string(entry["id"], "Source ID", 80)
        location = string(entry["location"], "Source location", 500)
        string(entry["version"], "Consulted version", 200)
        level = entry["consultation"]
        if name in sources or level not in ("full-text", "relevant-excerpt", "abstract-only", "unread"):
            raise ValueError(f"Duplicate source or invalid consultation status: {name}.")
        issues = []
        if urlsplit(location).scheme in {"https", "http"} and urlsplit(location).netloc:
            observed = "remote-location-recorded"
        else:
            local = project_file(root, location)
            expected = entry.get("sha256", "")
            if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
                raise ValueError(f"Local source {name} requires its original SHA-256.")
            observed = "missing" if not local.is_file() else "unchanged" if digest(local) == expected else "changed"
            if observed != "unchanged":
                issues.append(observed)
                problems.append({"source": name, "issue": observed})
        sources[name] = {"consultation": level, "identity_check": observed, "issues": issues}
    for claim in register["claims"]:
        name = string(claim["id"], "Claim ID", 80)
        if name in seen:
            raise ValueError(f"Duplicate claim {name}.")
        seen.add(name)
        section = string(claim["section"], "Claim section", 200)
        statement = string(claim["text"], "Claim wording", 1000)
        evidence = claim.get("evidence", [])
        issues = []
        if not isinstance(evidence, list) or not all(isinstance(item, dict) for item in evidence):
            raise ValueError(f"Evidence for {name} must be a list of objects.")
        if not evidence:
            issues.append("source-unresolved")
        for item in evidence:
            source = sources.get(item["source"])
            string(item["locator"], "Page, section or passage locator", 300)
            if source is None:
                issues.append(f"unknown-source:{item['source']}")
                continue
            issues += [f"{issue}:{item['source']}" for issue in source["issues"]]
            if source["consultation"] in {"abstract-only", "unread"}:
                issues.append(f"{source['consultation']}:{item['source']}")
        claims.append({"id": name, "section": section, "text": statement, "evidence": evidence,
                       "status": "needs-review" if issues else "linked", "issues": sorted(set(issues))})
    return {"status": "needs-review" if problems or any(c["issues"] for c in claims) else "linked",
            "sources": sources, "source_changes": problems, "claims": claims}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("register", type=Path)
    parser.add_argument("--root", type=Path, help="Base directory for local source paths")
    args = parser.parse_args()
    try:
        result = check_register(args.register.resolve(strict=True), args.root.resolve() if args.root else None)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Source register invalid: {error}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 2 if result["status"] == "needs-review" else 0


if __name__ == "__main__":
    raise SystemExit(main())
