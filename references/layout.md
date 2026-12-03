# Authoring and typography

Choose the reader, medium and controlling specification before choosing a font. Read the actual call for papers, degree regulations, court instructions, brand template or printer job ticket when one applies. Match the edition, submission stage, page size and binding. A review manuscript and a typeset article can have different rules. Record the source of mandatory settings. The ranges below are starting points for an unconstrained design.

| Document | Starting layout | What to check in print or at viewing size |
|---|---|---|
| Scientific paper, engineering preprint | Use the destination's specified class and bibliography style when applicable. For a free-form preprint try 10–11 pt Latin Modern or STIX Two Text with matching math. Prefer one column for wide derivations. | Numbered equations, aligned relations, minus signs, Greek glyphs, figure units, references, float order and column width. |
| Thesis, dissertation, course manuscript | Start with university template, binding margin and required line spacing. For an APA assignment, check the instructor's requirements and APA's permitted font choices. Use heading styles and generate contents and lists automatically. | Title-page details, front matter labels, first Arabic folio, footnotes, cross-references and bibliography hanging indents. [APA font guidance](https://apastyle.apa.org/style-grammar-guidelines/paper-format/font) |
| Novel, essay, literary nonfiction | Select trim and gutter for binding. Try 10.5–12 pt book serif such as Baskerville or Garamond, 1.25–1.45 leading. Mirror inside/outside margins. Set chapter openings and section breaks explicitly. | Facing spread, gutter, running heads, folio sides, consecutive hyphens and rivers. Use paragraph indents or paragraph spacing consistently. Preserve deliberate lineation in poetry. |
| Reports, briefs, proposals | Start with 10.5–12 pt body, 1.3–1.5 leading. Use a short title, descriptive subheads and tabular figures for comparable amounts. Choose landscape or a foldout for genuinely wide tables. | Read a finding, locate its evidence and trace the unit/source without turning back a page. |
| Study notes, manuals, procedures | Use a readable 11–12 pt face and one main column. Use bullets for classifications, numbered lists for sequential steps and hanging indents on wrapped lines. | Nested levels, continued lists, labels beside examples, code wrap and warning visibility in grayscale. |
| Contracts, filings, forms | Use the jurisdiction's prescribed template where applicable. Otherwise use restrained typography, stable clause numbering, printable field labels and adequate writing space. | Clause references after edits, signature blocks, field boundaries, tab order and space for long names. |
| Slides, posters, exhibition sheets | Design to the actual display or trim. Set text size by viewing distance. Use a real slide or poster canvas with directly labelled charts. | Check at projected size or a scale proof; slide labels must survive export and cropping. |
| Accessible or large-print edition | Choose clear letterforms, generous leading, strong contrast and a size suited to the reader. Prefer a simple reading order and ragged right. | Enlargement, reading order, selectable text and table navigation. Test with assistive technology for the intended use. |

For publisher, literary submission, marketing, strategy, legal and other genre-specific sources, consult the [editorial guide](editorial-guides.md).

Use the [LaTeX preprint template and checks](scientific-preprints.md) for a single-column scientific paper.

## Equations in any document genre

1. **Choose editable mathematics.** Use LaTeX for stacked fractions, extensible radicals, matrices, cases and aligned derivations. Short inline expressions can stay in a native source. For editable Office deliverables use native equation objects or convert LaTeX to OMML and reopen the result in Office. For the web use MathML or pre-rendered TeX and retain its source.
2. **Build against the destination.** Use the specified publisher class, engine and bibliography backend. For a free-form scientific handout, adapt the [LaTeX starter](../assets/math-handout.tex) and compile with `tectonic handout.tex` or the supported engine. Preserve equation identifiers through edits. Resolve undefined references, missing glyphs, overfull lines and bibliography warnings.
3. **Proof at final size.** Inspect the longest radical, script attachment, fraction layout and aligned relations. Compare against the editable expression. Check accessible math semantics and reading order separately when required.

## Type and page composition

- **Typeface.** The default families are Source Serif 4 for body text, Source Sans 3 for report headings and folios, Source Code Pro for code, and STIX Two Math for Typst equations. The bundled Arabic and CJK fonts cover the mixed-script proof. The Markdown Typst route ignores installed system fonts and keeps Typst’s embedded fallback available for coverage outside the bundle. WeasyPrint uses the bundled [font declarations](../assets/fonts.css) and can use local fallbacks. Inspect the actual resources with `pdffonts` and check shaping and copy order in the intended reader. [Font files and licenses](../assets/fonts/README.md)
- **Measure and hierarchy.** Proof a typical page and a worst-case page. Try 50–75 characters per line. Start an A4 report with 20–25 mm margins and 22/15/12 pt headings over 11 pt body type. Adjust for locale, binding, x-height and scale. Give headings more space above than below and keep them with the opening lines. Generate bookmarks and contents from meaningful levels.
- **Spacing and lists.** Set the language for hyphenation. Check stretched justified spaces, rivers, widows and orphans. Start with two lines for widow/orphan control. Use nonbreaking spaces selectively for values and units. Align wrapped list items to their text. Preserve numbering across interrupted lists.
- **Tables and figures.** Size columns by content. Align numeric data by decimal or right edge, use tabular figures and place units in headers. Repeat headers. Keep totals with data, table captions with headers and figure captions with figures. Split tall rows with labelled continuations. Split wide tables into related column groups or rotate a spread before shrinking text.
- **Footnotes and furniture.** Reserve a foot area and use stable call numbers. For 11–12 pt body text, try 9–10 pt notes. Check every note against its caller’s page, especially after long tables. Use an intentional continuation or endnotes when the genre permits. Shorten running heads, suppress them on opening pages where appropriate, and verify visible folios, PDF page labels, contents and internal destinations separately.

## Choose and run an authoring route

### Markdown to print

Run from the skill directory. The authoring command creates a new file and writes PDF tags by default. It uses Pandoc 3.14 and prefers Typst 0.15 or later for Markdown. Use WeasyPrint for static HTML or a custom CSS stylesheet. When Typst is unavailable, Markdown without equations can use WeasyPrint. See the [measured comparison](engine-comparison.md).

Select `--profile` to apply an executable genre layout to your manuscript. See [Markdown profiles and front matter](typeset-profiles.md).

```sh
python3 scripts/typeset.py notes.md report.pdf --lang en --toc --running-head
python3 scripts/typeset.py manuscript.md book.pdf --profile book --lang en --running-head
python3 scripts/typeset.py report.html report.pdf --engine weasyprint --css overrides.css
python3 scripts/typeset.py paper.md paper.pdf --bibliography sources.bib --csl journal.csl
```

- **Title, hierarchy and page furniture.** Set the metadata title and language in front matter or pass `--title` and `--lang`. A matching initial H1 is printed once. In a manuscript without a front-matter title, a sole initial H1 serves as the title. Use heading levels in sequence. `--toc` adds a linked outline with destination folios and `--toc-depth 1…6` controls its depth. `--running-head` puts a document or chapter label on content pages, including chapter openings. The thesis frontispiece has neither a running head nor a folio. The A5 book profile uses the document title on even pages, mirrors the inside and outside margins, indents consecutive paragraphs and opens later chapters on recto. Inserted blank versos stay free of page furniture. For deliberate verse, use Markdown line blocks. Check chapter starts, headings, link destinations and the distinction between printed folios and viewer page labels.
- **Lists, notes and tables.** Keep lists as native Markdown lists and indent continuation paragraphs under their item. WeasyPrint’s Markdown stylesheet keeps nested lists and continuation paragraphs in the containing list item’s PDF body. Ordinary Markdown notes remain in the page’s foot area. WeasyPrint’s Markdown note filter accepts ordinary paragraphs and inline formatting. The Markdown profiles repeat table heads and right-align columns declared as numeric. Print profiles place top-level tables with eight or more columns on landscape pages before returning to the normal page size. Slides and posters retain their dimensions. Typst can insert invisible line-break opportunities in long words or codes in landscape cells. Check copying and searching exact identifiers when those values must be reused. Confirm long labels, complex spans and narrow trims at reading size. Split any over-height row into clearly labelled continuations and split extremely wide tables into related column groups.
- **Typography and references.** Set the manuscript language for hyphenation and punctuation. For a multilingual passage, mark its language in a fenced Div or a bracketed Span and proof it. Use Pandoc citation keys and specify a bibliography in front matter or with `--bibliography`. Add the destination’s CSL style with `--csl`. Use `--citeproc` for references supplied inline in the Markdown metadata. Review the rendered citations and references against the required style.
- **Mathematics.** Markdown TeX expressions become native Typst equations. For CSS-based HTML, supply pre-rendered math, such as SVG with alternative text. For a PDF/UA-1 export, supply a localized spoken description of each equation and real descriptions of figures.

```markdown
[$E=mc^2$]{alt="Energy equals mass times the speed of light squared."}

[$$\frac{a}{b}$$]{alt="a divided by b"}
```

```sh
python3 scripts/typeset.py accessible.md accessible.pdf --lang en --toc --pdf-ua
python3 scripts/check_tag_roles.py accessible.pdf --document --require H1
python3 scripts/check_structure_ids.py accessible.pdf
```

`--pdf-ua` requires veraPDF on PATH, via `OMNIPDF_VERAPDF`, or through `--validator`. OmniPDF publishes the new file only after the compiler and validator succeed. Confirm semantics, reading order, descriptions, final keyboard navigation and human checkpoints separately. [PDF/UA-1 release checks](assurance.md#pdfua-1-release-checks)

If WeasyPrint cannot load Pango on macOS, the CLI tries the installed Homebrew library directory. For a Python installation on Windows set `WEASYPRINT_DLL_DIRECTORIES` to the actual DLL directory and confirm `weasyprint --info`. Inspect the PDF at final reading size when you change an engine, font, stylesheet or trim. [WeasyPrint installation](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html)

### Other sources

| Source | Author and verify |
|---|---|
| Literary manuscript | For HTML, layer [book.css](../assets/book.css) over [print.css](../assets/print.css) for an A5 starting trim, facing margins, recto openings and outside folios. Use adjacent `section.chapter` elements and `.verse` for deliberate line breaks. Set the manuscript language and confirm binding thickness and printer imposition. |
| Scientific manuscript | Build the recipient’s LaTeX class or a standard article for a free preprint. Use Typst when the brief permits it. Check rendered equations, copied symbols, citations and cross-references. |
| Office | Edit the original DOCX/PPTX/XLSX. Export with the required tagging options or use `soffice --headless --convert-to pdf --outdir fresh-output source.docx`. Compare pagination, fonts, slide crop and spreadsheet print areas and repeated titles. |
| Live web page | In Playwright, enable print media, await `document.fonts.ready` and the chart’s ready signal, then use `printBackground` and `preferCSSPageSize`. Inspect overflow, hidden tabs, repeating navigation, chart appearance and links. Static HTML can go directly to WeasyPrint. |
| Cards, invoices and labels | Use ReportLab canvas for fixed dimensions or a flow layout for paragraphs and long tables. Export approved Canva or other designed artwork through its native application. For an existing PDF use the [stamp and Bates helper](stamps.md). |

### Capture a web page using Chromium print

```sh
node scripts/web_to_pdf.cjs 'https://example.org/report' report.pdf --ready-selector '#charts-ready'
node scripts/web_to_pdf.cjs local-report.html report-local.pdf
qpdf --check report.pdf
```

The helper needs Node, Playwright and either its managed Chromium or a local Chrome installation. Use `CHROME_PATH` to select an alternate executable. It prints in a fresh browser context with print media, document fonts, backgrounds and CSS page sizes. It requests tagged PDF and an outline. Inspect the resulting structure in the final PDF when accessibility is required. Choose an application-specific ready selector when content is inserted asynchronously. Local HTML loads with HTTP(S) requests blocked. Use a permitted live HTTP(S) URL when remote assets or scripts are required. The helper uses a fresh browser session. For authenticated content, use the authorized interactive browser export route. Inspect visible text, charts, page breaks and links in the PDF.

## Mixed-script proof

1. Check glyph coverage, Arabic shaping, digit and punctuation placement and CJK breaks at the intended size.
2. Copy and search representative phrases in the target reader. Compare normalized Unicode and account for legitimate bidirectional controls.
3. If spaces or logical order are lost, compare another authoring engine or add appropriate ActualText at the content level. Verify the corrected final bytes and report any remaining reader dependence.
