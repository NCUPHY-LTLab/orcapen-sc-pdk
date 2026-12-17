#!/usr/bin/env python3
"""Build grounded_square_pad_qubit_es_benchmark.html: Grounded Square Pad Qubit ES (runs 04, 05, 06) against the Grounded Square Pad Qubit Eigenmode
reference ("Grounded Square Pad Qubit 表面帶區收斂"), one self-contained HTML file: inline CSS, plain Plotly figures,
plotly.js embedded once (no CDN). Needs plotly 6.x.

    python gen_grounded_square_pad_qubit_benchmark.py [--data-dir DIR] [--out FILE]

Inputs, all in the data folder (default ../data): ES per-pass CSVs, summary JSONs and mode-SPR CSVs
(runs 04, 05, 06), the Eigenmode C-AMR reference CSV, the Eigenmode NC-AMR rows
(eigenmode_nc_amr_per_pass.csv, copied from the reference page's public data file) and the
Q2D-corrected totals (corrected_q2d_totals.json). Nothing is invented: a value the sources do not
give is written as 「來源未提供」.
"""

from __future__ import annotations

import argparse
import copy
import csv
import html
import json
import math
from pathlib import Path

import plotly.graph_objects as go
from plotly.offline import get_plotlyjs
from plotly.subplots import make_subplots
from run_identity import require_recorded_run_consistent  # sibling module, standard library only

HERE = Path(__file__).resolve().parent
_ARGS = argparse.ArgumentParser(description=__doc__.splitlines()[0])
_ARGS.add_argument("--data-dir", type=Path, default=HERE.parent / "data")
_ARGS.add_argument("--out", type=Path, default=HERE.parent / "grounded_square_pad_qubit_es_benchmark.html")
_OPTIONS = _ARGS.parse_known_args()[0]
RESULTS = _OPTIONS.data_dir
OUT = _OPTIONS.out
NA = "來源未提供"
IFACES = ["MA", "MS", "SA"]
TOL = 0.02

# ---------------------------------------------------------------- Eigenmode NC-AMR rows and corrected totals
# columns of the NC-AMR file: route,pass,dof(ND unknowns),freq_ghz,cum_hours,err_norm,b1_*,b2_* (MA, MS, SA)
NC_CSV = (RESULTS / "eigenmode_nc_amr_per_pass.csv").read_text()

# Q2D-corrected totals: w = g = 20 um record per pass; w = g = 10 um record, last pass only
_CORRECTED = json.loads((RESULTS / "corrected_q2d_totals.json").read_text())
CORR_W20 = _CORRECTED["w20_per_pass"]
CORR_W10_LAST = _CORRECTED["w10_last_pass"]

# Each run's summary, per-pass, mode SPR and corrected tables must come from that one run (labels,
# route, element count per pass, reference frequency); refuse a mix before drawing anything.
for _number, _route in (("04", "B"), ("05", "A"), ("06", "B")):
    require_recorded_run_consistent(RESULTS, _number, _route)
CONDUCTOR_CHECK = {"es04": "吻合（導體 0.1 µm，與紀錄的截面相同）", "es06": "吻合（導體 0.1 µm，與紀錄的截面相同）",
                   "es05": "未評估（Route A 把導體畫成 sheet，紀錄裡沒有 sheet 厚度可比）"}


# ---------------------------------------------------------------- series model
class Series:
    def __init__(self, key, tag, label, group, route, color, marker, dash):
        self.key, self.tag, self.label, self.group = key, tag, label, group
        self.route, self.color, self.marker, self.dash = route, color, marker, dash
        self.pts: list[dict] = []
        self.extra: dict = {}


def fl(x):
    return float(x)


def make_point(n, el, unk, t, mem, err, m):
    return {"pass": n, "el": el, "unk": unk, "t": t, "mem": mem, "err": err, "m": m}


def band_metrics(b1, b2, b0=None):
    m = {}
    for i in IFACES:
        m["b1_" + i] = b1[i]
        m["b2_" + i] = b2[i]
        m["c_" + i] = b1[i] + b2[i]
        if b0 is not None:
            m["b0_" + i] = b0[i]
            m["s0_" + i] = 100.0 * b0[i] / (b0[i] + b1[i] + b2[i])
    return m


def load_es():
    spec = [
        ("es04", "ES 04", "ES Route B，C-AMR（run 04）", "04", "B", 0, "circle", None,
         "run04"),
        ("es05", "ES 05", "ES Route A，C-AMR（run 05）", "05", "A", 0, "circle", "6 3",
         "run05"),
        ("es06", "ES 06", "ES Route B，C-AMR，band 網格倍數 1（run 06）", "06", "B", 1, "circle", None,
         "run06"),
    ]
    out = []
    for key, tag, label, num, route, col, mk, dash, run in spec:
        s = Series(key, tag, label, "ES", route, col, mk, dash)
        d = json.load(open(RESULTS / f"{run}_simplepad_summary.json"))
        s.extra = {k: d[k] for k in d if k != "passes"}
        s.extra["passes"] = d["passes"]
        for p in d["passes"]:
            b = p["bands"]
            m = band_metrics({i: b[i]["b1"] for i in IFACES}, {i: b[i]["b2"] for i in IFACES},
                             {i: b[i]["b0"] for i in IFACES})
            m["C"] = p["c_ff"]
            pt = make_point(p["pass"], p["elements"], p["unknowns"], p["palace_cumulative_s"], p["peak_gib"],
                            p["error_indicator"], m)
            pt["phase"] = p["phase_seconds"]
            pt["json_change"] = p.get("change_percent")
            s.pts.append(pt)
        out.append(s)
    return out


def load_eig():
    ref = list(csv.DictReader(open(RESULTS / "simplepad_eigenmode_reference_per_pass.csv")))
    nc = list(csv.DictReader(NC_CSV.strip().splitlines()))
    spec = [
        ("eigBC", "Eig B", "Eigenmode Route B，C-AMR", "B", 2, "square", None, "C"),
        ("eigBN", "Eig B NC", "Eigenmode Route B，NC-AMR", "B", 3, "triangle", None, "N"),
        ("eigAC", "Eig A", "Eigenmode Route A，C-AMR", "A", 2, "square", "6 3", "C"),
        ("eigAN", "Eig A NC", "Eigenmode Route A，NC-AMR", "A", 3, "triangle", "6 3", "N"),
    ]
    out = []
    for key, tag, label, route, col, mk, dash, kind in spec:
        s = Series(key, tag, label, "EIG", route, col, mk, dash)
        rows = [r for r in (ref if kind == "C" else nc) if r["route"] == route and (kind == "N" or True)]
        for r in sorted(rows, key=lambda r: int(r["pass"])):
            b1 = {i: fl(r["b1_" + i]) for i in IFACES}
            b2 = {i: fl(r["b2_" + i]) for i in IFACES}
            m = band_metrics(b1, b2)
            if kind == "C":
                m["freq"] = fl(r["freq_ghz"])
                pt = make_point(int(r["pass"]), int(r["elements"]), int(r["nd_unknowns"]), fl(r["palace_cumulative_s"]),
                                fl(r["peak_gib"]), fl(r["error_indicator"]), m)
            else:
                m["freq"] = fl(r["freq_ghz"])
                pt = make_point(int(r["pass"]), None, int(r["dof"]), fl(r["cum_hours"]) * 3600.0, None,
                                fl(r["err_norm"]), m)
            s.pts.append(pt)
        out.append(s)
    return out


ES = load_es()
EIG = load_eig()
ALL = ES + EIG
BY = {s.key: s for s in ALL}


def delta(s, metric):
    """Adjacent change in %, |x(n) - x(n-1)| / |x(n)|; None on pass 1 or when the series has no such metric."""
    vals = []
    for p in s.pts:
        v = p["m"].get(metric)
        vals.append(p.get(metric) if v is None else v)
    out = [None]
    for i in range(1, len(vals)):
        if vals[i] is None or vals[i - 1] is None:
            out.append(None)
        else:
            out.append(100.0 * abs(vals[i] - vals[i - 1]) / abs(vals[i]))
    return out


# consistency of our recomputed change with the summary JSON (printed, not hidden)
def check_against_json():
    worst = 0.0
    for s in ES:
        for i, p in enumerate(s.pts):
            jc = p["json_change"]
            if not jc:
                continue
            for k in IFACES:
                mine = delta(s, "c_" + k)[i]
                worst = max(worst, abs(mine - jc[f"{k}_500nm"]))
    return worst


# ---------------------------------------------------------------- formatting
def esc(s):
    return html.escape(str(s), quote=True)


def fnum(v, d=0):
    return f"{v:,.{d}f}"


def pct(v):
    if v is None:
        return "—"
    return f"{v:.1f}" if v >= 10 else f"{v:.2f}"


def sci(v):
    return f"{v:.3e}"


def fsec(v):
    if v < 10:
        return f"{v:.1f} s"
    if v < 1000:
        return f"{v:.0f} s"
    return f"{v:,.0f} s"


def fmin(v):
    return f"{v/60:.1f} 分鐘" if v < 3600 else f"{v/3600:.2f} 小時"


SUP = {"-": "⁻", "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹"}


def sup(n):
    return "".join(SUP[c] for c in str(n))


def na():
    return f"<span class='na'>{NA}</span>"


# ---------------------------------------------------------------- Plotly helpers
# corrected (Q2D) w=g=20 um totals become one more metric of the ES points
for _k, _v in CORR_W20.items():
    for _idx, _p in enumerate(BY[_k].pts):
        for _i in IFACES:
            _p["m"][f"q_{_i}"] = _v[_i][_idx]

PCOL = ["#2f84e6", "#ef6b2a", "#00b28f", "#e0a000"]
PSYM = {"circle": "circle", "square": "square", "triangle": "triangle-up"}
GRAY = "#8c8c88"
FIGS = {"n": 0}


def val_of(p, metric):
    v = p["m"].get(metric)
    return p.get(metric) if v is None else v


APPX = {}   # per-pass detail tables, collected while the body is built and printed in the appendix


def finalize(fig):
    """One layout pass for every figure: fonts, margins, tick labels, button rows, legend, reference labels."""
    grid = fig.layout.meta == "grid"
    fig.update_layout(font=dict(size=15), hoverlabel=dict(font=dict(size=13)))
    for a in fig.layout.annotations:
        if a.xref == "paper" and a.yref == "paper":
            a.font = dict(size=18, color=GRAY)      # subplot titles
        else:
            a.font = dict(size=14, color=GRAY)
    ys = {}
    for t in fig.data:
        ys.setdefault(t.yaxis or "y", []).extend(v for v in (t.y or []) if v is not None and not isinstance(v, str))
    fig.update_xaxes(automargin=True, title_standoff=14, title_font=dict(size=16), tickfont=dict(size=14))
    fig.update_yaxes(automargin=True, title_standoff=14, title_font=dict(size=16), tickfont=dict(size=14))
    for ax in fig.select_xaxes():
        if ax.type == "log":
            ax.update(dtick="D2", minor=dict(showgrid=False, ticks=""))
    for ax in fig.select_yaxes():
        if ax.type == "log":
            vals = [v for v in ys.get(ax.plotly_name.replace("yaxis", "y"), []) if v and v > 0]
            span = (math.log10(max(vals)) - math.log10(min(vals))) if len(vals) > 1 else 0
            # decade labels only when the data covers 2+ decades; narrower ranges keep 1, 2, 5 but no minor-label clutter
            ax.update(dtick=1 if span >= 2 else "D2", minor=dict(showgrid=False, ticks=""))
    if not grid:
        return
    nr = len(fig._grid_ref)
    menus = list(fig.layout.updatemenus)
    mrows = max([0 if k < 2 else k - 1 for k in range(len(menus))] + [0]) + 1
    plot_h = 360 + 380 * (nr - 1)
    t, b = 50 + 44 * mrows + 35, 170
    new = []
    for k, m in enumerate(menus):
        r = 0 if k < 2 else k - 1
        new.append(dict(m.to_plotly_json(), y=1 + (50 + 44 * r) / plot_h, yanchor="bottom", pad=dict(t=2, b=2, l=6, r=6),
                        font=dict(size=14, color=GRAY)))
    fig.update_layout(updatemenus=new, height=plot_h + t + b, margin=dict(l=90, r=40, t=t, b=b),
                      legend=dict(orientation="h", yanchor="top", y=-(110 / plot_h), x=0, font=dict(size=14)))


