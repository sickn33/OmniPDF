# Verify final PDF bytes

Use `"$OMNIPDF_PYTHON" scripts/verify_pdf.py` from the skill directory. It reads local files and writes a JSON report to stdout. Exit 0 means the selected machine checks passed. Exit 1 means a difference or leak was detected. Exit 2 means a check was incomplete or a listed feature requires separate review. The dependency set is qpdf with JSON v2 and Poppler with its command-line tools. Use the same rendering environment for both inputs.

## Compare page appearance

```sh
"$OMNIPDF_PYTHON" scripts/verify_pdf.py visual before.pdf after.pdf --dpi 144
"$OMNIPDF_PYTHON" scripts/verify_pdf.py visual before.pdf after.pdf --dpi 144 --diff-dir work/diff-images
```

The exact default matches identical visible CropBox renders in page order, then compares unmatched runs between those anchors in physical sequence. Insertion and deletion leave matching suffix pages aligned. Identical repeated pages can have ambiguous correspondences. Changed pages include both physical page numbers, a separate size-change indicator, and counts and bounds of affected 32 × 32 pixel tiles measured from the top left. A missing side has a null page number. `shifted_pages` records identical pages whose physical numbers changed.

Add `--tolerant` for a facsimile where small antialiasing or raster differences are acceptable. A tile passes when its mean maximum-channel difference is at most 2 on a 0–255 scale and at most 1% of its pixels (rounded down, minimum one pixel) exceed 12. The report still counts unequal pixels. Use the exact default for fine detail such as decimal points, line art and signatures, and check critical text separately. Screen resolution, overprint, color separations and alternate viewer behavior require their own proofs.

With Pillow installed, `--diff-dir` writes a PNG for each changed physical page to a new directory. Unequal pixels are highlighted in pink on a grayscale view at the chosen resolution. Areas present in one render, including added or removed pages, are tinted throughout. The PNGs show every unequal pixel even in tolerant mode, while the JSON records which changes exceed the tolerance. Keep the rendered comparisons local when they contain private content.

## Compare selectable text

```sh
"$OMNIPDF_PYTHON" scripts/verify_pdf.py text before.pdf after.pdf
"$OMNIPDF_PYTHON" scripts/verify_pdf.py text before.pdf after.pdf --diff-file work/changes.diff
```

The comparison matches identical extracted page text in order and reports additions, removals and changed pages. It includes layout whitespace. Use `--raw` for PDF stream order. The JSON reports both physical page numbers and the status. An explicit `--diff-file` writes a UTF-8 unified diff with extracted content, surrounding context and the aligned page numbers. Keep that file private when appropriate. For image-only pages, use the visual comparison and independently reviewed OCR if text also needs checking.

## Check a lossless compression candidate

```sh
"$OMNIPDF_PYTHON" scripts/verify_pdf.py compression source.pdf candidate.pdf --max-bytes 10000000
```

The byte limit is optional. The report measures the size change, renders every MediaBox at the selected DPI and checks page count, rotations, all five page boxes, extracted text in two orders, font inventory, catalog keys, standard trailer Info, any legacy catalog Info, decoded XMP packet bytes, the permanent trailer ID and named attachment payloads. Object numbers may change. The second ID may change legitimately.

The report lists features needing a separate behavior check, including links, annotations, editable fields, outlines, optional content and tagged structure. Complete those tests before releasing a candidate. Compare a lossy candidate with the visual command, verify intended image resolution and text extraction, then inspect the densest content at its final physical size. For submissions run the destination’s profile validator on the exact bytes being delivered.

## Verify a proposed redacted release

Prepare a private UTF-8 JSON specification. Supply literal sensitive values and the complete reviewed region list. Region numbers are physical pages starting at 1. Coordinates are points measured from the **top left of the rotated visible CropBox** in the final PDF. Use an independently verified fill color. For example, on a synthetic document:

