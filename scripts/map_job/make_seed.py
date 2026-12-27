#!/usr/bin/env python3
"""Build a Desk test seed ({"documents": {...}}) from database dumps.
Usage: make_seed.py out.json COLLECTION=DUMPFILE [COLLECTION=DUMPFILE ...]
Each DUMPFILE is a db_list/db_query as_file result (one JSON object per line, with id and data; other text on a line is skipped).
COLLECTION is the collection path the dump came from, e.g. sources/og-1968-11/trains or railroads."""
import json, sys
out, pairs = sys.argv[1], sys.argv[2:]
docs = {}
for p in pairs:
    col, f = p.split("=", 1)
    n = 0
    for line in open(f, encoding="utf-8"):
        i = line.find("{")
        if i < 0: continue
        try: d = json.loads(line[i:])
        except ValueError: continue
        if "id" not in d or "data" not in d: continue
        docs[f"{col}/{d['id']}"] = d["data"]; n += 1
    print(f"{col}: {n}")
json.dump({"documents": docs}, open(out, "w"))
print(f"{len(docs)} documents -> {out}")
