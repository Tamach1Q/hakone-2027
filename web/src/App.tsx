import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Accuracy } from "./components/Accuracy";
import { Explorer } from "./components/Explorer";
import { ProbabilityChart } from "./components/ProbabilityChart";
import { RankHeatmap } from "./components/RankHeatmap";
import { TeamDetail } from "./components/TeamDetail";
import { TeamTable } from "./components/TeamTable";
import { TimeRangeChart } from "./components/TimeRangeChart";
import { fmtTime, num, pct } from "./lib/format";
import type { Forecast } from "./types";

const REPO_URL = "https://github.com/Tamach1Q/hakone-2027";

const NAV = [
  { id: "probability", label: "優勝確率" },
  { id: "explore", label: "動かしてみる" },
  { id: "ranks", label: "順位分布" },
  { id: "time", label: "総合タイム" },
  { id: "team", label: "大学別" },
  { id: "table", label: "一覧" },
  { id: "accuracy", label: "精度" },
  { id: "method", label: "仕組み" },
];

export default function App() {
  const [data, setData] = useState<Forecast | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [team, setTeam] = useState(() => new URLSearchParams(location.search).get("team") ?? "");

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}data/forecast.json`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<Forecast>;
      })
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, []);

  // The sections render only after the data arrives, so the browser's own jump to #hash misses them.
  useEffect(() => {
    if (!data || !location.hash) return;
    const id = decodeURIComponent(location.hash.slice(1));
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView());
  }, [data]);

  const selectTeam = useCallback((name: string, scroll = false) => {
    setTeam(name);
    const url = new URL(location.href);
    url.searchParams.set("team", name);
    history.replaceState(null, "", url);
    if (scroll) document.getElementById("team")?.scrollIntoView({ behavior: "smooth" });
  }, []);

  if (error) {
    return (
      <Centered>
        <p className="font-semibold">予測データを読み込めませんでした</p>
        <p className="mt-1 text-sm text-ink-2">{error}</p>
      </Centered>
    );
  }
  if (!data) {
    return (
      <Centered>
        <p className="text-sm text-ink-2">読み込み中…</p>
      </Centered>
    );
  }

  const { run, teams } = data;
  const top = [...teams].sort((a, b) => b.win - a.win).slice(0, 3);
  const sims = run.simulations ?? 0;

  return (
    <div className="min-h-screen bg-plane text-ink">
      <header className="relative overflow-hidden bg-hero text-white">
        <Mountains />
        <div className="relative mx-auto max-w-5xl px-4 pt-10 pb-12 sm:px-6 sm:pt-16 sm:pb-16">
          <p className="text-sm font-medium tracking-wide text-white/70">第103回 箱根駅伝 予想 ・ 2027年1月2日〜3日</p>
          <h1 className="mt-3 text-3xl leading-tight font-bold tracking-tight sm:text-5xl">
            箱根駅伝2027を
            <br className="sm:hidden" />
            {sims ? `${num(sims / 10000)}万回` : "何度も"}開催してみた
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-relaxed text-white/85 sm:text-lg">
            過去の記録から各選手の区間タイムを予測し、監督が組みそうなオーダーを確率で再現。
            {teams.length}校が{num(sims)}回レースをしたら、どこが何回勝つのかを数えました。
          </p>

          <ol className="mt-8 grid gap-3 sm:grid-cols-3">
            {top.map((d, i) => (
              <li key={d.team}>
                <button
                  type="button"
                  onClick={() => selectTeam(d.team, true)}
                  className="w-full rounded-2xl bg-white/10 p-4 text-left ring-1 ring-white/15 backdrop-blur transition hover:bg-white/15"
                >
                  <span className="text-xs text-white/70">優勝確率 {i + 1}位</span>
                  <span className="mt-1 block text-lg font-semibold">{d.team}</span>
                  <span className="mt-1 block text-4xl font-bold tracking-tight">{pct(d.win)}</span>
                  <span className="mt-1 block text-xs text-white/70">
                    期待順位 {num(d.expected_rank, 1)}位 ・ シード {pct(d.seed, 0)}
                  </span>
                </button>
              </li>
            ))}
          </ol>

          <p className="mt-6 text-xs leading-relaxed text-white/60">
            正式エントリー前の候補{run.candidate_count ? ` ${num(run.candidate_count)}人` : ""}をもとにした暫定予測です。
            全校が完走する前提で、故障や当日のメンバー変更は反映していません。
            {run.data_as_of ? ` データ基準日 ${run.data_as_of}。` : ""}
          </p>
        </div>
      </header>

      <nav className="sticky top-0 z-30 border-b border-line bg-surface/90 backdrop-blur" aria-label="ページ内">
        <ul className="mx-auto flex max-w-5xl gap-1 overflow-x-auto px-3 py-2 text-sm sm:px-5">
          {NAV.map((n) => (
            <li key={n.id}>
              <a href={`#${n.id}`} className="block rounded-lg px-3 py-1.5 whitespace-nowrap text-ink-2 hover:bg-plane hover:text-ink">
                {n.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>

      <main className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6 sm:py-12">
        <Section id="probability" kicker="01" title="優勝するのはどこか">
          <ProbabilityChart teams={teams} />
        </Section>

        {data.explorer && (
          <Section
            id="explore"
            kicker="02"
            title="自分で動かしてみる"
            lead="「この大学がもう少し速かったら？」「往路を制した世界線では？」——シミュレーション結果をその場で数え直します。2校の直接対決もここで比べられます。"
          >
            <Explorer meta={data.explorer} simulations={sims} />
          </Section>
        )}

        <Section
          id="ranks"
          kicker="03"
          title="何位になりやすいか"
          lead="1行が1校。横に見ると、その大学が各順位になった割合です。色が濃いほど起こりやすい順位で、上から期待順位の順に並んでいます。"
        >
          <RankHeatmap teams={teams} />
        </Section>

        <Section
          id="time"
          kicker="04"
          title="総合タイムの予想"
          lead="同じオーダーでも当日の調子やコンディションでタイムはぶれます。点が20万回の真ん中、帯が上下5%を除いた範囲です。"
        >
          <TimeRangeChart teams={teams} />
        </Section>

        <Section id="team" kicker="05" title="大学別に見る">
          <TeamDetail teams={teams} selected={team} onSelect={(name) => selectTeam(name)} />
        </Section>

        <Section id="table" kicker="06" title="全大学の一覧" lead="列の見出しをタップすると並べ替えられます。大学名を押すと詳細に移動します。">
          <TeamTable teams={teams} onSelect={(name) => selectTeam(name, true)} />
        </Section>

        <Section
          id="accuracy"
          kicker="07"
          title="このモデルはどれくらい当たるのか"
          lead="2023〜2026年の箱根を、その年より前のデータだけで予想し、実際のオーダーと答え合わせしました。比較相手は「予測タイムが速い順に区間を埋めるだけ」の方法です。"
        >
          <Accuracy rows={data.validation} model={run.model} baseline={data.baseline_model} />
          <p className="mt-4 text-xs leading-relaxed text-ink-2">
            モデルの設計を決める際にもこの4年間の結果を参照しているため、まったく新しいデータでの精度より楽観的な可能性があります。
          </p>
        </Section>

        <Section id="method" kicker="08" title="仕組み">
          <ol className="grid gap-3 sm:grid-cols-3">
            {[
              {
                step: "区間タイムを予測",
                body: "箱根・出雲・全日本・予選会の公開記録と自己ベストから、全候補選手が1〜10区それぞれを走った場合のタイムを機械学習（CatBoost）で予測します。",
              },
              {
                step: "オーダーを確率で再現",
                body: "走力・学年・箱根経験・同じ区間や山区間の経験から「誰をどの区間に置くか」を確率モデルで表し、全組み合わせを動的計画法で厳密に計算します。",
              },
              {
                step: `${sims ? num(sims / 10000) + "万" : ""}回レースする`,
                body: "毎回オーダーを確率に従って選び、過去の予測誤差を上乗せしてタイムを決めます。その年全体のコンディション差（全校共通）も入れたうえで順位を集計しています。",
              },
            ].map((s, i) => (
              <li key={s.step} className="rounded-2xl bg-plane p-4 ring-1 ring-line">
                <span className="text-xs font-semibold text-accent">STEP {i + 1}</span>
                <h3 className="mt-1 font-semibold">{s.step}</h3>
                <p className="mt-2 text-sm leading-relaxed text-ink-2">{s.body}</p>
              </li>
            ))}
          </ol>

          <h3 className="mt-8 font-semibold">注意点</h3>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-ink-2">
            <li>12月のチームエントリー・区間エントリー前の候補選手で計算した暫定値です。</li>
            <li>全校が10区間を完走する前提です。故障・途中棄権・当日変更・監督ごとの采配の癖は入っていません。</li>
            <li>0%と表示される結果は、{num(sims)}回の試行で一度も起きなかったことを示します。起こり得ないという意味ではありません。</li>
            <li>
              全校共通の年次補正（1区間あたり{run.annual_correction_sec != null ? `${num(run.annual_correction_sec, 1)}秒` : "—"}）を加えています。順位には影響しません。
            </li>
            <li>選手個人の予測タイムや起用確率は、このサイトでは公開していません。</li>
          </ul>
          <p className="mt-6 text-xs text-ink-2">
            モデル {run.model}
            {run.version.startsWith("v") ? ` ・ ${run.version}` : ""}
            {run.seed != null ? ` ・ 乱数シード ${run.seed}` : ""} ・ 中央値の最速タイム{" "}
            {fmtTime(Math.min(...teams.map((d) => d.p50_sec)))}
          </p>
        </Section>
      </main>

      <footer className="border-t border-line bg-surface">
        <div className="mx-auto flex max-w-5xl flex-col gap-2 px-4 py-8 text-xs text-ink-2 sm:flex-row sm:justify-between sm:px-6">
          <p>個人の分析プロジェクトです。大会主催者・各大学とは関係ありません。</p>
          <a href={REPO_URL} className="underline hover:text-ink">
            GitHub: Tamach1Q/hakone-2027
          </a>
        </div>
      </footer>
    </div>
  );
}

