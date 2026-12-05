# Extraction and reconstruction

## Select an extraction route

1. **Sample the pages.** Inspect an early passage, the hardest structure and the content most important to the user. Classify each sampled page as native text, embedded OCR, scan or mixed. Compare copied text with visible glyphs when encoding looks wrong. Distinguish page scans from photographs with native captions.
2. **Read native text first.** Run `pdfinfo input.pdf` and `pdftotext -layout input.pdf layout.txt`. Plain text or Markdown usually suits narrative material. For structured output, check local OpenDataLoader help. One route is `opendataloader-pdf input.pdf -o work -f markdown --markdown-with-html --image-output off`. Keep images and captions when requested. Use positional JSON when blocks must trace back to pages.
3. **Inspect table boundaries.** Compare detected rows against positional extraction. Try `--table-method cluster` for lab grids or weak structure. Start slide decks without clustering. Inspect each column’s first characters, multirow headers, sparse records and continuation rows. Preserve merged cells with HTML when appropriate.
4. **Diagnose a failed route.** Use word boxes for fused rows, rendered pages for clipping and reading order for columns. LiteParse can supply bounding boxes, screenshots or a quick independent extract. Compare a representative sample before changing engines. Confirm the destination and authorized data scope before sending pages to a hybrid service.
5. **Clean and verify.** Remove repeated running furniture, wrap artifacts and duplicated bullets. Keep meaningful repetition, sparse tables, page anchors, hierarchy and notes. Mark uncertain fields with their source pages. Check later pages too. When changing a routing heuristic, retest a real target and a difficult public fixture when available, including a previously successful case.

## OCR and searchable facsimiles

1. Check the installed OCR languages. For example, with Italian and English source pages use `ocrmypdf -l ita+eng --rotate-pages --deskew --skip-text input.pdf searchable.pdf`, then extract the text.
   For a facsimile, choose verification words from the visible scan before running OCR. Include a title or name with a diacritic and a number when present. Search the final PDF for those exact strings, preserving accents and digit forms. If a word fails, retry the affected page with the source language and original resolution, then compare the new visible rendering and extracted text. Record any unresolved character.
2. Inspect mixed pages individually. A native header can make skip-text bypass a scanned body. Try redo mode for a defective OCR layer or OCR a page render as secondary evidence. Force-rasterization changes vectors, native text and forms. Choose it only for affected content when that tradeoff is acceptable.
3. Compare critical identifiers, internal spaces, dates, decimal marks and superscripts with the rendered source. Search the final PDF for exact terms and extract each affected page independently.
4. For a merged OCR label, repair the invisible text using confirmed tokens and positions. Preserve native content and avoid overlapping duplicate layers. Reopen, repeat the search and compare the affected page with the source. Mark any term that still requires guessing.

## Choose a deliverable

| Output | Acceptance test |
|---|---|
| Markdown or structured notes | Source title, page anchors where relevant, correct section order, table units and note attachment. Keep a faithful transcription separate from any requested summary. |
| CSV/XLSX | One record per row, units in headers or separate columns, exact signs, leading zeros and local decimal conventions. Compare counts, subtotals and a cross-page row. Use separate tables/sheets for incompatible schemas. |
| HTML | Semantic headings and tables, linked assets, explicit document language and usable reading order. Open the delivered file offline if that is the intended use. |
| JSON/RAG | Stable page IDs, block types, coordinates and coordinate system, reading order, table cells and provenance. Parse the JSON and trace a sample record back to its rendered page. |
| DOCX/PPTX | Rebuild editable paragraphs, tables, lists or slide objects from verified structure. For DOCX, a reviewed Markdown intermediate can go through Pandoc. Reopen, edit a cell and export again. Page snapshots are appropriate for a requested facsimile. |
| TXT | Check page boundaries, columns, hyphenation and the last paragraph against the page. |

## Export and verify a PDF table

Use the table export for an editable record of one logical table. Choose a new destination ending in `.csv`, `.md`, `.docx` or `.xlsx`. The output contains one rectangular table with one header row. The route uses PyMuPDF and Poppler's `pdftotext`. Markdown and DOCX also use Pandoc. XLSX uses the optional `openpyxl` package in the selected Python environment.

```sh
"$OMNIPDF_PYTHON" scripts/export_tables.py input.pdf figures.csv
"$OMNIPDF_PYTHON" scripts/verify_export.py input.pdf figures.csv
```

The automatic route requires a single detected ruled table. Both commands compare PDF cell text from PyMuPDF and Poppler and check for visible text in the selected region. They reopen the saved format and compare every cell. The JSON result records the row and column counts, the number of cells checked and file hashes. An automatic check is labeled `machine-checked`.

