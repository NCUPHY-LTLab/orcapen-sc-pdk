"""Print the same-repository Issue numbers a pull request description closes.

GitHub closes the Issues a PR names with a closing keyword only when the PR
merges into the default branch. close-issues-on-develop.yml runs this script
for merges into develop so Issues close there too.

It reads the description as GitHub renders it (Markdown API, gfm mode, this
repository as context), so Markdown structure is GitHub's, not a guess. The
rule: an Issue closes only when its link sits in a top-level paragraph that
holds nothing but closing references, that is a keyword (close, closes,
closed, fix, fixes, fixed, resolve, resolves, resolved; any case, optional
colon) before the first Issue link, then further links each joined by a comma,
"and" or ", and" and optionally led by their own keyword, and an optional
final period. Any other text or element makes the paragraph prose, and prose
closes nothing. Links to pull requests or other repositories close nothing.

Usage: REPOSITORY=<owner/repo> python closing_issues.py < rendered.html
Prints one Issue number per line, in first-mention order, without repeats.
Exits non-zero on HTML it cannot follow, so nothing closes by mistake.
"""

from __future__ import annotations

import os
import re
import sys
from html.parser import HTMLParser

KEYWORD = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?"
LINK = "\0"  # stands for one Issue link while a paragraph is matched as text
SEPARATOR = r"(?:\s*,\s*(?:and\s+)?|\s+and\s+)"
CLOSING_PARAGRAPH = re.compile(
    rf"\s*{KEYWORD}\s+{LINK}(?:{SEPARATOR}(?:{KEYWORD}\s+)?{LINK})*\.?\s*", re.IGNORECASE
)
# Elements without an end tag; they never contain a paragraph.
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}


class UnreadableHtml(ValueError):
    pass


class _TopLevelParagraphs(HTMLParser):
    """Collect each top-level <p> as text with LINK for each Issue link, or
    None when it holds anything but text and Issue links."""

    def __init__(self, repository: str) -> None:
        super().__init__(convert_charrefs=True)
        self.issue_url = re.compile(
            rf"https://github\.com/{re.escape(repository)}/issues/([1-9]\d*)", re.IGNORECASE
        )
        self.depth = 0
        self.paragraph: list[str] | None = None  # text of the open top-level <p>
        self.prose = False  # the open paragraph holds something else
        self.link: int | None = None  # the open Issue link's number; 0 to skip it
        self.numbers: list[int] = []  # Issue numbers of the open paragraph
        self.paragraphs: list[tuple[str, list[int]] | None] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.paragraph is not None:
            self._start_inside_paragraph(tag, dict(attrs))
        elif tag == "p" and self.depth == 0:
            self.paragraph, self.prose, self.numbers = [], False, []
        if tag not in VOID:
            self.depth += 1

    def _start_inside_paragraph(self, tag: str, attrs: dict[str, str | None]) -> None:
        classes = (attrs.get("class") or "").split()
        match = self.issue_url.fullmatch(attrs.get("href") or "")
        if tag == "a" and self.link is None and "issue-link" in classes:
            # A pull request or another repository's Issue is skipped, not prose.
            self.link = int(match[1]) if match else 0
        else:
            self.prose = True

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID:
            return
        self.depth -= 1
        if self.depth < 0:
            raise UnreadableHtml(f"unmatched </{tag}>")
        if self.paragraph is None:
            return
        if tag == "a" and self.link is not None and self.depth == 1:
            self.paragraph.append(LINK)
            if self.link:
                self.numbers.append(self.link)
            self.link = None
        elif tag == "p" and self.depth == 0:
            text = "".join(self.paragraph)
            self.paragraphs.append(None if self.prose else (text, self.numbers))
            self.paragraph = None

    def handle_data(self, data: str) -> None:
        if self.paragraph is not None and self.link is None:
            self.paragraph.append(data.replace(LINK, " "))


def closing_issue_numbers(html: str, repository: str) -> list[int]:
    parser = _TopLevelParagraphs(repository)
    parser.feed(html)
    parser.close()
    if parser.depth != 0 or parser.paragraph is not None:
        raise UnreadableHtml("unclosed element in the rendered description")
    if html.strip() and not re.search(r"<[a-z]", html, re.IGNORECASE):
        raise UnreadableHtml("rendered description has no HTML elements")
    numbers: list[int] = []
    for paragraph in parser.paragraphs:
        if paragraph is None or not CLOSING_PARAGRAPH.fullmatch(paragraph[0]):
            continue
        for number in paragraph[1]:
            if number not in numbers:
                numbers.append(number)
    return numbers


def main() -> int:
    repository = os.environ["REPOSITORY"]
    for number in closing_issue_numbers(sys.stdin.read(), repository):
        print(number)
    return 0


if __name__ == "__main__":
    sys.exit(main())