function Section(props: { id: string; kicker: string; title: string; lead?: string; children: ReactNode }) {
  return (
    <section id={props.id} className="scroll-mt-16 rounded-3xl bg-surface p-4 ring-1 ring-line sm:p-8">
      <p className="text-xs font-semibold tracking-widest text-accent">{props.kicker}</p>
      <h2 className="mt-1 text-xl font-bold tracking-tight sm:text-2xl">{props.title}</h2>
      {props.lead && <p className="mt-2 max-w-3xl text-sm leading-relaxed text-ink-2">{props.lead}</p>}
      <div className="mt-5">{props.children}</div>
    </section>
  );
}

function Centered({ children }: { children: ReactNode }) {
  return <div className="grid min-h-screen place-items-center bg-plane p-6 text-center text-ink">{<div>{children}</div>}</div>;
}

/** Abstract ridgeline evoking the Hakone climb (leg 5). */
function Mountains() {
  return (
    <svg className="absolute inset-x-0 bottom-0 h-40 w-full text-white sm:h-56" viewBox="0 0 1200 220" preserveAspectRatio="none" aria-hidden>
      <path d="M0 220 L0 150 L140 120 L260 140 L420 70 L520 95 L640 30 L760 85 L880 60 L1020 110 L1200 80 L1200 220 Z" fill="currentColor" opacity="0.05" />
      <path d="M0 220 L0 180 L180 160 L320 175 L470 130 L600 150 L740 105 L900 140 L1060 125 L1200 150 L1200 220 Z" fill="currentColor" opacity="0.06" />
      <path d="M0 175 C 200 172, 330 168, 470 140 S 700 112, 740 108 S 980 128, 1200 150" fill="none" stroke="currentColor" strokeOpacity="0.35" strokeWidth="1.5" strokeDasharray="4 6" />
    </svg>
  );
}
