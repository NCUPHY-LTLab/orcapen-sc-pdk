import importlib.metadata
import re
import tomllib
import unittest
from pathlib import Path

import yaml

import orcapen_sc_pdk

ROOT = Path(__file__).parents[1]
# pyproject.toml is the only hand-written OrcaPen version. The docs build fills docs
# pages from it; README.md is shown raw by GitHub, so these patterns check it instead.
VERSION = r"(\d+\.\d+\.\d+[0-9A-Za-z.+-]*?)"
# Each pattern names the current OrcaPen version. Release-page links
# (releases/tag/vX) are left out: the Versions page lists past releases with them.
CURRENT_VERSION_PATTERNS = (
    re.compile(r"orcapen-sc-pdk\.git@v" + VERSION + r"[\"'\s`]"),
    re.compile(r"github\.com/NCUPHY-LTLab/orcapen-sc-pdk/(?:blob|tree)/v" + VERSION + r"[/)#\s]"),
    re.compile(r"OrcaPen \*\*" + VERSION + r"\*\*"),
    re.compile(r"`v" + VERSION + r"` release tag"),
    re.compile(r"version command reports `" + VERSION + r"`"),
)


def pyproject_version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def current_versions(text: str) -> list[tuple[int, str]]:
    """Return (line number, version) for each current-version mention in `text`."""
    return [
        (number, match.group(1))
        for number, line in enumerate(text.splitlines(), start=1)
        for pattern in CURRENT_VERSION_PATTERNS
        for match in pattern.finditer(line)
    ]


def readme_and_docs_sources() -> list[Path]:
    docs = sorted(
        path
        for suffix in ("*.md", "*.qmd")
        for path in (ROOT / "docs").rglob(suffix)
        if not path.relative_to(ROOT / "docs").as_posix().startswith(("_", "reference/"))
    )
    return [ROOT / "README.md", *docs]


class VersionSourceTests(unittest.TestCase):
    def test_package_version_comes_from_installed_metadata(self):
        self.assertEqual(orcapen_sc_pdk.__version__, importlib.metadata.version("orcapen-sc-pdk"))
        self.assertEqual(orcapen_sc_pdk.__version__, pyproject_version())
        sources = (ROOT / "orcapen_sc_pdk").rglob("*.py")
        written = [
            str(path.relative_to(ROOT))
            for path in sources
            if re.search(r"^__version__\s*=\s*[\"']", path.read_text(), flags=re.M)
        ]
        self.assertEqual(written, [])

    def test_readme_and_docs_name_the_pyproject_version(self):
        expected = pyproject_version()
        mismatches = [
            f"{path.relative_to(ROOT)}:{number}: found {found}"
            for path in readme_and_docs_sources()
            for number, found in current_versions(path.read_text())
            if found != expected
        ]
        self.assertEqual(
            mismatches, [], f"expected {expected} from pyproject.toml:\n" + "\n".join(mismatches)
        )

    def test_packaged_usage_resources_contain_no_quarto_shortcodes(self):
        # orcapen_build.py copies these sources into the wheel without Quarto, so a
        # shortcode such as {{< var version >}} would reach offline readers raw.
        inventory = tomllib.loads((ROOT / "docs/usage/resources.toml").read_text())
        packaged = [ROOT / item["source"] for item in inventory["resources"]]
        self.assertTrue(packaged)
        with_shortcodes = [
            f"{path.relative_to(ROOT)}:{number}"
            for path in packaged
            for number, line in enumerate(path.read_text().splitlines(), start=1)
            if "{{<" in line
        ]
        self.assertEqual(with_shortcodes, [])

    def test_patterns_find_current_version_mentions_only(self):
        sample = """
uv add "orcapen-sc-pdk @ git+https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git@v9.9.1"
[LICENSE](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/v9.9.2/LICENSE)
[`v9.9.3` tag](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/v9.9.3)
The commands below install OrcaPen **9.9.4** from its `v9.9.5` release tag.
The version command reports `9.9.6`.
| 3.0.0 | [`v3.0.0`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.0) |
[SCGSim](https://github.com/NCUPHY-LTLab/scgsim/blob/v3.0.0rc6/README.md)
uv add "orcapen-sc-pdk @ git+https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git@v$VERSION"
3.0.0 removes or renames some cells and refuses inputs that 2.0.0 accepted.
The preview's package metadata reports `1.0.0`.
"""
        self.assertEqual(
            current_versions(sample),
            [(2, "9.9.1"), (3, "9.9.2"), (4, "9.9.3"), (5, "9.9.4"), (5, "9.9.5"), (6, "9.9.6")],
        )


