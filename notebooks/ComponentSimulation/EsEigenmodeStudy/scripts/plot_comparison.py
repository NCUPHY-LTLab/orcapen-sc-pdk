"""Draw the report page's interactive charts from the study's committed tables; no run is read.

For each coupon it reads ``data/<case>/``: ``comparison.csv``, ``values.csv``, ``passes.csv``, the
Eigenmode job's ``eigenmode_sacct_<job>.txt`` and ``band_geometry.json``
(``record_band_geometry.py``). It writes each chart twice, in English and in Traditional Chinese,
as a standalone page beside the report page that shows it, and one shared Plotly bundle:

- ``docs/simulation/charts/es-eigenmode/<chart>.html``
- ``docs/zh-TW/simulation/charts/es-eigenmode/<chart>.html``
- ``docs/simulation/charts/plotly.min.js``, which every chart page of both editions loads.

The charts, per coupon and then both together:

- ``bands-<coupon>``: the SA bands in the gap and the MA/MS bands on the metal, with views of a
  pad edge, a pad corner and the junction sheet.
- ``difference-<coupon>``: (ES − Eigenmode)/Eigenmode per pass, band 1+2 and band 2 per film.
- ``values-<coupon>``: each solver's mode SPR per pass.
- ``convergence``: the Eigenmode mode frequency per pass and its change from the pass before,
  for both coupons; the hover adds Palace's error indicator.
- ``last-pass``: the difference at the last pass, beside each solver's own change over its last
  step, for both coupons. The two are shown side by side, not combined.
- ``cost``: unknowns, Palace time, core-hours and peak memory per node of each run.

SPR is compared on band 1+2 and band 2 (decided on Issue #144, 2026-12-18); band 0, band 1 alone
and the Q2D totals stay in the tables, out of the charts.

    python plot_comparison.py [--data ../data] [--docs ../../../../docs]
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import plotly.graph_objects as go
from chart_page import Ink, base_layout, style_axes, write_chart
from plotly.offline import get_plotlyjs
from plotly.subplots import make_subplots

STUDY_DIR = Path(__file__).resolve().parents[1]
REPOSITORY = STUDY_DIR.parents[2]
CASES = ("grounded-square-pad-qubit", "floating-square-pad-qubit")  # the page's order
SHORT = {"grounded-square-pad-qubit": "grounded", "floating-square-pad-qubit": "floating"}
INTERFACES = ("SA", "MA", "MS")
BANDS = ("band1+band2", "band2")  # as compare_runs.py writes them
SOLVERS = ("electrostatic", "eigenmode")
# The ES runs used 30 MPI ranks x 1 OpenMP thread (study_setup.ES_RESOURCES). The committed
# comparison.json predates compare_runs.py's compute record, so the count is stated here.
ES_CORES = 30
CHART_FOLDER = Path("simulation/charts/es-eigenmode")
PLOTLY_BUNDLE = Path("simulation/charts/plotly.min.js")


@dataclass(frozen=True)
class Words:
    """The text one language's charts carry; numbers, films and bands keep their names."""

    lang: str
    folder: Path  # the edition's source folder under docs/
    plotly_src: str  # the shared bundle, relative to a chart page of this edition
    solvers: dict[str, str]
    coupons: dict[str, str]
    bands: dict[str, str]
    amr_pass: str
    on_pass: str  # hover text for one pass; {number} is the pass number
    difference_axis: str
    participation_axis: str
    change: str  # {change} is the change from the pass before, in %
    first_pass: str
    frequency_axis: str
    pass_change_axis: str
    error_indicator: str
    last_difference: str
    last_change: str  # {solver}, {first} and {last} pass numbers
    cost_panels: tuple[str, str, str, str]
    es_cost: str
    eigenmode_cost: str  # {nodes}, {cores} per node
    es_memory: str
    eigenmode_memory: str  # {nodes}
    metal_group: str
    sa_group: str
    sheet: str
    band_reach: tuple[str, str, str]  # band 0, 1, 2; {inner} and {outer} margins in µm
    not_compared: str
    views: tuple[str, str, str, str]  # whole qubit, pad edge, pad corner, junction sheet
    titles: dict[str, str]  # chart name -> page title; {coupon} where it applies


