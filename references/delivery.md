# Verify a reviewed PDF at delivery

Build the candidate with [publication checks](typeset-profiles.md#generate-with-publication-checks). Keep its QA JSON and page PNGs. When a check fails, use the findings and previews to locate the problem, then render the correction to a fresh PDF path. Review the final candidate and the previews from that same build.

The QA JSON gives each preview a physical page number, filename and SHA-256. After actually inspecting the pages and checking deferred content against the source, make a review record. Use the candidate hash and the matching preview hash for every page. Record an explicit `outcome` (`pass`, `fail` or `pending`) and an evidence `note` for every category in `checks.source_anchors.manual_review`. For a native source with no automatic source inventory, record the comparison under `native source fidelity`.

```json
{
  "schema": 1,
  "candidate_sha256": "<candidate_sha256 from the QA report>",
  "pages": [
    {
      "page": 1,
      "preview_sha256": "<hash of page 1 from the QA report>",
      "outcome": "pass"
    }
  ],
  "manual_review": {
    "document metadata": {
      "outcome": "pass",
      "note": "The title and author match the supplied manuscript."
    }
  }
}
```

Include each physical page exactly once. Use `outcome: "pass"` after verifying the page. A changed or unresolved page needs a correction and a new review. The one-page example shows a single manual category. Use the actual categories in your report, including metadata, captions, notes, charts or formulas where applicable.

```sh
"$OMNIPDF_PYTHON" scripts/check_delivery.py final.pdf final.qa.json --review review.json
```

The command returns a JSON receipt with hashes for the PDF, QA report and review record. A stale report, different PDF, changed preview, unreviewed page or manual check without a documented pass blocks delivery. Review any category saved in the older note-only format and record its current outcome. If you have moved the previews, pass their current directory with `--preview-dir`. Treat the review record as the reviewer's attestation. The command verifies its connection to the corresponding artifacts.
