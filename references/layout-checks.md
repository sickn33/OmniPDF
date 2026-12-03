# Check the typeset PDF

Run this preflight on the final export with PyMuPDF installed in the selected Python environment and Poppler's `pdffonts` on PATH. The checker reads the PDF and writes its report to standard output.

```sh
python3 scripts/check_layout.py report.pdf --profile report --strict
python3 scripts/check_layout.py book.pdf --profile book --running-head --strict --allow-blank 2 --allow-missing-head 2 --expect-head "3=Chapter One" --json
python3 regression/layout.py --json
```

The report and book profiles use the corresponding stock stylesheet's margins. The book profile assumes left-to-right binding and a recto first page. When using other page geometry, provide `--margins TOP RIGHT BOTTOM LEFT` in PDF points, with 72 points per inch. Coordinates in findings refer to the displayed CropBox, measured from its top left. The default 3 pt tolerance allows for glyph bounds and small optical protrusions. All page numbers in commands and reports are physical and one-based.

| Check | Evidence and scope |
|---|---|
| Font inventory | Poppler reports the PDF font resources, embedding, subsetting and Unicode maps. An unembedded resource or a name outside the bundled styles is an error, including an embedded fallback. For custom typography, repeat `--allow-font TEXT` for every accepted family to replace the bundled list. Repeat `--expect-font TEXT` to require particular resources. Both options match case-insensitive name substrings. For each reported fallback, inspect glyph coverage and copy order in the intended reader. |
| Content outside margins | Extracted visible text boxes crossing the CropBox by more than the tolerance are errors. Boxes crossing the body frame prompt review. Text fully in the top or bottom furniture bands can extend vertically within the band but must fit horizontally. The image check uses placed image boxes. Use `--allow-bleed` where images intentionally run into the margins. Check vector rules, clips, artwork, headings and tables visually. |
| Raw TeX | Recognizable control sequences or delimiters in the extracted text prompt review. Inspect the page and its text selection to distinguish unrendered formulas, intentional TeX examples and TeX carried in the PDF text layer alongside a rendered expression. Formula loss, math reading order, unrecognized commands and glyph substitutions require separate checks. |
| Isolated headings | The checker uses matching outline labels and visibly larger text to identify likely headings. It looks for a subsequent overlapping text or image box on the same page. Run-in headings, some multicolumn layouts, headings without typographic distinction and decorative titles require visual review. |
| Book paragraph and heading distinction | The book profile compares likely paragraph starts with the local prose line spacing. It flags a short sentence ending between near-full lines when the new line begins flush and the cadence stays the same. It also checks outline headings followed by two prose lines for a gap that is tighter than prose line spacing, or equal styling with no extra gap. Review verse, line breaks, outlines with shortened labels, custom typography and other page structures visually. |
| Running heads | Use `--running-head` to require top-margin text other than a bare folio on every page, including chapter openers. Exempt intentional omissions such as verified blank versos with repeatable `--allow-missing-head PAGE`. Supply repeatable `--expect-head PAGE=TEXT` to check the complete top-margin label after whitespace and Unicode normalization, especially at chapter boundaries. A non-folio line in the top band can satisfy the presence test, so supply explicit expected text when the distinction matters. |
| Nearly blank pages | A sparse text body is sampled at low resolution for visible material inside the body margins, independent of the head and folio. Blank versos, section dividers, short tables on dedicated landscape pages, pale artwork and decorative backgrounds need judgment. Use repeatable `--allow-blank PAGE` for confirmed exceptions. |

Exit status 0 means no errors, or no findings when `--strict` is used. Status 1 means an error or, with `--strict`, a review warning. Status 2 means invalid input, invalid options or an unavailable dependency. Use `--json` to keep findings with severity, code and optional physical page number.

Review thumbnails of the entire PDF and inspect pages with findings at reading size. Check changes of chapter, continuations of long tables, code wrapping, formulas, footnotes and figures against the source. Text metrics cannot measure perceived alignment, overlapping objects, clipping inside a narrow cell, widows and orphans in ordinary paragraphs, or whether the output preserves all source content. Follow the [PDF/UA-1 checks](assurance.md#pdfua-1-release-checks) separately for an accessibility deliverable.
