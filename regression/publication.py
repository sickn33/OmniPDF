"""Generate and validate fresh photograph and PDF/A-2b publication examples."""
import argparse
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parent
TABLE = ROOT / "specialist" / "fixtures" / "table.pdf"


class MissingTool(Exception):
    pass


def run(argv, accepted=(0,), env=None):
    if not shutil.which(str(argv[0])):
        raise MissingTool(f"{argv[0]} unavailable")
    result = subprocess.run(argv, capture_output=True, timeout=180, env=env)
    if result.returncode not in accepted:
        raise ValueError(f"{argv[0]} exited {result.returncode}: "
                         f"{(result.stderr or result.stdout)[-1200:].decode(errors='replace')}")
    return result.stdout


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def photos(directory):
    try:
        import pikepdf as p
        from PIL import Image, ImageChops
    except ImportError as error:
        raise MissingTool(str(error)) from error

    def add_image(doc, size):
        with Image.effect_noise(size, 30) as noise:
            encoded = io.BytesIO()
            noise.save(encoded, format="JPEG", quality=96)
        asset = doc.make_stream(encoded.getvalue())
        attributes = p.Dictionary(Type=p.Name.XObject, Subtype=p.Name.Image,
                                  Width=size[0], Height=size[1], BitsPerComponent=8,
                                  ColorSpace=p.Name.DeviceGray, Filter=p.Name.DCTDecode)
        for key, value in attributes.items():
            asset[key] = value
        return asset

    source = directory / "photos.pdf"
    with p.new() as doc:
        photo = add_image(doc, (1200, 800))
        icon = add_image(doc, (60, 60))
        for width in (160, 240):
            page = doc.add_blank_page(page_size=(360, 280))
            page.Resources = p.Dictionary(XObject=p.Dictionary(Photo=photo, Icon=icon))
            commands = (f"q {width} 0 0 {width*2/3:.3f} 20 60 cm /Photo Do Q\n"
                        "q 30 0 0 30 15 16 cm /Icon Do Q\n")
            page.Contents = doc.make_stream(commands.encode("ascii"))
        doc.save(source)

    # Object numbers can change on saving. Select the delivered source's object.
    with p.open(source) as doc:
        number, generation = doc.pages[0].Resources.XObject.Photo.objgen
    output = directory / "candidate.pdf"
    command = [sys.executable, ROOT.parent / "scripts" / "compress_photos.py", source, output,
               "--image", f"{number}:{generation}", "--ppi", "144", "--quality", "80"]
    report = json.loads(run(command + ["--max-bytes", "200000"]))
    require(report["cap_met"] and report["images"][0]["placements"] == 2, "cap or placements")
    with p.open(source) as original, p.open(output) as candidate:
        before = original.pages[0].Resources.XObject
        after = candidate.pages[0].Resources.XObject
        require(before.Icon.read_raw_bytes() == after.Icon.read_raw_bytes(), "unselected image changed")
        require(480 <= after.Photo.Width <= 485 and after.Photo.Height < before.Photo.Height,
                "photo dimensions inconsistent with largest placement and requested ppi")
    run(["qpdf", "--check", output])
    def render(path):
        raster = run(["pdftoppm", "-f", "2", "-l", "2", "-r", "72", "-singlefile", path])
        return Image.open(io.BytesIO(raster)).convert("RGB")
    difference = ImageChops.difference(render(source), render(output)).getbbox()
    require(difference and difference[0] >= 20 and difference[1] >= 59
            and difference[2] <= 261 and difference[3] <= 221, "appearance changed outside photograph")
    command[3] = directory / "too-large.pdf"
    require(json.loads(run(command + ["--max-bytes", "1"], accepted=(2,)))["cap_met"] is False,
            "unachievable cap was reported as met")
    return f"{report['input_bytes']} to {report['candidate_bytes']} bytes; unselected artwork preserved"


