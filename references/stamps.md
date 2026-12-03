# Visible pagination, watermarks and signature images

Use the helper on an unsigned, unencrypted working copy. It creates a new file, checks earlier revisions for signatures, and retains the original page boxes and rotation. Use Python with pikepdf and qpdf. Text and image modes also use ReportLab, and image mode uses Pillow.

Run from the skill directory. Each example writes a separate result.

```sh
python3 scripts/stamp_pages.py exhibits.pdf numbered.pdf --bates-prefix CASE- --start 100 --digits 6 --pages 2-5,8
python3 scripts/stamp_pages.py proofs.pdf numbered.pdf --paginate --number-style roman --skip-cover --position bottom-center
python3 scripts/stamp_pages.py proofs.pdf draft.pdf --text DRAFT --position center --font-size 48 --color '#AA0000' --opacity 0.3 --rotation 35
python3 scripts/stamp_pages.py proofs.pdf watermark.pdf --stamp-image logo.png --width 144 --position center --opacity 0.25 --rotation 35
python3 scripts/stamp_pages.py sheets.pdf marked.pdf --stamp-pdf mark.pdf --width 72 --position top-left --inset 24
python3 scripts/stamp_pages.py agreement.pdf signature-appearance.pdf --signature-image signature.png --pages 3 --width 108 --x 85 --y 640
```

- **Sequence.** The first example marks physical pages 2, 3, 4, 5 and 8 with CASE-000100 through CASE-000104. Page selections are one-based and processed once in document order. Omit `--pages` to stamp all pages. The digit count is a minimum width. The identifier becomes visible page content. Handle logical page labels separately.
- **Page numbers.** `--paginate` writes `Page X of Y`. Use `--page-label "Sheet {page} of {total}"` for custom wording on selected pages. The first mark is 1 and the denominator is the count of numbered pages by default. With a custom `--start`, the denominator is the last printed number. `--skip-cover` excludes physical page 1 and starts the sequence on the first remaining selection. Use `--number-style roman` for uppercase or `roman-lower` for lowercase Roman numerals (range 1–3999). Decimal is the default.
- **Placement.** Anchors follow the visible crop in reading orientation. The default is bottom right with an 18 pt inset. Supply `--x` and `--y` together for the top-left corner of the rotated mark's bounding box relative to the visible top left. Coordinates take precedence over anchor and inset. Width, inset and type size use physical points (72 per inch). Positive rotation is counterclockwise in the displayed page. Render representative pages to check clearance around content, annotations and widgets.
- **Artwork.** Use a single-page PDF with tightly cropped static page content or a PNG or JPEG with a declared width. The helper keeps aspect ratio, respects PNG transparency and applies JPEG orientation. `--opacity` applies to the whole mark from greater than zero to one. `--color` accepts a quoted hexadecimal RGB value for text. For complex scripts or a logotype, compose the artwork in its native typesetter. The default label font is embedded Bitstream Vera Sans. Use `--font-file` for another embeddable TrueType face.
- **Signature appearance.** Supply an authorized handwritten PNG or JPEG and select the intended physical page. A cropped transparent PNG lets the underlying form show through around the ink. Reopen the result and inspect the signature location, field alignment and visibility. For cryptographic signing, follow the [separate signing workflow](assurance.md).
- **Accessibility.** Bates identifiers and page numbers are marked as pagination artifacts. Apply a meaningful status such as “withdrawn” or a signature appearance in the tagged source when the output requires accessible semantics. Use `--artifact` only for a genuinely decorative mark.
- **Acceptance.** Compare page count, boxes and rotations with the source. Extract the first, last and boundary identifiers with `pdftotext -layout`. Render upright and rotated pages with `pdftoppm -cropbox` and inspect the entire mark at display size. Check tag structure and revalidate any required conformance profile on the derivative.
