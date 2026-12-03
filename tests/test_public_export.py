"""The public JSON carries university-level aggregates only."""
import json

import pandas as pd
import pytest

from hakone_app.public_export import (
    ExportError,
    assert_public,
    build_public_data,
    latest_lineup_run,
    write_public_data,
)
from hakone_app.runs import Run


def make_lineup(folder, teams=("A", "B"), extra_columns=True):
    folder.mkdir(parents=True)
    n = len(teams)
    forecast = pd.DataFrame({
        "team": teams, "win_probability": [0.7, 0.3][:n], "seed_probability": [1.0, 1.0][:n],
        "expected_rank": [1.3, 1.7][:n], "first_day_win_probability": [0.6, 0.4][:n],
        "second_day_win_probability": [0.55, 0.45][:n], "mean_sec": [39000.04, 39100.0][:n],
        "p5_sec": [38500.0, 38600.0][:n], "p50_sec": [39000.0, 39100.0][:n],
        "p95_sec": [39500.0, 39600.0][:n]})
    if extra_columns:
        forecast["name"] = "should never leak"
    forecast.to_csv(folder / "team_forecast.csv", index=False)
    pd.DataFrame({"team": ["A", "A", "B", "B"], "rank": [1, 2, 1, 2],
                  "probability": [0.7, 0.3, 0.3, 0.7]}).to_csv(folder / "rank_distribution.csv", index=False)
    pd.DataFrame({"year": [2026] * 3, "model": ["L0", "L2", "L3"], "teams": [20] * 3,
                  "runners_hit": [8.0, 8.1, 8.2], "legs_hit": [1.0, 2.5, 2.4],
                  "mountain_hit": [0.1, 0.6, 0.6], "team_mae_sec": [280.0, 379.0, 376.0],
                  "spearman": [0.80, 0.81, 0.82], "nll": [None, 18.6, 18.4]}
                 ).to_csv(folder / "validation_by_year.csv", index=False)
    pd.DataFrame({"team": ["A"], "section": [1], "name": ["runner"], "predicted_sec": [3600]}
                 ).to_csv(folder / "map_lineups.csv", index=False)
    summary = {"model": "L2", "simulations": 200000, "seed": 2027, "candidate_count": 30,
               "annual_correction_sec": -29.3842, "inputs_sha256": {"x": "secret-hash"}}
    (folder / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    return Run(folder, "v0.3", "lineup", summary)


def test_export_contains_only_aggregates(tmp_path):
    run = make_lineup(tmp_path / "lineup")
    data = build_public_data(run)
    text = json.dumps(data, ensure_ascii=False)
    assert "should never leak" not in text and "predicted_sec" not in text
    assert "secret-hash" not in text
    assert [t["team"] for t in data["teams"]] == ["A", "B"]
    assert data["teams"][0]["rank_distribution"] == [0.7, 0.3]
    assert data["teams"][0]["mean_sec"] == 39000.0
    assert {v["model"] for v in data["validation"]} == {"L0", "L2"}
    assert "nll" not in data["validation"][0]
    assert data["run"]["annual_correction_sec"] == -29.38


def test_export_rejects_inconsistent_tables(tmp_path):
    run = make_lineup(tmp_path / "lineup")
    pd.DataFrame({"team": ["A", "A", "B", "B"], "rank": [1, 2, 1, 2],
                  "probability": [0.7, 0.2, 0.3, 0.7]}).to_csv(
        run.path / "rank_distribution.csv", index=False)
    with pytest.raises(ExportError):
        build_public_data(run)


def test_unsaved_variant_is_rejected(tmp_path):
    run = make_lineup(tmp_path / "lineup")
    with pytest.raises(ExportError):
        build_public_data(run, "L3")


def test_guard_rejects_runner_keys():
    with pytest.raises(ExportError):
        assert_public({"teams": [{"team": "A", "lineup": [{"name": "x"}]}]})


def test_latest_run_and_write(tmp_path):
    make_lineup(tmp_path / "runs/v0.3/lineup")
    make_lineup(tmp_path / "runs/v0.4/lineup")
    run = latest_lineup_run(tmp_path)
    assert run.version == "v0.4"
    out = tmp_path / "web/forecast.json"
    write_public_data(build_public_data(run), out)
    assert json.loads(out.read_text(encoding="utf-8"))["run"]["version"] == "v0.4"


def test_explorer_samples_are_team_level_and_ordered(tmp_path):
    import numpy as np
    run = make_lineup(tmp_path / "lineup")
    times = np.full((4, 2, 10), 3600.0, dtype=np.float32)
    times[:, 1, :] += 30  # npz column 1 is "A": A is 30 s per leg slower
    np.savez_compressed(run.path / "race_samples.npz", times=times, teams=np.array(["B", "A"]))
    data = build_public_data(run)
    meta = data["explorer"]
    assert meta["races"] == 4 and meta["legs"] == 10 and meta["teams"] == ["A", "B"]
    out = tmp_path / "web" / "forecast.json"
    write_public_data(data, out, run)
    raw = np.frombuffer((out.parent / "samples.bin").read_bytes(), dtype="<i2").reshape(4, 2, 10)
    restored = raw + np.array(meta["base_sec"])
    # file order follows data["teams"] (A first), not the npz order (B first)
    assert np.allclose(restored[:, 1] - restored[:, 0], -30)
    assert "should never leak" not in json.dumps(data, ensure_ascii=False)


def test_samples_removed_when_run_has_none(tmp_path):
    run = make_lineup(tmp_path / "lineup")
    out = tmp_path / "web" / "forecast.json"
    out.parent.mkdir(parents=True)
    (out.parent / "samples.bin").write_bytes(b"old")
    write_public_data(build_public_data(run), out, run)
    assert not (out.parent / "samples.bin").exists()


def test_allowlist_rejects_unknown_keys_and_nested_objects(tmp_path):
    data = build_public_data(make_lineup(tmp_path / "lineup"))
    data["run"]["unexpected"] = "not approved"
    with pytest.raises(ExportError):
        assert_public(data)
    del data["run"]["unexpected"]
    data["teams"][0]["rank_distribution"] = {"identity": 0.9}
    with pytest.raises(ExportError):
        assert_public(data)
