export interface Team {
  team: string;
  win: number;
  first_day_win: number;
  second_day_win: number;
  seed: number;
  expected_rank: number;
  mean_sec: number;
  p5_sec: number;
  p50_sec: number;
  p95_sec: number;
  /** probability of finishing 1st, 2nd, … (index 0 = 1st) */
  rank_distribution: number[];
}

export interface ValidationRow {
  year: number;
  model: string;
  teams: number;
  runners_hit: number;
  legs_hit: number;
  mountain_hit: number;
  team_mae_sec: number;
  spearman: number;
}

/** Per-race university x leg times for the in-browser explorer (no runner data). */
export interface ExplorerMeta {
  file: string;
  races: number;
  legs: number;
  teams: string[];
  base_sec: number[];
  dtype: "int16le";
}

export interface Forecast {
  explorer?: ExplorerMeta;
  schema: number;
  run: {
    model: string;
    version: string;
    simulations: number | null;
    seed: number | null;
    candidate_count: number | null;
    data_as_of: string | null;
    annual_correction_sec: number | null;
  };
  teams: Team[];
  validation: ValidationRow[];
  baseline_model: string;
}

export type ProbabilityKey = "win" | "first_day_win" | "second_day_win" | "seed";
