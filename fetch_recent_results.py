"""Fetch known official post-Nov-20 result documents (local research only).
Run after verifying permission: python fetch_recent_results.py --authorized
"""
import argparse
import json
import time
import urllib.request
import urllib.error
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlsplit
from collect import RAW

DEST=RAW/"recent_results"
AGENT="Hakone2027Research/0.1"
# Document URLs verified from official result pages, 2026-12-03.
SOURCES=[
    ("march_1122","2026-11-22","10000","pdf","https://march-taikosen.com/docs/result1-4-20261122-95e8f7.pdf"),
    ("ageo_university_1122","2026-11-22","half","pdf","https://ageocity-marathon.com/result/img/2026/1_h_m_daigaku.pdf"),
    ("ageo_registered_1122","2026-11-22","half","pdf","https://ageocity-marathon.com/result/img/2026/2_h_m_rikuren.pdf"),
    ("kokushikan_1122","2026-11-22","10000","pdf","https://kokushikan-trackfield.com/wp/wp-content/uploads/2026/11/20261122210157_%E7%AC%AC1%E5%9B%9E%E5%9B%BD%E5%A3%AB%E8%88%98%E5%A4%A7%E5%AD%A6%E5%AD%A6%E5%86%85%E9%95%B7%E8%B7%9D%E9%9B%A2%E7%AB%B6%E6%8A%80%E4%BC%9A_%E3%83%AA%E3%82%B6%E3%83%AB%E3%83%88%E3%83%AA%E3%82%B9%E3%83%88.pdf"),
    ("koedo_invited_1129","2026-11-29","half","pdf","https://s3.ap-northeast-1.amazonaws.com/media.koedo-marathon.com/wp-content/uploads/20261130204844/2026_h_i.pdf"),
    ("koedo_general_1129","2026-11-29","half","pdf","https://s3.ap-northeast-1.amazonaws.com/media.koedo-marathon.com/wp-content/uploads/20261130204844/2026_h_m.pdf"),
    ("arakawa_1129","2026-11-29","half","html","https://gold.jaic.org/tokyo/RDC/1129arakawa42/rel004.html"),
    ("nittai_index","2026-11-29","index","html","https://games.nssu-athletic.com/ld.html"),
    ("tokai_index","2026-11-29","index","html","https://www.go-tokai-ekiden.com/competition/competition_2026/254.html"),
    ("nittai_nichidai_1129","2026-11-29","10000","html","https://nu-ekiden.jp/games_results/competition-2026-15/"),
    ("nittai_soka_1129","2026-11-29","10000","html","https://soka-ekiden.com/play/?p=22907"),
]
ROBOTS={}
def request(url):
    u=urlsplit(url); base=u.scheme+"://"+u.netloc
    if u.scheme!="https": raise ValueError("HTTPS required")
    if base not in ROBOTS:
        rp=urllib.robotparser.RobotFileParser()
        ru=base+"/robots.txt";rp.set_url(ru)
        try:
            with urllib.request.urlopen(urllib.request.Request(ru,headers={"User-Agent":AGENT}),timeout=20) as r:
                rp.parse(r.read().decode("utf-8",errors="replace").splitlines())
        except urllib.error.HTTPError as exc:
            if exc.code not in (404,410): raise
            rp.parse(["User-agent: *","Disallow:"])
        ROBOTS[base]=rp
    rp=ROBOTS[base]
    if not rp.can_fetch(AGENT,url): raise RuntimeError("robots.txt disallows")
    time.sleep(max(2,rp.crawl_delay(AGENT) or 0,rp.crawl_delay("*") or 0))
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":AGENT}),timeout=40) as r:
        if urlsplit(r.geturl()).netloc!=u.netloc: raise RuntimeError("unexpected redirect: "+r.geturl())
        data=r.read(40_000_001)
    if len(data)>40_000_000: raise ValueError("document exceeds size limit")
    return data

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--authorized",action="store_true")
    p.add_argument("--sources",action="store_true")
    a=p.parse_args()
    if a.sources:
        for name,date,event,ext,url in SOURCES: print(name,date,event,url,sep="\t")
        return 0
    if not a.authorized: p.error("Confirm source permits retrieval and use.")
    DEST.mkdir(parents=True,exist_ok=True)
    report=[]
    for name,date,event,ext,url in SOURCES:
        path=DEST/(name+"."+ext)
        row=dict(name=name,date=date,event=event,url=url,file=path.name)
        try:
            if path.exists() and (ext!="pdf" or path.read_bytes().startswith(b"%PDF-")):
                row["status"]="cached"
            else:
                data=request(url)
                if ext=="pdf" and not data.startswith(b"%PDF-"): raise ValueError("not a PDF")
                path.write_bytes(data)
                row["status"]="downloaded"
            row["bytes"]=path.stat().st_size
            path.with_suffix(path.suffix+".url").write_text(url+"\n",encoding="utf-8")
        except Exception as exc:
            row.update(status="failed",error=str(exc))
        report.append(row)
        print(name,row["status"],row.get("bytes",row.get("error","")),flush=True)
    (DEST/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return int(any(x["status"]=="failed" for x in report))
if __name__=="__main__": raise SystemExit(main())