def fig_html(fig):
    finalize(fig)
    FIGS["n"] += 1
    return fig.to_html(full_html=False, include_plotlyjs=False, div_id=f"fig{FIGS['n']}",
                       config={"displaylogo": False, "responsive": True})


def hover_text(s, p, label, value_txt, d):
    unk = fnum(p["unk"]) + ("（H1 純量）" if s.group == "ES" else "（ND 向量）")
    t = (f"<b>{s.label}</b><br>第 {p['pass']} 輪<br>元素數 {fnum(p['el']) if p['el'] is not None else NA}"
         f"<br>未知數 {unk}<br>{label} {value_txt}")
    if "C_sigma" in p["m"]:
        t += f"<br>C_Σ {p['m']['C_sigma']:.4f} fF<br>L {p['m']['L_nh']:.4f} nH<br>f（由 C_Σ、L 算出）{p['m']['f_formula']:.5f} GHz"
        if "L_match" in p["m"]:
            t += f"<br>L_matched {p['m']['L_match']:.5f} nH"
        if "L_fit" in p["m"]:
            t += f"<br>L_fit {p['m']['L_fit']:.4f} nH"
    if d is not None:
        t += f"<br>相鄰變化 Δ {d:.3g} %"
    return t


XT = {"el": "元素數（DOFs，百萬 tets，對數軸）", "pass": "輪數（Passes）"}
MENU_STYLE = dict(bgcolor="rgba(128,128,128,.12)", bordercolor="rgba(128,128,128,.4)", font=dict(color=GRAY, size=11))


def add_menus(fig, tmeta, xnames, height, extra_menus=(), tnames=None):
    """Plotly updatemenus: Route (all / B / A) toggles trace visibility, x axis (DOFs / Passes) swaps x data and axis."""
    ph = max(height - 150, 200)
    y1 = 1 + 52 / ph
    route_btns = []
    for lab, r in (("兩條 Route", None), ("Route B", "B"), ("Route A", "A")):
        vis = [(r is None or m["route"] == r) for m in tmeta]
        route_btns.append(dict(label=lab, method="restyle", args=[{"visible": vis}]))
    x_btns = []
    for lab, mode in (("DOFs（元素數）", "el"), ("Passes（輪數）", "pass")):
        rel = {}
        for nm in xnames:
            rel[f"{nm}.type"] = "log" if mode == "el" else "linear"
            if tnames is None or nm in tnames:
                rel[f"{nm}.title.text"] = XT[mode]
            rel[f"{nm}.autorange"] = True
            rel[f"{nm}.dtick"] = "D2" if mode == "el" else 1
        x_btns.append(dict(label=lab, method="update", args=[{"x": [m["x_" + mode] for m in tmeta]}, rel]))
    menus = [dict(type="buttons", direction="right", x=0, xanchor="left", y=1, active=0, buttons=route_btns, **MENU_STYLE),
             dict(type="buttons", direction="right", x=0.4, xanchor="left", y=1, active=0, buttons=x_btns, **MENU_STYLE)]
    for m in extra_menus:      # positions are set in finalize(): row 0 = Route + x axis, then one row per extra menu
        menus.append(dict(m, x=0, xanchor="left", y=1, **MENU_STYLE))
    fig.update_layout(updatemenus=menus)


def grid_fig(cells, rows, cols, titles, height):
    """cells: {(row, col): dict(series, metric, kind val|delta, name, vf, tickfmt, ylog, ref, reflab)}.
    One figure; Route and DOFs/Passes are updatemenus buttons."""
    fig = make_subplots(rows=rows, cols=cols, subplot_titles=titles, horizontal_spacing=0.09, vertical_spacing=0.15,
                        shared_xaxes=True)
    fig.update_layout(meta="grid")
    seen = set()
    tmeta = []
    xnames = []
    tnames = []
    for (r, c), cell in sorted(cells.items()):
        metric, kind = cell["metric"], cell["kind"]
        for s in cell["series"]:
            dm = delta(s, metric) if not cell.get("nodelta") else None
            xe, xp, ys, tx = [], [], [], []
            for idx, p in enumerate(s.pts):
                v = val_of(p, metric)
                if v is None:
                    continue
                d = dm[idx] if dm else None
                if kind == "delta" and d is None:
                    continue
                ys.append(d if kind == "delta" else v)
                tx.append(hover_text(s, p, cell["name"], cell["vf"](v), d))
                xe.append(p["el"] / 1e6 if p["el"] is not None else None)
                xp.append(p["pass"])
            if not ys:
                continue
            fig.add_trace(go.Scatter(
                x=xe, y=ys, mode="lines+markers", name=s.label, legendgroup=s.key, showlegend=s.key not in seen,
                legendrank=(ALL.index(s) if s in ALL else ALL.index(BY[s.key.replace("_10", "")])) * 10 + (1 if getattr(s, "fade", False) else 0),
                opacity=0.45 if getattr(s, "fade", False) else 1,
                line=dict(color=PCOL[s.color], width=2, dash="dot" if getattr(s, "fade", False) else ("dash" if s.dash else "solid")),
                marker=dict(symbol=PSYM[s.marker], size=7, color=PCOL[s.color]),
                hovertext=tx, hovertemplate="%{hovertext}<extra></extra>"), row=r, col=c)
            tmeta.append(dict(route=s.route, x_el=xe, x_pass=xp))
            seen.add(s.key)
        sp = fig.get_subplot(r, c)
        xnames.append(sp.xaxis.plotly_name)
        if r == rows:
            tnames.append(sp.xaxis.plotly_name)
        fig.update_xaxes(type="log", title_text=XT["el"] if r == rows else None, row=r, col=c)
        fig.update_yaxes(type="log" if cell.get("ylog") else "linear", tickformat=cell.get("tickfmt"),
                         title_text=cell.get("ytitle"), row=r, col=c)
        if cell.get("ref") is not None:
            fig.add_hline(y=cell["ref"], line_dash="dash", line_color=GRAY, line_width=1.5, row=r, col=c,
                          annotation_text=cell.get("reflab", ""), annotation_position="top right",
                          annotation_font_color=GRAY, annotation_font_size=14)
    style(fig, height)
    add_menus(fig, tmeta, xnames, height, tnames=tnames)
    return fig_html(fig)


def style(fig, height):
    fig.update_layout(
        height=height, autosize=True, hovermode="closest", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=GRAY, size=11, family="-apple-system, PingFang TC, Noto Sans TC, sans-serif"),
        margin=dict(l=70, r=20, t=40, b=40),
        legend=dict(orientation="h", y=-0.2, x=0, font=dict(size=11)),
        hoverlabel=dict(bgcolor="rgba(25,25,25,.94)", font=dict(color="#fff", size=12), align="left"))
    fig.update_xaxes(gridcolor="rgba(128,128,128,.22)", linecolor=GRAY, zeroline=False)
    fig.update_yaxes(gridcolor="rgba(128,128,128,.22)", linecolor=GRAY, zeroline=False)
    fig.update_annotations(font=dict(size=12, color=GRAY))


def one_col(series, metric, name, vf, tickfmt, ytitle):
    """Value panel with the adjacent-change panel below it."""
    base = dict(series=series, metric=metric, name=name, vf=vf)
    cells = {(1, 1): dict(base, kind="val", tickfmt=tickfmt, ytitle=ytitle),
             (2, 1): dict(base, kind="delta", ylog=True, ytitle="Δ%（對數軸）", ref=1.0, reflab="1 %")}
    return cells, 2, [f"{name}", "相鄰變化 Δ%（對數軸）"]


# ---------------------------------------------------------------- mode SPR (ES -> circuit -> mode), when the file exists
import os
import re

SPR_DIR = RESULTS
SPR_COLS = {"run", "pass", "elements", "interface", "band", "kind", "participation", "c_sigma_ff", "l_nh",
            "f_formula_ghz", "f_scnsim_ghz", "f_eig_ghz"}
SPR_BAND = {"c": "band1+band2", "b1": "band1", "b2": "band2"}
SPRD: dict = {}
SPR_STATUS = "waiting"  # waiting | ok | error:<message>


def load_spr():
    global SPR_STATUS
    files = {n: SPR_DIR / f"run{n}_mode_spr.csv" for n in ("04", "05", "06")}
    if not any(f.exists() for f in files.values()):
        return
    try:
        for n, f in files.items():
            if not f.exists():
                continue
            rows = list(csv.DictReader(open(f)))
            miss = SPR_COLS - set(rows[0].keys())
            if miss:
                raise ValueError(f"{f.name} 缺欄位 {sorted(miss)}")
            key = f"es{n}"
            for r in rows:
                n_pass = int(float(r["pass"]))
                d = SPRD.setdefault(key, {}).setdefault(n_pass, dict(raw={}, corr20={}, corr10={}))
                d.update(f_mode=fl(r["f_scnsim_ghz"]), C=fl(r["c_sigma_ff"]), L=fl(r["l_nh"]), f_formula=fl(r["f_formula_ghz"]),
                         f_sc=fl(r["f_scnsim_ghz"]), f_eig=fl(r["f_eig_ghz"]) if r["f_eig_ghz"] not in ("", "nan") else None)
                if r.get("l_fit_nh") not in (None, "", "nan"):  # optional columns; absent until the CSVs gain them
                    d.update(L_fit=fl(r["l_fit_nh"]), dL_ph=fl(r["l_fit_minus_l_ph"]) if r.get("l_fit_minus_l_ph") not in (None, "", "nan") else None,
                             f_lfit=fl(r["f_at_l_fit_ghz"]) if r.get("f_at_l_fit_ghz") not in (None, "", "nan") else None)
                if r.get("l_matched_nh") not in (None, "", "nan"):  # optional columns for the 1 MHz criterion
                    d.update(L_match=fl(r["l_matched_nh"]),
                             f_lm=fl(r["f_at_l_matched_ghz"]) if r.get("f_at_l_matched_ghz") not in (None, "", "nan") else None,
                             df_mhz=fl(r["df_at_l_matched_mhz"]) if r.get("df_at_l_matched_mhz") not in (None, "", "nan") else None)
                v = fl(r["participation"])
                if r["kind"] == "raw":
                    d["raw"][(r["interface"], r["band"])] = v
                elif r["kind"] == "corrected_w20" and r["band"] == "total":
                    d["corr20"][r["interface"]] = v
                elif r["kind"] == "corrected_w10" and r["band"] == "total":
                    d["corr10"][r["interface"]] = v
        SPR_STATUS = "ok"
    except Exception as exc:  # the page must still build; the story shows the reason
        SPR_STATUS = f"error:{exc}"
        SPRD.clear()


