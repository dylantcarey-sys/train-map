"""Load the April 1971 export and group trains into services per railroad."""
import csv, json, re, math
from collections import OrderedDict, defaultdict

EXPORT = '/home/claude/v68/export.csv'
STATIONS = '/home/claude/bg1224/stations_1220.csv'
RAILROADS = '/home/claude/v68/railroads.jsonl'
SOURCE = 'Official Guide Nov 1968'

def load_railroads():
    out = {}
    for line in open(RAILROADS):
        i = line.find('{')
        if i < 0: continue
        try: d = json.loads(line[i:])
        except Exception: continue
        d = d.get('data', d)
        if d.get('abbrev'): out[d['abbrev']] = d
    return out

def load_stations():
    st = {}
    for r in csv.DictReader(open(STATIONS)):
        try: st[r['StationID']] = (float(r['lat']), float(r['lon']), r['Name'], r['Town'], r['State'])
        except ValueError: pass
    return st

def load_trains():
    T = OrderedDict()
    for r in csv.DictReader(open(EXPORT)):
        if r['source'] != SOURCE: continue
        T.setdefault(r['train_id'], []).append(r)
    trains = {}
    for tid, rows in T.items():
        rows.sort(key=lambda x: int(x['stop_sequence']))
        x = rows[0]
        stops = [y for y in rows if y['section'] != 'Table only']
        tables = []
        for t in x['tables'].split('; '):
            no, _, title = t.partition(' — ')
            tables.append((no.strip(), title.strip()))
        trains[tid] = dict(
            id=tid, no=x['train_no'], name=x['train_name'], rr=x['rr'], freq=x['frequency'],
            tables=tables, tags=x['tags'], consist=x['consist'],
            cf=x['continues_from'], ca=x['continues_as'], xf=x['connects_from'], xt=x['connects_to'],
            through=x['through_service'], runs_with=x['runs_with'], run_lead=x['run_lead'],
            stops=[dict(sid=y['station_id'], name=y['station'], city=y['city'], state=y['state'],
                        arr=y['arrival'], dep=y['departure'], sec=y['stop_section'], role=y['stop_role'])
                   for y in stops],
        )
    return trains

LINK_RE = re.compile(r'^(.*?) at (.*?) \((STN-\d+|NEW-\d+)\)$')
def parse_links(s):
    out = []
    for part in [p.strip() for p in s.split('; ') if p.strip()]:
        m = LINK_RE.match(part)
        if m: out.append(dict(train=m.group(1), station=m.group(2), sid=m.group(3)))
        else: out.append(dict(train=part, station='', sid=''))
    return out

def is_daily(freq):
    f = freq.lower()
    return f.startswith('daily') or f == ''
