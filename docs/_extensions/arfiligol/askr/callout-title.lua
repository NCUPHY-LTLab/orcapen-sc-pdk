-- Quarto copies the raw title attribute onto its rendered outer Div, even though
-- the formatted title already appears in .callout-title-container. Remove only
-- that duplicate from titled callouts after Quarto has rendered the native node.
function Div(div)
  if div.classes:includes('callout') and div.classes:includes('callout-titled') then
    div.attributes.title = nil
    return div
  end
end
