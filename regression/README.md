# OmniPDF regression kit · corpus v2

Run the complete kit from the directory containing `SKILL.md`:

```sh
python3 regression/suite.py --json
```

Use the standard interpreter mode for regression runs. The suite rejects Python optimization flags that disable assertion checks.

Select individual groups with repeated `--group` flags. For example, `python3 regression/suite.py --group live --group specialist` runs the conversion and specialist checks and prints a readable report.

## Portable smoke test

Use Python 3.12 to match the CI matrix on macOS, Linux and Windows. From the skill directory, run the following commands with the same interpreter for installation and testing. Use `python3` if your installation uses that executable name.

```sh
python -m pip install -r regression/requirements-smoke.txt
python regression/suite.py --group smoke --json
```

The test creates a two-page PDF, edits a separate copy, invokes OmniPDF's `inspect_pdf.py` on both files and uses pypdf to verify their exact text and page order. It also checks media boxes, selective rotation, preservation of the original bytes and UTF-8 output. It runs in a temporary directory with spaces and accented characters in the path. The smoke group needs no native PDF CLI or desktop application. With qpdf on PATH, run `python regression/suite.py --group qpdf-smoke --group incremental --json` to exercise native page assembly, rotation and the signed-input rewrite guard.

## Full suite

| Group | What the tests exercise |
| --- | --- |
| smoke | Portable PDF creation, editing, inspection and independent extraction |
| doctor | Dependency versions, overrides and unavailable tool diagnostics |
| qpdf-smoke | Native qpdf reordering, selective rotation and validation with independent checks |
| typst-smoke | Native Typst article compilation, embedded math font and independent PDF checks |
| typeset-profiles | Real Markdown conversion, source preservation, page and column geometry, citations, math, links and tags for the executable genre profiles. Requires PyMuPDF, Pandoc, Typst and WeasyPrint. |
| authoring-integrity | Raw HTML routing, nested contents, profile-aware equation diagnostics and successful and rejected publication builds. |
| table-fidelity | Source and PDF table shape, row order, per-column values and cell-level defects, including a 12-column table. |
| native-publication | Native HTML inventory and publication checks, including dependency version diagnostics. |
| table-exports | Verified table extraction into CSV, Markdown, DOCX and XLSX, including multipage cases. |
| branded-authoring | Both renderers, brand precedence, figure alternatives, original chart data hashes, brief requirements and revision preservation. Requires PyYAML for the YAML fixtures. |
| authoring-extensions | Project recovery, source and editorial checks, static forms, chart and diagram geometry, MathJax, Word editing and MCP stdio. Set `NODE_PATH` to an installed MathJax module directory. See the [extension commands](../references/authoring-extensions.md) for per-route dependencies. |
| long-documents | A multipage report, anonymous LaTeX paper and multilingual thesis with revisions, publication checks and independent content oracles. |
| delivery | A blocked draft, repaired PDF, verified review receipt and negative controls for stale artifacts. |
| general | Report creation, page operations, compression, OCR text and appearance, editing and redaction controls |
| incremental | Signature detection across appended revisions, embedded PDFs and linearized files |
| specialist | Forms, signatures, encryption, structured extraction, PDF/A, PDF/UA and keyboard links; see the [specialist suite](specialist/README.md) |
| live | Actual OCRmyPDF/Tesseract conversion from a raster-only two-page PDF, local OpenDataLoader Markdown/JSON extraction and a cached LaTeX build. The oracles check OCR text and rendered pixels, table row contents and page provenance, and typeset mathematics and cross-references. Each also rejects a deliberately defective output. |
| inventory | Resource-bounded inspection and inventory warnings |
| tagged | Standard and custom tag roles, structure IDs and repair behavior |
| stamps | Visible placement and page geometry for stamps and numbering |
| verifiers | Structural, textual and visual acceptance checks with defective PDFs |
| publication | End-to-end publication workflows, from generation through independent inspection |
| operations | Page operations, outlines, review marks, redaction and local HTML capture |
| layout | Page geometry, text flow, fonts and navigation with defective controls |

The combined JSON contains `counts` with integer `pass`, `fail`, `skip` and `total` fields and a `results` array with `group`, `name`, `status` and `detail` for every check. Exit 0 means every check passed, 1 means at least one failed, and 2 means prerequisites prevented full coverage and all executed checks passed. An invalid child report or a crashed runner produces a failure.

