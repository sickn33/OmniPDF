# Page and file operations

Work on a copy in a fresh directory. Resolve printed folios such as *iv* or *A-1* to physical, one-based page indexes before changing the file. Check which outlines, tags, links, named destinations, form values, labels, attachments and metadata must survive. See the [operation status matrix](operation-status.md) for tested routes and limits.

Before calling a standalone tool that rewrites existing pages, run `"$OMNIPDF_PYTHON" scripts/rewrite_pdf.py first.pdf second.pdf --json` on all inputs. A failed preflight means the rewrite needs an approved unsigned source or a signature-aware workflow. The redaction helper deliberately creates and verifies an unsigned derivative.

The shared publishing helper stages a completed file on the destination volume. It uses a fresh-name rename on Windows and a hard link on supported POSIX filesystems. When a POSIX destination disallows hard links, it uses an exclusive copy. On that fallback path, the finished name can become visible before all bytes have been copied. Treat a successful exit as the completion signal.

## Assemble or select pages

Write the expected sequence for **each deliverable**. A request to merge A and B, split the merge and return pages 3, 1, 1 produces three outputs: the entire merge, a complete set of parts, and the separate selection.

| Operation | Command | Acceptance check |
|---|---|---|
| Merge | `qpdf first.pdf --pages . 1-z second.pdf 1-z -- merged.pdf` | Check total count, both sides of each join, and any form-field name collisions. |
| Insert | Supply ranges before and after the inserted pages in the same `--pages` list. | Inspect the preceding, inserted and following page. |
| Extract or reorder | `qpdf in.pdf --pages . 5,2-3,1 -- out.pdf` | Compare visible page anchors in order, including intentional duplicates. |
| Delete | Select the complement of the pages to remove. | Count retained pages and check excerpt boundaries. |
| Split | `qpdf in.pdf --split-pages=1 part-%d.pdf` | Open every part and check its first and last pages. For chapters, select and name explicit ranges. |

