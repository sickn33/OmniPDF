"""Standard-library-only tests of route version and executable diagnostics."""
import argparse
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from doctor import inspect, route_issue


class DoctorTests(unittest.TestCase):
    def test_selects_qpdf_override_and_applies_route_specific_minimum(self):
        with patch("doctor.shutil.which", return_value="/tools chosen/qpdf") as which, \
                patch("doctor.probe", return_value=(0, "qpdf version 11.6.4")) as probe:
            info = inspect("qpdf", sys.executable, {"qpdf": "/tools chosen/qpdf"})
        which.assert_called_once_with("/tools chosen/qpdf")
        probe.assert_called_once_with(["/tools chosen/qpdf", "--version"])
        self.assertEqual(info["version"], "11.6.4")
        self.assertIsNone(route_issue("verify", "qpdf", info))
        self.assertIn("requires 11.7.0", route_issue("encrypt", "qpdf", info))

    def test_rejects_broken_java_launcher(self):
        with patch("doctor.shutil.which", return_value="/tools/java"), \
                patch("doctor.probe", return_value=(1, "wrong executable architecture")):
            info = inspect("java", sys.executable, {})
        self.assertEqual(info["status"], "unusable")
        self.assertEqual(route_issue("structured-extraction", "java", info), "wrong executable architecture")

    def test_probe_uses_explicit_python_for_import(self):
        with patch("doctor.probe", return_value=(0, "1.27.1")) as probe:
            info = inspect("PyMuPDF", "/virtual env/bin/python", {})
        command = probe.call_args.args[0]
        self.assertEqual(command[0:2], ["/virtual env/bin/python", "-c"])
        self.assertIn("from pymupdf import open", command[2])
        self.assertEqual(info["version"], "1.27.1")

    def test_handles_versionless_cli_and_missing_path(self):
        with patch("doctor.shutil.which", side_effect=["/tools/odl", None]), \
                patch("doctor.probe", return_value=(0, "usage: opendataloader-pdf")):
            found = inspect("opendataloader-pdf", sys.executable, {})
            missing = inspect("soffice", sys.executable, {})
        self.assertEqual(found["status"], "available")
        self.assertIsNone(found["version"])
        self.assertEqual(route_issue("office", "soffice", missing), "missing")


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
