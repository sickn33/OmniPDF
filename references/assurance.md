# Forms, signatures, redaction and conformance

## Forms

Run the local helper with a Python environment containing `pikepdf.form`. Inspection prints current values, which may contain personal data. Keep its output local.

```sh
"$OMNIPDF_PYTHON" scripts/acroform.py inspect source.pdf
"$OMNIPDF_PYTHON" scripts/acroform.py fill source.pdf filled.pdf --values values.json
```

Supply a JSON object such as `{"Name":"Ada Riva","Section":"S","Session":"Evening"}`, using fully qualified field names from inspection. Use `--values -` to read directly from a protected pipe. The helper keeps fields editable and preserves reset defaults. It supports Western text, single-select combo boxes with listed export strings, ordinary checkboxes (JSON booleans) and radio groups (one named on-state). Use the native authoring application for XFA, calculated fields or scripts, specialized text, complex fonts, multi-select lists or other unsupported controls.

1. Inspect field names, types, choice values, parent/child relationships, required flags and any XFA. Resolve orphan widgets and duplicate names. A dynamic XFA form may need its native application.
2. For a custom implementation, clone the document with pypdf or update the widgets with PyMuPDF. Set the supplied current values and regenerate their appearances. Preserve original reset defaults (`/DV`) and editability unless the request changes them.
3. For paired choice options, save the export string in `/V`, reconcile the selected index `/I` if present, and render the display label. For a radio group, set its parent to the selected PDF name. Verify the selected child's `/AS` exists in its normal appearances and other children are off in an ordinary single-selection group.
4. Reopen with `qpdf --json --json-key=acroform --json-key=qpdf filled.pdf`. Check the **type**, value, parent and child states. Inspect a second viewer’s rendered appearance, including long entries.

| Example | Required qpdf JSON value | Defect that can look correct on screen |
|---|---|---|
| Combo displaying South with export string S | `"u:S"` | `"/S"` is a PDF name |
| Radio with Evening selected | `"/Evening"` | `"u:/Evening"` is a string; also check for conflicting child values |

For a static form, map visible boxes to page coordinates, overlay entries and recheck all marks. For a new form, provide meaningful field names, tooltips, visible labels, logical tab order and sufficiently large interactive areas.

## Keyboard and reader checks

1. Use a dedicated test session, preferably the recipient's reader when known. Enabling a screen reader on the user’s desktop requires their explicit request for that action. Use an isolated headless reader for unattended tests.
2. For an HTTP(S) link, run `node scripts/check_keyboard_link.cjs file.pdf expected-URL [tab-count]`. It requires Playwright and a Chromium PDF viewer. Choose the tab count for the document. Check the exact navigation request offline. Investigate timeouts using the reader version and focus order.
3. For a checkbox, reach it with Tab, inspect its accessible name, role and state, and press Space to toggle it. For a table, check whether the reader exposes and navigates its headers and cells.
4. Report the viewer/version and distinguish keyboard activation, accessibility-tree inspection, profile validation and speech. Mark speech untested when you have only structural or keyboard evidence. If one viewer omits a label, test another available viewer and describe the observed behavior.
5. Where a user needs an alternate channel, a companion HTML form with associated labels can be tested independently. Verify any required save or submit behavior before delivery.

## Signatures

1. Use [signature-image placement](stamps.md) for a visible mark. An empty field reserves a place for signing. A certificate signature permits cryptographic verification.
2. For a certificate signature, identify the authorized signer and field. Inspect previous signatures and certification permissions, finish content edits, and use the signer-controlled key or provider.
3. For local PKCS#12, check `pyhanko sign addsig --help` and `pyhanko sign addsig pkcs12 --help`. For an existing field, one route is `pyhanko sign addsig --field Signature1 pkcs12 final.pdf signed.pdf signer.p12`. Use a secure passphrase prompt or provider. Keep private keys outside deliverables.
4. Verify the signer, field, signed revision, coverage and permitted modifications with `pdfsig signed.pdf` or `pyhanko sign validate --pretty-print signed.pdf`. Report integrity, trust, revocation and trusted time separately. A timestamp or long-term validation profile requires the appropriate trust material or service.

