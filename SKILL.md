---
name: omnipdf
metadata:
  version: "1.7.0"
license: MIT
description: Create and typeset PDFs, merge, split, extract, reorder, rotate or delete pages, fill forms, watermark, stamp, sign, redact, encrypt, compress, compare and convert PDFs, scans, images, tables and Markdown. Use for PDF layout, scientific LaTeX preprints, OCR, PDF/A and accessible PDF/UA. In italiano, usa per impaginare, unire, dividere, estrarre, riordinare, ruotare, eliminare o numerare pagine, compilare, firmare, oscurare, comprimere o convertire PDF e rendere ricercabili le scansioni.
---

# OmniPDF

For a new installation, follow the [cross-platform setup](README.md). Run `python scripts/doctor.py` with the selected interpreter to locate tools for the job.

Choose the output by its intended use. A searchable facsimile preserves page appearance. An editable manuscript preserves structure. Keep the source, write to a fresh path and work locally unless transmission is authorized.

| When the task is… | Open this guide |
|---|---|
| Writing, typesetting equations in any genre, exporting Office files, Markdown or a web page | [Authoring and typography](references/layout.md) and the [editable genre presets](references/genre-presets.md) |
| Preparing a scientific preprint or compiling LaTeX with equations, figures and citations | [Scientific preprints in LaTeX](references/scientific-preprints.md) |
| Typesetting a manuscript as a letter, thesis, scientific article or another named genre | [Markdown authoring profiles](references/typeset-profiles.md) |
| Applying a brand or theme, drawing a chart from CSV, or checking a design brief | [Branded and data-driven authoring](references/branded-authoring.md) |
| Resuming a long manuscript, tracking sources or reviewing copy | [Project state and source review](references/project-workflows.md) |
| Preparing a static form, SVG math, a diagram or an editable Word companion | [Optional authoring extensions](references/authoring-extensions.md) |
| Selecting a writing structure, publication convention or submission standard by genre | [Editorial guides by genre and destination](references/editorial-guides.md) |
| Converting PDF to Markdown, DOCX, editable PowerPoint (PPTX), HTML, JSON, CSV or searchable text, including OCR | [Extraction and reconstruction](references/extraction.md) |
| Making an image-only scan searchable while preserving appearance | Start from the original raster at its native resolution using `ocrmypdf --output-type pdf --optimize 0 -l LANGUAGE source.pdf searchable.pdf`. Check the final pixels and exact visible anchors, including diacritics. [OCR verification](references/extraction.md#ocr-and-searchable-facsimiles) |
| Joining, splitting, reordering, rotating, deleting, cropping, numbering, stamping, optimizing, editing or comparing | [Page and file operations](references/operations.md) |
| Compressing photographic scans to a byte target or creating PDF/A | [Compression and archival export](references/compression-and-archive.md) |
| Checking redactions, compression fidelity or visual differences | [Verification on a real document](references/verification.md) |
| Numbering or stamping rotated and cropped pages | [Bates numbering and stamps](references/stamps.md) |
| Creating PDFs from images, exporting page images or extracting embedded originals | [Image operations](references/operations.md#images) |
| Filling forms, signing, protecting, permanently redacting, producing PDF/A, PDF/UA or PDF/X | [Sensitive and standards-based workflows](references/assurance.md) |
| Delivering PDF/UA-1 | [PDF/UA-1 release checks](references/assurance.md#pdfua-1-release-checks) · Validate the final export, inspect table relationships and exercise links from the keyboard |
| Rebuilding a slide with editable equations or matrices | [Use native Office Math and verify a single-cell edit in a second export](references/extraction.md#editable-mathematical-slides) |
| Reviewing typographic defects, margins, embedded fonts, running heads or sparse pages | [Layout checks](references/layout-checks.md) |
| Finding a tested command or identifying losses for an editing task | [Operation status](references/operation-status.md) |
| Finding a tool, choosing a Python interpreter or recovering from a missing dependency | [Dependencies by operation](references/dependencies.md) |

For a new PDF, read the matching authoring profile before choosing a renderer. For a finished manuscript, run `python3 scripts/typeset.py source.md output.pdf --quality publication`. Start review with the QA report and page previews. At final size, verify the original values and associations, charts, formulas and reader actions that need manual review. For a verified handoff, record your review and run the [delivery check](references/delivery.md) on the final file. See the [verified authoring workflow](references/typeset-profiles.md#generate-with-publication-checks).

The full distribution includes the maintenance kit. Run `python3 regression/suite.py` after changing the skill or its toolchain.

1. **Inspect the source.** Check physical page boxes and labels, text layers, interactive features and signatures as relevant. Use `pdfinfo -box`, `pdffonts`, `pdfsig` or `python3 scripts/inspect_pdf.py input.pdf`. Map printed folios to physical pages before editing. Page selectors in these guides are physical and one-based unless specified otherwise.
2. **Resolve conflicts.** Name the properties that must survive. Preserve signed originals and label redacted derivatives unsigned. Include a sensitive original in delivery only when explicitly requested for that recipient. For archiving plus encryption, produce a PDF/A master and a protected distribution copy. For a strict byte limit, [compare compression candidates](references/operations.md#run-the-comparison) and report the measured size. If a necessary input is missing, complete independent work and identify the missing item.
3. **Order the work.** Edit the native source when available. Assemble and paginate before stamping. Redact before releasing derivatives. Inspect permitted changes on existing signatures, then sign the final revision using the authorized workflow.
4. **Verify the delivered file.** Reopen it in an independent reader and check what the request depends on, such as page order, exact values, signature coverage or file size. For designed documents, review thumbnails of every page and inspect dense tables, figures, notes, transitions and changed pages at reading size. Fix defects, repeat affected checks and disclose material loss or unresolved requirements.
