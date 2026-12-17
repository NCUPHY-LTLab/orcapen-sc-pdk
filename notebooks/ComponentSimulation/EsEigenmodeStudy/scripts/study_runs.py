"""Read a study case back: its records, its finished runs and their passes, or refuse clearly.

A case folder holds what the prepare scripts wrote (``electrostatic_record.json``,
``eigenmode_record.json``) and the SCGSim run folders beside them. A later step needs an earlier
run finished: Eigenmode is prepared from the Electrostatic result, and the comparison reads both.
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


def read_record(case_root: Path, name: str, step: str) -> dict[str, Any]:
    """The study record ``name`` of the case, or a StudyError naming the ``step`` that writes it."""
    path = case_root / name
    if not path.is_file():
        raise StudyError(f"{path} is missing: {step} writes it; run that step for this case first")
    return json.loads(path.read_text())


def completed_run(case_root: Path, record_name: str, step: str) -> CompletedRun:
    """The case's run named by ``record_name``, resolved; a StudyError if it is not complete."""
    record = read_record(case_root, record_name, step)
    run_dir = case_root / record["run_folder"]
    try:
        resolved = resolve_palace_result(run_dir, expected_handoff_id=record["handoff_id"])
    except (FileNotFoundError, ValueError, TypeError) as error:
        raise StudyError(
            f"{run_dir} is not a complete run of handoff {record['handoff_id']}: run it to the "
            f"end and return the whole folder beside its archive. SCGSim refused it: {error}"
        ) from error
    return CompletedRun(record, run_dir, resolved, inspect_run_trustworthiness(run_dir))