Use the main source as the primary input when its document-level information matters. Assembly from an empty document can drop that information. Check surviving features on the finished output. [qpdf command manual](https://qpdf.readthedocs.io/en/stable/cli.html)

### Merge all document outlines

```sh
"$OMNIPDF_PYTHON" scripts/merge_outlines.py merged.pdf first.pdf second.pdf
qpdf --check merged.pdf
```

This pikepdf route appends each input's outline in input order. It retains nesting, titles, expanded/collapsed state, color, emphasis and destination view. It resolves local named destinations against their original document before remapping them, so identical names across inputs can still point to different merged pages. Supported entries have an explicit or named local destination, a local GoTo action, a URI action without a document-wide base, or no destination. Unresolvable destinations, unsupported actions and action chains stop the merge.

Check the outline in a second reader, including entries at the same nesting level from different inputs. Check non-outline features independently. The helper assembles pages into a fresh catalog, which can omit document-level tags, AcroForm definitions, page labels, name trees, attachments and metadata. Links using named destinations can require repair even when their corresponding outline targets work.

## Rotate, crop, stamp or resize

- **Rotate.** `qpdf in.pdf --rotate=+90:2-3 out.pdf` rotates selected pages relative to their current orientation. Check annotations and mixed-orientation pages.
- **Crop.** Change the CropBox for a reversible display crop. Content outside the new box remains in the file. Use the [permanent redaction procedure](assurance.md#permanent-redaction) for confidential content.
- **Resize or prepare for print.** Refit artwork onto a new canvas for true resizing. Change the MediaBox, TrimBox and BleedBox according to the job specification. Inspect physical dimensions, marks and the artwork at all four edges.
- **Overlay or underlay.** For identical page sizes, repeat a matching one-page overlay with `qpdf in.pdf --overlay mark.pdf --repeat=1 -- marked.pdf`. For backgrounds, check that the existing page content allows the underlay to show.
- **Stamp or apply Bates numbers.** Set the selected physical pages, starting number, prefix, padding and alignment. The [stamping guide](stamps.md) covers placement against the rotated visible CropBox. Verify the first and last marks, continuity, skipped covers, inset and contrast. Update logical page labels separately if requested.

### Blank pages, CropBox, A4, n-up and booklet

Use a Python environment with PyMuPDF and qpdf. The page, edit and outline-merge helpers inspect the input for signatures, timestamps and ambiguous revisions before rewriting. If the check refuses an input, preserve the signed original and use the native source or an explicitly approved unsigned export for the edit. The first recipe inserts a blank A4 at the supplied one-based position, and accepts page count plus one to append. Crop coordinates are left, top, right and bottom in points measured on the currently visible, rotated page. Inspect the new box and the crop boundaries.

```sh
"$OMNIPDF_PYTHON" scripts/page_ops.py blank input.pdf with-blank.pdf --before 2
"$OMNIPDF_PYTHON" scripts/page_ops.py crop input.pdf cropped.pdf --page 3 --rect 30 40 565 780
"$OMNIPDF_PYTHON" scripts/page_ops.py impose input.pdf a4.pdf a4
"$OMNIPDF_PYTHON" scripts/page_ops.py impose input.pdf two-up.pdf 2-up
"$OMNIPDF_PYTHON" scripts/page_ops.py impose input.pdf four-up.pdf 4-up
"$OMNIPDF_PYTHON" scripts/page_ops.py impose input.pdf booklet.pdf booklet
```

The `a4` and `4-up` modes use portrait A4. The `2-up` and `booklet` modes use landscape A4. Imposition places each visible page at its original aspect ratio on the new canvas with searchable vector page content where available. To keep widget and annotation appearances, flatten them first and check the rendered result. Rebuilding the canvas can drop annotations, links, tags and catalog-level information. For booklet copies, use a left-hand binding and short-edge duplex. The helper pads the last group to a multiple of four with blank slots. Proof front/back and fold a sample before printing the run.

### Flatten or convert to grayscale

```sh
"$OMNIPDF_PYTHON" scripts/page_ops.py flatten input.pdf flattened.pdf
gs -sDEVICE=pdfwrite -dBATCH -dNOPAUSE -dSAFER -sColorConversionStrategy=Gray -sOutputFile=grayscale.pdf flattened.pdf
```

Flattening bakes AcroForm widget and annotation appearances into page content. Resolve missing appearances or dynamically generated XFA views first, and compare the before/after render. Check link behavior separately. Ghostscript rewrites the PDF for grayscale, which can alter color-managed passes, interactivity and structure. Check neutral pixels, selectable text and page count. Use a fresh directory for the Ghostscript command. On Windows, use the installed Ghostscript console executable, typically `gswin64c`.

## Local edits and navigation

1. **Replace text or pictures.** Regenerate from the native source when text must reflow. For a localized correction, remove original content, insert the replacement and proof baseline, typeface, wrapping, neighboring objects and links. Place review comments as PDF annotations.
2. **Check copy order.** Select the whole corrected sentence in a second reader. Appending a replacement at the end of the content stream can move its words to the end of extracted text. Correct the original text block with its font encoding, or regenerate the affected block and structure.
3. **Check confidential removals.** Test the released pixels and logical objects using the [redaction procedure](assurance.md#permanent-redaction) and [verification guide](verification.md).
4. **Update navigation and metadata.** Use PyMuPDF's outline/link APIs or pikepdf for metadata and attachments. Map internal destinations after rearrangement. Follow sample links, open requested attachments, and compare both the Info dictionary and XMP.

### Local text and image edits

```sh
"$OMNIPDF_PYTHON" scripts/edit_pdf.py text input.pdf corrected.pdf --page 2 --old 'Old caption' --new 'New caption' --font helv --max-width 160
"$OMNIPDF_PYTHON" scripts/inspect_pdf.py corrected.pdf
pdfimages -list corrected.pdf
"$OMNIPDF_PYTHON" scripts/edit_pdf.py image corrected.pdf revised.pdf --page 2 --xref 17 --file approved.png
qpdf --check revised.pdf
```

The text command accepts one complete horizontal painted span on an unrotated page. On an untagged PDF, select a built-in font with `--font`. The edit preserves the baseline, size, color and supported fill opacity. It checks extracted text order and preserves simple unstyled URI links that match the span, including their destinations and resized active areas. The command stops for invisible OCR text, later paint overlapping the edit area, overlapping annotations or form fields, and rendering it cannot preserve.

On an eligible tagged PDF, omit `--font` to reuse the existing font. The helper edits an isolated text-showing operation inside its original marked-content section, keeps its parent and reading order, and checks extraction and placement after reopening the output. It supports certain single-stream pages with a standard simple font or an Identity-H font with a supported Unicode map. Replacement characters must already be encoded in that font. Regenerate from the editable source if the edit needs reflow, new glyphs, changes to alternate text, a tagged link or unsupported structure. Revalidate any required PDF/UA profile on the derivative.

```sh
"$OMNIPDF_PYTHON" scripts/edit_pdf.py text tagged.pdf corrected-tagged.pdf --page 2 --old 'Old caption' --new 'New caption' --max-width 160
```

For a visual change to a scanned caption, edit the raster artwork and rebuild its OCR layer. Proof the result against surrounding artwork and links. Use the permanent redaction workflow for confidential removals.

Use the image object number reported by `pdfimages -list` for the relevant page. An object reused in several placements changes at every use. Supply the intended aspect ratio and check every placement. Inline images, isolated replacements of a shared object, and masks requiring separate changes need source editing or object-level analysis.

### Metadata, outlines and attachments

Save to a fresh path with pikepdf. The sample updates the title in XMP and Info, adds an outline entry at the first page, and embeds an explicitly selected local file. Existing bookmarks remain in the outline tree.

```python
from pathlib import Path
from pikepdf import OutlineItem, Pdf

with Pdf.open("input.pdf") as document:
    with document.open_metadata(set_pikepdf_as_editor=False) as metadata:
        metadata["dc:title"] = "Release title"
    with document.open_outline() as outline:
        outline.root.append(OutlineItem("Start", 0))
    document.attachments["notes.txt"] = Path("notes.txt").read_bytes()
    with Path("featured.pdf").open("xb") as output:
        document.save(output)
```

Reopen the output, compare Info and XMP, follow the bookmark and check the attachment's bytes. To remove an attachment, delete its entry from `document.attachments` and verify the resulting inventory. For confidential removal, inspect file annotations, other embedded-file references and prior revisions too.

### Permanent redaction and authorized password removal

Use the [redaction map and verifier workflow](assurance.md#permanent-redaction). For authorized password removal, pipe a supplied password through a protected channel into qpdf.

```sh
trusted_secret_provider | qpdf --password-file=- --decrypt protected.pdf unlocked.pdf
qpdf --check unlocked.pdf
qpdf --show-encryption unlocked.pdf
```

`trusted_secret_provider` is a placeholder for a locally configured provider that emits the supplied password followed by a newline. Check for the unencrypted result and verify the intended content and fields. Keep the protected source and treat the derivative according to its contents.

## Lossless compression with a byte limit

1. Measure the input in bytes and identify the required features, PDF version and profile. Preserve a signed original if its signature must still cover the delivered bytes. Inspect credentials and protection settings before changing an encrypted document.
2. Keep the original as a candidate. Generate smaller alternatives in a fresh directory. Object streams require PDF 1.5 or later. Omit them when incompatible with the recipient's software or profile.
3. Check candidates in ascending byte size using the [verification guide](verification.md). Compare page dimensions, text, renders and fonts. Inspect reachable catalog entries, Info, XMP, attachments, links, tags, field appearances and the permanent first trailer ID where present. The second ID may change.
4. For interactive forms, change a field on a scratch copy, save, reopen and read its value. Validate the final bytes with the requested conformance profile where applicable.
5. Report source bytes, smallest **verified** result and the remaining gap to the cap. State decimal MB or binary MiB where it affects acceptance. For photographic material and an authorized quality tradeoff, use the [per-image compression workflow](compression-and-archive.md#compress-selected-photographs).

### Run the comparison

```sh
"$OMNIPDF_PYTHON" scripts/compression_candidates.py input.pdf fresh-candidates
```

The [candidate generator](../scripts/compression_candidates.py) requires qpdf and can use PyMuPDF for an additional full-save candidate. It lists paths in ascending byte size. Use `--keep-version` for the conservative qpdf-only route. Use `--python /path/to/python` for a separate document runtime. Each external command has a 120-second default limit. Adjust it with `--timeout-seconds` for a large document.

A manual comparison can run each of these commands to a fresh destination:

```sh
qpdf --object-streams=preserve --recompress-flate --compression-level=9 input.pdf preserve.pdf
qpdf --object-streams=generate --recompress-flate --compression-level=9 input.pdf generate.pdf
```

For eligible files PyMuPDF also supports a full save with `garbage=4, deflate=True, use_objstms=1`. Compare each candidate with the source. For faster initial web delivery, `qpdf --linearize input.pdf web.pdf` reorganizes the file and may increase its byte count.

### Incremental revisions

A compressed derivative consolidates the earlier revisions. Keep the original when that history matters.

- The generator follows the `/Prev` cross-reference chain and inspects each revision with qpdf. It accepts verified unsigned revisions. Encryption, signatures, timestamps or XFA in an inspected revision stop the generator.
- Ambiguous boundaries, more than 64 revisions, or more than 1 GiB of cumulative earlier revision data require separate review. The current reader's signature panel covers only what it exposes.
- If an independent revision-aware review confirms every revision is unsigned and unencrypted and the history may be discarded, create a derivative using a manual qpdf command above. Apply the fidelity checks before delivery. Retain the original when earlier revisions remain unverifiable.

## Repair or compare revisions

- **Repair.** Run `qpdf damaged.pdf rebuilt.pdf` on a copy, inspect diagnostics and run `qpdf --check rebuilt.pdf`. Check page count, rendered content and interactive features. If only some pages can be recovered, label the derivative and report omissions.
- **Align.** Match pages by labels, text anchors or thumbnails before comparing. Record insertions, deletions and moves separately from changes within a page.
- **Compare.** Use the [verification guide](verification.md) for a repeatable visual comparison. Use the same renderer, box, annotation policy, DPI and colorspace. Compare extracted text, forms, metadata or attachments separately if relevant. Identify any pages that could not be aligned.

## Images

| Desired result | Command | Check |
|---|---|---|
| Image sequence → PDF | `img2pdf cover.jpg page-02.png -o album.pdf` | Specify order, EXIF orientation, native size or uniform canvas and treatment of transparency. |
| Rendered pages | `pdftoppm -r 150 -png in.pdf page` | Compare pixel dimensions with page inches × DPI after accounting for box and rotation. Use PNG for text and line art. JPEG can suit photographs. |
| Original embedded images | `pdfimages -list in.pdf`, then `pdfimages -all in.pdf asset` | Pair masks with their base images. Deduplicate reused objects only if desired. For a vector drawing, render the requested page or region. |
