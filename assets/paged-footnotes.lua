-- Put a Markdown note's paragraphs at its reference, ready for CSS paged media.
-- Run only when producing the HTML intermediate for a printed edition.
function Note(note)
  if FORMAT ~= "html" and FORMAT ~= "html5" then return nil end
  local paragraphs = pandoc.List()
  for _, block in ipairs(note.content) do
    if block.t ~= "Para" and block.t ~= "Plain" then
      error("Paged footnotes support paragraphs and inline formatting. " ..
            "Use the LaTeX route for notes containing block-level " .. block.t .. ".")
    end
    paragraphs:insert(pandoc.Span(block.content, {class = "note-paragraph"}))
  end
  return pandoc.Span(paragraphs, {class = "footnote"})
end
