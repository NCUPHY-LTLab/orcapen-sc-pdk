-- Keep the resolved Quarto MathJax URL available on math-free pages too.
-- In particular, this preserves a site's pinned version and custom URL.
function Pandoc(doc)
  local html_math_method = PANDOC_WRITER_OPTIONS.html_math_method
  local method = type(html_math_method) == 'table' and html_math_method.method or html_math_method
  local mathjax_url = type(html_math_method) == 'table' and html_math_method.url or nil
  if method ~= 'mathjax' or not mathjax_url then
    mathjax_url = 'https://cdn.jsdelivr.net/npm/mathjax@4/tex-chtml.js'
  end
  local escaped_url = tostring(mathjax_url)
    :gsub('&', '&amp;')
    :gsub('"', '&quot;')
    :gsub('<', '&lt;')
    :gsub('>', '&gt;')
  quarto.doc.include_text('in-header', '<meta name="askr-mathjax-url" content="' .. escaped_url .. '">')

  return doc:walk({
    Div = function(div)
      if not div.classes:includes('askr-link-summary') then return nil end
      local formulas = {}
      div:walk({
        Math = function(math)
          formulas[#formulas + 1] = {
            tex = math.text,
            display = math.mathtype == 'DisplayMath'
          }
        end
      })
      if #formulas == 0 then return nil end

      div.attributes['data-askr-math-count'] = tostring(#formulas)
      if method ~= 'mathjax' or div.identifier ~= '' then
        div.attributes['data-askr-math-tex'] = pandoc.json.encode(formulas)
      end
      return div, false
    end
  })
end
