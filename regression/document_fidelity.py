"""Run with the project's Python, from the regression kit. Generates all inputs."""

import sys
import os
import subprocess as sp
import tempfile
import hashlib
import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "scripts"))
sys.dont_write_bytecode = True
import pymupdf as mu
import pikepdf as pk
from PIL import Image
from docx import Document
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase.pdfmetrics import getFont
from verify_export import pandoc_rows


class DocumentFidelity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Path(tmp.name)

    def cli(self, script, *args):
        p = sp.run(
            [sys.executable, root / "scripts" / script, *args],
            text=True,
            capture_output=True,
            timeout=50,
            cwd=self.w,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        self.assertEqual(p.returncode, 0, p.stderr[-450:])
        return p

    def test_study_footer(self):
        title = "Study notes on regional market shares and customer retention " * 2
        title = title.strip()
        (self.w / "notes.md").write_text(
            f"---\ntitle: {title}\n---\n\n# Results\n\nSurvey findings.",
            encoding="utf-8",
        )
        for engine in ("typst", "weasyprint"):
            with self.subTest(engine=engine):
                target = self.w / (engine + ".pdf")
                self.cli(
                    "typeset.py",
                    "notes.md",
                    target,
                    "--engine",
                    engine,
                    "--theme",
                    "study-guide",
                    "--paper",
                    "a5",
                    "--profile",
                    "report",
                )
                with mu.open(target) as doc:
                    self.assertEqual(" ".join(doc.metadata["title"].split()), title)
                    page = doc[0]
                    # Word extraction can split the replacement text for an ellipsis.
                    spans = [
                        s
                        for b in page.get_text("dict")["blocks"]
                        for line in b.get("lines", [])
                        for s in line["spans"]
                        if s["bbox"][1] > page.rect.height - 44
                    ]
                    number = next(s for s in spans if s["text"].strip() == "1")
                    label = [s for s in spans if s is not number]
                    self.assertTrue(label[0]["text"].startswith("Study"))
                    self.assertLess(
                        max(s["bbox"][2] for s in label), number["bbox"][0] - 5
                    )
                    self.assertTrue(
                        all(
                            abs(s["origin"][1] - number["origin"][1]) < 3 for s in label
                        )
                    )

    def test_hidden_docx_cell(self):
        path = self.w / "tabella.docx"
        d = Document()
        t = d.add_table(rows=2, cols=2)
        for cell, v in zip(t._cells, ["Mese", "Euro", "Aprile", "124"]):
            cell.text = v
        r = t.cell(1, 1).paragraphs[0].runs[0]
        r.font.hidden = False
        d.save(path)
        self.assertEqual(pandoc_rows(path, 2)[-1], ["Aprile", "124"])
        r.font.hidden = True
        d.save(path)
        with self.assertRaisesRegex(ValueError, "hidden"):
            pandoc_rows(path, 2)

    def svg(self, kind, data):
        (self.w / "d.svg").unlink(missing_ok=True)
        data = data.encode()
        (self.w / "d.csv").write_bytes(data)
        meta = dict(
            schema=1,
            type=kind,
            data="d.csv",
            data_sha256=hashlib.sha256(data).hexdigest(),
            alt="Valori per mese",
            locale="it",
        )
        (self.w / "s.json").write_text(json.dumps(meta))
        self.cli("chart.py", "build", "s.json", "d.svg")
        return ET.parse(self.w / "d.svg")

    def test_zero_and_small_bars(self):
        doc = self.svg("hbar", "category,Tasso\nA,0\nB,1\nC,1000\n")
        bars = [
            float(x.get("width"))
            for x in doc.findall(".//{*}rect")
            if x.get("height") == "17"
        ]
        self.assertEqual(len(bars), 2)
        self.assertAlmostEqual(bars[0] * 1000, bars[1], delta=0.51)
        doc = self.svg("hbar", "category,Tasso\nA,-1000000000\nB,1\nC,1000000000\n")
        bars = [
            float(x.get("width"))
            for x in doc.findall(".//{*}rect")
            if x.get("height") == "17"
        ]
        self.assertGreater(bars[1], 0)
        self.assertAlmostEqual(bars[1] * 10**9, bars[2], delta=0.001)

    def test_equal_and_small_candle_bodies(self):
        doc = self.svg(
            "candlestick", "category,open,high,low,close\nA,4,6,3,4\nB,4,7,3,5\n"
        )
        self.assertEqual(len(doc.findall(".//{*}rect")), 2)
        lines = [
            x for x in doc.findall(".//{*}line") if float(x.get("stroke-width")) == 2
        ]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].get("y1"), lines[0].get("y2"))
        doc = self.svg(
            "candlestick",
            "category,open,high,low,close\nA,4,6,3,5\nB,4,1000000000,3,5\n",
        )
        heights = [float(x.get("height")) for x in doc.findall(".//{*}rect")][1:]
        self.assertTrue(len(heights) == 2 and all(0 < h < 0.001 for h in heights))

    def test_outline_merge_warning(self):
        for i in [0, 1]:
            with pk.Pdf.new() as d:
                d.add_blank_page()
                if i:
                    d.Root.StructTreeRoot = d.make_indirect(
                        pk.Dictionary(Type=pk.Name.StructTreeRoot, K=[])
                    )
                d.save(self.w / f"{i}.pdf")
        self.assertNotIn(
            "structure information",
            self.cli("merge_outlines.py", "x.pdf", "0.pdf", "0.pdf").stderr,
        )
        self.assertIn(
            "structure information",
            self.cli("merge_outlines.py", "y.pdf", "0.pdf", "1.pdf").stderr,
        )

    def test_monochrome_evidence(self):
        (self.w / "a.md").write_text(
            '---\ntitle: "Le visite"\nlang: it\n---\n\n# Risultati\n\n::: {.slide-evidence}\nA giugno sono arrivati trenta gruppi.\n:::\n'
        )
        self.cli(
            "typeset.py",
            "a.md",
            "a.pdf",
            "--profile",
            "slides",
            "--engine",
            "weasyprint",
            "--theme",
            "bw",
        )
        with mu.open(self.w / "a.pdf") as doc:
            p = doc[-1]
            self.assertIn("giugno", p.get_text())
            pix = p.get_pixmap()
            rgb = pix.pixel(10, 10)
            self.assertEqual(max(rgb), min(rgb), rgb)

    def test_cropped_rotated_preview(self):
        with mu.open() as d:
            for angle in (0, 90, 180, 270):
                p = d.new_page(width=340, height=340)
                p.set_cropbox(mu.Rect(15, 25, 315, 325))
                p.set_rotation(angle)
            d.save(self.w / "f.pdf")
        fields = [
            dict(page=i, id=f"F{i}", rect=[60, 80, 240, 120], value="Lia")
            for i in range(1, 5)
        ]
        (self.w / "m.json").write_text(json.dumps(dict(schema=1, fields=fields)))
        self.cli("static_form.py", "preview", "f.pdf", "m.json", "png")
        for i in range(1, 5):
            with Image.open(self.w / f"png/page-{i:04d}.png") as im:
                self.assertLess(im.getpixel((345, 165))[0], 250)
                self.assertEqual(im.getpixel((100, 105)), (255, 255, 255))
                self.assertEqual(im.getpixel((375, 150)), (255, 255, 255))

    def test_multiline_appearance(self):
        c = Canvas(str(self.w / "m.pdf"))
        c.acroForm.textfield(
            name="Nota",
            x=35,
            y=400,
            width=200,
            height=70,
            fontSize=11,
            fieldFlags="multiline",
        )
        c.showPage()
        c.save()
        with pk.open(self.w / "m.pdf") as d:
            f = d.Root.AcroForm.DR.Font.Helv
            f.Encoding = pk.Name.WinAnsiEncoding
            f.FontDescriptor = d.make_indirect(
                pk.Dictionary(
                    Type=pk.Name.FontDescriptor,
                    FontName=pk.Name.Helvetica,
                    Flags=32,
                    FontBBox=[-166, -225, 1000, 931],
                    Ascent=718,
                    Descent=-207,
                    CapHeight=718,
                    ItalicAngle=0,
                    StemV=88,
                )
            )
            f.FirstChar = 32
            f.LastChar = 255
            f.Widths = pk.Array(getFont("Helvetica").widths[32:])
            d.save(self.w / "in.pdf")
        (self.w / "v.json").write_text(json.dumps({"Nota": "Caffè\nTè"}))
        self.cli("acroform.py", "fill", "in.pdf", "out.pdf", "--values", "v.json")
        with pk.open(self.w / "out.pdf") as d:
            f = d.Root.AcroForm.Fields[0]
            self.assertEqual(str(f.V), "Caffè\nTè")
            self.assertEqual(f.AP.N.Subtype, pk.Name.Form)
            self.assertEqual(f.AP.N.Type, pk.Name.XObject)


if __name__ == "__main__":
    unittest.main(verbosity=2)
