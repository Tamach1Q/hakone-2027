# Source inventory and limitations

## Phase 1
- Official team entry PDFs, 2020–2026: URLs in collect.py (2021–2026 and 2020 public source located). Older forms may omit 5000 m PB or substitute a 5000 m record in the 10000 m field. Do not treat a missing value as zero. PDF grid extraction is experimental, not validated against all years.
- Official result archive: https://www.hakone-ekiden.jp/record/tournaments.php . Open a year, then the team detail page; save each HTML to data/raw/hakone/<year>/<team>.html, with its exact URL in a neighboring .html.url file. The 2026 Aoyama page was inspected; other years need parser testing.
- 2027 candidate profiles: https://www.rikujyokyogi.co.jp/2026-27ekiden/103hakone_ekiden . Snapshot reported as Nov 20, 2026. Candidate list ≠ official entry. Use CSV input, not automatic scraping.

## Phase 2
- Izumo: https://www.izumo-ekiden.jp/record/ (current edition), https://www.izumo-ekiden.jp/data/index.html (historical summary). 2020 cancelled. Historical section data still needs locating.
- All Japan: https://daigaku-ekiden.com/ and https://daigaku-ekiden.com/datafile/index.html . Section-data links and year-specific formats still need verification.
- Hakone qualifier: 2019 https://www.kgrr.org/competition/?id=88 ; 2024 https://www.kgrr.org/competition/?id=110 ; 2025 https://www.kgrr.org/competition/?id=120 ; 2026 https://www.kgrr.org/competition/?id=147 . 2020: https://www.kgrr.org/competition/?id=73 ; 2021: https://www.kgrr.org/competition/?id=57 ; 2022: https://www.kgrr.org/competition/?id=33 ; 2023: https://www.kgrr.org/competition/?id=9 . All eight event pages located; individual PDF links still need verification for 2019–2025. 2026 individual PDF: https://www.kgrr.org/files/competition/147/40/103yose_kozin.PDF . Save each PDF as data/raw/qualifier/<year>.pdf with .pdf.url sidecar. Text parser currently targets 2026-style finished rows only; DNS/DNF and older formats are not implemented.
- Track: individual meet result sources and record dates still need locating and normalization.

## CSV input formats
profiles/2027.csv:
year,team,name,grade,high_school,entry_status,snapshot_date,source_url,pb_5000_sec,pb_10000_sec,pb_half_sec,pb_5000_year,pb_10000_year,pb_half_year

izumo/<year>.csv, all_japan/<year>.csv, track/<year>.csv:
race,year,section,race_date,event,team,name,grade,time_sec,rank,status,source_url

Use actual calendar year for road/track events. The provisional identity key assumes autumn events and January Hakone correspond to the same grade. Spring track events can require explicit correction. No fuzzy identity matching yet. Do not train with unresolved identity mismatches or with events after the cutoff.

## Status
Source formats inspected through browser search; no bulk HTTP access from the execution environment. There has been no end-to-end run with actual downloaded documents. All Japan, Izumo, track and 2027 profiles have normalized CSV ingestion only, not automated parsers. Report includes Hakone team/section coverage; full Phase 2 validation remains manual. Missing documents, unknown publication date, OCR, name mismatches, and source-specific conditions still require checks before model training.

Respect source terms and robots.txt; do not redistribute source files or bulk derived datasets without permission. No automatic bulk scraping is enabled. Use fetch_entries.py only after confirming permission for the listed PDFs, or manually save them.
