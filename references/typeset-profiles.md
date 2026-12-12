# Typeset Markdown with genre profiles

Use [themes, brand profiles, CSV charts and optional briefs](branded-authoring.md) with the Markdown route.

## Choose a theme

Honor a supplied palette or brand file. Otherwise choose a theme for the genre, audience and print constraints. For example, pass `--profile report --theme grayscale` for a report printed in shades of gray.

| Theme | Palette and use | Structural style |
| --- | --- | --- |
| `bw` | Pure black (`#000000`) on white (`#ffffff`) for laser printing, fax and archival hard copies. | `monochrome` |
| `grayscale` | Charcoal and graphite tones for monochrome reports that need tonal hierarchy. | `monochrome` |
| `classic` | Neutral treatment for general-purpose and large-print documents. | `executive-band` |
| `executive` | Navy and teal for board briefs, leadership reports, slides and invoices. | `executive-band` |
| `financial` | Warm paper and claret for investor letters, earnings reports and financial reviews. | `masthead` |
| `consulting` | Deep navy and blue for management consulting decks and strategic analyses. | `executive-band` |
| `swiss` | Crisp white, vermilion and sans serif type for modern CVs, product briefs, posters and operational memos. | `swiss-grid` |
| `technical` | Cool slate, cobalt and sans serif type for engineering manuals, RFCs and API or architecture specifications. | `swiss-grid` |
| `minimal` | Soft carbon on white for understated specifications and portfolios. | `swiss-grid` |
| `nordic` | Snow white and petrol-slate for product strategy, SaaS and ESG reports. | `executive-band` |
| `monograph` | Warm ivory, forest green and serif type for books, essays, theses and long-form research. | `classical` |
| `editorial` | Warm cream and terracotta for magazines, narrative case studies and brand stories. | `masthead` |
| `academic` | White, print black and deep navy with serif type for journals, papers and university theses. | `classical` |
| `magazine` | Cream, bold plum and serif type for cultural features, essays and annual publications. | `masthead` |
| `formal` | White, charcoal and restrained burgundy with serif type for contracts, official letters and legal memos. | `classical` |
| `botanical` | Natural off-white, forest-olive and serif type for sustainability, ESG, hospitality and wellness. | `classical` |
| `architectural` | Warm stone, bronze and sans serif type for architecture, real estate and design studios. | `swiss-grid` |
| `obsidian` | Charcoal and amber for projected slides, pitch decks and portfolios. | `dark-deck` |
| `midnight` | Midnight navy and cyan for screen-first pitch decks, slides and posters. | `dark-deck` |
| `ivory` | Ivory and umber for literary essays and commemorative books. | `classical` |
| `clinical` | White and green for clinical protocols and care guides. | `swiss-grid` |
| `slate` | White and indigo for technical reports and product specifications. | `swiss-grid` |
| `terracotta` | Warm paper and burnt orange for studio portfolios and cultural features. | `masthead` |
| `newspaper` | Newsprint tones and deep red for bulletins and editorial digests. | `masthead` |
| `bordeaux` | Crisp white, warm stone surfaces and deep burgundy with Inter headings and Source Serif 4 body for marketing strategies and editorial business briefs. | `executive-band` |
| `study-guide` | White paper, dark teal headings (`#092630`), Barlow body and pale blue-gray panels for study and review notes. | `study-guide` |
| `evergreen` | Crisp white, deep pine ink and forest emerald accent for ESG reports, clean-tech strategy and private wealth briefs. | `executive-band` |
| `cobalt` | Crisp white, charcoal ink and electric cobalt blue with Space Grotesk and Inter for design systems, product launches and startup memos. | `swiss-grid` |
| `blueprint` | Cool drafting blue-white, Prussian ink and technical blue with Barlow Condensed headings for engineering specs and systems architecture. | `swiss-grid` |
| `sage` | Misty sage paper, deep moss ink and eucalyptus accent with Fraunces headings for wellness, hospitality and culinary guides. | `classical` |
| `parchment` | Warm antique cream, sepia-black ink and Venetian slate-blue with EB Garamond for historical monographs and archival editions. | `classical` |
| `ochre` | Warm sand paper, espresso ink and burnished ochre with Fraunces and EB Garamond for museum catalogues and cultural journals. | `masthead` |
| `vermilion` | Warm rice-paper off-white, sumi ink and deep cinnabar red with Playfair Display for literary magazines and architecture features. | `masthead` |
| `crimson` | Crisp white, zinc ink and authoritative crimson with Barlow Condensed headings for policy briefs, think-tank and risk reports. | `executive-band` |
| `copper` | Warm alabaster, deep charcoal and burnished copper with Space Grotesk and Source Serif 4 for industrial strategy and real estate briefs. | `executive-band` |
| `graphite` | Neutral dark slate charcoal, off-white ink and luminous coral accent for product keynotes, creative dark decks and design critiques. | `dark-deck` |
| `forest-dark` | Deep pine-night canvas, warm off-white ink and luminous mint-emerald accent for climate-tech, biotech and energy pitch decks. | `dark-deck` |
| `plum` | Deep aubergine canvas, pearl ink and soft lavender accent with Playfair Display for luxury lookbooks, agency decks and media keynotes. | `dark-deck` |
| `ocean` | Crisp white, abyssal navy ink and Pacific teal-blue with Barlow and Source Serif 4 for maritime, logistics, travel and climate strategy. | `executive-band` |
| `amber` | Warm cream-white, espresso ink and harvest amber-bronze with IBM Plex Sans and Source Serif 4 for energy, commodities and culinary business plans. | `executive-band` |
| `indigo` | Pure white, midnight ink and royal indigo with Inter and JetBrains Mono for AI, deep-tech, venture capital and fintech memos. | `executive-band` |
| `carbon` | Studio white, jet carbon ink and industrial graphite-blue with Space Grotesk and IBM Plex Sans for hardware, automotive and industrial design specs. | `swiss-grid` |
| `mint` | Crisp white, deep spruce ink and emerald-teal with Inter and IBM Plex Sans for healthtech specs, fintech dashboards and environmental manuals. | `swiss-grid` |
| `signal` | Crisp white, stark black ink and Swiss safety-orange with Barlow Condensed and Inter for safety manuals, wayfinding briefs, changelogs and posters. | `swiss-grid` |
| `vellum` | Fine linen-cream paper, dark walnut ink and Oxford burgundy with Playfair Display and EB Garamond for literary editions and university press books. | `classical` |
| `cypress` | Warm ivory paper, Tuscan charcoal ink and Mediterranean cypress green with Fraunces and EB Garamond for architecture and landscape monographs. | `classical` |
| `gazette` | Warm off-white broadsheet, black ink and press navy-slate with Playfair Display and Source Serif 4 for policy gazettes and regulatory digests. | `masthead` |
| `saffron` | Sunlit cream paper, dark espresso ink and spiced terracotta-gold with Fraunces and Source Serif 4 for travel magazines, culinary and arts annuals. | `masthead` |
| `nocturne` | Deep cosmic indigo-black canvas, starlight ink and electric blue with IBM Plex Sans and Inter for developer keynotes and cloud/AI dark decks. | `dark-deck` |
| `espresso` | Dark roast espresso canvas, warm cream ink and champagne-gold with Fraunces and Source Serif 4 for luxury hospitality and interior design portfolios. | `dark-deck` |
| `inkwash` | Soft pearl-gray paper and strictly achromatic charcoal ink with EB Garamond for refined monochrome books and fine-art catalogues. | `monochrome` |
| `study-warm` | Warm cream paper, deep burgundy condensed headings and soft parchment panels for humanities study guides and exam notes. | `study-guide` |
| `study-slate` | Crisp white paper, deep indigo condensed headings and cool slate panels for STEM study guides and technical review sheets. | `study-guide` |
| `royal` | Pure white, midnight ink and royal violet with Playfair Display and Inter for institutional annual reports and prestige briefs. | `executive-band` |
| `cerulean` | Crisp white, deep slate ink and vivid cerulean-teal with Space Grotesk and Inter for modern SaaS and product strategy briefs. | `executive-band` |
| `glacier` | Ice-white paper, arctic charcoal ink and glacier cyan-blue with Inter and JetBrains Mono for biotech and Nordic technical specs. | `swiss-grid` |
| `terrazzo` | Warm ivory paper, charcoal ink and Mediterranean olive-ochre with Fraunces and Source Serif 4 for interior design and hospitality magazines. | `masthead` |
| `sepia` | Antique cream paper, deep sepia ink and burnt umber with EB Garamond for archival reprints, historical essays and fine editions. | `classical` |
| `burgundy-dark` | Deep oxblood-charcoal canvas, warm ivory ink and rose-gold accent with Playfair Display for luxury brand decks and culinary keynotes. | `dark-deck` |
| `terminal` | Deep carbon-black canvas, crisp off-white ink and phosphor-green accent with JetBrains Mono headings for developer and security dark decks. | `dark-deck` |

