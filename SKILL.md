---
name: omnipdf
metadata:
  version: "2.2.0"
license: MIT
description: Create and typeset PDFs, merge, split, extract, reorder, rotate or delete pages, fill forms, watermark, stamp, sign, redact, encrypt, compress, compare and convert PDFs, scans, images, tables and Markdown. Use for PDF layout, scientific LaTeX preprints, OCR, PDF/A and accessible PDF/UA. In italiano, usa per impaginare, unire, dividere, estrarre, riordinare, ruotare, eliminare o numerare pagine, compilare, firmare, oscurare, comprimere o convertire PDF e rendere ricercabili le scansioni.
---

# OmniPDF

For a new installation, follow the [cross-platform setup](README.md). Set `OMNIPDF_PYTHON` to the interpreter with the packages for your operation and run `"$OMNIPDF_PYTHON" scripts/doctor.py` to locate tools. [Select the interpreter](references/dependencies.md#select-the-python-interpreter)

Choose the output by its intended use. A searchable facsimile preserves page appearance. An editable manuscript preserves structure. Keep the source, write to a fresh path and work locally unless transmission is authorized.

Choose the row by the requested result. If the task combines several results, use each matching row at its own step, then verify the final file.

| Requested result | Open this guide |
|---|---|
| A typeset PDF from Markdown or Typst | [Typesetting profiles and publication checks](references/typeset-profiles.md). For Markdown equations rendered as SVG by WeasyPrint, see the [MathJax route](references/authoring-extensions.md#render-markdown-math-in-weasyprint). |
| A PDF using LaTeX or a venue-specific preprint template | [Scientific preprints](references/scientific-preprints.md) |
| A PDF from Office, HTML, or a live website | [Other authoring sources](references/layout.md#other-sources) |
| A genre or submission specification | [Editorial guides by genre and destination](references/editorial-guides.md) |
| An approved design applied to a manuscript, a CSV chart, a diagram or brief validation | [Branded and data-driven authoring](references/branded-authoring.md) |
| Draft colors, fonts or logo candidates from a website | [Website brand extraction with `brand_extract.py`](references/authoring-extensions.md#draft-a-brand-from-a-website) |
| A saved project, source register or editorial review | [Project state and source review](references/project-workflows.md) |
| An editable Word manuscript paired with a PDF | [Word companion delivery](references/authoring-extensions.md#deliver-editable-word-and-a-matching-pdf) |
| Text, tables, an editable reconstruction, or searchable pages from a PDF or scan | [Extraction and reconstruction](references/extraction.md). Select searchable facsimile for page appearance, native Office Math for editable slide equations, or the table export workflow for structured cells. |
| Assembled, reordered, rotated, cropped, resized, locally edited, flattened, grayscale or repaired pages | [Page and file operations](references/operations.md) |
| A text, image or PDF stamp, a signature image, Bates numbering or physical pagination | [Stamps and placement](references/stamps.md) |
| A PDF made from images, page images, or original embedded images | [Image operations](references/operations.md#images) |
| A filled AcroForm or a mapped static PDF form | [AcroForm fields](references/assurance.md#forms) or [static form overlay](references/authoring-extensions.md#preview-and-fill-a-static-form), according to the form type |
| Certificate signing, password protection, authorized unlocking or permanent redaction | [Signatures, encryption and redaction](references/assurance.md) |
| A smaller PDF | [Lossless candidates](references/operations.md#lossless-compression-with-a-byte-limit) or [selected-photo compression](references/compression-and-archive.md#compress-selected-photographs) |
| An archival PDF/A, an accessible PDF/UA-1 or a PDF/X press proof | [Archival, accessible and press output](references/assurance.md#archival-accessible-and-press-output) |
| A comparison or verification report for existing PDFs | [Final PDF verification](references/verification.md) for visual, text, compression and redaction checks. Use [layout checks](references/layout-checks.md) for typography and page geometry. |
| A delivery receipt for a reviewed candidate | [Delivery check](references/delivery.md) |
| Tool calls from an MCP client | [Local stdio server with `mcp_server.py`](references/authoring-extensions.md#use-omnipdf-through-mcp) |

Use the [operation status matrix](references/operation-status.md) for preservation limits and regression groups, and the [dependency table](references/dependencies.md) for tool setup.

## Choose the visual theme

Honor the user's palette or brand file. Otherwise, when authoring from Markdown, always choose a theme for the genre, audience and print constraints, or pass `--theme auto` to map from `--profile`. Each theme selects a [structural style](references/typeset-profiles.md#choose-a-theme).

Apply explicit color, font and trim requests over the theme defaults. Set palette roles with `--ink`, `--muted`, `--accent`, `--paper-color`, `--surface` and `--border`. For print profiles, use `--paper 170x240mm`, `--orientation`, `--margin`, `--font-size` and `--line-height` as requested. Keep `--quality publication` enabled to verify the rendered result.

Select any of the 16 bundled SIL OFL families directly with `--heading-font`, `--body-font` or `--mono-font`. Choose from Source Serif 4, Source Sans 3, Source Code Pro, STIX Two Math, Noto Sans CJK SC, Noto Sans Arabic, Inter, IBM Plex Sans, IBM Plex Mono, Playfair Display, EB Garamond, Space Grotesk, Fraunces, JetBrains Mono, Barlow and Barlow Condensed. Use `--font-dir` for additional local faces.

| Document or constraint | Theme |
| --- | --- |
| Monochrome or general purpose | `bw` for black ink on white, `grayscale` for tonal reports, `inkwash` for soft pearl-gray monochrome books, `classic` for neutral or large-print documents |
| Business | `executive` for board briefs, `financial` for investor reports, `consulting` for strategy decks, `bordeaux` for marketing strategies, `evergreen` for ESG and clean-tech, `crimson` for policy and risk briefs, `copper` for industrial and real estate strategy, `ocean` for maritime and logistics, `amber` for energy and commodities, `indigo` for AI, VC and fintech, `royal` for prestige institutional reports, `cerulean` for modern SaaS strategy |
| Product and engineering | `swiss` for modern briefs and CVs, `technical` for engineering specs, `minimal` for restrained portfolios, `nordic` for SaaS reports, `cobalt` for design systems and product launches, `blueprint` for hardware and systems schematics, `carbon` for industrial design, `mint` for healthtech and fintech, `signal` for safety manuals and changelogs, `glacier` for biotech and Nordic tech specs |
| Publishing | `monograph` for books, `academic` for scholarly papers, `editorial` for narrative case studies, `magazine` for cultural features, `ivory` for essays, `newspaper` for bulletins, `terracotta` for studio features, `ochre` for museum catalogues, `vermilion` for literary magazines, `parchment` for historical monographs, `vellum` for university press editions, `cypress` for architecture monographs, `gazette` for policy digests, `saffron` for culinary and travel annuals, `terrazzo` for design and hospitality magazines, `sepia` for archival reprints |
| Legal and specialist | `formal` for contracts and official letters, `botanical` and `sage` for sustainability, wellness and hospitality, `architectural` for architecture and real estate, `clinical` for protocols, `slate` for technical reports |
| Study guides and oral exam notes | `study-guide` (teal), `study-warm` (warm cream & burgundy) and `study-slate` (crisp white & indigo) with `--profile report` for Barlow text, condensed headings, striped tables and a numbered footer |
| Dark slides, pitch decks, portfolios and posters | `obsidian` for charcoal and amber, `midnight` for navy and cyan, `graphite` for charcoal and coral, `forest-dark` for pine and mint-emerald, `plum` for aubergine and lavender, `nocturne` for cosmic indigo and electric blue, `espresso` for dark roast and champagne-gold, `burgundy-dark` for oxblood and rose-gold, `terminal` for carbon-black and phosphor-green |

Use `kicker` and `deck` to frame a report or book title. Group decisions and evidence with `.executive-summary`, `.metrics` with nested `.kpi` cards, or `.key-finding`. Use `.callout`, `.note`, `.warning` or `.tip` for asides and admonitions, `.pullquote` and `.source` for attributed quotations, and `.two-column` or `.comparison` for paired panels. Start with `.cover`, order a sequence with `.steps` or `.timeline`, list verification items with `.checklist`, and group panels or labels with `.cards` or `.tags`. In `chart.py` specs, use `headline`, `subtitle` and `source` when a figure needs context or a credit.

## Verify the output

For a finished Markdown manuscript, run `"$OMNIPDF_PYTHON" scripts/typeset.py source.md output.pdf --profile report --theme auto --quality publication`. Start review with the QA report and page previews. At final size, verify the original values and associations, charts, formulas and reader actions that need manual review. See the [verified authoring workflow](references/typeset-profiles.md#generate-with-publication-checks).

The full distribution includes the maintenance kit. Run `"$OMNIPDF_PYTHON" regression/suite.py` after changing the skill or its toolchain.

1. **Inspect the source.** Check physical page boxes and labels, text layers, interactive features and signatures as relevant. Use `pdfinfo -box`, `pdffonts`, `pdfsig` or `"$OMNIPDF_PYTHON" scripts/inspect_pdf.py input.pdf`. Map printed folios to physical pages before editing. Page selectors in these guides are physical and one-based unless specified otherwise.
2. **Resolve conflicts.** Name the properties that must survive. Preserve signed originals and label redacted derivatives unsigned. Include a sensitive original in delivery only when explicitly requested for that recipient. For archiving plus encryption, produce a PDF/A master and a protected distribution copy. For a strict byte limit, [compare compression candidates](references/operations.md#run-the-comparison) and report the measured size. If a necessary input is missing, complete independent work and identify the missing item.
3. **Order the work.** Edit the native source when available. Assemble and paginate before stamping. Redact before releasing derivatives. Inspect permitted changes on existing signatures, then sign the final revision using the authorized workflow.
4. **Verify the delivered file.** Reopen it in an independent reader and check what the request depends on, such as page order, exact values, signature coverage or file size. For designed documents, review thumbnails of every page and inspect dense tables, figures, notes, transitions and changed pages at reading size. Fix defects, repeat affected checks and disclose material loss or unresolved requirements. Never state that a PDF is ready, finished, done or delivered unless the publication QA report — and, when a receipt is required, `scripts/check_delivery.py` — returned a passing verdict. Name the check and quote its [verdict string](references/verification.md#completion-verdicts-and-evidence) and supporting counts from a re-read of the produced file (for tables, `rows_observed` against `rows_expected`, `rows_verified` and the `last_column` match) plus every open `manual-review` or `partial` item; the agent's own claim is never evidence.