ENGLISH = Words(
    lang="en",
    folder=Path("."),
    plotly_src="../plotly.min.js",
    solvers={"electrostatic": "Electrostatic", "eigenmode": "Eigenmode"},
    coupons={
        "grounded-square-pad-qubit": "Grounded Square Pad Qubit",
        "floating-square-pad-qubit": "Floating Square Pad Qubit",
    },
    bands={"band1+band2": "band 1+2", "band2": "band 2"},
    amr_pass="AMR pass",
    on_pass="pass {number}",
    difference_axis="(ES − Eigenmode) / Eigenmode (%)",
    participation_axis="participation (×10⁻⁶)",
    change="change from the pass before: {change:+.2f} %",
    first_pass="first pass",
    frequency_axis="Eigenmode frequency (GHz)",
    pass_change_axis="change from the<br>pass before (%)",
    error_indicator="error indicator",
    last_difference="ES − Eigenmode, last pass",
    last_change="{solver}: change, pass {first} → {last}",
    # Four panels share a narrow frame, so the longer titles take two lines.
    cost_panels=(
        "Unknowns<br>(millions)",
        "Palace time<br>(s)",
        "Core-hours",
        "Peak memory<br>per node (GiB)",
    ),
    es_cost="Palace time × {cores} cores",
    eigenmode_cost="Slurm CPU time, {nodes} nodes × {cores} cores",
    es_memory="one node",
    eigenmode_memory="largest of {nodes} nodes",
    metal_group="Metal top and bottom (MA, MS)",
    sa_group="Gap (SA)",
    sheet="Junction sheet",
    band_reach=(
        "band 0: within {inner} µm",
        "band 1: {inner}–{outer} µm",
        "band 2: beyond {outer} µm",
    ),
    not_compared=", not compared",
    views=("Whole qubit", "Pad edge", "Pad corner", "Junction sheet"),
    titles={
        "bands": "{coupon}: surface bands",
        "difference": "{coupon}: ES − Eigenmode per pass",
        "values": "{coupon}: mode SPR per pass",
        "convergence": "Eigenmode convergence: mode frequency per pass",
        "last-pass": "ES − Eigenmode at the last pass, beside each solver's last step",
        "cost": "Unknowns, time, core-hours and memory per run",
    },
)
CHINESE = Words(
    lang="zh-TW",
    folder=Path("zh-TW"),
    # zh-TW pages sit at the site root and English under en/; both load the one English copy.
    plotly_src="../../../en/simulation/charts/plotly.min.js",
    solvers={"electrostatic": "靜電", "eigenmode": "本徵模態"},
    coupons=ENGLISH.coupons,
    bands=ENGLISH.bands,
    amr_pass="AMR 輪次",
    on_pass="第 {number} 輪",
    difference_axis="（靜電 − 本徵模態）／本徵模態（%）",
    participation_axis="參與率（×10⁻⁶）",
    change="相對前一輪：{change:+.2f} %",
    first_pass="第一輪",
    frequency_axis="本徵模態頻率（GHz）",
    pass_change_axis="相對前一輪（%）",
    error_indicator="誤差指標",
    last_difference="靜電 − 本徵模態，最後一輪",
    last_change="{solver}：第 {first} → {last} 輪的變化",
    cost_panels=(
        "未知數<br>（百萬）",
        "Palace 時間<br>（s）",
        "core-hour",
        "每節點峰值<br>記憶體（GiB）",
    ),
    es_cost="Palace 時間 × {cores} 核心",
    eigenmode_cost="Slurm CPU 時間，{nodes} 個節點 × {cores} 核心",
    es_memory="一個節點",
    eigenmode_memory="{nodes} 個節點中最大的",
    metal_group="金屬上下表面（MA、MS）",
    sa_group="間隙（SA）",
    sheet="接面薄片",
    band_reach=(
        "band 0：{inner} µm 以內",
        "band 1：{inner}–{outer} µm",
        "band 2：{outer} µm 以外",
    ),
    not_compared="，不列入比較",
    views=("整個 qubit", "pad 邊緣", "pad 角落", "接面薄片"),
    titles={
        "bands": "{coupon}：表面 Band",
        "difference": "{coupon}：每一輪的靜電 − 本徵模態",
        "values": "{coupon}：每一輪的 mode SPR",
        "convergence": "本徵模態收斂：每一輪的模態頻率",
        "last-pass": "最後一輪的靜電 − 本徵模態，與各求解器最後一步的變化並列",
        "cost": "每次求解的未知數、時間、core-hour 與記憶體",
    },
)


