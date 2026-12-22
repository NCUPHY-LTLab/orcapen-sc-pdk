"""Two parts of `cross-review-gate.yml`, run as written in the workflow file.

- The decision: the jq program that turns reviews, threads, labels and Codex's summary
  comment into the reported status. The tests cover a Codex review that did not complete.
- The last check before `success`: the gate reads the pull request again and compares
  a snapshot (state, head, base, file count, labels) with the one it started from, as
  text, not as patterns.
"""

import json
import os
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / ".github/workflows/cross-review-gate.yml"


def workflow_line(marker: str) -> str:
    """The one line of the gate workflow that contains `marker`, without its indentation."""
    matches = [line.strip() for line in GATE.read_text().splitlines() if marker in line]
    if len(matches) != 1:
        raise AssertionError(f"expected one line containing {marker!r}, found {len(matches)}")
    return matches[0]


def pull_request(labels: list[str], head: str = "a" * 40) -> str:
    return json.dumps(
        {
            "state": "open",
            "head": {"sha": head},
            "base": {"ref": "develop", "sha": "b" * 40},
            "changed_files": 2,
            "labels": [{"name": name} for name in labels],
        }
    )


# The gate reads its path policy from the environment; without one every change is high risk.
NO_POLICY = {
    name: value for name, value in os.environ.items() if name not in ("REVIEW_TIER", "REVIEW_HUMAN")
}
HEAD = "a" * 40
CODEX = "ili-codex[bot]"
CLAUDE = "ili-claude[bot]"
CONNECTOR = "chatgpt-codex-connector[bot]"


def codex_summary(status: str, has_unresolved_findings: bool) -> dict:
    """The connector's summary comment, whose hidden line carries the review state."""
    state = {
        "code_review": {
            "commit_sha": HEAD,
            "status": status,
            "has_unresolved_findings": has_unresolved_findings,
        }
    }
    body = (
        "<!-- codex-pull-request-review-summary -->\n"
        f"<!-- codex-review-state:v1 {json.dumps(state)} -->"
    )
    return {"user": {"login": CONNECTOR}, "body": body}


# What Codex wrote on pull request #222 when its usage limit was reached.
REVIEW_NOT_COMPLETED = codex_summary("failed", has_unresolved_findings=True)


def fallback_review(state: str) -> dict:
    return {
        "user": {"login": CODEX, "type": "Bot"},
        "commit_id": HEAD,
        "state": state,
        "submitted_at": "2026-12-21T23:00:00Z",
        "body": f"_Codex cross-review of `{HEAD}` with ili-bot._",
    }


# As on pull request #191: Codex's finding stood in the review's body, without a thread.
CODEX_FINDING_WITHOUT_THREAD = {
    "user": {"login": CONNECTOR, "type": "Bot"},
    "commit_id": HEAD,
    "state": "COMMENTED",
    "submitted_at": "2026-12-21T22:00:00Z",
    "body": "Codex Review: P1 finding",
}

OPEN_CODEX_THREAD = {
    "isResolved": False,
    "comments": {"nodes": [{"author": {"login": CONNECTOR.removesuffix("[bot]")}}]},
}


class DecisionTests(unittest.TestCase):
    def decide(
        self,
        comment: dict,
        labels: tuple[str, ...] = (),
        reviews: tuple[dict, ...] = (),
        threads: tuple[dict, ...] = (),
    ) -> tuple[str, str]:
        """The status and its description for a pull request that Claude wrote."""
        program = re.search(
            r"--argjson comments \"\$comments\" '(.*?)'\)\n", GATE.read_text(), re.S
        )
        self.assertIsNotNone(program, "the gate's decision program was not found")
        texts = {
            "author": CLAUDE,
            "head": HEAD,
            "codex": CODEX,
            "claude": CLAUDE,
            "connector": CONNECTOR,
        }
        values = {
            "labels": labels,
            "reviews": reviews,
            "reactions": (),
            "threads": threads,
            "comments": (comment,),
        }
        command = ["jq", "-rn"]
        for name, text in texts.items():
            command += ["--arg", name, text]
        for name, value in values.items():
            command += ["--argjson", name, json.dumps(value)]
        completed = subprocess.run(
            [*command, program.group(1)], capture_output=True, text=True, check=True, env=NO_POLICY
        )
        state, _, description = completed.stdout.strip().partition("|")
        return state, description

    def test_a_review_that_did_not_complete_waits_and_says_so(self):
        state, description = self.decide(REVIEW_NOT_COMPLETED)
        self.assertEqual(state, "pending")
        self.assertIn("did not complete", description)

    def test_the_fallback_decides_when_codex_did_not_complete(self):
        for reviews, expected in (
            ((), "pending"),
            ((fallback_review("APPROVED"),), "success"),
            ((fallback_review("CHANGES_REQUESTED"),), "failure"),
        ):
            with self.subTest(expected=expected):
                state, _ = self.decide(
                    REVIEW_NOT_COMPLETED, labels=("codex-fallback",), reviews=reviews
                )
                self.assertEqual(state, expected)

    def test_open_codex_findings_block_an_approved_fallback(self):
        approved = (fallback_review("APPROVED"),)
        for comment, threads in (
            (REVIEW_NOT_COMPLETED, (OPEN_CODEX_THREAD,)),
            (codex_summary("completed", has_unresolved_findings=True), ()),
        ):
            with self.subTest(threads=len(threads)):
                state, _ = self.decide(
                    comment, labels=("codex-fallback",), reviews=approved, threads=threads
                )
                self.assertEqual(state, "failure")

    def test_a_failed_retry_does_not_clear_the_findings_before_it(self):
        for labels, reviews in (
            ((), (CODEX_FINDING_WITHOUT_THREAD,)),
            (("codex-fallback",), (CODEX_FINDING_WITHOUT_THREAD, fallback_review("APPROVED"))),
        ):
            with self.subTest(labels=labels):
                state, _ = self.decide(REVIEW_NOT_COMPLETED, labels=labels, reviews=reviews)
                self.assertEqual(state, "failure")

    def test_a_completed_review_without_findings_passes(self):
        state, _ = self.decide(codex_summary("completed", has_unresolved_findings=False))
        self.assertEqual(state, "success")


class SnapshotGuardTests(unittest.TestCase):
    def guard_exit_code(self, pr: str, current: str) -> int:
        script = "\n".join(
            [
                "set -euo pipefail",
                'pr=$1; current=$2; state="success"',
                workflow_line("snapshot='"),
                workflow_line('jq -c "$snapshot"'),
            ]
        )
        completed = subprocess.run(
            ["bash", "-c", script, "gate", pr, current],
            capture_output=True,
            text=True,
            check=False,
        )
        return completed.returncode

    def test_an_unchanged_pull_request_passes_whatever_its_labels(self):
        for labels in (
            [],
            ["release"],
            ["documentation"],
            ["codex-fallback", "review-done"],
            ["driver:claude", "risk:high"],
        ):
            with self.subTest(labels=labels):
                pr = pull_request(labels)
                self.assertEqual(self.guard_exit_code(pr, pr), 0)

    def test_a_label_added_during_evaluation_stops_the_gate(self):
        before = pull_request(["documentation"])
        after = pull_request(["documentation", "risk:critical"])
        self.assertEqual(self.guard_exit_code(before, after), 1)

    def test_a_new_head_during_evaluation_stops_the_gate(self):
        before = pull_request(["documentation"])
        after = pull_request(["documentation"], head="c" * 40)
        self.assertEqual(self.guard_exit_code(before, after), 1)


if __name__ == "__main__":
    unittest.main()
