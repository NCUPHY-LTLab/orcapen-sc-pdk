"""Check that links to a fixed external version still resolve.

Lists the links in README.md and docs/ sources that point at a tag, a commit or
a versioned documentation site, requests each one, and exits non-zero when any
is not answered with 200. Pages name this repository's own version as
`{{< var version >}}`; the check reads it as the pyproject.toml version, as the
docs build does. Not part of PR CI: the release runbook calls it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

# Release version numbers have one definition, shared with the tag workflow.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
from release_tag import is_final  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OWN_REPOSITORY = "NCUPHY-LTLab/orcapen-sc-pdk"
OWN_PAGES_PREFIX = "ncuphy-ltlab.github.io/orcapen-sc-pdk/"

URL = re.compile(r"https?://[^\s)\]>\"'`]+")
# A pinned ref is a full commit, or a tag that starts with a version number
# (`v4.1.0`, `0.11.0`) or `data-`. Branch names such as `main` are not pinned.
PINNED_REF = re.compile(r"[0-9a-f]{40}|v?\d[\w.-]*|data-\d[\w.-]*")
GITHUB_REF_LINK = re.compile(
    r"https://github\.com/[\w.-]+/[\w.-]+/"
    r"(?:blob|tree|raw|commit|releases/tag|releases/download|archive)/(?:refs/tags/)?([^/#?]+)"
)
ARCHIVE_SUFFIX = re.compile(r"\.(?:zip|tar\.gz)$")
VERSIONED_SITE = re.compile(r"https://[\w.-]+\.github\.io/[\w.-]+/v\d[\w.-]*/")
TRAILING_PUNCTUATION = ".,;:"
# The Quarto shortcode that pages use for the pyproject.toml version.
VERSION_SHORTCODE = re.compile(r"\{\{<\s*var\s+version\s*>\}\}")


@dataclass(frozen=True)
class PinnedLink:
    path: Path
    line: int
    url: str


def is_pinned(url: str) -> bool:
    github = GITHUB_REF_LINK.match(url)
    if github:
        ref = ARCHIVE_SUFFIX.sub("", github.group(1))
        return PINNED_REF.fullmatch(ref) is not None
    return VERSIONED_SITE.match(url) is not None


def source_files(root: Path) -> list[Path]:
    docs = [*(root / "docs").rglob("*.md"), *(root / "docs").rglob("*.qmd")]
    return [root / "README.md", *sorted(docs)]


def find_pinned_links(root: Path) -> list[PinnedLink]:
    version = current_version(root)
    links = []
    for path in source_files(root):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            text = VERSION_SHORTCODE.sub(version, line)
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


class HistoryError(ValueError):
    """docs/releases-history.json holds an entry the checker cannot rely on."""


def newest_archived_version(root: Path) -> str | None:
    """Version of the last entry in docs/releases-history.json, if there is one.

    The version becomes part of a URL whose failures the checker suppresses, so
    it must be a final release version X.Y.Z, as the Pages build requires.
    """
    history = root / "docs" / "releases-history.json"
    if not history.is_file():
        return None
    entries = json.loads(history.read_text(encoding="utf-8"))
    if not entries:
        return None
    version = entries[-1].get("version") if isinstance(entries[-1], dict) else None
    if not isinstance(version, str) or not is_final(version):
        raise HistoryError(
            f"{history.relative_to(root).as_posix()}: the newest entry's version "
            f"{version!r} is not a final release version X.Y.Z"
        )
    return version


def is_own_archived_edition(url: str, version: str) -> bool:
    """True for the edition of the newest archived release: the Pages build
    that serves it is the one this release's deployment runs."""
    return _starts_at_segment(url, f"https://{OWN_PAGES_PREFIX}v{version}/")


def skip_reason(url: str, version: str, archived_version: str | None) -> str | None:
    """Why a link is not requested under --skip-current-version, or None."""
    if is_own_current_version(url, version):
        return f"unreleased {version}"
    if archived_version and is_own_archived_edition(url, archived_version):
        return f"edition of {archived_version} is served once {version} is deployed"
    return None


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
        "pyproject version (they 404 until it is deployed). For a final version X.Y.Z "
        "also skip the edition of the newest release in docs/releases-history.json, "
        "which this release's deployment serves; for a release candidate that edition "
        "is live and is requested",
    )
    arguments = parser.parse_args()

    version = current_version(ROOT)
    links = find_pinned_links(ROOT)
    archived_version = None
    if arguments.skip_current_version and is_final(version):
        try:
            archived_version = newest_archived_version(ROOT)
        except HistoryError as error:
            print(error, file=sys.stderr)
            return 2
    checked = []
    skipped = []  # (link, reason) for every occurrence, as the scanner found them
    for link in links:
        reason = None
        if arguments.skip_current_version:
            reason = skip_reason(link.url, version, archived_version)
        if reason:
            skipped.append((link, reason))
        else:
            checked.append(link)

    results: dict[str, int | str] = {}
    failures = []
    for link in checked:
        if link.url not in results:
            results[link.url] = status_of(link.url)
        if results[link.url] != 200:
            failures.append(link)
            print(f"{link.path}:{link.line}: {results[link.url]} {link.url}")
    for link, reason in skipped:
        print(f"{link.path}:{link.line}: skipped ({reason}) {link.url}")

    summary = f"{len(checked)} links checked ({len(results)} unique)"
    print(f"{summary}, {len(failures)} failed, {len(skipped)} skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
