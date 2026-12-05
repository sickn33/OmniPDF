"""Inventory static HTML content without invoking a second renderer."""
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
import re


VOID = set("area base br col embed hr img input link meta param source track wbr".split())
HEADINGS = set("h1 h2 h3 h4 h5 h6".split())
GROUPS = set("address article aside body div footer header html main nav section".split())
INLINES = set("a abbr b bdi bdo cite del dfn em i ins kbd label mark q s samp small span strong sub sup time u var".split())
BLOCKS = GROUPS | HEADINGS | set("blockquote dd dl dt figure form hr ol p pre table ul".split())
INERT = set("base head link meta script style template title".split())
HEAD_CONTENT = INERT | {"noscript"}
TABLE_GROUPS = {"thead", "tbody", "tfoot"}
ATTR = ["", [], []]


@dataclass
class Element:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)


def logical_width(rows):
    """Count grid columns after expanding spans, including those carried by earlier rows."""
    active = {}
    width = 0
    for spans in rows:
        column = 0
        for row_span, col_span in spans:
            while active.get(column):
                column += 1
            start, placed = column, 0
            while placed < col_span:
                if not active.get(column):
                    placed += 1
                column += 1
            if row_span > 1:
                for index in range(start, column):
                    active[index] = row_span
            width = max(width, column)
        for index in [index for index, remaining in active.items()]:
            active[index] -= 1
            if active[index] <= 0:
                del active[index]
    return width


class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = [Element("body")]
        self.manual = Counter()

    def close_optional(self, tags, boundaries):
        for index in range(len(self.stack) - 1, 0, -1):
            tag = self.stack[index].tag
            if tag in boundaries:
                break
            if tag in tags:
                del self.stack[index:]
                break

    def handle_starttag(self, tag, attrs):
        if tag not in HEAD_CONTENT:
            self.close_optional({"head"}, {"noscript", "script", "style", "template", "title"})
        if tag in BLOCKS or tag == "li":
            self.close_optional({"p"}, {"table", "template"})
        if tag == "li":
            self.close_optional({"li"}, {"ol", "ul"})
        if tag in {"dt", "dd"}:
            self.close_optional({"dt", "dd"}, {"dl"})
        if tag in TABLE_GROUPS | {"tr", "td", "th"}:
            self.close_optional({"td", "th"}, {"table"})
        if tag in TABLE_GROUPS | {"tr"}:
            self.close_optional({"tr", "colgroup"}, {"table"})
        if tag in TABLE_GROUPS:
            self.close_optional(TABLE_GROUPS, {"table"})
        node = Element(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)
        if tag == "style" or (tag == "link" and "stylesheet" in (node.attrs.get("rel") or "").lower().split()):
            self.manual["HTML stylesheet effects and generated content"] += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        self.close_optional({tag}, set())

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def ast(kind, content=None):
    return {"t": kind, "c": content}


class Inventory:
    def __init__(self, manual):
        self.manual = manual

    def deferred(self, node):
        self.manual[f"HTML <{node.tag}> content"] += 1
        return ast("Null")

    def inline(self, node):
        if isinstance(node, str):
            return [ast("Str", node)]
        if node.tag in INERT:
            return []
        if node.tag == "br":
            return [ast("LineBreak")]
        if node.tag == "wbr":
            return []
        if node.tag not in INLINES | {"code"} or node.tag in {"q", "bdo"}:
            return [self.unsupported_inline(node)]
        children = [inline for child in node.children for inline in self.inline(child)]
        if node.tag == "a" and node.attrs.get("href"):
            return [ast("Link", [ATTR, children, [node.attrs["href"].strip(), ""]])]
        return children

    def unsupported_inline(self, node):
        self.deferred(node)
        return ast("RawInline", ["html", ""])

    def blocks(self, children):
        result, inlines = [], []
        for node in children:
            if isinstance(node, str) or node.tag in INLINES | VOID | {"code", "svg", "picture"} and node.tag != "hr":
                inlines.extend(self.inline(node))
            elif node.tag not in INERT:
                if inlines:
                    result.append(ast("Plain", inlines))
                    inlines = []
                result.extend(self.block(node))
        if inlines:
            result.append(ast("Plain", inlines))
        return result

    def block(self, node):
        tag = node.tag
        if tag in GROUPS:
            return self.blocks(node.children)
        if tag in HEADINGS:
            inlines = [inline for child in node.children for inline in self.inline(child)]
            return [ast("Header", [int(tag[1]), ATTR, inlines])]
        if tag in {"p", "dt", "dd"}:
            return self.blocks(node.children)
        if tag == "blockquote":
            return [ast("BlockQuote", self.blocks(node.children))]
        if tag in {"ol", "ul", "dl"}:
            items = [self.blocks(child.children) for child in node.children
                     if isinstance(child, Element) and child.tag in {"li", "dt", "dd"}]
            return [ast("BulletList", items)]
        if tag == "table":
            return [self.table(node)]
        if tag == "hr":
            return [ast("HorizontalRule")]
        return [self.deferred(node)]

    def table(self, node):
        groups = {name: [] for name in ("thead", "tbody", "tfoot")}
        caption = []
        for child in node.children:
            if isinstance(child, str):
                if child.strip():
                    return self.deferred(node)
            elif child.tag == "caption":
                caption.extend(self.blocks(child.children))
            elif child.tag == "tr":
                groups["tbody"].append(child)
            elif child.tag in TABLE_GROUPS:
                groups[child.tag].extend(child.children)
            elif child.tag != "colgroup" and child.tag not in INERT:
                return self.deferred(node)
        if not groups["thead"]:
            first = next((child for child in groups["tbody"] if isinstance(child, Element)), None)
            cells = [child for child in first.children if isinstance(child, Element)] if first is not None else []
            if cells and all(cell.tag == "th" and cell.attrs.get("scope") not in {"row", "rowgroup"} for cell in cells):
                groups["tbody"].remove(first)
                groups["thead"].append(first)
        width = 0
        rows = {}
        for group, children in groups.items():
            rows[group] = []
            for row in children:
                if isinstance(row, str) and not row.strip():
                    continue
                if not isinstance(row, Element) or row.tag != "tr":
                    return self.deferred(node)
                cells = []
                for cell in row.children:
                    if isinstance(cell, str) and not cell.strip():
                        continue
                    if not isinstance(cell, Element) or cell.tag not in {"th", "td"}:
                        return self.deferred(node)
                    spans = [cell.attrs.get(key, "1") for key in ("rowspan", "colspan")]
                    if any(not value or not re.fullmatch(r"[1-9][0-9]{0,2}", value) for value in spans):
                        return self.deferred(node)
                    cells.append([ATTR, ast("AlignDefault"), *map(int, spans), self.blocks(cell.children)])
                rows[group].append([ATTR, cells])
        for group in rows:
            width = max(width, logical_width([[cell[2], cell[3]] for cell in row[1]] for row in rows[group]))
        specs = [[ast("AlignDefault"), ast("ColWidthDefault")] for _ in range(width)]
        return ast("Table", [ATTR, [None, caption], specs, [ATTR, rows["thead"]],
                             [[ATTR, 0, [], rows["tbody"]]], [ATTR, rows["tfoot"]]])


def read_html(source):
    """Return a Pandoc-shaped inventory plus HTML regions needing manual review."""
    document = Document()
    document.feed(source.read_text(encoding="utf-8-sig"))
    document.close()
    content = Inventory(document.manual).blocks(document.stack[0].children)
    return {"meta": {}, "blocks": content}, document.manual
