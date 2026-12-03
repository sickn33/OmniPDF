"""Read-only inventory and timeout regression. Run with Python and PyMuPDF."""
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from compression_candidates import attempt_candidate
from pymupdf_runtime import find_pymupdf


def run_inventory(path, *args, secret=None):
    return subprocess.run([sys.executable, SCRIPTS / "inspect_pdf.py", path, *args],
                          input=secret or "", capture_output=True, encoding="utf-8", timeout=30)


class InventoryChecks(unittest.TestCase):
    def inventory(self, path, *args, secret=None):
        result = run_inventory(path, *args, secret=secret)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_signed_and_tagged(self):
        signed = self.inventory(ROOT / "specialist/fixtures/signed.pdf")
        field, = signed["signature_widgets"]
        self.assertEqual(field["field"], "SyntheticTest")
        self.assertTrue(field["value_present"] and field["byte_range_present"])
        tagged = self.inventory(ROOT / "specialist/fixtures/ua.pdf")
        self.assertTrue(tagged["structure_tree_present"] and tagged["marked_as_tagged"])
        self.assertEqual(tagged["signature_widgets"], [])

    def test_text_painting(self):
        source = self.inventory(ROOT / "inputs/scan.pdf")
        ocr = self.inventory(ROOT / "reference/searchable.pdf")
        before = source["pages"][1]["text_rendering"]
        after = ocr["pages"][1]["text_rendering"]
        self.assertGreater(before["painted_glyph_events"], 0)
        self.assertFalse(before["possible_ocr_overlay"])
        self.assertTrue(after["possible_ocr_overlay"])
        self.assertGreater(after["nonpainting_glyph_events_in_spans_overlapping_images"], 0)

    def test_boxes_xfa_encryption_and_passwords(self):
        import pymupdf

        with tempfile.TemporaryDirectory() as work:
            protected = Path(work) / "état protégé.pdf"
            owner_only = Path(work) / "owner-only.pdf"
            with pymupdf.open() as document:
                page = document.new_page(width=200, height=300)
                page.set_trimbox(pymupdf.Rect(10, 10, 190, 290))
                page.set_bleedbox(pymupdf.Rect(5, 5, 195, 295))
                document.xref_set_key(document.pdf_catalog(), "AcroForm", "<</Fields [] /XFA []>>")
                document.xref_set_key(document.pdf_catalog(), "Version", "/2.0")
                for path, password in [(protected, "sample密码"), (owner_only, "")]:
                    document.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                                  owner_pw="sample owner", user_pw=password)
            locked = run_inventory(protected)
            self.assertEqual(locked.returncode, 2)
            self.assertEqual(json.loads(locked.stdout)["inspection_status"], "password_required")
            bad = run_inventory(protected, "--password-stdin", secret="incorrect\n")
            self.assertEqual(bad.returncode, 1)
            self.assertNotIn("incorrect", bad.stderr)
            unlocked = self.inventory(protected, "--password-stdin", secret="sample密码\n")
            self.assertEqual(unlocked, self.inventory(protected, "--password-fd", "0", secret="sample密码\n"))
            self.assertTrue(unlocked["encrypted"] and unlocked["opening_password_required"])
            self.assertTrue(unlocked["xfa_present"])
            self.assertEqual(unlocked["pdf_version"], "2.0")
            self.assertEqual(unlocked["pages"][0]["trim_box_pt"], [10, 10, 190, 290])
            self.assertEqual(unlocked["pages"][0]["bleed_box_pt"], [5, 5, 195, 295])
            automatic = self.inventory(owner_only)
            self.assertTrue(automatic["encrypted"])
            self.assertFalse(automatic["opening_password_required"])

    def test_compression_timeouts(self):
        with tempfile.TemporaryDirectory() as work:
            dest = Path(work) / "partial.pdf"
            stall = "import time,sys; open(sys.argv[1],'wb').write(b'partial'); time.sleep(20)"
            self.assertFalse(attempt_candidate([sys.executable, "-c", stall, dest], dest, 0.3))
            self.assertFalse(dest.exists())

            if os.name == "posix":
                fake = Path(work) / "qpdf"
                fake.write_text("#!/bin/sh\nexec /bin/sleep 20\n")
                fake.chmod(0o700)
                output = Path(work) / "candidates"
                command = [sys.executable, SCRIPTS / "compression_candidates.py",
                           ROOT / "inputs/a.pdf", output, "--timeout-seconds", "0.2"]
                result = subprocess.run(command, env={**os.environ, "PATH": work, "OMNIPDF_QPDF": str(fake)},
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 1)
                self.assertIn("qpdf --is-encrypted exceeded", result.stderr)
                self.assertFalse(output.exists())


if __name__ == "__main__":
    try:
        import pymupdf
    except ModuleNotFoundError:
        runtime = find_pymupdf(skip_current=True)
        if runtime:
            os.execv(runtime, [runtime, *sys.argv])
        for method in ("test_boxes_xfa_encryption_and_passwords", "test_signed_and_tagged", "test_text_painting"):
            setattr(InventoryChecks, method, unittest.skip("PyMuPDF unavailable")(getattr(InventoryChecks, method)))

    if "--json" not in sys.argv:
        unittest.main()
    else:
        results = []
        for test in unittest.defaultTestLoader.loadTestsFromTestCase(InventoryChecks):
            outcome = unittest.TestResult()
            test.run(outcome)
            issues = outcome.errors + outcome.failures
            if issues:
                status, detail = "fail", issues[0][1]
            elif outcome.skipped:
                status, detail = "skip", outcome.skipped[0][1]
            else:
                status, detail = "pass", "All assertions passed"
            results.append({"name": test.id().rsplit(".", 1)[-1], "status": status, "detail": detail})
        print(json.dumps(results, indent=2))
        sys.exit(1 if any(row["status"] == "fail" for row in results)
                 else 2 if any(row["status"] == "skip" for row in results) else 0)
