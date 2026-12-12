# OmniPDF release history

## 2.2.0 · 2026-12-12

- Expand OmniPDF's editorial theme library from 26 to **60 curated themes** in `assets/themes.json` by adding 34 new themes across all seven visual architectures: monochrome (`inkwash`), study guides (`study-warm`, `study-slate`), executive bands (`evergreen`, `crimson`, `copper`, `ocean`, `amber`, `indigo`, `royal`, `cerulean`), Swiss grids (`cobalt`, `blueprint`, `carbon`, `mint`, `signal`, `glacier`), classical book/monograph styles (`sage`, `parchment`, `vellum`, `cypress`, `sepia`), editorial mastheads (`ochre`, `vermilion`, `gazette`, `saffron`, `terrazzo`), and dark decks (`graphite`, `forest-dark`, `plum`, `nocturne`, `espresso`, `burgundy-dark`, `terminal`). Across all 60 themes, the minimum contrast for ink, muted and accent text on paper, surface, row tint and code surface is 5.13:1.
- Add twelve new deterministic, publication-grade chart types to `scripts/chart.py` (bringing the chart library from 8 to **20 types**): `lollipop` (horizontal stem-and-dot comparison), `scatter` (numeric X/Y scatter plots up to three series with accessible marker shapes and optional `x_unit`), `slope` (before-and-after slopegraphs with collision-avoiding labels), `grouped_hbar` (clustered multi-series horizontal bars), `bullet` (Stephen Few KPI scorecard bars with qualitative bands and target markers), `dumbbell` (horizontal range/shift comparison), `heatmap` (theme-tinted matrix with contrast-checked cell labels), `radar` (multi-axis polygon profile comparison), `funnel` (conversion stage funnel with retention percentages), `box_plot` (five-number statistical summary box-and-whisker plots), `stacked_hbar` (stacked nonnegative horizontal bars with row totals), and `diverging_hbar` (mirrored left/right horizontal bars around a shared zero baseline).
- Add `scripts/theme_specimen.py` and `scripts/chart_specimen.py` (plus matching `theme_specimen()` and `chart_specimen()` MCP tools) to generate visual vector PDF swatch books of all 60 bundled themes and all 20 deterministic chart types under any chosen theme.
- Add native JSON schema discovery via `--list-charts`, `--list-components`, and `--list-profiles` in `scripts/typeset.py`, paired with read-only `list_charts()` and `list_components()` tools in `scripts/mcp_server.py`.
- Add four new shared dual-engine Markdown authoring components across `assets/authoring.lua`, `assets/omnipdf.typst`, and `assets/print.css`: `::: {.warning}` and `::: {.tip}` (semantic admonitions with RTL support), `::: {.comparison}` (two-panel top-accented side-by-side comparison), and `::: {.checklist}` (structured verification checklist with ballot boxes), verified under strict publication QA in both Typst and WeasyPrint.

## 2.1.0 · 2026-12-12

- Add the `study-guide` theme for study notes and oral exam guides with bundled Barlow and Barlow Condensed fonts. The Markdown report layout includes a centered title, alternating table rows, tinted callouts and numbered footers in Typst and WeasyPrint.
- Reserve space for the page number on study guides with long titles. Keep evidence slides monochrome when using monochrome themes.
- Preserve the relative size of small horizontal bars and candlesticks. Zero bars leave no mark and equal open and close prices draw a line. Rebuild previously generated charts before checking them.
- Fix rotated static form previews on cropped pages and multiline field appearance dictionaries. Flag explicitly hidden text in exported DOCX table cells.
- Warn when merging outlines from tagged PDFs discards logical structure. Review table header associations manually for complex spanning headers.
- Check actual header spans in the native HTML regression and verification example so that WeasyPrint 70 and earlier releases report the appropriate advisory.

## 2.0.0 · 2026-12-09

