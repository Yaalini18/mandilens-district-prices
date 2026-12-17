"""Docs must not rot: links resolve, and the commands the README tells you to run exist."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN = [ROOT / "README.md", ROOT / "DATA_NOTICE.md", ROOT / "sample" / "README.md",
            *sorted((ROOT / "docs").rglob("*.md"))]
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def test_every_relative_link_points_to_a_real_file():
    broken = []
    for md in MARKDOWN:
        for target in LINK.findall(md.read_text()):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path = target.split("#")[0]
            if path and not (md.parent / path).exists():
                broken.append(f"{md.relative_to(ROOT)} -> {target}")
    assert not broken, broken


def test_make_targets_mentioned_in_the_readme_exist():
    makefile = (ROOT / "Makefile").read_text()
    targets = set(re.findall(r"^([a-z][\w-]*):", makefile, re.MULTILINE))
    mentioned = set(re.findall(r"\bmake (\w+)", (ROOT / "README.md").read_text()))
    assert mentioned and mentioned <= targets, mentioned - targets


def test_scripts_mentioned_in_the_docs_exist():
    missing = []
    for md in MARKDOWN:
        for script in re.findall(r"scripts/([\w]+\.py)", md.read_text()):
            if not (ROOT / "scripts" / script).exists():
                missing.append(f"{md.name}: scripts/{script}")
    assert not missing, missing


def test_the_readme_headline_numbers_match_the_results_pages():
    readme = (ROOT / "README.md").read_text()
    results = {p.name: p.read_text() for p in (ROOT / "docs" / "results").glob("*.md")}
    assert "+2.7%" in readme and "+2.7%" in results["forecast.md"]
    assert "21/30" in readme and "21/30" in results["ai.md"]
    assert "65.6 s" in readme and "65.6 s" in results["spark-tuning.md"]
    assert "78.0 s" in readme and "78.0 s" in results["spark-tuning.md"]


def test_the_public_eda_report_has_counts_only():
    """Price-derived per-crop tables belong in the private report, not in the repository."""
    text = (ROOT / "docs" / "results" / "eda.md").read_text()
    for forbidden in ("Seasonality (", "Volatility (", "Long-run price growth", "Price vs arrivals",
                      "Gaps between districts", "peak", "trough", "₹"):
        assert forbidden not in text, forbidden
    assert "counts only" in text


def test_only_the_approved_count_and_score_figures_are_published():
    """A new image in docs/results/img must be a conscious decision (no price charts by accident)."""
    approved = {"coverage-by-year.png", "reporting-share.png", "unit-switch-2024.png",
                "cleaning-flags.png", "forecast-by-crop.png", "forecast-by-block.png"}
    found = {p.name for p in (ROOT / "docs" / "results" / "img").iterdir()}
    assert found == approved, found ^ approved
    for p in (ROOT / "docs" / "results" / "img").iterdir():
        assert p.stat().st_size < 600_000, p.name


def test_the_analysis_page_embeds_every_figure():
    text = (ROOT / "docs" / "results" / "data-analysis.md").read_text()
    for png in (ROOT / "docs" / "results" / "img").iterdir():
        assert f"img/{png.name}" in text, png.name
