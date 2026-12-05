"""Report local prerequisites and observed versions for individual OmniPDF workflows."""
import argparse
import json
import os
import platform
import re
import shutil
import sys

from tool_runtime import executable_path, probe, probe_version, version_number, weasy_environment


# These entries cover the primary local route. See dependencies.md for alternatives.
ROUTES = {
    "inspect": ["PyMuPDF"],
    "page-edit": ["PyMuPDF", "qpdf"],
    "merge-outlines": ["pikepdf", "qpdf"],
    "redact": ["PyMuPDF", "qpdf", "pdftotext", "pdftoppm", "pdfimages"],
    "merge-split": ["qpdf"],
    "images-to-pdf": ["img2pdf"],
    "render-pages": ["pdftoppm"],
    "extract-images": ["pdfimages"],
    "extract-text": ["pdftotext"],
    "structured-extraction": ["opendataloader-pdf", "java"],
    "ocr": ["ocrmypdf", "tesseract"],
    "html": ["weasyprint"],
    "markdown-footnotes": ["pandoc", "weasyprint"],
    "typeset-typst": ["pandoc", "typst"],
    "publication": ["PyMuPDF", "qpdf", "pdffonts", "pdftotext", "pdfinfo"],
    "math": ["tectonic"],
    "office": ["soffice"],
    "forms": ["pikepdf.form", "qpdf"],
    "encrypt": ["qpdf"],
    "sign": ["pyhanko"],
    "compress": ["qpdf"],
    "compress-photos": ["qpdf", "pdfimages", "pikepdf", "Pillow"],
    "stamp": ["qpdf", "pikepdf", "ReportLab"],
    "verify": ["qpdf", "pdftoppm", "pdfinfo", "pdfimages", "pdffonts", "pdftotext"],
    "validate-profile": ["verapdf"],
}

IMPORTS = {
    "PyMuPDF": ("PyMuPDF", "from pymupdf import open"),
    "pikepdf": ("pikepdf", "import pikepdf"),
    "pikepdf.form": ("pikepdf", "from pikepdf.form import ExtendedAppearanceStreamGenerator"),
    "Pillow": ("Pillow", "from PIL import Image"),
    "ReportLab": ("ReportLab", "from reportlab.pdfgen import canvas"),
}

PYTHON_VERSION_PATTERN = re.compile(r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?")
MINIMUMS = {
    "PyMuPDF": (1, 24, 4),
    "java": (11, 0, 0),
    "pandoc": (3, 14, 0),
    "pikepdf.form": (10, 1, 0),
    "qpdf": (11, 0, 0),
    "typst": (0, 15, 0),
}
EXECUTABLES = sorted({name for names in ROUTES.values() for name in names} - IMPORTS.keys())


def package_version(python, name):
    package, import_check = IMPORTS[name]
    return probe([python, "-c", import_check + "; from importlib.metadata import version; "
                  f"print(version({package!r}))"])


def inspect(name, python, overrides):
    path = python if name in IMPORTS else executable_path(name, overrides.get(name))
    result = {"path": path, "version": None, "status": "missing", "detail": None}
    if not path:
        if name in overrides or os.environ.get("OMNIPDF_" + name.upper()):
            result["detail"] = "configured executable unavailable. Check its path and permissions"
        else:
            result["detail"] = "executable absent from PATH. Install it or select it with --executable"
        return result

    if name in IMPORTS:
        status, output = package_version(python, name)
    else:
        status, output = probe_version(name, path, env=weasy_environment() if name == "weasyprint" else None)
    if status != 0:
        action = ("Install or upgrade the package in the selected Python"
                  if name in IMPORTS else "Check the installation or select another executable with --executable")
        result.update(status="unusable", detail=f"{output or 'probe failed'}. {action}")
        return result

    result["version"] = version_number(name, output)
    result.update(status="available", detail=None if result["version"] else "version not reported")
    return result


def route_issue(route, name, result):
    if result["status"] != "available":
        return result["detail"] or result["status"]
    minimum = (11, 7, 0) if route == "encrypt" and name == "qpdf" else MINIMUMS.get(name)
    if minimum and result["version"]:
        parts = tuple(map(int, result["version"].split(".")))
        observed = (parts + (0, 0, 0))[:3]
        if observed < minimum:
            required = ".".join(map(str, minimum))
            return f"requires {required} or newer; found {result['version']}"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", choices=sorted(ROUTES), action="append",
                        help="check the named route; repeat for multiple routes")
    parser.add_argument("--python", default=sys.executable, metavar="PATH",
                        help="interpreter to probe for Python packages")
    parser.add_argument("--executable", action="append", default=[], metavar="NAME=PATH",
                        help="probe an executable outside PATH; repeat as needed")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    overrides = {}
    for value in args.executable:
        name, separator, path = value.partition("=")
        if not separator or name not in EXECUTABLES or not path:
            parser.error(f"expected --executable NAME=PATH. Choose NAME from {', '.join(EXECUTABLES)}")
        overrides[name] = os.path.abspath(path)
    python = shutil.which(args.python)
    if not python:
        parser.error("Python executable unavailable. Choose a runnable interpreter with --python PATH.")
    status, python_version = probe([python, "-c", "import platform; print(platform.python_version())"])
    if status != 0:
        parser.error(f"Python version probe failed. {python_version}. Choose a working interpreter with --python PATH.")
    if not PYTHON_VERSION_PATTERN.fullmatch(python_version):
        parser.error("The selected executable did not report a Python version. Choose an interpreter with --python PATH.")
    if tuple(map(int, python_version.split(".")[:2])) < (3, 11):
        parser.error(f"OmniPDF requires Python 3.11 or newer. Selected Python: {python_version}.")

    chosen = args.route or list(ROUTES)
    dependencies = {name: inspect(name, python, overrides)
                    for name in sorted({item for route in chosen for item in ROUTES[route]})}
    routes = {}
    for route in chosen:
        issues = {}
        for name in ROUTES[route]:
            issue = route_issue(route, name, dependencies[name])
            if issue:
                issues[name] = issue
        routes[route] = {"missing": list(issues), "prerequisites_found": not issues, "issues": issues}

    report = {
        "platform": platform.system(),
        "python": python,
        "python_version": python_version,
        "tools": {name: item["path"] for name, item in dependencies.items()},
        "dependencies": dependencies,
        "routes": routes,
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"OmniPDF on {report['platform']} using Python {python_version} ({python})")
        for route, status in routes.items():
            detail = ", ".join(f"{name}: {reason}" for name, reason in status["issues"].items())
            print(f"{route:22} {detail or 'prerequisites found'}")
        for name, item in dependencies.items():
            if item["path"]:
                print(f"{name:22} {item['version'] or item['status']}  {item['path']}")
        print("See references/dependencies.md for alternatives, versions, OCR languages and validators.")
    return 2 if args.route and any(not item["prerequisites_found"] for item in routes.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
