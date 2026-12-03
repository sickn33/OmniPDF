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

## Editable mathematical slides

1. **Rebuild native equations.** The [Office Math example](../assets/native-math.pptx) includes a matrix and square root. To adapt it, inspect `ppt/slides/slide1.xml` inside the PPTX. Preserve the DrawingML paragraph, `a14:m` wrapper and `m:oMath` tree. Use `m:m` for the matrix, `m:mr` for a row and `m:e` for a cell. For a square root suppress the empty degree slot. When reusing a template, replace its document title and regenerate or remove its preview thumbnail.
2. **Check the saved deck.** Run `python3 scripts/inspect_office_math.py deck.pptx --min-matrices N --min-radicals R`, substituting counts from the source. Compare the reported cell values. For embedded equation objects, use their native editor. Drawing shapes or editable text boxes alone lose matrix editing.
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
