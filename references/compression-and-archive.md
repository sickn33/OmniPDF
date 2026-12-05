# Photograph compression and archival export

## Compress selected photographs

1. **Establish the delivery target.** Record the byte cap and the intended display or print size. For example, 10 MB in decimal units is 10,000,000 bytes. Try the [lossless comparison](operations.md#run-the-comparison) first. If it misses the cap, identify which photographs may lose detail. Preserve the source and build each trial from it.
2. **Choose the objects.** Use `pdfimages -list input.pdf` to see pixel dimensions, object number/generation, effective x/y ppi and compressed bytes. Use `pdfimages -all input.pdf work/image` in a fresh directory to match large entries to the visible photographs. Text-heavy scans, small labels, diagrams, barcodes, masks and line art need their own quality assessment. A shared image object affects every page that uses it.
3. **Create a candidate.** For a screen proof, 180 ppi and JPEG quality 82 can be starting values. Choose higher resolution for fine detail or print. Pass the original photograph's object number and generation, as shown by Poppler:

   ```sh
   "$OMNIPDF_PYTHON" scripts/compress_photos.py input.pdf candidate.pdf \
     --image 12:0 --image 18:0 --ppi 180 --quality 82 --max-bytes 10000000
   ```

   The helper needs qpdf, Poppler's `pdfimages`, and Python with pikepdf and Pillow. It accounts for every reported placement of each selected object, avoids upsampling, resamples with Lanczos, and replaces a stream only when the new JPEG is smaller. It supports ordinary 8-bit grayscale and RGB photographs, including ICC-based grayscale/RGB, and leaves their PDF color space in place. Inline images, special decoding, masks and other color spaces need another route. The JSON result gives measured bytes, per-object pixel dimensions and cap status. Exit 2 means the candidate exists and exceeds the requested cap.
4. **Verify at final size.** Run `qpdf --check candidate.pdf` and `pdfimages -list candidate.pdf`. Render source and candidate at the intended viewing resolution, for example `pdftoppm -r 150 -png candidate.pdf work/candidate`. Inspect the smallest important text, image labels, gradients, edges and photographs at the largest placement. Compare page count, boxes, selectable text/OCR, fonts and required annotations, forms, metadata or tags. When used in a conforming PDF, validate its required profile again. An exact whole-page pixel match is inappropriate for a lossy candidate.
5. If the file is too large, make the next trial from the original, adjusting the permitted images, ppi or JPEG quality. If it is unreadable, raise quality or preserve the affected photograph. Deliver the least destructive candidate that meets the cap and passes the checks. If no candidate meets both conditions, give the verified size and remaining gap.

For a scanned distribution copy where optimization of all eligible images is acceptable, an alternative is `ocrmypdf --skip-text --output-type pdf --optimize 2 --jpeg-quality 80 input.pdf candidate.pdf`. This can add OCR and re-encode multiple images. Verify the page appearances, OCR results and bytes. Use the selective workflow above when only named photographs may change. [OCRmyPDF optimizer examples](https://ocrmypdf.readthedocs.io/en/latest/cookbook.html)

### Automatic selection under a byte cap

Approve the image object list as above and order the trials from most to least preferred. Set the last trial at the lowest resolution and JPEG quality suitable for the document's intended use.

```sh
"$OMNIPDF_PYTHON" scripts/compress_photos.py input.pdf candidate.pdf \
  --image 12:0 --image 18:0 --auto --max-bytes 10000000 \
  --trial 240:88 --trial 180:82 --trial 150:78
```

Each trial starts from the original, using the same approved objects. If the source already fits, the helper copies its exact bytes. Otherwise it measures actual PDF bytes and writes the first candidate that fits. The report lists each attempted setting and size. If no trial fits, exit 2 reports the smallest attempt and leaves the destination vacant. Omit `--trial` to try 240:88, 200:85, 180:82, 150:78 and 120:74, in that order. Confirm that the selected candidate retains sufficient detail at final size and that its selectable text or OCR still matches.

## Create PDF/A-2b

Confirm the required part and conformance level. The following examples target **PDF/A-2b**. Use fresh output locations and keep the source. When the input already is a PDF, check whether a signature, encryption, form, attachment, color feature or tag structure has to survive. Retain the signed source alongside any separately authorized unsigned archival derivative.

| Source | Local route |
|---|---|
| HTML or Markdown | Convert Markdown to standalone HTML if needed. With WeasyPrint 69 or newer, run `weasyprint --pdf-variant pdf/a-2b --output-intent=srgb source.html archive.pdf`. Earlier compatible builds use `--srgb`. Keep images, stylesheets and fonts available locally. Check page breaks, missing glyphs, transparency and image appearance. [WeasyPrint output intent](https://doc.courtbouillon.org/weasyprint/stable/api_reference.html#cmdoption-output-intent) |
| Office | Use the native exporter if exact Office fidelity is required. With LibreOffice, select the filter for the application: `writer_pdf_Export` for DOCX/ODT, `calc_pdf_Export` for XLSX/ODS, `impress_pdf_Export` for PPTX/ODP. The example below uses Writer and the PDF/A-2b value `2`. |
| Scan | For an image-only PDF use `ocrmypdf -l eng --output-type pdfa-2 --pdfa-image-compression lossless --optimize 0 scans.pdf archive.pdf`. Select the actual installed language(s). For a single image with a **known** 300 dpi acquisition resolution, add `--image-dpi 300` and use the image file as input. Verify the resulting physical dimensions, image detail and exact critical words/numbers. |
| Existing born-digital PDF | For an unsigned, unencrypted copy, use `ocrmypdf --skip-text --output-type pdfa-2 --pdfa-image-compression lossless --optimize 0 input.pdf archive.pdf`. On the tested backend this rewrites the PDF via Ghostscript and skips OCR on pages that already have text. Image-only pages can receive OCR; native headers on mixed pages can mask an unrecognized scanned body. Inspect each class of page. Check retained navigation and interactive features explicitly. |

Example for Writer on a POSIX shell, using a fresh existing output directory and a private profile URI:

```sh
soffice -env:UserInstallation=file:///absolute/path/to/private-profile \
  --headless --convert-to 'pdf:writer_pdf_Export:{"SelectPdfVersion":{"type":"long","value":"2"}}' \
  --outdir /absolute/path/to/output report.docx
```

LibreOffice derives `report.pdf` from the source basename. Reopen that exact file, check spreadsheet print areas and slide size as relevant, and compare the content and layout to the native source. [LibreOffice PDF export parameters](https://help.libreoffice.org/latest/en-US/text/shared/guide/pdf_params.html) · [WeasyPrint PDF workflow](https://doc.courtbouillon.org/weasyprint/stable/common_use_cases.html) · [OCRmyPDF archival workflow](https://ocrmypdf.readthedocs.io/en/latest/cookbook.html)

**Validate the final bytes** with `verapdf --flavour 2b --format xml archive.pdf > validation.xml`. Confirm that the reported profile is PDF/A-2b, the job completed normally, and the validation report has `isCompliant="true"`. Inspect failures before delivery. Record the validator version. PDF/A validation checks the chosen profile. Compare page identities, boxes, source text, embedded fonts and rendered detail independently; OCR accuracy, legal signature trust and reading order each require their own checks.
