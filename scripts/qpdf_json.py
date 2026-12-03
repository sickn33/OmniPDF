"""Read the qpdf JSON v2 schema used by OmniPDF's structural checks."""
import json
import os
import subprocess


def qpdf_executable():
    return os.environ.get("OMNIPDF_QPDF") or "qpdf"


def validate_qpdf_json(data):
    if not isinstance(data, dict) or data.get("version") != 2:
        raise ValueError("Expected qpdf JSON v2. Use a qpdf build supporting --json=2.")
    if "qpdf" in data:
        objects = data["qpdf"]
        if (not isinstance(objects, list) or len(objects) != 2
                or not isinstance(objects[0], dict) or objects[0].get("jsonversion") != 2
                or not isinstance(objects[1], dict) or "trailer" not in objects[1]):
            raise ValueError("Unexpected qpdf JSON v2 object table. Check the installed qpdf version.")
    return data


def read_qpdf_json(path, *keys):
    command = [qpdf_executable(), "--json=2", *("--json-key=" + key for key in keys), str(path)]
    result = subprocess.run(command, capture_output=True, timeout=60)
    if result.returncode:
        diagnostic = result.stderr.decode(errors="replace").strip()
        raise ValueError(f"qpdf could not produce JSON v2. Check --json=2 support and the input PDF. {diagnostic}")
    try:
        data = json.loads(result.stdout)
    except (ValueError, UnicodeError) as error:
        raise ValueError("qpdf returned invalid JSON; check --json=2 support and the input PDF.") from error
    data = validate_qpdf_json(data)
    if any(key not in data for key in keys):
        raise ValueError(f"Missing requested qpdf JSON v2 keys: {', '.join(keys)}")
    return data
