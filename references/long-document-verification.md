# Long-document verification

The full download includes sources and checks for three synthetic document pairs. Each pair renders a baseline and a later revision with the public publication command.

| Case | What changes | Independent checks |
|---|---|---|
| 15-page decision report | Adds a committee checkpoint and 11 observation records | Match every register row and its values, independently of the layout check. Check the figure, footnote, link and table continuations. |
| 6-page scientific preprint | Adds two held-out observations and recomputes the means | Match each row and both rounded means, then check equations, figure and table references, bibliography and appendix. |
| 29-page multilingual thesis | Revises the title and adds a transfer interview check | Check all 13 chapter destinations, their order, and the Italian and French samples as selectable text. |

The full package runs the cases with `python3 regression/long_documents.py --output-dir long-document-proof`. Install Typst, Pandoc, Tectonic, PyMuPDF, qpdf and Poppler. Supply `--tex PATH` if Tectonic is outside PATH. Each case retains the source, figure assets, two PDFs, QA reports and page previews. Its evidence records timings, versions, hashes, page counts, independent checks and the status of visual review.

These cases are generated fixtures for regression and revision testing. The sites, observations and research data are synthetic. For a complete review exercise on a supplied manuscript, use the delivery trial in the full package. [Verify and deliver a final PDF](delivery.md)
