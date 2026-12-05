# Dependencies by operation

Run the helpers from the directory containing `SKILL.md`, or invoke them by full path. Choose the row for the requested operation. Most jobs use a small subset of these tools. Use the [quickstart](../README.md#check-the-inspection-workflow) to set up a working Python environment and test it on a sample PDF.

## Select the Python interpreter

Set `OMNIPDF_PYTHON` to the environment created in the quickstart or to the full executable path of an existing Python with the route's packages. `doctor.py` reports the interpreter it checked and the prerequisites it found. Use that same executable for the workflow commands and `-m pip`.

On macOS and Linux, from the skill root:

```sh
export OMNIPDF_PYTHON="$PWD/.venv/bin/python"
"$OMNIPDF_PYTHON" scripts/doctor.py --route inspect --json
```

On Windows PowerShell, from the skill root:

```powershell
$env:OMNIPDF_PYTHON = Join-Path $PWD '.venv\Scripts\python.exe'
& $env:OMNIPDF_PYTHON scripts/doctor.py --route inspect --json
```

For other examples in this guide, use `& $env:OMNIPDF_PYTHON` in PowerShell where a POSIX command starts with `"$OMNIPDF_PYTHON"`. With an activated Conda environment from the quickstart, set the variable to the path reported by its `python -c "import sys; print(sys.executable)"` command.

## Version requirements

Use CPython **3.11 or newer** as the supported baseline for the helpers. Python modules install into the interpreter that runs each helper. The table gives feature minima where established and representative versions used in local regression. Successful results on those versions do not establish compatibility with every version or platform.

| Dependency | Minimum or feature required | Version exercised |
|---|---|---|
| CPython and PyMuPDF | CPython 3.11 or newer. Basic inspection needs PyMuPDF 1.24.4 or newer with the `pymupdf` import. Use the release pin for a full setup. | CPython 3.12 and PyMuPDF 1.27.1 in the cross-platform smoke environment |
| pypdf | Optional independent extraction in the smoke regression, with `PdfReader` and `PdfWriter`. | 7.2.0 for the release suite. Older readers can insert spurious spaces in scientific text extraction. |
| qpdf | 11.0+ for the JSON v2 workflows. 11.7+ for protected AES-256 input in `encrypt_pdf.py`. | 12.4.2 |
| Poppler | Build containing the named utilities. Compare images and text with the same Poppler build for both sides. | 26.11.0 |
| pikepdf | 10.1+ for this release's form helper, including `ExtendedAppearanceStreamGenerator`. Use the same tested baseline for the other pikepdf helpers. | 10.1.0 |
| Pillow and ReportLab | Optional for photo compression and text stamps respectively. Use the regression pins when reproducing the results. | Pillow 13.0.0 and ReportLab 4.4.10 in the Linux suite |
| Pandoc and Typst | Pandoc 3.14+ for the Markdown front end. Typst 0.15+ for the Typst route. | Pandoc 3.14 and Typst 0.15.1 |
| WeasyPrint | Install WeasyPrint 70.0 to match the Linux regression environment. Profile output requires the corresponding `--pdf-variant` and downstream validation. | WeasyPrint 70.0 for the Linux regression and gallery rebuild. The checked-in HTML gallery PDFs and historical engine comparison used 67.0. |
| OCRmyPDF, Tesseract | OCRmyPDF plus one supported rasterization backend and the required Tesseract language data. Use the tested versions for the facsimile regression. | OCRmyPDF 17.14.2 and Tesseract 5.5.4 |
| OpenDataLoader PDF | Python 3.10+ and Java 11+ from upstream. Check that the CLI exposes the flags used in the extraction recipe. | OpenDataLoader PDF 2.5.24 locally installed |
| veraPDF | Java installation and a CLI that supports the exact required profile. Use 1.30.4 to reproduce the PDF/A-2b and PDF/UA-1 checks. | 1.30.4 with OpenJDK 27.0.1.1 |
| Node.js, Playwright and Chrome | Node.js supported by the installed Playwright release and an available Chromium browser. Tagged web export and outline options require Playwright 1.42 or newer. Keyboard verification needs a build with the PDF viewer. | Node.js 26.13.1, Playwright 1.62.1 and Chrome 158.0.8127.89 |
| Other optional routes | `img2pdf`, `tectonic` or compatible TeX installation, `soffice`, and `pyhanko` as applicable. | img2pdf 0.6.3, Tectonic 0.17.0, LibreOffice 26.8.1.1 and pyHanko 0.38.2 (CLI 0.6.0) |

Versions in the right column describe the local tooling, with workflow results reported separately by the regression suite. Install newer compatible builds when the platform or upstream security updates require them. For tools with no published minimum for the exact route, the named feature and regression are the compatibility checks.

## Inspect, extract or verify

| Operation | Required for this route | Alternative or limitation |
|---|---|---|
| Inspect pages and features | Python with [PyMuPDF](https://pymupdf.readthedocs.io/en/latest/installation.html) (`import pymupdf`) for `inspect_pdf.py`. It reports version, page boxes, tag and signature markers, widgets and evidence of possible OCR. | Use Poppler’s `pdfinfo -box`, `pdffonts`, `pdftotext -layout` and `pdfimages -list` for individual properties. Inspect form objects with `qpdf --json --json-key=acroform input.pdf`. |
| Structured extraction | The OpenDataLoader PDF Python CLI requires Python 3.10+ and Java 11+ on PATH. Check with `java -version`. [OpenDataLoader installation](https://www.opendataloader.org/docs/quick-start-python) | For native text use Poppler or PyMuPDF. **LiteParse is optional** for a second text-and-position extraction. If its `lit` executable is present, try `lit parse input.pdf --format json` and compare the reading order. [LiteParse CLI](https://github.com/run-llama/liteparse) |
| Verified table export | PyMuPDF and Poppler's `pdftotext`. Use Pandoc for Markdown and DOCX checks and `openpyxl` for XLSX. | Run `doctor.py --route export-tables` and `doctor.py --route verify-export`. Install the format-specific modules before exporting or checking the selected format. [Table extraction](extraction.md) |
| OCR and searchable facsimiles | [OCRmyPDF](https://ocrmypdf.readthedocs.io/en/stable/installation.html), its configured rasterization backend and Tesseract with the source languages’ trained data. Check `tesseract --list-langs`. | For a transcript, OCR local page renders and check critical words and numbers visually. A searchable PDF also needs the text layer aligned with the original page image. |
| Visual comparison, lossless fidelity and redaction checks | `verify_pdf.py` uses Python, qpdf and Poppler. Install Poppler’s command-line utilities including `pdftoppm`, `pdfinfo`, `pdfimages`, `pdffonts` and `pdftotext`. | Use a second renderer for manual review. For redaction inspect released pixels, selectable text, metadata and embedded files before disclosure. |
| Structure, accessibility and archival conformance | qpdf for role inspection, Python with [pikepdf](https://pikepdf.readthedocs.io/en/latest/installation.html) for structure-ID inspection or repair, and [veraPDF](https://docs.verapdf.org/install/) with the exact requested profile. | If profile validation is unavailable, state which structural and visual checks ran and which conformance claim remains unverified. |
| Keyboard link activation | Node.js, Playwright and a local Chrome or Chromium build with its PDF viewer. `CHROME_PATH` selects the browser executable. | Use keyboard navigation in another available reader and record its version and observed behavior. |

**Password-protected inputs.** `inspect_pdf.py` can prompt in an interactive terminal. For automation, pipe one UTF-8 password line from your secret provider into `"$OMNIPDF_PYTHON" scripts/inspect_pdf.py input.pdf --password-stdin`. In PowerShell, invoke the Windows Python interpreter and ensure the pipe uses UTF-8. On POSIX, the helper can also read a password from a separate inherited descriptor with `--password-fd`. A locked result returns partial JSON and exit status 2. Verify signatures separately with pyHanko or Poppler’s `pdfsig`.

## Change an existing PDF

| Operation | Required for this route | Alternative or limitation |
|---|---|---|
| Merge, split, reorder, rotate or encrypt | qpdf CLI. `encrypt_pdf.py` requires Python and qpdf 11.7+ for protected password input. | For page assembly use pypdf or PyMuPDF. Verify surviving fields, destinations, order and labels. For encryption, independently verify permitted and denied opening attempts. |
| Assemble PDFs with all source outlines | Python with pikepdf and qpdf for `merge_outlines.py`. | Supports nested local and URI outlines. Verify document-level features separately. |
| Preview artwork or field placement | PyMuPDF and Pillow for `preview_grid.py`. | The grid uses displayed CropBox coordinates in points. See [stamp placement](stamps.md) and [static forms](authoring-extensions.md#preview-and-fill-a-static-form). |
| Blank pages, crop, A4, n-up, booklet, flatten and local edits | Python with recent PyMuPDF for `page_ops.py` and `edit_pdf.py`, plus qpdf for rewrite eligibility. Flattening requires `Document.bake()`. Ghostscript handles the grayscale conversion. | Proof page geometry, extracted text and flattened appearances. |
| Permanent redaction | Python with recent PyMuPDF, qpdf, Poppler and a reviewed private region map. | `redact_pdf.py` checks output with `verify_pdf.py`. Embedded image content requires independent review. |
| Lossless compression | qpdf with the object JSON v2 schema. PyMuPDF adds an optional full-save candidate. | `compression_candidates.py --keep-version` uses the qpdf version-preserving route. `--timeout-seconds` controls the per-command limit (default 120). |
| Reduce selected photographs | qpdf, Poppler’s `pdfimages`, Python with pikepdf and Pillow. | Try lossless candidates first. A photographic quality tradeoff needs explicit acceptance and a visual check. [Compression guide](compression-and-archive.md#compress-selected-photographs) |
| Apply Bates numbers or stamps | qpdf and Python with pikepdf. Text and Bates marks also use ReportLab. | Repeat one matching-size overlay with qpdf for a simple fixed layout. Proof its position on rotated and cropped pages. |
| Fill and verify AcroForms | `acroform.py` uses pikepdf with `pikepdf.form.ExtendedAppearanceStreamGenerator`. Filling also requires qpdf for rewrite eligibility. | Inspect fields with qpdf or PyMuPDF. Compare saved values, defaults and appearances independently. A dynamic XFA form may require the original application. |
| Create a certificate signature | [The pyHanko CLI](https://docs.pyhanko.eu/en/latest/cli-guide/index.html) (`pyhanko-cli` on PyPI) and an authorized signing identity. Use pyHanko or Poppler’s `pdfsig` for signature checks. | Use the signer’s approved provider when available. Record certificate trust and document integrity separately. |

## Create or convert

| Operation | Tools | Alternative or limitation |
|---|---|---|
| Markdown or native Typst to PDF | Pandoc and Typst for Markdown, or Typst for native sources. Typeset through `scripts/typeset.py`. | Use WeasyPrint for HTML, custom CSS or when the Typst toolchain is unavailable. |
| Publication checks | The selected renderer, qpdf, Poppler's `pdffonts`, `pdftotext` and `pdfinfo`, and PyMuPDF. | Run `doctor.py --route publication` with the renderer's route. Review all page previews and the outstanding checks in the JSON report. |
| Branded Markdown, charts and briefs | The standard publication tools. YAML brand profiles and briefs need PyYAML 6.0 or newer in the Python that runs OmniPDF. | Use JSON with the Python standard library. The standalone CSV chart builder and graph normalizer use the standard library. [Authoring inputs](branded-authoring.md) |
| Optional authoring extensions | MathJax 3.2.2 on Node's module path for WeasyPrint math. Python MCP SDK for stdio. python-docx 1.2 or newer and LibreOffice for Word delivery. PyMuPDF and qpdf for static forms. | Install the dependencies for the selected route. [Extension commands](authoring-extensions.md) |
| HTML or Markdown to PDF | [WeasyPrint](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#installation) with its native text libraries. Pandoc can convert Markdown. | Use a browser print engine with print CSS or an Office exporter. Check fonts, pagination, links and any requested tags. |
| Live page to PDF | Node with Playwright and its Chromium or Chrome for `web_to_pdf.cjs`. | A fresh browser runs print CSS. Authenticated content may require an interactive export. |
| Mathematical publications | Tectonic, or a TeX installation with LuaLaTeX/XeLaTeX, required fonts, packages and bibliography tools. | Select an engine compatible with the venue template. Offline builds need cached packages. Check equations, glyphs and references in the export. |
| Office conversions | LibreOffice’s `soffice` or the native Office editor. The `inspect_office_math.py` helper uses Python’s standard library. | Export original and scratch decks using the intended editor. Retain the native source if the export cannot be verified. |
| Image conversion | `img2pdf` for an ordered sequence. Poppler’s `pdftoppm` renders pages and `pdfimages` extracts embedded images. | PyMuPDF can render pages or extract image objects. Verify order, size and orientation. |
| Create PDF/A-2b | Use the applicable route for WeasyPrint, LibreOffice or OCRmyPDF with its supported backend. Run veraPDF on the final bytes. | Choose the route by source type, preserving the original. [PDF/A-2b recipes](compression-and-archive.md#create-pdfa-2b) |
| Press output and PDF/X | Printer-specified exporter, ICC profile and PDF/X preflight. Use Ghostscript if appropriate to the approved color workflow. | Deliver a geometry proof if useful and state outstanding color, finishing and profile acceptance. |

## Resolve a missing dependency

1. **Check the executable.** On macOS or Linux use `command -v qpdf`. On Windows PowerShell use `Get-Command qpdf`. Run the resolved executable’s help to confirm supported switches. Set `OMNIPDF_QPDF` to an executable name or path when the Python helpers need a specific qpdf installation. App bundles may supply binaries outside PATH, including LibreOffice on macOS.
2. **Check the interpreter.** Run `"$OMNIPDF_PYTHON" -c "import sys, pymupdf; print(sys.executable)"` with the interpreter that will run the helper. Substitute `pikepdf`, `PIL` or `reportlab` for other packages. For Playwright use `node -p "require.resolve('playwright')"` in the same environment as the keyboard check. `NODE_PATH` can point to an existing installation.
3. **Choose a working runtime.** The inspection and lossless compression helpers probe the active interpreter and Python executables on PATH for a usable PyMuPDF import. For a runtime outside PATH, invoke inspection with that interpreter directly or use the compression helper’s `--python` option.
4. **Install the tools your route needs.** Use the project virtual environment’s `bin/python` on macOS and Linux or `Scripts\python.exe` on Windows with `-m pip` for Python packages. Native libraries, executables and OCR language data have platform-specific installers. Check the [quickstart](../README.md#check-the-inspection-workflow) for PowerShell syntax. When using WSL, install the tools and run the entire workflow inside the same Linux distribution. [Microsoft’s WSL setup guide](https://learn.microsoft.com/en-us/windows/wsl/install)

### qpdf and Poppler

- **macOS.** With Homebrew, install `qpdf`, `poppler`, or both. [qpdf formula](https://formulae.brew.sh/formula/qpdf) · [Poppler formula](https://formulae.brew.sh/formula/poppler)
- **Debian and Ubuntu.** Install `qpdf` or `poppler-utils` through APT. See the table above for routes that require specific qpdf features. [Debian qpdf package](https://packages.debian.org/stable/qpdf) · [Debian Poppler utilities package](https://packages.debian.org/stable/poppler-utils)
- **Native Windows.** Install qpdf from its release page and add the directory containing `qpdf.exe` to PATH. For Poppler on x64, MSYS2’s UCRT64 package `mingw-w64-ucrt-x86_64-poppler` includes the CLI utilities. Add the MSYS2 installation’s `ucrt64\bin` directory to PATH for the PowerShell session that runs the helpers. Verify with `qpdf --version` and `pdfinfo -v`. [qpdf releases](https://github.com/qpdf/qpdf/releases) · [MSYS2 Poppler package](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-poppler)

### Optional publishing, OCR and validation tools

- **macOS.** From Homebrew, choose the formulae for the route, for example `brew install ocrmypdf tesseract-lang pandoc typst pango`. For LibreOffice use `brew install --cask libreoffice`. If needed, use `/Applications/LibreOffice.app/Contents/MacOS/soffice` directly. For Python WeasyPrint installations, load the Homebrew native libraries in the current shell using `export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix)/lib"` if WeasyPrint reports a missing Pango library. [Homebrew formulae](https://formulae.brew.sh/) · [WeasyPrint installation](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#installation)
- **Debian and Ubuntu.** For OCR and common converters install the appropriate packages, for example `sudo apt install ocrmypdf tesseract-ocr-eng tesseract-ocr-ita pandoc libreoffice`. For a virtual environment running WeasyPrint, install the platform-specific Pango packages from the upstream instructions. Distribution packages can predate the workflow baseline. Check the version and use upstream binaries or a virtual environment when necessary. [OCRmyPDF installation](https://ocrmypdf.readthedocs.io/en/stable/installation.html) · [Pandoc installation](https://pandoc.org/installing.html) · [Typst installation](https://typst.app/open-source/)
- **Native Windows.** Install a current Pandoc or Typst binary from upstream. The standard LibreOffice executable is under `C:\Program Files\LibreOffice\program\soffice.exe`. For WeasyPrint, follow the upstream MSYS2/Pango instructions and set `WEASYPRINT_DLL_DIRECTORIES` when needed. For OCR install Tesseract, the backend supported by your OCRmyPDF release and language data, or use WSL with the entire OCR operation there. [WeasyPrint on Windows](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#installation) · [OCRmyPDF on Windows](https://ocrmypdf.readthedocs.io/en/stable/installation.html)
- **Python add-ons.** For the release inspection setup install `"$OMNIPDF_PYTHON" -m pip install "PyMuPDF==1.27.1"`. For forms install `"$OMNIPDF_PYTHON" -m pip install "pikepdf>=10.1"`. Add `Pillow` for selective photo compression, `ReportLab` for text stamps, and `pyhanko-cli` for signing as needed. For structured extraction install `opendataloader-pdf` in the same environment as its launcher and run `java -version` with the selected Java executable.
- **Browser.** Use `npm install playwright` in your tooling directory. For HTML capture install Playwright Chromium with `npx playwright install chromium` or use `CHROME_PATH` to select an installed browser. For keyboard link verification choose a Chrome or Chromium build with its native PDF viewer. Set `NODE_PATH` to the absolute `node_modules` directory if Playwright is installed outside OmniPDF's ancestor directories. [Playwright browser installation](https://playwright.dev/docs/browsers)
- **PDF profiles.** Install the standard veraPDF CLI and a Java runtime. Use `JAVA_HOME` to choose a compatible JDK if the default launcher fails. Run `verapdf --version` and then validate the selected profile, for instance `verapdf --flavour ua1 output.pdf`. [veraPDF installer](https://docs.verapdf.org/install/)

### Explicit paths

Run the checker with `--json` to see its resolved interpreter, versions, tool locations and failures. `--python PATH` chooses the interpreter for its package checks. Repeat `--executable NAME=PATH` for executables outside PATH. These flags apply to that doctor invocation. Set a workflow's own overrides before running it, such as `OMNIPDF_QPDF`, `OMNIPDF_PANDOC`, `OMNIPDF_TYPST`, `OMNIPDF_WEASYPRINT`, `OMNIPDF_VERAPDF` or `CHROME_PATH`. For an external tool without an override, add its directory to PATH or run it by full path. The Python helpers' `--help` and the full package's `regression/README.md` document route-specific flags.

```sh
"$OMNIPDF_PYTHON" scripts/doctor.py --route verify --json --executable 'qpdf=/opt/local/bin/qpdf'
"$OMNIPDF_PYTHON" scripts/doctor.py --route inspect --python '/path/to/venv/bin/python' --json
```

On PowerShell, use an executable such as `C:\path\to\venv\Scripts\python.exe` and quote the full `NAME=PATH` argument. A prerequisite check does not exercise document fidelity or conformance. Run an actual job and its verification before relying on that workflow.