Masthead themes use a double editorial rule. Swiss grids pair a short accent bar with ruled sections. Executive bands highlight the summary. Classical titles use serif type and a fine rule. Dark decks carry light type across a dark sheet, while monochrome themes use weight and rules for print.

Use `--profile report --theme study-guide` in Typst or WeasyPrint for a centered title (30 pt by default, down to 26 pt on narrow WeasyPrint layouts), 10.8 pt body text, 9 pt tables and a ruled footer with the document title and page number. The footer abbreviates long titles. Check the opening page for unusually long titles, especially on A5. Use `::: {.callout}` for a shaded calculation or aside and `--toc --toc-depth 1` for a linked chapter index. The print and font options below override the theme defaults.

Pass `--theme auto` to select the treatment by profile. Specify a theme by name when the brief calls for a different treatment.

| Profile | Theme selected by `--theme auto` |
| --- | --- |
| `report`, `slides`, `invoice` | `executive` |
| `cv`, `poster` | `swiss` |
| `book`, `thesis`, `scientific-article` | `monograph` |
| `manual` | `technical` |
| `letter`, `contract` | `formal` |
| `large-print` | `classic` |

Optional YAML fields `kicker` and `deck` frame the title. Group results in `.executive-summary`, `.metrics` with nested `.kpi` cards, or `.key-finding`. Use `.callout`, `.note`, `.warning` or `.tip` for asides and admonitions, `.pullquote` and `.source` for quotations and credits, and `.two-column` or `.comparison` for paired panels. For longer manuscripts, use `.cover` for an opening page, `.steps` or `.timeline` for a sequence, `.checklist` for verification items, `.cards` for grouped panels and `.tags` for short labels. Chart specifications accept `headline`, `subtitle` and `source` for text printed within the figure. [Component structures and chart fields](branded-authoring.md#themes-and-brands)

## Generate with publication checks

```sh
"$OMNIPDF_PYTHON" scripts/typeset.py manuscript.md report.pdf --profile report --theme executive --quality publication
```

The command stages the render and checks PDF structure, embedded fonts, stock layout and observable source anchors before it publishes the PDF at a fresh path. Supply `--expect-pages` or `--pdf-ua` when the brief requires those checks. After visual confirmation, use `--allow-blank PAGE` or `--allow-missing-head PAGE` for intentional exceptions. Use `--expect-head PAGE=TEXT` for exact furniture. These options can be repeated. Set `--report` or `--preview-dir` to choose fresh paths for the JSON report and thumbnails. They default to `report.qa.json` and `report.qa-pages/`. Use `--keep-work` with a fresh path to retain diagnostic intermediates, including rejected candidates, for local review.

The JSON records the source and candidate hashes, renderer versions, page count, font inventory, individual check results and the status of visual review. A usable executable with unavailable version information has a `null` version. The Markdown comparison matches each occurrence of a heading, plain paragraph, list item or block quote in body order. It excludes text in the stock running margins so body numbers stay part of the comparison. Short anchors must match a whole line. A supported external link needs a distinct annotation at each occurrence of its label.

`checks.source_anchors.tables` records expected, observed, verified and partially verified logical row counts, including the header, plus column counts and the extractor used. Each column summary compares counts of nonempty body cells and normalized value hashes. It includes a sum when the numeric values are unambiguous. Use `last_column` to inspect the final column, or pass `--key-column N` to report another one-based column as `key_column`.

Pass `--table-csv PATH` once per logical table in document order to compare PDF tables against RFC 4180 UTF-8 CSV files, with an optional BOM and the first row as the header. Alongside a Markdown or native HTML source, each supplied CSV takes precedence for its corresponding table. Without a Markdown or HTML source, only the CSV-backed tables are checked automatically, and other native content remains for manual review. Table captions, notes, surrounding prose and visual legibility still require manual review.

Table checks require tagged structure or geometric table evidence. They diagnose missing, extra, repeated and reordered rows, missing or extra columns and changed cells. A detected difference or an inconclusive association blocks publication. The report identifies simple cells it verified and defers unsupported content in complex cells to manual review. A split within a word can produce a `table-cell-wrapped-midword` advisory. The layout check also screens text visibility, contrast and table legibility in the rendered pages. [Layout checks](layout-checks.md)

When automated matches pass and other content still needs manual review, the source check reports `partial`. Compare deferred cells, captions, notes, images, equations and citations, as applicable. Inspect the reading order and affected pages at final size before delivering the PDF.

Raw Markdown blocks and inline content are checked before routing. With `--engine auto`, compatible profiles can use WeasyPrint for raw HTML when there is no native math. An explicit incompatible route stops and names the raw format. For profiles that require WeasyPrint, supply equations as rendered SVGs with alternative text.

Native static HTML shares these checks for supported headings, paragraphs, lists, quotations, table cells and external HTTP(S) or `mailto` links. Review unsupported elements, including figures, inline images, SVG, forms and preformatted blocks, and check author stylesheets, generated content and internal or relative links. Supported text in the DOM remains an expected match when CSS hides it.

Publication checks require `qpdf`, Poppler's `pdffonts`, `pdftotext` and `pdfinfo`, and PyMuPDF in the selected Python. Use the stock layout profile for native sources or check the geometry specified by the publisher. Review native Typst and LaTeX content against the source. The bundled LaTeX preprint route also rejects unresolved references or citations reported by Tectonic.

After inspecting the final pages, tie the review to the PDF and previews with the [delivery check](delivery.md). The QA report supplies the page hashes for that review record.

## Choose a profile

Run from the skill directory. Give `typeset.py` your manuscript and a fresh output path.

```sh
"$OMNIPDF_PYTHON" scripts/typeset.py letter.md letter.pdf --profile letter
"$OMNIPDF_PYTHON" scripts/typeset.py dissertation.md dissertation.pdf --profile thesis --paper a4 --toc
"$OMNIPDF_PYTHON" scripts/typeset.py manuscript.md manuscript.pdf --profile scientific-article
```

The manuscript supplies the content. Use Markdown headings, links, lists, tables, figure descriptions and footnotes as you would for the [report route](layout.md#markdown-to-print). Use YAML front matter for the fields below. The CLI uses the chosen profile's styles and page geometry, including for files that have no YAML. Set `title` or pass `--title` when the manuscript opens with a chapter heading. Keep salutation paragraphs, procedures, results, figures, clauses and payment details in the manuscript.

| Profile | Engine | What the profile applies |
| --- | --- | --- |
| `letter` | Typst or WeasyPrint | Single-column A4 letter. When supplied, the sender and recipient appear in separate blocks, with an inset and a vertical rule marking the recipient. The date precedes the subject from `title`. Supply `closing` and `signature` after the body through front matter or write the sign-off directly in the manuscript. The first sheet has no folio. |
| `thesis` | Typst or WeasyPrint | US Letter by default with 1 in margins, visibly separated paragraphs and chapter openings on new pages. The title page has no running head or folio. Optional `degree`, `department`, `institution`, `author` and `date` appear on the title page. An optional `abstract` precedes the linked contents from `--toc`. |
| `scientific-article` | Typst | A4 with a full-width title block and optional `affiliation`, `abstract` and `keywords`. Body columns flow in reading order. Use `--one-column` for a larger measure. A table with six or more columns triggers single-column flow. At eight or more columns, a top-level table gets a landscape page. Tables retain semantic headers and use alternating shading. Numbered display equations use the bundled math font. |
| `report` | Typst or WeasyPrint | A4 report with regular hierarchy and folios. This is the default profile. |
| `book` | Typst or WeasyPrint | A5 pages with facing margins, outer folios and later chapters on recto. |
| `manual` | WeasyPrint | A4 task document. Use ordered lists for procedures and a fenced Div with class `callout` for a supplied note. |
| `contract` | WeasyPrint | A4 document with compact clause headings. Number clauses in the source and put related signatures in a fenced Div with class `signature-block`. |
| `cv` | WeasyPrint | A compact single-column A4 profile. Use headings for sections and a fenced Div with class `role` to group a role, dates and achievements. |
| `invoice` | WeasyPrint | A4 with a prominent identifier from `title`, tabular numerals and optional `seller` and `bill-to` address lines. Supply a right-aligned amount column in your table and place your stated total inside a fenced Div with class `invoice-total`. |
| `slides` | WeasyPrint | 12 × 6.75 in widescreen pages. `title` and optional `subtitle` form the opening. Use top-level section headings for slide breaks. Use `--inline-slide-title` when the title belongs on the first content slide. Bound the evidence figures and check the requested count. |
| `poster` | WeasyPrint | A2 with large type. Use a fenced Div with class `poster-columns` to set a short group of sections in two columns. Check the final page count against the display requirements. |
| `large-print` | WeasyPrint | A4 with 18 pt body text, underlined links and a shorter measure. Confirm the reader's preferred text size and proof tables and figures at that size. |

`--engine auto` selects a supported renderer. For letter, thesis, report and book it uses Typst 0.15 or newer when available and WeasyPrint otherwise. Use `--engine weasyprint` to use an additional CSS stylesheet with these profiles. The scientific-article profile requires Typst. For a native HTML or Typst source, define the layout and metadata in that source and call the corresponding engine. The [example gallery](genre-presets.md) has editable native sources for each genre.

Use `--paper a4`, `--paper a5`, `--paper letter`, `--paper legal` or `--paper 6x9` to set the paper size for a Markdown print profile. Use `6x9` for six-by-nine-inch trim. For custom stock, supply width × height with one trailing unit, such as `--paper 170x240mm`, `--paper 8x10in` or `--paper 480x660pt`. Set `--orientation portrait|landscape` as needed. Landscape table pages use the same paper size. The slides profile has fixed widescreen dimensions. Use `--paper a3` or `--paper a2` and `--orientation landscape` for a poster. Its default is A2 portrait.

Select any of the 16 bundled SIL OFL families directly with `--heading-font`, `--body-font` or `--mono-font`. Choose from Source Serif 4, Source Sans 3, Source Code Pro, STIX Two Math, Noto Sans CJK SC, Noto Sans Arabic, Inter, IBM Plex Sans, IBM Plex Mono, Playfair Display, EB Garamond, Space Grotesk, Fraunces, JetBrains Mono, Barlow and Barlow Condensed. Use `--font-dir` for additional local faces.

For custom print typography, `--margin 15mm --font-size 11 --line-height 1.5` sets all margins, body size in points and the line-height multiplier. Supply two comma-separated margins for vertical and horizontal insets, or four in top, right, bottom, left order. Explicit font and palette requests override theme defaults field by field. Use `--quality publication` to check layout and source anchors on the resulting pages. [Palette and font options](branded-authoring.md#custom-colors-and-fonts)

Provide letter and invoice address lines and multiple affiliation or keyword entries as YAML lists. For instance, front matter for a letter may contain the following fields. Keep each value that contains YAML punctuation quoted.

```yaml
---
title: Pickup confirmation
sender:
  - Riverside Workshop
  - 36 Harbor Approach
recipient:
  - Nicola Price
  - Larkside Field Station
date: 7 December 2026
closing: "Sincerely,"
signature:
  - Sam Fisher
  - Workshop Lead
---
```

For academic manuscripts, use native headings for chapters or sections, `bibliography` for reference files and `csl` for a required citation style. Set `lang` in YAML or pass `--lang` to set the manuscript language and localize the abstract label, for example `--lang it` for “Riassunto”. Relative bibliography and CSL paths resolve from the manuscript when the files exist there. Use Markdown math and [authored equation descriptions](layout.md#equations-in-any-document-genre). A short two-column article can finish in its left column. For a venue-specific layout or manually balanced columns, edit a native source with the venue's formatting instructions.

Match the recipient's page sizes and submission requirements before publication. Use `--pdf-ua` when delivering PDF/UA-1 and validate the final artifact with the [release checks](assurance.md#pdfua-1-release-checks).


## Proof the reader’s task

| Profile | What to set and verify on the rendered pages |
| --- | --- |
| Scientific article | Preserve supplied venue requirements. Use a short measure for text-only sections and enough width to read each table row across. Keep the table, units, caption and its interpretation together when feasible. Put a long or wide figure on a full-width page or use the single-column route. Check equations, numeric alignment, the boundary between references and appendices, and every cell in the densest table. |
| Poster | Start event posters with a single scan path for what, when and where. Use a full-width `poster-logistics` Div for a weather decision, access or similar instructions. In a research poster, place the chart and supporting values before a full-width `takeaway` containing the finding and its limits. Set it outside `poster-columns`. Place a short figure and table together inside `poster-evidence` to display the two side by side, with the figure first in the source. Proof the exported paper size, the single-page requirement and the reading order. |
| Thesis | Give chapter groups visible separation in the contents and exercise the links. Inspect the results and any field dictionary by following a single row across the page. Verify title-page metadata, actual folios and the institution's required format. |
| Book | Inspect the narrowest prose page for distracting word gaps or stacked hyphens. Try `--ragged-right` when the printer or brief permits and compare sample pages of sustained reading. Preserve the source order of author, subtitle and other title-page text. Proof contents against printed folios. |
| Report | Put the decision and its conditions first. Follow it with the relevant evidence and explanation in reading order. Keep the interpretation on the same page as the evidence it cites when feasible. Use explicit baselines and comparison labels in sensitivity tables, for example use the source's change label on each sensitivity row. |
| Contract | Use space between clauses to make cross-references findable. Keep acceptance dates and fees in the same row as the corresponding deliverable. Proof the page with both signature blocks and check adequate room for handwriting. |
| Letter | Check the complete sheet. Make the date, address blocks and subject distinct, retain enclosure details, and leave usable room to sign. |
| CV | Align dates so readers can compare chronology across entries. In WeasyPrint, group a single paragraph with two spans inside an `entry-heading` Div. Put the role in the first span and its date in an `entry-date` span. Retain the logical order of role then date in the source and verify text extraction. |
| Invoice | Right-align values, repeat item headers after page breaks, and repeat the invoice identifier and currency wherever a detached page needs them. Use `invoice-total` for the payable total and inspect it beside the remittance details. |
| Slides | Give dates and unchanged service conditions a separate `slide-context` band when they compete with roles or steps. Put a figure and a `takeaway` Div inside `slide-evidence` to set the chart and its interpretation side by side. Emphasize the entire threshold phrase, including “at least” or “at most”. Proof all slides at presentation size. |
| Large print | Set `--body-size 22` for a 22 pt minimum when requested. Keep one text column. Group supplied address, hours or callback details in a `key-details` Div or use discrete labeled paragraphs. Adjust pagination around stages and verify the actual body type and leading. |

Use fenced Divs for short, explicitly grouped content. A `takeaway` Div creates a shaded emphasis block in either renderer. A `keeping-together` Div holds a small group together in either renderer. Keep long tables and sections breakable. For decisions requiring exact pagination or a venue template, use a native source, proof the actual pages and retain the same source facts.


## Match fixed page requirements

```sh
"$OMNIPDF_PYTHON" scripts/typeset.py deck.md deck.pdf --profile slides --inline-slide-title --expect-pages 4
"$OMNIPDF_PYTHON" scripts/typeset.py poster.md poster.pdf --profile poster --paper a2 --orientation landscape --expect-pages 1
"$OMNIPDF_PYTHON" scripts/typeset.py stories.md stories.pdf --profile book --paper 6x9 --toc
```

With `--expect-pages`, qpdf counts the candidate immediately before publication. A mismatch leaves the destination empty. Without this option, continuation pages are allowed. For free-flowing profiles, use a top-level fenced Div with class `page-start` to mark a source group that must start a fresh sheet. Check the boundary with extracted text on both pages.

Typst book and thesis chapters can sit inside transparent fenced Divs. Chapter breaks apply there too. Put chapter headings outside containers with attributes or IDs, as well as callouts and groups that must stay together, so page breaks and container behavior stay explicit.

| What you see | Correction and proof |
| --- | --- |
| A blank or extra slide | Decide if the title needs its own slide. If it shares the first content frame, use `--inline-slide-title`. Reduce the figure height or split the brief into explicit frames. Check every heading is on the intended page and the evidence still reads at projection size. |
| Poster finding starts on a second sheet | Set the real orientation and use a side-by-side evidence block when width permits. Put the finding and limits directly below it. Export with `--expect-pages 1` and inspect the whole poster first, then the numbers and labels. |
| A wide scientific table is hard to follow | Check numeric alignment, row shading and associations at print size. Use a portrait single column when the table fits that width. Use the landscape insert when more width is required. |
| A prescribed final page or section starts early | Mark the boundary in the source with `page-start`. Compare the first and last relevant text anchors on the affected pages. |
| The brief needs custom composition | Keep a native Typst or HTML source and render it through OmniPDF. Use the same page-count and visual checks. Record the actual engine and command when evaluating the renderer. |

Render the exported pages for layout approval. Use Poppler or the [inspection workflow](verification.md) to compare physical size, text hierarchy, line flow and figure or table readability. Text extraction serves a separate content check. A one-page PDF can still present its content poorly.

### Section boundaries by profile

Wrap the affected source blocks in top-level fenced Divs. Use an ordinary free-flowing source where the brief lets the document paginate naturally. Apply the exact page count and verify which content is on each page when the brief specifies a handoff.

| Div class | Use |
| --- | --- |
| `decision-evidence` | Start the evidence on a new report page. Keep the table, its interpretation and the follow-up trigger in this source group. Inside it, use a short `takeaway` for the implication or the trigger. Works with both renderers. |
| `contract-execution` | Start the matrix and execution details on a new contract sheet. Use an individual `signature-block` for each party so its label and writable lines move together. |
| `cv-publications` | Start publications on a fresh CV sheet. Put the citations in a nested `references` Div for hanging indents and keep later funding and service sections in the same page group when required. |
| `reading-sheet` | Group each intended large-print sheet. Use consecutive sibling Divs for the sheets. Preserve the requested type size. If a sheet overflows, shorten a permitted line or adjust the page plan with the reader's requirements in mind. |
