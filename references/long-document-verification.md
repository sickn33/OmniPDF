# Long-document verification

The full download includes sources and checks for three synthetic document pairs. Each pair renders a baseline and a later revision with the public publication command.

| Case | What changes | Independent checks |
|---|---|---|
| 15-page decision report | Adds a committee checkpoint and 11 observation records | Match every register row and its values, independently of the layout check. Check the figure, footnote, link and table continuations. |
| 6-page scientific preprint | Adds two held-out observations and recomputes the means | Match each row and both rounded means, then check equations, figure and table references, bibliography and appendix. |
| 29-page multilingual thesis | Revises the title and adds a transfer interview check | Check all 13 chapter destinations, their order, and the Italian and French samples as selectable text. |

The full package runs the cases with `"$OMNIPDF_PYTHON" regression/long_documents.py --output-dir long-document-proof`. Install Typst, Pandoc, Tectonic, PyMuPDF, qpdf and Poppler. Supply `--tex PATH` if Tectonic is outside PATH. Each case retains the source, figure assets, two PDFs, QA reports and page previews. Its evidence records timings, versions, hashes, page counts, independent checks and the status of visual review.

The v1.6.1 verification download also contains a review record and a delivery receipt for each of the six v1.6.0 PDFs, covering 100 physical pages. The original QA reports record the state at build time. The later review and receipt use the hashes of those original reports and previews. [Release downloads](https://github.com/sickn33/OmniPDF/releases/latest)

Run `"$OMNIPDF_PYTHON" regression/suite.py --group authoring-integrity` to exercise a separate thesis revision that adds content and extends a table across page boundaries. The test checks the page count, chapter openings, running heads, printed contents numbers, internal link destination and each register value after reflow.

The sites, observations and research data in these cases are synthetic. The verification download also includes the one-page Codex delivery exercise. [Verify and deliver a final PDF](delivery.md)
