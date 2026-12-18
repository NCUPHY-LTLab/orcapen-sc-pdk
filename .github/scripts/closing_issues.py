"""Print the same-repository Issue numbers a pull request description closes.

GitHub closes the Issues a PR names with a closing keyword only when the PR
merges into the default branch. close-issues-on-develop.yml runs this script
for merges into develop so the same keywords close Issues there too.

Usage: PR_BODY=<description> REPOSITORY=<owner/repo> python closing_issues.py
Prints one Issue number per line, in first-mention order, without repeats.
"""

from __future__ import annotations

import os
import re
import sys

# The keyword forms GitHub accepts, case-insensitive, with an optional colon.
KEYWORDS = r"close|closes|closed|fix|fixes|fixed|resolve|resolves|resolved"

# Hidden or quoted text is not a request to close: HTML comments (the PR
# template's guidance) and Markdown code, following CommonMark's rules for
# fenced blocks, indented blocks and code spans.
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FENCE = re.compile(r"^ {0,3}(?P<fence>`{3,}|~{3,})(?P<info>.*)$")
INDENTED = re.compile(r"^(?: {4}|\t)")
BACKTICKS = re.compile(r"`+")

REFERENCE = re.compile(
    rf"(?<![\w/-])(?:{KEYWORDS}):?[ \t]+"
    r"(?:(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)#"
    r"|https://github\.com/(?P<url_owner>[\w.-]+)/(?P<url_repo>[\w.-]+)/issues/"
    r"|#)"
    r"(?P<number>[1-9]\d*)\b",
    re.IGNORECASE,
)


def _without_code_blocks(text: str) -> str:
    """Blank fenced and indented code blocks, line by line."""
    kept: list[str] = []
    fence = ""  # the opening fence while inside a fenced block
    previous_blank = True  # an indented block cannot interrupt a paragraph
    in_indented = False
    for line in text.splitlines():
        if fence:
            closing = FENCE.match(line)
            if (
                closing
                and closing["fence"][0] == fence[0]
                and len(closing["fence"]) >= len(fence)
                and not closing["info"].strip()
            ):
                fence = ""
            kept.append("")
            previous_blank = False
            continue
        opening = FENCE.match(line)
        # A backtick fence's info string cannot itself contain a backtick.
        if opening and not (opening["fence"][0] == "`" and "`" in opening["info"]):
            fence = opening["fence"]  # unclosed fences run to the end of the text
            kept.append("")
            in_indented = False
            previous_blank = False
            continue
        blank = not line.strip()
        if not blank and INDENTED.match(line) and (previous_blank or in_indented):
            in_indented = True
            kept.append("")
            continue
        if not blank:
            in_indented = False
        kept.append(line)
        previous_blank = blank
    return "\n".join(kept)


def _without_code_spans(text: str) -> str:
    """Blank code spans: a backtick run closed by the next run of equal length."""
    parts: list[str] = []
    position = 0
    while (opening := BACKTICKS.search(text, position)) is not None:
        width = len(opening.group())
        closing = next(
            (run for run in BACKTICKS.finditer(text, opening.end()) if len(run.group()) == width),
            None,
        )
        if closing is None:  # an unmatched run is literal text
            parts.append(text[position : opening.end()])
            position = opening.end()
            continue
        parts.append(text[position : opening.start()] + " ")
        position = closing.end()
    parts.append(text[position:])
    return "".join(parts)


def visible_text(body: str) -> str:
    return _without_code_spans(_without_code_blocks(HTML_COMMENT.sub(" ", body)))


def closing_issue_numbers(body: str, repository: str) -> list[int]:
    visible = visible_text(body)
    numbers: list[int] = []
    for match in REFERENCE.finditer(visible):
        owner = match["owner"] or match["url_owner"]
        repo = match["repo"] or match["url_repo"]
        if owner and f"{owner}/{repo}".lower() != repository.lower():
            continue
        number = int(match["number"])
        if number not in numbers:
            numbers.append(number)
    return numbers


def main() -> int:
    body = os.environ.get("PR_BODY", "")
    repository = os.environ["REPOSITORY"]
    for number in closing_issue_numbers(body, repository):
        print(number)
    return 0


if __name__ == "__main__":
    sys.exit(main())
