# Markdown authoring engine comparison

## Version 1.3.0

Typst and WeasyPrint each produced a report and a book that passed veraPDF PDF/UA-1. The Typst proofs included equations with authored alternatives. The WeasyPrint proofs used the text-and-tables version of the same manuscript. All four retained 69 rows, placed the 12-column table on a landscape insert, returned subsequent text to portrait, and displayed running heads and numbered folios on content pages. The Markdown route also preserved four levels of nested lists in WeasyPrint. For native HTML, use the actual document and its styles for acceptance testing.

## Version 1.2.0 and initial engine comparison

The December 2026 macOS proof used Pandoc 3.14, WeasyPrint 67.0, Typst 0.15.1 and veraPDF 1.30.4. The Italian stress manuscript included nested mixed lists, a continued ordered-list paragraph, a long source line, three footnotes, a 69-row table, a 12-column table, and inline and display math. The source had heading levels 1–5. The PDF/UA-1 proof added level 6 and authored Italian alternatives for both equations.

| Route | Measured result |
|---|---|
| Baseline Pandoc to WeasyPrint with the original print and footnote styles | 9 A4 pages. The wide table overflowed and the PDF exposed raw TeX alongside incomplete formula text. veraPDF rejected the claimed UA-1 file under ISO 14289-1 §7.2 test 20 because three loose ordered items had direct `P` children of `LI`. |
| Baseline Pandoc to Typst | 5 letter pages with native visual math and tags. The portrait wide table broke long words over several lines, and the long table could leave a row fragment without its first line. Strict output rejected the undescribed equations. |
| OmniPDF Markdown to Typst, report | 6 A4 pages, including the deliberate landscape insert on page 5. All 69 rows appeared, with repeated heads on pages 2–4. All 12 columns appeared on page 5. Page-local notes appeared on pages 1, 1 and 6. The displayed fraction, integral, subscripts and exponents rendered as math. Poppler reported six font resources, all embedded and Unicode-mapped, from Source Serif 4, Source Sans 3, Source Code Pro and STIX Two Math. |
| OmniPDF Markdown to Typst, book | 11 A5 pages including the deliberate landscape insert on page 9 and blank versos on pages 4 and 10. The running heads and outside folios respect the facing pages and the blank versos have no furniture. The long table repeats its head on pages 5–8. |
| OmniPDF Markdown to Typst, PDF/UA-1 | 6 pages. veraPDF passed after authoring both formula alternatives. The independent structure inspection confirmed headings through H6, two Formula elements, nested lists with LI/Lbl and LI/LBody, two tables with repeated heads, 19 indexed IDs and 288 data-cell header associations. The original source without the added alternatives failed before publication. |
| OmniPDF Markdown to WeasyPrint, text and tables | 7 A4 pages on a derivative with the math section removed. All 69 rows survived, with repeated table heads on pages 2–6. Page 7 fit the 12-column landscape table. The tagged fallback can encounter WeasyPrint’s loose-list UA issue. Strict mode blocks publication when the output fails veraPDF. |

Choose Typst for Markdown with equations, long tables or a strict accessibility target. Choose WeasyPrint for existing static HTML and custom CSS. Inspect the wide insert before accepting its pagination. Group very wide columns or use larger trim to give long labels more room, especially in the A5 edition. The mixed-script proof preserved Arabic shaping and CJK glyphs with the bundled faces. Poppler’s plain-text RTL extraction reordered some punctuation, so check copy and search in the recipient’s reader. Machine validation covers the automated profile rules. Assistive-technology and reader-specific acceptance remain separate checks.

## Replay the Italian stress manuscript

The full package and regression kit include the recovered original at `regression/inputs/stress-it.md`, the edition with authored equation alternatives at `regression/inputs/stress-it-ua.md`, and the historical text-and-tables edition at `regression/inputs/stress-it-weasy.md`. The archived Markdown trims trailing spaces on three lines of each file. Pandoc produces the same syntax tree from each archived file and its original counterpart.

From the full distribution, [select the Python interpreter](dependencies.md#select-the-python-interpreter) with pikepdf and use a fresh output directory. Set `OMNIPDF_VERAPDF` if the validator is outside PATH. These commands exercise the production routes with the installed version:

```sh
mkdir stress-proof
"$OMNIPDF_PYTHON" scripts/typeset.py regression/inputs/stress-it.md stress-proof/report.pdf \
  --profile report --engine typst --lang it --paper a4 --toc --running-head
"$OMNIPDF_PYTHON" scripts/typeset.py regression/inputs/stress-it.md stress-proof/book.pdf \
  --profile book --engine typst --lang it --paper a5 --toc --running-head
"$OMNIPDF_PYTHON" scripts/typeset.py regression/inputs/stress-it-ua.md stress-proof/accessible.pdf \
  --profile report --engine typst --lang it --paper a4 --toc --running-head --pdf-ua
"$OMNIPDF_PYTHON" scripts/typeset.py regression/inputs/stress-it-weasy.md stress-proof/weasyprint.pdf \
  --profile report --engine weasyprint --lang it --paper a4 --toc --running-head
"$OMNIPDF_PYTHON" scripts/check_structure_ids.py stress-proof/accessible.pdf
"$OMNIPDF_PYTHON" scripts/check_tag_roles.py stress-proof/accessible.pdf \
  --document --require H6 --require Formula --require Table/THead
```

Check items 1–69 in `pdftotext -layout`, inspect all 12 columns at reading size and verify the landscape insert with `pdfinfo`. The PDF/UA-1 case has two tables and 288 data-cell header associations, calculated as 69 × 4 plus 1 × 12. The archived WeasyPrint edition ends at its landscape insert and retains an unused footnote definition from the original. Engine versions and font libraries can affect pagination. [Typst PDF export](https://typst.app/docs/reference/pdf/) · [Typst math accessibility](https://typst.app/docs/reference/math/)

Native Windows Server 2025 installed Typst 0.15.1 from the verified x64 release binary and compiled the gallery article. The reader checks covered the title, equation reference, numerical result, A4 geometry and embedded math font. [Windows job](https://github.com/sickn33/OmniPDF/actions/runs/47112687160/job/144275320105)
