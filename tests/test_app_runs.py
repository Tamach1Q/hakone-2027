"""Run discovery and formatting for the local dashboard."""
import json

import pandas as pd
import pytest

from hakone_app.runs import Run, candidate_matrix, discover_runs, fmt_delta, fmt_time
from hakone_app.view_data import CORRECTED, ANNUAL, BASE, input_match, player_forecast, variant_path, weighted_validation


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


def test_old_v04_reconstructs_corrected_times(tmp_path):
    run = Run(tmp_path, "v0.4", "lineup", {"annual_correction_sec": -20})
    pd.DataFrame({"year": [2027] * 10, "team": ["A"] * 10,
                  "identity": ["A|runner|2024"] * 10, "section": list(range(1, 11)),
                  "base_sec": [4000] * 10, "individual_sec": [-60] * 10,
                  "team_sec": [-10] * 10}).to_csv(tmp_path / "corrections.csv", index=False)
    pd.DataFrame({"team": ["A"], "identity": ["A|runner|2024"],
                  "name": ["runner"]}).to_csv(tmp_path / "lineup_probabilities.csv", index=False)
    d, stage = player_forecast(run)
    assert stage == CORRECTED
    assert d.predicted_sec.eq(3910).all()
    assert d.grade.eq(3).all()
    # An incomplete correction table must not silently fall back to base predictions.
    pd.read_csv(tmp_path / "corrections.csv").iloc[:-1].to_csv(tmp_path / "corrections.csv", index=False)
    with pytest.raises(ValueError):
        player_forecast(run)


def test_forecast_stages_and_variant_isolation(tmp_path):
    folder = tmp_path / "lineup"
    make_run(folder, "team_forecast.csv", {"annual_correction_sec": -30})
    pd.DataFrame({"predicted_sec": [4000]}).to_csv(folder / "candidate_predictions.csv", index=False)
    (folder / "historical_candidate_predictions.csv").touch()
    (folder / "L2_team_forecast.csv").touch()
    lineup = Run(folder, "v0.3", "lineup", {"annual_correction_sec": -30})
    d, stage = player_forecast(lineup)
    assert stage == ANNUAL and d.predicted_sec.iloc[0] == 3970
    model = Run(folder, "v0.3", "model")
    d, stage = player_forecast(model)
    assert stage == BASE and d.predicted_sec.iloc[0] == 4000
    assert variant_path(lineup, "team_forecast", "L2").name == "L2_team_forecast.csv"
    assert variant_path(lineup, "team_forecast").name == "team_forecast.csv"
    with pytest.raises(ValueError):
        variant_path(lineup, "team_forecast", "L3")


def test_weighted_metrics_and_input_hashes(tmp_path):
    d = pd.DataFrame({"model": ["L2", "L2", "L0"], "teams": [10, 20, 20],
                      "nll": [3., 6., float("nan")]})
    out = weighted_validation(d, ["nll"])
    assert out.loc["L2", "nll"] == 5
    assert pd.isna(out.loc["L0", "nll"])
    a = Run(tmp_path, "v0.3", "lineup", {"inputs_sha256": {"x": "a"}})
    b = Run(tmp_path, "v0.4", "lineup", {"inputs_sha256": {"x": "b"}})
    assert input_match(a, b) is False
    assert input_match(a, a) is True
    assert input_match(a, Run(tmp_path, "unknown", "lineup")) is None


def test_snapshot_labels_are_not_overwritten(tmp_path):
    make_run(tmp_path / "runs/v0.4-early/lineup", "team_forecast.csv", {"version": "0.4"})
    make_run(tmp_path / "runs/v0.4-final/lineup", "team_forecast.csv", {"version": "0.4"})
    assert {r.version for r in discover_runs(tmp_path)} == {"v0.4-early", "v0.4-final"}
