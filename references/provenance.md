# Provenance

OmniPDF consolidates practices from the local PDF toolchain and the Agentic Awesome Skills catalog. Its package contains the workflows, code and assets needed to follow its instructions, with external programs installed separately. Source families below match the development inventory recorded on 3 December 2026.

| Source | Contribution to OmniPDF |
| --- | --- |
| Local `pdf2md` | Faithful Markdown, especially preserving label, value, unit, reference range and the notes attached to a record. The exact predecessor is a local Codex skill without a verified public source. |
| Local `pdf-conversion-router` and the [Agentic Awesome Skills edition](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/pdf-conversion-router/SKILL.md) | Source classification, structured extraction, engine-specific retries, additional reads and review of representative difficult pages. The local variant evolved an additional CLI flag for Markdown with HTML. The [extraction guide](extraction.md) consolidates the workflows. |
| Codex `pdf`, primary-runtime `pdf`, local `pdfs`, `pdf-official` and the historical AAS `pdf-official` | Consulted for PDF operations, form fields, rendering, page coordinates, document inspection and verification. The local OpenAI and Anthropic skill files have restricted licenses. OmniPDF implements its own instructions and utilities for those workflows. |
| Private document-export workflows | Consulted for genre-specific requirements and export checks. |
| Local `markdown-notes-to-pdf`, `cheat-sheet-builder`, Playground `university-cheat-sheets` | Markdown-to-print workflow, list semantics, consistent heading rhythm and source-preserving export. |
| Local `scientific-paper-pdf` and AAS [`latex-paper-conversion`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/latex-paper-conversion/SKILL.md) | The local workflow supplied the single-column LaTeX preprint template and preflight criteria. OmniPDF carries the generalized template and merges the preflight criteria into its layout checker. Publisher-class adaptation follows the specific venue. |
| Plugin `report-to-pdf`, `reports-pdfs-and-slide-automation` and AAS [`geo-report-pdf`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/geo-report-pdf/SKILL.md) | Consulted for print CSS, render readiness, chart packaging, report export and proof review. |
| AAS [`image-ocr`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/image-ocr/SKILL.md), [`canvas-design`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/canvas-design/SKILL.md), [`odoo-qweb-templates`](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/odoo-qweb-templates/SKILL.md) | Adjacent workflows for OCR, fixed-layout artwork and templated business documents. |
| Playground `html2realpdf` and OpenClaw [`nano-pdf`](https://github.com/openclaw/openclaw/tree/main/skills/nano-pdf) | Browser-rendered text-selectable PDFs, renderer diagnostics and verification of localized edits. |

The AAS catalog records [CC BY 4.0 for its original documentation](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/LICENSE-CONTENT). The extraction guidance summarizes and adapts `pdf-conversion-router` with revised tool commands and additional validation. [NOTICE](../NOTICE) records its attribution and the terms of embedded assets.

## Authoring references reviewed for this revision

The following sources informed the workflow and regression criteria. OmniPDF uses its own implementation, templates, assets and wording.

| Source | Practice adopted or retained |
| --- | --- |
| [MiniMax Code PDF skill](https://github.com/MiniMax-AI/minimax-code/blob/main/packages/local-runtime/assets/skills/pdf/SKILL.md) | Route by intended document and connect each recurring layout failure to a corrective action and a rendered check. |
| [MiniMax PDF](https://github.com/MiniMax-AI/skills/blob/main/skills/minimax-pdf/README.md) | Share color, spacing and type choices between title, body and evidence. Keep explicit source and output arguments for authoring. |
| [PDF Design Skills](https://github.com/janus-tiu/pdf-design-skills) | Select compositions for reader tasks, such as a prominent poster finding or a decision slide beside its evidence. Proof the result at its intended page size. |
| [PDF Forge](https://github.com/syx-labs/pdf-forge) | Treat projection and display formats as fixed frames. Verify the page count before publishing and limit image height while preserving proportions. |
| [Claude Skill Typst](https://github.com/lucifer1004/claude-skill-typst) | Match Typst syntax to the supported version and inspect page renders when changing a native template. |
| [OpenAI PDF skill](https://github.com/openai/skills/blob/main/skills/.curated/pdf/SKILL.md) | Inspect PNG page renders for physical layout and use text extraction for content checks. Repeat render checks after a meaningful adjustment. |
| [Typst](https://github.com/typst/typst) and [page reference](https://typst.app/docs/reference/layout/page/) | Use explicit page dimensions for custom book trim. Keep tables, headings and math as native elements. |
| [WeasyPrint](https://github.com/Kozea/WeasyPrint) and [API reference](https://doc.courtbouillon.org/weasyprint/stable/api_reference.html) | Use paged CSS for print flow and verify final pagination from the emitted PDF. |
| [Playwright](https://github.com/microsoft/playwright) and [PDF API](https://playwright.dev/docs/api/class-page#page-pdf) | Retain print backgrounds and CSS page geometry and request structure tags and an outline in Chrome output. |
| [LaTeX2e](https://github.com/latex3/latex2e) and [LaTeX Project PDF tagging](https://www.latex-project.org/publications/indexbytopic/pdf/) | Use the required class for academic submission and verify the actual export for equations, references and any claimed accessibility profile. |

## Assets and fixtures

- [Bundled fonts](../assets/fonts/README.md) lists the original binaries, upstream revisions, hashes and license notices. The rebuilt specialist PDFs embed Source Sans 3. The general negative fixtures use standard PDF Helvetica without embedding a font file.
- The full package’s `regression/build_cleared_fixtures.py` rebuilds the specialized PDF/A, PDF/UA, keyboard and two general controls from synthetic text and project inputs. It uses PDF/A's unmodified [sRGB2014 ICC profile](https://registry.color.org/rgb-registry/srgbprofiles) through WeasyPrint.
- The [Office math example](../assets/native-math.pptx) is an original synthetic slide with an editable OMML matrix and radical. It uses the basic `python-pptx` 1.0.2 default presentation structure under the [upstream MIT license](../licenses/python-pptx.txt). The generic printer settings and thumbnail were removed.
- The regression inputs and expected outputs use synthetic records, tables, signs and identifiers. The specialist signature uses a synthetic self-signed identity. Consulted skill files, external binaries, private source PDFs and other projects' fonts and samples are outside the package.

## Kami authoring

OmniPDF 1.7.0 adapts the axis steps and chart verification approach from Kami,
and resolves beautiful-mermaid colors using the same two-color sRGB model. It
adds original CSV fingerprints, explicit numeric locale, PDF figure checks and
OmniPDF theme roles and fonts. The brief and brand schemas are OmniPDF's own.
[Upstream snapshot](https://github.com/tw93/Kami/tree/4cd618e2462ea93d7b79d3f47259357ced269105) · [MIT notice](../licenses/kami.txt)
