"""Offline, provenance-preserving ingestion for the Hakone 2027 project."""
import argparse
import csv
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data/raw"
OUT = ROOT / "data/processed"
ENTRY_URLS = {
    2020: "https://www.kgrr.org/files/competition/92/40/96team_entry.pdf",
    2021: "https://www.hakone-ekiden.jp/_assets/1.pdf",
    2022: "https://www.hakone-ekiden.jp/_assets/2021/5867cb0b1164e774340043521595db440c47ae8e.pdf",
    2023: "https://www.hakone-ekiden.jp/_assets/2022/fec5559142db1a1206c463623cf3c629cea81034.pdf",
    2024: "https://www.hakone-ekiden.jp/_assets/2023/304a6ea64bd6f299ad00a9de90f10bc555314cb4.pdf",
    2025: "https://www.hakone-ekiden.jp/_assets/2024/a6c47bc536637aa2569ec13663aebd1266a035b8.pdf",
    2026: "https://www.hakone-ekiden.jp/_assets/2025/102teamentry%20%281%29.pdf",
}
INDEX = "https://www.hakone-ekiden.jp/record/tournaments.php"
PROFILE = "https://www.rikujyokyogi.co.jp/2026-27ekiden/103hakone_ekiden"
QUALIFIER = {2019:88, 2020:73, 2021:57, 2022:33, 2023:9, 2024:110, 2025:120, 2026:147}
ROAD = {"izumo":"https://www.izumo-ekiden.jp/data/index.html",
        "all_japan":"https://daigaku-ekiden.com/datafile/index.html",
        "qualifier":"https://www.kgrr.org/competition/",
        "track":"https://www.kgrr.org/competition/"}

def norm(s):
    return unicodedata.normalize("NFKC", s or "").strip()

def compact(s):
    return re.sub(r"\s+", "", norm(s))

def seconds(s, event=None):
    s = compact(s).replace("時間",":").replace("分",":").replace("秒","")
    s = s.strip(":")
    if not s or s in ("-","―","—","–","未公認"): return None
    if event in ("5000","10000") and re.fullmatch(r"\d+\.\d{2}\.\d{2}",s):
        s = s.replace(".",":",1)
    if event == "half" and re.fullmatch(r"\d+\.\d{2}\.\d{2}",s):
        s = s.replace(".",":")
    if not re.fullmatch(r"\d+:\d{1,2}(?::\d{1,2})?(?:\.\d+)?",s): return None
    parts = [float(x) for x in s.split(":")]
    if any(x >= 60 for x in parts[1:]): return None
    t = sum(x * 60**i for i,x in enumerate(reversed(parts)))
    bounds={"5000":(650,1500),"10000":(1500,3000),"half":(3300,6500)}
    if event in bounds and not bounds[event][0] <= t <= bounds[event][1]: return None
    return t

def rank(s):
    m = re.fullmatch(r"(\d+)(?:位)?",compact(s))
    return int(m[1]) if m else None

def key(name, team, year, grade):
    # A provisional identity; never merge alternate kanji or missing grades silently.
    cohort = year - grade if grade else str(year)+"-unknown"
    return hashlib.sha256(f"{compact(name)}|{compact(team)}|{cohort}".encode()).hexdigest()[:20]

# Narrow orthographic equivalences observed in the official result/entry sources.
# Apply only as a candidate lookup within team, year and grade; never merge
# ambiguous candidates or overwrite the original spelling.
NAME_VARIANTS = str.maketrans({"𠮷":"吉","髙":"高","﨑":"崎","濱":"浜","濵":"浜",
                              "澤":"沢","國":"国","廣":"広","齊":"斉","齋":"斉","斎":"斉",
                              "邊":"辺","邉":"辺","學":"学","鼡":"鼠","兒":"児",
                              "豫":"予","將":"将","瀨":"瀬","栁":"柳","圓":"円"})
FOREIGN_ALIASES = {
    ("日本大学","キップケメイ"): "シャドラックキップケメイ",
    ("城西大学","キムタイ"): "キムタイヴィクター",
    ("山梨学院大学","キピエゴ"): "ブライアンキピエゴ",
    ("創価大学","ムチーニ"): "スティーブンムチーニ",
    ("東京国際大学","エティーリ"): "リチャードエティーリ",
}

