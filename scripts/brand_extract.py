"""Extract reviewable brand candidates from a site's HTML."""
import argparse
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen


class PageSignals(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values, self.logos, self.title = {}, [], []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta" and values.get("content"):
            name = values.get("property") or values.get("name")
            if name:
                self.values.setdefault(name.lower(), values["content"])
        if tag == "img" and values.get("src") and "logo" in " ".join(
            values.get(key) or "" for key in ("alt", "id", "class", "src")
        ).lower():
            self.logos.append(values["src"])
        if tag == "link" and values.get("href") and "icon" in (values.get("rel") or "").split():
            self.logos.append(values["href"])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)


def extract(html, location):
    parser = PageSignals()
    parser.feed(html)
    colors = Counter(match.lower() for match in re.findall(r"(?<![\da-fA-F])#[\da-fA-F]{6}\b", html, re.ASCII))
    if theme := parser.values.get("theme-color"):
        if re.fullmatch(r"#[a-fA-F0-9]{6}", theme):
            colors[theme.lower()] += max(colors.values(), default=0) + 1
    fonts = Counter(name.strip(" \t'\"") for value in re.findall(r"font-family\s*:\s*([^;{}<>]+)", html, re.I)
                    for name in value.split(",") if name.strip())
    logos = list(dict.fromkeys(urljoin(location, entry) for entry in parser.logos
                             if urlsplit(urljoin(location, entry)).scheme in {"http", "https"}))
    return {"status": "needs-brand-review", "source": location,
            "organization_candidate": parser.values.get("og:site_name") or " ".join(parser.title).strip(),
            "color_candidates": [color for color, _ in colors.most_common(12)],
            "font_candidates": [font for font, _ in fonts.most_common(12)], "logo_candidates": logos[:12]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--url")
    source.add_argument("--html", type=Path)
    parser.add_argument("--base-url", help="Resolve relative asset names when using local HTML")
    args = parser.parse_args()
    try:
        if args.url:
            url = urlsplit(args.url)
            if url.scheme not in {"https", "http"} or not url.netloc or url.username:
                raise ValueError("Supply an HTTP or HTTPS website URL without credentials.")
            with urlopen(Request(args.url, headers={"User-Agent": "OmniPDF brand draft"}), timeout=15) as response:
                data = response.read(2_000_001)
                location = response.geturl()
                encoding = response.headers.get_content_charset() or "utf-8"
        else:
            with args.html.open("rb") as stream:
                data = stream.read(2_000_001)
            location, encoding = args.base_url or "", "utf-8"
        if len(data) > 2_000_000:
            raise ValueError("HTML exceeds two megabytes.")
        print(json.dumps(extract(data.decode(encoding, errors="replace"), location), indent=2, ensure_ascii=False))
    except (OSError, ValueError, UnicodeError, LookupError) as error:
        parser.exit(1, f"Brand candidates: {error}\n")


if __name__ == "__main__":
    main()