- Bundle **eight additional SIL OFL 1.1 font families** (26 static faces: Inter, IBM Plex Sans, IBM Plex Mono, Playfair Display, EB Garamond, Space Grotesk, Fraunces 72pt, and JetBrains Mono) alongside the original six — **14 bundled OFL families total** — with upstream licenses, pinned provenance, SHA-256 manifests, `check_layout.py` allowlists, and tailored typographic pairings across all 24 themes.
- Add first-class custom typography, geometry, and palette overrides across `typeset.py`, frontmatter, `brand.yaml`, and `mcp_server.py`: `--heading-font`, `--body-font`, `--mono-font`, `--font-dir` (with workspace containment and bundled fallbacks), custom `--paper WxH` (`mm`/`in`/`pt`), `--orientation` on all print profiles (preserving landscape wide tables), `--margin`, `--font-size`, `--line-height`, and full palette overrides (`--ink`, `--muted`, `--accent`, `--paper-color`, `--surface`, `--border`) with WCAG AA 4.5:1 validation and rejection of untrusted `custom-*` frontmatter keys.
- Add native JSON discovery for agents and MCP clients: `--list-themes` and `--list-fonts` in `scripts/typeset.py`, paired with read-only `list_themes()` and `list_fonts()` tools in `scripts/mcp_server.py`.
- Add `stacked_bar` and `area` chart types to `scripts/chart.py` with byte-deterministic rebuilds, `chart.py check` verification, and strict dark-theme PDF QA on `obsidian` and `midnight` across Typst and WeasyPrint.
- Refresh `README.md`, `SKILL.md`, and authoring reference guides to document all 24 themes, 6 structural architectures, 14 bundled OFL font families, editorial components, custom controls, and discovery tools.

## 1.12.0 · 2026-12-09

- Expand OmniPDF to **24 curated editorial themes** in `assets/themes.json` by adding seven new themes: dark editorial decks (`obsidian`, `midnight`), luxury parchment (`ivory`), medical/life-sciences (`clinical`), modern SaaS (`slate`), Mediterranean design (`terracotta`), and broadsheet press (`newspaper`). All 144 required contrast pairs pass at ≥ 5.13:1 WCAG AA, with full-page dark backgrounds verified across Typst and WeasyPrint.
- Introduce **six structural layout architectures (`theme-style`)** — `masthead` (double-rule press masthead), `swiss-grid` (3 pt accent bar + architectural section hairlines), `executive-band` (accent-ruled summary band), `classical` (generous literary openings), `dark-deck` (full dark page canvas with luminous accents), and `monochrome` (pure print hierarchy) — with parity across `assets/omnipdf.typst`, `assets/omnipdf.html`, and `assets/print.css`.
- Disable hyphenation across titles, headings, kickers, decks, and subtitles in both Typst and WeasyPrint, improve vertical rhythm around headings and metric strips, and prevent `.chapter-opening` negative indents on contract headings.
- Add four new shared dual-engine authoring components in `assets/authoring.lua`, `assets/omnipdf.typst`, and `assets/print.css`: `::: cover` (editorial cover page), `::: cards` (2–3 column structured card grid), `::: steps` / `::: timeline` (vertical accent-axis roadmap), and `::: tags` (editorial metadata strip), documented across `SKILL.md`, `references/typeset-profiles.md`, and `references/branded-authoring.md`.

## 1.11.0 · 2026-12-09

- Expand OmniPDF's editorial theme library from 5 to **17 curated themes** in `assets/themes.json`: pure print monochrome (`bw`, `grayscale`), neutral (`classic`), business & finance (`executive`, `financial`, `consulting`), Swiss/technical/minimal (`swiss`, `technical`, `minimal`, `nordic`), literary & publishing (`monograph`, `editorial`, `academic`, `magazine`), and legal/domain (`formal`, `botanical`, `architectural`). Every theme is verified at ≥ 4.5:1 WCAG AA contrast across paper and surface tokens, with `bw` and `grayscale` verified strictly achromatic (`R == G == B`).
- Add profile-aware `--theme auto` (CLI, Markdown frontmatter, and MCP) mapping each of the 12 authoring profiles to its tailored editorial theme while preserving full backwards compatibility when `--theme` is omitted.
- Add a prescriptive agent theme-selection matrix in `SKILL.md`, `references/typeset-profiles.md`, and `references/branded-authoring.md` so agents proactively select the best theme and editorial components for each document.

## 1.10.0 · 2026-12-09

