"""Write a Plotly figure as a chart page that follows the docs site's light or dark theme.

The docs page embeds each chart in a same-site frame (Askr's ``askr-chart-view``), so the chart
document draws its own colours. Every figure is built twice, once with each palette below; the
light build is the figure the page carries, and the colours that differ between the two builds
are the theme patch the page applies. Inside the docs site the chart follows the site's theme
switch; opened on its own it follows the system setting. The page loads one shared local
``plotly.min.js``, never a CDN.

The colours are the dataviz reference palette, validated on Askr's surfaces (#faf8f8 light,
#161618 dark): Electrostatic and Eigenmode keep categorical slots 1 and 2 in every chart, and the
band map's metal and SA bands are one-hue ordinal ramps (teal and violet), light step farthest
from the edge.
"""

from __future__ import annotations

import html
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import plotly.graph_objects as go


@dataclass(frozen=True)
class Ink:
    """The colours of one theme, by the role they play in the charts."""

    surface: str
    text: str  # values, titles and the difference marks
    muted: str  # ticks, axis titles, the 0 % line and the band 2 difference bars
    grid: str
    axis: str
    electrostatic: str
    eigenmode: str
    sheet: str
    metal_bands: tuple[str, str, str]  # band 0, band 1, band 2
    sa_bands: tuple[str, str, str]


LIGHT = Ink(
    surface="#faf8f8",
    text="#2b2b2b",
    muted="#666666",
    grid="#e7e7e7",
    axis="#c2c2c2",
    electrostatic="#257de0",
    eigenmode="#f47230",
    sheet="#ec4647",
    metal_bands=("#005c53", "#298b81", "#61bdb2"),
    sa_bands=("#534294", "#8071c8", "#b0a2fe"),
)
DARK = Ink(
    surface="#161618",
    text="#ebebec",
    muted="#9c9c9c",
    grid="#303030",
    axis="#474747",
    electrostatic="#338ced",
    eigenmode="#e76624",
    sheet="#eb6263",
    metal_bands=("#61bdb2", "#298b81", "#005c53"),
    sa_bands=("#aa9cf7", "#7a6bc1", "#4e3c8e"),
)
FONT = "system-ui, -apple-system, 'Segoe UI', 'PingFang TC', 'Noto Sans TC', sans-serif"
CONFIG = {
    "responsive": True,
    "displaylogo": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"],
    "toImageButtonOptions": {"format": "png", "scale": 2},
}


def write_chart(
    path: Path, build: Callable[[Ink], go.Figure], *, lang: str, title: str, plotly_src: str
) -> None:
    """The figure ``build`` draws, as a chart page at ``path`` that switches with the site theme."""
    light = json.loads(build(LIGHT).to_json())
    dark = json.loads(build(DARK).to_json())
    themes = {
        "light": theme_patch(light, dark, side=0) | {"surface": LIGHT.surface},
        "dark": theme_patch(light, dark, side=1) | {"surface": DARK.surface},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        PAGE.format(
            lang=lang,
            title=html.escape(title),
            plotly_src=html.escape(plotly_src),
            figure=script_json({"data": light["data"], "layout": light["layout"]}),
            themes=script_json(themes),
            config=script_json(CONFIG),
        )
    )


def base_layout(ink: Ink) -> dict[str, Any]:
    """Layout every chart shares: surfaces, fonts, a top legend and quiet hover labels."""
    return {
        "template": "none",
        "paper_bgcolor": ink.surface,
        "plot_bgcolor": ink.surface,
        "font": {"family": FONT, "size": 13, "color": ink.text},
        # The legend sits at the top of the frame, above the subplot titles, at any frame height.
        "legend": {
            "orientation": "h",
            "x": 0,
            "y": 1,
            "yref": "container",
            "yanchor": "top",
            "font": {"color": ink.text},
            "bgcolor": "rgba(0,0,0,0)",
        },
        "hoverlabel": {
            "bgcolor": ink.surface,
            "bordercolor": ink.axis,
            "font": {"family": FONT, "color": ink.text},
        },
        "margin": {"l": 64, "r": 16, "t": 72, "b": 48},
        # Keep the reader's zoom when the theme switches.
        "uirevision": "keep",
    }