Run the [two-session behavior trial](behavior/README.md) separately with an authenticated Codex CLI. Its checks are scored on the produced artifacts.

Place the tools required by each group on `PATH`. Use `--python` for optional Python libraries and `--pyhanko` for a separate signing environment. Use `--validator` for veraPDF, `--node-path` for Playwright, `--opendataloader` for its CLI and `--tex` for a TeX executable. Tectonic uses its local package cache. The [dependency guide](../references/dependencies.md) and `suite.py --help` list the remaining prerequisites and overrides. Each group's original entry point can also run independently.

## General and incremental fixtures

The Python and qpdf incremental checks exercise an unsigned PDF with two appended revisions, a signature present only in an earlier revision, an unsigned PDF with an uncompressed PDF attachment, and unsigned and signed linearized PDFs.

The runner writes only to a new temporary directory. It uses synthetic inputs and checks the SHA-256 digests in [fixtures-v2.json](fixtures-v2.json). Investigate a digest mismatch before updating the manifest.

## General checks

- **Live workflows** build an A4 report with Pandoc and WeasyPrint, merge and split pages with qpdf, and verify that the compression helper finds a smaller PDF while preserving the original fixture's legacy catalog `/Info` and permanent ID. A separate compression fixture uses the standard trailer `/Info` dictionary and a catalog XMP stream. The comparison resolves Info dictionary references and checks the decoded XMP packet bytes and first trailer ID.
- **Reference artifacts** verify an OCR facsimile, a copy-ordered edit and a permanent redaction from earlier executions. A facsimile with a faint raster difference exercises the rendering tolerance.
- **Negative controls** must fail for their stated defect. These include the duplicated heading, joined OCR identifier, erased visible glyph with its searchable text retained, out-of-order word, independent loss of each metadata location or permanent ID, retained attachment, complete raster identifier, partially retained raster identifier at its upper edge, and omitted merge.
- **Rendering checks** use Poppler at 120 dpi. Compression requires identical rasters. Searchable facsimiles require equal raster dimensions. For each 32 × 32 pixel tile the mean of per-pixel maximum RGB channel differences must be at most 2 levels on a 0–255 scale. At most 1% of a tile's pixels, rounded down with a minimum allowance of one pixel, can differ by more than 12 levels. Text checks separately verify the headers, identifier and exact result. Redaction uses the original identifier's text bounds, rounded outward at 72 dpi, and expects a solid cleared area on this synthetic fixture.

The checks cover the bundled fixtures. Certification of arbitrary PDFs, PDF/A, PDF/UA, signatures and viewer interoperability requires separate validation.

The general group’s tool set is Poppler (`pdfinfo`, `pdffonts`, `pdftotext`, `pdftoppm`), qpdf, Pandoc and WeasyPrint with its native libraries. PyMuPDF is optional for generating an additional compression candidate. An installed program that crashes is a failure and includes diagnostics. A missing executable skips only affected checks. Insufficient compression to meet 700 bytes is reported separately from the verified lossless reduction.

## Independent runs

Run `python3 regression/long_documents.py --output-dir long-document-proof` to retain the sources, chart assets, six PDFs, reports and page proofs. The directory must be fresh. The three pairs test a longer observation register, added held-out observations in a LaTeX preprint, and revised thesis headings and interview evidence. Each evidence JSON records the page counts, font and layout result, independent checks, source and PDF hashes and elapsed build time. The review state stays pending.

For an agent's complete delivery exercise, give it the [brief](delivery-fixture/brief.md), [manuscript](delivery-fixture/manuscript.md) and [draft stylesheet](delivery-fixture/draft.css). The maintenance test uses synthetic attestations to exercise negative controls. A real review requires inspecting the pages and comparing the content to the approved source. [Delivery guide](../references/delivery.md)

The [independent executor brief](executor/README.md) contains additional tasks that an agent must complete using the skill. The [activation probes](activation/README.md) measure whether an agent selects OmniPDF among neighboring skills. Run these evaluations separately when testing agent behavior or changing the skill description.


Copy `inputs/` and `brief.txt` into a fresh case directory, such as `$HOME/omnipdf-case`. Give the executor that directory, the brief and OmniPDF while withholding the runner and answer fixtures. Each run produces ten files for six user requests. Evaluate that case with the command below.

```sh
python3 regression/suite.py --outputs "$HOME/omnipdf-case" --json
```