class Case(NamedTuple):
    """One coupon's committed tables."""

    name: str
    comparison: list[dict[str, str]]
    values: list[dict[str, str]]
    passes: list[dict[str, str]]
    eigenmode_job: dict[str, str]  # the parent row of the job's sacct record
    bands: dict[str, Any]


def main() -> None:
    """Every chart of the report page, in both languages, and the shared Plotly bundle."""
    arguments = parse_arguments()
    cases = [read_case(arguments.data / name) for name in CASES]
    bundle = arguments.docs / PLOTLY_BUNDLE
    bundle.parent.mkdir(parents=True, exist_ok=True)
    bundle.write_text(get_plotlyjs())
    for words in (ENGLISH, CHINESE):
        folder = arguments.docs / words.folder / CHART_FOLDER
        for name, (title, build) in charts(cases, words).items():
            write_chart(
                folder / f"{name}.html",
                build,
                lang=words.lang,
                title=title,
                plotly_src=words.plotly_src,
            )
        print(f"charts -> {folder}")


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=STUDY_DIR / "data")
    parser.add_argument("--docs", type=Path, default=REPOSITORY / "docs")
    return parser.parse_args()


def charts(cases: list[Case], words: Words) -> dict[str, tuple[str, Any]]:
    """Chart name -> its page title and a function that draws it with one theme's ink."""
    drawn: dict[str, tuple[str, Any]] = {}
    for case in cases:
        short, coupon = SHORT[case.name], words.coupons[case.name]
        drawn[f"bands-{short}"] = (
            words.titles["bands"].format(coupon=coupon),
            lambda ink, case=case: band_figure(case, words, ink),
        )
        drawn[f"difference-{short}"] = (
            words.titles["difference"].format(coupon=coupon),
            lambda ink, case=case: difference_figure(case, words, ink),
        )
        drawn[f"values-{short}"] = (
            words.titles["values"].format(coupon=coupon),
            lambda ink, case=case: values_figure(case, words, ink),
        )
    drawn["convergence"] = (
        words.titles["convergence"],
        lambda ink: convergence_figure(cases, words, ink),
    )
    drawn["last-pass"] = (
        words.titles["last-pass"],
        lambda ink: last_pass_figure(cases, words, ink),
    )
    drawn["cost"] = (words.titles["cost"], lambda ink: cost_figure(cases, words, ink))
    return drawn


# --- Reading the tables -----------------------------------------------------------------------


def read_case(folder: Path) -> Case:
    jobs = sorted(folder.glob("eigenmode_sacct_*.txt"))
    if len(jobs) != 1:
        raise SystemExit(f"{folder}: expected one eigenmode_sacct_<job>.txt, found {len(jobs)}")
    return Case(
        name=folder.name,
        comparison=read_rows(folder / "comparison.csv"),
        values=read_rows(folder / "values.csv"),
        passes=read_rows(folder / "passes.csv"),
        eigenmode_job=parent_job(jobs[0]),
        bands=json.loads((folder / "band_geometry.json").read_text()),
    )


def read_rows(path: Path, delimiter: str = ",") -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle, delimiter=delimiter))


def parent_job(path: Path) -> dict[str, str]:
    """The job's own row of ``sacct --parsable2``; its steps' time lies within it."""
    return next(row for row in read_rows(path, delimiter="|") if "." not in row["JobID"])


def solver_values(case: Case) -> dict[tuple[str, str, str], dict[int, float]]:
    """(solver, interface, band) -> pass -> mode SPR."""
    series: dict[tuple[str, str, str], dict[int, float]] = defaultdict(dict)
    for row in case.values:
        if row["quantity"] == "mode_spr" and row["band"] in BANDS:
            series[(row["solver"], row["interface"], row["band"])][int(row["pass"])] = float(
                row["value"]
            )
    return series