- Add three editorial built-in themes (`swiss`, `monograph`, `executive`) alongside `classic` and `editorial` in `assets/themes.json`, with verified ≥ 4.5:1 WCAG AA contrast across all paper and surface combinations (lowest tested contrast 5.59:1), extended surface/hairline/display design tokens (`--omnipdf-hairline`, `--omnipdf-row-tint`, `--omnipdf-code-surface`, `--omnipdf-display-font`), and dynamic theme discovery across `typeset.py`, `chart.py`, `mermaid_normalize.py`, and `mcp_server.py`.
- Elevate Typst and WeasyPrint editorial typography and profile craft across `omnipdf.typst`, `omnipdf.html`, `print.css`, `book.css`, `running-head.css`, and `typeset-profiles.css`: opening pages with optional `kicker`, short accent rule, display title, `deck`, compact byline strip, and shared `abstract`/summary blocks; booktabs-grade tables (0.8 pt outer rules, 0.35 pt header rule, tabular numerals, headerless table protection); distinct code/row/callout surfaces; fixed `pre > code` size compounding; RTL-aware quotes; and tailored visual identity across all 12 profiles.
- Add shared dual-engine Markdown authoring blocks in `assets/authoring.lua` (`.executive-summary`, `.metrics`/`.kpi`, `.callout`, `.note`, `.key-finding`, `.pullquote`, `.source`, `.two-column`) with paired Typst and WeasyPrint regressions in `regression/typeset_profiles.py`.
- Upgrade `scripts/chart.py` and `scripts/mermaid_normalize.py` to publication-grade data graphics: optional `headline`, `subtitle`, `source`, and `note` fields, direct bar-tip and line-endpoint labels, measured-width wrapping top-left legends, waterfall floating delta labels, brand-derived donut palettes with centered totals and aligned legend columns, and stronger Mermaid node hierarchy.

## 1.9.0 · 2026-12-09

- Accelerate core verification and extraction paths: stream bounded `pdftoppm` batches and compute Pillow channel/tile raster diffs (with pure-Python fallback) in `verify_pdf.py`, group redaction verification renders by page, extract table cells once per page in `verify_export.py`, eliminate quadratic width rescans and add exact-match row alignment fast paths in `table_fidelity.py`, and speed up `rendered_text.py`, `check_layout.py`, `source_fidelity.py`, `publication_checks.py` (in-process layout checks), `compress_photos.py` (decoded pixel caching), and `compression_candidates.py` (concurrent `qpdf` candidates).
- Parallelize `regression/suite.py` (`--jobs`) and `regression/long_documents.py` with deterministic result ordering, reducing full-suite wall-clock runtime by ~3× while adding git revision metadata to JSON suite reports.
- Harden authoring, MCP and web workflows: confine MCP Markdown/HTML renders and offline Typst/WeasyPrint execution to the workspace and bundled assets, block private/reserved IPs and unbounded redirect bodies in `brand_extract.py`, validate `source_register.py` container schemas, use OS-backed file locks with pre-save validation in `project_state.py`, decode URL-encoded chart paths with spaces, and resolve temporary profile paths in `docx_delivery.py` on Python 3.11+.
- Close verification and PDF operation gaps: detect printable form widgets obscuring text in `rendered_text.py`, reconcile tagged and geometric tables in partially tagged PDFs without false positives on multipage repeated headers or merging distinct adjacent tables, reject hidden XLSX rows/columns in `verify_export.py` and unknown check statuses in `check_delivery.py`, support rotated-page external links and wrapped CJK prose in `source_fidelity.py`, guard `check_structure_ids.py` and `table_headers.py` against cyclic indirect arrays, deduplicate `/Figure` tag matching in `publication_checks.py`, scale `page_ops.py` crops by `/UserUnit`, check rendered horizontal and vertical ink bounds in `edit_pdf.py`, and publish stamped/compressed PDFs and verification bundles atomically with rollback and commit binding.

## 1.8.1 · 2026-12-05

