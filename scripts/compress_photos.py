"""Re-encode approved photographic image objects and compare trials against a byte cap."""
import argparse
from contextlib import ExitStack, contextmanager
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from publish_pdf import publish_new
from rewrite_pdf import check_rewrite_eligibility

DEFAULT_TRIALS = ((240, 88), (200, 85), (180, 82), (150, 78), (120, 74))


def parse_object_id(value):
    try:
        number, generation = map(int, value.split(":"))
        if number > 0 and generation >= 0:
            return number, generation
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use the object number and generation, for example 12:0")


def parse_trial(value):
    try:
        ppi, quality = map(int, value.split(":"))
        if ppi > 0 and 1 <= quality <= 95:
            return ppi, quality
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use positive PPI and JPEG quality 1–95, for example 180:82")


def placements(source, selected):
    result = subprocess.run(["pdfimages", "-list", str(source)], capture_output=True,
                            encoding="utf-8", errors="replace", timeout=120,
                            env={**os.environ, "LC_ALL": "C"})
    if result.returncode:
        raise ValueError(f"pdfimages could not list image placements: {result.stderr.strip()}")
    uses = {obj: [] for obj in selected}
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) < 14 or not fields[0].isdigit():
            continue
        if not (fields[10].isdigit() and fields[11].isdigit()):
            continue  # Inline images have no selectable object ID.
        obj = int(fields[10]), int(fields[11])
        if obj in uses:
            if fields[2] != "image":
                raise ValueError(f"{obj}: placement is a mask or stencil")
            ppi = min(float(fields[12]), float(fields[13]))
            if not math.isfinite(ppi) or ppi <= 0:
                raise ValueError(f"{obj}: cannot determine displayed resolution")
            uses[obj].append(ppi)
    for obj, resolutions in uses.items():
        if not resolutions:
            raise ValueError(f"{obj}: no displayed image placement in pdfimages report")
    return uses


class PhotoCache:
    def __init__(self, resources, budget):
        self.resources = resources
        self.remaining = budget
        self.images = {}

    @contextmanager
    def pixels(self, obj, image):
        import pikepdf

        if obj in self.images:
            yield self.images[obj]
            return
        with pikepdf.PdfImage(image).as_pil_image() as decoded:
            # Pillow stores RGB pixels in four-byte slots. Detach from the trial PDF.
            size = decoded.width * decoded.height * (1 if decoded.mode == "L" else 4)
            if size <= self.remaining:
                pixels = decoded.copy()
                self.resources.callback(pixels.close)
                self.remaining -= size
                self.images[obj] = pixels
                yield pixels
            else:
                yield decoded


def replace_photo(doc, obj, resolutions, target, quality, cache):
    import pikepdf
    from PIL import Image

    image = doc.get_object(obj)
    special = ("/Decode", "/SMask", "/Mask", "/Alternates", "/F", "/OPI", "/SMaskInData")
    if (image.get("/Subtype") != pikepdf.Name.Image or image.get("/BitsPerComponent") != 8
            or image.get("/ImageMask", False) or any(key in image for key in special)):
        raise ValueError(f"{obj}: expected a plain 8-bit photograph without special decoding or masks")
    colors = image.get("/ColorSpace")
    if isinstance(colors, pikepdf.Array) and len(colors) == 2 and str(colors[0]) == "/ICCBased":
        channels = int(colors[1].get("/N", 0))
        channels = channels if channels in (1, 3) else 0
    else:
        channels = {"/DeviceGray": 1, "/DeviceRGB": 3}.get(str(colors), 0)
    if not channels:
        raise ValueError(f"{obj}: expected grayscale or RGB source colors")
    with cache.pixels(obj, image) as pixels:
        if pixels.mode != {1: "L", 3: "RGB"}[channels]:
            raise ValueError(f"{obj}: decoder returned unexpected color mode {pixels.mode}")
        old_size = pixels.size
        # The largest on-page use determines the minimum acceptable pixel dimensions.
        # Poppler rounds its ppi report, so round the target pixel dimensions outward.
        scale = min(1.0, target / max(0.5, min(resolutions) - 0.5))
        new_size = tuple(math.ceil(d * scale) for d in old_size)
        encoded = io.BytesIO()
        with pixels.resize(new_size, Image.Resampling.LANCZOS) as resized:
            try:
                resized.save(encoded, format="JPEG", quality=quality, optimize=True, subsampling=0)
            except OSError:
                # Highly detailed 4:4:4 images can exceed Pillow's optimized JPEG buffer.
                encoded = io.BytesIO()
                resized.save(encoded, format="JPEG", quality=quality, subsampling=0)
    jpeg = encoded.getvalue()
    changed = len(jpeg) < int(image.Length)
    if changed:
        image.write(jpeg, filter=pikepdf.Name.DCTDecode)
        image.Width, image.Height = new_size
    return {"object": f"{obj[0]}:{obj[1]}", "placements": len(resolutions),
            "lowest_source_ppi": min(resolutions), "before_px": old_size,
            "after_px": new_size if changed else old_size, "reencoded": changed}


