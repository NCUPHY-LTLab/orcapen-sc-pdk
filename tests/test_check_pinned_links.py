import tempfile
import unittest
from pathlib import Path

from scripts.check_pinned_links import find_pinned_links, is_own_current_version, is_pinned

SHA = "e841f5b185ea99e7f54509a54ffb492328e0ce8a"


class PinnedLinkTests(unittest.TestCase):
    def test_fixed_versions_are_pinned(self):
        pinned = [
            "https://github.com/o/r/tree/v3.0.0rc6",
            "https://github.com/o/r/blob/v4.1.0/docs/a.qmd",
            f"https://github.com/o/r/blob/{SHA}/a.py#L1-L9",
            "https://github.com/o/r/releases/tag/data-2026.11.01-r1",
            "https://github.com/o/r/releases/download/data-2026.11.01-r1/a.tar.gz.part001",
            "https://o.github.io/r/v4.1.0/docs/start/why.html",
            "https://github.com/o/r/tree/0.11.0",
            f"https://github.com/o/r/commit/{SHA}",
            f"https://github.com/o/r/archive/{SHA}.zip",
            "https://github.com/o/r/archive/refs/tags/v1.0.0.tar.gz",
        ]
        self.assertTrue(all(is_pinned(url) for url in pinned))

    def test_moving_targets_are_not_pinned(self):
        moving = [
            "https://github.com/o/r/blob/main/a.py",
            "https://github.com/o/r/tree/develop",
            "https://github.com/o/r/issues/4",
            "https://github.com/o/r/releases/latest",
            "https://github.com/o/r/archive/main.zip",
            "https://github.com/o/r/commit/abc1234",
            "https://o.github.io/r/",
            "https://example.com/v1/page",
        ]
        self.assertFalse(any(is_pinned(url) for url in moving))

    def test_links_are_found_with_file_and_line(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "docs" / "zh-TW").mkdir(parents=True)
            (root / "pyproject.toml").write_text('[project]\nversion = "1.0.0"\n')
            (root / "README.md").write_text("intro\n[x](https://github.com/o/r/tree/main)\n")
            (root / "docs" / "a.qmd").write_text(
                "text\nsee [s](https://github.com/o/r/blob/v1.2.3/f.qmd), and\nhttps://o.github.io/r/v2.0.0/en/.\n"
            )
            (root / "docs" / "zh-TW" / "b.md").write_text(
                f"[c](https://github.com/o/r/tree/{SHA})（英文）"
            )
            (root / "docs" / "ignored.txt").write_text("https://github.com/o/r/tree/v9.9.9")
            found = [(str(link.path), link.line, link.url) for link in find_pinned_links(root)]
        self.assertEqual(
            found,
            [
                ("docs/a.qmd", 2, "https://github.com/o/r/blob/v1.2.3/f.qmd"),
                ("docs/a.qmd", 3, "https://o.github.io/r/v2.0.0/en/"),
                ("docs/zh-TW/b.md", 1, f"https://github.com/o/r/tree/{SHA}"),
            ],
        )

    def test_version_shortcode_becomes_the_pyproject_version(self):
        own = "https://github.com/NCUPHY-LTLab/orcapen-sc-pdk"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "docs").mkdir()
            (root / "pyproject.toml").write_text('[project]\nversion = "3.0.2"\n')
            (root / "README.md").write_text("")
            (root / "docs" / "a.md").write_text(
                f"[tag]({own}/tree/v{{{{< var version >}}}})\n"
                f"[license]({own}/blob/v{{{{<var version>}}}}/LICENSE)\n"
            )
            found = [link.url for link in find_pinned_links(root)]
        self.assertEqual(found, [f"{own}/tree/v3.0.2", f"{own}/blob/v3.0.2/LICENSE"])
        self.assertTrue(all(is_own_current_version(url, "3.0.2") for url in found))

    def test_only_this_repositorys_current_version_is_skippable(self):
        own = "https://github.com/NCUPHY-LTLab/orcapen-sc-pdk"
        self.assertTrue(is_own_current_version(f"{own}/blob/v3.0.1/LICENSE", "3.0.1"))
        self.assertTrue(is_own_current_version(f"{own}/tree/v3.0.1", "3.0.1"))
        self.assertTrue(is_own_current_version(f"{own}/releases/tag/v3.0.1", "3.0.1"))
        self.assertTrue(
            is_own_current_version(
                "https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.1/en/", "3.0.1"
            )
        )
        self.assertFalse(is_own_current_version(f"{own}/tree/v3.0.10", "3.0.1"))
        self.assertFalse(is_own_current_version(f"{own}/tree/v3.0.0", "3.0.1"))
        self.assertFalse(
            is_own_current_version("https://github.com/NCUPHY-LTLab/scgsim/tree/v3.0.1", "3.0.1")
        )
