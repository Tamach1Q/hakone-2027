"""Export university-level forecast aggregates for the public web site.

    uv run python scripts/export_web.py                       # newest lineup run under outputs/
    uv run python scripts/export_web.py --run outputs/runs/v0.4/lineup
    uv run python scripts/export_web.py --variant L3          # a saved alternative model

Writes web/public/data/forecast.json. Player names, lineups and per-runner times are
never exported (see src/hakone_app/public_export.py).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hakone_app.public_export import (  # noqa: E402
    ExportError,
    build_public_data,
    latest_lineup_run,
    write_public_data,
)
from hakone_app.runs import discover_runs  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--outputs", type=Path, default=ROOT / "outputs",
                        help="--run を省略したときに探す出力フォルダ")
    parser.add_argument("--run", type=Path, help="team_forecast.csv と summary.json を含むフォルダ")
    parser.add_argument("--variant", default="", help="保存済みの別モデル（例: L2, L3）")
    parser.add_argument("--output", type=Path, default=ROOT / "web/public/data/forecast.json")
    args = parser.parse_args()
    try:
        if args.run:
            matches = [r for r in discover_runs(args.run.parent)
                       if r.path.resolve() == args.run.resolve() and r.kind == "lineup"]
            if not matches:
                raise ExportError(f"{args.run} は区間配置・シミュレーションの出力ではありません")
            run = matches[0]
        else:
            run = latest_lineup_run(args.outputs)
        data = build_public_data(run, args.variant)
    except (ExportError, FileNotFoundError) as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1
    write_public_data(data, args.output, run)
    info = data["run"]
    print(f"{run.path} → {args.output}")
    print(json.dumps({"version": info["version"], "model": info["model"],
                      "teams": len(data["teams"]), "simulations": info["simulations"],
                      "explorer_races": data.get("explorer", {}).get("races", 0)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
