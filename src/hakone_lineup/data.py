"""Chronological roster forecasts and low-dimensional utility features."""
from pathlib import Path

import numpy as np
import pandas as pd

from hakone_model.data import (
    PB_BOUNDS, SECTIONS, checked_pb, converter_for_year, identity, load_candidates,
    load_history, load_road, pb_pairs, prepare, road_features,
)
from hakone_model.models import ModelSuite

from .gibbs import Group

FEATURES = [f"ability_leg_{s}" for s in SECTIONS] + [
    "grade", "hakone_experience", "same_leg", "same_mountain_leg", "izumo_form", "all_japan_form",
]
MODELS = {"L1": 11, "L2": 14, "L3": 16}
LEGS = np.arange(10)


def roster(root: Path):
    entries = pd.read_csv(root / "entries.csv")
    entries = entries[(entries.race == "hakone") & entries.year.between(2020, 2026)
                      & entries.entry_status.eq("official_entry")].copy()
    entries = entries[~entries.team.str.contains("学生連合|学連選抜|学生選抜", regex=True)]
    pb = pd.read_csv(root / "personal_bests.csv").pivot(
        index=["year", "athlete_id"], columns="event", values="time_sec",
    ).reset_index().rename(columns={"5000": "pb_5000_sec", "10000": "pb_10000_sec", "half": "pb_half_sec"})
    entries = entries.merge(pb[["year", "athlete_id", *[c for c in PB_BOUNDS if c in pb]]],
                            on=["year", "athlete_id"], how="left", validate="one_to_one")
    entries["identity"] = identity(entries)
    if entries.duplicated(["year", "identity"]).any():
        raise ValueError("Ambiguous roster identity")
    return checked_pb(entries)


def forecast(root: Path, profiles: Path):
    """Predict every candidate using only earlier Hakone results and PB pairs."""
    history, quality = load_history(root)
    pairs = pb_pairs(root)
    road = road_features(load_road(root))
    registered, candidate = roster(root), load_candidates(profiles)
    forecasts = []
    for year in range(2022, 2028):
        conv = converter_for_year(pairs, year)
        train = prepare(history[history.year < year], conv, road)
        raw = candidate if year == 2027 else registered[registered.year == year]
        frame = prepare(raw, conv, road).sort_values(["team", "identity"]).reset_index(drop=True)
        expanded = frame.loc[frame.index.repeat(10)].reset_index(drop=True)
        expanded["section"] = list(SECTIONS) * len(frame)
        expanded["predicted_sec"] = ModelSuite().fit(train).predict(expanded).M3_catboost
        forecasts.append(expanded)
    return pd.concat(forecasts, ignore_index=True), history, quality


def build_groups(forecasts, history):
    """Exclude incomplete actual orders, rather than labeling missing results reserves."""
    groups, skipped = [], []
    for (year, team), part in forecasts.groupby(["year", "team"], sort=True):
        players = part[part.section == 1].reset_index(drop=True)
        times = part.pivot(index="identity", columns="section", values="predicted_sec").loc[
            players.identity, list(SECTIONS)].to_numpy()
        prior = history[(history.year < year) & history.identity.ne("")]
        counts = prior.groupby("identity").size()
        same = pd.crosstab(prior.identity, prior.section).reindex(
            index=players.identity, columns=SECTIONS, fill_value=0,
        ).fillna(0).to_numpy() > 0
        ability = -times.mean(axis=1)
        ability = np.clip((ability - ability.mean()) / max(ability.std(), 1.0), -3, 3)
        x = np.zeros((len(players), 10, len(FEATURES)))
        x[:, LEGS, LEGS] = ability[:, None]
        x[:, :, 10] = ((players.grade.to_numpy() - 2.5) / 1.5)[:, None]
        x[:, :, 11] = np.log1p(players.identity.map(counts).fillna(0).to_numpy())[:, None]
        x[:, :, 12] = same
        x[:, 4:6, 13] = same[:, 4:6]
        for j, col in enumerate(["iz_rel", "aj_rel"], 14):
            rel = players[col].to_numpy()
            x[:, :, j] = np.where(np.isfinite(rel), 1 + np.clip(-rel / 3, -2, 2), 0)[:, None]
        actual = observed = None
        if year < 2027:
            h = history[(history.year == year) & (history.team == team)].sort_values("section")
            index = pd.Index(players.identity).get_indexer(h.identity)
            if len(h) != 10 or set(h.section) != set(SECTIONS) or min(index, default=-1) < 0 or len(set(index)) != 10:
                skipped.append({"year": int(year), "team": team, "result_rows": len(h)})
                continue
            actual, observed = index, h.time_sec.to_numpy()
        groups.append(Group(int(year), team, players, times, x, actual, observed))
    return groups, skipped
