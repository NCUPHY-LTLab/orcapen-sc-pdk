import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import check_pinned_links
from scripts.check_pinned_links import (
    find_pinned_links,
    is_own_current_version,
    is_own_edition,
    is_pinned,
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

    def test_a_url_that_leaves_the_current_version_is_not_skippable(self):
        own = "https://github.com/NCUPHY-LTLab/orcapen-sc-pdk"
        leaving = [
            f"{own}/blob/v3.0.1/../v3.0.0/LICENSE",
            f"{own}/tree/v3.0.1/%2e%2e/v3.0.0",
            "https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.1/../v3.0.0/en/",
        ]
        for url in leaving:
            with self.subTest(url=url):
                self.assertFalse(is_own_current_version(url, "3.0.1"))


PAGES = "https://ncuphy-ltlab.github.io/orcapen-sc-pdk"


class PendingEditionTests(unittest.TestCase):
    def test_only_this_repositorys_edition_of_that_version_matches(self):
        self.assertTrue(is_own_edition(f"{PAGES}/v3.0.1/", "3.0.1"))
        self.assertTrue(is_own_edition(f"{PAGES}/v3.0.1/en/", "3.0.1"))
        self.assertFalse(is_own_edition(f"{PAGES}/v3.0.0/en/", "3.0.1"))
        self.assertFalse(is_own_edition(f"{PAGES}/v3.0.10/", "3.0.1"))
        self.assertFalse(is_own_edition("https://o.github.io/r/v3.0.1/", "3.0.1"))
        self.assertTrue(is_own_edition(f"{PAGES}/v3.0.1/en/page.html?x=1#top", "3.0.1"))
        # A host name is the same host in any letter case.
        self.assertTrue(
            is_own_edition("https://NCUPHY-LTLab.github.io/orcapen-sc-pdk/v3.0.1/", "3.0.1")
        )
        other_host = "https://ncuphy-ltlab.github.io@o.example/orcapen-sc-pdk/v3.0.1/"
        self.assertFalse(is_own_edition(other_host, "3.0.1"))

    def test_a_url_that_leaves_the_edition_never_matches(self):
        leaving = [
            f"{PAGES}/v3.0.1/../v3.0.0/en/",
            f"{PAGES}/v3.0.1/%2e%2e/v3.0.0/en/",
            f"{PAGES}/v3.0.1/%2E%2E/v3.0.0/en/",
            f"{PAGES}/v3.0.1/en%2F..%2F..%2Fv3.0.0/",
            f"{PAGES}/v3.0.1/..\\v3.0.0/en/",
            f"{PAGES}/v3.0.1/./en/",
            f"{PAGES}/v3.0.0/../v3.0.1/en/",
        ]
        for url in leaving:
            with self.subTest(url=url):
                self.assertFalse(is_own_edition(url, "3.0.1"))
                self.assertFalse(is_own_edition(url, "3.0.0"))

    def run_main(self, arguments, answers=None, version="3.0.2", page=None):
        """Run the script on a small repository.

        `answers` maps a URL fragment to the status the stub returns for URLs that
        contain it; every other URL answers 200. Returns (exit code, output, requested).
        """
        answers = answers or {}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "docs").mkdir()
            (root / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n')
            (root / "README.md").write_text("")
            (root / "docs" / "versions.md").write_text(
                page
                or f"[old]({PAGES}/v3.0.0/en/)\n[previous]({PAGES}/v3.0.1/en/)\n"
                f"[previous zh]({PAGES}/v3.0.1/)\n"
                f"[own tag](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/v{version})\n"
            )
            # A newer row than the pyproject version changes nothing: the checker no
            # longer reads this file.
            (root / "docs" / "releases-history.json").write_text(
                '[{"version": "3.0.1"}, {"version": "3.0.4"}]'
            )
            requested = []

            def answer(url):
                requested.append(url)
                return next((status for part, status in answers.items() if part in url), 200)

            output = io.StringIO()
            errors = io.StringIO()
            with (
                mock.patch.object(check_pinned_links, "ROOT", root),
                mock.patch.object(check_pinned_links, "status_of", answer),
                mock.patch("sys.argv", ["check_pinned_links.py", *arguments]),
                contextlib.redirect_stdout(output),
                contextlib.redirect_stderr(errors),
            ):
                try:
                    code = check_pinned_links.main()
                except SystemExit as stop:
                    code = stop.code
        return code, output.getvalue() + errors.getvalue(), requested

    def test_the_pending_edition_is_requested_and_its_404_is_pending(self):
        code, output, requested = self.run_main(
            ["--skip-current-version", "--pending-edition", "3.0.1"], {"/v3.0.1/": 404}
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            requested, [f"{PAGES}/v3.0.0/en/", f"{PAGES}/v3.0.1/en/", f"{PAGES}/v3.0.1/"]
        )
        self.assertIn(
            f"docs/versions.md:2: pending (edition of 3.0.1 is served after the next "
            f"deployment) {PAGES}/v3.0.1/en/",
            output,
        )
        self.assertIn("docs/versions.md:3: pending", output)
        self.assertIn("unreleased 3.0.2", output)
        self.assertIn("3 links checked (3 unique), 0 failed, 1 skipped, 2 pending", output)

    def test_a_pending_edition_that_answers_passes_silently(self):
        code, output, _ = self.run_main(["--pending-edition", "3.0.1"])
        self.assertEqual(code, 0)
        self.assertNotIn("pending (", output)
        self.assertIn("4 links checked (4 unique), 0 failed, 0 skipped, 0 pending", output)

    def test_another_edition_that_404s_still_fails(self):
        code, output, _ = self.run_main(
            ["--skip-current-version", "--pending-edition", "3.0.1"], {"/v3.0.0/": 404}
        )
        self.assertEqual(code, 1)
        self.assertIn(f"docs/versions.md:1: 404 {PAGES}/v3.0.0/en/", output)
        self.assertIn("1 failed", output)

    def test_the_pending_edition_fails_on_any_answer_but_404(self):
        for status in (500, "error: timed out"):
            with self.subTest(status=status):
                code, output, _ = self.run_main(
                    ["--pending-edition", "3.0.1"], {"/v3.0.1/en/": status}
                )
                self.assertEqual(code, 1)
                self.assertIn(f"docs/versions.md:2: {status} {PAGES}/v3.0.1/en/", output)

    def test_a_404_on_a_url_that_leaves_the_pending_edition_fails(self):
        leaving = f"{PAGES}/v3.0.1/../v3.0.0/en/"
        code, output, requested = self.run_main(
            ["--pending-edition", "3.0.1"], {"/v3.0.1/": 404}, page=f"[x]({leaving})\n"
        )
        self.assertEqual(code, 1)
        self.assertEqual(requested, [leaving])
        self.assertIn(f"docs/versions.md:1: 404 {leaving}", output)
        self.assertIn("1 links checked (1 unique), 1 failed, 0 skipped, 0 pending", output)

    def test_a_url_that_leaves_the_current_version_is_requested(self):
        leaving = "https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/v3.0.2/../v3.0.0/LICENSE"
        code, output, requested = self.run_main(
            ["--skip-current-version"], {"/v3.0.2/": 404}, page=f"[x]({leaving})\n"
        )
        self.assertEqual(code, 1)
        self.assertEqual(requested, [leaving])
        self.assertIn(f"docs/versions.md:1: 404 {leaving}", output)
        self.assertIn("1 links checked (1 unique), 1 failed, 0 skipped, 0 pending", output)

    def test_the_pyproject_version_cannot_be_both_skipped_and_pending(self):
        page = f"[own]({PAGES}/v3.0.2/en/)\n"
        code, output, requested = self.run_main(
            ["--skip-current-version", "--pending-edition", "3.0.2"], {"/v3.0.2/": 500}, page=page
        )
        self.assertEqual(code, 2)
        self.assertEqual(requested, [])
        self.assertIn("--pending-edition 3.0.2 is the pyproject version", output)
        self.assertNotIn("links checked", output)
        # Alone, the option still requests that edition, and only its 404 is pending.
        code, output, requested = self.run_main(
            ["--pending-edition", "3.0.2"], {"/v3.0.2/": 500}, page=page
        )
        self.assertEqual(code, 1)
        self.assertEqual(requested, [f"{PAGES}/v3.0.2/en/"])
        self.assertIn(f"docs/versions.md:1: 500 {PAGES}/v3.0.2/en/", output)

    def test_a_pending_edition_must_be_a_final_release_version(self):
        for text in ("3.0.1/en", "4.0.0rc1", "v3.0.1", ""):
            with self.subTest(text=text):
                code, output, requested = self.run_main(["--pending-edition", text])
                self.assertEqual(code, 2)
                self.assertEqual(requested, [])
                self.assertIn("not a final release version", output)

    def test_a_release_candidate_requests_every_archived_edition(self):
        code, output, requested = self.run_main(
            ["--skip-current-version"],
            {"/v3.0.1/en/": 404},
            version="4.0.0rc1",
            page=f"[previous]({PAGES}/v3.0.1/en/)\n"
            "[own tag](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/v4.0.0rc1)\n",
        )
        self.assertEqual(code, 1)
        self.assertEqual(requested, [f"{PAGES}/v3.0.1/en/"])
        self.assertIn(f"docs/versions.md:1: 404 {PAGES}/v3.0.1/en/", output)
        self.assertIn("1 links checked (1 unique), 1 failed, 1 skipped, 0 pending", output)

    def test_a_row_in_the_history_file_forgives_nothing(self):
        page = f"[newer]({PAGES}/v3.0.4/en/)\n"
        code, output, requested = self.run_main(
            ["--skip-current-version"], {"/v3.0.4/": 404}, page=page
        )
        self.assertEqual(code, 1)
        self.assertEqual(requested, [f"{PAGES}/v3.0.4/en/"])
        self.assertIn(f"docs/versions.md:1: 404 {PAGES}/v3.0.4/en/", output)
        code, output, _ = self.run_main(
            ["--skip-current-version", "--pending-edition", "3.0.4"], {"/v3.0.4/": 404}, page=page
        )
        self.assertEqual(code, 0)
        self.assertIn("0 failed, 0 skipped, 1 pending", output)

    def test_without_the_options_every_link_must_resolve(self):
        code, output, requested = self.run_main([], {"/v3.0.1/": 404})
        self.assertEqual(code, 1)
        self.assertEqual(len(requested), 4)
        self.assertIn(f"docs/versions.md:2: 404 {PAGES}/v3.0.1/en/", output)
        self.assertIn("4 links checked (4 unique), 2 failed, 0 skipped, 0 pending", output)

    def test_every_occurrence_is_counted_for_skipped_and_pending(self):
        link = f"{PAGES}/v3.0.1/en/"
        own = f"{PAGES}/v3.0.2/en/"
        code, output, requested = self.run_main(
            ["--skip-current-version", "--pending-edition", "3.0.1"],
            {"/v3.0.1/": 404},
            page=f"[a]({link}) and [b]({link})\n[c]({own}) and [d]({own})\n",
        )
        self.assertEqual(code, 0)
        self.assertEqual(requested, [link])
        self.assertEqual(output.count("docs/versions.md:1: pending"), 2)
        self.assertEqual(output.count("docs/versions.md:2: skipped"), 2)
        self.assertIn("2 links checked (1 unique), 0 failed, 2 skipped, 2 pending", output)
