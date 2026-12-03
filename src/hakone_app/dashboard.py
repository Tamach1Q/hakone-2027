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
    KIND_LABELS, Run, discover_runs, fmt_delta, fmt_time,
)

from hakone_app.view_data import (  # noqa: E402
    input_match, player_forecast, variant_has, variant_path, weighted_validation,
)

SECTIONS = list(range(1, 11))
LEG_LABELS = {s: f"{s}区" for s in SECTIONS}
PCT = st.column_config.ProgressColumn


# ---------------------------------------------------------------- data access

@st.cache_data(show_spinner=False)
def _read(path: str, mtime: float) -> pd.DataFrame:
    return pd.read_csv(path)


def table(run: Run, name: str, variant: str = "") -> pd.DataFrame:
    path = variant_path(run, name, variant)
    return _read(str(path), path.stat().st_mtime).copy()


def variant_label(run, variant):
    return variant or f"{run.summary.get('model', '採用モデル')}（採用）"


def variant_selector(run, label, key):
    if run.kind != "lineup":
        return ""
    return st.selectbox(label, run.variants(), key=key,
                        format_func=lambda v: variant_label(run, v))


def run_context(run, variant=""):
    meta = run.summary
    n = meta.get("simulations")
    count = f"{n:,}" if isinstance(n, int) else "不明"
    st.caption(f"{run.version}  /  {variant_label(run, variant)}  /  {count} 試行"
               f"  /  候補 {meta.get('candidate_count', '不明')} 人"
               f"  /  データ基準日: {meta.get('data_as_of') or '未記録'}")
    st.info("正式登録前の候補に基づく暫定予測。全校完走を仮定したモデル上の推定確率です。"
            "故障・棄権・当日変更は未反映。0%は試行中に発生しなかったことを示します。")
    with st.expander("実験設定・データの出典"):
        st.write(f"出力先: {run.path}")
        st.json({k: meta[k] for k in ("model", "seed", "simulations", "annual_correction_sec",
                                     "inputs_sha256", "limitations", "excluded_groups") if k in meta})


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
                  "izumo_form": "出雲の走り", "all_japan_form": "全日本の走り",
                  "same_leg_time_advantage": "同一区間の過去好走による補正"}


def feature_label(name: str) -> str:
    if name.startswith("ability_leg_"):
        return f"走力 × {name.rsplit('_', 1)[1]}区"
    return FEATURE_LABELS.get(name, name)


def team_order(forecast: pd.DataFrame) -> list[str]:
    return forecast.sort_values("expected_rank").team.tolist()


# ---------------------------------------------------------------------- pages

