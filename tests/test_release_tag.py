from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / ".github/scripts/release_tag.py"
SPEC = importlib.util.spec_from_file_location("release_tag", SCRIPT)
RELEASE_TAG = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
sys.modules[SPEC.name] = RELEASE_TAG  # dataclasses look their module up here
SPEC.loader.exec_module(RELEASE_TAG)

HEAD = "a" * 40
OTHER = "b" * 40


class ParseTagTests(unittest.TestCase):
    def test_final_tag_releases_from_main(self):
        release = RELEASE_TAG.parse_tag("v3.0.1")
        self.assertEqual(
            (release.kind, release.version, release.branch), ("final", "3.0.1", "main")
        )

    def test_rc_tag_releases_from_develop(self):
        release = RELEASE_TAG.parse_tag("v3.1.0rc1")
        self.assertEqual(
            (release.kind, release.version, release.branch), ("rc", "3.1.0rc1", "develop")
        )
        self.assertEqual(RELEASE_TAG.parse_tag("v4.0.0rc12").version, "4.0.0rc12")

    def test_other_spellings_are_rejected_with_the_accepted_forms(self):
        malformed = [
            "v3.1.0-rc1",
            "v3.1.0.rc1",
            "v3.1.0rc",
            "v3.1.0rc0",
            "v3.1.0rc01",
            "v3.1.0a1",
            "v3.1.0b1",
            "v3.1.0.dev1",
            "v3.1.0.post1",
            "v3.1.0RC1",
            "3.1.0",
            "v3.1",
            "v03.1.0",
            "v3.1.0.0",
            "v3.1.0 ",
        ]
        for tag in malformed:
            with self.subTest(tag=tag):
                with self.assertRaises(RELEASE_TAG.TagError) as raised:
                    RELEASE_TAG.parse_tag(tag)
                self.assertIn("vX.Y.ZrcN with N >= 1", str(raised.exception))


class CheckTests(unittest.TestCase):
    def test_final_tag_at_main_head_with_matching_version_passes(self):
        release = RELEASE_TAG.parse_tag("v3.0.1")
        self.assertEqual(RELEASE_TAG.check(release, "3.0.1", HEAD, HEAD), [])

    def test_rc_tag_at_develop_head_with_matching_version_passes(self):
        release = RELEASE_TAG.parse_tag("v3.1.0rc1")
        self.assertEqual(RELEASE_TAG.check(release, "3.1.0rc1", HEAD, HEAD), [])

    def test_version_mismatch_names_both_versions(self):
        release = RELEASE_TAG.parse_tag("v3.1.0rc1")
        errors = RELEASE_TAG.check(release, "3.1.0", HEAD, HEAD)
        self.assertEqual(
            errors, ["Tag version 3.1.0rc1 does not equal pyproject.toml version 3.1.0."]
        )

    def test_tag_off_branch_head_names_the_branch(self):
        cases = [
            ("v3.0.1", "3.0.1", "final release", "main"),
            ("v3.1.0rc1", "3.1.0rc1", "release candidate", "develop"),
        ]
        for tag, version, kind, branch in cases:
            with self.subTest(tag=tag):
                errors = RELEASE_TAG.check(RELEASE_TAG.parse_tag(tag), version, HEAD, OTHER)
                self.assertEqual(
                    errors,
                    [
                        f"A {kind} tag must point at the head of {branch}: "
                        f"the tag is at {HEAD}, {branch} is at {OTHER}."
                    ],
                )

    def test_every_failed_condition_is_reported(self):
        release = RELEASE_TAG.parse_tag("v3.0.1")
        self.assertEqual(len(RELEASE_TAG.check(release, "3.0.0", HEAD, OTHER)), 2)


def _git(repository: Path, *arguments: str) -> str:
    command = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid"]
    result = subprocess.run(
        [*command, *arguments], cwd=repository, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


class WorkflowEntryTests(unittest.TestCase):
    """Run the script as release.yml does, against a real Git repository."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repository = Path(temporary.name) / "repository"
        self.repository.mkdir()
        self.output = Path(temporary.name) / "github-output"
        self.output.touch()
        _git(self.repository, "init", "--quiet")

    def commit(self, version: str) -> str:
        (self.repository / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n')
        _git(self.repository, "add", "pyproject.toml")
        _git(self.repository, "commit", "--quiet", "--allow-empty", "-m", version)
        return _git(self.repository, "rev-parse", "HEAD")

    def point(self, branch: str, commit: str) -> None:
        _git(self.repository, "update-ref", f"refs/remotes/origin/{branch}", commit)

    def run_script(self, tag: str) -> subprocess.CompletedProcess[str]:
        environment = {**os.environ, "TAG": tag, "GITHUB_OUTPUT": str(self.output)}
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            cwd=self.repository,
            env=environment,
            capture_output=True,
            text=True,
        )

    def test_final_tag_at_main_head_outputs_final(self):
        commit = self.commit("3.0.1")
        self.point("main", commit)
        result = self.run_script("v3.0.1")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.output.read_text(), "kind=final\n")

    def test_rc_tag_at_develop_head_outputs_rc(self):
        commit = self.commit("3.1.0rc1")
        self.point("develop", commit)
        result = self.run_script("v3.1.0rc1")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.output.read_text(), "kind=rc\n")

    def test_rc_tag_at_main_head_but_behind_develop_fails(self):
        tagged = self.commit("3.1.0rc1")
        self.point("main", tagged)
        self.point("develop", self.commit("3.1.0rc1"))
        _git(self.repository, "checkout", "--quiet", "--detach", tagged)
        result = self.run_script("v3.1.0rc1")
        self.assertEqual(result.returncode, 1)
        self.assertIn(
            "::error::A release candidate tag must point at the head of develop", result.stdout
        )
        self.assertEqual(self.output.read_text(), "")

    def test_missing_remote_branch_fails_with_a_message(self):
        self.commit("3.0.1")
        result = self.run_script("v3.0.1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("::error::Cannot resolve refs/remotes/origin/main", result.stdout)

    def test_malformed_tag_fails_before_reading_branches(self):
        self.commit("3.1.0rc1")
        result = self.run_script("v3.1.0-rc1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("::error::Tag 'v3.1.0-rc1' is not a release tag.", result.stdout)
        self.assertEqual(self.output.read_text(), "")


if __name__ == "__main__":
    unittest.main()