# --- Per coupon -------------------------------------------------------------------------------


def difference_figure(case: Case, words: Words, ink: Ink) -> go.Figure:
    """(ES − Eigenmode)/Eigenmode at equal pass numbers: one panel per film, a bar per band."""
    figure = make_subplots(
        rows=1, cols=3, shared_yaxes=True, subplot_titles=INTERFACES, horizontal_spacing=0.04
    )
    differences = []
    for column, interface in enumerate(INTERFACES, start=1):
        for band, colour in zip(BANDS, band_colours(ink), strict=True):
            points = sorted(
                (int(row["es_pass"]), float(row["error"]) * 100)
                for row in case.comparison
                if row["comparison"] == "pass"
                and (row["quantity"], row["interface"], row["band"])
                == ("mode_spr", interface, band)
            )
            differences += [error for _, error in points]
            figure.add_trace(
                go.Bar(
                    x=[number for number, _ in points],
                    y=[error for _, error in points],
                    name=words.bands[band],
                    legendgroup=band,
                    showlegend=column == 1,
                    marker={"color": colour, "line": {"width": 0}, "cornerradius": 4},
                    hovertemplate=f"{words.on_pass.format(number='%{x}')}: %{{y:+.2f}} %"
                    f"<extra>{interface} · {words.bands[band]}</extra>",
                ),
                row=1,
                col=column,
            )
    figure.update_layout(base_layout(ink))
    figure.update_layout(barmode="group", bargap=0.3, bargroupgap=0.08)
    style_axes(figure, ink)
    figure.update_xaxes(title_text=words.amr_pass, dtick=1, showgrid=False)
    figure.update_yaxes(range=centred_range(differences), **zero_line(ink))
    figure.update_yaxes(title_text=words.difference_axis, row=1, col=1)
    return figure


def band_colours(ink: Ink) -> tuple[str, str]:
    """Band 1+2 and band 2 bars: the difference is neither solver, so it is drawn in ink."""
    return ink.text, ink.muted


def centred_range(values: list[float]) -> list[float]:
    """An axis range with 0 % in the middle, so bars above and below it read alike."""
    half = max(abs(value) for value in values) * 1.15
    return [-half, half]


def zero_line(ink: Ink) -> dict[str, Any]:
    """The 0 % line every difference bar starts from."""
    return {"zeroline": True, "zerolinecolor": ink.muted, "zerolinewidth": 1}


def values_figure(case: Case, words: Words, ink: Ink) -> go.Figure:
    """Each solver's mode SPR per pass: rows band 1+2 and band 2, columns SA, MA, MS."""
    titles = [f"{interface} · {words.bands[band]}" for band in BANDS for interface in INTERFACES]
    figure = make_subplots(
        rows=2,
        cols=3,
        shared_xaxes=True,
        subplot_titles=titles,
        vertical_spacing=0.16,
        horizontal_spacing=0.07,
    )
    series = solver_values(case)
    for row, band in enumerate(BANDS, start=1):
        for column, interface in enumerate(INTERFACES, start=1):
            for solver, (colour, symbol) in zip(SOLVERS, solver_marks(ink), strict=True):
                by_pass = series[(solver, interface, band)]
                numbers = sorted(by_pass)
                changes = [words.first_pass] + [
                    words.change.format(
                        change=(by_pass[now] - by_pass[before]) / by_pass[before] * 100
                    )
                    for before, now in zip(numbers, numbers[1:], strict=False)
                ]
                figure.add_trace(
                    go.Scatter(
                        x=numbers,
                        y=[by_pass[number] * 1e6 for number in numbers],
                        text=changes,
                        name=words.solvers[solver],
                        legendgroup=solver,
                        showlegend=(row, column) == (1, 1),
                        mode="lines+markers",
                        line={"color": colour, "width": 2},
                        marker={"color": colour, "size": 7, "symbol": symbol},
                        hovertemplate=f"<b>{words.solvers[solver]}</b>, "
                        f"{words.on_pass.format(number='%{x}')}<br>%{{y:.3f}} ×10⁻⁶<br>%{{text}}"
                        f"<extra>{interface} · {words.bands[band]}</extra>",
                    ),
                    row=row,
                    col=column,
                )
    figure.update_layout(base_layout(ink))
    style_axes(figure, ink)
    figure.update_xaxes(dtick=1)
    figure.update_xaxes(title_text=words.amr_pass, row=2)
    figure.update_yaxes(title_text=words.participation_axis, col=1)
    return figure


