"""Generate the docs inputs that come from other sources, for both doc editions.

- README's marked installation block and the actual LayerMap source, for Overview
  and Get Started.
- The package version from pyproject.toml: the `version` Quarto variable that pages
  read with `{{< var version >}}`, the version menu manifest and the docs badge.
"""

import ast
import tomllib
from pathlib import Path

# Sized for a five-character version such as 1.2.3; each extra character widens the value box.
BADGE = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" role="img" '
    'aria-label="docs: {version}"><title>docs: {version}</title>'
    '<rect width="{width}" height="20" rx="3" fill="#555"/>'
    '<path d="M35 0h{inner}a3 3 0 0 1 3 3v14a3 3 0 0 1-3 3H35z" fill="#16806a"/>'
    '<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,sans-serif" '
    'font-size="11"><text x="18" y="14">docs</text>'
    '<text x="{center}" y="14">{version}</text></g></svg>\n'
)
MANIFEST = """{{
  "mode": "title",
  "versions": [
    {{"label": "{version}", "root": "/", "latest": true}}
  ]
}}
"""


def write_version_files(root: Path) -> None:
    """Write every docs copy of the current version from pyproject.toml."""
    pyproject = tomllib.loads((root / "pyproject.toml").read_text())
    version = pyproject["project"]["version"]
    docs = root / "docs"
    (docs / "_variables.yml").write_text(f'version: "{version}"\n')
    # The deploy step rewrites this manifest with the archived editions added.
    (docs / "askr-versions.json").write_text(MANIFEST.format(version=version))
    value_width = 56 + 7 * max(0, len(version) - 5)
    (docs / "assets/badges/docs.svg").write_text(
        BADGE.format(
            version=version,
            width=35 + value_width,
            inner=value_width - 3,
            center=35 + value_width // 2,
        )
    )


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text()
    begin = "<!-- overview-install:start -->"
    end = "<!-- overview-install:end -->"
    if readme.count(begin) != 1 or readme.count(end) != 1:
        raise ValueError("README must contain exactly one marked installation block")
    install = readme.split(begin)[1].split(end)[0].strip()
    if not install.startswith("```bash\n") or not install.endswith("```"):
        raise ValueError("README installation block must be a complete bash fence")
    source = (root / "orcapen_sc_pdk/tech.py").read_text()
    layer_map = next(
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.ClassDef) and node.name == "LayerMapOrpenSCPDK"
    )
    fields = {
        node.target.id: node
        for node in layer_map.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    start = fields["D0_BOTTOM_M1_DRAW"].lineno - 1
    stop = fields["D0_D1_UNDER_BUMP"].end_lineno
    excerpt = "\n".join(source.splitlines()[start:stop]) + "\n"
    output = root / "docs/_includes"
    output.mkdir(parents=True, exist_ok=True)
    (output / "_readme-install.md").write_text(install + "\n")
    (output / "_layer-map.py").write_text(excerpt)
    write_version_files(root)


if __name__ == "__main__":
    main()
