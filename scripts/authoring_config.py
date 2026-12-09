"""Resolve opt-in Markdown design inputs and preserve their build fingerprints."""

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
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
BRAND_FIELDS = {"schema", "organization", "author", "theme", "colors", "lang", "paper",
                "running_head", "logo", "editorial_preferences"}
LOGO_FORMATS = {".png", ".jpg", ".jpeg"}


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
    if not isinstance(value, dict) or value.keys() - ROLES:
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
    for surface in ("paper", "surface"):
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
    brand: dict = field(default_factory=dict)
    logo: Path | None = None
    brief: dict | None = None
    charts: list = field(default_factory=list)
    math: list = field(default_factory=list)
    lang: str = "en"

    workspace_root: Path | None = None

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
        if self.theme in ("classic", "editorial"):
            fingerprint = {**value, "tokens": {k: v for k, v in self.tokens.items() if k in ROLES}}
        return {**value, "sha256": sha256(canonical(fingerprint).encode("utf-8"))}

    def apply_markdown(self, args, source, meta, meta_text, paper_sizes):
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
        overrides = {**colors(brand.get("colors", {}), "Brand colors"),
                     **colors({k: meta_text(v) for k, v in meta_colors["c"].items()}, "Markdown brand-colors"),
                     **(colors({"accent": args.accent}, "--accent") if args.accent else {})}
        self.theme = args.theme or meta_text(meta.get("theme")) or brand.get("theme", "classic")
        if self.theme == "auto":
            self.theme = PROFILE_DEFAULT_THEMES.get(args.profile, "executive")
        self.tokens = theme_tokens(self.theme, overrides)
        self.styled = self.theme != "classic" or bool(overrides)
        args.lang = args.lang or meta_text(meta.get("lang")) or brand.get("lang")
        args.paper = args.paper or meta_text(meta.get("paper")).lower() or brand.get("paper")
        if args.paper is not None and args.paper not in paper_sizes:
            raise ValueError(f"Unsupported Markdown paper size {args.paper!r}.")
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

    def stylesheet(self):
        theme = self.tokens
        path = self.work / "theme.css"
        properties = {}
        for key, value in theme.items():
            if key not in {"style", "display"}:
                for prefix in ("omni", "omnipdf"):
                    properties[f"--{prefix}-{key.replace('_', '-')}"] = value
        family = '"Source Serif 4"' if theme["display"] == "serif" else '"Source Sans 3"'
        fallback = "serif" if theme["display"] == "serif" else "sans-serif"
        properties["--omnipdf-display-font"] = f'{family}, "Noto Sans Arabic", "Noto Sans CJK SC", {fallback}'
        variables = ":root { " + " ".join(f"{key}: {value};" for key, value in properties.items()) + " }"
        rules = [variables]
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
                         '{ font-family: "Source Serif 4", "Noto Sans Arabic", "Noto Sans CJK SC", serif; }')
        path.write_text("\n".join(rules) + "\n", encoding="utf-8")
        return path
