#!/usr/bin/env python3
"""A railroad's last look before it's finished: python3 sweep.py PC   (after check.py load; includes saved edits)
Stop order, impossible speeds, arrive/leave sides, copied times and cars, days against signs, links, leftovers from the other guide, statuses."""
import json, math, os, sys
from desklib import Guide, ROOT, WS, mins, re
RR = sys.argv[1]; g = Guide(); out = []
P = {"STN-%05d" % r[0]: r for r in json.load(open(os.path.join(ROOT, "desk", "stations.json")))}
OFF = {"ET": 0, "CT": 60, "MT": 120, "PT": 180, "AT": -60}
def say(kind, who, text): out.append((kind, who, text))
def dist(a, b):
    if a not in P or b not in P or not P[a][6] or not P[b][6]: return None
    x1, y1, x2, y2 = map(math.radians, (P[a][6], P[a][7], P[b][6], P[b][7]))
    return 3959 * 2 * math.asin(math.sqrt(math.sin((y2 - y1) / 2) ** 2 + math.cos(y1) * math.cos(y2) * math.sin((x2 - x1) / 2) ** 2))
tabs = [T for T, t in g.tb.items() if t.get("rr") == RR and t.get("service") not in ("freight", "commuter", "mixedStations")]
ids = sorted({i for T in tabs for i in g.on(T)})
for T in tabs:
    t = g.tb[T]; rows = [r for r in t.get("rows", []) if not r.get("divider")]; name = f"{g.tname(T)} [{T}]"; used = {s["rid"] for i in g.on(T) for s in g.stops(i, T)}
    for k in ("page", "title", "tableNo"):
        if not str(t.get(k) or "").strip(): say("table", name, f"no {k}")
    if not t.get("tableDate") and not t.get("noDatePrinted"): say("table", name, "no date")
    if t.get("status") != "done": say("table", name, f"status {t.get('status')}")
    for r in rows:
        if r["rid"] not in used: say("table", name, f"no train has a time at {g.sn(r['stationId'])}")
    signs = {m["mark"] for m in t.get("marks", [])}
    for i in g.on(T):
        x = g.tr[i]; e = x["tables"][T]; S = g.stops(i, T); who = f"{g.label(i)} [{i}] {g.tname(T)}"
        if e.get("status") != "complete" and not x.get("copyOf"): say("status", who, f"entry {e.get('status')}")
        if not S: say("stops", who, "no stops here"); continue
        rid = {r["rid"]: r for r in rows}; pos = [r["rid"] for r in rows]; prev = None
        for n, s in enumerate(S):
            if s["rid"] not in rid: say("stops", who, f"{g.sn(s['stationId'])} isn't on a row"); continue
            if rid[s["rid"]].get("stationId") != s["stationId"]: say("stops", who, f"{g.sn(s['stationId'])} on {g.sn(rid[s['rid']]['stationId'])}'s row")
            for m in (s.get("mark") or "").split():
                if m not in signs and not all(c in signs for c in m): say("signs", who, f"{m} at {g.sn(s['stationId'])} isn't in the table's signs")
            if s.get("arr") and not s.get("dep") and s.get("single"): say("side", who, f"{g.sn(s['stationId'])} arrival marked single")
            if s.get("unconf"): say("copied", who, f"{g.sn(s['stationId'])} still marked as copied")
            if not (s.get("arr") or s.get("dep")) and not s.get("timeIgnored"): say("stops", who, f"{g.sn(s['stationId'])} has no time")
            z = s.get("tz") or rid[s["rid"]].get("tz") or (P.get(s["stationId"]) or [0] * 6)[4] or t.get("tz") or "ET"
            a, d = [mins(q) + OFF.get(z, 0) if q else None for q in (s.get("arr"), s.get("dep"))]
            now = a if a is not None else d
            if now is None: continue
            if prev and not s.get("since") and not s.get("until"):
                step = (now - prev[0]) % 1440; mi = dist(prev[1], s["stationId"])
                if step > 720: say("order", who, f"{g.sn(s['stationId'])} {s.get('arr') or s.get('dep')} is before {g.sn(prev[1])} {prev[2]}")
                elif mi and mi > 1.5 and step * 95 / 60 < mi: say("speed", who, f"{g.sn(prev[1])} {prev[2]} to {g.sn(s['stationId'])} {s.get('arr') or s.get('dep')}: {mi:.0f} miles in {step} min")
                elif mi and step > 60 and mi / step * 60 < 12: say("slow", who, f"{g.sn(prev[1])} {prev[2]} to {g.sn(s['stationId'])} {s.get('arr') or s.get('dep')}: {mi:.0f} miles in {step} min")
            prev = (d if d is not None else a, s["stationId"], s.get("dep") or s.get("arr"))
        o = [pos.index(s["rid"]) for s in S if s["rid"] in rid]
        if len(o) > 2 and o != sorted(o) and o != sorted(o, reverse=True): say("order", who, "rows not in one direction: " + ", ".join(g.sn(S[n]["stationId"]) for n in range(len(o))))
        if not e.get("onlyRows") and not e.get("col") and len(S) > 1 and not x.get("copyOf"):
            whole = [s for s in x["stops"]]; last = S[-1]
            if last.get("dep") and not last.get("arr") and not any(s["stationId"] == last["stationId"] and s.get("arr") for s in whole) and not (x.get("throughTo")): say("side", who, f"ends at {g.sn(last['stationId'])} with a leaving time")