The inspector only reads the case and uses the kit's canonical inputs. Use byte-identical inputs across executors. Valid lossless PDFs can have different sizes, so compare those measurements separately.

Exit status is **0** for a complete pass, **1** for any failure (including a missing requested output), and **2** when one or more checks were skipped with no failures. Use `--json` for machine-readable check names, outcomes and reasons. A pass of the built-in controls on its own does not show that an agent followed the current skill.

## Platform verification and comparisons

The [Linux 1.2.0 run](evidence/linux-1.2.0.json) records the Alpine aarch64 and Ubuntu 24.04 aarch64 results, including the gallery rebuilt with native PDF tools. The [Windows 1.3.0 run](evidence/windows-1.3.0.json) passed all 64 checks and also passed the stamp group with the earlier Poppler 26.09 build.

The [GitHub Actions workflow](../.github/workflows/portable-smoke.yml) installs checksum-pinned Windows builds of qpdf, Typst and Poppler. Its Windows groups cover page operations and incremental updates, scientific article compilation, inventory including encrypted PDFs, tag roles and table headers, structural and visual acceptance checks, stamps and photo compression, and layout. The job fails if a selected group reports a skipped check. Live OCR and structured extraction, specialist validation, browser capture, the end-to-end report and publication workflows, and the gallery rebuild require separate Windows verification.

The [artifact benchmark](../references/benchmark.md) contains its fixture provenance and reproduction commands. Its model-based comparison runs separately from the deterministic regression suite.

## Document fidelity checks

Run `python3 regression/document_fidelity.py` from the full checkout with the Linux regression dependencies, Pandoc, Typst, WeasyPrint, qpdf and Poppler on the path. These eight standalone checks generate temporary samples covering study guide footers, charts, forms, outline merges, monochrome slides and hidden DOCX table text.

## Build the release archives

From the complete source directory, pass the version declared in `SKILL.md` and an output directory.

```sh
version="$(python3 -c 'from pathlib import Path; print(next(line.split(chr(34))[1] for line in Path("SKILL.md").read_text().splitlines() if line.startswith("  version:")))')"
python3 regression/build_release.py --version "$version" --output-dir ./dist
(cd ./dist && sha256sum --check SHA256SUMS)
```

The runtime ZIP installs the skill and examples. The full ZIP includes the runtime and this regression kit. The kit ZIP adds the fixtures, checks and CI workflow when extracted into the same parent directory as the runtime ZIP. Every archive uses `omnipdf/` as its top-level directory.

Build the verification bundle from the same source directory, after the suite has recorded at least one full run. Pass every evidence record you want to publish and, when veraPDF is available, its executable so the PDF/UA-1 example is included.

```sh
python3 regression/build_verification.py --version "$version" --output-dir ./dist \
  --evidence macos=regression/evidence/macos-1.8.1.json \
  --evidence isolated=regression/evidence/isolated-1.8.1.json \
  --validator /path/to/verapdf --sums ./dist/SHA256SUMS
```

The bundle holds the evidence records, a `README.md` index and one folder per example under `examples/`: a verified CSV-backed table, a changed cell that stops publication, a whole table added to the PDF, a non-ASCII link, a spanning header, a printable annotation over prose, an XLSX export with its readback, and a retained PDF/UA-1 verdict. The builder runs the shipped scripts for every example and reads the result back, so an example that stops demonstrating its claim aborts the build instead of shipping. `MANIFEST.sha256` lists every member.

The build checks relative Markdown file links, rejects symlinks and obvious local-machine paths, and checks published binary assets against recorded digests. Review new public files before adding them to `release-files.json` or `fixtures-v2.json`. The ZIP writer fixes the member order, metadata and storage method so the same source bytes produce the same checksums.

Use a fresh release version for changed archive bytes. Keep each published archive and checksum paired with its release commit.

Version 1.3.1 includes [macOS](evidence/macos-1.3.1.json), [Ubuntu](evidence/linux-1.3.1.json) and [Windows](evidence/windows-1.3.1.json) results. The [Ubuntu 1.3.0 results](evidence/linux-1.3.0.json) were reconstructed from the release commit’s CI log.

Version 1.3.2 includes [macOS](evidence/macos-1.3.2.json), [Ubuntu](evidence/linux-1.3.2.json) and [Windows](evidence/windows-1.3.2.json) results, plus the [30-trial OCR and redaction study](../references/benchmark.md#repeated-multilingual-ocr-and-redaction).
