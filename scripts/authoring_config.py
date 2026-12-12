"""Resolve opt-in Markdown design inputs and preserve their build fingerprints."""

from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
from urllib.parse import unquote



THEMES = Path(__file__).resolve().parents[1] / "assets" / "themes.json"
PROFILE_DEFAULT_THEMES = {
    "report": "executive",
    "invoice": "executive",
    "slides": "executive",
    "book": "monograph",
    "thesis": "monograph",
    "scientific-article": "monograph",
    "cv": "swiss",
    "poster": "swiss",
    "manual": "technical",
    "contract": "formal",
    "letter": "formal",
    "large-print": "classic",
}
ROLES = {"ink", "muted", "accent", "paper", "surface", "border"}
DERIVED_COLORS = {"hairline", "row_tint", "code_surface"}
FONT_FIELDS = ("heading_font", "body_font", "mono_font", "font_dir")
DEFAULT_PAPER = {"book": "a5", "thesis": "letter", "poster": "a2", "slides": "slides"}
BRAND_FIELDS = {"schema", "organization", "author", "theme", "colors", "lang", "paper-color",
                "running_head", "logo", "editorial_preferences"} | ROLES | DERIVED_COLORS | set(FONT_FIELDS)
BRAND_FIELDS.update(key.replace("_", "-") for key in (*FONT_FIELDS, *DERIVED_COLORS))
LOGO_FORMATS = {".png", ".jpg", ".jpeg"}
MM = 72 / 25.4
UNITS = {"mm": MM, "cm": MM * 10, "in": 72, "pt": 1}
NUMBER = r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)"
PAPER_POINTS = {key: (width * MM, height * MM) for key, width, height in
                (("a2", 420, 594), ("a3", 297, 420), ("a4", 210, 297), ("a5", 148, 210))}
PAPER_POINTS.update({"letter": (612, 792), "legal": (612, 1008), "6x9": (432, 648)})


def paper_points(value, orientation=None):
    if value in PAPER_POINTS:
        size = PAPER_POINTS[value]
    else:
        match = re.fullmatch(rf"({NUMBER})x({NUMBER})(mm|cm|in|pt)", value)
        if not match:
            raise ValueError(f"Unknown paper size {value!r}. Use a named stock or dimensions like 170x240mm.")
        size = tuple(float(n) * UNITS[match[3]] for n in match.groups()[:2])
        if not all(50 * MM <= n <= 1200 * MM for n in size):
            raise ValueError("Paper dimensions must be between 50 and 1200 mm.")
    return tuple(sorted(size, reverse=orientation == "landscape")) if orientation else size


def margin_points(value):
    parts = value.split(",")
    if len(parts) not in (1, 2, 4):
        raise ValueError("Margin needs one, two or four comma-separated lengths.")
    result = []
    for part in parts:
        match = re.fullmatch(rf"({NUMBER})(mm|cm|in|pt)", part.strip())
        if not match:
            raise ValueError("Margin lengths require mm, cm, in or pt.")
        points = float(match[1]) * UNITS[match[2]]
        if not math.isfinite(points):
            raise ValueError("Margin lengths must be finite.")
        result.append(points)
    return tuple(result * (4 // len(result)))


def pt(value):
    return f"{value:.8f}".rstrip("0").rstrip(".") + "pt"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def unique_pairs(items):
    result = {}
    for key, value in items:
        if not isinstance(key, str) or key in result:
            raise ValueError(f"Duplicate or invalid configuration key {key!r}.")
        result[key] = value
    return result


def load_object(path, data):
    if len(data) > 256_000:
        raise ValueError(f"{path.name} is too large for authoring configuration.")
    if path.suffix.lower() == ".json":
        result = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_pairs)
    elif path.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml
        except ImportError as error:
            raise ValueError("YAML configuration requires PyYAML. Install it or supply a JSON file.") from error

        class ConfigLoader(yaml.SafeLoader):
            pass

        def mapping(loader, node):
            return unique_pairs(loader.construct_pairs(node, deep=True))

        ConfigLoader.add_constructor("tag:yaml.org,2002:map", mapping)
        try:
            result = yaml.load(data.decode("utf-8-sig"), Loader=ConfigLoader)
        except yaml.YAMLError as error:
            raise ValueError(f"Invalid YAML in {path.name}: {error}") from error
    else:
        raise ValueError(f"{path.name}: use .json, .yaml or .yml.")
    if not isinstance(result, dict):
        raise ValueError(f"{path.name} must contain an object.")
    return result


def fields(obj, allowed, label):
    if not isinstance(obj, dict):
        raise ValueError(f"{label} must be an object.")
    if unknown := obj.keys() - allowed:
        raise ValueError(f"{label} contains unknown fields: {', '.join(sorted(unknown))}.")
    if type(obj.get("schema")) is not int or obj["schema"] != 1:
        raise ValueError(f"{label} requires schema: 1.")


def string(value, label, maximum=250):
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or any(ord(char) < 32 for char in value)):
        raise ValueError(f"{label} must be non-empty text of at most {maximum} characters.")
    return value.strip()