# Only known team/short-name combinations are eligible for abbreviated
# katakana matching. Require a unique candidate with the same year/grade.
SHORT_NAMES = {
    "日本大学": {"ドゥング", "キップケメイ"},
    "国士舘大学": {"ビンセント", "カマウ"},
    "拓殖大学": {"レメティキ", "ラジニ"},
    "創価大学": {"ムイル", "ムルワ", "ムチーニ"},
    "東京国際大学": {"ビンセント", "エティーリ"},
    "山梨学院大学": {"オニエゴ", "ムルア", "ムトゥク", "キピエゴ"},
    "専修大学": {"キサイサ", "マイナ"},
    "駿河台大学": {"ブヌカ", "レマイヤン"},
    "城西大学": {"キムタイ"},
    "大東文化大学": {"ワンジル"},
    "東海大学": {"ロホマン"},
}

def katakana_key(s):
    return match_name(s).replace("ヴィ", "ビ").replace("ヴ", "ブ")

def short_match(short, full):
    short = katakana_key(short)
    full = katakana_key(full)
    if not re.fullmatch(r"[ァ-ヺー]+", full):
        return False
    return full == short or (
        len(full) > len(short) and (full.startswith(short) or full.endswith(short))
    )

def match_name(s):
    return compact(s).translate(NAME_VARIANTS).replace("・","")

def reference_team(s):
    return any(t in compact(s) for t in ("学生連合","学連選抜","学生選抜"))

# Specific unmatched source spellings confirmed in the processed official entry data.
HISTORICAL_ALIASES = {
    (2020,"東京国際大学",1,"ビンセント"): "イエゴン ヴィンセント キベット",
    (2023,"大東文化大学",2,"ワンジル"): "ピータ―・ワンジル",
    (2024,"大東文化大学",3,"ワンジル"): "ピータ― ワンジル",
}

def resolve_entry(name, team, year, grade, index):
    if reference_team(team) or grade is None: return None, "reference_or_unknown_grade"
    candidates = index.get((year,match_name(team),grade), [])
    exact = [x for x in candidates if compact(x["name"]) == compact(name)]
    if len(exact)==1: return exact[0]["athlete_id"], "exact"
    if len(exact)>1: return None, "ambiguous"
    lookup = HISTORICAL_ALIASES.get((year,match_name(team),grade,compact(name)), FOREIGN_ALIASES.get((match_name(team),compact(name)),name))
    matches = [x for x in candidates if match_name(x["name"]) == match_name(lookup)]
    if len(matches)>1: return None, "ambiguous"
    # For allowlisted abbreviations, consider both full-name orders and
    # ビ/ヴィ spellings; ambiguity takes precedence over a single mapped alias.
    if compact(name) in SHORT_NAMES.get(match_name(team), set()):
        short_candidates = [x for x in candidates if short_match(name,x["name"])]
        combined = {x["athlete_id"]: x for x in matches + short_candidates}
        if len(combined)==1: return next(iter(combined)), "alias"
        if len(combined)>1: return None, "ambiguous"
    if len(matches)==1: return matches[0]["athlete_id"], "alias" if lookup!=name else "orthographic"
    return None, "unmatched"

