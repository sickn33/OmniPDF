-- Shared Markdown layout decisions. Native table, outline and math semantics stay in the writer.
local stringify = pandoc.utils.stringify
local typst = FORMAT == "typst"
local html = FORMAT == "html" or FORMAT == "html5"

local function quote_typst(text)
  return '"' .. text:gsub("\\", "\\\\"):gsub('"', '\\"'):gsub("\n", "\\n"):gsub("\r", "\\r") .. '"'
end

local function comparable_title(value)
  -- Markdown's smart reader may turn the same literal title into curly quotes.
  return (stringify(value):gsub("‘", "'"):gsub("’", "'"):gsub("“", '"'):gsub("”", '"'))
end

local function elevate_chapter_groups(blocks, chapter, title_in_body)
  local out = pandoc.List()
  for _, block in ipairs(blocks) do
    local contains_chapter = false
    if block.t == "Div" and not block.classes:includes("cover") then
      block:walk({Header = function(header)
        if header.level == chapter or (title_in_body and header.level == 1) then
          contains_chapter = true
        end
      end})
    end
    if contains_chapter then
      -- Pandoc wraps a Div in a Typst block. Page breaks require page flow.
      if block.identifier ~= "" or #block.attributes > 0
          or block.classes:includes("takeaway") or block.classes:includes("keeping-together") then
        error("Move the chapter heading outside its named, attributed or unbreakable Div for Typst pagination.")
      end
      if block.classes:includes("page-start") then
        out:insert(pandoc.RawBlock("typst", "#pagebreak(weak: true)"))
      end
      out:extend(elevate_chapter_groups(block.content, chapter, title_in_body))
    else
      out:insert(block)
    end
  end
  return out
end

