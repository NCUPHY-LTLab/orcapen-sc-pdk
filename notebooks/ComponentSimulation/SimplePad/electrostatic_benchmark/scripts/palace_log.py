"""Where each pass's time and memory went, from the reports Palace prints after every pass.

After each AMR pass Palace prints an "Elapsed Time Report (s)" and a "Peak Memory" table. Their
rows are exclusive (an indented row, such as Preconditioner under Linear Solve, is not counted in
its parent) and add up to the Total row. The times are cumulative over the run, so a pass's time is
the difference from the report before it (the Avg. column). The memory rows are how much the
per-node high-water mark rose during each phase (the Per-Node column; they add up to the HWM),
taken from the pass's own report.

SCGSim's per-pass cost records hold each pass's total time and peak memory but not this split, so
this module reads the log the run script writes (``logs/palace-<job>.log``). The groups are: the
linear solve itself, Palace's error estimator, post-processing (Cp, Surface-EPR and other tables,
with their disk output), the ParaView fields, adaptation, and the rest.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

GROUPS = {
    "linear_solve": (
        "Linear Solve",
        "Linear Solve/Setup",
        "Linear Solve/Preconditioner",
        "Linear Solve/Coarse Solve",
    ),
    "error_estimator": ("Estimation", "Estimation/Construction", "Estimation/Solve"),
    "post_processing": ("Postprocessing", "Disk IO"),
    "paraview_fields": ("Postprocessing/Paraview",),
    "adaptation": ("Adaptation", "Adaptation/Rebalancing"),
    "setup_other": ("Initialization", "Initialization/Mesh Preprocessing", "Operator Construction"),
}
UNITS_GIB = {"K": 1 / 1024**2, "M": 1 / 1024, "G": 1.0, "T": 1024.0}
_GUARD_LINE = re.compile(r"^(\S+) MemAvailable (\d+) GB(?:, lowest (\d+) GB)?")


def pass_phases(log_path: Path) -> list[dict[str, Any]]:
    """One record per pass: seconds and GiB per group, the pass's total time and peak."""
    reports = _reports(log_path.read_text(errors="replace").splitlines())
    records = []
    previous: dict[str, float] = {}
    for number, (times, memory) in enumerate(reports, start=1):
        seconds = {name: times[name] - previous.get(name, 0.0) for name in times}
        records.append(
            {
                "pass": number,
                "seconds": {
                    g: sum(seconds.get(r, 0.0) for r in rows) for g, rows in GROUPS.items()
                },
                "gib": {g: sum(memory.get(r, 0.0) for r in rows) for g, rows in GROUPS.items()},
                "pass_seconds": seconds.get("Total", 0.0),
                "cumulative_seconds": times.get("Total"),
                "peak_gib": memory.get("Total"),
            }
        )
        previous = times
    return records


def _reports(lines: list[str]) -> list[tuple[dict[str, float], dict[str, float]]]:
    """Each pass's (cumulative time rows, memory rows), keyed "Parent/Child" for indented rows."""
    reports = []
    times: dict[str, float] | None = None
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("Elapsed Time Report"):
            times, index = _table(lines, index + 2, _seconds)
            continue
        if line.startswith("Peak Memory") and times is not None:
            memory, index = _table(lines, index + 2, _gib)
            reports.append((times, memory))
            times = None
            continue
        index += 1
    return reports


def _table(lines: list[str], index: int, value) -> tuple[dict[str, float], int]:
    """Rows from ``index`` until the Total row; returns them and the index after the table."""
    rows: dict[str, float] = {}
    parent = ""
    while index < len(lines):
        line = lines[index]
        index += 1
        if line.startswith("---"):
            continue
        match = re.match(r"^(\s*)(\S.*?)\s{2,}(\S+)\s+(\S+)\s+(\S+)\s*$", line)
        if match is None:
            break
        indent, name, first, _, third = match.groups()
        if name == "Total":
            rows["Total"] = value(first, third)
            break
        key = f"{parent}/{name}" if indent else name
        parent = parent if indent else name
        rows[key] = value(first, third)
    return rows, index


def _seconds(_minimum: str, average: str) -> float:
    """The Avg. column of a time row."""
    return float(average)


def _gib(per_node: str, _hwm: str) -> float:
    """The Per-Node column of a memory row, in GiB."""
    return float(per_node[:-1]) * UNITS_GIB[per_node[-1]]


def guard_lowest(
    guard_log: Path, start: datetime, records: list[dict[str, Any]]
) -> list[int | None]:
    """The lowest MemAvailable (GB) the memory guard saw during each pass, or None without samples.

    A pass runs from the end of the one before it; its end is the run's start plus Palace's
    cumulative time, so the windows are as close as the one-minute guard lines allow.
    """
    samples = []
    for line in guard_log.read_text(errors="replace").splitlines():
        match = _GUARD_LINE.match(line)
        if match:
            stamp = datetime.fromisoformat(match.group(1))
            samples.append((stamp, int(match.group(3) or match.group(2))))
    lowest = []
    begin = start
    for record in records:
        end = start + timedelta(seconds=record["cumulative_seconds"] or 0.0)
        window = [value for stamp, value in samples if begin <= stamp <= end + timedelta(minutes=1)]
        lowest.append(min(window) if window else None)
        begin = end
    return lowest