def entry_rows(path, year):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            txt = norm(page.extract_text())
            match = re.search(r"(?m)^\s*\d+\s*[.．]\s*([^\n]+)",txt)
            if not match: raise ValueError(f"team heading not found: {path}, p{page.page_number}")
            team = match[1].split()[0]
            for table in page.extract_tables():
                header = None
                for i,row in enumerate(table):
                    cells = [compact(c) for c in row]
                    if any("氏名" in c for c in cells) and any("学年" in c for c in cells):
                        header = i; break
                if header is None: continue
                h = [compact(c) for c in table[header]]
                def col(pred):
                    return next((j for j,c in enumerate(h) if pred(c)),None)
                ni=col(lambda c:"氏名" in c); gi=col(lambda c:"学年" in c)
                hi=col(lambda c:"出身校" in c)
                ti={d:col(lambda c,d=d: d+"m" in c and not (d=="5000" and "10000" in c)) for d in ("5000","10000")}
                ti["half"]=col(lambda c:"ハーフ" in c)
                for row in table[header+1:]:
                    if len(row)!=len(h): continue
                    name=norm(row[ni]); grade=rank(row[gi])
                    if not name or grade not in (1,2,3,4,5,6): continue
                    pbs={d:seconds(row[j],d) if j is not None else None for d,j in ti.items()}
                    if year <= 2023:
                        # Old PDF has a merged 5000/10000 header and a separate star column.
                        # The final two populated record columns precede the half marathon.
                        if ti["half"] is not None:
                            hi_time=ti["half"]
                            for raw in row[max(gi+1,hi_time-3):hi_time]:
                                cleaned=norm(raw).replace("★","").replace("*","").strip()
                                for event in ("5000","10000"):
                                    value=seconds(cleaned,event)
                                    if value is not None: pbs[event]=value
                        pbs["half"]=seconds(row[ti["half"]],"half") if ti["half"] is not None else None
                    # Earlier forms may label 5000m as a substitute inside the 10000m field.
                    if ti["10000"] is not None and any(x in norm(row[ti["10000"]]) for x in ("*","★")):
                        pbs["10000"]=None
                    yield dict(year=year,team=team,name=name,grade=grade,high_school=norm(row[hi]) if hi is not None else "",entry_status="official_entry",snapshot_date="",source_url=ENTRY_URLS[year],source_page=page.page_number,**{f"pb_{d}_sec":v for d,v in pbs.items()})

def html(path):
    from bs4 import BeautifulSoup
    return BeautifulSoup(path.read_bytes(),"html.parser")

def hakone_rows(path, year):
    soup=html(path)
    heading=next((x.get_text(" ",strip=True) for x in soup.find_all(["h1","h2","h3"]) if "大会" in x.get_text() and re.search(r"大学|大學|学生連合",x.get_text())), "")
    team=re.sub(r"^.*?[：:]\s*","",heading).strip()
    if not team or "大会" in team: raise ValueError(f"team heading not found: {path}")
    for table in soup.find_all("table"):
        if "区間タイム" not in compact(table.get_text()): continue
        for tr in table.find_all("tr"):
            c=[td.get_text(" ",strip=True) for td in tr.find_all("td")]
            if len(c)!=4: continue
            section=rank(c[0]); m=re.match(r"(\d+)年\s*(.+)",norm(c[1]))
            if section not in range(1,11) or not m: continue
            t=seconds(c[3])
            yield dict(race="hakone",year=year,section=section,team=team,name=m[2],grade=int(m[1]),time_sec=t,rank=rank(c[2]),status="finished" if t is not None else "unknown",source_url=source_url(path))

def qualifier_rows(path,year):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for line in (page.extract_text() or "").splitlines():
                m=re.match(r"^\s*(\d+)\s+(\d+)\s+(.+?)\s*\((\d)\)\s+(.+?)\s+((?:\d+:\d{2}\s+){4})(\d+:\d{2}:\d{2})",norm(line))
                if not m: continue
                yield dict(race="qualifier",year=year,section="",team=m[5],name=m[3],grade=int(m[4]),time_sec=seconds(m[7]),rank=int(m[1]),status="finished",source_url=source_url(path))

def source_url(path):
    side=path.with_suffix(path.suffix+".url")
    if not side.exists(): raise ValueError(f"missing provenance sidecar {side}")
    url=side.read_text().strip()
    if not url.startswith("https://"): raise ValueError(f"invalid source URL: {side}")
    return url

def csv_rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)

