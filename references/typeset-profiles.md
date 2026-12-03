# Typeset Markdown with genre profiles

Run from the skill directory. Give `typeset.py` your manuscript and a fresh output path.

```sh
python3 scripts/typeset.py letter.md letter.pdf --profile letter
python3 scripts/typeset.py dissertation.md dissertation.pdf --profile thesis --paper a4 --toc
python3 scripts/typeset.py manuscript.md manuscript.pdf --profile scientific-article
```

The manuscript supplies the content. Use Markdown headings, links, lists, tables, figure descriptions and footnotes as you would for the [report route](layout.md#markdown-to-print). Use YAML front matter for the fields below. The CLI uses the chosen profile's styles and page geometry, including for files that have no YAML. Set `title` or pass `--title` when the manuscript opens with a chapter heading. Keep salutation paragraphs, procedures, results, figures, clauses and payment details in the manuscript.

| Profile | Engine | What the profile applies |
| --- | --- | --- |
| `letter` | Typst or WeasyPrint | Single-column A4 letter. When supplied, the sender and recipient appear in separate blocks, with an inset and a vertical rule marking the recipient. The date precedes the subject from `title`. Supply `closing` and `signature` after the body through front matter or write the sign-off directly in the manuscript. The first sheet has no folio. |
| `thesis` | Typst or WeasyPrint | US Letter by default with 1 in margins, visibly separated paragraphs and chapter openings on new pages. The title page has no running head or folio. Optional `degree`, `department`, `institution`, `author` and `date` appear on the title page. An optional `abstract` precedes the linked contents from `--toc`. |
| `scientific-article` | Typst | A4 with a full-width title block and optional `affiliation`, `abstract` and `keywords`. Body columns flow in reading order. Use `--one-column` for a larger measure. A table with at least eight columns also triggers single-column flow so the table can occupy its own landscape page. Numbered display equations use the bundled math font. |
| `report` | Typst or WeasyPrint | A4 report with regular hierarchy and folios. This is the default profile. |
| `book` | Typst or WeasyPrint | A5 pages with facing margins, outer folios and later chapters on recto. |
| `manual` | WeasyPrint | A4 task document. Use ordered lists for procedures and a fenced Div with class `callout` for a supplied note. |
| `contract` | WeasyPrint | A4 document with compact clause headings. Number clauses in the source and put related signatures in a fenced Div with class `signature-block`. |
| `cv` | WeasyPrint | A compact single-column A4 profile. Use headings for sections and a fenced Div with class `role` to group a role, dates and achievements. |
| `invoice` | WeasyPrint | A4 with a prominent identifier from `title`, tabular numerals and optional `seller` and `bill-to` address lines. Supply a right-aligned amount column in your table and place your stated total inside a fenced Div with class `invoice-total`. |
| `slides` | WeasyPrint | 12 × 6.75 in widescreen pages. `title` and optional `subtitle` form the opening. Use top-level section headings for slide breaks and proof every oversized section for continuation pages. |
| `poster` | WeasyPrint | A2 with large type. Use a fenced Div with class `poster-columns` to set a short group of sections in two columns. Check the final page count against the display requirements. |
| `large-print` | WeasyPrint | A4 with 18 pt body text, underlined links and a shorter measure. Confirm the reader's preferred text size and proof tables and figures at that size. |

`--engine auto` selects a supported renderer. For letter, thesis, report and book it uses Typst 0.15 or newer when available and WeasyPrint otherwise. Use `--engine weasyprint` to use an additional CSS stylesheet with these profiles. The scientific-article profile requires Typst. For a native HTML or Typst source, define the layout and metadata in that source and call the corresponding engine. The [example gallery](genre-presets.md) has editable native sources for each genre.

Use `--paper a4`, `--paper a5`, `--paper letter` or `--paper legal` to change the paper size for a Markdown print profile. Landscape table pages use the same paper size. The widescreen slide and A2 poster profiles have fixed dimensions.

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