def colors(value, label):
    if not isinstance(value, dict) or value.keys() - (ROLES | DERIVED_COLORS):
        raise ValueError(f"{label} must map known color roles to #RRGGBB values.")
    for role, rgb in value.items():
        if not isinstance(rgb, str) or not re.fullmatch(r"#[\da-fA-F]{6}", rgb, re.ASCII):
            raise ValueError(f"{label}.{role} must be a #RRGGBB color.")
    return {role: rgb.lower() for role, rgb in value.items()}


def contrast(one, two):
    def luminance(rgb):
        srgb = [int(rgb[i:i+2], 16) / 255 for i in (1, 3, 5)]
        channels = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in srgb]
        return sum(weight * channel for weight, channel in zip((.2126, .7152, .0722), channels))

    low, high = sorted((luminance(one), luminance(two)))
    return (high + .05) / (low + .05)


def theme_names():
    return tuple(json.loads(THEMES.read_text(encoding="utf-8")))


def theme_tokens(name, overrides=None):
    builtins = json.loads(THEMES.read_text(encoding="utf-8"))
    if name not in builtins:
        raise ValueError(f"Unknown theme {name!r}. Choose from {', '.join(builtins)}.")
    tokens = {**builtins[name], **(overrides or {})}
    overrides = overrides or {}
    if overrides.keys() & {"paper", "surface", "border"}:
        for role, base, fraction in (("hairline", "border", .35), ("row_tint", "surface", .4),
                                     ("code_surface", "surface", .7)):
            if role not in overrides:
                channels = [round(int(tokens["paper"][i:i+2], 16) * (1 - fraction)
                                  + int(tokens[base][i:i+2], 16) * fraction) for i in (1, 3, 5)]
                tokens[role] = "#" + bytes(channels).hex()
    surfaces = ["paper", "surface"]
    if overrides.keys() & ({"paper", "surface", "border"} | DERIVED_COLORS):
        surfaces.extend(("row_tint", "code_surface"))
    for surface in surfaces:
        for role in ("ink", "muted", "accent"):
            if contrast(tokens[role], tokens[surface]) < 4.5:
                raise ValueError(f"Theme {role} needs at least 4.5:1 contrast against {surface}.")
    return tokens


def meta_string(value):
    return {"t": "MetaInlines", "c": [{"t": "Str", "c": value}]}


def asset_target(path, engine, work):
    return path.relative_to(work).as_posix() if engine == "typst" else path.as_uri()


