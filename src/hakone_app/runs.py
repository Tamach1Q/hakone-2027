"""Discover versioned output folders and load their tables.

A run is any folder under the outputs root that holds a summary.json.
Its kind follows from the files it contains:
  - "lineup": team_forecast.csv (hakone_lineup simulation)
  - "model":  metrics.csv (hakone_model leg-time predictions)
The version label is the folder right under outputs/runs/ (e.g. v0.3),
otherwise the run folder's path relative to the outputs root.

Recommended layout (pass these to --output):
    outputs/runs/v0.4/models   <- python -m hakone_model
    outputs/runs/v0.4/lineup   <- python -m hakone_lineup
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

import pandas as pd

KIND_MARKERS = {"lineup": "team_forecast.csv", "model": "metrics.csv"}
KIND_LABELS = {"lineup": "区間配置・シミュレーション", "model": "区間タイム予測"}


@dataclass(frozen=True)
class Run:
    path: Path
    version: str
    kind: str
    summary: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def label(self) -> str:
        return f"{self.version} · {KIND_LABELS[self.kind]}"

    def has(self, name: str) -> bool:
        return (self.path / f"{name}.csv").exists()

    def table(self, name: str) -> pd.DataFrame:
        return pd.read_csv(self.path / f"{name}.csv")

    def variants(self) -> list[str]:
        """'' = the selected lineup model; others are saved alternatives (L2_..., L3_...)."""
        extra = sorted(p.name.removesuffix("_team_forecast.csv")
                       for p in self.path.glob("*_team_forecast.csv"))
        return ["", *extra]


def _version_key(version: str):
    """Plain folders (outputs/models etc.) first, then v0.1 < v0.9 < v0.10.

    The last entry is therefore the newest versioned run, used as default.
    """
    if re.match(r"^v\d", version):
        return (1, [int(n) for n in re.findall(r"\d+", version)], version)
    return (0, [], version)


def discover_runs(root: Path) -> list[Run]:
    root = Path(root)
    runs = []
    for summary in sorted(root.rglob("summary.json")):
        folder = summary.parent
        kind = next((k for k, marker in KIND_MARKERS.items() if (folder / marker).exists()), None)
        if kind is None:
            continue
        rel = folder.relative_to(root)
        parts = rel.parts
        version = parts[1] if len(parts) >= 2 and parts[0] == "runs" else str(rel)
        try:
            meta = json.loads(summary.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(meta, dict):
            continue
        # Explicit run directory labels identify different snapshots, not just algorithm versions.
        if not (len(parts) >= 2 and parts[0] == "runs"):
            version = str(meta.get("version", version))
        if re.match(r"^\d", version):  # summary.json may say "0.4"
            version = "v" + version
        runs.append(Run(folder, version, kind, meta))
    # Never silently select between two distinct runs of the same kind.
    counts = {}
    for run in runs:
        key = (run.version, run.kind)
        counts[key] = counts.get(key, 0) + 1
    runs = [replace(r, version=f"{r.version} · {r.path.relative_to(root)}")
            if counts[(r.version, r.kind)] > 1 else r for r in runs]
    return sorted(runs, key=lambda r: (_version_key(r.version), r.kind))


def fmt_time(seconds) -> str:
    """3725.4 -> '1:02:05'; 932 -> '15:32'; NaN -> ''."""
    if pd.isna(seconds) or not math.isfinite(float(seconds)):
        return ""
    total = int(round(float(seconds)))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def fmt_delta(seconds) -> str:
    """Signed gap such as '+1:05' or '-0:12'."""
    if pd.isna(seconds) or not math.isfinite(float(seconds)):
        return ""
    sign = "-" if seconds < 0 else "+"
    return sign + fmt_time(abs(seconds))


def candidate_matrix(predictions: pd.DataFrame) -> pd.DataFrame:
    """Long candidate_predictions -> one row per runner, one column per section."""
    keys = ["team", "name", "grade"]
    wide = predictions.pivot_table(index=keys, columns="section", values="predicted_sec",
                                   aggfunc="first")
    wide.columns = [int(c) for c in wide.columns]
    return wide.reset_index()
