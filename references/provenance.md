# Provenance

OmniPDF consolidates practices from the local PDF toolchain and the Agentic Awesome Skills catalog. Its package contains the workflows, code and assets needed to follow its instructions, with external programs installed separately. Source families below match the development inventory recorded on 3 December 2026.

| Source | Contribution to OmniPDF |
| --- | --- |
| Local `pdf2md` | Faithful Markdown, especially preserving label, value, unit, reference range and the notes attached to a record. The exact predecessor is a local Codex skill without a verified public source. |
| Local `pdf-conversion-router` and the [Agentic Awesome Skills edition](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/pdf-conversion-router/SKILL.md) | Source classification, structured extraction, engine-specific retries, additional reads and review of representative difficult pages. The local variant evolved an additional CLI flag for Markdown with HTML. The [extraction guide](extraction.md) consolidates the workflows. |
| Codex `pdf`, primary-runtime `pdf`, local `pdfs`, `pdf-official` and the historical AAS `pdf-official` | Consulted for PDF operations, form fields, rendering, page coordinates, document inspection and verification. The local OpenAI and Anthropic skill files have restricted licenses. OmniPDF implements its own instructions and utilities for those workflows. |
| Private document-export workflows | Consulted for genre-specific requirements and export checks. |
| Local `markdown-notes-to-pdf`, `cheat-sheet-builder`, Playground `university-cheat-sheets` | Markdown-to-print workflow, list semantics, consistent heading rhythm and source-preserving export. |
| Local `scientific-paper-pdf` and AAS [`latex-paper-conversion`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/latex-paper-conversion/SKILL.md) | Equation, float, bibliography and layout checks. OmniPDF's layout checker builds on the local scientific-paper check. Publisher-class adaptation follows the specific venue. |
| Plugin `report-to-pdf`, `reports-pdfs-and-slide-automation` and AAS [`geo-report-pdf`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/geo-report-pdf/SKILL.md) | Consulted for print CSS, render readiness, chart packaging, report export and proof review. |
| AAS [`image-ocr`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/image-ocr/SKILL.md), [`canvas-design`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/canvas-design/SKILL.md), [`odoo-qweb-templates`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/odoo-qweb-templates/SKILL.md) | Adjacent workflows for OCR, fixed-layout artwork and templated business documents. |
| Playground `html2realpdf` and OpenClaw [`nano-pdf`](https://github.com/openclaw/openclaw/tree/main/skills/nano-pdf) | Browser-rendered text-selectable PDFs, renderer diagnostics and verification of localized edits. |

The AAS catalog records [CC BY 4.0 for its original documentation](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/LICENSE-CONTENT). The extraction guidance summarizes and adapts `pdf-conversion-router` with revised tool commands and additional validation. [NOTICE](../NOTICE) records its attribution and the terms of embedded assets.

## Assets and fixtures

- [Bundled fonts](../assets/fonts/README.md) lists the original binaries, upstream revisions, hashes and license notices. The rebuilt specialist PDFs embed Source Sans 3. The general negative fixtures use standard PDF Helvetica without embedding a font file.
- The full package’s `regression/build_cleared_fixtures.py` rebuilds the specialized PDF/A, PDF/UA, keyboard and two general controls from synthetic text and project inputs. It uses PDF/A's unmodified [sRGB2014 ICC profile](https://registry.color.org/rgb-registry/srgbprofiles) through WeasyPrint.
- The [Office math example](../assets/native-math.pptx) is an original synthetic slide with an editable OMML matrix and radical. It uses the basic `python-pptx` 1.0.2 default presentation structure under the [upstream MIT license](../licenses/python-pptx.txt). The generic printer settings and thumbnail were removed.
- The regression inputs and expected outputs use synthetic records, tables, signs and identifiers. The specialist signature uses a synthetic self-signed identity. Consulted skill files, external binaries, private source PDFs and other projects' fonts and samples are outside the package.