## Password protection

1. For password-required opening, run `"$OMNIPDF_PYTHON" scripts/encrypt_pdf.py input.pdf protected.pdf` in a terminal. Enter distinct strong opening and owner passwords at the hidden prompts. This workflow uses qpdf 11.7+ and AES-256. Reader permissions are a separate policy.
2. For unattended operation, pipe a trusted secret provider into `"$OMNIPDF_PYTHON" scripts/encrypt_pdf.py input.pdf protected.pdf --passwords-stdin`. The provider must emit one UTF-8 JSON object with string keys `opening` and `owner`. Both values must be nonempty and at most 127 UTF-8 bytes, without newline, carriage return or NUL. Keep passwords out of command arguments, shell history, chat, logs and deliverables. If a secure input channel is unavailable, have the user enter them locally.
3. The helper checks password-required opening, both credential roles, AES-256 and PDF syntax before publishing a fresh file. Verify requested reader permissions separately. For authorized decryption, pass the supplied password via qpdf's `--password-file` using a protected file or stdin, and write a separate output.

## Permanent redaction

1. Identify every target occurrence, including scanned text, rotated pages, repeated headers and image content. Review a proposed region map on rendered pages locally. Resolve ambiguous occurrences before removing content.
2. In PyMuPDF, place redaction annotations using verified unrotated page coordinates. Apply them using explicit text, intersecting vector and overlapping image policies supported by the installed version. Inspect marks that cross neighbouring glyphs or diagrams. For repeated image objects inspect other uses as well.
3. Save as a **fresh full rewrite** with garbage collection (e.g. garbage=4, deflate=True). Inspect and sanitize relevant metadata/XMP, annotations, form values, layers, embedded files, thumbnails, bookmarks and OCR text. Keep the source, review maps and temporary extracts outside the delivery directory.
4. Verify each marked region visually and independently extract/search text and images, including OCR on the released pixels where applicable. Inspect reachable objects and embedded content for alternate representations. An absent literal string is only one check. For uncertain complex files, consider rebuilding from reviewed, irreversibly redacted page pixels, stripping ancillary content and adding fresh OCR only from those sanitized pixels. Explain the loss of vectors, tags, links or fields when choosing this route. Deliver only after checking residual content and adjacent material.

### Apply a reviewed map

