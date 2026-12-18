"""The sweeps of the contributor guide's pages, run in fresh worker processes.

A page states a count over many cases ("1200 angles", "500 widths"). The sweep
builds each case from the page's own code and returns what the test asserts on.
``tests/test_docs_construction_examples.py`` hands the cases to ``run_sweep``,
which splits them over worker processes and joins the answers in case order.

Why workers: every ``gf.Component()`` stays in the one layout of its process,
and KLayout's cost of reading a layer grows with the number of cells in that
layout. A sweep builds about 8 throwaway cells per case, and the test run has
already left thousands of cells from other tests. In one process each case was
slower than the one before; in a fresh worker the layout holds only the cells
of the page and of the chunk being built.
"""

import multiprocessing
import os
import re
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

GUIDE = Path(__file__).parent.parent / "docs/contributing"
CODE_BLOCK = re.compile(r"^```python\n(.*?)^```", re.MULTILINE | re.DOTALL)
CASES_PER_TASK = 100


def python_blocks(page: Path) -> list[str]:
    return CODE_BLOCK.findall(page.read_text(encoding="utf-8"))


@cache
def page_namespace(page: str) -> dict:
    """Run a page's examples once, in order, in a fresh namespace."""
    namespace = {"__name__": f"docs_{page}"}
    for block in python_blocks(GUIDE / f"{page}.md"):
        exec(block, namespace)
    return namespace


def short_edge_counts_of_rotated_builds(angles: list[float]) -> list[tuple[int, int, int]]:
    """One outline (R4), per angle: edges under 2 DBU of the parts, one by one, and the outline."""
    page = page_namespace("one-outline")
    short = page["short_edges"]
    return [
        (
            short(page["rotated_parts"](angle)),
            short(page["rotated_one_by_one"](angle)),
            short(page["rotated_outline"](angle)),
        )
        for angle in angles
    ]


def connected_builds(angles: list[float]) -> list[tuple[int, int, bool]]:
    """Placement (R10), per angle: the polygons of the build rotated before connecting, then the
    polygons of the build connected first and rotated once, and whether that has no short edge."""
    page = page_namespace("placement")
    rows = []
    for angle in angles:
        outline = page["connected_then_rotated"](angle).get_region(page["LAYER"], merge=True)
        rows.append(
            (
                page["polygons"](page["connected_at"](angle)),
                outline.count(),
                outline.edges().with_length(0, 2, False).is_empty(),
            )
        )
    return rows


def strips_without_short_edge(half_widths: list[float]) -> list[bool]:
    """Curves (R12), per half width: whether the strip on shared vertices has no short edge."""
    page = page_namespace("curves")
    return [
        page["short_edges"](page["strip_on_shared_vertices"](half_width)).is_empty()
        for half_width in half_widths
    ]


def worker_count() -> int:
    return min(4, os.cpu_count() or 1)


def worker_pool() -> ProcessPoolExecutor:
    """Workers start fresh ("spawn"): a forked worker would copy the parent's full layout."""
    return ProcessPoolExecutor(worker_count(), mp_context=multiprocessing.get_context("spawn"))


def run_sweep(pool: ProcessPoolExecutor, sweep: Callable[[list], list], cases: Iterable) -> list:
    """The sweep's answer for each case, in the order of the cases."""
    cases = list(cases)
    starts = range(0, len(cases), CASES_PER_TASK)
    tasks = [cases[start : start + CASES_PER_TASK] for start in starts]
    return [answer for answers in pool.map(sweep, tasks) for answer in answers]
