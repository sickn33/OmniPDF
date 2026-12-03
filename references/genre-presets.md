# Genre presets and example gallery

Each example includes an editable source and a rendered PDF. Use the source and its relative asset paths as a starting point for the genre. These are OmniPDF layouts with fictional example content. For a live deliverable, apply the recipient’s publication, filing, printing or accessibility requirements.

To format your own Markdown directly, select a [typesetting profile](typeset-profiles.md).

## Open an example

| Genre | Editable source | PDF | First design decision |
| --- | --- | --- | --- |
| Scientific article | [Typst](../examples/scientific-article.typ) | [PDF](../examples/scientific-article.pdf) | Set the measure for the abstract and the article columns, then place numbered equations and figures. |
| Thesis | [HTML](../examples/thesis.html) | [PDF](../examples/thesis.pdf) | Establish the title page, front matter and chapter pagination before placing tables. |
| Book | [HTML](../examples/book.html) | [PDF](../examples/book.pdf) | Choose trim size, binding allowance and which running head belongs on each side. |
| Report | [HTML](../examples/report.html) | [PDF](../examples/report.pdf) | Put the decision in the lead and name an owner after the evidence. |
| Manual | [HTML](../examples/manual.html) | [PDF](../examples/manual.pdf) | Use ordered steps for actions and include the expected result of the procedure. |
| Contract | [HTML](../examples/contract.html) | [PDF](../examples/contract.pdf) | Give each referenceable clause a stable number and keep the signature block together. |
| Letter | [HTML](../examples/letter.html) | [PDF](../examples/letter.pdf) | Give the recipient, date and subject clear positions in a single reading column. |
| CV | [HTML](../examples/cv.html) | [PDF](../examples/cv.pdf) | Keep roles and dates associated and write specific achievements. |
| Invoice | [HTML](../examples/invoice.html) | [PDF](../examples/invoice.pdf) | Align amounts and give the invoice identifier and balance clear positions. |
| Slides | [HTML](../examples/slides.html) | [PDF](../examples/slides.pdf) | Match the target aspect ratio and give each slide one job. |
| Poster | [HTML](../examples/poster.html) | [PDF](../examples/poster.pdf) | Organize the page for a quick scan from the claim to the result. |
| Large-print edition | [HTML](../examples/large-print.html) | [PDF](../examples/large-print.pdf) | Reflow the source at the reader’s requested size with a short line measure. |

## OmniPDF layout values

The 11 HTML samples share [gallery.css](../examples/gallery.css) and use relative paths to the [font declarations](../assets/fonts.css). Core print text is dark blue-black `#162a34` on white, with a teal `#006960` accent and pale teal `#e7f2ef` callouts. The book, thesis, slides and large-print edition use their own text or background values. The large-print edition uses `#171717` on white. In the table, body leading for HTML is expressed as a line-height multiplier. Typst leading is additional space between lines.

| Genre | Paper and margins | Body | Hierarchy and page furniture |
| --- | --- | --- | --- |
| Scientific article | A4 with 18 mm sides and 20 mm top/bottom | 10 pt Source Serif 4, Typst leading 0.55 em | 26 pt title. Full-width abstract followed by two columns with a 7 mm gutter. Source Sans 3 heads, STIX Two Math equations, 9 pt outer footer. |
| Thesis | US Letter with 1 in all sides | 12 pt Source Serif 4, 2× | 26 pt cover title, 23 pt chapter titles, 16 pt subheads. Centered 10 pt folios after the cover. |
| Book | 6 × 9 in with 23 mm inside, 18 mm outside/top and 20 mm bottom | 11 pt Source Serif 4, 1.44× | 30 pt title, 23 pt chapter heads, 1.2 em paragraph indents after each opening paragraph. Book title at upper left, current chapter at upper right, outer folios. |
| Report | A4 with 22 mm top, 21 mm sides and 23 mm bottom | 11 pt Source Sans 3, 1.45× | 32 pt title, 17 pt heads, 9 pt outer footer. Three-column metric strip and table with rounded percentage and supporting counts. |
| Manual | A4 with 22 mm top, 21 mm sides and 23 mm bottom | 11 pt Source Sans 3, 1.45× | 29 pt title, 17 pt heads, Source Code Pro command example, 9 pt outer footer. |
| Contract | A4 with 22 mm top, 21 mm sides and 23 mm bottom | 11.5 pt Source Serif 4, 1.48× | 27 pt title, 14 pt Source Sans 3 numbered clause headings, 9 pt outer footer. Paired signature lines with a 14 mm gutter. |
| Letter | A4 with 25 mm top/sides and 28 mm bottom | 11.5 pt Source Serif 4, 1.5× | 22 pt Source Sans 3 subject, left-aligned text, grouped address and date, unnumbered first sheet. |
| CV | A4 with 18 mm top/bottom and 19 mm sides | 10.5 pt Source Sans 3, 1.37× | 31 pt name, 14 pt section headings, 11.5 pt roles. Single reading column with dates aligned to the right. |
| Invoice | A4 with 19 mm top/bottom and 20 mm sides | 11 pt Source Sans 3, 1.45× | 34 pt invoice identifier, two billing blocks with a 10 mm gap, tabular numerals, 1.16 em total. |
| Slides | 12 × 6.75 in, with 0.65 in vertical and 0.8 in horizontal inner padding | 25 pt Source Sans 3, 1.24× | 61 pt title, 47 pt section slides, 96 pt headline metric. White and light teal `#a4ead8` on deep teal `#12363e`. |
| Poster | A2 with 22 mm all sides | 26 pt Source Sans 3, 1.35× | 96 pt title, 33 pt summary, 38 pt heads, 21 pt result caption and 18 mm two-column gap. |
| Large-print edition | A4 with 23 mm top/bottom, 25 mm sides and a 151 mm maximum measure | 18 pt Source Sans 3, 1.5× | 31 pt title, 23 pt heads, 16 pt folio. Left-aligned text with visible links and extra paragraph spacing. |

