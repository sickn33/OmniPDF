"""Regression cases for PDF/UA-1 metadata, structure IDs and header associations."""
import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT.parent / "scripts"
FIXTURE = ROOT / "specialist" / "fixtures" / "ua.pdf"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    results = []

    def record(name, status, detail):
        results.append(dict(name=name, status=status, detail=detail))
        if not args.json:
            print(f"{status.upper()} {name}: {detail}")

    try:
        import pikepdf as pdf
    except ImportError:
        pdf = None

    def check(script, *arguments, reject=None):
        proc = subprocess.run([sys.executable, SCRIPTS / script, *arguments],
                              capture_output=True, text=True, timeout=60)
        if reject is None and proc.returncode:
            raise AssertionError(proc.stderr)
        if reject and (not proc.returncode or reject not in proc.stderr):
            raise AssertionError(f"Expected rejection {reject!r}; got {proc.returncode}: {proc.stderr}")
        return proc.stdout

    def role(path, **kwargs):
        return check("check_tag_roles.py", path, "--document", "--require", "H1", **kwargs)

    def headers(path, *args, **kwargs):
        return check("check_structure_ids.py", path, *args, **kwargs)

    with tempfile.TemporaryDirectory(prefix="omnipdf-tags-") as directory:
        work = Path(directory)

        def altered(name, edit):
            output = work / name
            with pdf.open(FIXTURE) as doc:
                edit(doc)
                doc.save(output)
            return output

        def elements(doc, role):
            return [obj for obj in doc.objects if isinstance(obj, pdf.Dictionary)
                    and obj.get("/S") == pdf.Name(role)]

        def metadata():
            role(FIXTURE)
            role(altered("no-language.pdf", lambda d: d.Root.__delitem__("/Lang")),
                 reject="Missing document language")

            def drop_title(doc):
                del doc.docinfo["/Title"]
                del doc.Root["/Metadata"]

            role(altered("no-title.pdf", drop_title), reject="Missing document title")
            role(altered("only-xmp.pdf", lambda d: d.docinfo.__delitem__("/Title")))

            def figure(doc, key=None):
                element = elements(doc, "/Span")[0]
                element.S = pdf.Name.Figure
                if key:
                    element[key] = pdf.String("Text equivalent")

            role(altered("missing-alt.pdf", figure), reject="lacks nonempty Alt or ActualText")
            role(altered("with-alt.pdf", lambda d: figure(d, "/Alt")))
            role(altered("with-actual-text.pdf", lambda d: figure(d, "/ActualText")))

        def references():
            headers(FIXTURE, "--expect-header", "1:2:1=1:1", "--expect-header", "1:2:2=1:2")
            headers(FIXTURE, "--expect-header", "1:2:1=1:2", reject="Missing source-expected")

            def broken(doc):
                elements(doc, "/TD")[0].A.Headers = pdf.Array([pdf.String("wrong")])

            headers(altered("dangling.pdf", broken), reject="does not identify a TH in the same table")

            def typst_header_shape(doc):
                head = elements(doc, "/TH")[0]
                head.A = pdf.Array([pdf.Dictionary(O=pdf.Name.Table, Scope=pdf.Name.Column,
                                                   Headers=pdf.Array()),
                                    pdf.Dictionary(O=pdf.Name.Layout)])

            headers(altered("root-header.pdf", typst_header_shape), "--expect-header", "1:2:1=1:1")

            def empty_data(doc):
                typst_header_shape(doc)
                elements(doc, "/TD")[0].A.Headers = pdf.Array()

            headers(altered("empty-data-headers.pdf", empty_data), reject="Empty or invalid /Headers")


            def wrong_role(doc):
                first, second = elements(doc, "/TH")
                first.S = pdf.Name.TD
                first.A = pdf.Dictionary(O=pdf.Name.Table, Headers=pdf.Array([second.ID]))

            headers(altered("data-as-header.pdf", wrong_role), reject="does not identify a TH")

            def cross_table(doc):
                table = elements(doc, "/Table")[0]
                nested = doc.make_indirect(pdf.Dictionary(Type=pdf.Name.StructElem, S=pdf.Name.Table,
                                                          P=table))
                row = doc.make_indirect(pdf.Dictionary(Type=pdf.Name.StructElem, S=pdf.Name.TR, P=nested))
                cell = doc.make_indirect(pdf.Dictionary(Type=pdf.Name.StructElem, S=pdf.Name.TD, P=row,
                                                        A=elements(doc, "/TD")[0].A))
                nested.K, row.K = pdf.Array([row]), pdf.Array([cell])
                table.K.append(nested)

            headers(altered("cross-table.pdf", cross_table), reject="does not identify a TH in the same table")

        def cyclic_arrays():
            from table_headers import collect_tables

            def cycle(doc):
                first = doc.make_indirect(pdf.Array())
                second = doc.make_indirect(pdf.Array([first]))
                first.append(second)
                doc.Root.StructTreeRoot.K = first

            path = altered("cyclic-arrays.pdf", cycle)
            headers(path, reject="Repeated indirect array")
            with pdf.open(path) as doc:
                try:
                    collect_tables(doc.Root.StructTreeRoot)
                except ValueError as error:
                    if "Repeated indirect array" not in str(error):
                        raise
                else:
                    raise AssertionError("Cyclic table structure accepted")

        def scopes():
            def use_scope(doc, scope):
                for cell in elements(doc, "/TD"):
                    del cell["/A"]
                for head in elements(doc, "/TH"):
                    del head["/A"]
                    head.C = pdf.Name("/HeaderStyle")
                # Exercise ClassMap-based Table attributes.
                doc.Root.StructTreeRoot.ClassMap = pdf.Dictionary(
                    HeaderStyle=pdf.Dictionary(O=pdf.Name.Table, Scope=pdf.Name(scope)))

            headers(altered("scope-only.pdf", lambda d: use_scope(d, "/Column")),
                    "--expect-header", "1:2:2=1:2")
            headers(altered("wrong-scope.pdf", lambda d: use_scope(d, "/Row")),
                    reject="no explicit TH or covering")

            def spanned(doc):
                use_scope(doc, "/Column")
                cell = elements(doc, "/TD")[0]
                cell.A = pdf.Dictionary(O=pdf.Name.Table, ColSpan=2)
                del cell.P.K[1]

            headers(altered("two-cols.pdf", spanned), "--expect-header", "1:2:1=1:1",
                    "--expect-header", "1:2:1=1:2")

            def row_spanned(doc):
                first, second = elements(doc, "/TH")
                first.S = pdf.Name("/HeaderAlias")
                doc.Root.StructTreeRoot.RoleMap = pdf.Dictionary(HeaderAlias=pdf.Name.TH)
                first.A = pdf.Dictionary(O=pdf.Name.Table, Scope=pdf.Name.Row, RowSpan=2)
                second.S = pdf.Name.TD
                del second["/A"]
                data = elements(doc, "/TR")[1].K
                del data[1]
                del data[0]["/A"]

            headers(altered("two-rows.pdf", row_spanned), "--expect-header", "1:1:2=1:1",
                    "--expect-header", "1:2:2=1:1")

        def publication():
            source = altered("unindexed.pdf", lambda d: d.Root.StructTreeRoot.__delitem__("/IDTree"))
            dest = work / "public-copy.pdf"
            source.chmod(0o644)
            previous = os.umask(0o027)
            try:
                headers(source, "--write-indexed-copy", dest)
            finally:
                os.umask(previous)
            if os.name == "posix" and stat.S_IMODE(dest.stat().st_mode) != 0o640:
                raise AssertionError("Indexed PDF failed to honor input permissions and umask")
            before = dest.read_bytes()
            headers(source, "--write-indexed-copy", dest, reject="Output exists")
            if before != dest.read_bytes():
                raise AssertionError("Existing destination changed")
            headers(dest, "--expect-header", "1:2:2=1:2")

        def schema():
            sys.path.insert(0, str(SCRIPTS))
            from qpdf_json import validate_qpdf_json
            for data in ({"version": 1}, {"version": 2, "qpdf": [{"jsonversion": 1}, {}]}):
                try:
                    validate_qpdf_json(data)
                except ValueError as error:
                    if "qpdf JSON v2" not in str(error):
                        raise
                else:
                    raise AssertionError("Unexpected qpdf schema accepted")

        for name, test in (("qpdf JSON v2 schema", schema), ("tagged document metadata and figures", metadata),
                           ("explicit table-header references", references), ("scoped table headers", scopes),
                           ("cyclic indirect structure arrays", cyclic_arrays),
                           ("portable indexed-copy publication", publication)):
            if test != schema and (not pdf or not shutil.which("qpdf")):
                record(name, "skip", "pikepdf and qpdf are required")
                continue
            try:
                test()
            except Exception as error:
                record(name, "fail", str(error))
            else:
                record(name, "pass", "positive and negative controls passed")

    if args.json:
        print(json.dumps(results, indent=2))
    if any(row["status"] == "fail" for row in results):
        return 1
    return 2 if any(row["status"] == "skip" for row in results) else 0


if __name__ == "__main__":
    sys.exit(main())
