"""Check that links to a fixed external version still resolve.

Lists the links in README.md and docs/ sources that point at a tag, a commit or
a versioned documentation site, requests each one, and exits non-zero when any
is not answered with 200. Not part of PR CI: the release runbook calls it.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWN_REPOSITORY = "NCUPHY-LTLab/orcapen-sc-pdk"
OWN_PAGES_PREFIX = "ncuphy-ltlab.github.io/orcapen-sc-pdk/"

URL = re.compile(r"https?://[^\s)\]>\"'`]+")
# A pinned ref is a full commit, a release tag, or a data release tag.
PINNED_REF = re.compile(r"[0-9a-f]{40}|v\d[\w.-]*|data-\d[\w.-]*")
SOURCE_LINK = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/(?:blob|tree|raw)/([^/#?]+)")
RELEASE_LINK = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/releases/(?:tag|download)/[^/#?]+")
VERSIONED_SITE = re.compile(r"https://[\w.-]+\.github\.io/[\w.-]+/v\d[\w.-]*/")
TRAILING_PUNCTUATION = ".,;:"


@dataclass(frozen=True)
class PinnedLink:
    path: Path
    line: int
    url: str


def is_pinned(url: str) -> bool:
    source = SOURCE_LINK.match(url)
    if source:
        return PINNED_REF.fullmatch(source.group(1)) is not None
    return bool(RELEASE_LINK.match(url) or VERSIONED_SITE.match(url))


def source_files(root: Path) -> list[Path]:
    docs = [*(root / "docs").rglob("*.md"), *(root / "docs").rglob("*.qmd")]
    return [root / "README.md", *sorted(docs)]


def find_pinned_links(root: Path) -> list[PinnedLink]:
    links = []
    for path in source_files(root):
        for number, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in URL.finditer(text):
                url = match.group().rstrip(TRAILING_PUNCTUATION)
                if is_pinned(url):
                    links.append(PinnedLink(path.relative_to(root), number, url))
    return links


def current_version(root: Path) -> str:
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    return pyproject["project"]["version"]


def is_own_current_version(url: str, version: str) -> bool:
    """True for this repository's tag or edition of a release not published yet."""
    tag = f"v{version}"
    own_source = f"https://github.com/{OWN_REPOSITORY}/"
    own_tag_paths = [f"{own_source}{kind}/{tag}" for kind in ("blob", "tree", "raw")]
    own_tag_paths.append(f"{own_source}releases/tag/{tag}")
    own_edition = f"https://{OWN_PAGES_PREFIX}{tag}/"
    return any(_starts_at_segment(url, prefix) for prefix in [*own_tag_paths, own_edition])


def _starts_at_segment(url: str, prefix: str) -> bool:
    return url.startswith(prefix) and (
        len(url) == len(prefix) or url[len(prefix)] in "/#?" or prefix.endswith("/")
    )


def status_of(url: str, timeout: float = 15.0) -> int | str:
    """HTTP status of a HEAD, then a GET, retrying once on network errors."""
    status: int | str = "no response"
    for method in ("HEAD", "GET"):
        for _attempt in range(2):
            try:
                request = urllib.request.Request(
                    url, method=method, headers={"User-Agent": "link-check"}
                )
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    return response.status
            except urllib.error.HTTPError as error:
                status = error.code
                break
            except (urllib.error.URLError, TimeoutError) as error:
                status = f"error: {error}"
    return status


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-current-version",
        action="store_true",
        help="report, but do not request, this repository's own tag and edition of the "
        "pyproject version (they 404 until that release is published)",
    )
    arguments = parser.parse_args()

    version = current_version(ROOT)
    links = find_pinned_links(ROOT)
    skipped = [
        link
        for link in links
        if arguments.skip_current_version and is_own_current_version(link.url, version)
    ]
    checked = [link for link in links if link not in skipped]

    results: dict[str, int | str] = {}
    failures = []
    for link in checked:
        if link.url not in results:
            results[link.url] = status_of(link.url)
        if results[link.url] != 200:
            failures.append(link)
            print(f"{link.path}:{link.line}: {results[link.url]} {link.url}")
    for link in skipped:
        print(f"{link.path}:{link.line}: skipped (unreleased {version}) {link.url}")

    summary = f"{len(checked)} links checked ({len(results)} unique)"
    print(f"{summary}, {len(failures)} failed, {len(skipped)} skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
