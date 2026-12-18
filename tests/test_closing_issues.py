"""Closing-reference rule of .github/scripts/closing_issues.py.

Each fixture in fixtures/closing_issues is a pair: <name>.md is a PR
description and <name>.html is what GitHub's Markdown API rendered from it,
recorded with:

    jq -n --rawfile t <name>.md --arg c NCUPHY-LTLab/orcapen-sc-pdk \\
      '{text:$t,mode:"gfm",context:$c}' | gh api markdown --input - > <name>.html
"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
FIXTURES = ROOT / "tests/fixtures/closing_issues"
SPEC = importlib.util.spec_from_file_location(
    "closing_issues", ROOT / ".github/scripts/closing_issues.py"
)
PARSER = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(PARSER)

REPOSITORY = "NCUPHY-LTLab/orcapen-sc-pdk"


def closes(fixture: str) -> list[int]:
    html = (FIXTURES / f"{fixture}.html").read_text()
    return PARSER.closing_issue_numbers(html, REPOSITORY)


class FixturePairTests(unittest.TestCase):
    def test_every_rendering_has_its_markdown(self):
        rendered = {path.stem for path in FIXTURES.glob("*.html")}
        written = {path.stem for path in FIXTURES.glob("*.md")}
        self.assertEqual(rendered, written)


class AcceptedFormTests(unittest.TestCase):
    def test_keyword_and_issue_in_their_own_paragraph_close(self):
        self.assertEqual(closes("accepted_single"), [177])

    def test_list_of_issues_with_and_without_own_keywords_closes(self):
        self.assertEqual(closes("accepted_list"), [177, 176, 178])

    def test_colon_and_full_issue_url_close(self):
        self.assertEqual(closes("accepted_colon_url"), [176])

    def test_template_shaped_body_closes_only_the_closes_paragraph(self):
        # The Issue: line, Refs, the HTML comment and the task list close nothing.
        self.assertEqual(closes("template_body"), [177])

    def test_pull_request_and_other_repository_links_are_skipped(self):
        self.assertEqual(closes("mixed_links"), [177])


class CodeTests(unittest.TestCase):
    # Review findings on #181 and #183: quoted examples never close.
    def test_double_backtick_code_span(self):
        self.assertEqual(closes("double_backtick_span"), [])

    def test_indented_fence(self):
        self.assertEqual(closes("indented_fence"), [])

    def test_quoted_indented_block(self):
        self.assertEqual(closes("quoted_indented_block"), [])

    def test_multiline_code_span(self):
        self.assertEqual(closes("multiline_code_span"), [])

    def test_pre_block(self):
        self.assertEqual(closes("pre_block"), [])


class ProseTests(unittest.TestCase):
    def test_keyword_mid_sentence(self):
        self.assertEqual(closes("mid_sentence"), [])

    def test_keyword_paragraph_with_trailing_prose(self):
        self.assertEqual(closes("trailing_prose"), [])

    def test_line_break_joins_a_refs_line_into_prose(self):
        # "Closes #177" directly followed by "Refs #176" is one paragraph.
        self.assertEqual(closes("line_break"), [])

    def test_emphasis(self):
        self.assertEqual(closes("emphasis"), [])

    def test_refs(self):
        self.assertEqual(closes("refs_only"), [])

    def test_number_without_an_issue_link(self):
        self.assertEqual(closes("missing_issue"), [])


class ContainerTests(unittest.TestCase):
    def test_block_quote(self):
        self.assertEqual(closes("block_quote"), [])

    def test_list_item(self):
        self.assertEqual(closes("list_item"), [])

    def test_details(self):
        self.assertEqual(closes("details_block"), [])

    def test_html_comment(self):
        self.assertEqual(closes("html_comment"), [])


class TargetTests(unittest.TestCase):
    def test_other_repository(self):
        self.assertEqual(closes("cross_repository"), [])

    def test_pull_request_number(self):
        self.assertEqual(closes("pull_request_number"), [])


class UnreadableHtmlTests(unittest.TestCase):
    def test_unbalanced_html_fails(self):
        for html in ["<p>Closes</div>", "<div><p>Closes</p>", "Closes #1"]:
            with self.subTest(html=html), self.assertRaises(PARSER.UnreadableHtml):
                PARSER.closing_issue_numbers(html, REPOSITORY)

    def test_empty_rendering_closes_nothing(self):
        self.assertEqual(PARSER.closing_issue_numbers("", REPOSITORY), [])


if __name__ == "__main__":
    unittest.main()