def save(name,rows,fields):
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/name).open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def build():
    entries=[]; results=[]; report={"sources":[],"missing":[],"errors":[]}
    def ingest(path,fn,target):
        try:
            rows=list(fn())
            if not rows: raise ValueError("zero parsed rows")
            target.extend(rows)
            report["sources"].append({"file":str(path.relative_to(ROOT)),"rows":len(rows),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
        except Exception as e:
            report["errors"].append({"file":str(path),"error":str(e)})
    for y in ENTRY_URLS:
        p=RAW/"entries"/f"{y}.pdf"
        if p.exists(): ingest(p,lambda:entry_rows(p,y),entries)
        else: report["missing"].append(str(p.relative_to(ROOT)))
        paths=list((RAW/"hakone"/str(y)).glob("*.html"))
        if not paths: report["missing"].append(f"data/raw/hakone/{y}/*.html")
        for p in paths: ingest(p,lambda:hakone_rows(p,y),results)
    for y in range(2019,2027):
        p=RAW/"qualifier"/f"{y}.pdf"
        if p.exists(): ingest(p,lambda:qualifier_rows(p,y),results)
        else: report["missing"].append(str(p.relative_to(ROOT)))
    # For not-yet-verified HTML/PDF layouts, use explicit normalized CSV input.
    p=RAW/"profiles"/"2027.csv"
    if p.exists(): ingest(p,lambda:csv_rows(p),entries)
    else: report["missing"].append(str(p.relative_to(ROOT)))
    for race in ("izumo","all_japan","track"):
        for y in range(2019,2027):
            if race=="izumo" and y==2020: continue
            p=RAW/race/f"{y}.csv"
            if p.exists(): ingest(p,lambda:csv_rows(p),results)
            else: report["missing"].append(str(p.relative_to(ROOT)))
    athletes={}; seasons={}; pbs=[]; entry_out=[]; result_out=[]; races={}
    seen=set()
    entry_index={}
    join_report=[]
    for typ,rows in (("entry",entries),("result",results)):
        for row in rows:
            try:
                y=int(row["year"]); name=norm(row["name"]); team=norm(row["team"])
                g=rank(str(row.get("grade") or "")); race=row.get("race","hakone")
                # Autumn events relate to following January's academic cohort.
                season=y if race=="hakone" else y+1
                if not name or not team or not row.get("source_url","").startswith("https://"): raise ValueError("missing identity or source")
                aid=key(name,team,season,g)
                if typ=="result" and race=="hakone":
                    resolved,method=resolve_entry(name,team,y,g,entry_index)
                    if resolved: aid=resolved
                    join_report.append(dict(year=y,team=team,name=name,grade=g,section=row.get("section"),method=method,athlete_id=aid))
                athletes.setdefault(aid,dict(athlete_id=aid,name=name,high_school=row.get("high_school","")))
                seasons.setdefault((aid,season),dict(athlete_id=aid,year=season,team=team,grade=g))
                if typ=="entry":
                    ident=(aid,y,row.get("snapshot_date",""),row.get("entry_status"))
                    if ident in seen: raise ValueError("duplicate entry")
                    seen.add(ident)
                    entry_out.append(dict(row,athlete_id=aid,race="hakone"))
                    entry_index.setdefault((y,match_name(team),g),[]).append(dict(name=name,athlete_id=aid))
                    for event in ("5000","10000","half"):
                        value=row.get(f"pb_{event}_sec")
                        if value not in (None,""):
                            pbs.append(dict(athlete_id=aid,year=y,event=event,time_sec=float(value),record_year=row.get(f"pb_{event}_year",""),snapshot_date=row.get("snapshot_date",""),source_url=row["source_url"]))
                else:
                    t=row.get("time_sec")
                    row["time_sec"]=float(t) if t not in (None,"") else None
                    ident=(race,y,row.get("section"),aid,row.get("race_date",""),row.get("event",""))
                    if ident in seen: raise ValueError("duplicate race result")
                    seen.add(ident)
                    result_out.append(dict(row,athlete_id=aid))
                    races[(race,y,row.get("section"),row.get("race_date",""),row.get("event",""))]=dict(race=race,year=y,section=row.get("section"),race_date=row.get("race_date",""),event=row.get("event",""))
            except Exception as e:
                report["errors"].append({"name":row.get("name"),"error":str(e)})
    save("athletes.csv",athletes.values(),["athlete_id","name","high_school"])
    save("athlete_seasons.csv",seasons.values(),["athlete_id","year","team","grade"])
    save("personal_bests.csv",pbs,["athlete_id","year","event","time_sec","record_year","snapshot_date","source_url"])
    save("entries.csv",entry_out,["athlete_id","race","year","team","name","grade","entry_status","snapshot_date","source_url","source_page","preferred_section"])
    save("race_results.csv",result_out,["athlete_id","race","year","section","race_date","event","team","name","grade","time_sec","rank","status","source_url"])
    save("races.csv",races.values(),["race","year","section","race_date","event"])
    save("hakone_join_audit.csv",join_report,["year","team","name","grade","section","method","athlete_id"])
    report["counts"]={"athletes":len(athletes),"entries":len(entry_out),"pbs":len(pbs),"results":len(result_out)}
    # File presence alone does not prove dataset completeness.
    coverage={}
    for y in range(2020,2027):
        teams={}
        for x in result_out:
            if x["race"]=="hakone" and int(x["year"])==y:
                teams.setdefault(x["team"],set()).add(int(x["section"]))
        official={t:s for t,s in teams.items() if not reference_team(t)}
        coverage[str(y)]={"teams":len(official),"complete_teams":sum(s==set(range(1,11)) for s in official.values()),"expected_teams":23 if y==2024 else 20}
    report["hakone_coverage"]=coverage
    report["complete"]=False # Phase 2 per-year coverage and source snapshots still need manual validation.
    report["input_files_ok"]=not report["missing"] and not report["errors"]
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report["complete"] else 1

def sources():
    for y,url in ENTRY_URLS.items(): print(f"entries/{y}.pdf\t{url}")
    print("hakone/<year>/<team>.html\t"+INDEX)
    print("profiles/2027.csv\t"+PROFILE)
    for y,id_ in QUALIFIER.items(): print(f"qualifier/{y}.pdf\t https://www.kgrr.org/competition/?id={id_}")
    for name,url in ROAD.items(): print(f"{name}/<year>.csv\t{url}")

def selftest():
    assert seconds("1時間7分16秒")==4036
    assert seconds("28 : 37 . 01","10000")==1717.01
    assert seconds("13.49.34","5000")==829.34
    assert seconds("1.02.28","half")==3748
    assert seconds(" : . ","10000") is None
    assert seconds("14:10.05","10000") is None
    assert key("山田 太郎","A大学",2026,2)==key("山田太郎","A大学",2027,3)
    idx={(2026,"大東文化大学",2):[{"name":"大濱 逞真","athlete_id":"a"}],
         (2026,"城西大学",4):[{"name":"キムタイ ヴィクター","athlete_id":"b"}]}
    assert resolve_entry("大浜 逞真","大東文化大学",2026,2,idx)==("a","orthographic")
    assert resolve_entry("キムタイ","城西大学",2026,4,idx)==("b","alias")
    assert resolve_entry("大浜 逞真","大東文化大学",2026,3,idx)[0] is None
    idx[(2026,"大東文化大学",2)].append({"name":"大濵 逞真","athlete_id":"c"})
    assert resolve_entry("大浜 逞真","大東文化大学",2026,2,idx)==(None,"ambiguous")
    historical={
        (2022,"順天堂大学",3):[{"name":"伊豫田 達弥","athlete_id":"c"}],
        (2022,"明治大学",3):[{"name":"下條 乃將","athlete_id":"d"}],
        (2022,"専修大学",3):[{"name":"髙瀨 桂","athlete_id":"e"}],
        (2022,"早稲田大学",2):[{"name":"栁本 匡哉","athlete_id":"f"}],
        (2023,"城西大学",1):[{"name":"ヴィクター・キムタイ","athlete_id":"g"}],
        (2022,"国士舘大学",4):[{"name":"ライモイ ヴィンセント","athlete_id":"h"}],
        (2024,"東京農業大学",2):[{"name":"圓谷 吏生","athlete_id":"i"}],
    }
    for team,year,grade,name,expected in [
        ("順天堂大学",2022,3,"伊予田 達弥","c"),
        ("明治大学",2022,3,"下條 乃将","d"),
        ("専修大学",2022,3,"高瀬 桂","e"),
        ("早稲田大学",2022,2,"柳本 匡哉","f"),
        ("城西大学",2023,1,"キムタイ","g"),
        ("国士舘大学",2022,4,"ビンセント","h"),
        ("東京農業大学",2024,2,"円谷 吏生","i"),
    ]:
        assert resolve_entry(name,team,year,grade,historical)[0]==expected
    historical[(2023,"城西大学",1)].append({"name":"キムタイ テスト","athlete_id":"j"})
    assert resolve_entry("キムタイ","城西大学",2023,1,historical)[0] is None
    print("selftest passed")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=["sources","build","selftest"])
    cmd=parser.parse_args().command
    if cmd=="build": raise SystemExit(build())
    elif cmd=="sources": sources()
    else: selftest()