Use PyMuPDF with explicit image and line-art redaction policies, plus the qpdf and Poppler tools required by [verification](verification.md#verify-a-proposed-redacted-release). The helper takes the same private JSON spec as the verifier. Regions use physical one-based pages and coordinates in points on the rotated, visible CropBox. Supply reviewed opaque black or white fills. Keep the spec local, and resolve any pre-existing redaction annotations before running the helper.

```sh
"$OMNIPDF_PYTHON" scripts/redact_pdf.py private.pdf release-candidate.pdf --spec /private/regions.json
```

The helper copies page content into a fresh document, applies the mapped removals, scrubs it, performs a full rewrite and calls the independent verifier before creating the destination. It omits original annotations, links, widgets, outlines, signatures and document-level metadata and attachments. Inspect the changed page and adjacent material, along with any tags, page labels or other features required by the recipient.

Exit 0 records a clean automated result for the supplied identifiers and regions. Exit 1 indicates differences and leaves the destination uncreated. Exit 2 indicates an incomplete check or independent review requirement. When the automated checks find no difference but flag embedded-image review, use `--keep-review-candidate` and a private output path to retain that candidate while still returning 2. Inspect extracted images and OCR all relevant pixels, including repeated uses of source images, before release. If file structure or repeated content makes sanitation uncertain, rebuild from independently reviewed sanitized pixels and create fresh OCR from those pixels only.

## Archival, accessible and press output

| Requested outcome | Build | Acceptance |
|---|---|---|
| PDF/A | Confirm exact archival part and conformance level. Use an exporter for that profile, embed permitted fonts, color/output intent and matching metadata; check attachment rules. PDF/A disallows encryption. | Run veraPDF with the requested profile on the final bytes. Inspect failures, correct at source, and rerun. Record the version/profile/result. |
| Accessible PDF or PDF/UA | Author semantic headings, lists, tagged tables with associated headers, meaningful alt text, artifacted running furniture, title and language, logical reading and tab order. Preserve tags through export. | Validate the requested UA profile plus human checks: screen-reader reading order, meaningful alt text, table relationships, keyboard traversal and link purpose. [veraPDF validation scope](https://docs.verapdf.org/validation/) |
| PDF/X or press-ready | Request printer's exact PDF/X variant, trim, bleed, output ICC profile and finishing instructions. Use the native DTP exporter and printer-approved conversion settings. | Run profile-specific preflight; inspect TrimBox/BleedBox, font embedding, spot colors, overprint, image resolution at placed size and separations. Verify a proof at trim size. |

## PDF/UA-1 release checks

1. **Export from semantic source.** Preserve document language, title, headings, table captions, meaningful alt text and link labels. For HTML, use `weasyprint --pdf-variant pdf/ua-1 source.html candidate.pdf` when supported. For a library-loading failure, see [dependencies](dependencies.md).
2. **Check the roles and document metadata.** For a first-level heading and captioned table, run `"$OMNIPDF_PYTHON" scripts/check_tag_roles.py final.pdf --document --require H1 --require Table/Caption`. The document check requires a catalog language, a title in Info or XMP, and nonempty Alt or ActualText for each reachable Figure. Review the *meaning* of those values against the source. Custom roles are resolved through the role map.
3. **Trace data cells to their headers.** Run `"$OMNIPDF_PYTHON" scripts/check_structure_ids.py final.pdf --show-headers` with pikepdf. It checks indexed IDs, resolves each TD's explicit header references to THs in the same table, and checks straightforward forward row/column scopes, including spans. Inspect complex, irregular and subdivided tables in the intended reader. [PDF Association, Tagged PDF Best Practice Guide](https://pdfa.org/download-area/publications/Tagged-PDF-Best-Practice-Guide.pdf)
4. **Verify the intended relationships.** For the first table with two column headings in row 1 and values in row 2, add `--expect-header 1:2:1=1:1 --expect-header 1:2:2=1:2`. These one-based coordinates compare the complete set of header cells for each specified TD with the source. Repeat the flag when a cell has multiple headers. A valid ID can still refer to the wrong column.
5. **Repair from evidence.** For a fresh unsigned, unencrypted export with existing unique IDs and a missing index, `"$OMNIPDF_PYTHON" scripts/check_structure_ids.py candidate.pdf --write-indexed-copy final.pdf` creates a new copy for up to 64 IDs. The new path uses the source's read/write permissions subject to the process umask. Correct wrong roles or header associations in the source or tagging step, then export again.
6. **Test and validate the final bytes.** Verify that the link annotation belongs to its structure element. Run the [keyboard and reader checks](#keyboard-and-reader-checks), repeat the role and ID checks after any repair, and run veraPDF with the exact UA profile. Report human checks separately from the machine result.

## Press proof

For a cover, render the original to determine whether artwork already extends beyond the requested trim. Where it does, set the boxes on the existing artwork without scaling it. Inspect all four bleed strips on the rendered proof; white margins on an originally full-bleed colored cover are a production defect.

If validation tooling or trust material is unavailable, state which property remains unverified. A valid PDF syntax check, a metadata declaration, or a visually successful render cannot establish profile conformance.

For a static form that has no AcroForm fields, [map and preview the fill boxes](authoring-extensions.md#preview-and-fill-a-static-form).