load_spr()
SPR_OK = SPR_STATUS == "ok"
if SPR_OK:
    for _k, _per in SPRD.items():
        for _p in BY[_k].pts:
            _d = _per.get(_p["pass"])
            if _d:
                _p["m"]["freq"] = _d["f_mode"]
                _p["m"]["C_sigma"] = _d["C"]
                _p["m"]["L_nh"] = _d["L"]
                _p["m"]["f_formula"] = _d["f_formula"]
                if "L_fit" in _d:
                    _p["m"]["L_fit"] = _d["L_fit"]
                if _d.get("f_lm") is not None:
                    _p["m"]["L_match"] = _d["L_match"]
                    _p["m"]["f_lm"] = _d["f_lm"]


LM_OK = SPR_OK and any(d.get("f_lm") is not None for per in SPRD.values() for d in per.values())


def es_band(ek, n, a, i):
    """ES band value of one pass: mode SPR when the file exists, otherwise the unit-excitation participation."""
    if SPR_OK:
        d = SPRD.get(ek, {}).get(n)
        if d is None or (i, SPR_BAND[a]) not in d["raw"]:
            return None
        return d["raw"][(i, SPR_BAND[a])]
    return pt_of_pass(ek, n)["m"][f"{a}_{i}"]


def pt_of_pass(key, n):
    return next(p for p in BY[key].pts if p["pass"] == n)


# ---------------------------------------------------------------- derived numbers for the text
def last(s):
    return s.pts[-1]


def first_pass(s, pred):
    for i, p in enumerate(s.pts):
        if pred(i, p):
            return p
    return None


def milestones():
    """per series: C (ES) or frequency (Eigenmode) <= 1 %, <= 0.1 %, all three band1+2 <= 1 %."""
    out = {}
    for s in ALL:
        dm = delta(s, "C" if s.group == "ES" else "freq")
        db = {i: delta(s, "c_" + i) for i in IFACES}
        out[s.key] = {
            "q1": first_pass(s, lambda k, p: dm[k] is not None and dm[k] <= 1.0),
            "q01": first_pass(s, lambda k, p: dm[k] is not None and dm[k] <= 0.1),
            "band": first_pass(s, lambda k, p: all(db[i][k] is not None and db[i][k] <= 1.0 for i in IFACES)),
        }
    return out


MS = milestones()
JSON_DEV = check_against_json()


def levels_for(s):
    return s.extra["band_credibility"]["levels_percent"]


def reached(s):
    """For an ES run: per interface, band2 and band1+2 last-pass change against the reference last step."""
    lev = levels_for(s)
    jc = last(s)["json_change"]
    res = {}
    for i in IFACES:
        res[i] = {"b2": (jc[f"{i}_b2"], lev[f"{i}_b2"], jc[f"{i}_b2"] <= lev[f"{i}_b2"]),
                  "c": (jc[f"{i}_500nm"], lev[f"{i}_500nm"], jc[f"{i}_500nm"] <= lev[f"{i}_500nm"])}
    return res


REACH = {s.key: reached(s) for s in ES}
EIG_FOR = {"es04": BY["eigBC"], "es05": BY["eigAC"], "es06": BY["eigBC"]}
EIG_NC_FOR = {"es04": BY["eigBN"], "es05": BY["eigAN"], "es06": BY["eigBN"]}


def reach_text(key):
    r = REACH[key]
    ok = [i for i in IFACES if r[i]["b2"][2] and r[i]["c"][2]]
    bad = [i for i in IFACES if not (r[i]["b2"][2] and r[i]["c"][2])]
    return ok, bad


def last_pass_within(s, seconds):
    c = [p for p in s.pts if p["t"] <= seconds]
    return c[-1] if c else None


# ---------------------------------------------------------------- sections
PAIRS = [("es04", "eigBC"), ("es06", "eigBC"), ("es05", "eigAC")]


def final_diffs():
    """(ES - Eig) / Eig in %, final pass of each ES run against the final pass of the same-route Eigenmode C-AMR."""
    out = {}
    for ek, gk in PAIRS:
        e, g = last(BY[ek]), last(BY[gk])
        out[ek] = {(a, i): 100.0 * (e["m"][f"{a}_{i}"] - g["m"][f"{a}_{i}"]) / g["m"][f"{a}_{i}"]
                   for a in ("b1", "b2", "c") for i in IFACES}
    return out


def sec_final_compare():
    d = final_diffs()
    hdr = ("<tr><th class='l'>ES（最後一輪）</th><th class='l'>對 Eigenmode C-AMR</th>"
           + "".join(f"<th>{n} {i}</th>" for n in ("band 1", "band 2", "band 1+2") for i in IFACES) + "</tr>")
    rows = []
    for ek, gk in PAIRS:
        e, g = last(BY[ek]), last(BY[gk])
        cells = f"<td class='l'>{esc(BY[ek].label)}（第 {e['pass']} 輪，{fnum(e['el'])} tets）</td><td class='l'>{esc(BY[gk].label)}（第 {g['pass']} 輪，{fnum(g['el'])} tets）</td>"
        for a in ("b1", "b2", "c"):
            for i in IFACES:
                v = d[ek][(a, i)]
                cells += f"<td class='{'ok' if abs(v) <= 1 else ''}'>{v:+.2f}</td>"
        rows.append(f"<tr data-keys='{ek} {gk}'>{cells}</tr>")
        vals = "".join(f"<td>{sci(e['m'][f'{a}_{i}'])} / {sci(g['m'][f'{a}_{i}'])}</td>" for a in ("b1", "b2", "c") for i in IFACES)
        rows.append(f"<tr class='dim' data-keys='{ek} {gk}'><td class='l'>　ES / Eigenmode 的 p</td><td></td>{vals}</tr>")
    return ("<h3 class='subh'>最後一輪 band 值：ES（單位激發）對 Eigenmode</h3>"
            "<p class='cap'>單位激發的 participation；(ES − Eig) / Eig（%），ES 最後一輪對同 Route 的 Eigenmode C-AMR 最後一輪；綠＝|差| ≤ 1 %；灰列＝ES / Eigenmode 的 p。</p>"
            f"<div class='tw'><table><thead>{hdr}</thead><tbody>" + "".join(rows) + "</tbody></table></div>")


def sec_setup():
    rows = [
        ("結構", "OrcaPen Grounded Square Pad Qubit：方形 pad 200 µm、間隙 20 µm、晶片 1000 µm；真空（250, 250, 1000 µm）；單晶片堆疊，0.1 µm Al；LiteratureCentral 的 MA、MS、SA 薄膜，帶區邊界 0.5 與 1.0 µm",
         "同一個結構（ES 照抄 Eigenmode 參考的設定）"),
        ("求解器", "Palace Electrostatic：pad 是唯一 terminal，接地 Net 為 0 V（pad 的單位激發，與 Eigenmode 的 qubit mode 電壓向量一致）；沒有 10 nH 接面電感",
         "Palace 本徵模（Eigenmode），qubit mode；有 10 nH 接面電感"),
        ("有限元階數", "order 2（純量 H1）", "p = 2（向量 ND）"),
        ("AMR", "協調（C）AMR，UpdateFraction 0.35，Tol 0.02，Route B 最多 10 輪、Route A 最多 20 輪，每輪都保留；線性解 1e-6、2000 次迭代",
         "NC-AMR 與 C-AMR 兩種，UpdateFraction 0.35，Tol 0.02，Route B 最多 10 輪、Route A 最多 20 輪；C-AMR 與 NC-AMR 只差 Nonconformal 一項"),
        ("網格配方", "Route B（run 04）：SCGSim 預設 FeatureRecipe；Route A（run 05）：band_mesh_size_multiple 8、max_size_divisor 10；run 06 = run 04 加 band_mesh_size_multiple 1。Delaunay、幾何階數 1",
         "Route B：預設 Feature 網格，約 150 萬 ND 未知數起算；Route A：較粗的 Feature 網格，約 30 萬 ND 未知數起算"),
        ("起始網格大小", f"run 04 {fnum(BY['es04'].pts[0]['el'])}、run 05 {fnum(BY['es05'].pts[0]['el'])}、run 06 {fnum(BY['es06'].pts[0]['el'])} tets",
         f"Route B {fnum(BY['eigBC'].pts[0]['el'])}、Route A {fnum(BY['eigAC'].pts[0]['el'])} tets（C-AMR；NC-AMR 的元素數{NA}）"),
        ("平行與綁核", "32 MPI × 1 OpenMP，Open MPI 每個 rank 綁一個實體 core", "30 MPI × 2 OpenMP（參考當時的設定）"),
        ("Palace 版本", "Palace #1123 build", "Palace 0.18.1"),
        *([("ES 電路 L", f"L = {next(d['L_match'] for per in SPRD.values() for d in per.values() if d.get('L_match') is not None):.5f} nH"
            "（在配對 A 擬合，使 f 與 Eigenmode 相同）；設計值 10 nH 另列", "10 nH 接面電感")] if LM_OK else []),
        ("輸出", "不輸出場檔", "來源未提供"),
    ]
    t = ('<div class="tw"><table class="setup"><thead><tr><th class="l">項目</th><th class="l">ES（新）</th>'
         '<th class="l">Eigenmode（先前報告，當基準）</th></tr></thead><tbody>')
    for a, b, c in rows:
        t += f"<tr><td class='l k'>{a}</td><td class='l'>{b}</td><td class='l'>{c}</td></tr>"
    t += "</tbody></table></div>"
    bands = ("<p class='cap'>band 0 = 0–0.5 µm；band 1 = 0.5–1.0 µm；band 2 = ≥ 1.0 µm；band 1+2 = band 1 + band 2（收斂判準）。"
             "MA = 接地頂面 + pad 頂面；MS = 接地底面 + pad 底面；SA = 間隙內基板頂面。ES 三個 run：04 = Route B，05 = Route A，06 = Route B 加 band 網格倍數 1。</p>")
    foot = ("<p class='foot'>ES 未知數為純量 H1，Eigenmode 為向量 ND，不可直接比。run 05 起始網格 171,356 tets，Eigenmode Route A 為 42,820 tets。"
            f"Eigenmode NC-AMR 沒有元素數與峰值記憶體（{NA}）。Tol 0.02 照抄 Eigenmode 參考，Palace 自己停下。</p>")
    return t + foot + bands


def sec_controls():
    return ("<p class='cap'>藍＝ES Route B / A（run 04、05），橙＝ES band 網格倍數 1（run 06），青＝Eigenmode C-AMR，黃＝Eigenmode NC-AMR；虛線＝Route A；圓＝ES，方塊＝C-AMR，三角＝NC-AMR。"
            "Δ% = |x(n) − x(n−1)| / |x(n)|，水平虛線＝1 %。左欄橫軸元素數、右欄橫軸輪數；Eigenmode NC-AMR 沒有元素數，只在輪數欄。</p>")


