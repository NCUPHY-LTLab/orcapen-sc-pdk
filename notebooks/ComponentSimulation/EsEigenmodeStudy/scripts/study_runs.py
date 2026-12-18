"""Read a study attempt back: its records, its finished runs and their passes, or refuse clearly.

An attempt folder holds what the prepare scripts wrote (``electrostatic_record.json``,
``eigenmode_record.json``) and the SCGSim run folders beside them. A later step needs an earlier
run finished: Eigenmode is prepared from the Electrostatic result, and the comparison reads both.
The Electrostatic run finishes in its prepared folder; the Eigenmode run is read from what F1
returned (``returned/eigenmode``), and its prepared folder stays as it was archived.
``completed_run`` resolves a run through SCGSim, which refuses a run folder that has not returned,
did not complete, or is not the handoff the record names, and turns that refusal into a
``StudyError`` that says which step to finish first.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scgsim.palace import inspect_run_trustworthiness, resolve_palace_result


class StudyError(RuntimeError):
    """A study step cannot go on with what the case folder holds; the message says why."""


@dataclass(frozen=True)
class CompletedRun:
    """A finished run of the case: its study record, folder, SCGSim result and trust report."""

    record: dict[str, Any]
    run_dir: Path
    resolved: Any  # scgsim.palace ResolvedPalaceResult
    report: Any  # scgsim.palace PalaceTrustReport

    def mesh_sha256(self) -> str:
        """The SHA-256 of the run's initial mesh, as its handoff sealed it."""
        return self.resolved.mesh_summary()["mesh_sha256"]

    def passes(self) -> list[tuple[int, int | None]]:
        """Each pass's number and the ``palace_iteration`` that reads it (None: the result)."""
        return [
            (snapshot.pass_number, snapshot.pass_number)
            if snapshot.source.startswith("iteration")
            else (snapshot.pass_number, None)
            for snapshot in self.report.passes
        ]

    def stop(self) -> dict[str, Any]:
        """Why Palace stopped: the last error indicator against Tol, the passes against MaxIts.

        SCGSim records how the solver ended and the pass limit, not Palace's reason, so both
        facts are written beside the reason they point to.
        """
        last = self.report.passes[-1]
        tolerance = self.report.amr_tolerance
        limit = self.resolved.solver_end.passes_allowed
        reached_tolerance = None not in (last.error_norm, tolerance) and last.error_norm < tolerance
        at_limit = limit is not None and last.pass_number >= limit
        return {
            "ending": self.resolved.solver_end.ending,
            "passes": last.pass_number,
            "passes_allowed": limit,
            "last_error_indicator": last.error_norm,
            "amr_tolerance": tolerance,
            "reason": "tolerance" if reached_tolerance else "pass limit" if at_limit else "other",
        }


def read_record(attempt_root: Path, name: str, step: str) -> dict[str, Any]:
    """The attempt's study record ``name``, or a StudyError naming the ``step`` that writes it."""
    path = attempt_root / name
    if not path.is_file():
        raise StudyError(
            f"{path} is missing: {step} writes it; run that step for this attempt first"
        )
    return json.loads(path.read_text())


def completed_run(attempt_root: Path, record_name: str, run_folder: str, step: str) -> CompletedRun:
    """The run of the handoff ``record_name`` names, read from ``run_folder``, or a StudyError.

    ``run_folder`` is relative to the attempt: where the finished run is, which for a run returned
    from elsewhere is not the folder that was prepared. An unfinished run is a StudyError.
    """
    record = read_record(attempt_root, record_name, step)
    run_dir = attempt_root / run_folder
    try:
        resolved = resolve_palace_result(run_dir, expected_handoff_id=record["handoff_id"])
    except (FileNotFoundError, ValueError, TypeError) as error:
        raise StudyError(
            f"{run_dir} is not a complete run of handoff {record['handoff_id']}: run it to the "
            f"end and put the whole folder there, beside its archive. SCGSim refused it: {error}"
        ) from error
    return CompletedRun(record, run_dir, resolved, inspect_run_trustworthiness(run_dir))
