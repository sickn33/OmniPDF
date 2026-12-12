# OmniPDF · Local PDF toolkit for AI agents

Use OmniPDF when the result depends on the page itself. Typeset a paper with numbered equations, merge reports while preserving their bookmarks, or turn a scan into a searchable PDF. Each workflow includes a check on the finished file.

**[Download OmniPDF](https://github.com/sickn33/OmniPDF/releases/latest)** · [Explore the product and PDF examples](https://sickn33.github.io/OmniPDF/) · [Install in your agent](#install-in-an-agent)

Choose the **runtime ZIP** for the skill, helpers, fonts and editable templates. The **full ZIP** adds regression tests and benchmarks. OmniPDF runs with local tools on macOS, Linux and Windows. Install the dependencies for the operations you need.

## Launch film

https://github.com/user-attachments/assets/f4d72385-aeee-472e-a3c8-e6e093c3d245

## Examples

[![First pages from the scientific article, decision report and book interior](https://sickn33.github.io/OmniPDF/media/gallery-strip.png)](https://sickn33.github.io/OmniPDF/#examples)

Start with an editable source and its rendered counterpart. The [scientific article](examples/scientific-article.pdf) includes mathematics; the [report](examples/report.pdf) organizes evidence for a decision; the [book](examples/book.pdf) demonstrates long-form reading. The [genre guide](references/genre-presets.md) lists the complete gallery, dimensions, type settings and the sources behind each choice.

For your own Markdown manuscript, [select the Python interpreter](references/dependencies.md#select-the-python-interpreter) and pass a genre to the authoring command. For example, `"$OMNIPDF_PYTHON" scripts/typeset.py article.md article.pdf --profile scientific-article --quality publication` builds an article with native equations, a QA report and page previews. Use `--profile letter` for correspondence or `--profile thesis` for a title page and chapters. For LaTeX papers, start with the anonymous preprint template or compile your existing `.tex` source with Tectonic. [Authoring profiles](references/typeset-profiles.md) · [LaTeX preprints](references/scientific-preprints.md)

Try one of these requests with your document.

- “Typeset this report with footnotes, equations and a twelve-column table. Show me the PDF and check that the last column is readable.”
- “Merge these three PDFs in this order and preserve the bookmarks from each document.”
- “Place my signature image on page 3 and keep the original file.”
- “Compare these revisions. Return a text diff and images showing where each page changed.”

For larger jobs, the full package includes a revised 15-page report, 6-page scientific preprint, and 29-page multilingual thesis as reproducible build cases. [Long-document verification](references/long-document-verification.md)

## Install in an agent

1. Extract the runtime or full package. Keep the directory containing `SKILL.md`, `scripts/`, `references/` and `assets/` together and name it `omnipdf`. The full package adds the maintenance suite and its fixtures.
2. Copy the freshly extracted `omnipdf` directory into a skills location supported by your agent. For a repository installation, use `.agents/skills/omnipdf/` in Codex or `.claude/skills/omnipdf/` in Claude Code. Open a new session if your host only loads skills at startup. [Codex skill locations](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) · [Claude Code skill locations](https://code.claude.com/docs/en/skills#choose-where-skills-load)
3. If the agent can read files but has no skills installer, put the directory in a workspace it can access. Ask it to read `omnipdf/SKILL.md` before starting and to open the linked references for the requested operation. Running helpers requires shell access and dependencies in the agent’s execution environment. You can also run the helpers directly in a terminal.

For a source checkout, build the runtime ZIP with `"$OMNIPDF_PYTHON" regression/build_release.py --version VERSION --output-dir fresh-dist`, using the version in `SKILL.md`. Extract that ZIP for installation. The package allowlist excludes local `__pycache__`, `.pyc` and virtual environments.

## Brand a report and chart its data

Use a reusable brand profile, choose a theme, and tie each generated chart to its source CSV. An optional brief checks the PDF against the project requirements. The campaign example includes a baseline and revision under the same brief. [Build the branded campaign report](references/branded-authoring.md)

![The same campaign report in Classic with a white page and teal chart, and Editorial with a warm page and plum chart](examples/marketing/brand-comparison.jpg)

Choose from **60 editorial themes** or pass `--theme auto` to select one by document profile. For example, `--profile report --theme auto` selects `executive`.

| Intended use | Themes |
| --- | --- |
| Monochrome and print | `bw`, `grayscale`, `inkwash`, `classic` |
| Business and finance | `executive`, `financial`, `consulting`, `bordeaux`, `evergreen`, `crimson`, `copper`, `ocean`, `amber`, `indigo`, `royal`, `cerulean` |
| Swiss, technical and minimal | `swiss`, `technical`, `minimal`, `nordic`, `slate`, `clinical`, `architectural`, `cobalt`, `blueprint`, `carbon`, `mint`, `signal`, `glacier` |
| Literary and editorial | `monograph`, `editorial`, `academic`, `magazine`, `ivory`, `terracotta`, `newspaper`, `botanical`, `sage`, `parchment`, `ochre`, `vermilion`, `vellum`, `cypress`, `gazette`, `saffron`, `terrazzo`, `sepia` |
| Legal | `formal` |
| Study guides and oral exam notes | `study-guide`, `study-warm`, `study-slate` |
| Dark editorial decks | `obsidian`, `midnight`, `graphite`, `forest-dark`, `plum`, `nocturne`, `espresso`, `burgundy-dark`, `terminal` |

Each theme uses one of seven structural layouts. The `masthead` layout opens with a double rule, `swiss-grid` uses ruled sections, and `executive-band` emphasizes the summary. The `classical` layout pairs a serif title with a fine rule, `dark-deck` sets light type on a dark page, and `monochrome` uses weight and rules for print. The `study-guide` layout uses condensed headings, blue-gray table bands and a numbered footer. [Theme and layout mapping](references/typeset-profiles.md#choose-a-theme)

Typst and WeasyPrint both accept the same 14 Markdown components (discoverable via `scripts/typeset.py --list-components` or the MCP `list_components` tool). Open with a `cover` or `executive-summary`, group figures in `metrics` with nested `kpi` cards, and organize material with `cards`, `comparison`, `steps`, `timeline` or `checklist`. Use `key-finding`, `callout`, `note`, `warning` or `tip` to highlight a passage, `pullquote` and `source` for an attributed quotation, `two-column` for paired panels and `tags` for short labels. For publication graphics, `chart.py` builds 20 deterministic SVG chart types from CSV data with direct labels and optional `headline`, `subtitle` and `source` fields (run `scripts/typeset.py --list-charts` or the MCP `list_charts` tool to inspect schemas). To generate visual PDF swatch books of all 60 themes or all 20 chart types under any theme, run `scripts/theme_specimen.py themes-specimen.pdf` or `scripts/chart_specimen.py charts-specimen.pdf --theme executive`. [Chart specifications](references/branded-authoring.md#charts-linked-to-original-data)

The **16 bundled font families** are licensed under the SIL Open Font License. Choose from Source Serif 4, Source Sans 3, Source Code Pro, STIX Two Math, Noto Sans CJK SC, Noto Sans Arabic, Inter, IBM Plex Sans, IBM Plex Mono, Playfair Display, EB Garamond, Space Grotesk, Fraunces, JetBrains Mono, Barlow and Barlow Condensed. Set `--heading-font`, `--body-font` or `--mono-font` by family name. Use `--font-dir` for additional local faces.

For print profiles, set custom trim with `--paper WxH` followed by a unit (`mm`, `in` or `pt`), as in `--paper 170x240mm`. Adjust `--orientation`, `--margin`, `--font-size` and `--line-height` independently. Override palette roles with `--ink`, `--muted`, `--accent`, `--paper-color`, `--surface` and `--border`. The palette check verifies the WCAG AA contrast threshold of 4.5:1 for ink, muted text and accents against both paper and surface. [Custom colors and fonts](references/branded-authoring.md#custom-colors-and-fonts)

## Resume a project and produce companion files

Save the approved brief, sources and review progress between sessions. Optional helpers add SVG equations, annotated static forms, editable Word review and an MCP interface. [Project workflows](references/project-workflows.md) · [Optional authoring extensions](references/authoring-extensions.md)

## Build your first report

Run the commands from the extracted `omnipdf` directory. If Python 3.11+, PyMuPDF, Pandoc 3.14+, Typst 0.15+, qpdf and Poppler are already available, select that Python and run `"$OMNIPDF_PYTHON" scripts/first_report.py`.

### macOS with Homebrew

```sh
brew install python pandoc typst qpdf poppler
python3 -m venv .venv
export OMNIPDF_PYTHON="$PWD/.venv/bin/python"
"$OMNIPDF_PYTHON" -m pip install "PyMuPDF==1.27.1"
"$OMNIPDF_PYTHON" scripts/first_report.py
```

[Homebrew installation](https://brew.sh/) · [PyMuPDF wheels](https://pymupdf.readthedocs.io/en/latest/installation.html)

### Linux x64 and ARM64

Install Miniforge for your architecture and use a terminal where `conda` is available. The environment puts the required versions of the document tools on the same PATH as the selected Python.

```sh
conda create -n omnipdf --override-channels -c conda-forge python=3.12 pip "pandoc>=3.14" "typst>=0.15" qpdf poppler
conda run -n omnipdf python -m pip install "PyMuPDF==1.27.1"
conda run -n omnipdf python scripts/first_report.py
```

[Miniforge installation](https://github.com/conda-forge/miniforge#install) · [Conda environments](https://docs.conda.io/projects/conda/en/stable/user-guide/tasks/manage-environments.html)

### Native Windows x64

Install Miniforge and run the commands from its prompt with the current directory set to the extracted skill. The same commands work in PowerShell once Conda is available there.

```powershell
conda create -n omnipdf --override-channels -c conda-forge python=3.12 pip "pandoc>=3.14" "typst>=0.15" qpdf poppler
conda run -n omnipdf python -m pip install "PyMuPDF==1.27.1"
conda run -n omnipdf python scripts/first_report.py
```

[Miniforge for Windows](https://github.com/conda-forge/miniforge#windows) · [Native tool alternatives](references/dependencies.md)

### Review the result

Open `first-report.pdf`, check the findings in `first-report.qa.json` and inspect the page in `first-report.qa-pages/`. The report contains a table, equation, footnote and external link. For another run, choose a fresh name such as `"$OMNIPDF_PYTHON" scripts/first_report.py another-report.pdf`. [Verified authoring and delivery](references/typeset-profiles.md#generate-with-publication-checks)

## Check the inspection workflow

Use CPython 3.11 or newer for this quickstart. Run the commands from a writable, freshly extracted `omnipdf` directory. They create a virtual environment and a sample PDF. [Python virtual environments](https://docs.python.org/3/library/venv.html) · [PyMuPDF installation and wheel availability](https://pymupdf.readthedocs.io/en/latest/installation.html)

### macOS and Linux

Use an existing Python installation or install a current release from your operating system’s package manager or Python.org. On Debian 12 or later and Ubuntu 24.04 or later, install `python3` and `python3-venv` if needed. For Linux distributions or CPU architectures without a compatible PyMuPDF wheel, use the Poppler alternatives in the [dependency table](references/dependencies.md#inspect-extract-or-verify). [Python downloads](https://www.python.org/downloads/) · [Debian’s venv package](https://packages.debian.org/stable/python3-venv)

```sh
python3 --version
python3 -m venv .venv
export OMNIPDF_PYTHON="$PWD/.venv/bin/python"
"$OMNIPDF_PYTHON" -m pip install "PyMuPDF==1.27.1"
"$OMNIPDF_PYTHON" scripts/doctor.py --route inspect
"$OMNIPDF_PYTHON" -c "import pymupdf; pdf = pymupdf.open(); pdf.new_page().insert_text((72, 72), 'OmniPDF sample'); pdf.save('omnipdf-sample.pdf')"
"$OMNIPDF_PYTHON" scripts/inspect_pdf.py omnipdf-sample.pdf
```

### Windows PowerShell

Install CPython from Python.org, then open a fresh PowerShell window. If your installer provides `py` for selecting the installed Python, use `py` in place of `python` on the first two lines. [Using Python on Windows](https://docs.python.org/3/using/windows.html)

```powershell
python --version
python -m venv .venv
$env:OMNIPDF_PYTHON = '.\.venv\Scripts\python.exe'
& $env:OMNIPDF_PYTHON -m pip install "PyMuPDF==1.27.1"
& $env:OMNIPDF_PYTHON scripts/doctor.py --route inspect
& $env:OMNIPDF_PYTHON -c "import pymupdf; pdf = pymupdf.open(); pdf.new_page().insert_text((72, 72), 'OmniPDF sample'); pdf.save('omnipdf-sample.pdf')"
& $env:OMNIPDF_PYTHON scripts/inspect_pdf.py omnipdf-sample.pdf
```

Check that the inspection reports `"inspection_status": "complete"`, `"page_count": 1` and a positive `text_characters` count. The commands call the virtual environment directly and work without shell activation.

## Use OmniPDF on a PDF task

Give your agent the sample PDF and try this request.

> Use OmniPDF to rotate page 1 of `omnipdf-sample.pdf` 90 degrees clockwise and save `omnipdf-rotated.pdf`. Keep the source PDF. Reopen the result and confirm it has one page, that the rotation is 90 degrees and that the sample text can still be selected.

With qpdf on PATH, the page operation and an independent file check are the same in POSIX shells and PowerShell. Re-run the inspection command from your quickstart on `omnipdf-rotated.pdf` and confirm that `rotation_degrees` is `90`. [qpdf command-line reference](https://qpdf.readthedocs.io/en/stable/cli.html#option-rotate)

```text
qpdf omnipdf-sample.pdf omnipdf-rotated.pdf --rotate=+90:1
qpdf --check omnipdf-rotated.pdf
```

## Install tools for your workflow

Start with the [dependency table](references/dependencies.md). Each workflow uses a different set of tools. For example, page assembly uses qpdf, searchable scans use OCRmyPDF and Tesseract, and PDF/A delivery requires a validator for the selected profile.

Run `scripts/doctor.py` with the Python interpreter the agent will use. The default command inventories the current Python environment and PATH. Use `--json` for machine-readable output, and `--help` to see the available routes. An explicit `--route` check exits with status 2 when a required dependency is missing. Passing a route check confirms dependency discovery. Use the applicable workflow guide to verify the PDF itself.

## Compatibility and evidence

Run `"$OMNIPDF_PYTHON" regression/suite.py --json` from the full package to verify the checkout and toolchain you are using. The [operation status matrix](references/operation-status.md) maps workflows to specific groups and documents their coverage.

### Historical results

| Environment | Recorded evidence |
|---|---|
| v1.8.1 | 290 macOS checks with 6 skipped for absent optional tools, and 37 selected checks in an isolated runtime and regression kit. The `verification.zip` includes both records and eight worked examples. [Release v1.8.1](https://github.com/sickn33/OmniPDF/releases/tag/v1.8.1) |
| v1.8.0 | 290 macOS checks and 33 selected checks in an isolated runtime and regression kit. The kit includes `regression/evidence/macos-1.8.0.json` and `regression/evidence/isolated-1.8.0.json`. [Release v1.8.0](https://github.com/sickn33/OmniPDF/releases/tag/v1.8.0) |
| v1.7.1 (`216652f`) | 245 macOS checks and 25 selected checks in an isolated runtime and regression kit. The full kit includes the result records at `regression/evidence/macos-1.7.1.json` and `regression/evidence/isolated-1.7.1.json`. In one matched two-session campaign workflow per version, v1.7.0 and v1.7.1 each passed all 11 criteria. [Release v1.7.1](https://github.com/sickn33/OmniPDF/releases/tag/v1.7.1) · [Release CI](https://github.com/sickn33/OmniPDF/actions/runs/47311089836) |
| v1.7.0 (`fd15661`) | 240 macOS checks and 20 checks from an isolated runtime and regression kit. All seven CI jobs passed. The verification ZIP includes six reviewed PDFs with PDF/UA-1 validation. [Release v1.7.0](https://github.com/sickn33/OmniPDF/releases/tag/v1.7.0) · [Release CI](https://github.com/sickn33/OmniPDF/actions/runs/47305490016) |
| v1.6.1 | Six revised and original long-document PDFs with their page reviews and delivery receipts, plus the install-and-deliver Codex exercise. [Release v1.6.1](https://github.com/sickn33/OmniPDF/releases/tag/v1.6.1) · [Long-document verification](references/long-document-verification.md) |
| v1.6.0 (`8ba9df9`) | 214 macOS checks and passing Linux regression and Ubuntu, macOS and Windows smoke jobs. [Release CI](https://github.com/sickn33/OmniPDF/actions/runs/47181790604) |
| v1.5.0 (`61bbca4`) | 199 local macOS checks and passing Linux regression and Ubuntu, macOS and Windows smoke jobs. [Release CI](https://github.com/sickn33/OmniPDF/actions/runs/47170996029) |
| macOS ARM64 | 170 regression checks passed, including OCR, signing, profile validation and typesetting. [macOS results](https://github.com/sickn33/OmniPDF/blob/v1.3.2/regression/evidence/macos-1.3.2.json) |
| Ubuntu 24.04 x64 | 142 regression checks passed. CI also rebuilt twelve gallery entries and compared release archive checksums. [Linux results](https://github.com/sickn33/OmniPDF/blob/v1.3.2/regression/evidence/linux-1.3.2.json) |
| Linux ARM64 (1.2.0) | Native Alpine checks and Ubuntu 24.04 userspace regression tests, including layout, PDF editing and rebuilding all twelve gallery entries |
| Native Windows | Windows Server 2025 x64 passed 94 selected checks, including the 13-column Typst report. The stamp group also passed with Poppler 26.09. [Windows results](https://github.com/sickn33/OmniPDF/blob/v1.3.2/regression/evidence/windows-1.3.2.json) |
| Codex | English and Italian discovery scenarios with both the installed catalog and a focused catalog |
| OpenCode | English and Italian discovery probes with observed skill tool calls |
| Claude Code | Version 2.1.335 registered the project skill and slash command. An authenticated inference turn remains to be verified. |

The [layout checks](references/layout-checks.md) cover embedded fonts, page margins, running heads, exposed TeX and sparse pages. The [engine comparison](references/engine-comparison.md) explains when to choose Typst, WeasyPrint or a venue’s native LaTeX template.

OmniPDF’s original material is available under the [MIT license](LICENSE). See [third-party notices](NOTICE) and [provenance](references/provenance.md) for incorporated guidance, fonts and other assets.

## Run maintenance checks

The full package documents the comparative benchmark in `references/benchmark.md` and includes its prompts, input checksums and scoring criteria in `regression/comparison/`.

The full package includes `regression/` and a GitHub Actions smoke workflow for macOS, Linux and Windows. To use it, place the contents of the extracted `omnipdf/` folder at the root of a GitHub repository, including the hidden `.github/` directory, so GitHub can find `.github/workflows/portable-smoke.yml`. For everyday use, install the skill and run the relevant local checks. The workflow is optional.
