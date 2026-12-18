"""Decide whether a pushed version tag is a final release or a release candidate.

release.yml runs this script first. A final tag vX.Y.Z must point at the head
of main; a release candidate tag vX.Y.ZrcN (PEP 440, N >= 1) must point at the
head of develop. Both must equal the version in pyproject.toml. The workflow
then builds the final release files (with the documentation site) or the
release candidate files (wheel and sdist only) according to the printed kind.

Usage: TAG=<tag name> python release_tag.py
Run from a checkout of the tag commit with the remote branches fetched. Writes
kind=final|rc to $GITHUB_OUTPUT when set; exits 1 with one error line per
failed condition otherwise.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

# Release numbers without leading zeros; a release candidate adds rcN, N >= 1.
# The docs build scripts in scripts/ read versions through release_number and
# is_final, so this is the one definition of a release version.
NUMBER = r"(?:0|[1-9]\d*)"
VERSION = re.compile(rf"(?P<number>{NUMBER}\.{NUMBER}\.{NUMBER})(?P<rc>rc[1-9]\d*)?")
TAG = re.compile(rf"v(?P<version>{VERSION.pattern})")

ACCEPTED = "Accepted tags: vX.Y.Z (final release) or vX.Y.ZrcN with N >= 1 (release candidate)."


@dataclass(frozen=True)
class ReleaseTag:
    kind: str  # "final" or "rc"
    version: str  # the tag without its leading v
    branch: str  # the branch whose head the tag must point at


class TagError(ValueError):
    pass


def release_number(version: str) -> tuple[int, int, int]:
    """Return (X, Y, Z) for X.Y.Z or its release candidate X.Y.ZrcN.

    An RC sorts with its final release, so every final release below X.Y.Z is
    earlier than both.
    """
    match = VERSION.fullmatch(version)
    if match is None:
        raise ValueError(f"{version!r} is not a release version X.Y.Z or X.Y.ZrcN")
    major, minor, patch = (int(part) for part in match["number"].split("."))
    return major, minor, patch


def is_final(version: str) -> bool:
    match = VERSION.fullmatch(version)
    return match is not None and match["rc"] is None


def parse_tag(tag: str) -> ReleaseTag:
    match = TAG.fullmatch(tag)
    if match is None:
        raise TagError(f"Tag {tag!r} is not a release tag. {ACCEPTED}")
    if match["rc"]:
        return ReleaseTag(kind="rc", version=match["version"], branch="develop")
    return ReleaseTag(kind="final", version=match["version"], branch="main")


def check(
    release: ReleaseTag, project_version: str, tag_commit: str, branch_head: str
) -> list[str]:
    """Return one message per failed condition; empty when the tag may be released."""
    errors = []
    if release.version != project_version:
        errors.append(
            f"Tag version {release.version} does not equal pyproject.toml version "
            f"{project_version}."
        )
    if tag_commit != branch_head:
        errors.append(
            f"A {describe(release)} tag must point at the head of {release.branch}: "
            f"the tag is at {tag_commit}, {release.branch} is at {branch_head}."
        )
    return errors


def describe(release: ReleaseTag) -> str:
    return "release candidate" if release.kind == "rc" else "final release"


def _project_version(root: Path) -> str:
    with (root / "pyproject.toml").open("rb") as file:
        return tomllib.load(file)["project"]["version"]


def _commit(revision: str) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise TagError(f"Cannot resolve {revision}; fetch the remote branches before this check.")
    return result.stdout.strip()


def main() -> int:
    try:
        release = parse_tag(os.environ["TAG"])
        errors = check(
            release,
            _project_version(Path.cwd()),
            _commit("HEAD"),
            _commit(f"refs/remotes/origin/{release.branch}"),
        )
    except TagError as error:
        errors = [str(error)]
    for error in errors:
        print(f"::error::{error}")
    if errors:
        return 1
    print(f"Tag {os.environ['TAG']} is a {describe(release)} from {release.branch}.")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as file:
            file.write(f"kind={release.kind}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
