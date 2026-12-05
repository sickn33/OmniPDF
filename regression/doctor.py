"""Standard-library-only tests of route version and executable diagnostics."""
import argparse
import errno
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from doctor import ROUTES, inspect, main as doctor_main, probe, route_issue
from typeset import tool


class DoctorTests(unittest.TestCase):
    def test_refuses_python_below_runtime_minimum(self):
        with patch.object(sys, "argv", ["doctor.py", "--route", "publication"]), \
                patch("doctor.shutil.which", return_value="/tools/python"), \
                patch("doctor.probe", return_value=(0, "3.10.18")), \
                patch("sys.stderr"):
            with self.assertRaises(SystemExit) as error:
                doctor_main()
        self.assertEqual(error.exception.code, 2)

    def test_applies_documented_pandoc_minimum(self):
        with patch("doctor.shutil.which", return_value="/tools/pandoc"), \
                patch("tool_runtime.probe", return_value=(0, "pandoc 3.13")):
            info = inspect("pandoc", sys.executable, {})
        self.assertIn("requires 3.14.0", route_issue("typeset-typst", "pandoc", info))

    def test_selects_qpdf_override_and_applies_route_specific_minimum(self):
        with patch("doctor.shutil.which", return_value="/tools chosen/qpdf") as which, \
                patch("tool_runtime.probe", return_value=(0, "qpdf version 11.6.4")) as probe:
            info = inspect("qpdf", sys.executable, {"qpdf": "/tools chosen/qpdf"})
        which.assert_called_once_with("/tools chosen/qpdf")
        probe.assert_called_once_with([os.path.abspath("/tools chosen/qpdf"), "--version"], env=None)
        self.assertEqual(info["version"], "11.6.4")
        self.assertIsNone(route_issue("verify", "qpdf", info))
        self.assertIn("requires 11.7.0", route_issue("encrypt", "qpdf", info))

    def test_rejects_broken_java_launcher(self):
        with patch("doctor.shutil.which", return_value="/tools/java"), \
                patch("tool_runtime.probe", return_value=(1, "wrong executable architecture")):
            info = inspect("java", sys.executable, {})
        self.assertEqual(info["status"], "unusable")
        self.assertIn("wrong executable architecture", route_issue("structured-extraction", "java", info))

    def test_tectonic_override_matches_typeset(self):
        executable = "/tools chosen/tectonic"
        with patch.dict("os.environ", {"OMNIPDF_TECTONIC": executable}), \
                patch("doctor.shutil.which", return_value=executable) as which, \
                patch("tool_runtime.probe", return_value=(0, "Tectonic 0.17.0")):
            self.assertEqual(inspect("tectonic", sys.executable, {})["path"], tool("tectonic"))
        self.assertEqual([call.args for call in which.call_args_list], [(executable,), (executable,)])

    def test_failed_probe_keeps_raw_subprocess_output_private(self):
        private = "PRIVATE-CONTENT"
        failed = subprocess.CompletedProcess(["python"], 1, private, f"ModuleNotFoundError: {private}")
        with patch("tool_runtime.subprocess.run", return_value=failed):
            self.assertEqual(probe(["python"]), (1, "a required Python module is missing"))

    def test_startup_error_keeps_executable_details_private(self):
        with patch("tool_runtime.subprocess.run", side_effect=OSError(errno.ENOEXEC, "PRIVATE-CONTENT")):
            self.assertEqual(probe(["qpdf"]), (None, "unsupported executable format"))

    def test_redact_lists_external_verification_tools(self):
        self.assertEqual(set(ROUTES["redact"]), {"PyMuPDF", "qpdf", "pdftotext", "pdftoppm", "pdfimages"})

    def test_probe_uses_explicit_python_for_import(self):
        with patch("doctor.probe", return_value=(0, "1.27.1")) as probe:
            info = inspect("PyMuPDF", "/virtual env/bin/python", {})
        command = probe.call_args.args[0]
        self.assertEqual(command[0:2], ["/virtual env/bin/python", "-c"])
        self.assertIn("from pymupdf import open", command[2])
        self.assertEqual(info["version"], "1.27.1")

    def test_handles_versionless_cli_and_missing_path(self):
        with patch("doctor.shutil.which", side_effect=["/tools/odl", None]), \
                patch("tool_runtime.probe", return_value=(0, "usage: opendataloader-pdf")):
            found = inspect("opendataloader-pdf", sys.executable, {})
            missing = inspect("soffice", sys.executable, {})
        self.assertEqual(found["status"], "available")
        self.assertIsNone(found["version"])
        self.assertIn("executable absent from PATH", route_issue("office", "soffice", missing))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(DoctorTests)
    if not args.json:
        return 0 if unittest.TextTestRunner().run(suite).wasSuccessful() else 1
    rows = []
    for test in suite:
        outcome = unittest.TestResult()
        test.run(outcome)
        issues = outcome.errors + outcome.failures
        rows.append(dict(name=test.id().rsplit(".", 1)[-1], status="fail" if issues else "pass",
                         detail=issues[0][1] if issues else "All assertions passed"))
    print(json.dumps(rows, indent=2))
    return int(any(row["status"] == "fail" for row in rows))


if __name__ == "__main__":
    sys.exit(main())
