"""Regression tests for chronology, missing PB policy and team ranks."""
import numpy as np
import pandas as pd
import pytest

from hakone_model.data import (
    add_effective_10000, add_road, checked_pb, converter_for_year, fit_converter, identity, normalized,
    road_features,
)
from hakone_model.evaluation import team_metrics
from hakone_model.models import MODEL_NAMES, ModelSuite


def fixture_frame():
    rows = []
    for year in (2020, 2021):
        for section in range(1, 11):
            for i in range(4):
                rows.append(dict(
                    year=year, section=section, identity=f"runner-{i}",
                    effective_10000_sec=1700 + 10*i, pb_half_sec=3700 + 20*i,
                    grade=year-2019, time_sec=3600+10*section+15*i,
                    aj_rel=-1.0 + 0.5*i if i < 3 else np.nan, iz_rel=np.nan,
                ))
    return pd.DataFrame(rows)


def test_identity_across_years():
    frame = pd.DataFrame(dict(
        team=["國學院大學", "国学院大学"], name=["髙橋 太郎", "高橋太郎"],
        year=[2026, 2027], grade=[2, 3],
    ))
    assert identity(frame).nunique() == 1
    assert normalized(" 山 田 ") == "山田"


def test_invalid_pb_rejected():
    with pytest.raises(ValueError):
        checked_pb(pd.DataFrame(dict(pb_10000_sec=[0], pb_half_sec=[4000])))


def test_predictions_and_missing_fallback():
    train = fixture_frame()
    target = train[train.year.eq(2021)].copy()
    target["year"] = 2022
    target.loc[target.index[0], ["effective_10000_sec", "pb_half_sec"]] = np.nan
    suite = ModelSuite().fit(train)
    pred = suite.predict(target)
    assert pred[list(MODEL_NAMES)].notna().all().all()
    assert pred.loc[target.index[0], list(MODEL_NAMES)].nunique() == 1
    assert np.allclose(pred.M2_ridge, pred.M4_history)


def test_history_is_prior_and_shrunk():
    train = fixture_frame()
    suite = ModelSuite().fit(train, catboost=False)
    target = train[train.year.eq(2021)].copy()
    target["year"] = 2022
    history = pd.DataFrame(dict(
        year=[2021], identity=["runner-0"], section=[5], residual_sec=[-100.0],
    ))
    pred = suite.predict(target, history)
    mask = target.identity.eq("runner-0") & target.section.eq(5)
    assert (pred.loc[mask, "M4_history"] - pred.loc[mask, "M2_ridge"]).iloc[0] == -50
    assert pred.history_count.sum() == 1
    history["year"] = 2022
    with pytest.raises(ValueError):
        suite.predict(target, history)


def test_constant_rank_undefined():
    rows = []
    for team in ("A", "B"):
        for section in range(1, 11):
            row = dict(
                year=2026, team=team, section=section,
                time_sec=3600 if team == "A" else 3700,
            )
            row.update({model: 3650 for model in MODEL_NAMES})
            rows.append(row)
    result = team_metrics(pd.DataFrame(rows))
    assert result.spearman.isna().all()
    assert result.top10_overlap.isna().all()


def test_effective_10000_keeps_raw_and_flags_estimates():
    t5 = np.linspace(800, 880, 60)
    converter = fit_converter(pd.DataFrame({"t5": t5, "t10": t5 * 2.06}))
    frame = pd.DataFrame({
        "pb_5000_sec": [820.0, 820.0, 820.0, np.nan],
        "pb_10000_sec": [np.nan, 1650.0, 1800.0, 1750.0],
    })
    out = add_effective_10000(frame, converter)
    est = out.estimated_10000_sec.iloc[0]
    assert abs(est - 820 * 2.06) < 1
    # missing -> estimate; faster actual kept; slower (stale) actual replaced.
    assert out.effective_10000_sec.tolist()[:3] == pytest.approx([est, 1650.0, est])
    assert out.is_10000_estimated.tolist() == [True, False, True, False]
    assert out.effective_10000_sec.iloc[3] == 1750.0
    assert out.pb_10000_sec.equals(frame.pb_10000_sec)


def test_road_features_use_same_academic_year_only():
    road = pd.DataFrame({
        "race": ["all_japan"] * 3 + ["izumo"] * 2,
        "year": [2026, 2026, 2026, 2026, 2026],
        "section": [1, 1, 1, 2, 2],
        "team": ["早稲田大", "國學院大", "中央大", "早稲田大学", "中央大学"],
        "name": ["本田 桜二郎", "尾熊 迅斗", "簡 子傑", "本田桜二郎", "簡 子傑"],
        "time_sec": [1600.0, 1700.0, 1650.0, 900.0, 1000.0],
    })
    feats = road_features(road)
    assert set(feats.season) == {2027}
    frame = pd.DataFrame({"year": [2027, 2026], "team": ["早稲田大学", "早稲田大学"],
                          "name": ["本田 桜二郎", "本田 桜二郎"]})
    out = add_road(frame, feats)
    # Autumn 2026 belongs to Hakone 2027 only, never to Hakone 2026.
    assert out.aj_rel.iloc[0] == pytest.approx((1600 / 1650 - 1) * 100)
    assert out.iz_rel.iloc[0] == pytest.approx((900 / 950 - 1) * 100)
    assert out[["aj_rel", "iz_rel"]].iloc[1].isna().all()


def test_converter_ignores_target_and_future_seasons():
    index = pd.MultiIndex.from_arrays(
        [[2024] * 60 + [2025] * 60, range(120)], names=["year", "athlete_id"],
    )
    t5 = np.tile(np.linspace(800, 880, 60), 2)
    pairs = pd.DataFrame({"t5": t5, "t10": t5 * 2.06}, index=index)
    before = converter_for_year(pairs, 2025)
    pairs.loc[2025, "t10"] *= 1.1
    assert converter_for_year(pairs, 2025) == pytest.approx(before)
    assert converter_for_year(pairs, 2024) == pytest.approx((1.06 * np.log(2), 1.0))
