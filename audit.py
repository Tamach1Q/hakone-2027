"""Inspect extraction coverage without modifying data."""
import csv
from collections import Counter, defaultdict
from collect import OUT, reference_team

def load(name):
    with (OUT/name).open(encoding="utf-8",newline="") as f:
        return list(csv.DictReader(f))

entries=load("entries.csv")
pbs=load("personal_bests.csv")
results=load("race_results.csv")
print("year  entries  5000m  10000m  half  result_rows  matched_entries")
for year in range(2020,2028):
    y=str(year)
    es=[x for x in entries if x["year"]==y]
    ids={x["athlete_id"] for x in es}
    ps=Counter(x["event"] for x in pbs if x["year"]==y)
    rs=[x for x in results if x["race"]=="hakone" and x["year"]==y and not reference_team(x["team"])]
    matched=[x for x in rs if x["athlete_id"] in ids]
    print(y,len(es),ps["5000"],ps["10000"],ps["half"],len(rs),len(matched),sep="\t")
    for x in rs:
        if x["athlete_id"] not in ids:
            print("  UNMATCHED:",x["team"],x["name"],x["grade"],x["section"])

print("\nMissing section rows (official teams):")
for year in range(2020,2027):
    teams=defaultdict(set)
    for x in results:
        if x["race"]=="hakone" and x["year"]==str(year) and not reference_team(x["team"]):
            teams[x["team"]].add(int(x["section"]))
    for team,sections in sorted(teams.items()):
        missing=sorted(set(range(1,11))-sections)
        if missing: print(year,team,missing)
print("\nPB coverage among matched competitive runners:")
pb_keys={(x["year"],x["athlete_id"],x["event"]) for x in pbs}
entry_keys={(x["year"],x["athlete_id"]) for x in entries}
for year in range(2020,2027):
    rs=[x for x in results if x["race"]=="hakone" and x["year"]==str(year) and not reference_team(x["team"]) and (x["year"],x["athlete_id"]) in entry_keys]
    counts=[sum((x["year"],x["athlete_id"],event) in pb_keys for x in rs) for event in ("5000","10000","half")]
    print(year,"matched",len(rs),"5000/10000/half",*counts)
