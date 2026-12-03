"""Check expected PDF/UA-1 roles reachable from a document's structure root."""
import argparse
from collections import Counter
import json
import subprocess
import sys
from xml.etree import ElementTree as ET

from qpdf_json import qpdf_executable, read_qpdf_json


def text_value(value):
    """qpdf v2 uses u: for decoded PDF text strings, b: for opaque bytes."""
    return isinstance(value, str) and value.startswith("u:") and bool(value[2:].strip())


def xmp_title_present(path, metadata):
    if not isinstance(metadata, str) or not metadata.endswith(" R"):
        return False
    number, generation, _ = metadata.split()
    packet = subprocess.check_output(
        [qpdf_executable(), f"--show-object={number},{generation}", "--filtered-stream-data", str(path)],
        timeout=60,
    )
    root = ET.fromstring(packet)
    title = "{http://purl.org/dc/elements/1.1/}title"
    return (any("".join(item.itertext()).strip() for item in root.iter(title)) or
            any(item.get(title, "").strip() for item in root.iter()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf")
    parser.add_argument("--require", action="append", default=[], metavar="ROLE",
                        help="Expected role or immediate relationship, e.g. H1 or Table/Caption")
    parser.add_argument("--document", action="store_true",
                        help="also check catalog language, metadata title and Figure descriptions")
    args = parser.parse_args()
    try:
        objects = read_qpdf_json(args.pdf, "qpdf")["qpdf"][1]
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")

    def resolve(value):
        if isinstance(value, str) and "obj:" + value in objects:
            return objects["obj:" + value].get("value")
        return value

    trailer = objects["trailer"]["value"]
    catalog = resolve(trailer["/Root"])
    if args.document:
        if not text_value(resolve(catalog.get("/Lang"))):
            parser.exit(1, "Missing document language in the catalog.\n")
        info = resolve(trailer.get("/Info")) or {}
        try:
            title = text_value(resolve(info.get("/Title"))) or xmp_title_present(args.pdf, catalog.get("/Metadata"))
        except (ValueError, ET.ParseError, OSError, subprocess.SubprocessError) as error:
            parser.exit(1, f"Could not inspect document title: {error}\n")
        if not title:
            parser.exit(1, "Missing document title in Info and XMP.\n")
    tree = resolve(catalog.get("/StructTreeRoot"))
    if not isinstance(tree, dict):
        parser.exit(1, "No document structure tree.\n")
    role_map = resolve(tree.get("/RoleMap", {}))
    counts = Counter()
    seen = set()
    has_structure_ids = False
    stack = [(tree.get("/K"), "")]
    while stack:
        entry, parent = stack.pop()
        if isinstance(entry, str):
            if entry in seen:
                continue
            seen.add(entry)
        node = resolve(entry)
        if isinstance(node, list):
            stack.extend((child, parent) for child in reversed(node))
            continue
        if not isinstance(node, dict) or "/S" not in node:
            continue
        has_structure_ids |= "/ID" in node
        role = node["/S"]
        chain = set()
        while role in role_map:
            if role in chain:
                parser.exit(1, "Cycle in structure role map.\n")
            chain.add(role)
            role = role_map[role]
        if args.document and role == "/Figure":
            if not any(text_value(resolve(node.get(key))) for key in ("/Alt", "/ActualText")):
                parser.exit(1, f"Figure {entry} lacks nonempty Alt or ActualText.\n")
        role = role.lstrip("/")
        counts[role] += 1
        if parent:
            counts[parent + "/" + role] += 1
        stack.append((node.get("/K"), role))
    print(json.dumps(dict(sorted(counts.items())), indent=2))
    missing = [role for role in args.require if not counts[role]]
    if missing:
        parser.exit(1, "Missing expected role or relationship: " + ", ".join(missing) + "\n")
    if has_structure_ids and "/IDTree" not in tree:
        parser.exit(1, "Structure IDs have no ID tree. Run check_structure_ids.py on the export; "
                       "use --write-indexed-copy for an eligible new copy, then repeat validation.\n")
    if has_structure_ids:
        print("Run check_structure_ids.py to verify indexed IDs against their actual objects.", file=sys.stderr)


if __name__ == "__main__":
    main()