def solver_marks(ink: Ink) -> tuple[tuple[str, str], tuple[str, str]]:
    """Electrostatic and Eigenmode keep their colour and marker in every chart."""
    return (ink.electrostatic, "circle"), (ink.eigenmode, "square")


def band_figure(case: Case, words: Words, ink: Ink) -> go.Figure:
    """The bands SCGSim cut, metal under SA, with the junction sheet on top and preset views."""
    record = case.bands
    inner, outer = (f"{margin:.1f}" for margin in record["margins_um"])
    figure = go.Figure()
    for surface, group, ramp in (
        ("metal", words.metal_group, ink.metal_bands),
        ("SA", words.sa_group, ink.sa_bands),
    ):
        for region in sorted(
            (region for region in record["regions"] if region["surface"] == surface),
            key=lambda region: region["band"],
        ):
            band = region["band"]
            reach = words.band_reach[band].format(inner=inner, outer=outer)
            name = reach + (words.not_compared if band == 0 else "")
            figure.add_trace(
                polygon_trace(
                    region["polygons"],
                    name=name,
                    fill=ramp[band],
                    edge=ink.surface,
                    group=surface,
                    group_title=group,
                    hover=f"{group}<br>{name}",
                    hatch=ink.surface if band == 0 else None,
                )
            )
    figure.add_trace(
        polygon_trace(
            record["junction_sheet"],
            name=words.sheet,
            fill=ink.sheet,
            edge=ink.sheet,
            group="sheet",
            group_title=None,
            hover=words.sheet,
        )
    )
    layout = base_layout(ink)
    layout["legend"] = {
        "x": 1.02,
        "y": 1.0,
        "yanchor": "top",
        "font": {"color": ink.text, "size": 12},
        "grouptitlefont": {"color": ink.text, "size": 12},
        "bgcolor": "rgba(0,0,0,0)",
        "tracegroupgap": 8,
    }
    layout["margin"] = {"l": 56, "r": 8, "t": 48, "b": 44}
    views = band_views(record)
    layout["updatemenus"] = [
        {
            "type": "buttons",
            "direction": "right",
            "x": 0,
            "y": 1.02,
            "xanchor": "left",
            "yanchor": "bottom",
            # Plotly paints the active button a fixed pale blue, unreadable in the dark theme.
            "showactive": False,
            "pad": {"l": 0, "t": 0, "r": 0, "b": 0},
            "bgcolor": ink.surface,
            "bordercolor": ink.axis,
            "font": {"color": ink.text, "size": 12},
            "buttons": [
                {
                    "label": label,
                    "method": "relayout",
                    "args": [{"xaxis.range": x, "yaxis.range": y}],
                }
                for label, (x, y) in zip(words.views, views, strict=True)
            ],
        }
    ]
    figure.update_layout(layout)
    style_axes(figure, ink)
    whole_x, whole_y = views[0]
    figure.update_xaxes(title_text="x (µm)", range=whole_x, constrain="domain")
    figure.update_yaxes(title_text="y (µm)", range=whole_y, scaleanchor="x", scaleratio=1)
    return figure


def polygon_trace(
    polygons: list[list[list[list[float]]]],
    *,
    name: str,
    fill: str,
    edge: str,
    group: str,
    group_title: str | None,
    hover: str,
    hatch: str | None = None,
) -> go.Scatter:
    """Polygons with holes as one filled trace: rings apart by gaps, holes wound the other way."""
    xs: list[float | None] = []
    ys: list[float | None] = []
    for polygon in polygons:
        for ring in polygon:
            xs.extend([x for x, _ in ring] + [None])
            ys.extend([y for _, y in ring] + [None])
    pattern = (
        {"shape": "/", "fgcolor": hatch, "bgcolor": fill, "size": 6, "solidity": 0.3}
        if hatch
        else None
    )
    return go.Scatter(
        x=xs,
        y=ys,
        name=name,
        mode="lines",
        fill="toself",
        fillcolor=fill,
        fillpattern=pattern,
        line={"color": edge, "width": 0.5},
        legendgroup=group,
        legendgrouptitle={"text": group_title} if group_title else None,
        hoveron="fills",
        hoverinfo="text",
        text=hover,
    )


