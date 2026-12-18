"""Every script that reads the package version accepts a release candidate.

A MAJOR release starts with a preparation PR that sets pyproject.toml to
X.Y.ZrcN (docs/releasing.md). These tests run each reader of that version with
3.1.0rc1, the way CI or the release workflow runs it, so such a PR cannot fail
on the version's format.
"""

import importlib.util
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

from scripts.build_overview_snippets import write_version_files
from scripts.check_pinned_links import find_pinned_links, is_own_current_version
from tests.test_docs_versioning import current_versions, pyproject_version

ROOT = Path(__file__).parents[1]
RC = "3.1.0rc1"
EARLIER = "3.0.1"  # a final release below 3.1.0, listed as an earlier edition
OWN = "https://github.com/NCUPHY-LTLab/orcapen-sc-pdk"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    sys.modules[name] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


RELEASE_TAG = load("release_tag", ROOT / ".github/scripts/release_tag.py")


def run_script(*arguments: str) -> None:
    subprocess.run([sys.executable, *arguments], check=True, cwd=ROOT, capture_output=True)


def write_site(root: Path, label: str) -> None:
    (root / "en").mkdir(parents=True)
    (root / "index.html").write_text(f"{label} zh")
    (root / "en/index.html").write_text(f"{label} en")


class ReleaseCandidateVersionTests(unittest.TestCase):
    def test_release_tag_accepts_an_rc_on_develop(self):
        release = RELEASE_TAG.parse_tag(f"v{RC}")
        self.assertEqual((release.kind, release.version, release.branch), ("rc", RC, "develop"))
        self.assertEqual(RELEASE_TAG.check(release, RC, "a" * 40, "a" * 40), [])

    def test_an_rc_sorts_with_its_final_release(self):
        self.assertEqual(RELEASE_TAG.release_number(RC), (3, 1, 0))
        self.assertLess(RELEASE_TAG.release_number(EARLIER), RELEASE_TAG.release_number(RC))
        self.assertFalse(RELEASE_TAG.is_final(RC))
        self.assertTrue(RELEASE_TAG.is_final(EARLIER))

    def test_docs_build_fetches_and_assembles_an_rc(self):
        # The same two commands docs-build.yml runs, with the RC as the version.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            history = root / "history.json"
            history.write_text("[]")
            prepared = root / "prepared.json"
            run_script(
                "scripts/fetch_previous_docs_release.py",
                str(history),
                str(root / "assets"),
                "--current-version",
                RC,
                "--output-manifest",
                str(prepared),
            )
            write_site(root / "site", "current")
            run_script(
                "scripts/assemble_docs_release.py",
                str(root / "site"),
                str(root / "out"),
                "--version",
                RC,
                "--source-sha",
                "a" * 40,
                "--history-manifest",
                str(prepared),
            )
            release = json.loads((root / "out/docs-release.json").read_text())
        self.assertEqual(release["packageVersion"], RC)

    def test_earlier_final_releases_are_editions_of_an_rc(self):
        fetcher = load(
            "fetch_previous_docs_release", ROOT / "scripts/fetch_previous_docs_release.py"
        )
        assembler = load("assemble_docs_release", ROOT / "scripts/assemble_docs_release.py")
        row = {"version": EARLIER, "tag": f"v{EARLIER}", "asset": "docs-site.tar.gz"}
        self.assertEqual(len(fetcher.validate_rows([{**row, "sha256": "0" * 64}], RC)), 1)
        for later in ("3.1.0", "3.1.0rc1", "3.0.2rc1"):
            with self.subTest(history=later), self.assertRaises(ValueError):
                fetcher.validate_rows([{**row, "version": later, "sha256": "0" * 64}], RC)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            write_site(root / "site", "current")
            write_site(root / "earlier", "earlier")
            archive = root / "earlier.tar.gz"
            with tarfile.open(archive, "w:gz") as tf:
                tf.add(root / "earlier", arcname=".")
            base = f"https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v{EARLIER}/"
            manifest = root / "prepared.json"
            manifest.write_text(
                json.dumps(
                    [
                        {
                            "version": EARLIER,
                            "archive": str(archive),
                            "home": base,
                            "english_home": base + "en/",
                        }
                    ]
                )
            )
            assembler.assemble(root / "site", root / "out", RC, "b" * 40, None, manifest)
            menu = json.loads((root / "out/askr-versions.json").read_text())["versions"]
            earlier_menu = json.loads((root / f"out/v{EARLIER}/askr-versions.json").read_text())[
                "versions"
            ]
        self.assertEqual([entry["label"] for entry in menu], [RC, EARLIER])
        self.assertEqual([entry["label"] for entry in earlier_menu], [EARLIER, RC])

    def test_docs_version_files_name_the_rc(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "docs/assets/badges").mkdir(parents=True)
            (root / "pyproject.toml").write_text(f'[project]\nversion = "{RC}"\n')
            write_version_files(root)
            variables = (root / "docs/_variables.yml").read_text()
            menu = json.loads((root / "docs/askr-versions.json").read_text())
            badge = (root / "docs/assets/badges/docs.svg").read_text()
        self.assertEqual(variables, f'version: "{RC}"\n')
        self.assertEqual(menu["versions"], [{"label": RC, "root": "/", "latest": True}])
        self.assertIn(f"docs: {RC}", badge)

    def test_pinned_links_read_the_rc_from_the_shortcode(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "docs").mkdir()
            (root / "pyproject.toml").write_text(f'[project]\nversion = "{RC}"\n')
            (root / "README.md").write_text("")
            (root / "docs/a.md").write_text(f"[tag]({OWN}/tree/v{{{{< var version >}}}})\n")
            urls = [link.url for link in find_pinned_links(root)]
        self.assertEqual(urls, [f"{OWN}/tree/v{RC}"])
        self.assertTrue(is_own_current_version(urls[0], RC))

    def test_version_test_reads_a_readme_written_for_the_rc(self):
        current = pyproject_version()
        readme = (ROOT / "README.md").read_text()
        mentions = current_versions(readme)
        self.assertTrue(mentions)
        rc_mentions = current_versions(readme.replace(current, RC))
        self.assertEqual([version for _, version in rc_mentions], [RC] * len(mentions))


if __name__ == "__main__":
    unittest.main()
