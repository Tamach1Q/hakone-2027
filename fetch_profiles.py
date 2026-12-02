"""Collect factual candidate fields from locally saved 2027 profile pages.
Optional download only when permitted by source conditions. No redistribution."""
import argparse
import csv
import re
import time
import urllib.request
import urllib.error
import urllib.robotparser
from urllib.parse import urljoin, urlsplit, quote
from bs4 import BeautifulSoup
from collect import RAW, PROFILE, norm, compact, seconds, match_name, reference_team
from fetch_entries import AGENT

DEST=RAW/"profiles"
HOST="www.rikujyokyogi.co.jp"
CATEGORY="https://"+HOST+"/archives/category/"+quote("箱根駅伝2027名鑑")
EXPECTED=("青山学院大学","國學院大學","順天堂大学","早稲田大学","中央大学","駒澤大学",
          "城西大学","創価大学","帝京大学","日本大学","東洋大学","中央学院大学",
          "東海大学","専修大学","東京農業大学","山梨学院大学","大東文化大学",
          "神奈川大学","日本体育大学","法政大学")
FALLBACK=dict(zip(
    ("青山学院大学","國學院大學","順天堂大学","早稲田大学","中央大学",
     "駒澤大学","城西大学","創価大学","帝京大学","日本大学","東洋大学",
     "中央学院大学","東海大学","専修大学","東京農業大学","山梨学院大学",
     "大東文化大学","神奈川大学","日本体育大学","法政大学"),
    range(222750,222770)))
PB=re.compile(r"^(\d+[.:]\d{2}[.:]\d{2})\s*(?:\((\d{2,4})年\))?$")
GRADE=re.compile(r"^(.+?)\s*\(([1-4])\)$")
BIRTH=re.compile(r"^\d{4}年\d{1,2}月\d{1,2}日$")
DASH=re.compile(r"^[-―ー—–]+$")
ROBOTS=None

def request(url):
    global ROBOTS
    if urlsplit(url).scheme!="https" or urlsplit(url).netloc!=HOST:
        raise ValueError("unexpected host")
    if ROBOTS is None:
        rp=urllib.robotparser.RobotFileParser()
        ru="https://"+HOST+"/robots.txt"
        try:
            with urllib.request.urlopen(urllib.request.Request(ru,headers={"User-Agent":AGENT}),timeout=25) as r:
                rp.parse(r.read().decode("utf-8",errors="replace").splitlines())
        except urllib.error.HTTPError as exc:
            if exc.code not in (404,410): raise
            rp.parse(["User-agent: *","Disallow:"])
        ROBOTS=rp
    if not ROBOTS.can_fetch(AGENT,url): raise RuntimeError("robots.txt disallows "+url)
    time.sleep(max(2,ROBOTS.crawl_delay(AGENT) or 0,ROBOTS.crawl_delay("*") or 0))
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":AGENT}),timeout=30) as r:
        if urlsplit(r.geturl()).netloc!=HOST: raise ValueError("unexpected redirect")
        data=r.read(5_000_001)
    if len(data)>5_000_000: raise ValueError("page too large")
    return data

def cached(url,path):
    side=path.with_suffix(path.suffix+".url")
    if path.exists() and side.exists() and side.read_text().strip()==url:
        return path.read_bytes()
    data=request(url)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)
    side.write_text(url+"\n",encoding="utf-8")
    return data

def extract_links(data,base):
    soup=BeautifulSoup(data,"html.parser")
    links={}
    for a in soup.find_all("a",href=True):
        url=urljoin(base,a["href"])
        p=urlsplit(url)
        if p.netloc!=HOST or not re.fullmatch(r"/archives/\d+/?",p.path): continue
        label=compact(a.get_text(" ",strip=True)+" "+" ".join(str(i.get("alt","")) for i in a.find_all("img")))
        for team in EXPECTED:
            if match_name(team) in match_name(label):
                links[team]="https://"+HOST+p.path.rstrip("/")
    return links

def parse_pb(line,event):
    line=norm(line)
    if DASH.fullmatch(line) or line in ("","なし","未公認"): return None,None
    m=PB.fullmatch(line)
    if not m: raise ValueError("unexpected PB format: "+line)
    time=seconds(m[1],event)
    if time is None: raise ValueError("invalid PB: "+line)
    year=int(m[2]) if m[2] else None
    if year is not None and year<100: year+=2000
    return time,year