def freq_table():
    rows = []
    for ek in ("es04", "es05", "es06"):
        for p in BY[ek].pts:
            d = SPRD.get(ek, {}).get(p["pass"])
            if not d or d["f_eig"] is None:
                continue
            fe = d["f_eig"]

            def row(lab, L, f, dl, mhz=None):
                diff = 100.0 * (f - fe) / fe
                mh = f"{mhz:+.3f}" if mhz is not None else f"{1000 * (f - fe):+.3f}"
                return (f"<tr data-keys='{ek}'><td class='l'>{esc(BY[ek].label)}</td><td>{p['pass']}</td><td>{fnum(p['el'])}</td>"
                        f"<td>{d['C']:.4f}</td><td class='l'>{lab}</td><td>{L:.4f}</td><td>{dl}</td><td>{f:.5f}</td>"
                        f"<td>{fe:.5f}</td><td class='{'ok' if abs(diff) <= 1 else ''}'>{diff:+.3f} %</td>"
                        f"<td class='{'ok' if abs(float(mh)) <= 1 else ''}'>{mh}</td></tr>")
            if d.get("L_match") is not None and d.get("f_lm") is not None:
                rows.append(row("L_matched", d["L_match"], d["f_lm"], f"{1000 * (d['L_match'] - d['L']):+.1f}", mhz=d.get("df_mhz")))
            rows.append(row("設計 L", d["L"], d["f_formula"], "—"))
            if d.get("L_fit") is not None and d.get("f_lfit") is not None:
                dl = f"{d['dL_ph']:+.1f}" if d.get("dL_ph") is not None else f"{1000 * (d['L_fit'] - d['L']):+.1f}"
                rows.append(row("擬合 L_fit", d["L_fit"], d["f_lfit"], dl))
    return ("<div class='tw'><table class='final'><thead><tr><th class='l'>ES</th><th>輪</th><th>元素數</th><th>C_Σ（fF）</th>"
            "<th class='l'>L</th><th>L（nH）</th><th>ΔL = L' − L（pH）</th><th>f 由 C_Σ、L 算出（GHz）</th>"
            "<th>Eigenmode f（同輪，GHz）</th><th>(ES − Eig) / Eig</th><th>f（Electrostatic）− f（Eigenmode）（MHz）</th></tr></thead>"
            "<tbody>" + "".join(rows) + "</tbody></table></div>"
            "<p class='foot'>L_fit：令 ES 頻率等於 Eigenmode 頻率所需的 L；L_matched：在組合 A 擬合、各輪共用的 L；兩者欄位未提供時只列設計 L。</p>")


def sec_c_freq():
    out = []
    if SPR_OK:
        cells, rows, titles = one_col(ES, "C_sigma", "C_Σ", lambda v: f"{v:.4f} fF", ".2f", "C_Σ（fF）")
        out.append("<h3>ES：C_Σ（fF）</h3>" + grid_fig(cells, rows, 1, titles, 560))
        if LM_OK:
            fs = []
            for e0 in ES:
                m0 = copy.copy(e0)
                m0.label = e0.label + " · f @ L_matched"
                m0.pts = [dict(p, m=dict(p["m"])) for p in e0.pts]
                fs.append(m0)
                m1 = copy.copy(e0)
                m1.key, m1.fade = e0.key + "_10", True
                m1.label = e0.label + " · f @ 設計 L 10 nH"
                m1.pts = [dict(p, m=dict(p["m"], f_lm=p["m"]["f_formula"])) for p in e0.pts]
                fs.append(m1)
            cells, rows, titles = one_col(fs, "f_lm", "f（ES）", lambda v: f"{v:.5f} GHz", ".4f", "f（GHz）")
            out.append("<h3>ES：mode 頻率 f（L_matched；淡虛線＝設計 L 10 nH）</h3>" + grid_fig(cells, rows, 1, titles, 560))
        else:
            cells, rows, titles = one_col(ES, "f_formula", "f（由 C_Σ、L 算出）", lambda v: f"{v:.5f} GHz", ".3f", "f（GHz）")
            out.append("<h3>ES：f（由 C_Σ、L 算出，GHz）</h3>" + grid_fig(cells, rows, 1, titles, 560))
    else:
        cells, rows, titles = one_col(ES, "C", "C", lambda v: f"{v:.4f} fF", ".2f", "C（fF，pad 對地）")
        out.append("<h3>ES：C（fF）</h3>" + grid_fig(cells, rows, 1, titles, 560))
        out.append("<p class='cap'>ES 的 f（由 C_Σ、L 算出）：等 mode SPR 資料。</p>")
    cells, rows, titles = one_col(EIG, "freq", "頻率", lambda v: f"{v:.5f} GHz", ".3f", "頻率（GHz）")
    out.append("<h3>Eigenmode：本徵頻率（GHz）</h3>" + grid_fig(cells, rows, 1, titles, 560))
    if SPR_OK:
        APPX["freq"] = "<h3 id='appx-freq'>C_Σ、L、頻率：ES 與 Eigenmode（同輪）</h3>" + freq_table()
    return ("<p class='cap'>ES 與 Eigenmode 的物理量各自獨立看收斂；每張圖上方按鈕切換 Route 與橫軸（DOFs／Passes）；"
            "藍＝ES Route B / A（run 04、05），橙＝ES band 網格倍數 1（run 06），青＝Eigenmode C-AMR，黃＝NC-AMR；虛線＝Route A；Δ% = |x(n) − x(n−1)| / |x(n)|，水平虛線＝1 %。</p>"
            + "".join(out))


TERM_CODE = {"0-0.5um": "b0", "0.5-1.0um": "b1", ">=1.0um": "b2"}
TERM_SYM = ["circle", "square", "diamond", "triangle-up", "cross", "x"]


def load_terminals():
    """{es_key: {terminal: {pass: {(iface, band): participation}}}}, terminals in CSV order; generic in N."""
    out = {}
    for n, key in (("04", "es04"), ("05", "es05"), ("06", "es06")):
        f = RESULTS / f"run{n}_per_pass.csv"
        if not f.exists():
            continue
        per = out.setdefault(key, {})
        for r in csv.DictReader(open(f)):
            band = TERM_CODE.get(r["band"])
            if band is None or r["interface"] not in IFACES:
                continue
            per.setdefault(r["terminal"], {}).setdefault(int(float(r["pass"])), {})[(r["interface"], band)] = fl(r["participation"])
    return out


def terminal_fig(iface, tdata, terms):
    bands = [("c", "band 1+2"), ("b1", "band 1"), ("b2", "band 2"), ("b0", "band 0")]

    def val(ek, t, n, band):
        v = tdata[ek][t].get(n, {})
        if band == "c":
            a, b = v.get((iface, "b1")), v.get((iface, "b2"))
            return None if a is None or b is None else a + b
        return v.get((iface, band))

    fig = make_subplots(rows=2, cols=1, subplot_titles=[f"{iface}：各 terminal 激發的 p", "相鄰變化 Δ%（對數軸）"], vertical_spacing=0.15,
                        shared_xaxes=True)
    fig.update_layout(meta="grid")
    tmeta, ys, hs = [], [], []   # ys/hs: per trace, one array per band
    for ek in ("es04", "es05", "es06"):
        if ek not in tdata:
            continue
        s = BY[ek]
        for ti, t in enumerate(terms):
            if t not in tdata[ek]:
                continue
            for panel in (1, 2):
                passes = [p["pass"] for p in s.pts if p["pass"] in tdata[ek][t]]
                if panel == 2:
                    passes = passes[1:]
                pt = {p["pass"]: p for p in s.pts}
                xe = [pt[n]["el"] / 1e6 for n in passes]
                per_band_y, per_band_h = [], []
                for bk, bl in bands:
                    yy, hh = [], []
                    for n in passes:
                        v = val(ek, t, n, bk)
                        if panel == 1:
                            yy.append(v)
                            hh.append(f"<b>{s.label}</b><br>terminal {esc(t)}（1 V，其餘接地）<br>第 {n} 輪<br>元素數 {fnum(pt[n]['el'])}"
                                      f"<br>{iface} {bl} p {v:.4e}" if v is not None else "")
                        else:
                            pv = val(ek, t, n - 1, bk)
                            d = None if v is None or pv is None or v == 0 else 100.0 * abs(v - pv) / abs(v)
                            yy.append(d)
                            hh.append(f"<b>{s.label}</b><br>terminal {esc(t)}<br>第 {n} 輪<br>{iface} {bl}<br>相鄰變化 Δ {d:.3g} %" if d is not None else "")
                    per_band_y.append(yy)
                    per_band_h.append(hh)
                fig.add_trace(go.Scatter(
                    x=xe, y=per_band_y[0], mode="lines+markers", name=f"{s.tag} · {t}", legendgroup=f"{ek}{t}",
                    showlegend=(panel == 1), line=dict(color=PCOL[s.color], width=2, dash="dash" if s.dash else "solid"),
                    marker=dict(symbol=TERM_SYM[ti % len(TERM_SYM)], size=7, color=PCOL[s.color]),
                    hovertext=per_band_h[0], hovertemplate="%{hovertext}<extra></extra>"), row=panel, col=1)
                tmeta.append(dict(route=s.route, x_el=xe, x_pass=passes))
                ys.append(per_band_y)
                hs.append(per_band_h)
    fig.update_yaxes(type="linear", tickformat=".2e", title_text="參與率 p", row=1, col=1)
    fig.update_yaxes(type="log", title_text="Δ%（對數軸）", row=2, col=1)
    fig.add_hline(y=1.0, line_dash="dash", line_color=GRAY, line_width=1.5, row=2, col=1,
                  annotation_text="1 %", annotation_position="top right", annotation_font_color=GRAY, annotation_font_size=14)
    xn = [fig.get_subplot(r, 1).xaxis.plotly_name for r in (1, 2)]
    for r in (1, 2):
        fig.update_xaxes(type="log", title_text=XT["el"] if r == 2 else None, row=r, col=1)
    band_btns = [dict(label=bl, method="restyle", args=[{"y": [y[k] for y in ys], "hovertext": [h[k] for h in hs]}])
                 for k, (bk, bl) in enumerate(bands)]
    style(fig, 720)
    add_menus(fig, tmeta, xn, 720, extra_menus=[dict(type="buttons", direction="right", active=0, buttons=band_btns)], tnames=[xn[1]])
    return fig_html(fig)


def sec_terminals():
    tdata = load_terminals()
    terms = []
    for ek in tdata:
        for t in tdata[ek]:
            if t not in terms:
                terms.append(t)
    if not terms:
        return "<p class='cap'>來源未提供：per-pass CSV 沒有 terminal 欄。</p>"
    cap = (f"每個 terminal 單獨激發（1 V，其餘接地）的收斂；一個 interface 一張圖，上方按鈕切換 band、Route 與橫軸；"
           f"標記形狀＝terminal（本次：{'、'.join(esc(t) for t in terms)}）；水平虛線＝1 %。")
    return f"<p class='cap'>{cap}</p>" + "".join(f"<h3>{i}</h3>" + terminal_fig(i, tdata, terms) for i in IFACES)


def sec_error():
    out = []
    for grp, series, nm in (("ES", ES, "ES"), ("EIG", EIG, "Eigenmode")):
        cells = {(1, 1): dict(series=series, metric="err", name="誤差指標", vf=lambda v: f"{v:.4f}", kind="val", ylog=True,
                              ytitle="誤差指標（對數軸）", ref=TOL, reflab="Tol 0.02", nodelta=True)}
        out.append(f"<h3>{nm}</h3>" + grid_fig(cells, 1, 1, ["每輪 Palace 誤差指標"], 380))
    return "<p class='cap'>每輪 Palace 誤差指標（對數軸），ES 與 Eigenmode 分開看；水平虛線＝Tol 0.02。</p>" + "".join(out)


BANDTXT = {
    "c": ("5.1 band 1 + band 2（≥ 0.5 µm 累計）", "<p class='cap'>上：參與率 p；下：相鄰變化 Δ%（對數軸），水平虛線＝1 %。</p>"),
    "b1": ("5.2 band 1（0.5–1 µm）", ""),
    "b2": ("5.3 band 2（≥ 1 µm）", ""),
    "b0": ("5.4 band 0（0–0.5 µm，只有 ES）", "<p class='cap'>上：參與率 p；下：band 0 ÷（band 0 + 1 + 2）。Eigenmode 沒有 band 0（" + NA + "）。</p>"),
}
BNAME = {"c": "band 1+2", "b1": "band 1", "b2": "band 2", "b0": "band 0"}