- Report every table in the reviewed PDF, not only the ones a source row happened to match. A whole table added to the PDF is a `table-extra` finding, a repeated one is `table-duplicated`, and a table left outside a partial CSV inventory is an advisory rather than a silent pass. Each report now carries a `table_inventory` count of expected, observed, compared, missing, unmatched and unverified tables.
- Recognise a non-ASCII external address as the same link as the percent-encoded form the engine writes, while reserved escapes such as `%2F` and `%25` still distinguish two addresses.
- Compute a table's logical width from its spans, so a header using `rowspan` or `colspan` is compared against the columns it really declares. When the structure tree publishes no span coverage, place the reported header cells on the source grid and raise `table-header-span-not-declared` for the visual review.
- Judge rendered text as it prints: a printable annotation that covers glyphs is reported as `text-obscured`, while the same mark at screen only is not.
- Keep the PDF/UA-1 verdict inspectable. The QA report records the validator profile, flavour, build and the digest of its own JSON report, retained beside the PDF as `.verapdf.json`.
- Ship a `verification.zip` a reviewer can read: the suite evidence plus eight worked examples, each produced by the shipped scripts while the archive was built and read back before it was included.

## 1.8.0 · 2026-12-05

- Require a passing verdict and the counts it rests on before any statement that a PDF is ready, finished or delivered. Document the publication QA and delivery receipt verdict strings, what each permits and how to quote table row and column evidence.
- Compare PDF tables against RFC 4180 CSV sources with `--table-csv`, in place of or alongside a Markdown or native source. Report the same row, column and cell findings, and block publication on a difference.
- Compare structurally identified PDF tables with Markdown and native HTML sources. Report row and column counts, missing or reordered rows, cell differences and per-column checksums. Include the last column and an optional selected column.
- Check rendered text visibility and table legibility as part of publication QA. Track individual external link labels and destinations and defer unsupported content for review.
- Require explicit passing manual outcomes for delivery. Invalidate project receipts when registered local evidence changes. Validate veraPDF's result type, profile and exit status with a bounded runtime.
- Export tables to CSV, XLSX, Markdown and DOCX and verify the saved cells against the PDF. Support reviewed cross-page samples, grid boundaries and subtotals.
- Preview stamp and form coordinates on a grid, align pages across revision comparisons and preserve tags for supported text edits. Refuse edits to obscured text.
- Include the original Italian stress manuscripts, the 1.7.1 regression evidence and checks for broken documentation anchors and optimized regression invocations.

## 1.7.1 · 2026-12-04

- Require build fingerprints for tracked supporting files before resuming page review. Accept changed files with `reopen` and attach a matching rebuild.
- Preserve inline images and run formatting during Word comments and tracked replacements. Reject selections that cross embedded objects.
- Restore contrast for themed slide takeaways and wrap multiseries chart legends within the canvas.
- Detect changes to signed values and scientific notation in editorial review.
- Score visible chart values and figure alternatives separately. Save path-free trial command evidence and the candidate hash at the end of each session.

## 1.7.0 · 2026-12-04

- Add classic and editorial Markdown themes with reusable brand profiles.
- Build and verify bar, horizontal bar, line, waterfall, donut and candlestick SVGs against pinned CSV data and audit the PDF figure tags.
- Add an optional publication brief with verified requirements, review tasks, and profile-specific review guidance.
- Include a revised synthetic marketing report with two brand profiles and three chart specifications.
- Normalize supported beautiful-mermaid graph SVGs to static colors and check annotated diagram geometry.
- Persist project inputs, decisions, open review tasks and candidate artifacts across sessions. Track optional research sources and check editorial revisions.
- Add an optional MathJax route for WeasyPrint, a local MCP adapter, website brand candidates, static form previews and editable Word delivery.
- Add two-session agent trials for drafting, a data revision, page limits, research uncertainty and resumed review.

## 1.6.1 · 2026-12-03

- Verify body links when a document includes a table of contents. Generated entries no longer stand in for missing body headings.
- Separate identifiable footnotes from paragraphs that continue onto another page. Report inconclusive matches when the note boundary is ambiguous.
- Exercise a thesis revision that moves chapter openings, contents entries and link destinations and extends its register across more pages.
- Publish page-by-page visual reviews and delivery receipts for the six long-document PDFs introduced in 1.6.0.

## 1.6.0 · 2026-12-03

- Bind visual review notes and page previews to the exact PDF and publication report in a delivery receipt.
- Exercise revised report, preprint and thesis manuscripts with independent checks for values, references, languages and chapter openings.
- Add one-command first-report setup and review instructions for macOS, Linux and Windows.