def parse_page(data,url,team):
    soup=BeautifulSoup(data,"html.parser")
    h2={match_name(h.get_text(" ",strip=True)) for h in soup.find_all("h2")}
    if match_name(team) not in h2:
        raise ValueError("team heading not found: "+team)
    # Candidate tables can be split by advertisements. Continuation tables
    # do not necessarily repeat the header. Inspect each row independently.
    seen={}
    issues=[]
    def row_lines(tr):
        cells=tr.find_all(["td","th"],recursive=False)
        lines=[norm(s) for cell in cells for s in cell.stripped_strings if norm(s)]
        merged=[]
        for s in lines:
            if re.fullmatch(r"\([1-4]\)",s) and merged:
                merged[-1]+=" "+s
            elif re.fullmatch(r"\(\d{2,4}年\)",s) and merged and PB.fullmatch(merged[-1]):
                merged[-1]+=" "+s
            else: merged.append(s)
        return merged

    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            if tr.find_parent("table") is not table: continue
            lines=row_lines(tr)
            pos=next((i for i,s in enumerate(lines) if GRADE.fullmatch(s) and not re.match(r"^\d",s)),None)
            if pos is None: continue
            m=GRADE.fullmatch(lines[pos])
            name=m[1].strip()
            grade=int(m[2])
            try:
                # Accept malformed month/day separator in the source, without
                # retaining or interpreting dates of birth.
                birth=next((i for i in range(pos+1,min(pos+6,len(lines)))
                    if re.fullmatch(r"\d{4}年\d{1,2}[月日]\d{1,2}日",compact(lines[i]))),None)
                def token(s):
                    return bool(PB.fullmatch(s) or DASH.fullmatch(s) or s in ("なし","未公認"))
                # Find a run of three PB tokens, preserving explicit blanks
                # represented by dashes. Never shift a missing event into another.
                start=birth+1 if birth is not None else next(
                    (i for i in range(pos+1,min(pos+7,len(lines)-2))
                     if all(token(s) for s in lines[i:i+3])),None)
                if start is None or len(lines)<start+3:
                    raise ValueError("PB block not found")
                vals={}
                for event,line in zip(("10000","half","5000"),lines[start:start+3]):
                    vals[f"pb_{event}_sec"],vals[f"pb_{event}_year"]=parse_pb(line,event)
                pref=next((s.split(":",1)[-1] for s in lines if s.startswith("走りたい区間:")),"")
                row=dict(year=2027,team=team,name=name,grade=grade,
                    high_school=lines[pos+1] if pos+1<len(lines) else "",
                    entry_status="candidate",snapshot_date="2026-11-20",
                    source_url=url,preferred_section=pref,**vals)
                key=(match_name(name),grade)
                if key in seen:
                    if seen[key]!=row: issues.append(f"{name}: conflicting duplicate")
                    continue
                seen[key]=row
            except ValueError as exc:
                issues.append(f"{name}: {exc}")
    return list(seen.values()),issues

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--authorized",action="store_true",help="Source permits retrieval and intended use")
    p.add_argument("--offline",action="store_true",help="Parse already saved HTML + .url sidecars only")
    args=p.parse_args()
    if not (args.authorized or args.offline): p.error("Use --offline or confirm permission with --authorized")
    DEST.mkdir(parents=True,exist_ok=True)
    pages=DEST/"pages"; pages.mkdir(exist_ok=True)
    if not args.offline:
        urls={t:"https://"+HOST+"/archives/"+str(i) for t,i in FALLBACK.items()}
        # Explicit article IDs avoid image-only index links and category pagination.
        for team in EXPECTED:
            if team not in urls: print("MISSING LINK",team); continue
            try: cached(urls[team],pages/(team+".html"))
            except Exception as exc: print("FETCH FAILED",team,urls[team],exc,flush=True)
    rows=[]; failed=[]; warnings=[]
    for team in EXPECTED:
        path=pages/(team+".html")
        try:
            url=path.with_suffix(".html.url").read_text().strip()
            if urlsplit(url).scheme!="https" or urlsplit(url).netloc!=HOST: raise ValueError("invalid source URL")
            team_rows,issues=parse_page(path.read_bytes(),url,team)
            rows.extend(team_rows)
            print(team,len(team_rows),"candidates",flush=True)
            if len(team_rows)<10: issues.append("fewer than ten candidates")
            if issues:
                warnings.append(team)
                for issue in issues: print("ROW WARNING",team,issue,flush=True)
        except Exception as exc:
            failed.append(team)
            print("PARSE FAILED",team,exc,flush=True)
    if rows:
        out=DEST/"2027.csv"
        with out.open("w",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]))
            w.writeheader();w.writerows(rows)
    covered={r["team"] for r in rows}
    print("TOTAL",len(rows),"candidates;",len(covered),"/20 teams with data; failed:",failed,"warnings:",warnings)
    return int(bool(failed or warnings or len(covered)!=20))

if __name__=="__main__":
    raise SystemExit(main())
