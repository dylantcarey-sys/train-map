#!/usr/bin/env python3
"""Check a guide's tables against photos and against each other. See README.md.
  load GUIDE trains=DUMP tables=DUMP [base=SEED]   start from fresh dumps (clears saved edits)
  show TABLE        the table as entered            template TABLE   a blank transcription to fill in from the photo
  compare FILE...   transcription vs what's entered conflicts TABLE  times that differ from the run the Desk uses
  match [RR]        placeholders and the real trains whose times agree
  verify [TABLE]    problems the Desk lists, new and gone, after the saved edits (and pictures of TABLE)
  plan              files, versions and deletes to write"""
import json, os, re, shutil, subprocess, sys
from desklib import Guide, WS, gap, mins

def fmt(s):
    t = (s.get("mark") or "") + (s["arr"] + "/" if s.get("arr") else "") + (s.get("dep") or "")
    return t + ("~" if s.get("unconf") else "") + ("(T)" if s.get("disp") else "")
def rows(g, T): return [r for r in g.tb[T].get("rows", []) if not r.get("divider")]
def browser(g, seed, out, ids="-", shots=""):
    r = subprocess.run(["node", os.path.join(os.path.dirname(os.path.abspath(__file__)), "run.js"), seed, g.guide, out, ids, shots], env={"NODE_PATH": "/opt/npm-tools/node_modules", **os.environ}, capture_output=True, text=True)
    if r.returncode: raise SystemExit(r.stdout + r.stderr)
    return json.load(open(out))

def load(guide, *kv):
    o = dict(x.split("=", 1) for x in kv); os.makedirs(WS, exist_ok=True)
    for k in ("trains", "tables"): shutil.copy(o[k], f"{WS}/{k}.txt")
    if "base" in o: shutil.copy(o["base"], f"{WS}/base.json")
    open(f"{WS}/guide", "w").write(guide)
    if os.path.exists(f"{WS}/edits.json"): os.remove(f"{WS}/edits.json")
    g = Guide(); print(len(g.tr), "trains,", len(g.tb), "tables")

def show(key):
    g = Guide()
    for T in g.table(key):
        t, cols = g.tb[T], g.columns(T); print(f"\n{T}  {g.tname(T)}  page {t.get('page')}  {t.get('tableDateText', '')}  {t.get('title')}")
        for c in cols: print("  ", " + ".join(f"{g.label(i)} [{i}{' repeat' if g.tr[i].get('copyOf') else ''}] {g.tr[i].get('frequency', '')} {g.tr[i]['tables'][T].get('headMark', '')}".strip() for i in c))
        at = [{} for _ in cols]
        for n, c in enumerate(cols):
            for i in c:
                for s in g.stops(i, T): at[n].setdefault(s["rid"], []).append(fmt(s))
        print(" " * 26 + "".join(f"{(g.tr[c[0]].get('trainNo') or 'ph')[:9]:<13}" for c in cols))
        for r in t.get("rows", []):
            if r.get("divider"): print("--", r.get("label", "")); continue
            print(f"{g.sn(r['stationId'])[:25]:<26}" + "".join(f"{','.join(at[n].get(r['rid'], []))[:12]:<13}" for n in range(len(cols))))

def template(key):
    g = Guide()
    for T in g.table(key):
        cols = g.columns(T); print(f"table: {T}\ntrains | " + " | ".join("+".join(g.tr[i].get("trainNo") or "?" for i in c) for c in cols))
        print("days | " + " | ".join("" for _ in cols) + "\nsigns | " + " | ".join("" for _ in cols))
        for r in g.tb[T].get("rows", []): print(f"-- {r.get('label', '')}" if r.get("divider") else f"{g.sn(r['stationId'])} | " + " | ".join("" for _ in cols))
        print()

CELL = re.compile(r"^(.*?)(\d{1,2}):?(\d\d)([ap]?)$")
def cell(c):
    """'c4:45p' -> ('c', '16:45'); no a/p is 24-hour; '-' or blank is no stop."""
    c = c.strip()
    if c in ("", "-", "--"): return None
    m = CELL.match(c)
    if not m: raise SystemExit(f"can't read the time {c!r}")
    h, n = int(m[2]), int(m[3])
    if m[4]: assert 1 <= h <= 12, c; h = h % 12 + (12 if m[4] == "p" else 0)
    assert h < 24 and n < 60, c
    return m[1].strip(), f"{h:02}:{n:02}"
