"""Linear strip diagram for a railroad with one pair of trains (TH&B, Nov 1968)."""
from engine import esc, FONT, tw, text_color
from data import load_trains

def t12(hm):
    if not hm: return ''
    h, m = map(int, hm.split(':')); ap = 'am' if h < 12 else 'pm'; h = h % 12 or 12
    return f'{h}:{m:02d} {ap}'

def thb():
    T = load_trains()
    tr = {t['no']: t for t in T.values() if t['rr'] == 'THB'}
    W, H = 1640, 680
    Y = 250
    YEL, CPC, PCC = '#f8c301', '#B7312C', '#1A1A1A'
    xs = {'STN-02861': 150, 'STN-02891': 360, 'STN-02892': 520, 'STN-02893': 640, 'STN-02894': 770, 'STN-02895': 930, 'STN-00301': 1090}
    names = {'STN-02861': 'Toronto Union Station', 'STN-02891': 'Hamilton', 'STN-02892': 'Smithville', 'STN-02893': 'Fenwick',
             'STN-02894': 'Welland', 'STN-02895': 'Fort Erie', 'STN-00301': 'Buffalo'}
    g = []
    g.append(f'<rect width="{W}" height="{H}" fill="#fff"/>')
    g.append(f'<g transform="translate(30,48)"><text font-size="26" font-weight="700" letter-spacing="-0.3">Toronto, Hamilton and Buffalo Railway: The Ontarian, November 1968</text>'
             f'<text y="20" font-size="11.5" fill="#444">TH&amp;B timetable, page 30 · one train each way, Hamilton–Buffalo, carrying New York–Toronto cars with Penn Central and Canadian Pacific</text></g>')
    # lines
    g.append(f'<path d="M{xs["STN-02861"]},{Y} L{xs["STN-02891"]},{Y}" stroke="{CPC}" stroke-width="7" stroke-dasharray="9 6" fill="none"/>')
    g.append(f'<path d="M{xs["STN-02891"]},{Y} L{xs["STN-00301"]},{Y}" stroke="{YEL}" stroke-width="11" stroke-linecap="round" fill="none"/>')
    g.append(f'<path d="M{xs["STN-00301"]},{Y} L1440,{Y}" stroke="{PCC}" stroke-width="7" stroke-dasharray="9 6" fill="none"/>')
    g.append(f'<path d="M1440,{Y - 9} L1458,{Y} L1440,{Y + 9} Z" fill="{PCC}"/>')
    # railroad captions on the line ends
    def cap(x, y, txt, col, anchor='middle'):
        w = tw(txt, 10.5, True) + 12
        xx = x - w / 2 if anchor == 'middle' else x
        return (f'<rect x="{xx:.1f}" y="{y - 11:.1f}" width="{w:.1f}" height="16" rx="2.5" fill="{col}"/>'
                f'<text x="{xx + w / 2:.1f}" y="{y + 1:.1f}" font-size="10.5" font-weight="700" fill="{text_color(col)}" text-anchor="middle">{esc(txt)}</text>')
    g.append(cap((xs['STN-02861'] + xs['STN-02891']) / 2, Y + 30, 'Canadian Pacific 321 / 322', CPC))
    g.append(cap((xs['STN-02891'] + xs['STN-00301']) / 2, Y - 62, 'TH&B 371 / 376 · The Ontarian · daily', '#C99A00'))
    g.append(cap(1265, Y - 22, 'Penn Central 61 / 62', PCC))
    g.append(f'<text x="1468" y="{Y + 4}" font-size="13" font-weight="700">New York</text><text x="1468" y="{Y + 19}" font-size="10" fill="#444">Grand Central Terminal</text>')
    # stations
    for sid, x in xs.items():
        big = sid in ('STN-02861', 'STN-02891', 'STN-00301')
        if big:
            g.append(f'<rect x="{x - 8}" y="{Y - 11}" width="16" height="22" rx="8" fill="#fff" stroke="#111" stroke-width="2.2"/>')
        else:
            g.append(f'<circle cx="{x}" cy="{Y}" r="4" fill="#fff" stroke="#111" stroke-width="1.3"/>')
        nm = names[sid]
        g.append(f'<text x="{x}" y="{Y - 26 if not big else Y - 22}" font-size="{13 if big else 11.5}"{" font-weight=" + chr(34) + "700" + chr(34) if big else ""} text-anchor="middle">{esc(nm)}</text>')
    # time rows
    rows = [('376', 'Hamilton → Buffalo, daily', 'to New York on PC 62'), ('371', 'Buffalo → Hamilton, daily', 'from New York on PC 61')]
    y0 = Y + 62
    for i, (no, head, thru) in enumerate(rows):
        t = tr[no]; y = y0 + i * 70
        g.append(f'<text x="30" y="{y}" font-size="13" font-weight="700">{no}</text><text x="30" y="{y + 15}" font-size="9.5" fill="#555">{esc(head)}</text>')
        for s in t['stops']:
            x = xs.get(s['sid'])
            if x is None: continue
            a, d = t12(s['arr']), t12(s['dep'])
            if a and d:
                g.append(f'<text x="{x}" y="{y}" font-size="11" text-anchor="middle">ar {a}</text><text x="{x}" y="{y + 14}" font-size="11" text-anchor="middle">lv {d}</text>')
            else:
                g.append(f'<text x="{x}" y="{y}" font-size="11" text-anchor="middle" {"font-weight=\"700\"" if s is t["stops"][0] or s is t["stops"][-1] else ""}>{a or d}</text>')
        g.append(f'<text x="1265" y="{y}" font-size="10" fill="#444" text-anchor="middle" font-style="italic">{esc(thru)}</text>')
        g.append(f'<path d="M110,{y + 24} L1480,{y + 24}" stroke="#ddd" stroke-width="1"/>' if i == 0 else '')
    # connections
    def tag(x, y, rr, col):
        w = tw(rr, 8.5, True) + 7
        return (f'<rect x="{x:.1f}" y="{y - 9:.1f}" width="{w:.1f}" height="12" rx="2" fill="{col}"/>'
                f'<text x="{x + w / 2:.1f}" y="{y + 0.5:.1f}" font-size="8.5" font-weight="700" fill="{text_color(col)}" text-anchor="middle">{rr}</text>', w)
    cy = Y + 222
    g.append(f'<text x="30" y="{cy}" font-size="13" font-weight="700">Connections</text>')
    conn = [(xs['STN-02891'], [('CP', CPC)], ['Canadian Pacific to Toronto (321/322;', 'through cars and Dayliner RDC)']),
            (xs['STN-02894'], [('PC', PCC), ('CN', '#D9232E')], ['Penn Central and Canadian National;', 'taxi and bus to Port Colborne (8 mi)']),
            (xs['STN-00301'], [('PC', PCC)], ['Penn Central: through cars on 61/62 (New York);', 'connections with 28 and 63, and Cleveland', '(PC 51/98: ar 8:35 pm, lv 6:25 am)'])]
    for x, tags, lines in conn:
        cx = x - 30
        for rr, col in tags:
            sv, w = tag(cx, cy, rr, col); g.append(sv); cx += w + 3
        for j, ln in enumerate(lines):
            g.append(f'<text x="{x - 30}" y="{cy + 18 + j * 13}" font-size="10" fill="#333">{esc(ln)}</text>')
    ny = cy + 90
    notes = ['Equipment as printed: reclining-seat coaches and a sleeping car (10 roomettes, 6 double bedrooms; Nos. 6112 and 3211);',
             'the table also lists a Dayliner air-conditioned Rail Diesel Car between Toronto and Buffalo.',
             'Also printed with no train stopping: Vinemount, Grassies, St. Anns. The table lists a Penn Central connection at Waterford, which these trains don\u2019t serve.',
             'Times are Eastern, as printed. The Toronto and New York ends are other railroads\u2019 trains, not yet entered for this Guide, so their times aren\u2019t shown.']
    for j, n in enumerate(notes):
        g.append(f'<text x="30" y="{ny + j * 14}" font-size="10" fill="#444">{esc(n)}</text>')
    svg = (f'<svg class="dia" id="svg-thb" viewBox="0 0 {W} {H}" data-w="{W}" data-h="{H}" xmlns="http://www.w3.org/2000/svg" font-family="{esc(FONT)}" fill="#111">'
           + ''.join(g) + '</svg>')
    return 'thb', 'TH&B', svg