@dataclass
class AuthoringInputs:
    work: Path
    files: dict = field(default_factory=dict)
    theme: str = "classic"
    tokens: dict = field(default_factory=dict)
    styled: bool = False
    custom_derived: bool = False
    brand: dict = field(default_factory=dict)
    logo: Path | None = None
    brief: dict | None = None
    charts: list = field(default_factory=list)
    math: list = field(default_factory=list)
    lang: str = "en"
    fonts: dict = field(default_factory=dict)
    font_faces: list = field(default_factory=list)
    font_aliases: set = field(default_factory=set)
    webfonts: list = field(default_factory=list)

    workspace_root: Path | None = None
    study_width: float = field(init=False, default=PAPER_POINTS["a4"][0] - 52 - 40)

    def resolve(self, path):
        path = path.resolve()
        if self.workspace_root and not (path.is_relative_to(self.workspace_root) or path.is_relative_to(THEMES.parent)):
            raise ValueError(f"Dependency is outside the workspace: {path.name}")
        return path

    def read(self, path, limit=8_000_000):
        path = self.resolve(path)
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError(f"{path.name} exceeds the supported asset size.")
        fingerprint = sha256(data)
        if self.files.setdefault(path, fingerprint) != fingerprint:
            raise ValueError(f"{path.name} changed during the build.")
        return data

    def snapshot(self, name, data):
        directory = self.work / "omni-assets"
        directory.mkdir(exist_ok=True)
        path = directory / name
        if path.exists():
            if path.read_bytes() != data:
                raise ValueError(f"Conflicting authoring asset {name}.")
        else:
            path.write_bytes(data)
        return path

    def verify_inputs(self):
        for path, fingerprint in self.files.items():
            if digest(path) != fingerprint:
                raise ValueError(f"{path.name} changed during the build. Repeat with stable inputs.")

    def track(self, path):
        path = self.resolve(path)
        fingerprint = digest(path)
        if self.files.setdefault(path, fingerprint) != fingerprint:
            raise ValueError(f"{path.name} changed during the build.")

    def palette_record(self):
        value = {"name": self.theme, "tokens": self.tokens}
        fingerprint = value
        if self.theme in ("classic", "editorial") and not self.custom_derived:
            fingerprint = {**value, "tokens": {k: v for k, v in self.tokens.items() if k in ROLES}}
        return {**value, "sha256": sha256(canonical(fingerprint).encode("utf-8"))}

    def apply_markdown(self, args, source, meta, meta_text):
        brand = {}
        if args.brand:
            path = args.brand.resolve(strict=True)
            data = self.read(path)
            brand = load_object(path, data)
            fields(brand, BRAND_FIELDS, "Brand profile")
            self.snapshot("brand" + path.suffix.lower(), data)
            self.brand["profile_sha256"] = sha256(data)
            for key in ("organization", "author", "theme", "lang", "paper", "logo"):
                if key in brand:
                    string(brand[key], f"Brand {key}", 500 if key == "logo" else 250)
            if "running_head" in brand and type(brand["running_head"]) is not bool:
                raise ValueError("Brand running_head must be true or false.")
            if "editorial_preferences" in brand:
                rules = brand["editorial_preferences"]
                if not isinstance(rules, list) or len(rules) > 20:
                    raise ValueError("Brand editorial_preferences must be a list of up to 20 items.")
                self.brand["editorial_preferences"] = [string(item, "Brand editorial preference", 500) for item in rules]
        meta_colors = meta.get("brand-colors", {"t": "MetaMap", "c": {}})
        if meta_colors["t"] != "MetaMap":
            raise ValueError("Markdown brand-colors must be a mapping.")
        def palette(mapping):
            result = {}
            for role in ROLES | DERIVED_COLORS:
                key = role.replace("_", "-")
                if role == "paper":
                    if str(mapping.get("paper", "")).startswith("#"):
                        result[role] = mapping["paper"]
                    key = "paper-color"
                if key in mapping:
                    result[role] = mapping[key]
                elif role != "paper" and role in mapping:
                    result[role] = mapping[role]
            return result

        metadata = {k: meta_text(v) for k, v in meta.items()}
        if "margin" in meta and meta["margin"]["t"] == "MetaList":
            metadata["margin"] = ",".join(meta_text(item) for item in meta["margin"]["c"])
        overrides = {**colors(brand.get("colors", {}), "Brand colors"), **colors(palette(brand), "Brand"),
                     **colors({k.replace("-", "_"): meta_text(v) for k, v in meta_colors["c"].items()}, "Markdown brand-colors"),
                     **colors(palette(metadata), "Markdown colors")}
        cli_colors = {k: getattr(args, "paper_color" if k == "paper" else k, None) for k in ROLES}
        overrides.update(colors({k: v for k, v in cli_colors.items() if v is not None}, "CLI colors"))
        self.theme = args.theme or meta_text(meta.get("theme")) or brand.get("theme", "classic")
        if self.theme == "auto":
            self.theme = PROFILE_DEFAULT_THEMES.get(args.profile, "executive")
        self.tokens = theme_tokens(self.theme, overrides)
        self.custom_derived = bool(overrides.keys() & DERIVED_COLORS)
        self.styled = self.theme != "classic" or bool(overrides)
        args.lang = args.lang or meta_text(meta.get("lang")) or brand.get("lang")
        for stock in (metadata.get("paper"), brand.get("paper")):
            if not args.paper and stock and not stock.startswith("#"):
                args.paper = stock.lower()
        for key in ("orientation", "margin", "font_size", "line_height", *FONT_FIELDS):
            value = getattr(args, key, None)
            label = key.replace("_", "-")
            if value is None:
                if label in metadata or key in metadata:
                    value = metadata.get(label, metadata.get(key))
                    if key == "font_dir":
                        value = source.parent / string(value, label, 500)
                elif key in FONT_FIELDS and (label in brand or key in brand):
                    value = string(brand.get(label, brand.get(key)), label, 500)
                    if key == "font_dir":
                        value = args.brand.resolve().parent / value
            setattr(args, key, value)
        if self.tokens["style"] == "study-guide" and args.profile == "report":
            args.margin = args.margin if args.margin is not None else "55pt,40pt,56pt,52pt"
            args.font_size = args.font_size if args.font_size is not None else 10.8
            args.line_height = args.line_height if args.line_height is not None else 14.5 / 10.8
        if args.orientation not in (None, "portrait", "landscape"):
            raise ValueError("Orientation must be portrait or landscape.")
        if args.paper:
            paper_points(args.paper)
        for key, low, high in (("font_size", 8, 24), ("line_height", 1.15, 2.2)):
            value = getattr(args, key)
            if value is not None:
                value = float(value)
                if not low <= value <= high:
                    raise ValueError(f"{key.replace('_', '-')} must be between {low} and {high}.")
                setattr(args, key, value)
        if args.margin is not None:
            top, right, bottom, left = margin_points(args.margin)
            default = DEFAULT_PAPER.get(args.profile, "a4")
            if default == "slides":
                raise ValueError("Margins require a Markdown print profile.")
            width, height = paper_points(args.paper or default, args.orientation)
            if self.tokens["style"] == "study-guide" and args.profile == "report":
                self.study_width = width - left - right
            if left + right >= width or top + bottom >= height:
                raise ValueError("Margins must leave a positive body area.")
        for role in ("heading", "body", "mono"):
            family = getattr(args, role + "_font")
            if family is not None:
                family = string(family, role + " font", 120)
                if not re.fullmatch(r"[\w .'-]+", family) or not any(c.isalnum() for c in family):
                    raise ValueError(f"Invalid {role} font family name.")
                self.fonts[role] = family
        if args.font_dir:
            args.font_dir = self.load_fonts(Path(args.font_dir))
        # Internal template variables must originate from the validated settings.
        for key in list(meta):
            if key.startswith("custom-") or key in {"theme-heading-font", "theme-body-font", "theme-mono-font"}:
                del meta[key]
        if args.running_head is None:
            value = meta.get("running-head")
            if value is not None and value["t"] != "MetaBool":
                raise ValueError("Markdown running-head must be true or false.")
            args.running_head = value["c"] if value else brand.get("running_head", False)
        author = args.author or (brand.get("author") if "author" not in meta else None)
        if author:
            meta["author"] = meta_string(string(author, "Author"))
        organization = args.organization or meta_text(meta.get("organization")) or brand.get("organization")
        if organization:
            organization = string(organization, "Organization")
            self.brand["organization"] = organization
            meta["omni-organization"] = meta_string(organization)
        logo = args.logo
        if not logo and "logo" in meta:
            logo = source.parent / string(meta_text(meta["logo"]), "Markdown logo", 500)
        elif not logo and "logo" in brand:
            logo = args.brand.resolve().parent / brand["logo"]
        if logo:
            data = self.read(logo)
            extension = logo.suffix.lower()
            if (extension not in LOGO_FORMATS or not data.startswith(
                    b"\x89PNG\r\n\x1a\n" if extension == ".png" else b"\xff\xd8\xff")):
                raise ValueError("Supply the brand logo as a local PNG or JPEG.")
            self.logo = self.snapshot("logo" + extension, data)
            self.brand["logo_sha256"] = sha256(data)
        for key in (ROLES - {"paper"}) | {"paper-color", "styled", "editorial", "organization", "brand-logo",
                                         "brand-logo-alt", "chart-alts"}:
            if key != "organization" or not organization:
                meta.pop("omni-" + key, None)
        for key, value in {**self.tokens, "name": self.theme}.items():
            key = key.replace("_", "-")
            exported = value[1:] if re.fullmatch(r"#[a-fA-F0-9]{6}", value) else value
            meta["theme-" + key] = {"t": "MetaString", "c": exported}
        if self.styled:
            meta["omni-styled"] = {"t": "MetaBool", "c": True}
            for key in ROLES:
                name = "paper-color" if key == "paper" else key
                meta["omni-" + name] = meta["theme-" + key]
        if self.theme == "editorial" and args.profile == "report":
            meta["omni-editorial"] = {"t": "MetaBool", "c": True}

    def load_fonts(self, directory):
        directory = directory.resolve(strict=True)
        if not directory.is_dir() or (self.workspace_root and not directory.is_relative_to(self.workspace_root)):
            raise ValueError("Use a font directory inside the workspace.")
        extensions = {".ttf", ".otf", ".woff2"}
        files = sorted(path for path in directory.rglob("*") if path.suffix.lower() in extensions and path.is_file())
        if not files:
            raise ValueError("Font directory contains no TTF, OTF or WOFF2 fonts.")
        staged = self.work / "custom-fonts"
        if self.workspace_root:
            staged.mkdir()
        for index, path in enumerate(files):
            path = path.resolve(strict=True)
            if self.workspace_root and not path.is_relative_to(self.workspace_root):
                raise ValueError("Font file is outside the workspace.")
            self.track(path)
            family = path.stem.split("-")[0]
            weight, style = 400, "normal"
            if self.workspace_root:
                copied = staged / f"{index}{path.suffix.lower()}"
                shutil.copyfile(path, copied)
                if digest(copied) != self.files[path]:
                    raise ValueError("Font changed while being copied.")
                path = copied
            if path.suffix.lower() == ".woff2":
                self.webfonts.append(path)
            try:
                from fontTools.ttLib import TTFont, TTLibError
            except ImportError:
                pass
            else:
                try:
                    font_file = TTFont(path, lazy=True)
                except (TTLibError, ImportError) as error:
                    raise ValueError(f"Unable to read font {path.name}: {error}") from error
                with font_file as font:
                    family = font["name"].getBestFamilyName() or family
                    if family.casefold() in {item.casefold() for item in self.fonts.values()}:
                        name = font["name"].getDebugName(6)
                        if name:
                            self.font_aliases.add(name)
                    if "OS/2" in font:
                        weight = font["OS/2"].usWeightClass
                        style = "italic" if font["OS/2"].fsSelection & 1 else "normal"
            self.font_faces.append(f"@font-face {{ font-family: {json.dumps(family, ensure_ascii=False)}; "
                                   f'font-weight: {weight}; font-style: {style}; src: url("{path.as_uri()}"); }}')
        return staged if self.workspace_root else directory

    def typst_webfonts(self):
        """Expand web fonts into the OpenType containers supported by Typst."""
        directory = self.work / "opentype-fonts"
        directory.mkdir()
        try:
            from fontTools.ttLib import TTFont, TTLibError
        except ImportError as error:
            raise ValueError("Typst WOFF2 support requires fontTools with Brotli.") from error
        for index, path in enumerate(self.webfonts):
            try:
                with TTFont(path) as font:
                    font.flavor = None
                    suffix = "otf" if font.sfntVersion == "OTTO" else "ttf"
                    font.save(directory / f"{index}.{suffix}")
            except (TTLibError, ImportError) as error:
                raise ValueError(f"Unable to decode WOFF2 font {path.name}: {error}") from error
        return directory

    def add_logo(self, meta, engine):
        if self.logo:
            alt = self.brand.get("organization", "Organization") + " logo"
            meta["omni-brand-logo-alt"] = meta_string(alt)
            meta["omni-brand-logo"] = {"t": "MetaInlines", "c": [
                {"t": "Image", "c": [["", [], [["width", "24mm"], ["height", "12mm"]]],
                                     [{"t": "Str", "c": alt}], [asset_target(self.logo, engine, self.work), ""]]}]}

    def prepare_charts(self, ast, source, engine, nodes, inline_text):
        from chart import load_chart

        figures = {}
        for node in nodes(ast["blocks"]):
            if node["t"] == "Figure":
                caption = " ".join(inline_text(node["c"][1][1]).split())
                for image in nodes(node["c"][2]):
                    if image["t"] == "Image":
                        figures[id(image)] = caption
        for node in nodes(ast["blocks"]):
            if node["t"] != "Image":
                continue
            reference = unquote(node["c"][2][0])
            if not reference.endswith(".chart.json"):
                continue
            relative = Path(reference)
            if (relative.is_absolute() or ".." in relative.parts or ":" in reference or "\\" in reference
                    or not (source.parent / relative).resolve().is_relative_to(source.parent)):
                raise ValueError("Chart specs must use project-relative paths below the manuscript directory.")
            caption = figures.get(id(node))
            if not caption:
                raise ValueError(f"Put chart {reference} in a standalone Markdown figure with a caption.")
            svg, spec, data, record = load_chart(source.parent / relative, self, self.palette_record())
            stem = f"chart-{len(self.charts)+1:02d}"
            asset = self.snapshot(f"{stem}.svg", svg)
            self.snapshot(f"{stem}.spec.json", spec)
            self.snapshot(f"{stem}.source.csv", data)
            self.charts.append({**record, "reference": relative.as_posix(), "caption": caption,
                                "snapshot": stem})
            node["c"][1] = [{"t": "Str", "c": record["alt"]}]
            node["c"][2][0] = asset_target(asset, engine, self.work)
        if self.charts:
            ast["meta"]["omni-chart-alts"] = {"t": "MetaList", "c": [meta_string(chart["alt"]) for chart in self.charts]}

    def stylesheet(self, profile="report"):
        theme = self.tokens
        path = self.work / "theme.css"
        properties = {}
        for key, value in theme.items():
            if key in ROLES | DERIVED_COLORS:
                for prefix in ("omni", "omnipdf"):
                    properties[f"--{prefix}-{key.replace('_', '-')}"] = value
        display = "Source Serif 4" if theme["display"] == "serif" else "Source Sans 3"
        role_fonts = {role: self.fonts.get(role, theme.get(role + "_font"))
                      for role in ("heading", "body", "mono")}
        for role, prop, default, generic in (
            ("heading", "display", display, "serif" if theme["display"] == "serif" else "sans-serif"),
            ("body", "body", "Source Serif 4", "serif"),
            ("mono", "mono", "Source Code Pro", "monospace"),
        ):
            stack = (role_fonts[role] or default, default, "Source Serif 4", "Source Sans 3",
                     "Noto Sans Arabic", "Noto Sans CJK SC", "STIX Two Math")
            families = ", ".join(json.dumps(name, ensure_ascii=False) for name in dict.fromkeys(stack))
            properties[f"--omnipdf-{prop}-font"] = f"{families}, {generic}"
        variables = ":root { " + " ".join(f"{key}: {value};" for key, value in properties.items()) + " }"
        rules = [*self.font_faces, variables]
        if self.styled:
            rules.extend([
                f"@page {{ --omnipdf-paper: {theme['paper']}; background-color: var(--omnipdf-paper); }}",
                f"@page {{ @bottom-center {{ color: {theme['muted']}; }} "
                f"@top-left {{ color: {theme['muted']}; }} @top-right {{ color: {theme['muted']}; }} }}",
                "@page slides { background-color: var(--omnipdf-paper); }",
                ".omni-markdown { color: var(--omni-ink); background-color: var(--omnipdf-paper); }",
                ".omni-markdown a, .omni-markdown .title, "
                ".omni-markdown :is(h1, h2, h3, h4, h5, h6).chapter-opening "
                "{ color: var(--omni-accent); }",
                ".omni-markdown #TOC a { color: inherit; }",
                ".omni-slides { --slide-accent: var(--omni-accent); --slide-panel: var(--omni-surface); }",
                ".omni-slides :is(.takeaway, pre, thead th, tbody tr:nth-child(even)), .omni-poster .takeaway "
                "{ background: var(--omni-surface); color: var(--omni-ink); }",
                ".omni-poster .takeaway a { color: var(--omni-accent); }",
            ])
        if self.theme == "editorial":
            rules.append('.omni-report :is(.title, h1.chapter-opening) '
                         '{ font-family: var(--omnipdf-display-font); }')
        if theme["style"] == "study-guide" and profile == "report":
            # Target eleven em per line, bounded by the title and heading scale.
            title_size = min(30, max(26, self.study_width / 11))
            rules.append(".omni-report.omni-style-study-guide :is(.title, .document-title) "
                         f"{{ font-size: {pt(title_size)}; }}")
            footer = ("font: 9pt var(--omnipdf-body-font); color: var(--omnipdf-muted); "
                      "border-top: 1pt solid var(--omnipdf-border); "
                      "vertical-align: top; margin-top: 13pt; padding-top: 3pt;")
            rules.append(f"""@page {{
                @bottom-center {{ content: none; }}
                @bottom-left {{ {footer} width: {pt(max(0, self.study_width - 42))}; padding-right: 9pt;
                    text-align: left; white-space: nowrap; overflow: hidden;
                    text-overflow: ellipsis; content: string(study-title); }}
                @bottom-right {{ {footer} width: 33pt; border-top: none; padding-top: 4pt; text-align: right;
                    white-space: nowrap; content: counter(page); }}
            }}""")
        for role, selector, prop in (("body", "body.omni-markdown", "body"),
                                     ("heading", ".omni-markdown :is(h1,h2,h3,h4,h5,h6,.title,.document-title)", "display"),
                                     ("mono", ".omni-markdown :is(code,pre,kbd,samp)", "mono")):
            if role_fonts[role]:
                rules.append(f"{selector} {{ font-family: var(--omnipdf-{prop}-font) !important; }}")
        path.write_text("\n".join(rules) + "\n", encoding="utf-8")
        return path