def band_fig(band):
    cells = {}
    for c, i in enumerate(IFACES, 1):
        m = f"{band}_{i}"
        cells[(1, c)] = dict(series=ALL, metric=m, name=f"{BNAME[band]} p", vf=lambda v: f"{v:.4e}", kind="val",
                             tickfmt=".2e", ytitle="參與率 p" if c == 1 else None)
        if band == "b0":
            cells[(2, c)] = dict(series=ALL, metric=f"s0_{i}", name="band 0 佔比", vf=lambda v: f"{v:.1f} %", kind="val",
                                 nodelta=True, tickfmt=".0f", ytitle="佔比 %" if c == 1 else None)
        else:
            cells[(2, c)] = dict(series=ALL, metric=m, name="p", vf=lambda v: f"{v:.4e}", kind="delta", ylog=True,
                                 ytitle="Δ%（對數軸）" if c == 1 else None, ref=1.0, reflab="1 %")
    row2 = "band 0 ÷（band 0 + 1 + 2）" if band == "b0" else "相鄰變化 Δ%（對數軸）"
    titles = [f"{i} 合計" for i in IFACES] + [f"{i}：{row2}" for i in IFACES]
    return grid_fig(cells, 2, 3, titles, 700)


def sec_bands():
    out = []
    for band in ("c", "b1", "b2", "b0"):
        title, text = BANDTXT[band]
        out.append(f"<h3 class='subh'>{title}</h3>{text}" + band_fig(band))
    return "".join(out)


COLORS = ["var(--c0)", "var(--c1)", "var(--c2)", "var(--c3)"]


def vd_cell(v, d, fmt, ok_if=lambda d: d is not None and d <= 1):
    """A cell with the absolute value on top and the change from the previous pass below; green when it passes."""
    cls = "ok" if ok_if(d) else ""
    dtxt = "Δ —" if d is None else f"Δ {pct(d)} %"
    return f"<td class='vd {cls}'><div class='v'>{fmt(v)}</div><div class='d'>{dtxt}</div></td>"


BAND_NAME = {"c": "band 1 + band 2", "b1": "band 1", "b2": "band 2"}


def one_band_table(a):
    bn = BAND_NAME[a]
    hdr = ("<tr><th class='l'>線</th><th>輪</th><th>元素數</th><th>誤差指標</th><th>C（fF）／頻率（GHz）</th>"
           + "".join(f"<th>{bn} · {i}</th>" for i in IFACES) + "</tr>")
    rows = []
    for s in ALL:
        ds = {i: delta(s, f"{a}_{i}") for i in IFACES}
        main = "C" if s.group == "ES" else "freq"
        dm = delta(s, main)
        n = len(s.pts)
        for k in (n - 2, n - 1):
            p = s.pts[k]
            cells = [f"<td class='l'><span class='sw' style='background:{COLORS[s.color]}'></span>{esc(s.label)}</td>",
                     f"<td>{p['pass']}</td>",
                     f"<td>{fnum(p['el']) if p['el'] is not None else na()}</td>",
                     f"<td class='vd {'ok' if p['err'] < TOL else ''}'><div class='v'>{p['err']:.4f}</div><div class='d'>Tol 0.02</div></td>"]
            cells.append(vd_cell(p["m"][main], dm[k], (lambda v: f"{v:.4f} fF") if s.group == "ES" else (lambda v: f"{v:.5f} GHz")))
            for i in IFACES:
                cells.append(vd_cell(p["m"][f"{a}_{i}"], ds[i][k], sci))
            cls = " class='refrow'" if (s.group == "EIG" and s.key.endswith("C") and k == n - 1) else ""
            rows.append(f"<tr{cls} data-keys='{s.key}'>" + "".join(cells) + "</tr>")
    return (f"<h3 class='subh'>{bn}</h3><div class='tw'><table class='final'><thead>{hdr}</thead><tbody>"
            + "".join(rows) + "</tbody></table></div>")


def final_tables_html():
    tbl = "".join(one_band_table(a) for a in ("c", "b1", "b2"))
    # reached-level table
    r_rows = []
    for s in ES:
        ref = EIG_FOR[s.key]
        for i in IFACES:
            r = REACH[s.key][i]
            def c(t):
                a, b, ok = t
                return f"<td class='{'ok' if ok else 'bad'}'>{a:.2f} {'≤' if ok else '>'} {b:.2f} {'達到' if ok else '略高'}</td>"
            r_rows.append(f"<tr data-keys='{s.key} {ref.key}'><td class='l'>{esc(s.label)}</td><td>{i}</td>{c(r['b2'])}{c(r['c'])}</tr>")
    t2 = ("<h3>ES 最後一輪對「參考最後一步」</h3><p class='cap'>ES 最後一輪的 Δ%（%）對 Eigenmode C-AMR 最後一輪的 Δ%；run 04、06 對 Route B 第 6 輪，run 05 對 Route A 第 7 輪。</p>"
          "<div class='tw'><table><thead><tr><th class='l'>ES</th><th>介面</th><th>band 2：ES 對參考</th><th>band 1+2：ES 對參考</th></tr></thead><tbody>"
          + "".join(r_rows) + "</tbody></table></div>")
    return ("<p class='cap'>每格：participation（上）、與前一輪的 Δ%（下）；綠＝Δ ≤ 1 %（誤差指標 &lt; 0.02）；C／頻率欄為 fF（ES）或 GHz（Eigenmode）；底色列＝Eigenmode C-AMR 最後一輪。</p>" + tbl + t2)



def sec_corrected():
    cells = {}
    for c, i in enumerate(IFACES, 1):
        cells[(1, c)] = dict(series=ES, metric=f"q_{i}", name=f"修正後 {i}", vf=lambda v: f"{v:.3e}", kind="val",
                             tickfmt=".2e", ytitle="修正後 p（w = g = 20 µm）" if c == 1 else None)
        cells[(2, c)] = dict(series=ES, metric=f"q_{i}", name="修正後", vf=lambda v: f"{v:.3e}", kind="delta", ylog=True,
                             ytitle="Δ%（對數軸）" if c == 1 else None, ref=1.0, reflab="1 %")
    titles = [f"{i} 修正後合計" for i in IFACES] + [f"{i}：相鄰變化 Δ%" for i in IFACES]
    cards = [grid_fig(cells, 2, 3, titles, 640)]
    hdr = ("<tr><th class='l'>ES</th><th>輪</th><th>MA</th><th>Δ%</th><th>MS</th><th>Δ%</th><th>SA</th><th>Δ%</th></tr>")
    rows = []
    for key in ("es04", "es05", "es06"):
        s = BY[key]
        n = len(s.pts)
        dl = {i: [None] + [100 * abs(CORR_W20[key][i][k] - CORR_W20[key][i][k - 1]) / abs(CORR_W20[key][i][k]) for k in range(1, n)] for i in IFACES}
        for k in range(n):
            cells = f"<td class='l'>{esc(s.label) if k == 0 else ''}</td><td>{k+1}</td>"
            for i in IFACES:
                v = dl[i][k]
                cells += f"<td>{sci(CORR_W20[key][i][k])}</td><td class='{'ok' if v is not None and v <= 1 else ''}'>{pct(v)}</td>"
            rows.append("<tr>" + cells + "</tr>")
        cells = f"<td class='l'></td><td>w10 第 {n} 輪</td>"
        for i in IFACES:
            cells += f"<td>{sci(CORR_W10_LAST[key][i])}</td><td></td>"
        rows.append("<tr class='tot'>" + cells + "</tr>")
    t = f"<div class='tw'><table><thead>{hdr}</thead><tbody>" + "".join(rows) + "</tbody></table></div>"
    cc = "".join(f"<li>{esc(BY[k].label)}：{v}</li>" for k, v in CONDUCTOR_CHECK.items())
    APPX["corr"] = ("<h3 id='appx-corr'>修正後（Q2D）：每輪</h3>" + t + f"<p class='foot'>conductor_check：" + "；".join(f"{esc(BY[k].label)} {v}" for k, v in CONDUCTOR_CHECK.items()) + "</p>")
    return ("<p class='cap'>修正後 = band 2 + F × band 1，w = g = 20 µm 紀錄；ES only。w = g = 10 µm 只有最後一輪，其餘各輪" + NA + f"。來源：<code>corrected_q2d_totals.json</code>。</p>"
            + "".join(cards))


SCRIPT_WALL_LABEL = "run script 牆鐘（launch.sh 啟動 run_palace.sh 到它結束；不含切網格與準備）"
PREPARE_WALL_LABEL = "準備牆鐘（grounded_square_pad_qubit_es.py 建元件、切網格、寫 config 與 handoff，在 run script 之前）"


