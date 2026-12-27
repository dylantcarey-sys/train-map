"""Vignelli-style diagram engine: services -> reduced track graph -> octilinear layout -> SVG."""
import math, re, heapq
from collections import defaultdict, OrderedDict
from data import load_trains, load_stations, load_railroads, parse_links, is_daily

FONT = "'Helvetica Neue', Helvetica, Arimo, 'Liberation Sans', Arial, sans-serif"
CW = 0.56  # average char width / font size (Helvetica/Arimo)

def esc(s):
    return (s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')

def tw(s, fs, bold=False):
    w = 0
    for ch in s:
        if ch in 'iljtf.,:;|!\'() ': w += 0.30
        elif ch in 'mwMW': w += 0.86
        elif ch.isupper() or ch.isdigit(): w += 0.66 if ch.isupper() else 0.56
        else: w += 0.54
    return w * fs * (1.06 if bold else 1.0)

def days_per_week(freq):
    f = (freq or '').lower()
    if not f or f.startswith('daily except'): return 6 if 'except' in f else 7
    if f.startswith('daily'): return 7
    if 'alternate' in f: return 3.5
    if 'monday through friday' in f: return 5
    names = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
    n = sum(1 for d in names if d in f)
    return n or 1

def short_freq(freq):
    f = freq or ''
    if days_per_week(f) >= 7: return ''
    ab = {'Monday': 'Mon', 'Tuesday': 'Tue', 'Wednesday': 'Wed', 'Thursday': 'Thu', 'Friday': 'Fri', 'Saturday': 'Sat', 'Sunday': 'Sun'}
    if 'Alternate' in f: return 'alternate days'
    if 'Monday through Friday' in f: return 'Mon–Fri'
    if f.startswith('Daily except'):
        return 'exc. ' + '/'.join(ab[d] for d in ab if d in f)
    ds = [ab[d] for d in ab if d in f]
    return '/'.join(ds) if ds else f

def geo_dist(a, b):
    (la1, lo1), (la2, lo2) = a, b
    x = (lo2 - lo1) * math.cos(math.radians((la1 + la2) / 2))
    return math.hypot(x, la2 - la1) * 111.0

def disp_name(n):
    return re.sub(r'\s*\(.*?\)\s*', '', n).strip() or n

def octi(p, q, mode='d'):
    """Octilinear path p->q with at most one bend. mode 'd' = diagonal first, 's' = straight first."""
    (x1, y1), (x2, y2) = p, q
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 or dy == 0 or abs(abs(dx) - abs(dy)) < 1e-9:
        return [p, q]
    m = min(abs(dx), abs(dy))
    sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    if mode == 'd':
        b = (x1 + sx * m, y1 + sy * m)
    else:
        if abs(dx) > abs(dy): b = (x2 - sx * m, y1)
        else: b = (x1, y2 - sy * m)
    return [p, b, q]

def poly_len(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))

def point_at(pts, d):
    for i in range(len(pts) - 1):
        L = math.dist(pts[i], pts[i + 1])
        if d <= L or i == len(pts) - 2:
            t = 0 if L == 0 else min(1, d / L)
            return ((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t), i)
        d -= L

def norm(v):
    L = math.hypot(*v) or 1
    return (v[0] / L, v[1] / L)

