"""Draw the study's per-pass charts from the tables ``compare_runs.py`` wrote; no run is read.

The charts show the mode SPR of band 1+2, band 2 and the Q2D-corrected total band 2 + F·band 1
with the w = g = 10 µm record (Q2D w10). SPR convergence is judged on band 1+2 and band 2 only
(decided on Issue #144, 2026-12-18): band 0 need not converge and band 1 alone is not a headline,
so both stay in the tables but out of the charts.

- ``error_per_pass.png``: (ES − Eigenmode)/Eigenmode at equal pass numbers and at each run's
  last pass; SA, MA and MS side by side.
- ``values_per_pass_<MA|MS|SA>.png``: each run's absolute value per pass (top row) and its
  change from the pass before, in % (bottom row). The change gets its own panel under the value
  rather than a second y axis.

Each folder given to ``--tables`` gets its own charts, written beside its tables:

    python plot_comparison.py --tables <attempt>/analysis [<other attempt>/analysis ...]
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # files only, no window
import matplotlib.pyplot as plt  # noqa: E402  (after the backend is chosen)

# Categorical slots 1 to 4 in fixed order, each with its own marker so no series is told
# apart by colour alone; text and axes stay in neutral inks.
SERIES_COLOURS = ("#257de0", "#f47230", "#00b894", "#f2a600")
MARKERS = ("o", "s", "^", "D")
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e5e5e5"
INTERFACES = ("SA", "MA", "MS")
# (quantity, band) as compare_runs.py writes them, and the label the charts give them.
ERROR_SERIES = (
    ("mode_spr", "band1+band2", "band 1+2"),
    ("mode_spr", "band2", "band 2"),
    ("q2d_w10", "band2+F*band1", "Q2D w10"),
)
VALUE_PANELS = (
    ("mode_spr", "band1+band2", "band 1+2"),
    ("mode_spr", "band2", "band 2"),
    ("q2d_w10", "band2+F*band1", "Q2D w10: band 2 + F·band 1"),
)
SOLVERS = (("electrostatic", "Electrostatic"), ("eigenmode", "Eigenmode"))


def main() -> None:
    """Both chart kinds for each analysis folder."""
    plt.rcParams.update(
        {"font.size": 10, "text.color": TEXT, "axes.labelcolor": TEXT, "axes.edgecolor": MUTED}
    )
    for tables in parse_arguments().tables:
        comparison = read_rows(tables / "comparison.csv")
        values = read_rows(tables / "values.csv")
        error_chart(comparison, tables / "error_per_pass.png")
        for kind in INTERFACES:
            value_chart(values, kind, tables / f"values_per_pass_{kind}.png")
        print(f"charts -> {tables}")


def parse_arguments() -> argparse.Namespace:
    """Folders of ``comparison.csv`` and ``values.csv``; each folder's charts go beside them."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tables", type=Path, nargs="+", required=True)
    return parser.parse_args()


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def error_chart(rows: list[dict[str, str]], path: Path) -> None:
    """Relative error per pass, one panel per interface, the last-pass pair at the right end."""
    pairs = [row for row in rows if row["comparison"] == "pass"]
    numbers = sorted({int(row["es_pass"]) for row in pairs})
    last = next(row for row in rows if row["comparison"] == "last")
    positions = {**{str(number): number for number in numbers}, "last": numbers[-1] + 1.5}
    labels = [str(number) for number in numbers] + [
        f"last\nES {last['es_pass']} / EIG {last['eig_pass']}"
    ]
    figure, axes = plt.subplots(1, len(INTERFACES), figsize=(13, 4.2), sharey=True)
    for axis, kind in zip(axes, INTERFACES, strict=True):
        for slot, (quantity, band, label) in enumerate(ERROR_SERIES):
            points = [
                (positions["last" if row["comparison"] == "last" else row["es_pass"]], row)
                for row in rows
                if (row["quantity"], row["interface"], row["band"]) == (quantity, kind, band)
            ]
            line = [(x, float(row["error"]) * 100) for x, row in points if x != positions["last"]]
            end = [(x, float(row["error"]) * 100) for x, row in points if x == positions["last"]]
            style = {"color": SERIES_COLOURS[slot], "marker": MARKERS[slot], "markersize": 6}
            axis.plot(*zip(*line, strict=True), linewidth=2, label=label, **style)
            axis.plot(*zip(*end, strict=True), linestyle="none", **style)
        axis.axhline(0, color=MUTED, linewidth=1)
        axis.axvline(numbers[-1] + 0.75, color=GRID, linewidth=1)
        axis.set_xticks(list(positions.values()), labels)
        axis.set_title(kind, color=TEXT)
        axis.set_xlabel("AMR pass")
        recessive(axis)
    axes[0].set_ylabel("(ES − Eigenmode) / Eigenmode (%)")
    handles, names = axes[0].get_legend_handles_labels()
    figure.legend(handles, names, loc="upper center", ncol=len(ERROR_SERIES), frameon=False)
    figure.tight_layout(rect=(0, 0, 1, 0.92))
    figure.savefig(path, dpi=150)
    plt.close(figure)


def value_chart(rows: list[dict[str, str]], kind: str, path: Path) -> None:
    """One interface: each run's value per pass, and its change from the pass before."""
    series = defaultdict(list)
    for row in rows:
        if row["interface"] == kind:
            series[(row["quantity"], row["band"], row["solver"])].append(
                (int(row["pass"]), float(row["value"]))
            )
    figure, axes = plt.subplots(
        2, len(VALUE_PANELS), figsize=(12, 6), sharex=True, height_ratios=(3, 2)
    )
    for column, (quantity, band, title) in enumerate(VALUE_PANELS):
        value_axis, change_axis = axes[0][column], axes[1][column]
        for slot, (solver, label) in enumerate(SOLVERS):
            points = sorted(series[(quantity, band, solver)])
            style = {"color": SERIES_COLOURS[slot], "marker": MARKERS[slot], "markersize": 6}
            value_axis.plot(*zip(*points, strict=True), linewidth=2, label=label, **style)
            changes = [
                (number, (value - before) / before * 100)
                for (_, before), (number, value) in zip(points, points[1:], strict=False)
            ]
            if changes:
                change_axis.plot(*zip(*changes, strict=True), linewidth=2, **style)
        change_axis.axhline(0, color=MUTED, linewidth=1)
        # One power-of-ten offset per panel, so the three panels read alike.
        value_axis.ticklabel_format(axis="y", style="sci", scilimits=(0, 0))
        value_axis.set_title(title, color=TEXT)
        change_axis.set_xlabel("AMR pass")
        recessive(value_axis)
        recessive(change_axis)
    axes[0][0].set_ylabel(f"{kind} participation")
    axes[1][0].set_ylabel("change from previous pass (%)")
    handles, names = axes[0][0].get_legend_handles_labels()
    figure.legend(handles, names, loc="upper center", ncol=len(SOLVERS), frameon=False)
    figure.tight_layout(rect=(0, 0, 1, 0.93))
    figure.savefig(path, dpi=150)
    plt.close(figure)


def recessive(axis) -> None:
    """A light grid behind the marks and quiet spines, so the data carries the ink."""
    axis.grid(True, color=GRID, linewidth=0.8)
    axis.set_axisbelow(True)
    axis.tick_params(colors=MUTED)
    for side in ("top", "right"):
        axis.spines[side].set_visible(False)


if __name__ == "__main__":
    main()
