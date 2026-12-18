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


class AcceptedFormTests(unittest.TestCase):
    def test_every_keyword_form_on_its_own_line_closes(self):
        keywords = ["close", "closes", "closed", "fix", "fixes", "fixed"]
        keywords += ["resolve", "resolves", "resolved"]
        for number, keyword in enumerate(keywords, start=1):
            with self.subTest(keyword=keyword):
                self.assertEqual(closes(f"{keyword} #{number}"), [number])
                self.assertEqual(closes(f"{keyword.upper()}: #{number}  "), [number])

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

    def test_several_references_on_one_line_close(self):
        self.assertEqual(closes("Closes #1, #2 and fixes #3."), [1, 2, 3])
        self.assertEqual(closes("Fixes #4, and #5"), [4, 5])

    def test_repeats_are_reported_once_in_order(self):
        self.assertEqual(closes("Fixes #8\nCloses #3\nResolves #8"), [8, 3])


class RejectedFormTests(unittest.TestCase):
    def test_refs_and_bare_mentions_do_not_close(self):
        self.assertEqual(closes("Refs #12\nSee #13 and part of #14.\n#15"), [])

    def test_keyword_in_mid_sentence_does_not_close(self):
        self.assertEqual(closes("This PR closes #1 for now."), [])

    def test_keyword_line_with_trailing_prose_does_not_close(self):
        self.assertEqual(closes("Closes #2 once the release is out"), [])
        self.assertEqual(closes("Closes #2, partly"), [])

    def test_keyword_must_be_a_whole_word(self):
        self.assertEqual(closes("Encloses #1\nprefixes #2\nunresolved #3"), [])

    def test_block_quote_does_not_close(self):
        self.assertEqual(closes("> Closes #3"), [])

    def test_list_item_does_not_close(self):
        self.assertEqual(closes("- Closes #4\n* Fixes #5\n1. Resolves #6"), [])

    def test_other_repository_references_are_ignored(self):
        body = (
            "Closes NCUPHY-LTLab/scgsim#7\n"
            "Fixes https://github.com/NCUPHY-LTLab/scgsim/issues/8\n"
            "Closes #9"
        )
        self.assertEqual(closes(body), [9])

    def test_html_comment_does_not_close(self):
        self.assertEqual(closes("<!--\nCloses #1\n-->\nCloses #2"), [2])

    def test_empty_body_closes_nothing(self):
        self.assertEqual(closes(""), [])


class CodeTests(unittest.TestCase):
    # Review findings on #181 and #183: quoted examples must never close.
    def test_double_backtick_code_span_does_not_close(self):
        self.assertEqual(closes("Example: ``Closes #176``"), [])
        self.assertEqual(closes("``Closes #176``"), [])

    def test_fences_do_not_close_at_any_allowed_indent(self):
        for indent in ["", " ", "  ", "   "]:
            with self.subTest(indent=len(indent)):
                body = f"{indent}```\nCloses #5\n{indent}```\nCloses #6"
                self.assertEqual(closes(body), [6])

    def test_fence_closes_only_with_a_fence_at_least_as_long(self):
        self.assertEqual(closes("````md\n```\nCloses #7\n````\nCloses #8"), [8])
        self.assertEqual(closes("~~~\n```\nCloses #9\n~~~\nFixes #10"), [10])

    def test_unclosed_fence_runs_to_the_end(self):
        self.assertEqual(closes("Closes #11\n```\nCloses #12"), [11])

    def test_indented_code_does_not_close(self):
        self.assertEqual(closes("Example:\n\n    Closes #13\n\nCloses #14"), [14])

    def test_quoted_indented_code_does_not_close(self):
        self.assertEqual(closes(">     Closes #176"), [])


if __name__ == "__main__":
    unittest.main()
