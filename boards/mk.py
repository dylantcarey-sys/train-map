import csv, json, re
from collections import defaultdict, Counter
rows = [r for r in csv.DictReader(open('/home/claude/v68/export.csv')) if r['section'] != 'Table only']
by = defaultdict(list)
for r in rows: by[r['train_id']].append(r)
for v in by.values(): v.sort(key=lambda r: int(r['stop_sequence']))
REN = {'New York (Grand Central Terminal)': 'Grand Central', 'New York (Pennsylvania Station)': 'Penn Station', 'New York-125th Street': '125th Street',
       'Boston (South Station)': 'Boston South Station', 'Springfield Union Station': 'Springfield', 'Norwalk and South Norwalk': 'South Norwalk',
       'Buffalo (Central Station)': 'Buffalo', 'Flatbush Avenue (Brooklyn)': 'Flatbush Avenue'}
nm = lambda r: REN.get(r['station'], r['station'])
nh_st = {r['station_id'] for r in rows if r['rr'] == 'NH'}
cnt = Counter(r['station_id'] for r in rows)
info = {}
for r in rows: info.setdefault(r['station_id'], dict(name=nm(r), city=r['city'], state=r['state']))
SKIPVIA = {'STN-00362'}   # 125th Street: every Grand Central train stops there
def via(stops, k=2):
    mid = sorted([i for i in range(len(stops)) if stops[i]['station_id'] not in SKIPVIA], key=lambda i: -cnt[stops[i]['station_id']])[:k]
    return [nm(stops[i]) for i in sorted(mid) if cnt[stops[i]['station_id']] > 40]
def links(s):
    out = []
    for p in [p.strip() for p in s.split(';') if p.strip()]:
        m = re.match(r'^(.*?) at (.*?) \((STN-\d+|NEW-\d+)\)$', p)
        out.append((m.group(1), m.group(3)) if m else (p, ''))
    return out
trains = {}; boards = defaultdict(list)
for tid, st in by.items():
    if not any(s['station_id'] in nh_st for s in st): continue
    x = st[0]
    tk = len(trains); trains[tid] = tk
    for i, s in enumerate(st):
        if s['station_id'] not in nh_st: continue
        if not (s['arrival'] or s['departure']): continue
        first, last = i == 0, i == len(st) - 1
        thf = [a for a, sid in links(x['continues_from']) if sid == s['station_id']]
        tht = [a for a, sid in links(x['continues_as']) if sid == s['station_id']]
        cf = [a for a, sid in links(x['connects_from']) if sid == s['station_id']]
        ct = [a for a, sid in links(x['connects_to']) if sid == s['station_id']]
        boards[s['station_id']].append(dict(
            t=tk, a=s['arrival'] if not first else '', d=s['departure'] if not last else '',
            ad=int(s['arrival_day'] or 1), dd=int(s['departure_day'] or 1),
            days=s['stop_frequency'] or x['frequency'] or 'Daily',
            fr=nm(x) if not first else '', to=nm(st[-1]) if not last else '',
            vf=via(st[1:i]) if i > 1 else [], vt=via(st[i + 1:-1]) if i < len(st) - 2 else [],
            mk=s['mark'], tf=thf, tt=tht, cf=cf, ct=ct, est=1 if s['time_ignored'] == 'yes' else 0))
TR = []
for tid, k in sorted(trains.items(), key=lambda a: a[1]):
    x = by[tid][0]
    TR.append(dict(id=tid, no=x['train_no'], nm=x['train_name'], rr=x['rr'], fq=x['frequency'], cars=x['consist'],
                   o=nm(by[tid][0]), e=nm(by[tid][-1]), tabs=[t.split(' — ')[0] for t in x['tables'].split('; ')]))
ST = [dict(id=s, n=info[s]['name'], c=info[s]['city'], s=info[s]['state'], k=len(boards[s])) for s in sorted(boards, key=lambda s: -len(boards[s]))]
cols = {r['rr']: r['rr_color'] for r in rows}
json.dump(dict(trains=TR, stations=ST, boards=boards, colors=cols), open('data.json', 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(TR), len(ST), sum(len(v) for v in boards.values()), [ (s['n'],s['k']) for s in ST[:12]])