def archive(work, case, validator, adapter):
    output = work / "archive.pdf"
    marker = "Archive example"
    if case == "HTML":
        source = work / "archive.html"
        source.write_text('<html lang="en"><title>Archival</title><p>Archive example</p></html>',
                          encoding="utf-8")
        env = os.environ.copy()
        if sys.platform == "darwin" and shutil.which("brew"):
            prefix = run(["brew", "--prefix"]).decode().strip()
            env["DYLD_FALLBACK_LIBRARY_PATH"] = os.pathsep.join(filter(None, [
                str(Path(prefix) / "lib"), env.get("DYLD_FALLBACK_LIBRARY_PATH")]))
        help_text = run(["weasyprint", "--help"], env=env)
        color_option = "--output-intent=srgb" if b"--output-intent" in help_text else "--srgb"
        run(["weasyprint", "--pdf-variant", "pdf/a-2b", color_option, source, output], env=env)
    elif case == "Office":
        source = work / "archive.docx"
        with zipfile.ZipFile(source, "w") as package:
            package.writestr("[Content_Types].xml",
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                '<Override PartName="/word/document.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                '</Types>')
            package.writestr("_rels/.rels",
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                'relationships/officeDocument" Target="word/document.xml"/></Relationships>')
            package.writestr("word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:body><w:p><w:r><w:t>Archive example</w:t></w:r></w:p></w:body></w:document>')
        run(["soffice", "-env:UserInstallation=" + (work / "lo-profile").as_uri(), "--headless",
             "--convert-to", 'pdf:writer_pdf_Export:{"SelectPdfVersion":{"type":"long","value":"2"}}',
             "--outdir", work, source])
    else:
        source = TABLE
        options = ["--skip-text"]
        marker = "GAMMA"
        if case == "scan":
            run(["pdftoppm", "-f", "1", "-l", "1", "-r", "240", "-singlefile", "-png",
                 source, work / "scan"])
            source = work / "scan.png"
            options = ["--image-dpi", "240", "-l", "eng"]
            marker = "ALPHA"
        run(["ocrmypdf", *options, "--output-type", "pdfa-2", "--pdfa-image-compression",
             "lossless", "--optimize", "0", source, output])
    if adapter:
        result = run([validator, "2b", output]).decode()
        require("Compliant: true" in result, "adapter reports PDF/A-2b validation failed")
    else:
        xml = ET.fromstring(run([validator, "--flavour", "2b", "--format", "xml", output]))
        reports = [r for r in xml.iter() if r.tag.split("}")[-1] == "validationReport"]
        require(len(reports) == 1 and reports[0].get("isCompliant") == "true"
                and reports[0].get("jobEndStatus", "normal") == "normal"
                and "PDF/A-2B" in reports[0].get("profileName", "").upper(), "PDF/A-2b validation failed")
    text = run(["pdftotext", "-layout", output, "-"]).decode()
    require(marker in text, "expected searchable source content missing")
    if case == "existing PDF":
        require(text.split() == run(["pdftotext", "-layout", TABLE, "-"]).decode().split(),
                "archival derivative changed source text")
    return f"fresh export; PDF/A-2b validated and text checked ({marker})"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--validator", default="verapdf", help="standard veraPDF CLI")
    parser.add_argument("--validator-adapter", action="store_true", help="use PROFILE FILE text validator adapter")
    parser.add_argument("--python", help="Python with pikepdf and Pillow")
    args = parser.parse_args()
    if args.python:
        argv = [args.python, str(Path(__file__).resolve()), "--validator", args.validator]
        if args.json:
            argv.append("--json")
        if args.validator_adapter:
            argv.append("--validator-adapter")
        return subprocess.call(argv)

    cases = ["photos", "HTML", "Office", "scan", "existing PDF"]
    rows = []
    with tempfile.TemporaryDirectory(prefix="omnipdf-publication-") as directory:
        for name in cases:
            work = Path(directory) / name
            work.mkdir()
            try:
                if name == "photos":
                    detail = photos(work)
                elif not shutil.which(args.validator):
                    raise MissingTool(f"validator {args.validator} unavailable")
                else:
                    detail = archive(work, name, args.validator, args.validator_adapter)
                status = "pass"
            except MissingTool as error:
                status, detail = "skip", str(error)
            except Exception as error:
                status, detail = "fail", str(error)
            label = "Selective photograph compression" if name == "photos" else f"PDF/A-2b from {name}"
            rows.append({"name": label, "status": status, "detail": detail})
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print(row["status"].upper(), row["name"], row["detail"])
    if any(row["status"] == "fail" for row in rows):
        return 1
    return 2 if any(row["status"] == "skip" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
