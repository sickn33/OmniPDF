# Optional authoring extensions

Use these helpers when a document calls for an extra deliverable or an input that needs specialized preparation.

## Draft a brand from a website

Run `"$OMNIPDF_PYTHON" scripts/brand_extract.py --url https://example.org`. For a saved copy, use `--html page.html --base-url https://example.org`. The output lists organization, logo, inline font and color candidates. Review them against the actual brand guidelines. Create a brand profile with the approved colors and a local PNG or JPEG logo. [Brand profile settings](branded-authoring.md#themes-and-brands)

## Check a diagram before typesetting

Normalize supported beautiful-mermaid graph SVGs using `mermaid_normalize.py`. For a controlled SVG template, annotate node bounds with `data-omni-node` and `data-omni-box="x y width height"`. Annotate labels with `data-omni-label`, `data-omni-box` and optional `data-omni-owner`. Annotate straight edges or polyline segments with `data-omni-edge`, `data-omni-from`, `data-omni-to` and `data-omni-segment="x1 y1 x2 y2"`. Supply all coordinates in the same SVG frame.

Run `"$OMNIPDF_PYTHON" scripts/diagram_geometry.py diagram.svg` to check node and label overlaps and edges crossing unrelated nodes. Review the rendered result for curve routing, glyph fit and legibility.

## Render Markdown math in WeasyPrint

Install Node and MathJax for this optional route.

```sh
npm install --prefix .omni-node --no-save mathjax-full@3.2.2
export NODE_PATH="$PWD/.omni-node/node_modules"
"$OMNIPDF_PYTHON" scripts/typeset.py notes.md notes.pdf --profile manual --engine weasyprint --math-svg --quality publication
```

On PowerShell use `$env:NODE_PATH = (Join-Path $PWD '.omni-node/node_modules')`. Inline and display equations become self-contained vector figures. Add spoken alternative text using `[$E=mc^2$]{alt="Energy equals mass times the speed of light squared"}`. Inspect the baseline of inline formulas, display sizing and spoken alternatives. The report checks equation hashes and PDF figure alternatives. A reviewer still checks formula fidelity. Use native Typst or Tectonic when the document needs their equation, numbering or submission model.

## Preview and fill a static form

Use [AcroForm tools](assurance.md) for existing editable fields. For a static PDF, map each label manually to its intended box in **displayed CropBox points from the top left**, after rotation. In this example the first physical page has one mapped value.

Run `"$OMNIPDF_PYTHON" scripts/preview_grid.py form.pdf form-grid --pages 1 --step 36` to locate the box on a grid labelled in the same point coordinate space.

```json
{
  "schema": 1,
  "fields": [
    {"id": "request-id", "page": 1, "rect": [80, 95, 205, 127], "value": "R-42", "font_size": 11}
  ]
}
```

```sh
"$OMNIPDF_PYTHON" scripts/static_form.py preview form.pdf fields.json field-previews
"$OMNIPDF_PYTHON" scripts/static_form.py fill form.pdf fields.json filled.pdf --approval PREVIEW_HASH
```

Review the annotated PNGs before passing the approval hash from the preview command. The fill command rejects changed PDFs and field maps, boxes outside the visible page, overlapping fields and text overflow. It reopens the filled PDF and checks that every inserted value is inside its mapped box. The text is regular page content. Use a font-aware native form editor if the field needs scripts or glyphs the overlay cannot support.

## Deliver editable Word and a matching PDF

Install `python-docx>=1.2`, LibreOffice, qpdf and Poppler. Markdown input also needs Pandoc. Use a Word reference document when the organization supplies a style template.

```sh
"$OMNIPDF_PYTHON" scripts/docx_delivery.py report.md editable.docx document.pdf --expect-text "Approved allocation"
"$OMNIPDF_PYTHON" scripts/docx_delivery.py editable.docx reviewed.docx revised.pdf \
  --comment "Approved allocation" "Reconcile with the finance ledger." \
  --replace "41 units" "44 units"
```

The second command preserves review markup in Word and exports the new values to the PDF. Each automated comment or replacement must match a single editable body or table run. Images before or after a selection retain their position. For text on both sides of an inline object, use separate selections. Inspect formatting, relationships, fonts, tables and any existing review markup in the intended editor. You can edit the Word file and re-export it with fresh destinations.

## Use OmniPDF through MCP

Install the Python `mcp` SDK and run OmniPDF's stdio server with an explicit project directory:

```sh
"$OMNIPDF_PYTHON" scripts/mcp_server.py --workspace /absolute/path/to/project
```

In an MCP client's configuration, use the Python interpreter as the command and pass the server script plus `--workspace` and the project directory as arguments. The server provides `profiles`, `doctor`, `render`, `preview`, and `check_delivery`. Use project-relative paths. Rendering and delivery call the same checks as the CLI.
