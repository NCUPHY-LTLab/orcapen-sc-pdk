"""Print the same-repository Issue numbers a pull request description closes.

GitHub closes the Issues a PR names with a closing keyword only when the PR
merges into the default branch. close-issues-on-develop.yml runs this script
for merges into develop so Issues close there too.

The rule: a reference closes only on a line of its own, starting at column 0
outside HTML comments and fenced code, that holds nothing but closing
references, for example "Closes #12" or "Fixes #3, #4 and resolves #5.".
When unsure it closes nothing: a missed close costs one click, a wrong close
marks unfinished work as done.

Usage: PR_BODY=<description> REPOSITORY=<owner/repo> python closing_issues.py
Prints one Issue number per line, in first-mention order, without repeats.
"""

from __future__ import annotations

import os
import re
import sys

KEYWORD = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?"
TARGET = (
    r"(?:(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)#"
    r"|https://github\.com/(?P<url_owner>[\w.-]+)/(?P<url_repo>[\w.-]+)/issues/"
    r"|#)(?P<number>[1-9]\d*)"
)
_TARGET_ONLY = re.sub(r"\(\?P<\w+>", "(?:", TARGET)
_ITEM = rf"(?:{KEYWORD}[ \t]+)?{_TARGET_ONLY}"
CLOSING_LINE = re.compile(
    rf"{KEYWORD}[ \t]+{_TARGET_ONLY}(?:(?:[ \t]*,[ \t]*(?:and[ \t]+)?|[ \t]+and[ \t]+){_ITEM})*\.?",
    re.IGNORECASE,
)
REFERENCE = re.compile(TARGET)

HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FENCE = re.compile(r"^ {0,3}(?P<fence>`{3,}|~{3,})(?P<info>.*)$")


def _lines_outside_fences(text: str) -> list[str]:
    lines: list[str] = []
    fence = ""  # the opening fence while inside a fenced block
    for line in text.splitlines():
        match = FENCE.match(line)
        if fence:
            if (
                match
                and match["fence"][0] == fence[0]
                and len(match["fence"]) >= len(fence)
                and not match["info"].strip()
            ):
                fence = ""
        elif match and not (match["fence"][0] == "`" and "`" in match["info"]):
            fence = match["fence"]  # an unclosed fence runs to the end of the text
        else:
            lines.append(line)
    return lines


def closing_issue_numbers(body: str, repository: str) -> list[int]:
    numbers: list[int] = []
    for line in _lines_outside_fences(HTML_COMMENT.sub(" ", body)):
        line = line.rstrip()
        if not CLOSING_LINE.fullmatch(line):
            continue
        for match in REFERENCE.finditer(line):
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
