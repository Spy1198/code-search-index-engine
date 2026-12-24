from pathlib import Path

PROJECT = Path(__file__).parent.parent


def test_the_readme_shows_the_real_benchmark_results():
    readme = (PROJECT / "README.md").read_text(encoding="utf-8")
    results = (PROJECT / "benchmark_results.md").read_text(encoding="utf-8")
    assert results.strip() in readme
