-- Embed the project-local version manifest so the selector can be ready at
-- first paint. The browser still fetches the deployed manifest as authority.
local function text(value)
  return value and pandoc.utils.stringify(value) or nil
end

local function manifest_ancestors(doc)
  local configured = doc.meta.askr and doc.meta.askr['version-manifest-up']
  if configured == nil then return 0 end
  local value = text(configured)
  if not value or not value:match('^%d+$') or tonumber(value) > 32 then
    error('askr.version-manifest-up: expected an integer from 0 to 32.')
  end
  return tonumber(value)
end

local function read_project_manifest(project_dir, ancestors)
  if not project_dir then return nil end
  local base = project_dir
  for _ = 1, ancestors do base = pandoc.path.join({base, '..'}) end
  local path = pandoc.path.normalize(pandoc.path.join({base, 'askr-versions.json'}))
  local file = io.open(path, 'rb')
  if not file then return nil end
  local contents = file:read('*a')
  file:close()
  if not contents or contents == '' then return nil end
  local ok, data = pcall(quarto.json.decode, contents)
  if not ok or type(data) ~= 'table' or type(data.versions) ~= 'table' or
     type(data.versions[1]) ~= 'table' then return nil end
  return contents:gsub('<', '\\u003c')
end

function Pandoc(doc)
  if not quarto.doc.is_format('html:js') then return doc end
  local ancestors = manifest_ancestors(doc)
  local project_dir = quarto.project and quarto.project.directory
  local contents = read_project_manifest(project_dir, ancestors)
  quarto.doc.include_text('after-body', '<template id="askr-version-config" data-up="' ..
    tostring(ancestors) .. '"></template>')
  if contents then
    quarto.doc.include_text('after-body', '<script type="application/json" id="askr-versions-local">' ..
      contents .. '</script>')
  end
  return doc
end