no = {}
for i in ids:
    x = g.tr[i]; who = f"{g.label(i)} [{i}]"
    if x.get("copyOf"): continue
    if x.get("rr") == RR:
        if not x.get("equipment"): say("cars", who, "none")
        if x.get("eqUnconf"): say("cars", who, "still marked as copied")
        run = {s["stationId"] for s in x["stops"]}
        for e in x.get("equipment") or []:
            if e.get("from") and e["from"] == e.get("to"): say("cars", who, f"{e.get('type')} from and to the same station")
            if not e.get("from") or not e.get("to"): say("cars", who, f"{e.get('type')} has no from/to")
        if x.get("trainNo"): no.setdefault(x["trainNo"], []).append(i)
        for n in ("notes",):
            if re.search(r"19(70|71)|Table 2[0-9]\b.*1970", x.get(n) or ""): say("leftover", who, x[n][:200])
    if x.get("progress") != "done": say("status", who, f"progress {x.get('progress')}")
    if x.get("placeholder"): say("placeholder", who, f"{x.get('description')}")
    if x.get("knownIssues"): say("known", who, json.dumps(x["knownIssues"])[:300])
    for side, back in (("throughFrom", "throughTo"), ("throughTo", "throughFrom")):
        for l in x.get(side) or []:
            k = l.get("trainId") or l.get("phId"); to = f"{l.get('rr')} {l.get('trainNo')} at {g.sn(l.get('stationId', '?'))}"
            if not k: say("link", who, f"{side}: {to} is a number only"); continue
            if k not in g.tr: say("link", who, f"{side}: {to} points at a train that isn't here"); continue
            if not l.get("stationId"): say("link", who, f"{side}: {to} has no station")
            if not any((b.get("trainId") or b.get("phId")) == i for b in g.tr[k].get(back) or []): say("link", who, f"{side}: {to} has no link back")
            for me, z in ((i, x), (k, g.tr[k])):
                if l.get("stationId") and l["stationId"] not in {s["stationId"] for s in z.get("stops", [])} and not z.get("placeholder") and not l.get("otherStationId"): say("link", who, f"{side}: {to}, but {g.label(me)} doesn't stop there")
for n, L in no.items():
    for a in L:
        for b in L:
            if a < b and b not in (g.tr[a].get("notSame") or []) and not (g.tr[a].get("setupOf") or g.tr[b].get("setupOf")): say("twice", f"{RR} {n}", f"{a} and {b} share the number and aren't marked as different trains")
last = None
for k, w, t in sorted(out):
    if k != last: print(f"\n## {k} ({sum(q[0] == k for q in out)})"); last = k
    print(f"  {w}: {t}")
