from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
SPEC = importlib.util.spec_from_file_location(
    "closing_issues", ROOT / ".github/scripts/closing_issues.py"
)
PARSER = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(PARSER)

REPOSITORY = "NCUPHY-LTLab/orcapen-sc-pdk"


def closes(body: str) -> list[int]:
    return PARSER.closing_issue_numbers(body, REPOSITORY)


class ClosingIssueTests(unittest.TestCase):
    def test_every_github_keyword_form_closes(self):
        keywords = ["close", "closes", "closed", "fix", "fixes", "fixed"]
        keywords += ["resolve", "resolves", "resolved"]
        for number, keyword in enumerate(keywords, start=1):
            with self.subTest(keyword=keyword):
                self.assertEqual(closes(f"{keyword} #{number}"), [number])
                self.assertEqual(closes(f"{keyword.upper()}: #{number}"), [number])

    def test_refs_and_bare_mentions_do_not_close(self):
        self.assertEqual(closes("Refs #12\nSee #13 and part of #14."), [])

    def test_template_link_line_closes_only_named_issue(self):
        body = (
            "Issue: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/176\n\n"
            "Closes #176\nRefs #174\n"
        )
        self.assertEqual(closes(body), [176])

    def test_same_repository_long_forms_close(self):
        body = (
            "Fixes NCUPHY-LTLab/orcapen-sc-pdk#5\n"
            "Resolves https://github.com/ncuphy-ltlab/orcapen-sc-pdk/issues/6"
        )
        self.assertEqual(closes(body), [5, 6])

    def test_other_repository_references_are_ignored(self):
        body = (
            "Closes NCUPHY-LTLab/scgsim#7\n"
            "Fixes https://github.com/NCUPHY-LTLab/scgsim/issues/8\n"
            "Closes #9"
        )
        self.assertEqual(closes(body), [9])

    def test_comments_and_code_do_not_close(self):
        body = (
            "<!-- Closes #1 only when finished -->\n"
            "```\nCloses #2\n```\n"
            "Write `Closes #3` in the body.\n"
            "Closes #4"
        )
        self.assertEqual(closes(body), [4])

    def test_keyword_must_be_a_whole_word(self):
        self.assertEqual(closes("Encloses #1, prefixes #2, unresolved #3"), [])

    def test_only_the_first_reference_after_a_keyword_closes(self):
        # GitHub needs a keyword before each Issue.
        self.assertEqual(closes("Closes #1, #2 and fixes #3"), [1, 3])

    def test_repeats_are_reported_once_in_order(self):
        self.assertEqual(closes("Fixes #8\nCloses #3\nResolves #8"), [8, 3])

    def test_empty_body_closes_nothing(self):
        self.assertEqual(closes(""), [])


if __name__ == "__main__":
    unittest.main()
