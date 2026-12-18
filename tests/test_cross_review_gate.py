"""The review gate's last check before it reports success compares text, not patterns.

Before posting `success`, `cross-review-gate.yml` reads the pull request again and
compares a snapshot (state, head, base, file count, labels) with the one it started
from. The test runs those workflow lines themselves in bash, so a change to them is
tested as written.
"""

import json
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
