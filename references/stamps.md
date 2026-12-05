# Visible pagination, watermarks and signature images

Use the helper on an unsigned, unencrypted working copy. It creates a new file, checks earlier revisions for signatures, and retains the original page boxes and rotation. Use Python with pikepdf and qpdf. Text and image modes also use ReportLab, and image mode uses Pillow.

Run from the skill directory. Each example writes a separate result.

```sh
"$OMNIPDF_PYTHON" scripts/preview_grid.py agreement.pdf placement-preview --pages 3 --step 36
```

The grid writes a PNG for each selected physical page and reports the displayed page dimensions in points. Read the horizontal and vertical coordinates from the top left of the visible rotated page. Use those points in `--x` and `--y` or in a static form field map. The preview accepts cropped and rotated pages and keeps the source PDF unchanged. [Static form mapping](authoring-extensions.md#preview-and-fill-a-static-form)

```sh
"$OMNIPDF_PYTHON" scripts/stamp_pages.py exhibits.pdf numbered.pdf --bates-prefix CASE- --start 100 --digits 6 --pages 2-5,8
"$OMNIPDF_PYTHON" scripts/stamp_pages.py proofs.pdf numbered.pdf --paginate --number-style roman --skip-cover --position bottom-center
"$OMNIPDF_PYTHON" scripts/stamp_pages.py proofs.pdf numbered-it.pdf --paginate --lang it
"$OMNIPDF_PYTHON" scripts/stamp_pages.py proofs.pdf draft.pdf --text DRAFT --position center --font-size 48 --color '#AA0000' --opacity 0.3 --rotation 35
"$OMNIPDF_PYTHON" scripts/stamp_pages.py proofs.pdf watermark.pdf --stamp-image logo.png --width 144 --position center --opacity 0.25 --rotation 35
"$OMNIPDF_PYTHON" scripts/stamp_pages.py sheets.pdf marked.pdf --stamp-pdf mark.pdf --width 72 --position top-left --inset 24
"$OMNIPDF_PYTHON" scripts/stamp_pages.py agreement.pdf signature-appearance.pdf --signature-image signature.png --pages 3 --width 108 --x 85 --y 640
"$OMNIPDF_PYTHON" scripts/stamp_pages.py tagged-agreement.pdf tagged-signature-appearance.pdf --signature-image signature.png --signature-alt "Handwritten signature of Alex Rivera" --pages 3 --width 108 --x 85 --y 640
```

- **Sequence.** The first example marks physical pages 2, 3, 4, 5 and 8 with CASE-000100 through CASE-000104. Page selections are one-based and processed once in document order. Omit `--pages` to stamp all pages. The digit count is a minimum width. The identifier becomes visible page content. Handle logical page labels separately.
- **Page numbers.** `--paginate` writes `Page X of Y` by default (`--lang en`). Use `--lang it` for `Pagina X di Y`. An explicit `--page-label "Sheet {page} of {total}"` takes precedence over either language. The first mark is 1 and the denominator is the count of numbered pages by default. With a custom `--start`, the denominator is the last printed number. `--skip-cover` excludes physical page 1 and starts the sequence on the first remaining selection. Use `--number-style roman` for uppercase or `roman-lower` for lowercase Roman numerals (range 1–3999). Decimal is the default.
- **Placement.** Anchors follow the visible crop in reading orientation. The default is bottom right with an 18 pt inset. Supply `--x` and `--y` together for the top-left corner of the rotated mark's bounding box relative to the visible top left. Coordinates take precedence over anchor and inset. Width, inset and type size use physical points (72 per inch). Positive rotation is counterclockwise in the displayed page. Render representative pages to check clearance around content, annotations and widgets.
- **Artwork.** Use a single-page PDF with tightly cropped static page content or a PNG or JPEG with a declared width. The helper keeps aspect ratio, respects PNG transparency and applies JPEG orientation. `--opacity` applies to the whole mark from greater than zero to one. `--color` accepts a quoted hexadecimal RGB value for text. For complex scripts or a logotype, compose the artwork in its native typesetter. The default label font is embedded Bitstream Vera Sans. Use `--font-file` for another embeddable TrueType face.
- **Signature appearance.** Supply an authorized handwritten PNG or JPEG and select the intended physical page. A cropped transparent PNG lets the underlying form show through around the ink. Reopen the result and inspect the signature location, field alignment and visibility. For cryptographic signing, follow the [separate signing workflow](assurance.md).
- **Accessibility.** On a tagged PDF, supply `--signature-alt` in the document language with a short description of the signature, including the signer when known and appropriate. The helper adds a `Figure` in the logical structure after the selected page's content. Use the tagged source if the helper cannot place the figure or you need it read inline with a specific field or clause. Confirm the figure's reading order and alternate text, then validate any required conformance profile on the derivative. Bates identifiers and page numbers are marked as pagination artifacts. Add a meaningful status such as “withdrawn” in the tagged source. Use `--artifact` for decorative artwork.
- **Acceptance.** Compare page count, boxes and rotations with the source. Extract the first, last and boundary identifiers with `pdftotext -layout`. Render upright and rotated pages with `pdftoppm -cropbox` and inspect the entire mark at display size. Check tag structure and revalidate any required conformance profile on the derivative.