def day_key(s): return re.sub(r"[^a-z]", "", re.sub(r"\bonly\b|\bdaily,? (?=except)", "", (s or "Daily").lower().replace("ex.", "except").replace("sat.", "saturday").replace("sun.", "sunday")))
def compare(*files):
    g, bad, n = Guide(), 0, 0
    def out(*a): nonlocal bad; bad += 1; print("  ", *a)
    for f in files:
        for block in re.split(r"(?m)^table:", open(f, encoding="utf-8").read())[1:]:
            L = [l for l in block.splitlines()]; T = g.table(L[0].strip())[0]; print(f"{g.tname(T)} {g.tb[T].get('title')} ({T})")
            cols, R, k, heads = g.columns(T), rows(g, T), 0, []
            for l in L[1:]:
                if not l.strip() or l.startswith(("--", "#")): continue
                name, *c = [x.strip() for x in l.split("|")]
                if name == "trains":
                    heads = c
                    if len(c) != len(cols): raise SystemExit(f"{len(c)} columns in the photo, {len(cols)} entered: " + " | ".join("+".join(g.label(i) for i in x) for x in cols))
                    for h, x in zip(c, cols):
                        got = [g.tr[i].get("trainNo") or "?" for i in x]
                        if h.split("+")[0] != got[0]: out(f"column {h}: the Desk has {'+'.join(got)} here")
                    continue
                if len(c) != len(cols): raise SystemExit(f"{name}: {len(c)} cells for {len(cols)} columns")
                if name in ("days", "signs"):
                    for h, v, x in zip(heads, c, cols):
                        lead = g.tr[x[0]]; have = lead.get("frequency", "Daily") if name == "days" else lead["tables"][T].get("headMark", "")
                        if v and (day_key(v) != day_key(have) if name == "days" else v != have): out(f"{h} {name}: page {v!r}, Desk {have!r}")
                    continue
                side = {"arr": "arr", "lve": "dep"}.get(name.split()[-1].strip("."))
                if k >= len(R): raise SystemExit(f"more rows in the photo than entered, from {name}")
                r = R[k]; k += 1; st = g.sn(r["stationId"])
                word = re.sub(r"[^a-z]", " ", name.lower()).split()[0]
                if word not in st.lower(): raise SystemExit(f"row {k}: page {name!r}, Desk {st!r}; the rows must be in the Desk's order")
                for h, v, x in zip(heads, c, cols):
                    n += 1; p = cell(v); have = [(i, s) for i in x for s in g.stops(i, T) if s["rid"] == r["rid"] and (s.get("arr") or s.get("dep"))]
                    if not p:
                        if have: out(f"{h} {st}: nothing on the page, Desk {', '.join(fmt(s) for _, s in have)}")
                        continue
                    hit = [(i, s) for i, s in have if p[1] in (s.get("arr"), s.get("dep"))]
                    if not hit: out(f"{h} {st}: page {v}, Desk {', '.join(fmt(s) for _, s in have) or 'blank'}"); continue
                    i, s = hit[0]
                    if (s.get("mark") or "") != p[0]: out(f"{h} {st}: sign on the page {p[0] or 'none'!r}, Desk {(s.get('mark') or 'none')!r}")
                    mine = [z for z in rows(g, T) if any(q["rid"] == z["rid"] for q in g.stops(i, T))]
                    if side and s.get(side) != p[1] and not (side == "dep" and s.get("arr") and mine and mine[-1]["rid"] in (r["rid"], mine[0]["rid"])):
                        out(f"{h} {st}: printed as {'arriving' if side == 'arr' else 'leaving'}, Desk has it {'leaving' if side == 'arr' else 'arriving'}")
                    if s.get("unconf"): out(f"{h} {st}: {v} is right but still marked as copied")
            if k < len(R): out(f"rows not in the photo: {', '.join(g.sn(r['stationId']) for r in R[k:])}")
    print(f"{n} cells checked, {bad} difference{'s' * (bad != 1)}")