def page_forecast(runs, version, variant):
    st.header("総合予想")
    run = pick(runs, version, "lineup")
    if run is None:
        return missing("lineup", version)
    f = table(run, "team_forecast", variant).sort_values("expected_rank").reset_index(drop=True)
    run_context(run, variant)
    st.subheader("優勝候補 TOP 3")
    for col, (_, r) in zip(st.columns(3), f.nlargest(3, "win_probability").iterrows()):
        with col:
            with st.container(border=True):
                st.metric(r.team, f"{r.win_probability:.2%}")
                st.caption(f"総合優勝確率 · 期待順位 {r.expected_rank:.2f}位")
                st.caption(f"シード確率 {r.seed_probability:.1%}")

    tab_prob, tab_rank, tab_time, tab_table = st.tabs(
        ["優勝・シード確率", "順位分布", "総合タイム", "全大学一覧・CSV"])
    with tab_prob:
        metrics = {"win_probability": "総合優勝", "first_day_win_probability": "往路優勝",
                   "second_day_win_probability": "復路優勝", "seed_probability": "シード権"}
        metric = st.radio("表示指標", list(metrics), format_func=metrics.get, horizontal=True)
        chart = alt.Chart(f).mark_bar(cornerRadiusEnd=3, color="#276678").encode(
            x=alt.X(f"{metric}:Q", title=metrics[metric] + "確率",
                    axis=alt.Axis(format="%"), scale=alt.Scale(zero=True)),
            y=alt.Y("team:N", sort="-x", title=None),
            tooltip=[alt.Tooltip("team", title="大学"),
                     alt.Tooltip("win_probability", title="優勝", format=".3%"),
                     alt.Tooltip("first_day_win_probability", title="往路優勝", format=".3%"),
                     alt.Tooltip("second_day_win_probability", title="復路優勝", format=".3%"),
                     alt.Tooltip("seed_probability", title="シード権", format=".2%")],
        ).properties(height=25 * len(f))
        st.altair_chart(chart, use_container_width=True)
        st.caption("選択した指標の降順。各バーにカーソルを合わせると詳細な確率が表示されます。")

    with tab_rank:
        if variant_has(run, "rank_distribution", variant):
            d = table(run, "rank_distribution", variant)
            order = team_order(f)
            base = alt.Chart(d).encode(
                x=alt.X("rank:O", title="総合順位", sort=list(range(1, len(f) + 1)),
                        axis=alt.Axis(labelAngle=0)),
                y=alt.Y("team:N", sort=order, title=None))
            heat = base.mark_rect().encode(
                color=alt.Color("probability:Q", title="確率",
                                scale=alt.Scale(scheme="blues", domain=[0, 1], type="sqrt"),
                                legend=alt.Legend(format="%")),
                tooltip=[alt.Tooltip("team", title="大学"), alt.Tooltip("rank", title="順位"),
                         alt.Tooltip("probability", title="確率", format=".3%")])
            text = base.mark_text(fontSize=10).encode(
                text=alt.Text("probability:Q", format=".0%"),
                color=alt.condition(alt.datum.probability > 0.40, alt.value("white"), alt.value("#333")),
            ).transform_filter(alt.datum.probability >= 0.05)
            st.altair_chart((heat + text).properties(height=25 * len(order)), use_container_width=True)
            st.caption("期待順位順。1〜10位の合計がシード確率。色は平方根尺度、5%未満もツールチップで確認できます。")
        else:
            st.info("この実験では順位分布が保存されていません。")

    with tab_time:
        st.subheader("総合タイムの90%予測区間")
        times = f.assign(p5_min=f.p5_sec / 60, p50_min=f.p50_sec / 60, p95_min=f.p95_sec / 60,
                         p5_time=f.p5_sec.map(fmt_time), p50_time=f.p50_sec.map(fmt_time),
                         p95_time=f.p95_sec.map(fmt_time))
        order = times.sort_values("p50_sec").team.tolist()
        axis = alt.Chart(times).encode(y=alt.Y("team:N", sort=order, title=None))
        tooltip = [alt.Tooltip("team", title="大学"), alt.Tooltip("p5_time:N", title="5%"),
                   alt.Tooltip("p50_time:N", title="中央値"), alt.Tooltip("p95_time:N", title="95%")]
        interval = axis.mark_rule(strokeWidth=5, color="#8fb3bc").encode(
            x=alt.X("p5_min:Q", title="総合タイム（分）", scale=alt.Scale(zero=False)),
            x2="p95_min:Q", tooltip=tooltip)
        midpoint = axis.mark_circle(size=65, color="#153d54").encode(
            x="p50_min:Q", tooltip=tooltip)
        st.altair_chart((interval + midpoint).properties(height=25 * len(f)), use_container_width=True)
        st.caption("線は5〜95パーセンタイル、点は中央値。モデル上の予測区間であり、確率推定値の信頼区間ではありません。")

    with tab_table:
        view = pd.DataFrame({
            "大学": f.team,
            "優勝": f.win_probability, "往路優勝": f.first_day_win_probability,
            "復路優勝": f.second_day_win_probability, "シード権(10位以内)": f.seed_probability,
            "期待順位": f.expected_rank.round(2),
            "平均タイム": f.mean_sec.map(fmt_time),
            "予想タイム(中央値)": f.p50_sec.map(fmt_time),
            "90%の範囲": f.p5_sec.map(fmt_time) + " 〜 " + f.p95_sec.map(fmt_time),
        })
        st.dataframe(view, hide_index=True, use_container_width=True,
                     height=min(760, 37 * len(view) + 39), column_config={
                         key: PCT(key, format="percent", min_value=0, max_value=1)
                         for key in ["優勝", "往路優勝", "復路優勝", "シード権(10位以内)"]})
        st.caption("初期表示は期待順位順。列見出しから並べ替えられます。")
        st.download_button("総合予想 CSV を保存", f.to_csv(index=False).encode("utf-8-sig"),
                           file_name="team_forecast.csv", mime="text/csv")



