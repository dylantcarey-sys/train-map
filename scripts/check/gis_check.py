"""Stations a guide's trains stop at whose served-by (the last imported station list) lacks that railroad for the guide's date.
python3 gis_check.py   (after check.py load; needs PYTHONPATH here)"""
import json
from collections import defaultdict
from desklib import Guide, WS
g = Guide(); date = g.guide[3:10]; D = json.load(open(f"{WS}/base.json"))["documents"]; S = {}
for k, d in D.items():
    if k.startswith("stationlists/current/chunks"):
        for x in (json.loads(d["rows"]) if isinstance(d["rows"], str) else d["rows"]): S["STN-%05d" % x[0]] = x
out = defaultdict(set)
for i, x in g.tr.items():
    for s in x.get("stops", []):
        st = s.get("stationId") or ""
        if s.get("disp"): continue
        if st not in S: out[(st, g.sn(st), "", "not in the station list")].add(g.label(i)); continue
        have = [c.strip() for c in (S[st][5].get(date) or "").split(";") if c.strip()]
        if x["rr"] not in have: out[(st, S[st][1], S[st][3], f"{date}: {'; '.join(have) or 'blank'}; needs {x['rr']}")].add(g.label(i))
for k, v in sorted(out.items()): print(" | ".join(k), "|", ", ".join(sorted(v)[:6]) + (f" and {len(v) - 6} more" if len(v) > 6 else ""))
print(len(out), "to look at")