Use `--spec review.json` on both commands to select parts across pages, identify a table among several, or check rows and subtotals you reviewed on the rendered PDF. Number PDF pages and tables from one. Within a page, ruled tables are ordered by their top edge and then by their left edge. List parts in PDF reading order. The first part supplies the header. Each continuation must show the same header or specify `"header": false` when it starts with data. Data row numbers are global across the stitched table and exclude the header. Supply at least one full sample row per part and use the exact column order seen on the page.

```json
{
  "parts": [{"page": 1}, {"page": 2, "table": 1}],
  "rows": 3,
  "columns": 3,
  "samples": [
    {"page": 1, "row": 1, "cells": ["001", "April", "1.200,50"]},
    {"page": 2, "row": 2, "cells": ["002", "May", "-200,25"]}
  ],
  "subtotals": [
    {
      "column": 3,
      "first_row": 1,
      "last_row": 2,
      "total_row": 3,
      "decimal_mark": ",",
      "group_mark": ".",
      "expected": "1000.25"
    }
  ]
}
```

Each optional subtotal checks an inclusive range of data rows in one column. Write the expected value with a decimal point and omit digit grouping. The decimal mark defaults to a point. Supply `group_mark` for grouped inputs. If the PDF prints a subtotal, set `total_row` to check the printed value as well. The result is labeled `reviewed-samples` and lists the source pages for those samples.

For borderless tables, add `"grid": {"x": [40, 100, 230, 340], "y": [80, 110, 142]}` to a part. Give the complete list of column and row edges, including the outer edges, in PDF points measured from the top left of the unrotated crop box. Use `pdftotext -cropbox -bbox-layout input.pdf words.html` to find word positions and confirm the edges against the rendered page.

XLSX uses text cells to preserve identifiers, decimal punctuation and strings that resemble formulas. Import CSV columns as text for the same behavior in a spreadsheet. Markdown uses an explicit pipe grid and DOCX uses native Word table cells. Layout whitespace within a cell becomes a single space.

An inconclusive extraction exits with code 2 and leaves the destination empty. Causes include missing table rules without a reviewed grid, conflicting text evidence, obscured values, merged cells and raster content inside the table. An invalid review, a changed export cell or a failed subtotal exits with code 1. For scans, resolve the OCR and review each critical value before rebuilding an editable table.

## Editable mathematical slides

1. **Rebuild native equations.** The [Office Math example](../assets/native-math.pptx) includes a matrix and square root. To adapt it, inspect `ppt/slides/slide1.xml` inside the PPTX. Preserve the DrawingML paragraph, `a14:m` wrapper and `m:oMath` tree. Use `m:m` for the matrix, `m:mr` for a row and `m:e` for a cell. For a square root suppress the empty degree slot. When reusing a template, replace its document title and regenerate or remove its preview thumbnail.
2. **Check the saved deck.** Run `"$OMNIPDF_PYTHON" scripts/inspect_office_math.py deck.pptx --min-matrices N --min-radicals R`, substituting counts from the source. Compare the reported cell values. For embedded equation objects, use their native editor. Drawing shapes or editable text boxes alone lose matrix editing.
3. **Exercise a real edit.** Reopen the deck in the intended editor. On a disposable copy, change one actual cell or radicand. Export both decks separately. For unattended LibreOffice, locate `soffice` on PATH or in the system/user application folder. Run the same executable for each deck using fresh output directories:

   ```sh
   soffice -env:UserInstallation=file:///absolute/path/to/private-profile \
     --headless --convert-to pdf --outdir OUTPUT DECK.pptx
   ```

   The headless route works without Python UNO. Editing native OMML directly in a scratch archive tests the file and exporter. Record whether an interactive editor was also tested.
4. **Compare the final renders.** A cached fallback picture can survive a native edit. Verify that only the intended mathematical value changed in the scratch export. Check operators, bases, exponents, radicals, cell values, equation proportions, panel bounds and line breaks at presentation size. Deliver the original mathematical values.

## High-stakes tables and forms

1. Compare two independent views, such as PyMuPDF word positions and Poppler layout text. Resolve discrepancies against the rendered page.
2. Verify **every critical record**, including later pages. Keep the analyte, specimen when present, result, unit, reference interval and flag in the same row. Keep counts and percentages separate and preserve comparator signs, decimal separators and blanks.
3. Attach method notes, legends and comments to the owning section. For prescriptions, check identifiers, dates, dosages and quantities. State which fields or pages remain uncertain.
