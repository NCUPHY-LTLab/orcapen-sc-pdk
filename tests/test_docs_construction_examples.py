"""Run each contributor-guide page's examples on their own, and keep both editions identical.

Every page under ``docs/contributing/`` that holds Python examples runs them in
order in a fresh namespace, so a page never depends on another. The examples
assert what their page claims, so a claim that stops holding fails here. The
sweeps that a page states in one sentence run here, on the page's own code.
The Traditional Chinese page must carry exactly the same code, and each edition
shows the same figures in its own language.

Run one page with ``uv run pytest tests/test_docs_construction_examples.py -k <page>``.
"""

import re
from pathlib import Path

import pytest
from docs_sweeps import (
    CODE_BLOCK,
    GUIDE,
    connected_builds,
    page_namespace,
    python_blocks,
    run_sweep,
    short_edge_counts_of_rotated_builds,
    strips_without_short_edge,
    worker_pool,
)

DOCS = Path(__file__).parent.parent / "docs"
CHINESE_GUIDE = DOCS / "zh-TW/contributing"
FIGURE = re.compile(r"!\[[^\]]*\]\(\.\./_static/images/contributing/([^/]+)/([^)\s]+)\)")

PAGES = sorted(path.stem for path in GUIDE.glob("*.md") if CODE_BLOCK.search(path.read_text()))
ANGLES = [step * 0.3 for step in range(1200)]  # 0° to 359.7° in 0.3° steps
HALF_WIDTHS = [round(0.04 * step, 3) for step in range(1, 501)]  # the 500 on-grid half widths, µm


@pytest.fixture(scope="module")
def pool():
    """The worker processes that build the sweeps' cases, started once for the file."""
    with worker_pool() as workers:
        yield workers


@pytest.mark.parametrize("page", PAGES)
def test_page_examples_run_on_their_own(page):
    page_namespace(page)


@pytest.mark.parametrize("page", PAGES)
def test_traditional_chinese_page_has_the_same_examples(page):
    assert python_blocks(CHINESE_GUIDE / f"{page}.md") == python_blocks(GUIDE / f"{page}.md")


@pytest.mark.parametrize("page", sorted(path.stem for path in GUIDE.glob("*.md")))
def test_both_editions_show_the_same_figures_in_their_language(page):
    english = FIGURE.findall((GUIDE / f"{page}.md").read_text(encoding="utf-8"))
    chinese = FIGURE.findall((CHINESE_GUIDE / f"{page}.md").read_text(encoding="utf-8"))
    assert {language for language, _ in english} <= {"en"}
    assert {language for language, _ in chinese} <= {"zh-TW"}
    assert [name for _, name in chinese] == [name for _, name in english]
    for language, name in english + chinese:
        assert (DOCS / "_static/images/contributing" / language / name).is_file(), name


def test_rotating_a_merged_outline_leaves_no_short_edge(pool):
    """One outline (R4): the counts the page states for 1200 angles."""
    rows = run_sweep(pool, short_edge_counts_of_rotated_builds, ANGLES)
    assert len(rows) == len(ANGLES)
    assert sum(parts > 0 for parts, _, _ in rows) == 12
    assert sum(one_by_one > 0 for _, one_by_one, _ in rows) == 28
    assert sum(outline > 0 for _, _, outline in rows) == 0


def test_connecting_in_the_local_frame_then_rotating_never_splits(pool):
    """Placement (R10): the counts the page states for 1200 angles."""
    rows = run_sweep(pool, connected_builds, ANGLES)
    assert len(rows) == len(ANGLES)
    assert sum(split > 1 for split, _, _ in rows) == 312
    for angle, (_, outline_polygons, no_short_edge) in zip(ANGLES, rows, strict=True):
        assert outline_polygons == 1, angle
        assert no_short_edge, angle


def test_shared_vertices_add_no_short_edge_at_any_width(pool):
    """Curves (R12): the 500 on-grid half widths the page states."""
    no_short_edge = run_sweep(pool, strips_without_short_edge, HALF_WIDTHS)
    assert len(no_short_edge) == len(HALF_WIDTHS) == 500
    for half_width, is_empty in zip(HALF_WIDTHS, no_short_edge, strict=True):
        assert is_empty, half_width