def band_views(record: dict[str, Any]) -> list[tuple[list[float], list[float]]]:
    """Whole qubit, a straight pad edge, a pad corner and the junction sheet, as axis ranges.

    The pad edge and corner are the ones farthest from the junction sheet, so the sheet's own
    bands do not reach into them.
    """
    gap = bounds(region["polygons"] for region in record["regions"] if region["surface"] == "SA")
    sheet = bounds([record["junction_sheet"]])
    sheet_x, sheet_y = (sheet[0] + sheet[2]) / 2, (sheet[1] + sheet[3]) / 2
    pads = [
        polygons
        for entity, polygons in record["conductors"].items()
        if not entity.endswith("GROUND")
    ]
    left, bottom, right, top = bounds([pads[0]])
    middle_x, middle_y = (left + right) / 2, (bottom + top) / 2
    edges = [(left, middle_y), (right, middle_y), (middle_x, bottom), (middle_x, top)]
    corners = [(left, bottom), (left, top), (right, bottom), (right, top)]

    def farthest(points: list[tuple[float, float]]) -> tuple[float, float]:
        return max(points, key=lambda point: (point[0] - sheet_x) ** 2 + (point[1] - sheet_y) ** 2)

    def around(x: float, y: float, half: float) -> tuple[list[float], list[float]]:
        return [x - half, x + half], [y - half, y + half]

    margin = 0.05 * max(gap[2] - gap[0], gap[3] - gap[1])
    whole = ([gap[0] - margin, gap[2] + margin], [gap[1] - margin, gap[3] + margin])
    reach = 3 * record["margins_um"][-1]
    sheet_view = (
        [sheet[0] - reach, sheet[2] + reach],
        [sheet[1] - reach, sheet[3] + reach],
    )
    return [whole, around(*farthest(edges), reach), around(*farthest(corners), reach), sheet_view]


def bounds(groups) -> tuple[float, float, float, float]:
    """Left, bottom, right and top of every ring point in groups of polygons."""
    points = [
        point for polygons in groups for polygon in polygons for ring in polygon for point in ring
    ]
    xs, ys = [x for x, _ in points], [y for _, y in points]
    return min(xs), min(ys), max(xs), max(ys)


# --- Both coupons -----------------------------------------------------------------------------


def convergence_figure(cases: list[Case], words: Words, ink: Ink) -> go.Figure:
    """Eigenmode's mode frequency per pass over its change from the pass before, per coupon."""
    figure = make_subplots(
        rows=2,
        cols=len(cases),
        shared_xaxes=True,
        subplot_titles=[words.coupons[case.name] for case in cases],
        horizontal_spacing=0.1,
        vertical_spacing=0.08,
        row_heights=[0.55, 0.45],
    )
    changes = []
    for column, case in enumerate(cases, start=1):
        frequencies = {
            int(row["pass"]): float(row["value"])
            for row in case.values
            if (row["solver"], row["quantity"]) == ("eigenmode", "frequency_ghz")
        }
        indicators = {
            int(row["pass"]): float(row["error_indicator"])
            for row in case.passes
            if row["solver"] == "eigenmode"
        }
        numbers = sorted(frequencies)
        figure.add_trace(
            go.Scatter(
                x=numbers,
                y=[frequencies[number] for number in numbers],
                customdata=[indicators[number] for number in numbers],
                name=words.solvers["eigenmode"],
                showlegend=False,
                mode="lines+markers",
                line={"color": ink.eigenmode, "width": 2},
                marker={"color": ink.eigenmode, "size": 8, "symbol": "square"},
                hovertemplate=f"{words.on_pass.format(number='%{x}')}: %{{y:.4f}} GHz"
                f"<br>{words.error_indicator} %{{customdata:.4f}}"
                f"<extra>{words.coupons[case.name]}</extra>",
            ),
            row=1,
            col=column,
        )
        steps = [
            (frequencies[number] - frequencies[number - 1]) / frequencies[number - 1] * 100
            for number in numbers[1:]
        ]
        changes += steps
        figure.add_trace(
            go.Bar(
                x=numbers[1:],
                y=steps,
                name=words.solvers["eigenmode"],
                showlegend=False,
                marker={"color": ink.eigenmode, "line": {"width": 0}, "cornerradius": 4},
                hovertemplate=f"{words.on_pass.format(number='%{x}')}: %{{y:+.3f}} %"
                f"<extra>{words.coupons[case.name]}</extra>",
            ),
            row=2,
            col=column,
        )
    figure.update_layout(base_layout(ink))
    figure.update_layout(bargap=0.4, margin={"l": 72, "t": 48})
    style_axes(figure, ink)
    figure.update_xaxes(dtick=1, showgrid=False)
    figure.update_xaxes(title_text=words.amr_pass, row=2)
    figure.update_yaxes(title_text=words.frequency_axis, row=1, col=1)
    figure.update_yaxes(
        title_text=words.pass_change_axis, row=2, col=1, range=centred_range(changes)
    )
    for column in range(2, len(cases) + 1):
        figure.update_yaxes(range=centred_range(changes), row=2, col=column)
    figure.update_yaxes(row=2, **zero_line(ink))
    return figure


