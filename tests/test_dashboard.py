"""Tests for the previously untested dashboard builder
(scripts/build_docs.py): degenerate inputs must render a finite
'No data' chart instead of crashing, and the real results.json must
build end-to-end offline, reproducing the committed docs byte for byte.

build_docs.py generates the dashboard at module level (it is a script,
not a library), so the chart functions are loaded by executing only
the file's head -- everything up to the generation code -- with
__file__ set so its module-level data load still resolves.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]


def load_builder() -> ModuleType:
    src = (ROOT / "scripts" / "build_docs.py").read_text()
    head = src.split("\ntbl = ")[0]
    module = ModuleType("build_docs_head")
    module.__dict__["__file__"] = str(ROOT / "scripts" / "build_docs.py")
    exec(compile(head, "build_docs.py", "exec"), module.__dict__)
    return module


def test_line_chart_empty_series_renders_no_data():
    mod = load_builder()
    svg, legend = mod.line_chart([])
    assert "No data" in svg and "nan" not in svg.lower()
    assert legend == ""


def test_line_chart_series_with_no_points_renders_no_data():
    mod = load_builder()
    svg, _ = mod.line_chart([("A", [], "#fff")])
    assert "No data" in svg and "nan" not in svg.lower()


def test_line_chart_single_point_is_finite():
    mod = load_builder()
    svg, _ = mod.line_chart([("A", [(1.0, 2.0)], "#fff")])
    assert "<path" in svg and "nan" not in svg.lower()


def test_line_chart_flat_zero_series_is_finite():
    mod = load_builder()
    svg, _ = mod.line_chart([("A", [(0.0, 0.0), (1.0, 0.0)], "#fff")])
    assert "<path" in svg and "nan" not in svg.lower()


def test_bars_empty_renders_no_data_and_all_zero_is_finite():
    mod = load_builder()
    assert "No data" in mod.bars([])
    out = mod.bars([("A", 0.0)])
    assert "0.0000" in out and "nan" not in out.lower()


def test_dashboard_builds_end_to_end_on_real_results(tmp_path):
    work = tmp_path / "repo"
    shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", ".pytest_cache"))
    proc = subprocess.run(
        [sys.executable, "scripts/build_docs.py"],
        cwd=work, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    html = (work / "docs" / "dashboard.html").read_text()
    assert "nan" not in html.lower()
    # The regenerated docs reproduce the committed docs byte for byte
    assert html == (ROOT / "docs" / "dashboard.html").read_text()
    assert (work / "docs" / "CASES.md").read_text() == \
        (ROOT / "docs" / "CASES.md").read_text()