def candidate(source, stage, uses, ppi, quality, cache):
    import pikepdf

    with pikepdf.open(source) as doc:
        changed = [replace_photo(doc, obj, ppis, ppi, quality, cache) for obj, ppis in uses.items()]
        doc.save(stage)
    return {"candidate_bytes": stage.stat().st_size, "target_ppi": ppi,
            "jpeg_quality": quality, "images": changed}


def compress(source, uses, args):
    report = {"input_bytes": source.stat().st_size, "max_bytes": args.max_bytes}
    measurements = []
    with tempfile.TemporaryDirectory(prefix=".omnipdf-photo-", dir=args.output.parent) as directory, ExitStack() as resources:
        stage = Path(directory) / "trial.pdf"
        if args.auto and report["input_bytes"] <= args.max_bytes:
            shutil.copyfile(source, stage)
            publish_new(stage, args.output)
            return {**report, "candidate_bytes": report["input_bytes"], "cap_met": True,
                    "selected": "source", "trials": [], "images": []}
        trials = (args.trial or DEFAULT_TRIALS) if args.auto else [(args.ppi, args.quality)]
        cache = PhotoCache(resources, 128 * 1024**2 if len(trials) > 1 else 0)
        for ppi, quality in trials:
            result = candidate(source, stage, uses, ppi, quality, cache)
            size = result["candidate_bytes"]
            achieved = None if args.max_bytes is None else size <= args.max_bytes
            measurements.append({"target_ppi": ppi, "jpeg_quality": quality,
                                 "candidate_bytes": size, "cap_met": achieved})
            if not args.auto or achieved:
                publish_new(stage, args.output)
                report.update(result, cap_met=achieved)
                if args.auto:
                    report.update(selected="trial", trials=measurements)
                return report
    return {**report, "candidate_bytes": None, "smallest_trial_bytes": min(
            trial["candidate_bytes"] for trial in measurements), "cap_met": False,
            "selected": None, "trials": measurements}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="new candidate PDF")
    parser.add_argument("--image", type=parse_object_id, required=True, action="append",
                        help="photograph object NUMBER:GEN from pdfimages -list; repeat as needed")
    parser.add_argument("--ppi", type=int, help="target at the largest placement")
    parser.add_argument("--quality", type=int, help="JPEG quality, 1–95")
    parser.add_argument("--max-bytes", type=int, help="report whether this byte cap was met")
    parser.add_argument("--auto", action="store_true", help="choose the first trial meeting --max-bytes")
    parser.add_argument("--trial", type=parse_trial, action="append",
                        help="PPI:QUALITY for --auto, in preferred order; repeat as needed")
    args = parser.parse_args()
    if args.max_bytes is not None and args.max_bytes <= 0:
        parser.error("Use a positive byte cap")
    if args.auto:
        if args.ppi is not None or args.quality is not None or args.max_bytes is None:
            parser.error("--auto requires --max-bytes and uses --trial in place of --ppi and --quality")
    elif args.trial or not args.ppi or args.ppi < 0 or args.quality is None or not 1 <= args.quality <= 95:
        parser.error("Use positive --ppi and --quality in the range 1–95 for a single candidate")
    try:
        import pikepdf
        import PIL
    except ImportError as error:
        parser.exit(1, f"Use a Python interpreter with pikepdf and Pillow: {error}\n")
    try:
        source = args.source.resolve(strict=True)
        if args.output.exists() or args.output.is_symlink():
            raise FileExistsError(f"Choose a new output file: {args.output}")
        check_rewrite_eligibility(source)
        uses = placements(source, args.image)
        result = compress(source, uses, args)
        print(json.dumps(result, indent=2))
        if result["cap_met"] is False:
            parser.exit(2)
    except (OSError, ValueError, pikepdf.PdfError, pikepdf.UnsupportedImageTypeError,
            subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Could not produce the photo candidate: {error}\n")


if __name__ == "__main__":
    main()