def page_lineup(runs, version, variant):
    st.header("チーム別オーダー予想")
    run = pick(runs, version, "lineup")
    if run is None:
        return missing("lineup", version)
    f = table(run, "team_forecast", variant)
    run_context(run, variant)
    team = st.selectbox("大学", team_order(f), key="team_detail")
    row = f.set_index("team").loc[team]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("優勝確率", f"{row.win_probability:.2%}")
    c2.metric("シード確率", f"{row.seed_probability:.1%}")
    c3.metric("期待順位", f"{row.expected_rank:.1f}位")
    c4.metric("総合中央値", fmt_time(row.p50_sec))
    if variant_has(run, "rank_distribution", variant):
        d = table(run, "rank_distribution", variant).query("team == @team")
        st.altair_chart(alt.Chart(d).mark_bar(color="#276678").encode(
            x=alt.X("rank:O", title="総合順位", sort=list(range(1, len(f) + 1))),
            y=alt.Y("probability:Q", title="確率", axis=alt.Axis(format="%")),
            tooltip=["rank", alt.Tooltip("probability", format=".2%")]
        ).properties(height=165), use_container_width=True)

    if variant_has(run, "map_lineups", variant):
        st.subheader("最も確率の高いオーダー")
        m = table(run, "map_lineups", variant).query("team == @team").sort_values("section")
        st.dataframe(pd.DataFrame({
            "区間": m.section.map(LEG_LABELS), "選手": m.name,
            "予測タイム": m.predicted_sec.map(fmt_time), "この区間の起用確率": m.probability,
        }), hide_index=True, use_container_width=True,
            column_config={"この区間の起用確率": PCT("この区間の起用確率", format="percent",
                                                 min_value=0, max_value=1)})

    st.caption("最頻オーダーは全体の効用が最大の合法な配置です。個々の区間の最頻選手を並べたものではありません。")
    if not variant_has(run, "lineup_probabilities", variant):
        st.warning("この起用モデルの選手別確率は保存されていません。")
        return
    p = table(run, "lineup_probabilities", variant).query("team == @team")
    p = p.sort_values("start_probability", ascending=False)
    st.subheader("選手 × 区間の起用確率")
    show_all = st.toggle("出走確率5%未満の選手も表示", value=False)
    if not show_all:
        p = p[p.start_probability >= 0.05]
    if p.empty:
        st.info("表示条件に一致する選手がいません。")
        return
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
    height = 26 * max(len(order), 1)
    st.altair_chart((heat + text).properties(height=height), use_container_width=True)
    st.dataframe(p[["name", "start_probability"]].rename(
        columns={"name": "選手", "start_probability": "出走確率"}),
        hide_index=True, use_container_width=True,
        column_config={"出走確率": PCT(format="percent", min_value=0, max_value=1)})
    st.caption("各マスは「その選手がその区間を走る確率」。行の合計が出走確率です。"
               "オーダー全体の分布から計算しているので、同じ選手が2区間を走る組み合わせは含みません。")


def predictions_for(runs, version, source=None):
    for kind in ([source] if source else ["lineup", "model"]):
        run = pick(runs, version, kind)
        if run is not None:
            data, stage = player_forecast(run)
            if data is not None:
                return data, run, stage
    return None, None, None


