"""Fetch official result HTML for 2020–2026, after confirming permission."""
import argparse
import time
import urllib.request
import urllib.error
import urllib.robotparser
from urllib.parse import urljoin, urlsplit, parse_qs
from bs4 import BeautifulSoup
from collect import RAW, INDEX, compact, hakone_rows
from fetch_entries import AGENT

HOST = urlsplit(INDEX).netloc
ROBOTS = None

def request(url):
    global ROBOTS
    if urlsplit(url).scheme != "https" or urlsplit(url).netloc != HOST:
        raise ValueError("unexpected host: "+url)
    if ROBOTS is None:
        rp = urllib.robotparser.RobotFileParser()
        robots_url = "https://"+HOST+"/robots.txt"
        rp.set_url(robots_url)
        try:
            with urllib.request.urlopen(urllib.request.Request(robots_url,headers={"User-Agent":AGENT}),timeout=30) as res:
                rp.parse(res.read().decode("utf-8",errors="replace").splitlines())
        except urllib.error.HTTPError as exc:
            if exc.code not in (404,410): raise
            rp.parse(["User-agent: *","Disallow:"])
        ROBOTS = rp
    if not ROBOTS.can_fetch(AGENT,url): raise RuntimeError("robots.txt disallows "+url)
    time.sleep(max(2,ROBOTS.crawl_delay(AGENT) or 0,ROBOTS.crawl_delay("*") or 0))
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":AGENT}),timeout=30) as res:
        if urlsplit(res.geturl()).netloc!=HOST: raise RuntimeError("unexpected redirect")
        data=res.read(5_000_001)
        if len(data)>5_000_000: raise RuntimeError("HTML size limit exceeded")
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

def links(data,base,filename):
    soup=BeautifulSoup(data,"html.parser")
    for a in soup.find_all("a",href=True):
        url=urljoin(base,a["href"])
        parts=urlsplit(url)
        if parts.netloc==HOST and parts.path=="/record/"+filename:
            yield compact(a.get_text(" ",strip=True)),url,parse_qs(parts.query)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--authorized",action="store_true")
    p.add_argument("--years",nargs="+",type=int,default=list(range(2020,2027)))
    args=p.parse_args()
    if not args.authorized: p.error("Confirm source permission before retrieving.")
    if not set(args.years)<=set(range(2020,2027)): p.error("years must be 2020–2026")
    index=cached(INDEX,RAW/"archive_index"/"tournaments.html")
    tournaments={}
    for label,url,q in links(index,INDEX,"tournament-detail.php"):
        for y in args.years:
            if str(y)+"年" in label: tournaments[y]=url
    failures=[]
    for y in args.years:
        try:
            url=tournaments[y]
            data=cached(url,RAW/"archive_index"/f"{y}.html")
            tn=parse_qs(urlsplit(url).query)["tn"]
            teams={}
            for label,detail,q in links(data,url,"tournament-university.php"):
                if q.get("tn")==tn and q.get("university_id"):
                    teams[q["university_id"][0]]=detail
            expected=23 if y==2024 else 21
            if len(teams)!=expected:
                failures.append((y,f"expected {expected} teams including reference teams where applicable, found {len(teams)}"))
            count=0
            for uid,detail in sorted(teams.items()):
                path=RAW/"hakone"/str(y)/f"{uid}.html"
                try:
                    cached(detail,path)
                    rows=list(hakone_rows(path,y))
                    if len(rows)!=10:
                        failures.append((y,uid,f"parsed {len(rows)} rows; inspect incomplete/irregular result"))
                    count+=len(rows)
                    print(y,uid,len(rows),"rows",flush=True)
                except Exception as exc:
                    failures.append((y,uid,str(exc)))
                    print(y,uid,"FAILED",exc,flush=True)
            print(y,len(teams),"teams,",count,"rows",flush=True)
        except Exception as exc:
            failures.append((y,str(exc)))
    print("Issues:",failures)
    return int(bool(failures))

if __name__=="__main__":
    raise SystemExit(main())
