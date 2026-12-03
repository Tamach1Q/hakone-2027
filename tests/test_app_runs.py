"""Run discovery and formatting for the local dashboard."""
import json

import pandas as pd

from hakone_app.runs import candidate_matrix, discover_runs, fmt_delta, fmt_time


def make_run(folder, marker, summary):
    folder.mkdir(parents=True)
    (folder / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    pd.DataFrame({"x": [1]}).to_csv(folder / marker, index=False)


def test_discover_versions_and_kinds(tmp_path):
    make_run(tmp_path / "runs/v0.10/lineup", "team_forecast.csv", {})
    make_run(tmp_path / "runs/v0.2/models", "metrics.csv", {})
    make_run(tmp_path / "runs/v0.2/lineup", "team_forecast.csv", {"model": "L3"})
    make_run(tmp_path / "models", "metrics.csv", {})
    (tmp_path / "runs/broken").mkdir(parents=True)
    (tmp_path / "runs/broken/summary.json").write_text("{}", encoding="utf-8")
    runs = discover_runs(tmp_path)
    assert [(r.version, r.kind) for r in runs] == [
        ("models", "model"), ("v0.2", "lineup"), ("v0.2", "model"), ("v0.10", "lineup")]
    assert runs[1].summary["model"] == "L3"


def test_time_formatting():
    assert fmt_time(3725.4) == "1:02:05"
    assert fmt_time(932) == "15:32"
    assert fmt_time(float("nan")) == ""
    assert fmt_delta(-65) == "-1:05"
    assert fmt_delta(12) == "+0:12"


def test_candidate_matrix():
    long = pd.DataFrame({"team": ["A"] * 2, "name": ["x"] * 2, "grade": [1, 1],
                         "section": [1, 2], "predicted_sec": [3700.0, 4000.0]})
    wide = candidate_matrix(long)
    assert wide.loc[0, 1] == 3700.0 and wide.loc[0, 2] == 4000.0


def test_numeric_version_and_variants(tmp_path):
    folder = tmp_path / "runs/v0.4/lineup"
    make_run(folder, "team_forecast.csv", {"version": "0.4", "model": "L4"})
    pd.DataFrame({"x": [1]}).to_csv(folder / "L2_team_forecast.csv", index=False)
    (run,) = discover_runs(tmp_path)
    assert run.version == "v0.4"
    assert run.variants() == ["", "L2"]
