import sys
from data import *
import layouts, build
from engine import Diagram, disp_name
T=load_trains(); S=load_stations(); RR=load_railroads(); ST=build.station_rrs(T)
cfg=layouts.CFG[sys.argv[1]]
d=Diagram(cfg,T,S,RR,ST); d.select(); d.build_graph()
keys=set(n for n in d.adj if len(d.adj[n])!=2)
names={s['sid']:s['name'] for t in d.trains for s in t['stops']}
extra=sys.argv[2:]+list(cfg.get('nodes',{}).keys())
for e in extra: keys.add(d.sid_of(e))
seen=set()
for k in sorted(keys,key=lambda k:names[k]):
    for nb in d.adj[k]:
        if frozenset((k,nb)) in seen: continue
        ch=[k,nb]; seen.add(frozenset((k,nb)))
        while ch[-1] not in keys:
            nx=[x for x in d.adj[ch[-1]] if x!=ch[-2]]
            seen.add(frozenset((ch[-1],nx[0]))); ch.append(nx[0])
        print(f"{len(ch)-1:3d} gaps  {disp_name(names[ch[0]])} -> {disp_name(names[ch[-1]])}: {', '.join(disp_name(names[x]) for x in ch[1:-1])}")
