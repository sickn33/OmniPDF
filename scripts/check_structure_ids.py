"""Audit structure IDs on a fresh unsigned PDF/UA-1 export; optionally index existing IDs."""
import argparse
import tempfile
from pathlib import Path
import pikepdf as pdf

from publish_pdf import publish_new
from rewrite_pdf import check_rewrite_eligibility
from table_headers import check_tables, parse_expectations


def audit(document, repair, expected, show):
    root = document.Root.StructTreeRoot
    pending = [root.K]
    seen = set()
    ids = {}
    while pending:
        node = pending.pop()
        if isinstance(node, pdf.Array) and node.is_indirect:
            if node.objgen in seen:
                raise ValueError("Repeated indirect array in structure tree")
            seen.add(node.objgen)
        if isinstance(node, pdf.Array):
            pending.extend(node)
        elif isinstance(node, pdf.Dictionary) and "/S" in node:
            if node.is_indirect:
                if node.objgen in seen:
                    continue
                seen.add(node.objgen)
            if "/ID" in node:
                if not node.is_indirect or not isinstance(node.ID, pdf.String):
                    raise ValueError("Invalid structure ID or direct structure element")
                key = bytes(node.ID)
                if key in ids:
                    raise ValueError("Duplicate structure ID")
                ids[key] = node
            if "/K" in node:
                pending.append(node.K)
    if not ids:
        if "/IDTree" in root:
            raise ValueError("ID tree exists but no reachable structure elements have IDs")
        print("No structure IDs in the reachable tag tree.")
        check_tables(root, expected, show)
        return
    if "/IDTree" not in root:
        if not repair:
            raise ValueError(f"{len(ids)} structure IDs have no ID tree")
        if len(ids) > 64:
            raise ValueError("Use a full name-tree writer for this larger document")
        pairs = pdf.Array()
        for key in sorted(ids):
            pairs.extend([pdf.String(key), ids[key]])
        root.IDTree = document.make_indirect(pdf.Dictionary(Names=pairs))

    indexed = {}
    seen = set()

    def inspect_branch(branch, is_root=False):
        if not isinstance(branch, pdf.Dictionary):
            raise ValueError("Invalid name-tree branch")
        if branch.is_indirect:
            if branch.objgen in seen:
                raise ValueError("Repeated name-tree node")
            seen.add(branch.objgen)
        if ("/Kids" in branch) == ("/Names" in branch):
            raise ValueError("Expected exactly one of Kids or Names")
        if "/Kids" in branch:
            ranges = [inspect_branch(child) for child in branch.Kids]
        else:
            names = branch.Names
            if len(names) % 2:
                raise ValueError("Unpaired ID tree entry")
            ranges = []
            for key, target in zip(list(names)[::2], list(names)[1::2]):
                if not isinstance(key, pdf.String):
                    raise ValueError("ID tree key must be a byte string")
                raw = bytes(key)
                if raw in indexed:
                    raise ValueError("Duplicate index entry")
                indexed[raw] = target.objgen
                ranges.append((raw, raw))
        if not ranges or any(left[1] >= right[0] for left, right in zip(ranges, ranges[1:])):
            raise ValueError("Empty or unsorted ID tree, or overlapping child ranges")
        bounds = (ranges[0][0], ranges[-1][1])
        if not is_root or "/Limits" in branch:
            limits = branch.get("/Limits", [])
            if (len(limits) != 2 or not all(isinstance(item, pdf.String) for item in limits)
                    or tuple(bytes(item) for item in limits) != bounds):
                raise ValueError("ID tree Limits disagree with its actual key range")
        return bounds

    inspect_branch(root.IDTree, is_root=True)
    if indexed != {key: obj.objgen for key, obj in ids.items()}:
        raise ValueError("Existing ID tree disagrees with reachable structure elements")
    print(f"Verified {len(ids)} structure IDs against indexed object references.")
    check_tables(root, expected, show)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--write-indexed-copy", type=Path, metavar="NEW_PDF")
    parser.add_argument("--show-headers", action="store_true", help="list resolved TD-to-TH coordinates")
    parser.add_argument("--expect-header", action="append", default=[], metavar="TABLE:R:C=HR:HC",
                        help="require a source-verified relationship by one-based grid coordinates")
    args = parser.parse_args()
    output = args.write_indexed_copy
    try:
        expected = parse_expectations(args.expect_header)
        if output:
            check_rewrite_eligibility(args.input)
        with pdf.open(args.input) as document:
            audit(document, bool(output), expected, args.show_headers)
            if output:
                with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
                    candidate = Path(scratch) / "indexed.pdf"
                    document.save(candidate)
                    with pdf.open(candidate) as reopened:
                        audit(reopened, False, expected, False)
                    publish_new(candidate, output, mode=args.input.stat().st_mode)
    except FileExistsError:
        parser.exit(1, f"Output exists: {output}\n")
    except (ValueError, AttributeError, KeyError, TypeError, OSError, pdf.PdfError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