def last_pass_figure(cases: list[Case], words: Words, ink: Ink) -> go.Figure:
    """The last-pass difference beside each solver's own change over its last step, per coupon."""
    rows = [(interface, band) for interface in INTERFACES for band in BANDS]
    labels = [f"{interface} · {words.bands[band]}" for interface, band in rows]
    figure = make_subplots(
        rows=1,
        cols=len(cases),
        shared_yaxes=True,
        subplot_titles=[words.coupons[case.name] for case in cases],
        horizontal_spacing=0.05,
    )
    steps = {last_steps(case, solver) for case in cases for solver in SOLVERS}
    if len(steps) != 1:
        raise SystemExit(
            f"the runs' last steps differ ({sorted(steps)}); one legend cannot name them"
        )
    first, last = steps.pop()
    percents = []
    for column, case in enumerate(cases, start=1):
        last_rows = {
            (row["interface"], row["band"]): float(row["error"]) * 100
            for row in case.comparison
            if row["comparison"] == "last" and row["quantity"] == "mode_spr"
        }
        series = solver_values(case)
        bars = [
            ("difference", words.last_difference, ink.text, [last_rows[key] for key in rows])
        ] + [
            (
                solver,
                words.last_change.format(solver=words.solvers[solver], first=first, last=last),
                colour,
                [
                    (series[(solver, *key)][last] - series[(solver, *key)][first])
                    / series[(solver, *key)][first]
                    * 100
                    for key in rows
                ],
            )
            for solver, (colour, _) in zip(SOLVERS, solver_marks(ink), strict=True)
        ]
        # Plotly stacks a horizontal group from the bottom up; adding the bars in reverse
        # puts the difference on top of each row, and the reversed legend keeps its order.
        for group, name, colour, xs in reversed(bars):
            percents += xs
            figure.add_trace(
                go.Bar(
                    x=xs,
                    y=labels,
                    orientation="h",
                    name=name,
                    legendgroup=group,
                    showlegend=column == 1,
                    marker={"color": colour, "line": {"width": 0}, "cornerradius": 4},
                    hovertemplate=f"{name}<br>%{{y}}: %{{x:+.2f}} %"
                    f"<extra>{words.coupons[case.name]}</extra>",
                ),
                row=1,
                col=column,
            )
    figure.update_layout(base_layout(ink))
    figure.update_layout(
        margin={"l": 112, "t": 96},
        barmode="group",
        bargap=0.25,
        bargroupgap=0.08,
        legend={"traceorder": "reversed"},
    )
    style_axes(figure, ink)
    figure.update_xaxes(title_text="%", range=centred_range(percents), **zero_line(ink))
    figure.update_yaxes(categoryorder="array", categoryarray=labels[::-1], showgrid=False)
    return figure


