"""Streamlit dashboard: race forecast, lineups, leg predictions, accuracy, comparison.

Start with:  uv run hakone-app        (or: streamlit run src/hakone_app/dashboard.py)
Reads only local files under outputs/; nothing is uploaded or published.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hakone_app.runs import (  # noqa: E402
    KIND_LABELS, Run, candidate_matrix, discover_runs, fmt_delta, fmt_time,
)

SECTIONS = list(range(1, 11))
LEG_LABELS = {s: f"{s}区" for s in SECTIONS}
PCT = st.column_config.ProgressColumn


# ---------------------------------------------------------------- data access

@st.cache_data(show_spinner=False)
def _read(path: str, mtime: float) -> pd.DataFrame:
    return pd.read_csv(path)


VARIANT = {"value": ""}  # lineup model variant chosen in the sidebar


def table(run: Run, name: str, variant: bool = False) -> pd.DataFrame:
    prefix = VARIANT["value"] if variant and run.kind == "lineup" else ""
    path = run.path / f"{prefix + '_' if prefix else ''}{name}.csv"
    return _read(str(path), path.stat().st_mtime).copy()


def runs_root() -> Path:
    default = os.environ.get("HAKONE_OUTPUTS", "outputs")
    return Path(st.sidebar.text_input("出力フォルダ", default, help="各バージョンの summary.json を探します"))


def pick(runs: list[Run], version: str, kind: str) -> Run | None:
    return next((r for r in runs if r.version == version and r.kind == kind), None)


def missing(kind: str, version: str) -> None:
    cmd = {"lineup": "python -m hakone_lineup --profiles <候補CSV> --output outputs/runs/<版>/lineup",
           "model": "python -m hakone_model --profiles <候補CSV> --output outputs/runs/<版>/models"}[kind]
    st.info(f"{version} には「{KIND_LABELS[kind]}」の出力がありません。\n\n`{cmd}` で作成できます。")


FEATURE_LABELS = {"grade": "学年", "hakone_experience": "箱根の出走経験",
                  "same_leg": "同じ区間の経験", "same_mountain_leg": "山区間(5・6区)の経験",
                  "izumo_form": "出雲の走り", "all_japan_form": "全日本の走り"}


def feature_label(name: str) -> str:
    if name.startswith("ability_leg_"):
        return f"走力 × {name.rsplit('_', 1)[1]}区"
    return FEATURE_LABELS.get(name, name)


def team_order(forecast: pd.DataFrame) -> list[str]:
    return forecast.sort_values("expected_rank").team.tolist()


# ---------------------------------------------------------------------- pages

def page_forecast(runs, version):
    st.header("総合予想")
    run = pick(runs, version, "lineup")
    if run is None:
        return missing("lineup", version)
    f = table(run, "team_forecast", True).sort_values("expected_rank").reset_index(drop=True)
    s = run.summary
    model = VARIANT["value"] or s.get("model", "?")
    st.caption(f"{version}｜シミュレーション {s.get('simulations', '?'):,} 回｜起用モデル {model}"
               f"｜年次補正 {s.get('annual_correction_sec', 0):+.1f} 秒/区間")
    cols = st.columns(3)
    for col, (_, r) in zip(cols, f.nlargest(3, "win_probability").iterrows()):
        col.metric(r.team, f"{r.win_probability:.1%}")
        col.caption(f"総合優勝確率｜期待順位 {r.expected_rank:.1f}位")

    chart = alt.Chart(f).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X("win_probability:Q", title="総合優勝確率", axis=alt.Axis(format="%")),
        y=alt.Y("team:N", sort="-x", title=None),
        color=alt.condition(alt.datum.win_probability >= 0.1, alt.value("#c0392b"), alt.value("#9aa5b1")),
        tooltip=[alt.Tooltip("team", title="大学"),
                 alt.Tooltip("win_probability", title="優勝", format=".1%"),
                 alt.Tooltip("first_day_win_probability", title="往路優勝", format=".1%"),
                 alt.Tooltip("second_day_win_probability", title="復路優勝", format=".1%"),
                 alt.Tooltip("seed_probability", title="シード権", format=".1%")],
    ).properties(height=26 * len(f))
    st.altair_chart(chart, use_container_width=True)

    view = pd.DataFrame({
        "大学": f.team,
        "優勝": f.win_probability, "往路優勝": f.first_day_win_probability,
        "復路優勝": f.second_day_win_probability, "シード権(10位以内)": f.seed_probability,
        "期待順位": f.expected_rank.round(1),
        "予想タイム(中央値)": f.p50_sec.map(fmt_time),
        "90%の範囲": f.p5_sec.map(fmt_time) + " 〜 " + f.p95_sec.map(fmt_time),
    })
    st.dataframe(view, hide_index=True, use_container_width=True, column_config={
        c: PCT(c, format="percent", min_value=0, max_value=1)
        for c in ["優勝", "往路優勝", "復路優勝", "シード権(10位以内)"]})

    if run.has("rank_distribution"):
        st.subheader("順位の分布")
        d = table(run, "rank_distribution", True)
        order = team_order(f)
        base = alt.Chart(d).encode(
            x=alt.X("rank:O", title="総合順位", axis=alt.Axis(labelAngle=0)), y=alt.Y("team:N", sort=order, title=None))
        heat = base.mark_rect().encode(
            color=alt.Color("probability:Q", title="確率", scale=alt.Scale(scheme="reds"),
                            legend=alt.Legend(format="%")),
            tooltip=[alt.Tooltip("team", title="大学"), alt.Tooltip("rank", title="順位"),
                     alt.Tooltip("probability", title="確率", format=".1%")])
        text = base.mark_text(fontSize=10).encode(
            text=alt.Text("probability:Q", format=".0%"),
            color=alt.condition(alt.datum.probability > 0.15, alt.value("white"), alt.value("#333")),
        ).transform_filter(alt.datum.probability >= 0.05)
        st.altair_chart((heat + text).properties(height=24 * len(order)), use_container_width=True)


def page_lineup(runs, version):
    st.header("チーム別オーダー予想")
    run = pick(runs, version, "lineup")
    if run is None:
        return missing("lineup", version)
    f = table(run, "team_forecast", True)
    team = st.selectbox("大学", team_order(f))
    row = f.set_index("team").loc[team]
    c1, c2, c3 = st.columns(3)
    c1.metric("優勝確率", f"{row.win_probability:.1%}")
    c2.metric("期待順位", f"{row.expected_rank:.1f}位")
    c3.metric("予想タイム(中央値)", fmt_time(row.p50_sec))

    if run.has("map_lineups"):
        st.subheader("最も確率の高いオーダー")
        m = table(run, "map_lineups", True).query("team == @team").sort_values("section")
        st.dataframe(pd.DataFrame({
            "区間": m.section.map(LEG_LABELS), "選手": m.name,
            "予測タイム": m.predicted_sec.map(fmt_time), "この区間の起用確率": m.probability,
        }), hide_index=True, use_container_width=True,
            column_config={"この区間の起用確率": PCT("この区間の起用確率", format="percent",
                                                 min_value=0, max_value=1)})

    p = table(run, "lineup_probabilities", True).query("team == @team")
    p = p.sort_values("start_probability", ascending=False)
    st.subheader("選手 × 区間の起用確率")
    show_all = st.toggle("出走確率5%未満の選手も表示", value=False)
    if not show_all:
        p = p[p.start_probability >= 0.05]
    order = p.name.tolist()
    long = p.melt(id_vars=["name", "start_probability"], value_vars=[f"leg_{s}" for s in SECTIONS],
                  var_name="leg", value_name="probability")
    long["区間"] = long.leg.str.replace("leg_", "").astype(int).map(LEG_LABELS)
    base = alt.Chart(long).encode(
        x=alt.X("区間:N", sort=list(LEG_LABELS.values()), title=None, axis=alt.Axis(orient="top", labelAngle=0)),
        y=alt.Y("name:N", sort=order, title=None))
    heat = base.mark_rect().encode(
        color=alt.Color("probability:Q", scale=alt.Scale(domain=[0, 1], range=["#f4f8fc", "#08306b"]),
                        title="起用確率", legend=alt.Legend(format="%")),
        tooltip=[alt.Tooltip("name", title="選手"), alt.Tooltip("区間"),
                 alt.Tooltip("probability", title="起用確率", format=".1%")])
    text = base.mark_text(fontSize=11).encode(
        text=alt.Text("probability:Q", format=".0%"),
        color=alt.condition(alt.datum.probability > 0.45, alt.value("white"), alt.value("#333")),
    ).transform_filter(alt.datum.probability >= 0.03)
    start = alt.Chart(p).mark_bar(color="#2c7a7b").encode(
        x=alt.X("start_probability:Q", title="出走確率", scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format="%", orient="top")),
        y=alt.Y("name:N", sort=order, title=None, axis=None),
        tooltip=[alt.Tooltip("name", title="選手"),
                 alt.Tooltip("start_probability", title="出走確率", format=".1%")])
    height = 26 * max(len(order), 1)
    st.altair_chart(alt.hconcat((heat + text).properties(width=520, height=height),
                                start.properties(width=140, height=height)),
                    use_container_width=False)
    st.caption("各マスは「その選手がその区間を走る確率」。行の合計が出走確率です。"
               "オーダー全体の分布から計算しているので、同じ選手が2区間を走る組み合わせは含みません。")


def predictions_for(runs, version) -> tuple[pd.DataFrame | None, Run | None]:
    for kind in ("model", "lineup"):
        run = pick(runs, version, kind)
        if run is not None and run.has("candidate_predictions"):
            return table(run, "candidate_predictions"), run
    return None, None


def page_players(runs, version):
    st.header("選手の区間別予測タイム")
    pred, run = predictions_for(runs, version)
    if pred is None:
        return missing("model", version)
    st.caption(f"{run.label}｜候補 {pred[['team', 'name']].drop_duplicates().shape[0]} 人 × 10区間")
    pred = pred.copy()
    pred["league_rank"] = pred.groupby("section").predicted_sec.rank(method="min").astype(int)
    tab_team, tab_leg = st.tabs(["大学ごと", "区間ランキング"])

    with tab_team:
        team = st.selectbox("大学", sorted(pred.team.unique()), key="players_team")
        t = pred[pred.team == team].copy()
        best = t.groupby(["name"]).league_rank.min().sort_values()
        t["区間"] = t.section.map(LEG_LABELS)
        t["time"] = t.predicted_sec.map(fmt_time)
        base = alt.Chart(t).encode(
            x=alt.X("区間:N", sort=list(LEG_LABELS.values()), title=None, axis=alt.Axis(orient="top", labelAngle=0)),
            y=alt.Y("name:N", sort=best.index.tolist(), title=None))
        heat = base.mark_rect().encode(
            color=alt.Color("league_rank:Q", title="全候補中の順位",
                            scale=alt.Scale(scheme="greens", reverse=True, type="log")),
            tooltip=[alt.Tooltip("name", title="選手"), alt.Tooltip("grade", title="学年"),
                     alt.Tooltip("区間"), alt.Tooltip("time", title="予測タイム"),
                     alt.Tooltip("league_rank", title="全候補中の順位")])
        text = base.mark_text(fontSize=10).encode(
            text="time:N",
            color=alt.condition(alt.datum.league_rank <= 30, alt.value("white"), alt.value("#333")))
        st.altair_chart((heat + text).properties(width=760, height=24 * len(best)),
                        use_container_width=False)
        st.caption("色が濃いほど、その区間で全候補の中でも速い予測。行は最も順位が高い区間の順。")

    with tab_leg:
        leg = st.select_slider("区間", options=SECTIONS, format_func=LEG_LABELS.get, value=2)
        top = st.slider("表示人数", 10, 100, 30, step=10)
        d = pred[pred.section == leg].nsmallest(top, "predicted_sec")
        view = pd.DataFrame({"順位": d.league_rank, "大学": d.team, "選手": d.name, "学年": d.grade,
                             "予測タイム": d.predicted_sec.map(fmt_time)})
        if "is_10000_estimated" in d:
            view["10000m"] = d.is_10000_estimated.map({True: "5000mから換算", False: "実測"})
        for col, label in (("aj_rel", "全日本(中央値比%)"), ("iz_rel", "出雲(中央値比%)")):
            if col in d:
                view[label] = d[col].round(1)
        st.dataframe(view, hide_index=True, use_container_width=True)
        st.caption("中央値比はその大会・区間の中央値より何%速かったか（マイナスほど速い）。")


def page_accuracy(runs, version):
    st.header("モデルの精度（過去大会での検証）")
    model_run, lineup_run = pick(runs, version, "model"), pick(runs, version, "lineup")
    if model_run is None and lineup_run is None:
        return missing("model", version)
    if model_run is not None:
        st.subheader("区間タイム予測")
        m = table(model_run, "metrics")
        piv = m.pivot(index="model", columns="period", values="mae_sec").round(1)
        piv = piv.rename(columns={"selection_2022_2025": "選択用 2022–25", "holdout_2026": "2026年",
                                  "all_2022_2026": "全期間 2022–26"})
        selected = model_run.summary.get("selected_model")
        st.caption(f"区間あたりの平均絶対誤差（秒）。採用モデル: {selected}")
        st.dataframe(piv, use_container_width=True)
        if model_run.has("metrics_by_year"):
            y = table(model_run, "metrics_by_year")
            st.altair_chart(alt.Chart(y).mark_line(point=True).encode(
                x=alt.X("year:O", title="年", axis=alt.Axis(labelAngle=0)), y=alt.Y("mae_sec:Q", title="MAE（秒）",
                                                       scale=alt.Scale(zero=False)),
                color=alt.Color("model:N", title="モデル"),
                tooltip=["model", "year", alt.Tooltip("mae_sec", format=".1f"), "n"],
            ).properties(height=280), use_container_width=True)
        if model_run.has("metrics_by_subset"):
            sub = table(model_run, "metrics_by_subset")
            sub = sub[sub.model.eq(selected)] if selected else sub
            names = {"all": "全体", "grade1": "1年生", "raw_pbs_missing": "10000m・ハーフ両方欠損",
                     "estimated_10000": "5000mから換算", "actual_10000": "実測10000m",
                     "has_road": "出雲・全日本あり", "no_road": "出雲・全日本なし"}
            sub = sub.assign(対象=sub.subset.map(names).fillna(sub.subset))
            st.dataframe(sub.pivot_table(index="対象", columns="period",
                                         values=["mae_sec", "bias_sec", "n"]).round(1),
                         use_container_width=True)
            st.caption("bias がプラス＝予測が実際より遅い。")
    if lineup_run is not None and lineup_run.has("validation_by_year"):
        st.subheader("区間配置（起用）予測")
        v = table(lineup_run, "validation_by_year")
        avg = v.groupby("model")[["runners_hit", "legs_hit", "mountain_hit", "nll",
                                  "team_mae_sec", "spearman"]].mean().round(2)
        avg.columns = ["出走10人の的中数", "区間まで一致", "5・6区一致", "負の対数尤度",
                       "チーム総合MAE(秒)", "順位相関"]
        st.caption(f"採用モデル: {lineup_run.summary.get('model', '?')}（L0=タイム最小化の最適配置）")
        st.dataframe(avg, use_container_width=True, column_config={
            "負の対数尤度": st.column_config.NumberColumn(help="実際のオーダーに付けた確率の低さ。小さいほど良い。L0は確率を出さないので空欄")})
        metric = st.radio("年別の推移", ["legs_hit", "runners_hit", "nll"], horizontal=True,
                          format_func={"legs_hit": "区間一致数", "runners_hit": "出走者的中数",
                                       "nll": "負の対数尤度"}.get)
        st.altair_chart(alt.Chart(v.dropna(subset=[metric])).mark_line(point=True).encode(
            x=alt.X("year:O", title="年", axis=alt.Axis(labelAngle=0)), y=alt.Y(f"{metric}:Q", title=None,
                                                  scale=alt.Scale(zero=False)),
            color=alt.Color("model:N", title="モデル")).properties(height=260),
            use_container_width=True)
        if lineup_run.has("time_validation"):
            st.subheader("タイム補正の効果（同区間の過去誤差・大学ごとのクセ）")
            tv = table(lineup_run, "time_validation")
            names = {"base": "補正なし", "individual": "個人の同区間補正のみ",
                     "individual_team": "個人＋大学の補正"}
            tv["補正"] = tv.variant.map(names).fillna(tv.variant)
            st.dataframe(tv.pivot_table(index="補正", columns="year",
                                        values=["centered_team_mae", "spearman"]).round(2),
                         use_container_width=True)
            st.caption("centered_team_mae: 年ごとの全体のズレを除いたチーム総合タイムの誤差（秒）。"
                       "spearman: チーム順位の相関。")
        if lineup_run.has("coefficients"):
            c = table(lineup_run, "coefficients", True)
            c["feature"] = c.feature.map(feature_label)
            st.altair_chart(alt.Chart(c).mark_bar().encode(
                x=alt.X("beta:Q", title="係数（大きいほど起用されやすい）"),
                y=alt.Y("feature:N", sort=None, title=None, axis=alt.Axis(labelOverlap=False, labelLimit=240)),
                color=alt.condition(alt.datum.beta > 0, alt.value("#2c7a7b"), alt.value("#c0392b")),
                tooltip=["feature", alt.Tooltip("beta", format=".2f")],
            ).properties(height=26 * len(c), title="監督の起用傾向（学習した係数）"),
                use_container_width=True)


def page_compare(runs):
    st.header("バージョン比較")
    kind = st.radio("比較対象", ["lineup", "model"], horizontal=True, format_func=KIND_LABELS.get)
    versions = [r.version for r in runs if r.kind == kind]
    if len(versions) < 2:
        st.info(f"「{KIND_LABELS[kind]}」の出力が2バージョン以上ありません（現在: {', '.join(versions) or 'なし'}）。")
        return
    c1, c2 = st.columns(2)
    a = c1.selectbox("比較元", versions, index=len(versions) - 2)
    b = c2.selectbox("比較先", versions, index=len(versions) - 1)
    ra, rb = pick(runs, a, kind), pick(runs, b, kind)
    if kind == "lineup":
        fa, fb = table(ra, "team_forecast", True), table(rb, "team_forecast", True)
        d = fa[["team", "win_probability", "expected_rank"]].merge(
            fb[["team", "win_probability", "expected_rank"]], on="team", suffixes=("_a", "_b"))
        d["diff"] = d.win_probability_b - d.win_probability_a
        order = d.sort_values("win_probability_b", ascending=False).team.tolist()
        long = d.melt(id_vars="team", value_vars=["win_probability_a", "win_probability_b"],
                      var_name="版", value_name="p")
        long["版"] = long["版"].map({"win_probability_a": a, "win_probability_b": b})
        rule = alt.Chart(d).mark_rule(color="#bbb").encode(
            y=alt.Y("team:N", sort=order, title=None), x="win_probability_a:Q", x2="win_probability_b:Q")
        dots = alt.Chart(long).mark_circle(size=90).encode(
            y=alt.Y("team:N", sort=order, title=None),
            x=alt.X("p:Q", title="総合優勝確率", axis=alt.Axis(format="%")),
            color=alt.Color("版:N", scale=alt.Scale(domain=[a, b], range=["#9aa5b1", "#c0392b"])),
            tooltip=["team", "版", alt.Tooltip("p", format=".1%")])
        st.altair_chart((rule + dots).properties(height=24 * len(order)), use_container_width=True)
        st.dataframe(pd.DataFrame({
            "大学": d.team, f"優勝 {a}": d.win_probability_a, f"優勝 {b}": d.win_probability_b,
            "差(ポイント)": (d["diff"] * 100).round(1),
            f"期待順位 {a}": d.expected_rank_a.round(1), f"期待順位 {b}": d.expected_rank_b.round(1),
        }).sort_values(f"優勝 {b}", ascending=False), hide_index=True, use_container_width=True,
            column_config={f"優勝 {a}": PCT(format="percent", min_value=0, max_value=1),
                           f"優勝 {b}": PCT(format="percent", min_value=0, max_value=1)})
    else:
        ma, mb = table(ra, "metrics"), table(rb, "metrics")
        m = ma.merge(mb, on=["model", "period"], suffixes=("_a", "_b"))
        periods = {"all_2022_2026": "全期間", "holdout_2026": "2026年"}
        view = pd.DataFrame({"モデル": sorted(m.model.unique())}).set_index("モデル")
        for key, label in periods.items():
            part = m[m.period == key].set_index("model")
            view[f"{label} {a}"] = part.mae_sec_a.round(1)
            view[f"{label} {b}"] = part.mae_sec_b.round(1)
            view[f"{label} 差"] = (part.mae_sec_b - part.mae_sec_a).round(1)
        st.caption("区間あたりの平均絶対誤差（秒）。差がマイナスなら比較先の方が正確。")
        st.dataframe(view, use_container_width=True)
    st.subheader("選手の予測タイムを比べる")
    pa, _ = predictions_for(runs, a)
    pb, _ = predictions_for(runs, b)
    if pa is None or pb is None:
        st.info("どちらかのバージョンに選手別の予測がありません。")
        return
    team = st.selectbox("大学", sorted(set(pa.team) & set(pb.team)), key="cmp_team")
    names = sorted(set(pa[pa.team == team].name) & set(pb[pb.team == team].name))
    name = st.selectbox("選手", names)
    wa = candidate_matrix(pa[(pa.team == team) & (pa.name == name)])
    wb = candidate_matrix(pb[(pb.team == team) & (pb.name == name)])
    rows = []
    for s in SECTIONS:
        va, vb = wa[s].iloc[0], wb[s].iloc[0]
        rows.append({"区間": LEG_LABELS[s], a: fmt_time(va), b: fmt_time(vb), "差": fmt_delta(vb - va)})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)


# ----------------------------------------------------------------------- main

def main() -> None:
    st.set_page_config(page_title="箱根駅伝2027 予測ダッシュボード", page_icon="🏃", layout="wide")
    st.sidebar.title("箱根駅伝2027")
    root = runs_root()
    if not root.exists():
        st.error(f"出力フォルダが見つかりません: {root}")
        st.stop()
    runs = discover_runs(root)
    if not runs:
        st.warning("summary.json を含む出力が見つかりません。まず hakone_model / hakone_lineup を実行してください。")
        st.stop()
    versions = list(dict.fromkeys(r.version for r in runs))
    version = st.sidebar.selectbox("バージョン", versions, index=len(versions) - 1)
    have = [KIND_LABELS[r.kind] for r in runs if r.version == version]
    st.sidebar.caption("この版の出力: " + "、".join(have))
    lineup = pick(runs, version, "lineup")
    VARIANT["value"] = ""
    if lineup is not None and len(lineup.variants()) > 1:
        chosen = lineup.summary.get("model", "採用モデル")
        VARIANT["value"] = st.sidebar.selectbox(
            "起用モデル", lineup.variants(),
            format_func=lambda v: f"{chosen}（採用）" if v == "" else v,
            help="同じ版で保存された別の起用モデルのシミュレーションに切り替えます")
    pages = {
        "総合予想": lambda: page_forecast(runs, version),
        "チーム別オーダー": lambda: page_lineup(runs, version),
        "選手の予測タイム": lambda: page_players(runs, version),
        "モデルの精度": lambda: page_accuracy(runs, version),
        "バージョン比較": lambda: page_compare(runs),
    }
    choice = st.sidebar.radio("画面", list(pages), label_visibility="collapsed")
    pages[choice]()
    with st.sidebar.expander("出力の置き方"):
        st.markdown("`--output outputs/runs/<版>/models` と `--output outputs/runs/<版>/lineup` "
                    "で実行すると、版ごとに自動で読み込みます。")


main()