## Sources for genre conventions

- **Scientific article.** A two-column proceedings article is one common publication format. ACM’s CHI proceedings guidance specifies two columns for its published output and provides a separate review format. Follow the venue’s class and author instructions for a submission. [ACM CHI publication formats](https://chi2025.acm.org/chi-publication-formats/)
- **Thesis.** US Letter, 1 in margins, double-spaced prose and embedded fonts align with the cited Northwestern graduate school example. Universities set their own front matter, numbering and margins. [Northwestern dissertation formatting requirements](https://www.tgs.northwestern.edu/academic-policies-procedures/dissertation-publication/dissertation-formatting-requirements.html)
- **Book.** Inside and outside margins and a 6 × 9 in trim follow common paperback terminology and sizing. Printer minimums depend on binding, page count and bleed. [KDP trim size, bleed and margins](https://kdp.amazon.com/en_US/help/topic/GVBQ3CMEQW3W2VL6)
- **Report.** A decision brief states the problem or decision, then provides the information needed to act. Exact page furniture and the metric strip are OmniPDF design choices. [Language Portal of Canada briefing notes](https://our-languages.canada.ca/en/writing-tips-plus/clear-communication-write-clear-and-effective-briefing-notes)
- **Manual.** Task-focused headings and ordered steps are established content design conventions. Include an observable end state and give localized text the correct language and direction. [GOV.UK content structure guidance](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-structure/)
- **Contract.** Published model contracts demonstrate the use of labeled conditions and structured terms. The example illustrates visual organization with fictional terms. [UK Cabinet Office Short Form Contract](https://www.contractsfinder.service.gov.uk/Notice/Attachment/2820495e-ca9d-47f1-9890-8940438654dd#page=2)
- **Letter.** A left-aligned block letter uses recognizable address, date, salutation, body and closing elements. Adapt their order, punctuation and date format to the sender’s locale. [Purdue OWL business letters](https://owl.purdue.edu/owl/subject_specific_writing/professional_technical_writing/basic_business_letters/index.html)
- **CV.** Organized experience, education and relevant abilities make an application document easy to scan. Adjust depth and section order to the role and locale. [Harvard career services resume guide](https://careerservices.fas.harvard.edu/resources/create-a-strong-resume/)
- **Invoice.** The EU example calls for an identifying sequential number and quantity and description of goods or services. For a real invoice, confirm all required fields and tax treatment for the supplier and transaction. The values in this example are illustrative. [European Commission VAT invoicing](https://taxation-customs.ec.europa.eu/taxation/vat/vat-businesses/invoicing_en)
- **Slides.** Use limited text and text sizes that remain legible from the back of the room. Keep labels near the results they explain and check at the actual projection distance. [W3C accessible presentations](https://www.w3.org/WAI/teach-advocate/accessible-presentations/)
- **Poster.** Use an informative title and a visual treatment that makes the main result accessible from a distance. Verify the approved board dimensions and check small labels at print scale. [NIH scientific poster guidance](https://www.training.nih.gov/creating-a-scientific-poster/)
- **Large print.** UK guidance describes 16 pt and above as large print and recommends about 50–65 characters per line. The 18 pt body and wider baseline spacing are OmniPDF starting values. Confirm the reader’s preferred font size, reflow and proof the resulting pagination. [GOV.UK accessible communication formats](https://www.gov.uk/government/publications/inclusive-communication/accessible-communication-formats#large-print)

## Rebuild and verify

Run from the skill root with Python 3.10+, Typst, WeasyPrint and Poppler (`pdfinfo`, `pdffonts`, `pdftotext`). The stored examples were built with WeasyPrint 67.0 and Typst 0.15.1. On macOS, if a Python-installed WeasyPrint cannot load Pango, see the native library setup in [dependencies](dependencies.md). [WeasyPrint tag option](https://doc.courtbouillon.org/weasyprint/v67.0/api_reference.html) · [Typst font discovery](https://typst.app/docs/reference/text/text)

```sh
python3 scripts/gallery.py
python3 scripts/gallery.py scientific-article
python3 scripts/gallery.py --check
```

The first command replaces the examples after checking every newly rendered PDF. The second limits that operation to one preset. The third rebuilds in a temporary directory, audits the fresh and stored output, and compares extracted per-page text. The audit checks page count and dimensions, text within page bounds, required content, tag presence and embedded font subsets with Unicode maps. Cross-platform engine and font-library differences can change line breaking or extraction. Recheck changed pages at output size and audit the tag hierarchy and reading order separately for accessibility claims. See [assurance](assurance.md).