def style_axes(figure: go.Figure, ink: Ink) -> None:
    """Recessive grid and axes on every subplot, so the marks carry the ink."""
    common = {
        "showgrid": True,
        "gridcolor": ink.grid,
        "linecolor": ink.axis,
        "showline": True,
        "zeroline": False,
        "tickcolor": ink.axis,
        "ticks": "outside",
        "tickfont": {"color": ink.muted, "size": 12},
        "title": {"font": {"color": ink.muted, "size": 12}},
    }
    figure.update_xaxes(**common)
    figure.update_yaxes(**common)
    figure.update_annotations(font={"color": ink.text, "size": 13})


def theme_patch(light: Any, dark: Any, *, side: int) -> dict[str, Any]:
    """The values that differ between the two builds, by Plotly attribute path, for one side.

    The two builds must differ in colours only: a structural difference means a builder drew
    something else in one theme, which the patch could not express, so it is refused.
    """
    data = [
        dict(differences(a, b, "", side)) for a, b in zip(light["data"], dark["data"], strict=True)
    ]
    return {"data": data, "layout": dict(differences(light["layout"], dark["layout"], "", side))}


def differences(light: Any, dark: Any, path: str, side: int) -> list[tuple[str, Any]]:
    if isinstance(light, dict) and isinstance(dark, dict):
        if light.keys() != dark.keys():
            raise ValueError(f"the light and dark builds differ in structure at {path or 'top'}")
        return [
            pair
            for key in light
            for pair in differences(light[key], dark[key], f"{path}.{key}" if path else key, side)
        ]
    if (
        isinstance(light, list)
        and isinstance(dark, list)
        and len(light) == len(dark)
        and any(isinstance(item, dict) for item in light)
    ):
        return [
            pair
            for index, (a, b) in enumerate(zip(light, dark, strict=True))
            for pair in differences(a, b, f"{path}[{index}]", side)
        ]
    return [] if light == dark else [(path, (light, dark)[side])]


def script_json(value: Any) -> str:
    """JSON that is safe inside a <script> element."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


PAGE = """<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<script src="{plotly_src}"></script>
<style>html, body {{ margin: 0; height: 100%; }} #chart {{ width: 100%; height: 100%; }}</style>
</head>
<body>
<div id="chart" role="img" aria-label="{title}"></div>
<script>
(() => {{
  const figure = {figure};
  const themes = {themes};
  const config = {config};
  const chart = document.getElementById('chart');
  const system = matchMedia('(prefers-color-scheme: dark)');
  let shown;

  function host() {{
    // The docs page that embeds this chart, when there is one on the same site.
    try {{
      return window.parent !== window ? window.parent.document : null;
    }} catch (error) {{
      return null;
    }}
  }}
  function mode() {{
    const page = host();
    if (page) {{
      const scheme = page.documentElement.style.colorScheme;
      if (scheme === 'dark' || scheme === 'light') return scheme;
      if (page.body && page.body.classList.contains('quarto-dark')) return 'dark';
      if (page.body && page.body.classList.contains('quarto-light')) return 'light';
    }}
    return system.matches ? 'dark' : 'light';
  }}
  function setPath(target, path, value) {{
    const keys = path.replace(/\\[(\\d+)\\]/g, '.$1').split('.');
    let node = target;
    for (const key of keys.slice(0, -1)) node = node[key];
    node[keys[keys.length - 1]] = value;
  }}
  function draw() {{
    const next = mode();
    if (next === shown) return;
    shown = next;
    const theme = themes[next];
    const view = structuredClone(figure);
    theme.data.forEach((patch, index) => {{
      for (const [path, value] of Object.entries(patch)) setPath(view.data[index], path, value);
    }});
    for (const [path, value] of Object.entries(theme.layout)) setPath(view.layout, path, value);
    document.documentElement.style.colorScheme = next;
    document.body.style.background = theme.surface;
    Plotly.react(chart, view.data, view.layout, config);
  }}

  draw();
  system.addEventListener('change', draw);
  const page = host();
  if (page) {{
    const watch = new MutationObserver(draw);
    watch.observe(page.documentElement, {{attributes: true, attributeFilter: ['style', 'class']}});
    if (page.body) watch.observe(page.body, {{attributes: true, attributeFilter: ['class']}});
  }}
}})();
</script>
</body>
</html>
"""