local function style_table(tbl)
  local count = #tbl.colspecs
  if count < 2 then return end
  -- Pandoc uses separator lengths as proportions. For pipe tables with one
  -- line per cell, let the recurring content temper that arbitrary width.
  local scores = {}
  for i = 1, count do scores[i] = {} end
  local simple = true
  local function rows(group)
    for _, row in ipairs(group) do
      for i, cell in ipairs(row.cells) do
        if cell.col_span ~= 1 or cell.row_span ~= 1 or #cell.contents > 1 then
          simple = false
        end
        local size = utf8.len(stringify(cell)) or 0
        table.insert(scores[i], size)
      end
    end
  end
  rows(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do
    rows(body.head)
    rows(body.body)
  end
  rows(tbl.foot.rows)
  if not simple then return end
  local sum, widths = 0, {}
  for i, values in ipairs(scores) do
    table.sort(values)
    local observed = values[math.max(1, math.ceil(#values * 0.8))] or 0
    local max = values[#values] or 0
    -- Include each column's inset in its proportional budget. Capping the
    -- prose demand reserves room for compact labels, numbers and units.
    widths[i] = 3 + math.max(7, math.min(31, observed), math.min(21, max))
    sum = sum + widths[i]
  end
  for i, spec in ipairs(tbl.colspecs) do
    local alignment = spec[1] == "AlignDefault" and "AlignLeft" or spec[1]
    tbl.colspecs[i] = {alignment, widths[i] / sum}
  end
  return tbl
end

-- Keep native Pandoc children so links, notes and inline formatting reach
-- the document writer in the same pass as the surrounding prose.
local function wrapped(opening, children, closing)
  local blocks = pandoc.List({pandoc.RawBlock("typst", opening)})
  blocks:extend(children)
  blocks:insert(pandoc.RawBlock("typst", closing or "]"))
  return blocks
end

-- Accept both block entries and ordinary Markdown lists inside collections.
local function entries(div)
  local items = pandoc.List()
  for _, block in ipairs(div.content) do
    if block.t == "BulletList" or block.t == "OrderedList" then
      items:extend(block.content)
    else
      items:insert({block})
    end
  end
  return items
end

local function tag_row(div)
  local row = pandoc.List()
  local function add(label)
    if #label == 0 then return end
    if #row > 0 then row:insert(pandoc.Space()) end
    if typst then
      row:insert(pandoc.RawInline("typst", "#tag-pill["))
      row:extend(label)
      row:insert(pandoc.RawInline("typst", "]"))
    else
      row:insert(pandoc.Span(label, {class = "tag", role = "listitem"}))
    end
  end
  for _, item in ipairs(entries(div)) do
    local label = pandoc.List()
    local inlines = pandoc.utils.blocks_to_inlines(item)
    local spans_only = #inlines > 0 and inlines:find_if(function(inline)
      return inline.t ~= "Span" and inline.t ~= "Space" and inline.t ~= "SoftBreak"
    end) == nil
    for _, inline in ipairs(inlines) do
      if spans_only then
        if inline.t == "Span" then add({inline}) end
      elseif inline.t == "LineBreak" or inline.t == "SoftBreak" then
        add(label)
        label = pandoc.List()
      else
        label:insert(inline)
      end
    end
    add(label)
  end
  div.content = {html and pandoc.Para(row) or pandoc.Plain(row)}
  if html then div.attributes.role = "list" end
  return div
end

local function editorial_div(div)
  local classes = div.classes
  if classes:includes("cover") then
    if typst then
      -- Keep the page break in page flow and preserve the original Div anchor.
      return wrapped("#cover-block[", {pandoc.Div(div.content, div.attr)})
    elseif html then
      div.classes:insert("section")
      return div
    end
  elseif classes:includes("deck") and typst then
    div.content = wrapped("#deck-line[", div.content)
    return div
  elseif classes:includes("steps") or classes:includes("timeline") then
    if #div.content ~= 1 or div.content[1].t ~= "OrderedList" then
      div.content = {pandoc.OrderedList(entries(div))}
    end
    if typst then div.content = wrapped("#steps-block[", div.content) end
    return div
  elseif classes:includes("checklist") then
    if #div.content ~= 1 or div.content[1].t ~= "BulletList" then
      div.content = {pandoc.BulletList(entries(div))}
    end
    if typst then div.content = wrapped("#checklist-block[", div.content) end
    return div
  elseif classes:includes("comparison") then
    if html then
      div.attributes.role = "list"
      div.content = div.content:map(function(child)
        return pandoc.Div({child}, {class = "comparison-panel", role = "listitem"})
      end)
    elseif typst then
      local cells = pandoc.List()
      for _, child in ipairs(div.content) do
        cells:extend(wrapped("[", {child}, "],"))
      end
      div.content = wrapped("#comparison-grid(", cells, ")")
    end
    return div
  elseif classes:includes("cards") then
    if html then
      div.attributes.role = "list"
      div.content = div.content:map(function(child)
        return pandoc.Div({child}, {class = "card", role = "listitem"})
      end)
    elseif typst then
      local cells = pandoc.List()
      for _, child in ipairs(div.content) do
        cells:extend(wrapped("[", {child}, "],"))
      end
      div.content = wrapped("#card-grid(", cells, ")")
    end
    return div
  elseif classes:includes("tags") and (html or typst) then
    return tag_row(div)
  end

  if classes:includes("kpi") and div.content[1] then
    local first = div.content[1]
    if first.t == "Para" or first.t == "Plain" then
      local lines = pandoc.List()
      local value = pandoc.List()
      for _, inline in ipairs(first.content) do
        if inline.t == "LineBreak" or inline.t == "SoftBreak" then
          lines:insert(pandoc.Para(value))
          value = pandoc.List()
        else
          value:insert(inline)
        end
      end
      lines:insert(pandoc.Para(value))
      div.content:remove(1)
      lines:extend(div.content)
      div.content = lines
      first = lines[1]
    end
    if typst then
      div.content:remove(1)
      local content = wrapped("#metric-value[", {first})
      content:extend(div.content)
      div.content = wrapped("#metric-item[", content)
    end
    return div
  end

  if typst and (classes:includes("metrics") or classes:includes("two-column")) then
    local metrics = classes:includes("metrics")
    local count = #div.content
    if count == 2 or (metrics and count == 3) then
      local cells = pandoc.List()
      for _, panel in ipairs(div.content) do
        if panel.t ~= "Div" or (metrics and not panel.classes:includes("kpi")) then return end
        cells:extend(wrapped("[", {panel}, "],"))
      end
      div.content = wrapped("#grid(columns: (1fr,) * " .. count .. ", column-gutter: 12pt,", cells, ")")
    end
    if metrics then
      return wrapped("#block(above: 12pt, below: 14pt)[", {div})
    end
    return div
  end

  local helpers = {
    {"executive-summary", "summary-block"}, {"key-finding", "finding-block"},
    {"pullquote", "pull-quote"}, {"source", "source-credit"}, {"attribution", "source-credit"},
    {"note", "note-block"}, {"callout", "note-block"},
    {"warning", "warning-block"}, {"tip", "tip-block"}
  }
  for _, style in ipairs(helpers) do
    if classes:includes(style[1]) then
      if typst then
        div.content = wrapped("#" .. style[2] .. "[", div.content)
      elseif html and (style[1] == "executive-summary" or style[1] == "key-finding") then
        div.classes:insert("section")
      elseif html and style[1] == "pullquote" then
        div.attributes.role = div.attributes.role or "blockquote"
      elseif html and (style[1] == "note" or style[1] == "callout" or style[1] == "warning" or style[1] == "tip") then
        div.attributes.role = div.attributes.role or "note"
      end
      return div
    end
  end
end

local function ruled_table(tbl)
  tbl = style_table(tbl) or tbl
  if not typst then return tbl end
  local headers = #tbl.head.rows
  local rows = headers + #tbl.foot.rows
  for _, body in ipairs(tbl.bodies) do
    rows = rows + #body.head + #body.body
  end
  return wrapped("#ruled-table(" .. headers .. ", " .. rows .. ")[", {tbl})
end

function Pandoc(doc)
  local meta = doc.meta
  local profile = meta["omni-profile"] and stringify(meta["omni-profile"])
  local typst_chapters = typst and (profile == "book" or profile == "thesis")
  local dedicated_title = profile == "letter" or profile == "thesis" or profile == "scientific-article"
    or profile == "invoice" or profile == "slides"
  local first = doc.blocks[1]
  if typst_chapters then
    while first and first.t == "Div" and not first.classes:includes("page-start") and not first.classes:includes("cover") do
      first = first.content[1]
    end
  end
  local chapter = 1
  local h1s, h2s = 0, 0
  doc:walk({Header = function(header)
    if header.level == 1 then h1s = h1s + 1 end
    if header.level == 2 then h2s = h2s + 1 end
  end})
  local title_in_body = first and first.t == "Header" and first.level == 1
    and ((not meta.title and h1s == 1) or (meta.title and comparable_title(meta.title) == comparable_title(first)))
  if title_in_body and h1s == 1 and h2s > 0 then chapter = 2 end
  if dedicated_title and h1s == 0 and h2s > 0 then chapter = 2 end
  if typst_chapters then
    doc.blocks = elevate_chapter_groups(doc.blocks, chapter, title_in_body)
    first = doc.blocks[1]
  end
  local frontmatter = meta.kicker or meta.deck or meta.subtitle or meta.author or meta.date or meta.abstract
  local study_guide = meta["theme-style"] and stringify(meta["theme-style"]) == "study-guide"
  if profile == "report" and meta["omni-styled"] and (typst or study_guide) then frontmatter = true end
  local editorial_title = typst or (html and (profile == "report" or profile == "book"))
  if dedicated_title or (editorial_title and title_in_body and frontmatter) then
    if title_in_body then
      meta.title = pandoc.MetaInlines({pandoc.Span(first.content, first.attr)})
      doc.blocks:remove(1)
      title_in_body = false
    elseif not meta.title then
      meta.title = meta["omni-fallback-title"]
      meta.pagetitle = meta.title
      meta["omni-title"] = meta.title
    end
  end
  if title_in_body then
    first.classes:insert("document-title")
    first.classes:insert("unlisted")
    meta.title = nil
  end
  meta["omni-chapter-level"] = pandoc.MetaString(tostring(chapter))
  if html and meta["omni-running-head"] then
    local title = stringify(meta.pagetitle)
    local escaped = title:gsub("&", "&amp;"):gsub('"', "&quot;"):gsub("<", "&lt;"):gsub(">", "&gt;")
    meta["omni-running-title"] = pandoc.MetaInlines({pandoc.RawInline("html", escaped)})
  end

  -- These source groups express page boundaries independently of the heading text.
  local new_sheet = {
    report = "decision-evidence",
    contract = "contract-execution",
    cv = "cv-publications",
    ["large-print"] = "reading-sheet",
  }
  local function begins_sheet(block)
    if block.t ~= "Div" then return false end
    local section_class = new_sheet[profile]
    return block.classes:includes("page-start")
      or (section_class and block.classes:includes(section_class))
  end

  local want_toc = meta["omni-toc"] ~= nil
  local book = profile == "book"
  local opening = false
  local marked = false
  local recto_marker = pandoc.RawBlock("typst", "#metadata(none) <omni-recto>")
  local out = pandoc.List()
  local function append_toc()
    local depth = tonumber(stringify(meta["omni-toc"]))
    local headings = pandoc.List()
    doc:walk({Header = function(header)
      if header.level <= depth and not header.classes:includes("unlisted") then
        headings:insert(header)
      end
    end})
    if #headings == 0 then return end
    if typst then
      out:insert(pandoc.RawBlock("typst", "#outline(depth: " .. depth .. ")"))
    elseif html then
      local contents = pandoc.structure.table_of_contents(headings, {toc_depth = depth})
      out:insert(pandoc.RawBlock("html", '<nav id="TOC" role="doc-toc">'))
      out:insert(pandoc.Header(2, meta["toc-title"], {class = "toc-title"}))
      out:insert(contents)
      out:insert(pandoc.RawBlock("html", "</nav>"))
    end
  end
  local starts_with_cover = first and first.t == "Div" and first.classes:includes("cover")
  if want_toc and not title_in_body and not starts_with_cover then append_toc() end

  for i, block in ipairs(doc.blocks) do
    if block.t ~= "Header" then
      block = block:walk({Header = function(header)
        if header.level == chapter then header.classes:insert("chapter-opening") end
        return header
      end})
    end
    local is_chapter = block.t == "Header" and block.level == chapter and not (i == 1 and title_in_body)
    local table_after = block.t == "Header" and doc.blocks[i + 1]
    local wide = block.t == "Table" and #block.colspecs >= 8
    if is_chapter then
      block.classes:insert("chapter-opening")
      if html and profile == "slides" and not opening and meta["omni-inline-slide-title"] then
        block.classes:insert("first-slide")
      end
      if typst and book and opening then
        if not marked then out:insert(recto_marker) end
        out:insert(pandoc.RawBlock("typst", '#pagebreak(weak: true, to: "odd")'))
      end
      if typst and profile == "thesis" then
        out:insert(pandoc.RawBlock("typst", "#pagebreak(weak: true)"))
      end
      opening = true
    end

    if table_after and table_after.t == "Table" and #table_after.colspecs >= 8 and not (i == 1 and title_in_body) then
      if typst then out:insert(pandoc.RawBlock("typst", "#wide-table-page()[")) end
      if html then out:insert(pandoc.RawBlock("html", '<div class="wide-table">')) end
    elseif wide and (i == 1 or doc.blocks[i - 1].t ~= "Header" or (i == 2 and title_in_body)) then
      if typst then out:insert(pandoc.RawBlock("typst", "#wide-table-page()[")) end
      if html then out:insert(pandoc.RawBlock("html", '<div class="wide-table">')) end
    end

    marked = false
    if typst and begins_sheet(block) then
      out:insert(pandoc.RawBlock("typst", "#pagebreak(weak: true)"))
    end
    out:insert(block)
    if wide then
      if typst then
        local following = doc.blocks[i + 1]
        if book and following and following.t == "Header" and following.level == chapter then
          out:insert(recto_marker)
          marked = true
        end
        out:insert(pandoc.RawBlock("typst", "]"))
      end
      if html then out:insert(pandoc.RawBlock("html", "</div>")) end
    end
    if i == 1 and (title_in_body or starts_with_cover) and want_toc then append_toc() end
  end
  doc.blocks = out

  -- Process spans before descending into their Math child, since the span
  -- carries the author's localized spoken description of the equation.
  doc = doc:walk({
    traverse = "topdown",
    Div = function(div)
      if html and profile == "poster" and div.classes:includes("poster-evidence") then
        div.content = div.content:map(function(block)
          if block.t == "Table" then
            return pandoc.Div({block}, {class = "poster-data"})
          end
          return block
        end)
        return div
      end
      if typst and (div.classes:includes("takeaway") or div.classes:includes("keeping-together")) then
        local opening = div.classes:includes("takeaway") and "#takeaway-block()[" or "#block(breakable: false)["
        local blocks = pandoc.List({pandoc.RawBlock("typst", opening)})
        blocks:extend(div.content)
        blocks:insert(pandoc.RawBlock("typst", "]"))
        div.content = blocks
        return div
      end
    end,
    Span = function(span)
      local math = span.content[1]
      local alt = span.attributes.alt
      if typst and #span.content == 1 and math.t == "Math" and alt and alt:match("%S") then
        local native = pandoc.write(pandoc.Pandoc({pandoc.Plain({math})}), "typst"):match("^%s*%$(.*)%$%s*$")
        if not native then error("Pandoc could not convert equation: " .. math.text) end
        local display = math.mathtype == "DisplayMath" and "true" or "false"
        return pandoc.RawInline("typst", "#math.equation(block: " .. display ..
          ", alt: " .. quote_typst(alt) .. ", $" .. native:gsub("^%s+", ""):gsub("%s+$", "") .. "$.body)"), false
      end
    end,
    Math = function(math)
      if html then
        error("WeasyPrint requires pre-rendered equations with alternative text for this source.")
      end
      if typst then
        local native = pandoc.write(pandoc.Pandoc({pandoc.Plain({math})}), "typst")
        if not native:match("^%s*%$.*%$%s*$") then
          error("Pandoc could not convert equation: " .. math.text)
        end
      end
    end,
  })
  return doc:walk({Table = ruled_table, Div = editorial_div})
end
