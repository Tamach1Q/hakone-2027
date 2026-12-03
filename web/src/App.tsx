import { useCallback, useEffect, useState } from "react";
import { loadForecast, loadPlayerData, type PlayerData } from "./lib/appData";
import { ComparePage, Home, PlayersPage, SimulatorPage, TeamPage } from "./components/AppPages";
import type { Forecast } from "./types";
import { num } from "./lib/format";

const tabs=[["/","大会"],["/team","大学"],["/player","選手"],["/compare","比較"],["/simulator","仮想レース"]];
function safeDecode(s:string){try{return decodeURIComponent(s)}catch{return ""}}
function locationPath(){return window.location.pathname+window.location.search;}
export default function App(){
 const [route,setRoute]=useState(locationPath),[forecast,setForecast]=useState<Forecast|null>(null),[hash,setHash]=useState(""),[data,setData]=useState<PlayerData|null>(null),[error,setError]=useState(""),[detailError,setDetailError]=useState("");
 const u=new URL(route,window.location.origin),path=u.pathname,q=u.searchParams,parts=path.split("/").filter(Boolean),page=parts[0]||"",id=safeDecode(parts[1]||"");
 const go=useCallback((next:string,replace=false)=>{if(replace)history.replaceState(null,"",next);else history.pushState(null,"",next);setRoute(locationPath());if(!replace)window.scrollTo(0,0)},[]);
 useEffect(()=>{const onPop=()=>setRoute(locationPath());window.addEventListener("popstate",onPop);return()=>window.removeEventListener("popstate",onPop)},[]);
 useEffect(()=>{let live=true;loadForecast().then(r=>{if(live){setForecast(r.data);setHash(r.hash)}}).catch(e=>{if(live)setError(String(e))});return()=>{live=false}},[]);
 useEffect(()=>{if(!page||!hash||data||detailError)return;let live=true;loadPlayerData(hash).then(d=>{if(live)setData(d)}).catch(e=>{if(live)setDetailError(String(e))});return()=>{live=false}},[page,hash,data,detailError]);
 // Legacy team and Explorer links remain usable after the migration.
 useEffect(()=>{if(page==="") {const t=q.get("team");if(t)go("/team/"+encodeURIComponent(t),true);else if(q.has("ex")||location.hash==="#explore")go("/simulator?"+q.toString(),true)}},[route]);
 const [shareNote,setShareNote]=useState("");
 const share=async()=>{try{await navigator.clipboard.writeText(window.location.href);setShareNote("コピーしました")}catch{setShareNote("アドレスバーのURLをコピーしてください")}};
 const nav=(target:string)=>target==="/team"&&data?"/team/"+data.teams[0].id:target;
 return <div className="v2-app"><header className="v2-header"><a href="/" onClick={e=>{e.preventDefault();go("/")}} className="v2-brand">HAKONE <span>2027</span></a><span className="v2-header-meta">RACE FORECAST</span><button className="v2-button" onClick={share}>URL共有</button></header>{shareNote&&<p role="status" className="v2-share-note">{shareNote}</p>}
 <nav className="v2-nav" aria-label="主要画面">{tabs.map(([url,label])=><a key={url} href={nav(url)} aria-current={(url==="/"?page==="":page===url.slice(1))?"page":undefined} onClick={e=>{if(!e.ctrlKey&&!e.metaKey&&!e.shiftKey){e.preventDefault();go(nav(url))}}}>{label}</a>)}</nav>
 <main className="v2-main">{forecast&&<p className="v2-run">{forecast.run.version} / {forecast.run.model} · {num(forecast.run.simulations)}試行 · {forecast.run.candidate_count}候補<br/>正式登録前・全校完走を仮定 / 基準日 {forecast.run.data_as_of||"未記録"}</p>}{error?<p role="alert">{error}</p>:!forecast?<p>大会予想を読み込み中…</p>:page===""?<Home forecast={forecast} q={q} go={go}/>:detailError?<section className="v2-block"><h1>選手データを読み込めません</h1><p role="alert">{detailError}</p><p>公開用のteams.json・players.jsonを大会予想と同じ版で配置してください。</p><button className="v2-button" onClick={()=>setDetailError("")}>再試行</button></section>:!data?<p>選手予測を読み込み中…</p>:page==="team"?<TeamPage forecast={forecast} data={data} q={q} go={go} id={id||data.teams[0].id}/>:page==="player"?<PlayersPage forecast={forecast} data={data} q={q} go={go} id={id}/>:page==="compare"?<ComparePage forecast={forecast} data={data} q={q} go={go}/>:page==="simulator"?<SimulatorPage forecast={forecast} data={data} q={q} go={go}/>:<p role="alert">ページが見つかりません。</p>}
 <footer className="v2-footer">モデルによる暫定予測です。故障・棄権・当日変更・未知の山適性は未反映。0%は試行中に発生しなかったことを示します。<br/><a href="https://github.com/Tamach1Q/hakone-2027">GitHub / 予測手法</a></footer></main></div>
}
