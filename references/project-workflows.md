# Resume a long PDF project

For work spanning sessions, put a state JSON at the project root. Keep the approved brief, brand, manuscripts, working assets and candidate files under that root. The helper records relative paths and SHA-256 fingerprints. It uses the same QA report and review record as the publication workflow.

```sh
"$OMNIPDF_PYTHON" scripts/project_state.py project.json init --manuscript report.md --brief brief.yaml --brand brand.yaml
"$OMNIPDF_PYTHON" scripts/project_state.py project.json note decision "Use the approved observation window."
"$OMNIPDF_PYTHON" scripts/project_state.py project.json attach candidate.pdf candidate.qa.json --previews candidate.qa-pages
"$OMNIPDF_PYTHON" scripts/project_state.py project.json status
```

Record a passing page after examining its preview. Use repeated `--page` options for multiple passing pages. For each manual check, give the exact category shown in the status, its outcome (`pass`, `fail` or `pending`) and an evidence note. Project notes can be recorded as `decision`, `open`, or `resolved`.

```sh
"$OMNIPDF_PYTHON" scripts/project_state.py project.json review --page 1
"$OMNIPDF_PYTHON" scripts/project_state.py project.json review --check "document metadata" pass "Title and credited organization match."
"$OMNIPDF_PYTHON" scripts/project_state.py project.json receipt review.json
```

The receipt command works after all physical pages and manual checks pass for that build. In older projects, record explicit outcomes for manual checks saved as notes. Start a new session with `status`, read the decisions and inspect any remaining pages. For a quick draft, give the PDF a fresh path and record the checks it received.

Add `--input PATH` at initialization for supporting files recorded by the build, such as a local Markdown image, a bibliography, a citation style or chart data. The publication QA report records these fingerprints relative to the manuscript. A native TeX or Typst project's transitive files and assets referenced only in raw HTML require separate review.

When a supporting file, brief, brand or source register changes, run `reopen "Reason for the accepted change"`, regenerate the PDF and QA with the approved inputs, and attach the matching build. The new review starts with all pages pending. Builds created before 1.7.1 with supporting files require a new QA report from a rebuild.

## Optional source register

Create a JSON with `schema: 1`, a `sources` array and a `claims` array. Use the same project-relative root for local source locations.

```json
{
  "schema": 1,
  "sources": [
    {
      "id": "pilot-ledger",
      "location": "https://example.org/pilot-ledger",
      "version": "2026-12-04",
      "consultation": "relevant-excerpt"
    }
  ],
  "claims": [
    {
      "id": "window-total",
      "section": "Results",
      "text": "The pilot included 18 observations.",
      "evidence": [{"source": "pilot-ledger", "locator": "Register, summary row"}]
    }
  ]
}
```

Use a local file with its `sha256` for byte verification. `consultation` is one of `full-text`, `relevant-excerpt`, `abstract-only` or `unread`. For an unresolved claim use an empty evidence array. The checker identifies unresolved claims, missing sources, changed local files and limited consultation. Inspect the passages to decide whether they support the statements. Attach the ledger to project state with `init --sources sources.json`. The project becomes stale when a local source changes or goes missing, and receipt generation is blocked until the evidence is restored or a matching new build is reviewed.

```sh
"$OMNIPDF_PYTHON" scripts/source_register.py sources.json
"$OMNIPDF_PYTHON" scripts/editorial_review.py report.md --revision revised.md --sources sources.json
```

Use editorial review only when requested. It provides clarity, terminology and redundancy prompts, traces unsupported claims in the register, and compares the occurrences of protected numbers, dates and references. Review changes in context before accepting them. Keep unconfirmed values unresolved.

[Branded authoring and briefs](branded-authoring.md) · [Verify delivery](delivery.md)
