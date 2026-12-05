# Scientific preprints in LaTeX

Start with the publication's current class, bibliography style and submission instructions when they apply. For a free-form scientific preprint, copy the [anonymous LaTeX template](../assets/scientific-preprint.tex) into the manuscript directory as `paper.tex`. It sets Latin Modern at 10 pt, A4 portrait and a single column. Margins are 22 mm at the sides, 20 mm at the top and 21 mm at the bottom.

## Prepare the manuscript

1. Fill the `@@…@@` fields with the actual study title, version date and content. Write new manuscripts in English by default. Preserve claims, quantities, units, notation and citation keys when revising an existing manuscript.
2. Keep the author fields empty for anonymous review. For a named version, set the plain-text metadata field `\PaperAuthor` and customize `\PaperAuthorBlock` for the printed names, affiliations and any verified ORCID links. Inspect the PDF properties and visible text of the final anonymous copy, including acknowledgments, supplements and image labels.
3. Put the question, method, result and scope in the abstract. End the introduction with the contributions actually supported by the derivations or experiments. Use separate Methods and Results sections or subsections as appropriate.
4. Label equations, figures and tables and reference them in the text. Place table captions above and figure captions below. When a plot and a table report the same measurements, generate both from the same data. Distinguish numerical observations from statements proved under explicit assumptions.
5. Explain the scope, limitations and steps needed to reproduce the main result. Place long derivations in an appendix when warranted. Disclose the assistance actually used in the form required by the venue. Keep the numbered citations and verified DOI or URL references.

## Compile and proof

Run from the skill directory or use the full path to its script.

```sh
"$OMNIPDF_PYTHON" scripts/typeset.py paper.tex preprint.pdf --engine tectonic --quality publication
"$OMNIPDF_PYTHON" scripts/check_layout.py preprint.pdf --profile latex-preprint --anonymous --strict
```

The LaTeX route resolves relative assets from the source directory. Use Tectonic with its resource bundle or compile through the journal's prescribed engine and build process. Provide `OMNIPDF_TECTONIC` to select a Tectonic executable outside PATH. The first compilation may retrieve TeX packages from the configured bundle. When offline, use an environment with the required packages already available. Use `--expect-pages N` with qpdf when the brief specifies an exact page count. For an anonymous review copy, also pass `--anonymous` to the publication build and review all visible identifying information separately.

The layout check looks for portrait A4, Latin Modern and embedded math font resources, expected title and heading typography, a centered abstract, visible text and unresolved placeholders. Use `--abstract-label` for a custom heading. Use `--anonymous` for a review copy and inspect author information in visible content and other metadata separately. Use the regular layout checks and the venue rules for a manuscript built with a different class.

Review the build warnings for unresolved citations or references, missing assets and overfull boxes. Render every page and spot-check a dense table, the longest equation, figure captions and heading breaks. For a reformatted paper, compare numerical values, claims, figures, references and the conclusions against the approved source. Give the user the requested source and PDF. For a reproducibility archive, rebuild from a clean extracted copy and verify the resulting PDF and data files.