```json
{"targets":["PRIVATE-042"],"regions":[{"page":1,"rect":[137,85,264,105],"fill":"#000000"}]}
```

```sh
"$OMNIPDF_PYTHON" scripts/verify_pdf.py redaction public.pdf --spec - < private-spec.json
```

1. Check all intended occurrences and the corresponding visible page positions against the source before preparing the specification. Coordinates refer to rendered pages, which may differ from unrotated editing coordinates. Check adjacent words, marks and page identity independently.
2. The helper searches raw bytes, qpdf object strings and metadata, unpacked object streams and extracted text, and decoded embedded-file payloads. Literal matching includes UTF-8 (covering ASCII), UTF-16LE and UTF-16BE, and their compact hex forms. Text extraction is also checked with collapsed whitespace. Reports identify targets by number. Do not copy the specification, extracts or verification workspace into the delivery folder.
3. Every target region must have its approved uniform fill throughout, with bounds rounded outward at the selected DPI (default 72). Check at a higher DPI where a small glyph or narrow mark matters. For a patterned replacement or content reflow, review the actual replacement visually using a purpose-built comparison. A uniform cover alone can conceal intact material underneath.
4. Each attachment requires review. To retain an authorized attachment, inspect its exact extracted bytes in the original format (including nested documents or archives), then include its lowercase SHA-256 in `reviewed_attachment_sha256`. Payload matches are still rejected. Remove unwanted attachments before release.
5. The helper requests further inspection for embedded images and revision history. Extract all original images and verify them separately, using local OCR and visual inspection where needed. Examine hidden layers, outlined text, masks, cropped/off-page marks, thumbnails and earlier revisions as applicable. Spellings, reversed text, unsupported encodings and formatted content can elude a literal search. Use a fresh full rewrite and rerun checks on the final file. A clean report covers the supplied terms, inspected channels and specified regions only.

## Completion verdicts and evidence

Quote the exact verdict string and supporting counts from the QA JSON (`scripts/typeset.py --quality publication`) or delivery receipt (`scripts/check_delivery.py`) rather than summarizing from memory. For tables, quote `rows_observed` against `rows_expected`, `rows_verified` (and `rows_partially_verified` if nonzero), and the `last_column` match (plus `key_column` when requested). Also quote `checks.source_anchors.table_inventory`: `expected` counts the tables the source declares, `observed` the tables found in the PDF, `compared` the pairs actually checked, and `missing`, `unmatched` and `unverified` the remainder. A table the source does not contain appears as `unmatched`, never as silently absent. When the PDF/UA-1 check ran, quote `checks.pdf_ua_1.profile` and `checks.pdf_ua_1.validator` with the digest of the retained `report.file`.

On the publication QA report, `ready-for-visual-review` means every check recorded in the report (`pdf_structure`, `page_count`, `pdf_ua_1`, `layout`, `source_anchors`, `charts`, `math_svg`, `brief`) returned neither `fail` nor `inconclusive`; it permits a completion claim only after visual review and any open `manual_review` items are resolved, and never substitutes for `verified-delivery` when a delivery receipt is required. `checks-failed` means at least one check returned `fail` or `inconclusive`; it blocks publication and never permits a completion claim.

In `checks.source_anchors.status`, `partial` means some anchors passed while `checks.source_anchors.manual_review` still holds open items; `manual-review` means no automatic source inventory was verified and human inspection is required; `not-applicable` means the source had no automatic anchors or manual-review categories to check. None of `partial`, `manual-review`, or `not-applicable` permits a completion claim on its own: `partial` and `manual-review` block completion until every listed category is checked and disclosed, and `not-applicable` leaves completion dependent on the remaining checks and visual review.

`verified-delivery` is the `status` returned by `scripts/check_delivery.py` when the PDF, a `ready-for-visual-review` QA report, matching page previews, and passing `manual_review` outcomes all match by SHA-256. It permits a completion claim for a reviewed delivery when paired with the quoted report counts and any remaining caveats.
