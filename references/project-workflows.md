# Resume a long PDF project

For work spanning sessions, put a state JSON at the project root. Keep the approved brief, brand, manuscripts, working assets and candidate files under that root. The helper records relative paths and SHA-256 fingerprints. It uses the same QA report and review record as the publication workflow.

```sh
python3 scripts/project_state.py project.json init --manuscript report.md --brief brief.yaml --brand brand.yaml
python3 scripts/project_state.py project.json note decision "Use the approved observation window."
python3 scripts/project_state.py project.json attach candidate.pdf candidate.qa.json --previews candidate.qa-pages
python3 scripts/project_state.py project.json status
```

Record a page after actually examining its preview. Use repeated `--page` options for multiple inspected pages. Record the results of checks by their exact categories as shown in the status. Notes can be recorded as `decision`, `open`, or `resolved`.

```sh
python3 scripts/project_state.py project.json review --page 1
python3 scripts/project_state.py project.json review --check "document metadata" "Title and credited organization match."
python3 scripts/project_state.py project.json receipt review.json
```

The receipt command works after all physical pages and manual checks are recorded for that build. Changed bytes are flagged. An attached new candidate clears the prior review. If the brief, brand or sources intentionally change, use `reopen "Reason for the accepted change"` before attaching the new build. Add `--input PATH` at initialization for supporting images, bibliography or chapter files that should be tracked. A new session should start with `status`, read the pending decisions and check the remaining pages against the latest candidate. For a requested quick draft, give the draft a fresh path and describe what checks it received.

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

Use a local file with its `sha256` for byte verification. `consultation` is one of `full-text`, `relevant-excerpt`, `abstract-only` or `unread`. For an unresolved claim use an empty evidence array. The checker identifies unresolved claims, missing sources, changed local files and limited consultation. Inspect the passages to decide whether they support the statements. Attach the ledger to project state with `init --sources sources.json`.

```sh
python3 scripts/source_register.py sources.json
python3 scripts/editorial_review.py report.md --revision revised.md --sources sources.json
```

Use editorial review only when requested. It provides clarity, terminology and redundancy prompts, traces unsupported claims in the register, and compares the occurrences of protected numbers, dates and references. Review changes in context before accepting them. Keep unconfirmed values unresolved.

[Branded authoring and briefs](branded-authoring.md) · [Verify delivery](delivery.md)
