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
# template's guidance), fenced code blocks and inline code spans.
HIDDEN_TEXT = re.compile(r"<!--.*?-->|^```.*?^```|^~~~.*?^~~~|`[^`\n]*`", re.DOTALL | re.MULTILINE)

REFERENCE = re.compile(
    rf"(?<![\w/-])(?:{KEYWORDS}):?[ \t]+"
    r"(?:(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)#"
    r"|https://github\.com/(?P<url_owner>[\w.-]+)/(?P<url_repo>[\w.-]+)/issues/"
    r"|#)"
    r"(?P<number>[1-9]\d*)\b",
    re.IGNORECASE,
)


def closing_issue_numbers(body: str, repository: str) -> list[int]:
    visible = HIDDEN_TEXT.sub(" ", body)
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