def last_steps(case: Case, solver: str) -> tuple[int, int]:
    """The pass before a run's last, and its last."""
    numbers = sorted({int(row["pass"]) for row in case.values if row["solver"] == solver})
    return numbers[-2], numbers[-1]


class Cost(NamedTuple):
    """What one run used, as the cost chart shows it."""

    unknowns_m: float
    palace_s: float
    core_hours: float
    peak_gib: float
    core_note: str
    memory_note: str


def run_costs(case: Case, words: Words) -> dict[str, Cost]:
    """Each solver's last-pass unknowns and Palace time, core-hours and peak memory per node."""
    costs = {}
    job = case.eigenmode_job
    nodes = int(job["NNodes"])
    for solver in SOLVERS:
        passes = [row for row in case.passes if row["solver"] == solver]
        last = max(passes, key=lambda row: int(row["pass"]))
        palace_s = float(last["elapsed_total_s"])
        if solver == "electrostatic":
            core_hours = palace_s * ES_CORES / 3600
            core_note = words.es_cost.format(cores=ES_CORES)
            memory_note = words.es_memory
        else:
            core_hours = int(job["CPUTimeRAW"]) / 3600
            core_note = words.eigenmode_cost.format(nodes=nodes, cores=int(job["NCPUS"]) // nodes)
            memory_note = words.eigenmode_memory.format(nodes=nodes)
        costs[solver] = Cost(
            unknowns_m=int(last["unknowns"]) / 1e6,
            palace_s=palace_s,
            core_hours=core_hours,
            peak_gib=max(float(row["peak_node_memory_mb"]) for row in passes) / 1024,
            core_note=core_note,
            memory_note=memory_note,
        )
    return costs


def cost_figure(cases: list[Case], words: Words, ink: Ink) -> go.Figure:
    """Small multiples, one measure each, so no two scales share an axis."""
    figure = make_subplots(
        rows=1, cols=4, subplot_titles=words.cost_panels, horizontal_spacing=0.08
    )
    costs = {case.name: run_costs(case, words) for case in cases}
    coupons = [words.coupons[case.name].removesuffix(" Square Pad Qubit") for case in cases]
    measures = (
        # The panel titles carry the units, so the labels over the bars stay short.
        ("unknowns_m", "{:.1f}".format, None),
        ("palace_s", "{:,.0f}".format, None),
        ("core_hours", core_hours_text, "core_note"),
        ("peak_gib", "{:.0f}".format, "memory_note"),
    )
    for column, (field, label, note) in enumerate(measures, start=1):
        for solver, (colour, _) in zip(SOLVERS, solver_marks(ink), strict=True):
            runs = [costs[case.name][solver] for case in cases]
            notes = [getattr(run, note) if note else "" for run in runs]
            amounts = [getattr(run, field) for run in runs]
            figure.add_trace(
                go.Bar(
                    x=coupons,
                    y=amounts,
                    text=[label(amount) for amount in amounts],
                    name=words.solvers[solver],
                    legendgroup=solver,
                    showlegend=column == 1,
                    marker={"color": colour, "line": {"width": 0}, "cornerradius": 4},
                    textposition="outside",
                    textfont={"color": ink.text, "size": 11},
                    cliponaxis=False,
                    customdata=notes,
                    hovertemplate=f"<b>{words.solvers[solver]}</b>, %{{x}}<br>%{{text}}"
                    f"<br>%{{customdata}}<extra>{words.cost_panels[column - 1]}</extra>",
                ),
                row=1,
                col=column,
            )
    figure.update_layout(base_layout(ink))
    figure.update_layout(
        barmode="group",
        bargap=0.3,
        bargroupgap=0.08,
        uniformtext={"minsize": 11, "mode": "show"},
        margin={"t": 100},
    )
    style_axes(figure, ink)
    figure.update_xaxes(showgrid=False, tickangle=0)
    figure.update_yaxes(rangemode="tozero")
    return figure


def core_hours_text(hours: float) -> str:
    """One decimal for the few core-hours of a local run, whole hours for the cluster's."""
    return f"{hours:.1f}" if hours < 10 else f"{hours:,.0f}"


if __name__ == "__main__":
    main()