def conflicts(key):
    g = Guide(); ids = sorted({i for T in g.table(key) for i in g.on(T) if not g.tr[i].get("copyOf")}); seed = f"{WS}/seed_now.json"; g.seed(seed)
    res, n = browser(g, seed, f"{WS}/conf.json", ",".join(ids)), 0
    for i in ids:
        for st in dict.fromkeys(s["stationId"] for s in g.tr[i].get("stops", [])):
            used = [u for u in res[i]["run"] if u["stationId"] == st]; times = {u[k] for u in used for k in ("arr", "dep") if u[k]}
            odd = [(s, t) for s in g.tr[i]["stops"] if s["stationId"] == st and not s.get("disp") for t in {s.get("arr"), s.get("dep")} - {None, ""} if t not in times]
            if not odd: continue
            n += 1; by = {}
            for s, t in odd: by.setdefault(t, []).append(g.tname(s["tableId"]))
            u = used[0] if used else {}; lone = (mins(u["arr"] or u["dep"]) if u else 0); alone = u and (not u["arr"] or not u["dep"] or u["arr"] == u["dep"])
            pair = [t for t in by if alone and 0 < gap(t, u["arr"] or u["dep"]) <= 15]
            print(f"{g.label(i)} at {g.sn(st)}: the run uses {'/'.join(x for x in (u.get('arr'), u.get('dep')) if x) or 'nothing'} from {', '.join(g.tname(k) for k in u.get('from', []))}; " + "; ".join(f"{t} on {', '.join(dict.fromkeys(v))}" for t, v in by.items()) + ("  (could be an arrive/leave pair)" if pair else ""))
    print(n, "to decide")

def match(rr=None):
    g = Guide(); real = [i for i, x in g.tr.items() if x.get("trainNo") and not x.get("copyOf")]
    for p, x in g.tr.items():
        if not x.get("placeholder") or x.get("copyOf") or (rr and x.get("rr") != rr): continue
        want = {(s["stationId"], t) for s in x.get("stops", []) for t in (s.get("arr"), s.get("dep")) if t}; found = []
        for i in real:
            y = g.tr[i]
            if y.get("rr") != x.get("rr"): continue
            hit = {st for st, t in want for s in y.get("stops", []) if s["stationId"] == st and not s.get("disp") for q in (s.get("arr"), s.get("dep")) if q and gap(q, t) <= 3}
            if hit: found.append((len(hit), i))
        found.sort(reverse=True); tot = len({st for st, _ in want})
        print(f"{p} {g.label(p)} | {x.get('frequency')} | " + ("; ".join(f"{g.label(i)} [{i}] {n} of {tot} stations, {g.tr[i].get('frequency')}" for n, i in found[:3]) or "no train entered yet"))

def verify(key=None):
    g = Guide(); g.seed(f"{WS}/seed_before.json", False); g.seed(f"{WS}/seed_after.json")
    b, a = browser(g, f"{WS}/seed_before.json", f"{WS}/before.json"), browser(g, f"{WS}/seed_after.json", f"{WS}/after.json", "-", ",".join(g.table(key)) if key else "")
    P = lambda r: {(i, x["text"]) for i, v in r.items() for x in v["problems"]}
    pb, pa = P(b), P(a)
    for w, d in (("NEW", pa - pb), ("GONE", pb - pa)):
        print(w, len(d)); [print("  ", g.label(i) if i in g.tr else i, t) for i, t in sorted(d)]
    print(f"{len(pa)} problems in all, no page errors")
    # links that point at trains that aren't there
    for i, x in g.tr.items():
        for side in ("throughFrom", "throughTo"):
            for l in x.get(side) or []:
                t = l.get("trainId") or l.get("phId")
                if t and t in g.TR and t not in g.tr: print(f"   {g.label(i)} still links to removed {t}")
        if x.get("copyOf") and x["copyOf"] not in g.tr: print(f"   {i} repeats a train that isn't there")

def plan():
    g = Guide(); e = json.load(open(f"{WS}/edits.json")); d = f"{WS}/out"; shutil.rmtree(d, ignore_errors=True); os.makedirs(d); ops, dels = [], []
    for kind, was in (("trains", g.TR), ("tables", g.TB)):
        for k, v in e[kind].items():
            p = {"path": f"sources/{g.guide}/{kind}/{k}"}; ver = {"ifVersion": was[k]["version"]} if k in was else {}
            if v is None: dels.append({"op": "delete", **p, **ver}); continue
            f = f"{d}/{kind}_{k}.json"; json.dump(v, open(f, "w"), ensure_ascii=False); ops.append({"op": "set", **p, "file_path": f, **ver})
    for n in range(0, len(ops), 50): print(f"write {n // 50 + 1}:", json.dumps(ops[n:n + 50]))
    if dels: print("delete:", json.dumps(dels))
    print(len(ops), "writes,", len(dels), "deletes")

if __name__ == "__main__":
    c = {f.__name__: f for f in (load, show, template, compare, conflicts, match, verify, plan)}
    if len(sys.argv) < 2 or sys.argv[1] not in c: raise SystemExit(__doc__)
    c[sys.argv[1]](*sys.argv[2:])
