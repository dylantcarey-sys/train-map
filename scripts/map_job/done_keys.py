#!/usr/bin/env python3
"""Which railroads are marked done (Guide sheet Done = Y, rrpages `sheetDone` "y") in each guide, against the last map build.
Usage: done_keys.py GUIDE=RRPAGES_DUMP [GUIDE=RRPAGES_DUMP ...]   (prints JSON: done, new, state file path)
         done_keys.py --save GUIDE=... ...                        (writes the current set to state.json after a build)"""
import json, os, sys
args = sys.argv[1:]; save = args and args[0] == "--save"
if save: args = args[1:]
state_f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")
done = set()
for p in args:
    g, f = p.split("=", 1)
    for line in open(f, encoding="utf-8"):
        i = line.find("{")
        if i < 0: continue
        try: d = json.loads(line[i:])
        except ValueError: continue
        if isinstance(d.get("data"), dict) and str(d["data"].get("sheetDone", "")).lower() == "y": done.add(f"{g}|{d['id']}")
old = set(json.load(open(state_f)).get("done", [])) if os.path.exists(state_f) else set()
if save:
    json.dump({"done": sorted(done)}, open(state_f, "w"), indent=1); print(f"saved {len(done)} -> {state_f}")
else:
    print(json.dumps({"done": len(done), "new": sorted(done - old), "state": state_f}))