- Check ordered Markdown occurrences, including compact lists and block quotes, without mixing body text and page furniture.
- Verify wrapped table cells and distinguish a mismatched value from an inconclusive comparison.
- Protect tagged PDF text structure and retain fill opacity on supported untagged edits.
- Preserve book and thesis chapter openings inside transparent Typst groups.
- Check dark text on dark backgrounds, apply the Python and Pandoc minima in the doctor, and add the publication quickstart to Windows CI.
- Verify the HTML PDF/A example with both current and legacy WeasyPrint output-intent flags.

## 1.5.0 · 2026-12-03

- Added publication checks to the typesetting command, with a JSON verdict and page proofs. The first-report example demonstrates the complete workflow.
- Added rewrite eligibility checks for signed and incrementally edited PDFs. The text editor rejects invisible OCR spans and preserves supported URI links.
- Guarded raw Markdown content during renderer selection and restored nested headings in both Markdown contents routes.
- Added diagnostics for overlapping prose, invisible light text and misplaced content in running heads. Visual comparisons now list added or removed pages with or without PNG export.
- Added regression cases for the new checks, the isolated runtime archive and unresolved LaTeX references.

## 1.4.0 · 2026-12-03

- Added an anonymous single-column LaTeX scientific preprint template, a Tectonic authoring route and preflight checks for the rendered PDF.
- Added exact page-count checks, editable layout groups for slide and poster evidence, and a 6 × 9 in book trim.
- Added explicit page groups for report evidence, contract execution, publications and large-print reading sheets.
- Improved scientific table legibility and added tags and bookmarks to browser-generated PDFs.

## 1.3.2 · 2026-12-03

- The thesis preflight accepts the title page without a running head. Subsequent pages and explicit page-specific heading assertions are still checked.
- Letter profiles distinguish sender and recipient addresses in both engines. The WeasyPrint thesis contents page uses the same heading scale, neutral link color and entry hierarchy as Typst.
- Published the fixed 30-trial benchmark for multilingual OCR and redaction, including all trial results and separate diagnostics for redaction mark geometry.

## 1.3.1 · 2026-12-03

- Restored row padding and column alignment in landscape Typst tables. Added a 13-column report regression and a layout finding for overlapping rows.
- Improved paragraph and heading spacing in theses and scientific articles. Thesis title pages omit running heads and folios. Italian abstracts use “Riassunto”.
- Added a paper-size option for Markdown print layouts and layout checks for all twelve profiles. Poster headings now exceed body size and short numbered lists stay together.
- Restored Italian discovery terms and added Italian page labels. Published Linux regression evidence for 1.3.0 and enabled Linux evidence downloads in CI.

## 1.3.0 · 2026-12-03

- Improved book paragraph and heading spacing, long-table column allocation, running heads and the return to portrait after a wide table. The layout checker now flags unbundled fonts by default.
- Added named authoring profiles and support for an image signature with alternative text on an eligible tagged PDF.
- Added actionable diagnostics for redaction and tool discovery, expanded Windows tests and added layout and permanent redaction to the comparative benchmark.
- Repackaged the two earlier releases with the maintainer’s public handle and generalized attribution for private source workflows. Their downloadable archives have new checksums.

## 1.2.1 · 2026-12-03

- Standardized product copy, examples, the field manual and default page numbering in English. Custom page labels support other document languages.

## 1.2.0 · 2026-12-03

- Added authored genre examples, bundled fonts, tagged composition and checks for visible page-layout defects.
- Extended page editing, redaction, image signatures, numbering, photographic compression and comparison.
- Added dependency diagnostics, public provenance, release packaging and broader portability and activation tests. The native Windows test covers qpdf page operations and incremental revisions, plus scientific typesetting with Typst.

## 1.1.0 · 2026-12-03

- Added a standalone setup guide, per-operation environment checks, a portable end-to-end smoke test and a CI matrix for macOS, Linux and Windows.

## 1.0.0 · 2026-12-03

First versioned release of the previously unversioned skill. The regression corpus has its own version.

- Added local workflows for photographic compression, archival export, Markdown footnotes at the foot of the page, and stamps on rotated or cropped pages.
- Added user-facing checks for visual differences, compression fidelity, redacted regions and accessible table-header relationships.
- Added password protection with protected secret input and editable form workflows with appearance checks. Expanded PDF inspection and diagnostics.
- Added a unified maintenance runner, live conversion checks, an independent publication brief and skill-selection probes.
- Split runtime and maintenance distribution options. The full package includes both.