def sec_cost():
    def one(metric, name, vf, ytitle):
        cells = {(1, 1): dict(series=ALL, metric=metric, name=name, vf=vf, kind="val", ylog=True, ytitle=ytitle, nodelta=True)}
        return grid_fig(cells, 1, 1, [name], 420)
    c1 = "<h3>累計時間</h3>" + one("t", "累計時間", fsec, "累計時間（秒，對數軸）")
    c3 = one("mem", "峰值記憶體", lambda v: f"{v:.1f} GiB", "峰值記憶體（GiB，對數軸）")
    labels = [("meshing", "切網格", 0), ("prep", "準備（我們的 setup）", 1), ("setup", "Palace setup", 2), ("solve", "線性求解", 3),
              ("est", "誤差估計", 4), ("post", "後處理", 5), ("adapt", "網格加密", 6)]
    QCOL = ["#2f84e6", "#ef6b2a", "#00b28f", "#e0a000", "#ee7fac", "#1a9a30", "#7a62e6"]
    bars = []
    for s in ES:
        f = s.extra["first_pass_split_s"]
        p1 = {"meshing": f["meshing"], "prep": f["setup_prepare"], "setup": f["setup_palace"], "solve": f["solve"],
              "est": f["estimator"], "post": f["post_processing"], "adapt": 0.0}
        ph = last(s)["phase"]
        pl = {"meshing": 0.0, "prep": 0.0, "setup": ph["setup_other"], "solve": ph["linear_solve"], "est": ph["error_estimator"],
              "post": ph["post_processing"], "adapt": ph["adaptation"]}
        bars.append((f"{s.tag} 第 1 輪", p1))
        bars.append((f"{s.tag} 第 {last(s)['pass']} 輪（最後）", pl))
    pf = go.Figure()
    names = [n for n, _ in bars]
    for k, nm, ci in labels:
        vals = [d[k] for _, d in bars]
        tots = [sum(d.values()) for _, d in bars]
        pf.add_trace(go.Bar(y=names, x=[100 * v / t for v, t in zip(vals, tots)], orientation="h", name=nm,
                            marker=dict(color=QCOL[ci], line=dict(color="rgba(0,0,0,0)", width=0)),
                            customdata=[[v, t] for v, t in zip(vals, tots)],
                            hovertemplate="%{y}<br>" + nm + " %{customdata[0]:.1f} s（%{x:.0f} %）<br>該輪合計 %{customdata[1]:.1f} s<extra></extra>"))
    for n, d in bars:
        pf.add_annotation(x=100, y=n, text=f"{sum(d.values()):.0f} s", showarrow=False, xanchor="left", xshift=6, font=dict(color=GRAY))
    pf.update_layout(barmode="stack", xaxis=dict(title="佔該輪總和的比例 %", range=[0, 100]), yaxis=dict(autorange="reversed"))
    style(pf, 380)
    pf.update_layout(margin=dict(l=150, r=60, t=20, b=40), legend=dict(orientation="h", y=-0.25))
    phase = ("<h3>ES 每輪的時間分配</h3><p class='cap'>佔該輪總和的比例，右側為該輪總秒數；第 1 輪含切網格與準備。Eigenmode 分階段時間：" + NA + "。</p>" + fig_html(pf))
    # milestone table
    def t_of(p):
        return None if p is None else p["t"]

    def cell(es_s, eg_s):
        if es_s is None:
            return "<td>未達</td><td></td><td></td>"
        if eg_s is None:
            return f"<td>{fsec(es_s)}</td><td>—</td><td>—</td>"
        return f"<td>{fsec(es_s)}</td><td>{fsec(eg_s)}</td><td class='ok'>{eg_s/es_s:.1f}×</td>"

    keys = ["es04", "es05", "es06"]
    ref_of = {"es04": "eigBC", "es05": "eigAC", "es06": "eigBC"}
    mrows = []
    def row(name, fn):
        cells = "".join(fn(k) for k in keys)
        mrows.append(f"<tr><td class='l'>{name}</td>{cells}</tr>")

    row("C ≤ 1 %（Eigenmode：頻率 ≤ 1 %）", lambda k: cell(t_of(MS[k]["q1"]), t_of(MS[ref_of[k]]["q1"])) )
    row("C ≤ 0.1 %（Eigenmode：頻率 ≤ 0.1 %）", lambda k: cell(t_of(MS[k]["q01"]), t_of(MS[ref_of[k]]["q01"])))
    row("band 1+2 的 MA、MS、SA 同一輪都 ≤ 1 %", lambda k: cell(t_of(MS[k]["band"]), t_of(MS[ref_of[k]]["band"])))

    def cred(k):
        fp = BY[k].extra["band_credibility"]["first_pass"]
        ref = BY[ref_of[k]]
        if fp is None:
            bad = reach_text(k)[1]
            return f"<td>未達（{'、'.join(bad)} 略高）</td><td></td><td></td>"
        return cell(fp["palace_cumulative_s"], last(ref)["t"])
    row("達到參考最後一步的 band 水準（Eigenmode：參考最後一輪時間）", cred)
    row("最後一輪（Palace 累計時間）", lambda k: cell(last(BY[k])["t"], last(BY[ref_of[k]])["t"]))
    row("最後一輪，對 NC-AMR（Palace 累計時間）", lambda k: cell(last(BY[k])["t"], last(EIG_NC_FOR[k])["t"]))

    def within(sec):
        def f(k):
            p = last_pass_within(BY[k], sec)
            if p is None:
                return "<td>無</td><td></td><td></td>"
            return f"<td colspan='3'>第 {p['pass']} 輪，{fsec(p['t'])}</td>"
        return f
    row("5 分鐘（300 s）內的最後一輪（Palace 時間）", within(300))
    row("10 分鐘（600 s）內的最後一輪（Palace 時間）", within(600))
    # script_wall_s spans launch.sh starting run_palace.sh to its exit; grounded_square_pad_qubit_es.py prepared
    # (meshed, wrote config and handoff) before that, and stage_wall_s records that time.
    row(SCRIPT_WALL_LABEL, lambda k: f"<td colspan='3'>{BY[k].extra['script_wall_s']:.0f} s；Eigenmode {NA}</td>")

    def prepare(k):
        stages = BY[k].extra["stage_wall_s"]
        total = sum(stages.values())
        return (f"<td colspan='3'>{total:.0f} s（切網格 {stages['mesh_s']:.0f} s，其餘 {total - stages['mesh_s']:.0f} s）；"
                f"Eigenmode {NA}</td>")
    row(PREPARE_WALL_LABEL, prepare)
    head = ("<tr><th class='l' rowspan='2'>里程碑</th>" + "".join(f"<th colspan='3'>{esc(BY[k].label)}</th>" for k in keys) + "</tr><tr>"
            + "".join("<th>ES</th><th>Eigenmode C-AMR</th><th>快多少</th>" for _ in keys) + "</tr>")
    mt_ = f"<div class='tw'><table class='ms'><thead>{head}</thead><tbody>{''.join(mrows)}</tbody></table></div>"
    note = ("<p class='foot'>C ≤ 1 % / 0.1 %：ES 用 C，Eigenmode 用頻率的相鄰變化；快多少 = Eigenmode C-AMR 時間 ÷ ES 時間（run 06 對 Route B）。"
            "Eigenmode NC-AMR 時間由小時數 × 3600，約略（±0.4 s）。</p>")
    APPX["cost"] = phase.replace("<h3>", "<h3 id='appx-cost'>", 1) + "<h3>里程碑</h3>" + mt_ + note
    return ("<p class='cap'>累計時間：Palace 啟動到該輪結果寫出，不含切網格；對數軸。</p>"
            + c1 + "<h3>峰值記憶體</h3>" + c3)


def sec_sources():
    items = [
        "ES：<code>data/run04/05/06_per_pass.csv</code>、<code>run04/05/06 *_simplepad_summary.json</code>（含里程碑）；設定見 <code>scripts/grounded_square_pad_qubit_es.py</code>。",
        "Eigenmode C-AMR：<code>data/simplepad_eigenmode_reference_per_pass.csv</code>；NC-AMR：<code>data/eigenmode_nc_amr_per_pass.csv</code>（抄自「SimplePad 表面帶區收斂」的 <code>simplepad_band_convergence_amr.csv</code>）。",
        "修正後與 conductor_check：<code>corrected_q2d_totals.json</code>（OrcaPen F 紀錄經 <code>corrected_reanalysis.py</code>、<code>mode_spr_corrected.py</code> 讀取時修正的結果）。",
        "mode SPR：<code>data/run04/05/06_mode_spr.csv</code>（ES → 電路 → mode）。",
    ]
    return "<ul class='src'>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>"


CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#191919;--mut:#666;--panel:#f6f6f4;--line:#dcdcd8;--grid:#e6e6e2;--ok:#0b7a1c;--bad:#b3261e;--ref:#8a8a85;
--c0:#257de0;--c1:#f47230;--c2:#00b894;--c3:#f2a600;
--q0:#257de0;--q1:#f47230;--q2:#00b894;--q3:#f2a600;--q4:#ee7fac;--q5:#008a17;--q6:#6a4ce2}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--fg:#efefef;--mut:#9c9c9c;--panel:#222;--line:#3a3a38;--grid:#2e2e2c;--ok:#3ccf55;--bad:#ff8a80;--ref:#8a8a85;
--c0:#338ced;--c1:#e76624;--c2:#00a888;--c3:#d28e05;
--q0:#338ced;--q1:#e76624;--q2:#00a888;--q3:#d28e05;--q4:#e24d8b;--q5:#0aac23;--q6:#9887ef}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.65 -apple-system,"PingFang TC","Noto Sans TC",sans-serif}
main{max-width:1180px;margin:0 auto;padding:28px 20px 90px}h1{font-size:25px;margin:0 0 6px;line-height:1.35}h2{font-size:19px;margin:42px 0 10px}
h3.subh{font-size:16px;margin:28px 0 6px}h3{font-size:14px;margin:16px 0 6px;font-weight:600}.muted{color:var(--mut);max-width:66rem}.sub2{color:var(--mut);font-size:12.5px;margin:6px 0 0}
.lede{font-size:17px;max-width:66rem}.pts{padding-left:1.2rem;display:grid;gap:9px;max-width:66rem}
.intro{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 16px;max-width:66rem;margin:10px 0 18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 14px;min-width:0}.card h3{margin-top:2px}
.grid1,.grid2,.grid3{display:grid;gap:14px;margin:10px 0}.grid1{grid-template-columns:minmax(0,760px)}.grid2{grid-template-columns:repeat(auto-fit,minmax(420px,1fr))}
.grid3{grid-template-columns:repeat(auto-fit,minmax(350px,1fr))}.card.wide{max-width:760px}
.chart{position:relative;min-height:60px}.chart svg{display:block;overflow:visible;max-width:none;touch-action:pan-y}
svg text{fill:var(--fg);font-size:10.5px;font-variant-numeric:tabular-nums}svg .tk{fill:var(--mut)}svg .sub{fill:var(--mut)}svg .lab{font-size:10.5px;font-weight:600}svg .tk2{font-size:11px}
svg .grid{stroke:var(--grid)}svg .axis{stroke:var(--mut)}svg .refl{stroke:var(--ref);stroke-dasharray:4 3}svg .pt{stroke:var(--panel);stroke-width:1.2}
svg .xh{stroke:var(--mut);stroke-dasharray:2 3;pointer-events:none}svg .ring{fill:none;stroke:var(--fg);stroke-width:1.8;pointer-events:none}
svg .s,svg .el{transition:opacity .12s}
.tip{position:absolute;pointer-events:none;z-index:4;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:6px 9px;font-size:12px;line-height:1.5;
box-shadow:0 2px 10px rgba(0,0,0,.18);white-space:nowrap;font-variant-numeric:tabular-nums}.tip b{font-weight:600}.tip .k{color:var(--mut)}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;color:var(--mut);font-size:12.5px;margin:8px 0}.legend i,.sw{display:inline-block;width:11px;height:11px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.ctl{position:sticky;top:0;z-index:6;background:var(--bg);border-bottom:1px solid var(--line);padding:8px 0 6px;margin:0 0 6px}
@media (max-width:1000px),(max-height:700px){.ctl{position:static}}
.ctl .bar{margin:2px 0 4px}.ctl .hint{color:var(--mut);font-size:12px;margin:0}
.lgrp{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;margin:4px 0}
.lgrp .gname{font-size:12px;font-weight:600;color:var(--fg);background:none;border:0;padding:2px 6px 2px 0;cursor:pointer}
button.lg{display:inline-flex;align-items:center;gap:6px;font:inherit;font-size:12.5px;color:var(--fg);background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:2px 8px;cursor:pointer}
button.lg svg{width:30px;height:12px;overflow:visible}button.lg.off{opacity:.38;text-decoration:line-through}button.lg:hover{border-color:var(--mut)}
.bar{display:flex;gap:22px;flex-wrap:wrap;margin:14px 0 4px}.bar label{color:var(--mut)}select{font:inherit;background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:3px 8px}
.tw{overflow-x:auto;margin:8px 0}table{border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums;min-width:100%}
th,td{padding:5px 10px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}th{color:var(--mut);font-weight:600}.l{text-align:left}
table.setup td{white-space:normal;vertical-align:top;min-width:200px}table.setup td.k{white-space:nowrap;font-weight:600;min-width:90px}
table.glance{width:100%;table-layout:fixed}table.glance td,table.glance th{white-space:normal;text-align:left;font-size:13px;max-width:none;vertical-align:top}table.glance td:first-child,table.glance th:first-child{width:24%;position:static}span.mut{color:var(--mut);font-size:11.5px;margin-left:6px}table.s21 td.l{max-width:none;min-width:0;font-size:12.5px}table.s21 td,table.s21 th{font-size:12.5px}tr.grp td{background:rgba(128,128,128,.14);font-weight:600}h4{margin:14px 0 4px;font-size:15px}table.spr td,table.spr th{font-size:12px;padding:5px 5px}td.diff{background:rgba(47,132,230,.16)}td.ok{color:var(--ok);font-weight:600}td.bad{color:var(--bad);font-weight:600}tr.tot td{border-top:2px solid var(--line)}tr.dim td{color:var(--mut);font-size:11.5px}
tr.refrow td{background:color-mix(in srgb,var(--c2) 12%,transparent)}tr[data-keys]:hover td{background:color-mix(in srgb,var(--c0) 14%,transparent)}
.final td.vd{line-height:1.25}table.final td.l{white-space:normal;min-width:150px;max-width:230px}table.final th,table.final td{padding:5px 7px}table.final th{white-space:normal;vertical-align:bottom;max-width:120px}.final .v{font-size:12.5px}.final .d{font-size:11px;opacity:.85}
table.final td:first-child,table.final th:first-child{position:sticky;left:0;background:var(--panel);z-index:2;box-shadow:1px 0 0 var(--line)}
tr.qrow td{background:color-mix(in srgb,var(--c2) 14%,transparent)}.okm{color:var(--ok);font-weight:700}.badm{color:var(--bad)}
table.final tr.qrow td:first-child{background:color-mix(in srgb,var(--c2) 14%,var(--panel))}tr.info td{color:var(--fg)}
details.qd summary{cursor:pointer;color:var(--mut);margin:8px 0}
table.final tr.refrow td:first-child{background:color-mix(in srgb,var(--c2) 12%,var(--panel))}
.cap{color:var(--mut);font-size:12.5px;margin:2px 0 8px;max-width:72rem}.foot{color:var(--mut);font-size:12px;margin:6px 0 0;max-width:72rem}ul.src{font-size:13px;color:var(--mut);padding-left:1.2rem}
.na{color:var(--mut);font-size:11.5px}dl.def{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px 24px;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 16px}
dl.def dt{color:var(--mut);font-size:12.5px}dl.def dd{margin:0}code{font-size:12.5px}
"""

# ---------------------------------------------------------------- story: same credibility, same Route, comparable mesh
def qualify(s, k):
    """Rule: Palace error indicator < Tol AND adjacent change of band1+band2 and of band 2 <= 1 % for MA, MS and SA."""
    p = s.pts[k]
    err_ok = p["err"] < TOL
    if s.group == "ES" and SPR_OK:
        def chg(a, i):
            cur = es_band(s.key, p["pass"], a, i)
            prv = es_band(s.key, s.pts[k - 1]["pass"], a, i) if k else None
            return None if cur is None or prv is None else 100.0 * abs(cur - prv) / abs(cur)
        dc = [chg("c", i) for i in IFACES]
        d2 = [chg("b2", i) for i in IFACES]
        if k == 0 or None in dc or None in d2:
            return dict(err_ok=err_ok, c_ok=False, b2_ok=False, cmax=None, b2max=None, ok=False)
    else:
        dc = [delta(s, f"c_{i}")[k] for i in IFACES]
        d2 = [delta(s, f"b2_{i}")[k] for i in IFACES]
    if k == 0:
        return dict(err_ok=err_ok, c_ok=False, b2_ok=False, cmax=None, b2max=None, ok=False)
    c_ok, b2_ok = max(dc) <= 1.0, max(d2) <= 1.0
    return dict(err_ok=err_ok, c_ok=c_ok, b2_ok=b2_ok, cmax=max(dc), b2max=max(d2), ok=err_ok and c_ok and b2_ok)


QUAL = {s.key: [qualify(s, k) for k in range(len(s.pts))] for s in ALL}
QUALIFYING = [(s.key, s.pts[k]["pass"]) for s in ALL for k in range(len(s.pts)) if QUAL[s.key][k]["ok"]]
# (label, ES key, Eigenmode key, pass of each)
STORY_PAIRS = [("A", "es04", "eigBC", 6, 6), ("B", "es06", "eigBC", 6, 6), ("C", "es05", "eigAC", 7, 7)]


def pt_of(key, n):
    return next(p for p in BY[key].pts if p["pass"] == n)


def story_diffs():
    out = {}
    for lab, ek, gk, ne, ng in STORY_PAIRS:
        e, g = pt_of(ek, ne), pt_of(gk, ng)
        out[lab] = {(a, i): 100.0 * (es_band(ek, ne, a, i) - g["m"][f"{a}_{i}"]) / g["m"][f"{a}_{i}"]
                    for a in ("c", "b1", "b2") for i in IFACES}
    return out


def mark(ok):
    return f"<span class='{'okm' if ok else 'badm'}'>{'✓' if ok else '✗'}</span>"


def qual_table():
    hdr = ("<tr><th class='l'>線</th><th>輪</th><th>元素數</th><th>誤差指標 &lt; 0.02</th>"
           "<th>band 1+2 的 Δ 全部 ≤ 1 %（最大 Δ）</th><th>band 2 的 Δ 全部 ≤ 1 %（最大 Δ）</th><th>三項都過</th></tr>")
    rows = []
    for s in ALL:
        for k, p in enumerate(s.pts):
            q = QUAL[s.key][k]
            cm = "—（第 1 輪沒有 Δ）" if q["cmax"] is None else f"{q['cmax']:.2f} %"
            bm = "—" if q["b2max"] is None else f"{q['b2max']:.2f} %"
            cls = " class='qrow'" if q["ok"] else ""
            rows.append(
                f"<tr{cls}><td class='l'><span class='sw' style='background:{COLORS[s.color]}'></span>{esc(s.label)}</td><td>{p['pass']}</td>"
                f"<td>{fnum(p['el']) if p['el'] is not None else na()}</td>"
                f"<td>{mark(q['err_ok'])} {p['err']:.4f}</td><td>{mark(q['c_ok'])} {cm}</td><td>{mark(q['b2_ok'])} {bm}</td>"
                f"<td><b>{mark(q['ok'])}</b></td></tr>")
    return ("<details open class='qd'><summary>每一輪的資格表（共 %d 輪；綠底＝三項都過）</summary><div class='tw'><table class='final'><thead>%s</thead><tbody>%s</tbody></table></div></details>"
            % (len(rows), hdr, "".join(rows)))


def e_key(pt):
    return next(k for k in ("es04", "es05", "es06") if any(q is pt for q in BY[k].pts))


ES_RECIPE = {"es04": "SCGSim 預設 FeatureRecipe", "es05": "band_mesh_size_multiple 8、max_size_divisor 10",
             "es06": "SCGSim 預設 + band_mesh_size_multiple 1"}
EIG_RECIPE = {"B": "預設 Feature 網格", "A": "較粗的 Feature 網格"}
ES_SAME_MESH = {"A": "≈", "B": "≠", "C": "≠"}   # A: same default recipe, 213,634 vs 213,917 start tets


def es_name(ek):
    return f"Route {BY[ek].route}，C-AMR" + ("（band 網格倍數 1）" if ek == "es06" else "")


def pair_data(lab, ek, gk, ne, ng):
    e, g = pt_of(ek, ne), pt_of(gk, ng)
    d = story_diffs()[lab]
    sd = SPRD[ek][ne]
    gq = QUAL[gk][BY[gk].pts.index(g)]
    mx = {}
    for a_ in ("c", "b1", "b2"):
        i = max(IFACES, key=lambda i: abs(d[(a_, i)]))
        mx[a_] = (d[(a_, i)], i)
    return dict(lab=lab, ek=ek, gk=gk, ne=ne, ng=ng, e=e, g=g, d=d, sd=sd, mx=mx, route=BY[ek].route,
                es_ok=QUAL[ek][BY[ek].pts.index(e)]["ok"], eig_ok=gq["ok"], eig_err=g["err"])


def pair_glance():
    P = [pair_data(*x) for x in STORY_PAIRS]
    rows = []

    def row(name, cells):
        # a cell is highlighted when its text is unique among A, B and C
        cls = ["diff" if cells.count(c) == 1 else "" for c in cells]
        rows.append(f"<tr><td class='l'>{name}</td>" + "".join(f"<td class='{k}'>{c}</td>" for c, k in zip(cells, cls)) + "</tr>")

    def grp(name):
        rows.append(f"<tr class='grp'><td colspan='4' class='l'>{name}</td></tr>")

    grp("配對")
    row("ES run", [f"{es_name(q['ek'])}，第 {q['ne']} 輪 <span class='mut'>run {q['ek'][-2:]}</span>" for q in P])
    row("Eigenmode run", [f"Route {q['route']}，C-AMR，第 {q['ng']} 輪" for q in P])
    row("ES 網格", [f"起始 {fnum(BY[q['ek']].pts[0]['el'])} tets；{ES_RECIPE[q['ek']]}" for q in P])
    row("Eigenmode 網格", [f"起始 {fnum(BY[q['gk']].pts[0]['el'])} tets；{EIG_RECIPE[q['route']]}" for q in P])
    row("兩邊都合格？", [(mark(q["es_ok"]) + " ES　" + mark(q["eig_ok"]) + " Eig" + ("" if q["eig_ok"] else f"（誤差 {q['eig_err']:.4f} ≥ 0.02）")) for q in P])
    grp("網格與成本")
    row("ES 元素數（tets）", [fnum(q["e"]["el"]) for q in P])
    row("Eigenmode 元素數（tets）", [f"{fnum(q['g']['el'])}（ES / Eig = {q['e']['el']/q['g']['el']:.2f}）" for q in P])
    row("ES 累計 Palace 時間", [fsec(q["e"]["t"]) for q in P])
    row("Eigenmode 累計 Palace 時間", [f"{fsec(q['g']['t'])}（ES 快 {q['g']['t']/q['e']['t']:.1f}×）" for q in P])
    row("ES 峰值記憶體", [f"{q['e']['mem']:.1f} GiB" for q in P])
    row("Eigenmode 峰值記憶體", [f"{q['g']['mem']:.1f} GiB（ES 少 {q['g']['mem']/q['e']['mem']:.1f}×）" for q in P])
    grp("電路與頻率")
    row("C_Σ（ES）", [f"{q['sd']['C']:.4f} fF" for q in P])
    if LM_OK:
        row("Δf = f（Electrostatic @ L_matched）− f（Eigenmode）（MHz）", [f"{q['sd']['df_mhz']:+.2f}" for q in P])
    grp("mode SPR（單一接地 terminal：SPR = Cp／C，與 L、f 無關）")
    for a_, an in (("c", "band 1+2"), ("b1", "band 1"), ("b2", "band 2")):
        row(f"最大 |(ES − Eig) / Eig|：{an}", [f"{q['mx'][a_][0]:+.2f} %（{q['mx'][a_][1]}）" for q in P])
    return ("<div class='tw'><table class='final glance'><thead><tr><th class='l'></th>"
            + "".join(f"<th>{q['lab']}</th>" for q in P) + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
            "<p class='foot'>底色＝該格與其他組合不同。差 = (ES mode SPR − Eigenmode) / Eigenmode，取 MA、MS、SA 中絕對值最大者；快／少 = Eigenmode ÷ ES。</p>")


def pair_title(q):
    return (f"{q['lab']}：ES {es_name(q['ek'])}，第 {q['ne']} 輪 <span class='mut'>run {q['ek'][-2:]}</span> 對 "
            f"Eigenmode Route {q['route']}，C-AMR，第 {q['ng']} 輪" + ("" if q["eig_ok"] else "（Eigenmode 未達規則）"))


def settings_rows(q):
    ek, gk, ne, ng, lab = q["ek"], q["gk"], q["ne"], q["ng"], q["lab"]
    es, eg, sd = BY[ek], BY[gk], q["sd"]
    maxits = 10 if q["route"] == "B" else 20
    L_es = (f"L_matched {sd['L_match']:.5f} nH；設計 {sd['L']:.0f} nH" if sd.get("L_match") is not None else f"{sd['L']:.0f} nH")
    return [("幾何", "OrcaPen Grounded Square Pad Qubit；pad 200 µm、間隙 20 µm", "同左", "="),
            ("求解器", "Palace Electrostatic，pad 1 V、其餘接地", "Palace 本徵模，qubit mode", "≠"),
            ("有限元階數", "order 2（H1 純量）", "p = 2（ND 向量）", "="),
            ("AMR 類型", "協調（C）", "協調（C）", "="),
            ("θ（UpdateFraction）／Tol", "0.35／0.02", "0.35／0.02", "="),
            ("AMR 最多輪數", str(maxits), str(maxits), "="),
            ("起始網格", f"{fnum(es.pts[0]['el'])} tets；{ES_RECIPE[ek]}", f"{fnum(eg.pts[0]['el'])} tets；{EIG_RECIPE[q['route']]}", ES_SAME_MESH[lab]),
            ("MPI × OpenMP／綁核", "32 × 1；每個 rank 綁一個實體 core", "30 × 2", "≠"),
            ("Palace 版本", "Palace #1123 build", "Palace 0.18.1", "≠"),
            ("電路 L", L_es, "10 nH 接面電感", "≠"),
            ("場檔輸出", "不輸出", NA, "?"),
            ("比較的那一輪", f"第 {ne} 輪", f"第 {ng} 輪", "=" if ne == ng else "≠")]


def sec_21(P):
    badge = {"=": "", "≈": " <span class='mut'>≈</span>", "≠": " <span class='badm'>≠</span>", "?": ""}
    head1 = "<th class='l' rowspan='2'></th>" + "".join(f"<th colspan='2'>{pair_title(q)}</th>" for q in P)
    head2 = "<th>Electrostatic</th><th>Eigenmode</th>" * len(P)
    rows = []

    def grp(name):
        rows.append(f"<tr class='grp'><td colspan='{1 + 2 * len(P)}' class='l'>{name}</td></tr>")

    def two(name, cells):   # cells: one (es, eig) per pair
        rows.append(f"<tr><td class='l'>{name}</td>" + "".join(f"<td>{a_}</td><td>{b_}</td>" for a_, b_ in cells) + "</tr>")

    def span(name, cells):
        rows.append(f"<tr><td class='l'>{name}</td>" + "".join(f"<td colspan='2'>{c}</td>" for c in cells) + "</tr>")

    grp("設定")
    srows = [settings_rows(q) for q in P]
    for k in range(len(srows[0])):
        rows.append(f"<tr><td class='l'>{srows[0][k][0]}</td>" + "".join(
            f"<td class='l'>{r[k][1]}</td><td class='l'>{r[k][2]}{badge[r[k][3]]}</td>" for r in srows) + "</tr>")
    grp("網格與成本")
    two("元素數（tets）", [(fnum(q["e"]["el"]), fnum(q["g"]["el"])) for q in P])
    span("元素數比 Electrostatic / Eigenmode", [f"{q['e']['el']/q['g']['el']:.2f}" for q in P])
    two("未知數", [(fnum(q["e"]["unk"]) + "（H1）", fnum(q["g"]["unk"]) + "（ND）") for q in P])
    two("Palace 誤差指標（Tol 0.02）", [(f"{q['e']['err']:.4f}", f"{q['g']['err']:.4f}") for q in P])
    two("累計 Palace 時間", [(fsec(q["e"]["t"]), fsec(q["g"]["t"])) for q in P])
    span("時間：Electrostatic 快", [f"<b>{q['g']['t']/q['e']['t']:.1f}×</b>" for q in P])
    two("峰值記憶體", [(f"{q['e']['mem']:.1f} GiB", f"{q['g']['mem']:.1f} GiB") for q in P])
    span("記憶體：Electrostatic 少", [f"<b>{q['g']['mem']/q['e']['mem']:.1f}×</b>" for q in P])
    return ("<h3>2.1　配對設定、網格與成本</h3><div class='tw'><table class='final s21'><thead><tr>" + head1 + "</tr><tr>" + head2
            + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
            "<p class='foot'>≠＝同一配對內兩邊不同；≈＝幾乎相同。</p>")


def sec_22(P):
    hdr = "<th class='l'></th>" + "".join(f"<th>{q['lab']}</th>" for q in P)
    circ = [f"<tr><td class='l'>C_Σ（Electrostatic）</td>" + "".join(f"<td>{q['sd']['C']:.4f} fF</td>" for q in P) + "</tr>"]
    if LM_OK:
        circ.append("<tr><td class='l'>L_matched</td>" + "".join(f"<td>{q['sd']['L_match']:.5f} nH</td>" for q in P) + "</tr>")
        circ.append("<tr><td class='l'>f @ L_matched（Electrostatic）</td>" + "".join(f"<td>{q['sd']['f_lm']:.5f} GHz</td>" for q in P) + "</tr>")
    circ.append("<tr><td class='l'>f（Eigenmode）</td>" + "".join(f"<td>{q['g']['m']['freq']:.5f} GHz</td>" for q in P) + "</tr>")
    if LM_OK:
        circ.append("<tr><td class='l'>Δf（MHz）</td>" + "".join(f"<td><b>{q['sd']['df_mhz']:+.2f}</b></td>" for q in P) + "</tr>")
    circ.append("<tr class='dim'><td class='l'>參考：f @ 設計 L 10 nH（Electrostatic）</td>" + "".join(
        f"<td>{q['sd']['f_sc']:.5f} GHz（{100 * (q['sd']['f_sc'] - q['g']['m']['freq']) / q['g']['m']['freq']:+.3f} %）</td>" for q in P) + "</tr>")
    t_circ = f"<h4>電路與頻率</h4><div class='tw'><table class='final'><thead><tr>{hdr}</tr></thead><tbody>{''.join(circ)}</tbody></table></div>"

    h1 = "<th class='l' rowspan='2'></th>" + "".join(f"<th colspan='3'>{q['lab']}</th>" for q in P)
    h2 = "<th>Electrostatic</th><th>Eigenmode</th><th>差</th>" * len(P)
    rows = []
    for a_, an in (("c", "band 1+2"), ("b1", "band 1"), ("b2", "band 2")):
        for i in IFACES:
            cells = ""
            for q in P:
                v = q["d"][(a_, i)]
                cells += (f"<td>{es_band(q['ek'], q['ne'], a_, i):.3e}</td><td>{q['g']['m'][f'{a_}_{i}']:.3e}</td>"
                          f"<td class='{'ok' if abs(v) <= 1 else ''}'>{v:+.2f} %</td>")
            rows.append(f"<tr><td class='l'>{an} · {i}</td>{cells}</tr>")
    t_spr = (f"<h4>mode SPR</h4><p class='foot'>單一接地 terminal：SPR = Cp／C，與 L、f 無關。差 = (Electrostatic − Eigenmode) / Eigenmode，綠＝|差| ≤ 1 %。</p>"
             f"<div class='tw'><table class='final spr'><thead><tr>{h1}</tr><tr>{h2}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>")
    names = [f"{an} · {i}" for an in ("band 1+2", "band 1", "band 2") for i in IFACES]
    cols = {"A": "#2f84e6", "B": "#ef6b2a", "C": "#00b28f"}
    f = go.Figure()
    for q in P:
        f.add_trace(go.Bar(x=names, y=[q["d"][(a_, i)] for a_ in ("c", "b1", "b2") for i in IFACES], name=f"組合 {q['lab']}",
                           marker_color=cols[q["lab"]], hovertemplate=f"<b>組合 {q['lab']}</b><br>%{{x}}<br>(Electrostatic − Eigenmode) / Eigenmode = %{{y:+.2f}} %<extra></extra>"))
    f.add_hline(y=1, line_dash="dash", line_color=GRAY, annotation_text="+1 %", annotation_position="top right", annotation_font_color=GRAY)
    f.add_hline(y=-1, line_dash="dash", line_color=GRAY, annotation_text="−1 %", annotation_position="bottom right", annotation_font_color=GRAY)
    f.update_layout(barmode="group", yaxis=dict(title="(Electrostatic − Eigenmode) / Eigenmode（%）", ticksuffix=" %"))
    style(f, 460)
    f.update_layout(margin=dict(l=90, r=40, t=30, b=130), legend=dict(orientation="h", y=-0.38, x=0))
    return "<h3>2.2　電路與頻率、mode SPR</h3>" + t_circ + t_spr + "<h4>各 band、interface 的差（%）</h4>" + fig_html(f)


def sec_story():
    rule = ("<p class='cap'>合格 = Palace 誤差指標 &lt; 0.02，且 band 1+2 與 band 2 的相鄰變化在 MA、MS、SA 都 ≤ 1 %；第 1 輪沒有 Δ，不合格。"
            "只配對同一條 Route，網格大小用元素數比（ES 未知數為 H1 純量，Eigenmode 為 ND 向量）。</p>")
    APPX["qual"] = "<h3 id='appx-qual'>資格表（每一輪）</h3>" + qual_table()
    names = "、".join(f"{esc(BY[k].label)} 第 {n} 輪" for k, n in QUALIFYING)
    t1 = f"<p class='cap'>合格的輪：{names}。每一輪的資格見<a href='#appx-qual'>附錄</a>。</p>"
    if not SPR_OK:
        why = "" if SPR_STATUS == "waiting" else f"（讀取錯誤：{esc(SPR_STATUS[6:])}）"
        return rule + t1 + f"<p class='cap'><b>等 mode SPR 資料</b>（<code>data/run0{{4,5,6}}_mode_spr.csv</code>）：配對表與圖到齊後填入。{why}</p>"
    P = [pair_data(*x) for x in STORY_PAIRS]
    return rule + t1 + "<h3>2.0　A／B／C 一覽</h3>" + pair_glance() + sec_21(P) + sec_22(P)


def build():
    e = {}
    sections = [
        ("設定", sec_setup()),
        ("配對比較", sec_story()),
        ("C_Σ（ES）與頻率", sec_controls() + sec_c_freq()),
        ("ES：各 terminal 激發的收斂", sec_terminals()),
        ("Palace 誤差指標", sec_error()),
        ("band 的收斂", sec_bands()),
        ("修正後（Q2D）", sec_corrected()),
        ("成本：累計耗時與峰值記憶體", sec_cost()),
    ]
    APPX["final"] = "<h3 id='appx-final'>最後兩輪的每輪相對變化</h3>" + final_tables_html()
    appendix = "".join(APPX[k] for k in ("qual", "freq", "final", "corr", "cost") if k in APPX)
    sections += [("附錄：每輪資料", appendix), ("資料來源", sec_sources())]
    body = []
    n = 0
    for title, content in sections:
        # the band section carries its own h2s
        if True:
            n += 1
            body.append(f'<section id="s{n}"><h2>{n}. {esc(title)}</h2>{content}</section>')
    html_ = (f'<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
             f"<title>以 Grounded Square Pad Qubit 為 Geometry 的 Benchmark 測試：Palace ES 對 Eigenmode</title><style>{CSS}</style><script>{get_plotlyjs()}</script></head>"
             f'<body><main><h1>以 Grounded Square Pad Qubit 為 Geometry 的 Benchmark 測試：Palace Electrostatic（ES）對 Eigenmode</h1>'
             f'<p class="cap">延續「SimplePad 表面帶區收斂」：Eigenmode 結果為基準，新增 ES run 04、05、06。</p>'
             f"{''.join(body)}</main></body></html>")
    # visible text spells out Electrostatic; "ES" stays in identifiers only
    html_ = html_.replace("Palace ES 對 Eigenmode</title>", "Palace Electrostatic 對 Eigenmode</title>")
    head, sep, tail = html_.partition("<body>")
    tail = re.sub(r"(?<![A-Za-z0-9_])ES(?![A-Za-z0-9_])", "Electrostatic", tail)
    html_ = head + sep + tail
    OUT.write_text(html_, encoding="utf-8")
    print(f"wrote {OUT} ({len(html_)/1024:.0f} KiB); max |Δ% - json| = {JSON_DEV:.2e}")


if __name__ == "__main__":
    build()
