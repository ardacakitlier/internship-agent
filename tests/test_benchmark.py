"""The benchmark in the README still runs, and still finds what the README says."""

import importlib.util
import sys
from pathlib import Path


def test_a_quiet_month_in_economy_mode(monkeypatch) -> None:
    path = Path(__file__).parents[1] / "benchmarks" / "ai_usage.py"
    spec = importlib.util.spec_from_file_location("ai_usage", path)
    benchmark = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "ai_usage", benchmark)
    spec.loader.exec_module(benchmark)
    month = benchmark.MONTHS[0]
    listings = benchmark.make_listings(month)
    before = benchmark.Before().run(month, listings)
    after = benchmark.run_mode("economy", month, listings)
    assert after.requests.total() < before.requests.total()
    assert after.offered == before.offered
    assert after.dropped == 0
