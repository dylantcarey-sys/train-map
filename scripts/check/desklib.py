"""Shared pieces for checking and editing one guide's tables outside the Desk (see README.md)."""
import copy, glob, json, os, random, re, string
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WS = os.environ.get("DESK_WS", "/home/claude/check")          # working folder, outside git

def mins(t): h, m = t.split(":"); return int(h) * 60 + int(m)
def gap(a, b): d = abs(mins(a) - mins(b)) % 1440; return min(d, 1440 - d)
def read_dump(f):
    out = {}
    for line in open(f, encoding="utf-8"):
        i = line.find("{")
        if i < 0: continue
        try: d = json.loads(line[i:])
        except ValueError: continue
        if "id" in d and "data" in d: out[d["id"]] = d
    return out
STN = {"STN-%05d" % r[0]: r[1] for r in json.load(open(os.path.join(ROOT, "desk", "stations.json")))}

class Guide:
    """One guide as last dumped (tr/tb) plus the edits made here. Edits go to copies; save() writes only what changed."""
    def __init__(self, ws=WS):
        self.ws = ws; self.guide = open(f"{ws}/guide").read().strip()
        self.TR, self.TB = read_dump(f"{ws}/trains.txt"), read_dump(f"{ws}/tables.txt")
        self.tr = {k: copy.deepcopy(d["data"]) for k, d in self.TR.items()}
        self.tb = {k: copy.deepcopy(d["data"]) for k, d in self.TB.items()}
        self.names = dict(STN)
        for k, d in json.load(open(f"{ws}/base.json"))["documents"].items():
            if k.startswith("newstations/"): self.names[k.split("/", 1)[1]] = d.get("name", "?")
        self.changed_from_dump = False
        pend = f"{ws}/edits.json"
        if os.path.exists(pend):                                 # edits already saved but not yet written to the Desk
            e = json.load(open(pend))
            for kind, box in (("trains", self.tr), ("tables", self.tb)):
                for k, v in e[kind].items():
                    if v is None: box.pop(k, None)
                    else: box[k] = v
    # ---- looking things up
    def sn(self, i): return self.names.get(i, i)
    def table(self, key):
        """A table by id, or by 'PC 14' (every table with that number)."""
        if key in self.tb: return [key]
        rr, _, no = key.partition(" ")
        r = [k for k, t in self.tb.items() if t.get("rr") == rr and str(t.get("tableNo")) == no]
        if not r: raise SystemExit(f"no table {key!r}")
        return sorted(r, key=lambda k: int(re.sub(r"\D", "", str(self.tb[k].get("page") or 0)) or 0))
    def tname(self, T): t = self.tb.get(T); return f"{t.get('rr')} {t.get('tableNo') or 'p.' + str(t.get('page'))}" if t else T
    def label(self, i): x = self.tr[i]; return f"{x.get('rr')} {x.get('trainNo') or '(' + (x.get('description') or 'no number')[:50] + ')'}"
    def on(self, T): return sorted((i for i, x in self.tr.items() if T in (x.get("tables") or {})), key=lambda i: self.tr[i]["tables"][T].get("order", 0))
    def stops(self, i, T):
        """The train's stops on a table as the Desk shows them (a repeat column's are the original's)."""
        x = self.tr[i]
        if not x.get("copyOf"): return [s for s in x.get("stops", []) if s.get("tableId") == T]
        o, e, out = self.tr.get(x["copyOf"], {}), x["tables"][T], []
        cm, only = e.get("cellMarks") or {}, e.get("onlyRows")
        for s in o.get("stops", []):
            if s.get("tableId") != T: continue
            for rid in [s["rid"]] + [r for r, f in (e.get("rowFrom") or {}).items() if f == s["rid"] and r != s["rid"]]:
                if only is None or rid in only: out.append({**s, "rid": rid, **({"mark": cm[rid]} if rid in cm else {})})
        return out
    def columns(self, T):
        """[[train ids]]: each printed column's lead train, then the trains put in its column."""
        ids = self.on(T); lead = {}
        for i in ids:
            j, seen = i, set()
            while (c := self.tr[j]["tables"][T].get("col")) and c in ids and c not in seen and c != j: seen.add(j); j = c
            lead[i] = j
        return [[i] + [k for k in ids if lead[k] == i and k != i] for i in ids if lead[i] == i]
    # ---- editing
    def train(self, i): return self.tr[i]
    def new_id(self):
        while (i := "".join(random.choices(string.ascii_lowercase + string.digits, k=8))) in self.tr: pass
        return i
    def note(self, i, text):
        x = self.tr[i]
        if text not in (x.get("notes") or ""): x["notes"] = ((x.get("notes") or "").rstrip() + "\n" + text).strip()
    def link(self, a, b, station, kind="conn", days=None):
        """a runs into (kind 'cars') or connects to (kind 'conn') b at a station; both trains get the link."""
        for me, other, side in ((a, b, "throughTo"), (b, a, "throughFrom")):
            o = self.tr[other]; c = {"rr": o["rr"], "trainNo": o.get("trainNo", ""), "trainId": other, "stationId": station}
            if kind == "conn": c["kind"] = "conn"
            if days: c["days"] = days
            lst = self.tr[me].setdefault(side, [])
            lst[:] = [l for l in lst if not (l.get("trainId") == other and l.get("stationId", "") == station)] + [c]
    def merge(self, ph, real):
        """A placeholder turns out to be a real train: its stops, tables and links move over, and it goes."""
        p, k = self.tr[ph], self.tr[real]
        assert p.get("placeholder"), f"{ph} isn't a placeholder"
        both = set(p.get("tables", {})) & set(k.get("tables", {}))
        assert not both, f"{self.label(real)} is already on {[self.tname(t) for t in both]}"
        k.setdefault("tables", {}).update(p.get("tables", {})); k["stops"] = k.get("stops", []) + p.get("stops", [])
        hit = lambda l: ph in (l.get("trainId"), l.get("phId"))
        for side in ("throughFrom", "throughTo"): k[side] = (k.get(side) or []) + (p.get(side) or [])
        for i, x in self.tr.items():
            if i == ph: continue
            for side in ("throughFrom", "throughTo"):
                if side not in x: continue
                seen, out = set(), []
                for l in x[side]:
                    if hit(l): l.update(rr=k["rr"], trainNo=k.get("trainNo", ""), trainId=real); l.pop("phId", None)
                    key = (l.get("trainId") or f"{l.get('rr')}|{l.get('trainNo')}", l.get("stationId", ""), l.get("kind", "cars"), l.get("days", ""))
                    if l.get("trainId") != i and key not in seen: seen.add(key); out.append(l)
                x[side] = out
            if x.get("copyOf") == ph: x.update(copyOf=real, setupOf=real, trainNo=k.get("trainNo", ""), rr=k["rr"])
            for e in (x.get("tables") or {}).values():
                if e.get("col") == ph: e["col"] = real
        del self.tr[ph]
    def save(self):
        """Keep the edits in the working folder. `check.py plan` then lists what to write to the Desk."""
        e = {}
        for kind, now, was in (("trains", self.tr, self.TR), ("tables", self.tb, self.TB)):
            e[kind] = {k: v for k, v in now.items() if k not in was or v != was[k]["data"]}
            e[kind].update({k: None for k in was if k not in now})
        json.dump(e, open(f"{self.ws}/edits.json", "w"), ensure_ascii=False)
        print(f"{sum(v is not None for b in e.values() for v in b.values())} documents changed, {sum(v is None for b in e.values() for v in b.values())} removed")
    def seed(self, path, edited=True):
        s = json.load(open(f"{self.ws}/base.json")); d = s["documents"]; pre = f"sources/{self.guide}/"
        for k in [k for k in d if k.startswith((pre + "trains/", pre + "tables/"))]: del d[k]
        for kind, now, was in (("trains", self.tr, self.TR), ("tables", self.tb, self.TB)):
            for k, v in (now.items() if edited else ((k, x["data"]) for k, x in was.items())): d[f"{pre}{kind}/{k}"] = v
        json.dump(s, open(path, "w"))
