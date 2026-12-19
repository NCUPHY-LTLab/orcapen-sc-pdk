"""Check that links to a fixed external version still resolve.

Lists the links in README.md and docs/ sources that point at a tag, a commit or
a versioned documentation site, requests each one, and exits non-zero when any
is not answered with 200. Pages name this repository's own version as
`{{< var version >}}`; the check reads it as the pyproject.toml version, as the
docs build does. Not part of PR CI: the release runbook calls it.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
import urllib.error
import urllib.parse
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


@dataclass(frozen=True)
class Answer:
    status: int | str
    # The URL that gave the status: the link's own, or the one redirects led to.
    # None when nothing answered.
    url: str | None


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
    return any(_is_at_or_below(url, base) for base in own_tag_paths) or is_own_edition(url, version)


def is_own_edition(url: str, version: str) -> bool:
    """True for this repository's documentation-site edition of one version."""
    return _is_at_or_below(url, f"https://{OWN_PAGES_PREFIX}v{version}/")


def _is_at_or_below(url: str, base: str) -> bool:
    """True when `url` names `base` or something below it, compared part by part.

    Both callers use the answer to excuse a link from the normal rule, so it is
    strict. The host must be the same and each path segment of `base` must be
    equal: `v3.0.10` is not `v3.0.1`. A URL with a segment that a client or a
    server may resolve to another place (`.`, `..`, an encoded `/` or a
    backslash) is never excused, wherever it leads: `/v3.0.1/../v3.0.0/` starts
    like the 3.0.1 edition and names the 3.0.0 one.
    """
    link, root = urllib.parse.urlsplit(url), urllib.parse.urlsplit(base)
    if (link.scheme, link.netloc.lower()) != (root.scheme, root.netloc.lower()):
        return False
    segments = link.path.split("/")
    decoded = [urllib.parse.unquote(segment) for segment in segments]
    if any(part in {".", ".."} or "/" in part or "\\" in part for part in decoded):
        return False
    root_segments = root.path.rstrip("/").split("/")
    return segments[: len(root_segments)] == root_segments


def answer_of(url: str, timeout: float = 15.0) -> Answer:
    """Answer to a HEAD, then a GET, retrying once on network errors."""
    answer = Answer("no response", None)
    for method in ("HEAD", "GET"):
        for _attempt in range(2):
            try:
                request = urllib.request.Request(
                    url, method=method, headers={"User-Agent": "link-check"}
                )
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    return Answer(response.status, response.url)
            except urllib.error.HTTPError as error:
                answer = Answer(error.code, error.url)
                break
            except (urllib.error.URLError, TimeoutError) as error:
                answer = Answer(f"error: {error}", None)
    return answer


def is_pending_404(link_url: str, answer: Answer, version: str) -> bool:
    """True when the named edition itself answers that the page is not there.

    Only a 404 given by the link's own URL counts. After a redirect, another
    URL gave the answer, and its 404 says nothing about the edition.
    """
    return answer.status == 404 and answer.url == link_url and is_own_edition(link_url, version)


def final_release_version(text: str) -> str:
    """argparse type: a final release version X.Y.Z, not a release candidate."""
    if not is_final(text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a final release version X.Y.Z")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-current-version",
        action="store_true",
        help="report, but do not request, this repository's own tag and edition of the "
        "pyproject version (they 404 until that release is published)",
    )
    parser.add_argument(
        "--pending-edition",
        metavar="VERSION",
        type=final_release_version,
        help="request this repository's documentation-site edition of the final release "
        "VERSION like every other link, but report a 404 there as pending, not as a "
        "failure (the edition is served after the next deployment); any other answer "
        "for it, and a 404 reached through a redirect, counts as usual. With "
        "--skip-current-version, VERSION cannot be the pyproject version",
    )
    arguments = parser.parse_args()

    version = current_version(ROOT)
    if arguments.skip_current_version and arguments.pending_edition == version:
        # The skip would win: the edition named for requesting would not be requested.
        parser.error(
            f"--pending-edition {version} is the pyproject version, whose links "
            "--skip-current-version does not request; name the previous release"
        )
    links = find_pinned_links(ROOT)
    skipped = [
        link
        for link in links
        if arguments.skip_current_version and is_own_current_version(link.url, version)
    ]
    checked = [link for link in links if link not in skipped]

    answers: dict[str, Answer] = {}
    failures = []
    pending = []
    for link in checked:
        if link.url not in answers:
            answers[link.url] = answer_of(link.url)
        answer = answers[link.url]
        if answer.status == 200:
            continue
        if arguments.pending_edition and is_pending_404(
            link.url, answer, arguments.pending_edition
        ):
            pending.append(link)
            continue
        failures.append(link)
        redirected = answer.url not in (None, link.url)
        note = f" (answered by {answer.url})" if redirected else ""
        print(f"{link.path}:{link.line}: {answer.status} {link.url}{note}")
    for link in skipped:
        print(f"{link.path}:{link.line}: skipped (unreleased {version}) {link.url}")
    for link in pending:
        print(
            f"{link.path}:{link.line}: pending (edition of {arguments.pending_edition} "
            f"is served after the next deployment) {link.url}"
        )

    summary = f"{len(checked)} links checked ({len(answers)} unique)"
    print(f"{summary}, {len(failures)} failed, {len(skipped)} skipped, {len(pending)} pending")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