def page_players(runs, version):
    st.header("選手の区間別予測タイム")
    sources = [kind for kind in ("lineup", "model") if pick(runs, version, kind)]
    source = st.radio("タイムの種類", sources, horizontal=True, format_func=KIND_LABELS.get)
    pred, run, stage = predictions_for(runs, version, source)
    if pred is None:
        return missing(source, version)
    st.caption(f"{run.label}｜{stage}｜候補 {pred[['team', 'name']].drop_duplicates().shape[0]} 人 × 10区間")
    st.caption("全候補の区間予測値を比較しています。起用確率や実際の区間順位を示すものではありません。")
    pred = pred.copy()
    pred["league_rank"] = pred.groupby("section").predicted_sec.rank(method="min").astype("Int64")
    tab_team, tab_leg, tab_player = st.tabs(["大学ごと", "区間ランキング", "選手の補正内訳"])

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
        st.altair_chart((heat + text).properties(height=24 * len(best)),
                        use_container_width=True)
        st.caption("色が濃いほど、その区間で全候補の中でも速い予測。行は最も順位が高い区間の順。")

    with tab_leg:
        leg = st.select_slider("区間", options=SECTIONS, format_func=LEG_LABELS.get, value=2)
        top = st.slider("表示人数", 10, 100, 30, step=10)
        d = pred[pred.section == leg].nsmallest(top, "predicted_sec")
        view = pd.DataFrame({"順位": d.league_rank, "大学": d.team, "選手": d.name, "学年": d.grade,
                             "予測タイム": d.predicted_sec.map(fmt_time)})
        if "is_10000_estimated" in d:
            view["10000m"] = d.is_10000_estimated.map({True: "5000mから換算", False: "換算なし"})
            if "pb_10000_sec" in d:
                view.loc[d.pb_10000_sec.isna() & ~d.is_10000_estimated.fillna(False), "10000m"] = "欠損"
        for col, label in (("aj_rel", "全日本(中央値比%)"), ("iz_rel", "出雲(中央値比%)")):
            if col in d:
                view[label] = d[col].round(1)
        st.dataframe(view, hide_index=True, use_container_width=True)
        if "aj_rel" in d or "iz_rel" in d:
            st.caption("中央値比は大会・区間の中央値に対するタイム差（マイナスほど速い）。")
    with tab_player:
        team = st.selectbox("大学", sorted(pred.team.unique()), key="detail_team")
        subset = pred[pred.team == team]
        name = st.selectbox("選手", sorted(subset.name.unique()), key="detail_runner")
        d = subset[subset.name == name].sort_values("section")
        view = pd.DataFrame({"区間": d.section.map(LEG_LABELS), "予測": d.predicted_sec.map(fmt_time)})
        for key, title in [("base_sec", "基礎タイム"), ("individual_sec", "同区間補正"),
                           ("team_sec", "大学補正"), ("annual_sec", "年次補正")]:
            if key in d:
                view[title] = d[key].map(fmt_time if key == "base_sec" else fmt_delta)
        st.dataframe(view, hide_index=True, use_container_width=True)
        st.caption("補正量はマイナスほど速くなる方向です。保存されていない内訳は表示しません。")


def page_accuracy(runs, version, variant):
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
        avg = weighted_validation(v, ["runners_hit", "legs_hit", "mountain_hit", "nll",
                                      "team_mae_sec", "spearman"]).round(2)
        avg.columns = ["出走10人の的中数", "区間まで一致", "5・6区一致", "負の対数尤度",
                       "チーム総合MAE(秒)", "順位相関"]
        st.caption(f"採用モデル: {lineup_run.summary.get('model', '?')}｜チーム年数で加重平均"
                   "（順位相関は各年の相関の加重平均）。L0=タイム最小化。")
        st.warning("過去大会の年度順検証ですが、2023〜26年を改良・選定にも利用しています。"
                   "独立した最終テストや優勝確率の校正結果ではありません。")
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
                       "spearman: チーム順位の相関。実際のオーダーが既知の条件付き評価です。")
        if variant_has(lineup_run, "coefficients", variant):
            c = table(lineup_run, "coefficients", variant)
            c["feature"] = c.feature.map(feature_label)
            st.altair_chart(alt.Chart(c).mark_bar().encode(
                x=alt.X("beta:Q", title="係数（大きいほど起用されやすい）"),
                y=alt.Y("feature:N", sort=c.feature.tolist(), title=None, axis=alt.Axis(labelOverlap=False, labelLimit=240)),
                color=alt.condition(alt.datum.beta > 0, alt.value("#2c7a7b"), alt.value("#c0392b")),
                tooltip=["feature", alt.Tooltip("beta", format=".2f")],
            ).properties(height=26 * len(c), title="監督の起用傾向（学習した係数）"),
                use_container_width=True)
            st.caption("効用係数は特徴量の尺度に依存する条件付きの関連性です。監督の意図や因果関係を証明しません。")


