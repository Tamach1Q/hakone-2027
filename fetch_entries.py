"""Download only the seven known entry PDFs when source permission is confirmed."""
import argparse
import time
import urllib.request
import urllib.error
import urllib.robotparser
from urllib.parse import urlsplit
from collect import ENTRY_URLS, RAW

AGENT = "Hakone2027Research/0.1"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--authorized",action="store_true",help="I have confirmed the source permits this retrieval and use.")
    args=p.parse_args()
    if not args.authorized:
        p.error("Confirm source permissions before downloading, or save PDFs manually.")
    dest=RAW/"entries"
    dest.mkdir(parents=True,exist_ok=True)
    robots={}
    failures=[]
    for year,url in ENTRY_URLS.items():
        path=dest/f"{year}.pdf"
        if path.exists() and path.read_bytes().startswith(b"%PDF-"):
            print(year,"cached"); continue
        host=urlsplit(url)
        base=f"{host.scheme}://{host.netloc}"
        try:
            if base not in robots:
                req=urllib.request.Request(base+"/robots.txt",headers={"User-Agent":AGENT})
                rp=urllib.robotparser.RobotFileParser()
                rp.set_url(req.full_url)
                try:
                    with urllib.request.urlopen(req,timeout=20) as res:
                        rp.parse(res.read().decode("utf-8",errors="replace").splitlines())
                except urllib.error.HTTPError as exc:
                    if exc.code not in (404, 410):
                        raise
                    # A missing robots.txt is not an explicit prohibition.
                    # --authorized still requires independent permission.
                    print(f"{base}/robots.txt: HTTP {exc.code}; no robots rules found")
                    rp.parse(["User-agent: *", "Disallow:"])
                robots[base]=rp
            if not robots[base].can_fetch(AGENT,url): raise RuntimeError("robots.txt disallows")
            delay=max(2, robots[base].crawl_delay(AGENT) or 0, robots[base].crawl_delay("*") or 0)
            time.sleep(delay)
            req=urllib.request.Request(url,headers={"User-Agent":AGENT})
            with urllib.request.urlopen(req,timeout=30) as res:
                if urlsplit(res.geturl()).netloc!=host.netloc: raise RuntimeError("unexpected redirect")
                data=res.read(20_000_001)
            if not data.startswith(b"%PDF-") or len(data)>20_000_000: raise RuntimeError("not a valid PDF or size limit exceeded")
            path.write_bytes(data)
            print(year,len(data),"bytes")
        except Exception as exc:
            failures.append(year)
            if isinstance(exc, urllib.error.HTTPError):
                print(year,"FAILED",exc.code,exc.reason,"URL:",exc.url)
            else:
                print(year,"FAILED",exc,"PDF:",url)
    return int(bool(failures))

if __name__=="__main__":
    raise SystemExit(main())
