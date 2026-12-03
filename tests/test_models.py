"""Regression tests for chronology, missing PB policy and team ranks."""
import numpy as np
import pandas as pd
import pytest

from hakone_model.data import checked_pb, identity, normalized
from hakone_model.evaluation import team_metrics
from hakone_model.models import MODEL_NAMES, ModelSuite


def fixture_frame():
    rows = []
    for year in (2020, 2021):
        for section in range(1, 11):
            for i in range(4):
                rows.append(dict(
                    year=year, section=section, identity=f"runner-{i}",
                    pb_10000_sec=1700 + 10*i, pb_half_sec=3700 + 20*i,
                    grade=year-2019, time_sec=3600+10*section+15*i,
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
    target.loc[target.index[0], ["pb_10000_sec", "pb_half_sec"]] = np.nan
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