def page_compare(runs):
    st.header("バージョン・起用モデル比較")
    kind = st.radio("比較対象", ["lineup", "model"], horizontal=True, format_func=KIND_LABELS.get)
    versions = list(dict.fromkeys(r.version for r in runs if r.kind == kind))
    if not versions or (len(versions) < 2 and not any(
        len(r.variants()) > 1 for r in runs if r.kind == kind
    )):
        st.info(f"「{KIND_LABELS[kind]}」の出力が2バージョン以上ありません（現在: {', '.join(versions) or 'なし'}）。")
        return
    c1, c2 = st.columns(2)
    a = c1.selectbox("比較元", versions, index=max(0, len(versions) - 2))
    b = c2.selectbox("比較先", versions, index=len(versions) - 1)
    ra, rb = pick(runs, a, kind), pick(runs, b, kind)
    av, bv = "", ""
    if kind == "lineup":
        av = variant_selector(ra, "比較元の起用モデル", "compare_a_variant")
        bv = variant_selector(rb, "比較先の起用モデル", "compare_b_variant")
    if ra.path == rb.path and av == bv:
        st.info("異なるバージョンまたは起用モデルを選択してください。")
        return
    matched = input_match(ra, rb)
    if matched is False:
        st.warning("入力ハッシュが異なります。モデル変更とデータ変更の両方が差に含まれます。")
    elif matched is None:
        st.caption("入力ハッシュが不足しているため、同一入力か確認できません。")
    else:
        st.caption("入力ファイルのハッシュは一致しています。")
    a = "A · " + a + (f" / {variant_label(ra, av)}" if kind == "lineup" else "")
    b = "B · " + b + (f" / {variant_label(rb, bv)}" if kind == "lineup" else "")
    if kind == "lineup":
        fa, fb = table(ra, "team_forecast", av), table(rb, "team_forecast", bv)
        if set(fa.team) != set(fb.team):
            st.warning("出場校が異なるため、確率の差は出場校の変更も含みます。共通の大学のみ表示します。")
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
    if ra.path == rb.path and kind == "lineup":
        st.caption("同じ版の起用モデル間では選手のタイム予測は共通です。")
        return
    st.subheader("選手の予測タイムを比べる")
    pa, stage_a = player_forecast(ra)
    pb, stage_b = player_forecast(rb)
    if pa is None or pb is None:
        st.info("どちらかのバージョンに選手別の予測がありません。")
        return
    st.caption(f"{a}: {stage_a} / {b}: {stage_b}")
    common = sorted(set(pa.team) & set(pb.team))
    if not common:
        st.info("共通の大学がありません。")
        return
    team = st.selectbox("大学", common, key="cmp_team")
    names = sorted(set(pa[pa.team == team].name) & set(pb[pb.team == team].name))
    if not names:
        st.info("共通の選手がいません。")
        return
    name = st.selectbox("選手", names)
    wa = pa[(pa.team == team) & (pa.name == name)][["section", "predicted_sec"]]
    wb = pb[(pb.team == team) & (pb.name == name)][["section", "predicted_sec"]]
    m = wa.merge(wb, on="section", how="outer", suffixes=("_a", "_b"), validate="one_to_one").sort_values("section")
    st.dataframe(pd.DataFrame({"区間": m.section.map(LEG_LABELS),
        a: m.predicted_sec_a.map(fmt_time), b: m.predicted_sec_b.map(fmt_time),
        "差": (m.predicted_sec_b - m.predicted_sec_a).map(fmt_delta)}),
        hide_index=True, use_container_width=True)


# ----------------------------------------------------------------------- main

def main() -> None:
    st.set_page_config(page_title="箱根駅伝2027 予測ダッシュボード", page_icon="🏃", layout="wide")
    st.sidebar.title("箱根駅伝 2027")
    st.title("箱根駅伝2027を20万回開催してみた")
    st.caption("HAKONE 2027 / RACE FORECAST — データに基づく確率的なレース予測")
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
    choice = st.sidebar.radio("画面", ["総合予想", "チーム別オーダー", "選手の予測タイム",
                                      "モデルの精度", "バージョン比較"])
    variant = ""
    if choice in ("総合予想", "チーム別オーダー", "モデルの精度") and lineup is not None and len(lineup.variants()) > 1:
        variant = st.sidebar.selectbox(
            "起用モデル", lineup.variants(), key=f"variant_{version}",
            format_func=lambda v: variant_label(lineup, v),
            help="同じ版で保存された別の起用モデルの結果に切り替えます")
    pages = {
        "総合予想": lambda: page_forecast(runs, version, variant),
        "チーム別オーダー": lambda: page_lineup(runs, version, variant),
        "選手の予測タイム": lambda: page_players(runs, version),
        "モデルの精度": lambda: page_accuracy(runs, version, variant),
        "バージョン比較": lambda: page_compare(runs),
    }
    try:
        pages[choice]()
    except (OSError, ValueError, KeyError, pd.errors.ParserError) as exc:
        st.error("出力ファイルの不足・形式の不一致があります。別の実験結果を選択するか、出力を再生成してください。")
        with st.expander("詳細"):
            st.code(str(exc))
    with st.sidebar.expander("出力の置き方"):
        st.markdown("`--output outputs/runs/<版>/models` と `--output outputs/runs/<版>/lineup` "
                    "で実行すると、版ごとに自動で読み込みます。")


main()
