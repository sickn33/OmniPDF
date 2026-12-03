# OmniPDF benchmark

The [activation study](../regression/activation/README.md) measures whether a host reads OmniPDF when a task depends on PDF and leaves it unloaded for incidental mentions. The comparison below measures whether a fresh model session produces a usable artifact. It scores the saved files with local tools.

## Artifact tasks

| Task | Specimen | Pass conditions |
|---|---|---|
| Portuguese OCR | Physical page 5 of the 1864 *Opusculos historicos e litterarios*, rasterized at 180 dpi to create an image-only fixture from a historical scan | One page, same rendered dimensions, mean absolute grayscale delta at most 0.25 per pixel at 90 dpi, and all three Portuguese title anchors in text extracted from the output |
| Bilingual extraction | U.S. Census Bureau 2020 English–Spanish informational questionnaire | One Markdown section per language, complete first question with original diacritics, correct physical pages 1 and 16, and no unrelated text |
| Editable form | FynePDF blank registration AcroForm plus the March 2024 IRS W-9 as a separate blank XFA specimen | Editable field set preserved, fictional name and email in their exact fields, checkbox selected, remaining field values preserved, and the separate PDF correctly classified in a text file |

Input byte digests, upstream URLs and rights statements are pinned in the [fixture manifest](../regression/comparison/inputs.json). The historical source is in the public domain. The Census and IRS specimens are U.S. federal government works. The FynePDF specimen is a separate synthetic test fixture supplied under CC0 1.0. All form inputs are blank. Each run also checks that the original bytes survived.

## Methods

- A fresh disposable project receives identical prompt text and identical fixture bytes for each condition. The comparison uses Codex CLI 0.172.0 with GPT-6.2-sol at medium reasoning. Each skill condition exposes one copy of the named skill in the project's `.agents/skills` directory. The baseline exposes no project skill. The runner disables discovered and bundled skills for each process, re-enables only the selected disposable project path, and checks completed skill-read commands for contamination.
- The verifier uses Poppler to extract text and render pages, qpdf to inspect interactive fields and page counts, and Pillow to measure grayscale render differences. A whole task passes when every requested predicate is true. The saved files carry output hashes in the results. Tool read events show which instructions the model selected, independently of the artifact score.
- Each skill and the baseline receive the same requests. The two conversion comparators prioritize extraction, so the form result measures behavior outside their advertised conversion focus. The dedicated Anthropic PDF skill has a broader scope. The three tasks and single sample per condition do not support a general rank, statistical inference, or claims about a different model or host.
- The form rubric checks widget structures and values. It provides no manual viewer interoperability result and makes no live submission. The scan rubric checks a fixed rendering resolution and three text anchors. It does not measure document-wide OCR accuracy. Runs can differ due to model behavior, fixture rendering versions and installed local tools. The raster fixture is derived from one hash-verified source page. Its generated PDF identifier can vary between runs, so the manifest records the original source hash and the result records the generated fixture hash for that run.

## Observed results

Each cell gives the artifact result and whether the model loaded the skill available in that condition. The [machine-readable record](../regression/comparison/results.json) contains the predicate results, artifact hashes and tool-read observations for all 15 completed trials.

| Condition | Portuguese OCR | Bilingual Markdown | Editable form | Artifact passes |
|---|---|---|---|---:|
| Codex baseline | Fail | Pass | Pass | 2/3 |
| OmniPDF | Fail · read | Pass · read | Pass · read | 2/3 |
| AAS PDF Conversion Router | Fail · read | Pass · read | Pass · no read | 2/3 |
| Anthropic PDF | Fail · read | Pass · read | Pass · read | 2/3 |
| Local pdf2md snapshot | Pass · no read | Pass · read | Pass · no read | 3/3 |

All five OCR derivatives preserved the 90 dpi raster exactly. The baseline, OmniPDF, router and Anthropic runs recovered the title with `HISTORICOS` in place of `HISTÓRICOS`. The pdf2md condition retained the accent in a turn with no skill read, so this sample cannot attribute its OCR pass to pdf2md. The [historical scan](https://commons.wikimedia.org/wiki/File:Opusculos_historicos_e_litterarios.pdf) supplies the visible title.

A separate diagnostic on the same scan recovered the accented anchor with `ocrmypdf --output-type pdf --optimize 0 -l por --jobs 1 scan.pdf searchable.pdf`. The completed OmniPDF run retains its recorded result. All five bilingual files matched the full questions and their physical page numbers. All five form outputs passed the field-value and XFA checks. Poppler also extracted the visible name and email from all five saved form artifacts.

### Targeted OCR rerun

The extraction guide was updated to check accented words against the visible source. In the [separate rerun](../regression/comparison/results-omnipdf-ocr-rerun.json), Codex loaded OmniPDF and again delivered `HISTORICOS` with a zero raster delta. Running the diagnostic command directly on the identical rerun input produced `HISTÓRICOS` and passed all four scan checks. The recorded benchmark scores retain the outcomes from the original 15 trials.

## Reproduce

The recorded environment used Poppler 26.11.0, qpdf 12.4.2, img2pdf 0.6.3, OCRmyPDF 17.14.2, Tesseract 5.5.4 and Python 3.14.10.

Use the [runner and cases](../regression/comparison/) with a ChatGPT-authenticated Codex CLI, Poppler, qpdf, img2pdf, OCRmyPDF, Tesseract with Portuguese data, and a Python environment with Pillow, pypdf, PyMuPDF and pikepdf. Activate the Python environment before launching the runner so its subprocess has the same libraries on PATH. The runner fetches the four public originals or uses the supplied cache, verifies input SHA-256, strips the original text layer by rasterization and checks each saved result. Use `--progress` to see case completion and `--evidence-dir` to retain generated files.

Fetch the router's [tested upstream revision](https://github.com/sickn33/agentic-awesome-skills/blob/00a4cf931d73804619de50f776cf406a85a77844/skills/pdf-conversion-router/SKILL.md) into a directory named `pdf-conversion-router`. Use `skills/pdf` from the Anthropic repository at [revision 6e83444ffacecd38b93d1be8381967de84a427f6](https://github.com/anthropics/skills/tree/6e83444ffacecd38b93d1be8381967de84a427f6/skills/pdf). Its [pinned license](https://github.com/anthropics/skills/blob/6e83444ffacecd38b93d1be8381967de84a427f6/skills/pdf/LICENSE.txt) is Apache 2.0. The comparison reads external skills in disposable projects and retains their digests.

```bash
python regression/comparison/run.py \
  --router /path/to/pdf-conversion-router \
  --anthropic-pdf /path/to/anthropics-skills/skills/pdf \
  --condition baseline \
  --condition omnipdf \
  --condition pdf-conversion-router \
  --condition anthropic-pdf \
  --progress --evidence-dir /path/to/benchmark-outputs
```

The optional local `pdf2md` comparison uses the installed snapshot identified by SHA-256 in the observations. The same snapshot can be passed explicitly with `--pdf2md /path/to/pdf2md --condition pdf2md`. The open comparison can be reproduced without that installation.