class DocsVersioningTests(unittest.TestCase):
    def test_case_downloads_have_one_reader_page_per_language(self):
        docs = ROOT / "docs"
        config = yaml.safe_load((docs / "_quarto.yml").read_text())
        menus = str(config["website"]["sidebar"])
        self.assertEqual(menus.count("simulation/downloads.qmd"), 1)
        self.assertNotIn("simulation/recorded-cases.qmd", menus)
        for language in ("", "zh-TW"):
            page = docs / language / "simulation/downloads.qmd"
            text = page.read_text()
            metadata = yaml.safe_load(text.split("---", 2)[1])
            # Retired pages are deleted without redirects (Issue #70).
            self.assertNotIn("aliases", metadata)
            self.assertFalse((page.parent / "recorded-cases.qmd").exists())
            rows = [line for line in text.splitlines() if line.startswith("| ")]
            case_rows = [line for line in rows if "/releases/download/data-" in line]
            self.assertEqual(len(case_rows), 4)
            self.assertTrue(all("Run ID" not in row and "執行識別碼" not in row for row in rows))
            self.assertTrue(
                all("/releases/download/data-" in row.split("|")[-2] for row in case_rows)
            )
            self.assertEqual(sum(row.count("/releases/download/data-") for row in case_rows), 9)
            widths = "[50,20,30]" if language else "[40,30,30]"
            self.assertIn(f': {{tbl-colwidths="{widths}"}}', text)
            self.assertIn("200 nm", text)
            self.assertIn("100 nm", text)
            self.assertNotIn("/blob/v1.0.0/", text)
            self.assertNotIn("/releases/tag/v1.0.0", text)
            self.assertEqual(text.count("SimplePad/evidence/run_set.json)"), 1)

    def test_authored_area_pages_are_in_their_page_lists(self):
        docs = ROOT / "docs"
        config = yaml.safe_load((docs / "_quarto.yml").read_text())

        def entries(items):
            for item in items:
                if isinstance(item, str):
                    yield item
                else:
                    if "href" in item:
                        yield item["href"]
                    yield from entries(item.get("contents", []))

        menus = {
            menu["id"]: set(entries(menu["contents"])) for menu in config["website"]["sidebar"]
        }
        for source in docs.rglob("*"):
            relative = source.relative_to(docs).as_posix()
            if source.suffix not in {".md", ".qmd"} or relative.startswith(
                ("_", "zh-TW/", "reference/")
            ):
                continue
            text = source.read_text()
            if not text.startswith("---\n"):
                continue
            metadata = yaml.safe_load(text.split("---", 2)[1]) or {}
            area = metadata.get("sidebar")
            if isinstance(area, str) and area in menus:
                with self.subTest(page=relative, area=area):
                    self.assertIn(relative, menus[area])

    def test_solver_guides_share_one_section(self):
        docs = ROOT / "docs"
        config = yaml.safe_load((docs / "_quarto.yml").read_text())
        simulation = next(
            menu for menu in config["website"]["sidebar"] if menu["id"] == "simulation"
        )
        expected = [
            "simulation/requirements/electrostatic-capacitance.qmd",
            "simulation/requirements/eigenmode.qmd",
            "simulation/requirements/epr-loss.qmd",
            "simulation/requirements/driven-terminal.qmd",
            "simulation/requirements/q2d-cross-section.qmd",
        ]
        section = next(
            item
            for item in simulation["contents"]
            if isinstance(item, dict) and item.get("section") == "Solve with SCGSim"
        )
        self.assertEqual(
            (section["contents"], [item for item in simulation["contents"] if item in expected]),
            (expected, []),
        )

    def test_pages_workflow_keeps_strict_notebook_check_and_render(self):
        workflows = ROOT / ".github/workflows"
        workflow = (workflows / "docs-build.yml").read_text()
        pages = yaml.safe_load((workflows / "pages.yml").read_text())
        pr = yaml.safe_load((workflows / "pr-ci.yml").read_text())
        build = "./.github/workflows/docs-build.yml"
        self.assertEqual(pages["jobs"]["build"]["uses"], build)
        self.assertEqual(pr["jobs"]["docs"]["uses"], build)
        self.assertIn(
            "uv sync -p 3.12 --locked --no-default-groups --group dev --group docs", workflow
        )
        self.assertIn("scripts/sync_qmd_notebooks.py notebooks/src notebooks", workflow)
        self.assertIn("uv run --group docs quarto render docs --no-execute", workflow)
        self.assertNotIn("--check", workflow)
        self.assertNotIn("just docs", workflow)
        self.assertIn("refs/heads/main", pages["jobs"]["deploy"]["if"])

    def test_required_pr_check_never_skips(self):
        # GitHub counts a skipped required check as passed. So neither orcapen-ci
        # nor a job it needs may depend on the pull request's draft state, and a
        # description edit must not start a run that cancels a complete one.
        pr = yaml.safe_load((ROOT / ".github/workflows/pr-ci.yml").read_text())
        jobs = pr["jobs"]
        aggregate = jobs["orcapen-ci"]
        self.assertEqual(aggregate["if"], "${{ !cancelled() }}")
        self.assertEqual(sorted(aggregate["needs"]), ["docs", "package", "simulation", "tutorials"])
        for name in aggregate["needs"]:
            self.assertNotIn("if", jobs[name], name)
        triggers = pr[True]  # PyYAML reads the `on` key as the boolean True
        self.assertEqual(
            triggers["pull_request"]["types"],
            ["opened", "reopened", "synchronize", "ready_for_review"],
        )

    def test_release_reuses_exact_sha_pages_artifact(self):
        workflow = (ROOT / ".github/workflows/release.yml").read_text()
        self.assertIn("r.head_sha === context.sha", workflow)
        self.assertIn('workflow_id: "pages.yml"', workflow)
        self.assertIn("name: docs-site", workflow)
        self.assertNotIn("quarto render", workflow)
        self.assertNotIn("uv sync", workflow)


if __name__ == "__main__":
    unittest.main()
