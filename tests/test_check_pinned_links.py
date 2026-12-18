import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import check_pinned_links
from scripts.check_pinned_links import (
    HistoryError,
    find_pinned_links,
    is_own_archived_edition,
    is_own_current_version,
    is_pinned,
    newest_archived_version,
)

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


PAGES = "https://ncuphy-ltlab.github.io/orcapen-sc-pdk"


class ArchivedEditionTests(unittest.TestCase):
    def test_newest_archived_version_is_the_last_history_entry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertIsNone(newest_archived_version(root))
            (root / "docs").mkdir()
            history = root / "docs" / "releases-history.json"
            history.write_text("[]")
            self.assertIsNone(newest_archived_version(root))
            history.write_text('[{"version": "3.0.0"}, {"version": "3.0.1"}]')
            self.assertEqual(newest_archived_version(root), "3.0.1")

    def test_a_newest_version_that_is_not_a_final_release_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "docs").mkdir()
            history = root / "docs" / "releases-history.json"
            for entry in ('{"version": "3.0.1/en"}', '{"version": "3.0.1rc1"}', '{"tag": "v3"}'):
                history.write_text(f'[{{"version": "3.0.0"}}, {entry}]')
                with self.assertRaises(HistoryError) as raised:
                    newest_archived_version(root)
                self.assertIn("docs/releases-history.json", str(raised.exception))

    def test_only_this_repositorys_edition_of_that_version_matches(self):
        self.assertTrue(is_own_archived_edition(f"{PAGES}/v3.0.1/", "3.0.1"))
        self.assertTrue(is_own_archived_edition(f"{PAGES}/v3.0.1/en/", "3.0.1"))
        self.assertFalse(is_own_archived_edition(f"{PAGES}/v3.0.0/en/", "3.0.1"))
        self.assertFalse(is_own_archived_edition(f"{PAGES}/v3.0.10/", "3.0.1"))
        self.assertFalse(is_own_archived_edition("https://o.github.io/r/v3.0.1/", "3.0.1"))

    def run_main(
        self,
        arguments,
        version="3.0.2",
        history='[{"version": "3.0.0"}, {"version": "3.0.1"}]',
        page=None,
    ):
        """Run the script on a small repository; return (exit code, output, requested URLs)."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "docs").mkdir()
            (root / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n')
            (root / "README.md").write_text("")
            (root / "docs" / "releases-history.json").write_text(history)
            (root / "docs" / "versions.md").write_text(
                page
                or f"[old]({PAGES}/v3.0.0/en/)\n[previous]({PAGES}/v3.0.1/en/)\n"
                f"[previous zh]({PAGES}/v3.0.1/)\n"
                f"[own tag](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/v{version})\n"
            )
            requested = []

            def answer(url):
                requested.append(url)
                return 404 if "/v3.0.1/" in url else 200

            output = io.StringIO()
            errors = io.StringIO()
            with (
                mock.patch.object(check_pinned_links, "ROOT", root),
                mock.patch.object(check_pinned_links, "status_of", answer),
                mock.patch("sys.argv", ["check_pinned_links.py", *arguments]),
                contextlib.redirect_stdout(output),
                contextlib.redirect_stderr(errors),
            ):
                code = check_pinned_links.main()
        return code, output.getvalue() + errors.getvalue(), requested

    def test_skip_option_lists_the_previous_editions_as_skipped(self):
        code, output, requested = self.run_main(["--skip-current-version"])
        self.assertEqual(code, 0)
        self.assertEqual(requested, [f"{PAGES}/v3.0.0/en/"])
        self.assertIn("docs/versions.md:2: skipped (edition of 3.0.1 is served", output)
        self.assertIn(f"{PAGES}/v3.0.1/en/", output)
        self.assertIn("docs/versions.md:3: skipped", output)
        self.assertIn("unreleased 3.0.2", output)
        self.assertIn("1 links checked (1 unique), 0 failed, 3 skipped", output)

    def test_without_the_option_every_link_must_resolve(self):
        code, output, requested = self.run_main([])
        self.assertEqual(code, 1)
        self.assertEqual(len(requested), 4)
        self.assertIn(f"docs/versions.md:2: 404 {PAGES}/v3.0.1/en/", output)
        self.assertIn("4 links checked (4 unique), 2 failed, 0 skipped", output)

    def test_a_release_candidate_still_requests_the_live_archived_edition(self):
        code, output, requested = self.run_main(
            ["--skip-current-version"],
            version="4.0.0rc1",
            history='[{"version": "3.0.0"}, {"version": "3.0.1"}]',
            page=f"[previous]({PAGES}/v3.0.1/en/)\n"
            "[own tag](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/v4.0.0rc1)\n",
        )
        self.assertEqual(code, 1)
        self.assertEqual(requested, [f"{PAGES}/v3.0.1/en/"])
        self.assertIn(f"docs/versions.md:1: 404 {PAGES}/v3.0.1/en/", output)
        self.assertIn("skipped (unreleased 4.0.0rc1)", output)
        self.assertIn("1 links checked (1 unique), 1 failed, 1 skipped", output)

    def test_an_invalid_archive_version_stops_the_check(self):
        code, output, requested = self.run_main(
            ["--skip-current-version"],
            history='[{"version": "3.0.0"}, {"version": "3.0.1/en"}]',
            page=f"[previous]({PAGES}/v3.0.1/en/)\n",
        )
        self.assertEqual(code, 2)
        self.assertEqual(requested, [])
        self.assertIn("docs/releases-history.json", output)
        self.assertIn("'3.0.1/en'", output)

    def test_an_invalid_archive_version_is_ignored_without_the_option(self):
        code, _, requested = self.run_main(
            [],
            history='[{"version": "3.0.1/en"}]',
            page=f"[previous]({PAGES}/v3.0.1/en/)\n",
        )
        self.assertEqual(code, 1)
        self.assertEqual(requested, [f"{PAGES}/v3.0.1/en/"])

    def test_every_skipped_occurrence_is_counted(self):
        link = f"{PAGES}/v3.0.1/en/"
        code, output, requested = self.run_main(
            ["--skip-current-version"], page=f"[a]({link}) and [b]({link})\n"
        )
        self.assertEqual(code, 0)
        self.assertEqual(requested, [])
        self.assertEqual(output.count("docs/versions.md:1: skipped"), 2)
        self.assertIn("0 links checked (0 unique), 0 failed, 2 skipped", output)