def offset_poly(pts, off):
    if off == 0: return list(pts)
    out = []
    n = len(pts)
    for i in range(n):
        if i == 0: d = norm((pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])); nv = (-d[1], d[0]); k = 1
        elif i == n - 1: d = norm((pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1])); nv = (-d[1], d[0]); k = 1
        else:
            d1 = norm((pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
            d2 = norm((pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]))
            n1 = (-d1[1], d1[0]); n2 = (-d2[1], d2[0])
            nv = norm((n1[0] + n2[0], n1[1] + n2[1]))
            k = 1 / max(0.3, (nv[0] * n1[0] + nv[1] * n1[1]))
        out.append((pts[i][0] + nv[0] * off * k, pts[i][1] + nv[1] * off * k))
    return out

def path_d(pts):
    return 'M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in pts)

def text_color(hexc):
    h = hexc.lstrip('#')
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return '#111' if (0.299 * r + 0.587 * g + 0.114 * b) > 165 else '#fff'


class Diagram:
    def __init__(self, cfg, T, S, RR, allstation_rrs):
        self.cfg, self.T, self.S, self.RR = cfg, T, S, RR
        self.rr = cfg['rr']
        self.allst = allstation_rrs
        self.warn = []
        self.odd = []

    # ---------- data ----------
    def select(self):
        cfg = self.cfg
        trains = []
        for t in self.T.values():
            if t['rr'] != self.rr: continue
            if cfg.get('exclude') and cfg['exclude'](t): continue
            if 'mixed' in t['tags']:
                self.odd.append(f"{t['id']}: mixed train left off"); continue
            stops = []
            mg = cfg.get('merge', {})
            for s in t['stops']:
                if s['sid'] in mg: s = dict(s, sid=mg[s['sid']])
                if s['sid'] not in self.S:
                    self.odd.append(f"{t['id']}: {s['name']} has no coordinates (left off)"); continue
                if stops and stops[-1]['sid'] == s['sid']:
                    continue   # same station printed twice (arrival row and departure row)
                stops.append(s)
            # drop untimed stops at either end that sit far from their neighbour (e.g. Laguna, NM after Los Angeles)
            while len(stops) > 2 and not (stops[-1]['arr'] or stops[-1]['dep']) and geo_dist(self.S[stops[-1]['sid']][:2], self.S[stops[-2]['sid']][:2]) > 300:
                self.odd.append(f"{t['id']}: last stop {stops[-1]['name']}, {stops[-1]['state']} has no time and is {int(geo_dist(self.S[stops[-1]['sid']][:2], self.S[stops[-2]['sid']][:2]))} km from {stops[-2]['name']} (left off)")
                stops.pop()
            if len(stops) < 2: continue
            t = dict(t); t['stops'] = stops
            trains.append(t)
        self.trains = trains
        # services
        groups = cfg['services']
        bynum = {}
        for g in groups:
            for n in g['trains']: bynum[n] = g['key']
        svc = OrderedDict((g['key'], dict(g, members=[])) for g in groups)
        for t in trains:
            k = bynum.get(t['id']) or bynum.get(t['no'])
            if not k:
                self.warn.append(f"unassigned train {t['id']} {t['name']} {t['stops'][0]['city']}-{t['stops'][-1]['city']}")
                continue
            svc[k]['members'].append(t)
        for k in [k for k, v in svc.items() if not v['members']]:
            self.warn.append(f'service {k} has no trains'); del svc[k]
        self.svc = svc

    # ---------- graph ----------
    def build_graph(self):
        S = self.S
        pos = lambda sid: S[sid][:2]
        seqs = [[s['sid'] for s in t['stops']] for t in self.trains]
        edges = set()
        for q in seqs:
            for a, b in zip(q, q[1:]):
                if a != b: edges.add(frozenset((a, b)))
        idx = [dict((s, i) for i, s in enumerate(q)) for q in seqs]
        keep = set()
        for e in edges:
            a, b = tuple(e)
            red = False
            for q, ix in zip(seqs, idx):
                if a in ix and b in ix and abs(ix[a] - ix[b]) > 1:
                    i, j = sorted((ix[a], ix[b]))
                    sub = q[i:j + 1]
                    L = sum(geo_dist(pos(sub[k]), pos(sub[k + 1])) for k in range(len(sub) - 1))
                    if L <= 1.6 * geo_dist(pos(a), pos(b)) + 5:
                        red = True; break
            if not red: keep.add(e)
        for e in self.cfg.get('drop_edges', []):
            keep.discard(frozenset(self.sid_of(x) for x in e))
        for e in self.cfg.get('add_edges', []):
            keep.add(frozenset(self.sid_of(x) for x in e))
        adj = defaultdict(set)
        for e in keep:
            a, b = tuple(e); adj[a].add(b); adj[b].add(a)
        self.adj = adj

        def sp(a, b):
            dist = {a: 0}; prev = {}; h = [(0, a)]
            while h:
                d, u = heapq.heappop(h)
                if u == b: break
                if d > dist[u]: continue
                for v in adj[u]:
                    nd = d + geo_dist(pos(u), pos(v))
                    if nd < dist.get(v, 1e18): dist[v] = nd; prev[v] = u; heapq.heappush(h, (nd, v))
            if b not in dist: return None
            p = [b]
            while p[-1] != a: p.append(prev[p[-1]])
            return p[::-1]
        for t in self.trains:
            full = [t['stops'][0]['sid']]
            for a, b in zip([s['sid'] for s in t['stops']], [s['sid'] for s in t['stops']][1:]):
                if a == b: continue
                p = sp(a, b)
                if not p: self.warn.append(f'no path {t["id"]} {a}-{b}'); p = [a, b]
                full += p[1:]
            t['path'] = full
            t['stopset'] = set(s['sid'] for s in t['stops'])

    def sid_of(self, name):
        if name.startswith('STN-') or name.startswith('NEW-'): return name
        for exact in (True, False):
            for t in self.trains:
                for s in t['stops']:
                    if s['name'] == name or (not exact and disp_name(s['name']) == name): return s['sid']
        raise KeyError(name)

    # ---------- layout ----------
    def layout(self):
        cfg = self.cfg; U = cfg.get('unit', 30)
        adj = self.adj
        keys = set(n for n in adj if len(adj[n]) != 2)
        for nm in cfg['nodes']:
            keys.add(self.sid_of(nm))
        self.names = {}
        for t in self.trains:
            for s in t['stops']: self.names[s['sid']] = s['name']
        npos = {}
        for nm, xy in cfg['nodes'].items():
            npos[self.sid_of(nm)] = (xy[0] * U, xy[1] * U)
        missing = [k for k in keys if k not in npos]
        for k in missing:
            la, lo = self.S[k][:2]
            self.warn.append(f"key node without position: {self.names.get(k, k)} ({la:.2f},{lo:.2f}) deg {len(adj[k])}")
        # chains
        chains = []
        seen = set()
        for k in keys:
            for nb in adj[k]:
                if frozenset((k, nb)) in seen: continue
                ch = [k, nb]; seen.add(frozenset((k, nb)))
                while ch[-1] not in keys:
                    nxt = [x for x in adj[ch[-1]] if x != ch[-2]]
                    if not nxt: break
                    seen.add(frozenset((ch[-1], nxt[0]))); ch.append(nxt[0])
                chains.append(ch)
        self.pos = {}
        self.chains = []
        for ch in chains:
            a, b = ch[0], ch[-1]
            if a not in npos or b not in npos: continue
            A, B = npos[a], npos[b]
            # canonical direction: west->east, else north->south
            if (B[0] < A[0] - 1e-6) or (abs(B[0] - A[0]) < 1e-6 and B[1] < A[1]):
                ch = ch[::-1]; a, b, A, B = b, a, B, A
            nA, nB = disp_name(self.names.get(a, a)), disp_name(self.names.get(b, b))
            ck = f'{nA}|{nB}'
            mid = disp_name(self.names.get(ch[1], '')) if len(ch) > 2 else ''
            if mid and f'{ck}|{mid}' in cfg.get('via', {}): ck = f'{ck}|{mid}'
            via = cfg.get('via', {}).get(ck) or cfg.get('via', {}).get(f'{nB}|{nA}')
            if via:
                vv = [(x * U, y * U) for x, y in via]
                if cfg.get('via', {}).get(f'{nB}|{nA}') and not cfg.get('via', {}).get(ck): vv = vv[::-1]
                pts = [A]
                for w in vv + [B]: pts += octi(pts[-1], w, cfg.get('bend', {}).get(ck, 'd'))[1:]
            else:
                pts = octi(A, B, cfg.get('bend', {}).get(ck, cfg.get('bend', {}).get(ck.rsplit('|', 1)[0] if ck.count('|') > 1 else ck, cfg.get('bend_default', 'd'))))
            # dedupe collinear
            L = poly_len(pts)
            n = len(ch) - 1
            sp = cfg.get('spacing', {}).get(ck)
            for i, s in enumerate(ch):
                if s in npos: self.pos[s] = npos[s]
                else:
                    p, _ = point_at(pts, L * i / n)
                    self.pos[s] = p
            if n > 1 and L / n < cfg.get('min_gap', 16):
                self.warn.append(f'tight chain {ck}: {n} gaps over {L:.0f}px ({L / n:.1f}px)')
            self.chains.append(dict(key=ck, nodes=ch, pts=pts, edges=set(frozenset((ch[i], ch[i + 1])) for i in range(n))))
        self.edge_chain = {}
        for ci, c in enumerate(self.chains):
            for e in c['edges']: self.edge_chain[e] = ci

    # ---------- services on chains ----------
    def assign(self):
        order = list(self.svc.keys())
        on = defaultdict(set)       # chain -> services
        self.svc_chains = defaultdict(set)
        self.svc_daily = defaultdict(dict)  # svc -> chain -> bool
        self.svc_stops = defaultdict(set)
        self.svc_nodes = defaultdict(set)
        for k, v in self.svc.items():
            for t in v['members']:
                d = days_per_week(t['freq']) >= 6
                self.svc_stops[k] |= t['stopset']
                for a, b in zip(t['path'], t['path'][1:]):
                    ci = self.edge_chain.get(frozenset((a, b)))
                    if ci is None: continue
                    on[ci].add(k); self.svc_chains[k].add(ci)
                    self.svc_daily[k][ci] = self.svc_daily[k].get(ci, False) or d
                self.svc_nodes[k] |= set(t['path'])
        self.on = on
        gap = self.cfg.get('gap', 6)
        self.offs = {}
        flips = set(self.cfg.get('flip', []))
        orders = self.cfg.get('order', {})
        for ci, ss in on.items():
            ck = self.chains[ci]['key']
            lst = sorted(ss, key=order.index)
            if ck in orders:
                o = orders[ck]
                lst = [x for x in o if x == '_' or x in ss] + [x for x in sorted(ss, key=order.index) if x not in o]
            if ck in flips: lst = lst[::-1]
            n = len(lst)
            for i, k in enumerate(lst):
                if k == '_': continue
                self.offs[(ci, k)] = (i - (n - 1) / 2) * gap
        # bundle half-width at each node (from the real lane offsets)
        self.half = defaultdict(float)
        for ci, ss in on.items():
            hw = max(abs(self.offs[(ci, k)]) for k in ss) + self.cfg.get('lw', 4.5) / 2
            for nd in self.chains[ci]['nodes']:
                self.half[nd] = max(self.half[nd], hw)

    def lane_point(self, ci, k, sid):
        c = self.chains[ci]
        off = self.offs[(ci, k)]
        i = c['nodes'].index(sid)
        # find point on offset polyline nearest to station position
        P = self.pos[sid]
        op = offset_poly(c['pts'], off)
        best = None
        for j in range(len(op) - 1):
            a, b = op[j], op[j + 1]
            # project P (shifted by normal) onto segment
            ax, ay = a; bx, by = b
            vx, vy = bx - ax, by - ay
            L2 = vx * vx + vy * vy or 1
            t = max(0, min(1, ((P[0] - ax) * vx + (P[1] - ay) * vy) / L2))
            q = (ax + vx * t, ay + vy * t)
            d = math.dist(q, P)
            if best is None or d < best[0]: best = (d, q)
        return best[1]

    # ---------- render ----------
    def render(self):
        cfg = self.cfg
        lw = cfg.get('lw', 4.5)
        out_lines, out_dots, out_lbl, out_tags, out_svc, out_stub = [], [], [], [], [], []
        self.bbox_pts = []
        # lines
        for k, v in self.svc.items():
            col = v['color']
            for ci in sorted(self.svc_chains[k]):
                c = self.chains[ci]
                # trim the lane to the stretch the service actually covers on this chain
                nodes = c['nodes']
                cov = [i for i in range(len(nodes) - 1) if any(frozenset((nodes[i], nodes[i + 1])) in self._svc_edges(k) for _ in [0])]
                if not cov: continue
                op = offset_poly(c['pts'], self.offs[(ci, k)])
                daily = self.svc_daily[k].get(ci, True)
                w = lw if daily else lw * 0.42
                dash = '' if daily or not cfg.get('dash_infrequent') else ''
                i0, i1 = min(cov), max(cov) + 1
                if i0 == 0 and i1 == len(nodes) - 1:
                    pts = op
                else:
                    pts = self._subpoly(op, c, i0, i1, k, ci)
                out_lines.append(f'<path class="ln" d="{path_d(pts)}" stroke="{col}" stroke-width="{w:.1f}" fill="none" stroke-linejoin="round" stroke-linecap="round"/>')
                self.bbox_pts += pts
            # connectors at key nodes between consecutive chains
            for t in v['members']:
                p = t['path']
                for i in range(1, len(p) - 1):
                    c1 = self.edge_chain.get(frozenset((p[i - 1], p[i])))
                    c2 = self.edge_chain.get(frozenset((p[i], p[i + 1])))
                    if c1 is None or c2 is None or c1 == c2: continue
                    a = self.lane_point(c1, k, p[i]); b = self.lane_point(c2, k, p[i])
                    if math.dist(a, b) > 0.5:
                        daily = self.svc_daily[k].get(c1, True) and self.svc_daily[k].get(c2, True)
                        w = lw if daily else lw * 0.42
                        out_lines.append(f'<path class="ln cn" d="{path_d([a, b])}" stroke="{col}" stroke-width="{w:.1f}" fill="none" stroke-linecap="round"/>')
        # stations
        stations = set()
        for k in self.svc: stations |= (self.svc_stops[k] & set(self.pos))
        majors = set(self.sid_of(n) for n in cfg.get('major', []))
        sides = {self.sid_of(n): s for n, s in cfg.get('side', {}).items()}
        rename = {self.sid_of(n): s for n, s in cfg.get('rename', {}).items()}
        hide = set(self.sid_of(n) for n in cfg.get('hide_label', []))
        lbl_off = {self.sid_of(n): xy for n, xy in cfg.get('label_dxdy', {}).items()}
        fs = cfg.get('fs', 11)
        dn = {}
        for s in stations:
            dn[s] = rename.get(s, disp_name(self.names[s]))
        # duplicates: keep parentheticals
        cnt = defaultdict(int)
        for s in stations: cnt[dn[s]] += 1
        for s in stations:
            if cnt[dn[s]] > 1 and s not in rename: dn[s] = self.names[s]
        cnt = defaultdict(int)
        for s in stations: cnt[dn[s]] += 1
        ST = {'TN': 'Tenn.', 'MS': 'Miss.', 'IL': 'Ill.', 'IA': 'Iowa', 'AL': 'Ala.', 'KS': 'Kans.', 'MO': 'Mo.', 'TX': 'Tex.',
              'CA': 'Calif.', 'NM': 'N.M.', 'NY': 'N.Y.', 'PA': 'Pa.', 'OH': 'Ohio', 'IN': 'Ind.', 'MI': 'Mich.', 'MA': 'Mass.',
              'CT': 'Conn.', 'NJ': 'N.J.', 'MD': 'Md.', 'VA': 'Va.', 'GA': 'Ga.', 'KY': 'Ky.', 'WV': 'W.Va.', 'OK': 'Okla.',
              'CO': 'Colo.', 'AZ': 'Ariz.', 'NC': 'N.C.', 'SC': 'S.C.', 'LA': 'La.', 'DE': 'Del.', 'RI': 'R.I.'}
        for s in stations:
            if cnt[dn[s]] > 1 and s not in rename:
                stt = self.S[s][4]; dn[s] = f"{dn[s]}, {ST.get(stt, stt)}"
        self.dn = dn
        for s in sorted(stations, key=lambda x: (x in majors)):
            P = self.pos[s]
            lanes = []
            for k in self.svc:
                if s in self.svc_stops[k]:
                    for ci in self.svc_chains[k]:
                        if s in self.chains[ci]['nodes'] and self._covers(k, ci, s):
                            lanes.append(self.lane_point(ci, k, s))
            # station marker
            inter = bool(self._other_rrs(s))
            if s in majors or len(set(round(x) for x, y in lanes)) + len(set(round(y) for x, y in lanes)) > 2 and self._is_key(s):
                xs = [p[0] for p in lanes] + [P[0]]; ys = [p[1] for p in lanes] + [P[1]]
                r = 5.2 if s in majors else 4
                x0, x1, y0, y1 = min(xs) - r, max(xs) + r, min(ys) - r, max(ys) + r
                out_dots.append(f'<rect class="st" x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" height="{y1 - y0:.1f}" rx="{r:.1f}" fill="#fff" stroke="#111" stroke-width="{2 if s in majors else 1.5}"/>')
            else:
                seen = set()
                for (x, y) in lanes:
                    key = (round(x, 1), round(y, 1))
                    if key in seen: continue
                    seen.add(key)
                    out_dots.append(f'<circle class="st" cx="{x:.1f}" cy="{y:.1f}" r="{lw * 0.42:.2f}" fill="#fff" stroke="#111" stroke-width="0.9"/>')
            if s in hide: continue
            # label
            side = sides.get(s) or self._default_side(s)
            hw0 = self.half.get(s, lw / 2)
            if self._is_diag(s) and side in ('r', 'l', 't', 'b'): hw0 *= 1.42
            hw = hw0 + (5 if s in majors else 3.5)
            if s in majors: hw += 1
            name = dn[s]
            bold = s in majors
            f = fs + (1.5 if bold else 0)
            dx, dy = lbl_off.get(s, (0, 0))
            tags = self._other_rrs(s)
            out_lbl.append(self._label(P, side, hw, name, f, bold, tags, dx, dy, s))
        # service end labels
        out_svc = self._svc_labels()
        out_stub = self._stubs()
        U = cfg.get('unit', 30)
        out_txt = []
        for (gx, gy, txt, o) in cfg.get('texts', []):
            st = ' font-style="italic"' if o.get('italic') else ''
            out_txt.append(f'<g class="lbl" data-name="{esc(txt)}"><text x="{gx * U:.1f}" y="{gy * U:.1f}" font-size="{o.get("fs", 9.5)}" fill="#555"{st} text-anchor="{o.get("anchor", "middle")}">{esc(txt)}</text></g>')
        self.body = '\n'.join(out_lines + out_stub + out_dots + out_lbl + out_svc + out_txt)

    def _svc_edges(self, k):
        if not hasattr(self, '_se'): self._se = {}
        if k not in self._se:
            es = set()
            for t in self.svc[k]['members']:
                for a, b in zip(t['path'], t['path'][1:]): es.add(frozenset((a, b)))
            self._se[k] = es
        return self._se[k]

    def _covers(self, k, ci, s):
        nodes = self.chains[ci]['nodes']; i = nodes.index(s)
        es = self._svc_edges(k)
        return (i > 0 and frozenset((nodes[i - 1], s)) in es) or (i < len(nodes) - 1 and frozenset((s, nodes[i + 1])) in es)

    def _subpoly(self, op, c, i0, i1, k, ci):
        nodes = c['nodes']
        a = self.lane_point(ci, k, nodes[i0]); b = self.lane_point(ci, k, nodes[i1])
        # walk op from a to b
        L = poly_len(op)
        def proj(p):
            best = (1e18, 0); acc = 0
            for j in range(len(op) - 1):
                u, v = op[j], op[j + 1]; vx, vy = v[0] - u[0], v[1] - u[1]; L2 = vx * vx + vy * vy or 1
                t = max(0, min(1, ((p[0] - u[0]) * vx + (p[1] - u[1]) * vy) / L2))
                q = (u[0] + vx * t, u[1] + vy * t); d = math.dist(p, q)
                if d < best[0]: best = (d, acc + math.sqrt(L2) * t)
                acc += math.sqrt(L2)
            return best[1]
        da, db = proj(a), proj(b)
        pts = [point_at(op, da)[0]]
        acc = 0
        for j in range(len(op) - 1):
            acc += math.dist(op[j], op[j + 1])
            if da < acc < db: pts.append(op[j + 1])
        pts.append(point_at(op, db)[0])
        return pts

    def _is_key(self, s):
        return len(self.adj[s]) != 2

    def _is_diag(self, s):
        for c in self.chains:
            if s in c['nodes'] and s not in (c['nodes'][0], c['nodes'][-1]):
                P = self.pos[s]; pts = c['pts']
                for j in range(len(pts) - 1):
                    a, b = pts[j], pts[j + 1]
                    vx, vy = b[0] - a[0], b[1] - a[1]; L2 = vx * vx + vy * vy or 1
                    t = max(0, min(1, ((P[0] - a[0]) * vx + (P[1] - a[1]) * vy) / L2))
                    if math.dist(P, (a[0] + vx * t, a[1] + vy * t)) < 0.5:
                        return abs(vx) > 1e-6 and abs(vy) > 1e-6
        return False

    def _default_side(self, s):
        for c in self.chains:
            if s in c['nodes']:
                i = c['nodes'].index(s)
                pts = c['pts']
                P = self.pos[s]
                # direction of segment containing P
                best = None
                for j in range(len(pts) - 1):
                    a, b = pts[j], pts[j + 1]
                    vx, vy = b[0] - a[0], b[1] - a[1]; L2 = vx * vx + vy * vy or 1
                    t = max(0, min(1, ((P[0] - a[0]) * vx + (P[1] - a[1]) * vy) / L2))
                    d = math.dist(P, (a[0] + vx * t, a[1] + vy * t))
                    if best is None or d < best[0]: best = (d, vx, vy)
                _, vx, vy = best
                cs = self.cfg.get('chain_side', {}).get(c['key'])
                if cs: return cs
                if abs(vy) < 1e-6: return self.cfg.get('hside', 'ne')
                return 'r'
        return 'r'

    def _other_rrs(self, s):
        if not hasattr(self, '_orr'): self._orr = {}
        if s not in self._orr:
            d = self.allst.get(s, {})
            lst = [r for r, n in sorted(d.items(), key=lambda a: -a[1]) if r != self.rr and r not in self.cfg.get('skip_tags', [])]
            self._orr[s] = lst
        return self._orr[s]

    def _tag_svg(self, x, y, rr, fs):
        col = (self.RR.get(rr) or {}).get('color') or '#777'
        w = tw(rr, fs, True) + 6
        return (f'<rect x="{x:.1f}" y="{y - fs + 1:.1f}" width="{w:.1f}" height="{fs + 3:.1f}" rx="2" fill="{col}"/>'
                f'<text x="{x + w / 2:.1f}" y="{y + 0.5:.1f}" font-size="{fs}" font-weight="700" fill="{text_color(col)}" text-anchor="middle">{esc(rr)}</text>', w)

    def _label(self, P, side, hw, name, f, bold, tags, dx, dy, sid):
        x, y = P[0] + dx, P[1] + dy
        fw = ' font-weight="700"' if bold else ''
        tfs = 8
        maxtags = self.cfg.get('max_tags', 6)
        more = len(tags) - maxtags
        tags = tags[:maxtags]
        W = tw(name, f, bold) * (1.07 if bold else 1.02)
        parts = []
        if side in ('r', 'l'):
            ty = y + f * 0.35
            if side == 'r':
                tx = x + hw + 2
                parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="{f}"{fw}>{esc(name)}</text>')
                cx = tx + W + 4
                for r in tags:
                    sv, w = self._tag_svg(cx, ty - 0.5, r, tfs); parts.append(sv); cx += w + 2
                if more > 0: parts.append(f'<text x="{cx:.1f}" y="{ty:.1f}" font-size="{tfs}" fill="#555">+{more}</text>')
            else:
                tx = x - hw - 2
                parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="{f}"{fw} text-anchor="end">{esc(name)}</text>')
                cx = tx - W - 4
                for r in tags[::-1]:
                    w = tw(r, tfs, True) + 6
                    sv, _ = self._tag_svg(cx - w, ty - 0.5, r, tfs); parts.append(sv); cx -= w + 2
        elif side in ('t', 'b'):
            ty = y - hw - 3 if side == 't' else y + hw + f
            if side == 't' and tags: ty -= tfs + 4
            parts.append(f'<text x="{x:.1f}" y="{ty:.1f}" font-size="{f}"{fw} text-anchor="middle">{esc(name)}</text>')
            if tags:
                tot = sum(tw(r, tfs, True) + 8 for r in tags) - 2
                cx = x - tot / 2; yy = ty + tfs + 4
                for r in tags:
                    sv, w = self._tag_svg(cx, yy, r, tfs); parts.append(sv); cx += w + 2
        else:  # rotated: ne / sw / se / nw
            ang = {'ne': -45, 'sw': -45, 'se': 45, 'nw': 45}[side]
            sgn = 1 if side in ('ne', 'se') else -1
            r0 = hw + 2
            dd = r0 * 0.72
            ox, oy = {'ne': (dd, -dd), 'nw': (-dd, -dd), 'se': (dd, dd), 'sw': (-dd, dd)}[side]
            if not self._is_key(sid) or not self.cfg.get('diag_anchor', True):
                ox, oy = (0, -r0) if side in ('ne', 'nw') else (0, r0)
            anchor = 'start' if side in ('ne', 'se') else 'end'
            tx, ty = x + ox, y + oy
            g = [f'<text x="0" y="{f * 0.35:.1f}" font-size="{f}"{fw} text-anchor="{anchor}">{esc(name)}</text>']
            cx = W + 4 if anchor == 'start' else -W - 4
            for r in (tags if anchor == 'start' else tags[::-1]):
                w = tw(r, tfs, True) + 6
                sv, _ = self._tag_svg(cx if anchor == 'start' else cx - w, f * 0.35 - 0.5, r, tfs); g.append(sv)
                cx += (w + 2) if anchor == 'start' else -(w + 2)
            parts.append(f'<g transform="translate({tx:.1f},{ty:.1f}) rotate({ang})">' + ''.join(g) + '</g>')
        return f'<g class="lbl" data-name="{esc(name)}">' + ''.join(parts) + '</g>'

    # ---------- service labels ----------
    def svc_text(self, k):
        v = self.svc[k]
        return v['label']

    def _terminals(self, k):
        es = self._svc_edges(k)
        deg = defaultdict(int)
        for e in es:
            for n in e: deg[n] += 1
        return [n for n, d in deg.items() if d == 1]

    def _svc_labels(self):
        cfg = self.cfg
        fs = cfg.get('svc_fs', 10.5)
        place = cfg.get('svc_place', {})
        stacks = defaultdict(list)
        for k, v in self.svc.items():
            ends = v.get('ends')
            terms = [self.sid_of(e) for e in ends] if ends else self._terminals(k)
            for tsid in terms:
                stacks[tsid].append(k)
        out = []
        for tsid, ks in stacks.items():
            nm = disp_name(self.names[tsid])
            pl = place.get(self.names[tsid], place.get(nm))
            if pl is None:
                self.warn.append(f'no svc_place for terminal {nm}: {ks}')
                pl = {'dx': 20, 'dy': 20}
            if pl == 'none': continue
            P = self.pos[tsid]
            x, y = P[0] + pl.get('dx', 0), P[1] + pl.get('dy', 0)
            anchor = pl.get('anchor', 'start')
            ks = sorted(ks, key=list(self.svc).index)
            ks = [k for k in ks if k not in pl.get('skip', [])]
            if pl.get('order'): ks = sorted(ks, key=lambda k: pl['order'].index(k) if k in pl['order'] else 99)
            lh = fs + 7
            if pl.get('up'): y -= lh * (len(ks) - 1)
            g = []
            for i, k in enumerate(ks):
                v = self.svc[k]
                txt = v.get('end_label', {}).get(nm, v['label'])
                w = tw(txt, fs, True) + 10
                yy = y + i * lh
                xx = x if anchor == 'start' else (x - w if anchor == 'end' else x - w / 2)
                col = v['color']
                g.append(f'<rect x="{xx:.1f}" y="{yy - fs:.1f}" width="{w:.1f}" height="{fs + 5:.1f}" rx="2.5" fill="{col}"/>'
                         f'<text x="{xx + 5:.1f}" y="{yy + 0.8:.1f}" font-size="{fs}" font-weight="700" fill="{text_color(col)}">{esc(txt)}</text>')
            out.append('<g class="lbl svc">' + ''.join(g) + '</g>')
        return out

    # ---------- through cars ----------
    def follow(self, tid, fwd):
        chain = []
        seen = set()
        cur = tid
        while cur and cur not in seen:
            seen.add(cur)
            t = self.T.get(cur)
            if not t: chain.append((cur, None)); break
            chain.append((cur, t))
            links = parse_links(t['ca'] if fwd else t['cf'])
            if not links: break
            cur = links[0]['train']
        return chain

    def through_links(self):
        res = []  # (svc, station sid, direction 'to'/'from', label, other_rr, chain)
        for k, v in self.svc.items():
            for t in v['members']:
                for fwd, fld in ((True, 'ca'), (False, 'cf')):
                    for L in parse_links(t[fld]):
                        oid = L['train']
                        ot = self.T.get(oid)
                        orr = ot['rr'] if ot else oid.split(' ')[0]
                        if orr == self.rr: continue
                        chain = self.follow(oid, fwd)
                        missing = [c for c, tt in chain if tt is None]
                        if missing:
                            self.odd.append(f"{t['id']}: through cars {'to' if fwd else 'from'} {oid} at {L['station']}, but {missing[0]} isn't entered")
                        known = [tt for c, tt in chain if tt]
                        if known:
                            end = known[-1]['stops'][-1] if fwd else known[-1]['stops'][0]
                            dest = disp_name(end['city'] or end['name'])
                        else: dest = None
                        res.append(dict(svc=k, sid=L['sid'], fwd=fwd, train=t, other=oid, orr=orr, dest=dest,
                                        via=[c for c, tt in chain], oname=(ot or {}).get('name', '')))
        return res

    def _stubs(self):
        cfg = self.cfg; lw = cfg.get('lw', 4.5)
        links = self.through_links()
        self.links = links
        grp = OrderedDict()
        for L in links:
            if L['sid'] not in self.pos:
                self.odd.append(f"through link at {L['sid']} not on diagram"); continue
            grp.setdefault(L['sid'], []).append(L)
        out = []
        spec = cfg.get('stubs', {})
        fs = cfg.get('stub_fs', 9)
        for sid, ls in grp.items():
            nm = disp_name(self.names[sid])
            sp = spec.get(self.names[sid]) or spec.get(nm) or {}
            if sp == 'none': continue
            ang = math.radians(sp.get('ang', 90))
            Ln = sp.get('len', 34)
            ends = []
            svcs = list(OrderedDict.fromkeys(l['svc'] for l in ls))
            svcs.sort(key=list(self.svc).index)
            for k in svcs:
                col = self.svc[k]['color']
                ci = next((ci for ci in self.svc_chains[k] if sid in self.chains[ci]['nodes']), None)
                P = self.lane_point(ci, k, sid) if ci is not None else self.pos[sid]
                Q = (P[0] + math.cos(ang) * Ln, P[1] - math.sin(ang) * Ln)
                out.append(f'<path class="ln stub" d="{path_d([P, Q])}" stroke="{col}" stroke-width="{lw:.1f}" stroke-dasharray="5 3.5" fill="none"/>')
                ends.append(Q)
            # label block
            entries = []
            seen = set()
            for k in svcs:
                for l in [l for l in ls if l['svc'] == k]:
                    short = [re.match(r'^(\S+ \S+)', v).group(1) if re.match(r'^(\S+ \S+)', v) else v for v in l['via']]
                    short = [x for i, x in enumerate(short) if i == 0 or x != short[i - 1]]
                    rrn = ', '.join(short)
                    key = (k, l['fwd'], rrn)
                    if key in seen: continue
                    seen.add(key)
                    d = l['dest'] or '?'
                    nm_t = l['train']['no']
                    txt = (f"{nm_t}: to {d} on {rrn}" if l['fwd'] else f"{nm_t}: from {d} on {rrn}")
                    entries.append((self.svc[k]['color'], txt))
            if sp.get('entries'):   # written by hand where the other railroad isn't entered yet
                entries = [(self.svc[k]['color'] if k in self.svc else '#555', t) for k, t in sp['entries']]
            Q = ends[len(ends) // 2] if ends else self.pos[sid]
            x = Q[0] + sp.get('dx', 0); y = Q[1] + sp.get('dy', 0)
            anchor = sp.get('anchor', 'start')
            W = max(tw(t, fs) for c, t in entries) + 12
            if anchor == 'end': x -= W
            elif anchor == 'middle': x -= W / 2
            g = [f'<text x="{x:.1f}" y="{y:.1f}" font-size="{fs}" font-style="italic" fill="#555">{esc(sp.get("head", "through cars"))}</text>']
            for i, (c, t) in enumerate(entries):
                yy = y + (i + 1) * (fs + 3)
                g.append(f'<rect x="{x:.1f}" y="{yy - fs + 2:.1f}" width="8" height="{fs - 2:.1f}" fill="{c}"/>'
                         f'<text x="{x + 11:.1f}" y="{yy:.1f}" font-size="{fs}" fill="#222">{esc(t)}</text>')
            out.append('<g class="lbl stubl">' + ''.join(g) + '</g>')
        return out
