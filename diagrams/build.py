"""Build /home/claude/bg1224/vignelli/index.html from the April 1971 export.
Usage: python3 build.py            -> writes index.html and report.txt
       python3 build.py seed RR    -> prints key nodes with geographic seed positions (to write layouts)
"""
import sys, json, math
from collections import defaultdict
from data import load_trains, load_stations, load_railroads
from engine import Diagram, esc, FONT, tw, text_color, short_freq
import layouts68 as layouts

OUT = '/home/claude/v68/vig/index.html'

def station_rrs(T):
    d = defaultdict(lambda: defaultdict(int))
    for t in T.values():
        for s in t['stops']:
            d[s['sid']][t['rr']] += 1
    return d

def legend(cfg, rrcol):
    lw = cfg.get('lw', 4.5)
    c = cfg.get('legend_color', '#555')
    y = 0
    g = []
    def row(svg, txt):
        nonlocal y
        g.append(f'<g transform="translate(0,{y})">{svg}<text x="44" y="4" font-size="10">{esc(txt)}</text></g>'); y += 17
    row(f'<path d="M0,0 L34,0" stroke="{c}" stroke-width="{lw}" stroke-linecap="round"/>', 'Daily (or six days a week)')
    row(f'<path d="M0,0 L34,0" stroke="{c}" stroke-width="{lw * 0.42:.1f}" stroke-linecap="round"/>', 'Less often (days given in the label)')
    row(f'<path d="M0,0 L34,0" stroke="{c}" stroke-width="{lw}" stroke-dasharray="5 3.5"/>', 'Through cars onto another railroad')
    row(f'<path d="M0,0 L34,0" stroke="{c}" stroke-width="{lw}" stroke-linecap="round"/><circle cx="17" cy="0" r="{lw * 0.42:.1f}" fill="#fff" stroke="#111" stroke-width="0.9"/>', 'Station stop')
    row(f'<rect x="9" y="-5.2" width="16" height="10.4" rx="5.2" fill="#fff" stroke="#111" stroke-width="2"/>', 'Terminal or major station')
    tag = f'<rect x="4" y="-6" width="26" height="11" rx="2" fill="{rrcol}"/><text x="17" y="2.5" font-size="8" font-weight="700" fill="{text_color(rrcol)}" text-anchor="middle">RR</text>'
    row(tag, "Other railroads' passenger trains at the station")
    return '<g class="lbl legend" data-name="legend">' + ''.join(g) + '</g>', y

def build_one(cfg, T, S, RR, ST):
    d = Diagram(cfg, T, S, RR, ST)
    d.select(); d.build_graph(); d.layout(); d.assign(); d.render()
    return d

def page(diagrams, extra=()):
    tabs, panels = [], []
    for i, (cfg, d) in enumerate(diagrams):
        rr = cfg['rr']; sid = cfg['slug']
        tabs.append(f'<button class="tab{" on" if i == 0 else ""}" data-t="{sid}" role="tab">{esc(cfg["tab"])}</button>')
        W, H = cfg['size']
        leg, lh = legend(cfg, cfg.get('tag_demo', '#555'))
        lx, ly = cfg.get('legend_at', (20, H - 140))
        tx, ty = cfg.get('title_at', (24, 40))
        notes = ''.join(f'<text x="0" y="{(j + 1) * 13}" font-size="9.5" fill="#444">{esc(n)}</text>' for j, n in enumerate(cfg.get('notes', [])))
        svg = (f'<svg class="dia" id="svg-{sid}" viewBox="0 0 {W} {H}" data-w="{W}" data-h="{H}" xmlns="http://www.w3.org/2000/svg" font-family="{esc(FONT)}" fill="#111">'
               f'<rect width="{W}" height="{H}" fill="#fff"/>'
               f'<g class="title" transform="translate({tx},{ty})"><text font-size="26" font-weight="700" letter-spacing="-0.3">{esc(cfg["title"])}</text>'
               f'<text y="20" font-size="11.5" fill="#444">{esc(cfg.get("subtitle", ""))}</text></g>'
               f'{d.body}'
               f'<g transform="translate({lx},{ly})">{leg}<g class="lbl" data-name="notes" transform="translate(0,{lh + 4})">{notes}</g></g>'
               f'</svg>')
        panels.append(f'<section class="panel{" on" if i == 0 else ""}" id="p-{sid}" role="tabpanel"><div class="vp">{svg}</div></section>')
    for sid, tab, svg in extra:
        tabs.append(f'<button class="tab" data-t="{sid}" role="tab">{esc(tab)}</button>')
        panels.append(f'<section class="panel" id="p-{sid}" role="tabpanel"><div class="vp">{svg}</div></section>')
    return TEMPLATE.replace('{{TABS}}', ''.join(tabs)).replace('{{PANELS}}', ''.join(panels))

TEMPLATE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Railroad service diagrams, November 1968</title>
<meta name="claude:search" content="Vignelli-style transit diagrams of passenger train service in the November 1968 Official Guide of the Railways. Tabs show the New Haven Railroad, the Long Island Rail Road's Montauk and Greenport trains, and the Toronto, Hamilton and Buffalo's Ontarian as a straight-line strip with times. Drag to pan and pinch or scroll to zoom.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Arimo:wght@400;700&display=swap" rel="stylesheet">
<style>
:root{--bg:#f2f2f0;--ink:#111;--muted:#555;--tab:#e2e2df;--tabon:#111;--tabonink:#fff;color-scheme:light dark}
@media (prefers-color-scheme:dark){:root{--bg:#1b1c1e;--ink:#eee;--muted:#aaa;--tab:#2c2d30;--tabon:#f4f4f2;--tabonink:#111}}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--ink);font-family:'Helvetica Neue',Helvetica,Arimo,Arial,sans-serif}
body{display:flex;flex-direction:column}
header{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;padding:10px 14px}
h1{font-size:15px;margin:0;font-weight:700;letter-spacing:-.2px}
.tabs{display:flex;gap:6px;flex-wrap:wrap}
.tab{font:inherit;font-size:13px;border:0;border-radius:3px;padding:6px 11px;background:var(--tab);color:var(--ink);cursor:pointer}
.tab.on{background:var(--tabon);color:var(--tabonink);font-weight:700}
.hint{font-size:12px;color:var(--muted);margin-left:auto}@media (max-width:640px){.hint{display:none}}
.ctl{display:flex;gap:4px}.ctl button{font:inherit;font-size:14px;width:30px;height:28px;border:0;border-radius:3px;background:var(--tab);color:var(--ink);cursor:pointer}
main{flex:1;min-height:0;padding:0 10px 10px}
.panel{display:none;height:100%}.panel.on{display:block}
.vp{height:100%;overflow:hidden;background:#fff;border-radius:4px;box-shadow:0 1px 4px rgba(0,0,0,.25);touch-action:none;cursor:grab}
.vp:active{cursor:grabbing}
svg.dia{width:100%;height:100%;display:block;user-select:none;-webkit-user-select:none}
</style></head><body>
<header><h1>Passenger service, November 1968 <span style="font-weight:400;color:var(--muted)">· Official Guide</span></h1>
<nav class="tabs" role="tablist">{{TABS}}</nav>
<div class="ctl"><button data-z="1.4" aria-label="Zoom in">+</button><button data-z="0.71" aria-label="Zoom out">−</button><button data-z="0" aria-label="Fit">⤢</button></div>
<span class="hint">Drag to pan · pinch or scroll to zoom</span></header>
<main>{{PANELS}}</main>
<script>
(function(){
const views={};
function fit(svg){const W=+svg.dataset.w,H=+svg.dataset.h;views[svg.id]={x:0,y:0,w:W,h:H};apply(svg);}
function apply(svg){const v=views[svg.id];svg.setAttribute('viewBox',v.x+' '+v.y+' '+v.w+' '+v.h);}
function zoomAt(svg,f,cx,cy){const v=views[svg.id],r=svg.getBoundingClientRect();
  // map client point to svg coords honoring preserveAspectRatio meet
  const s=Math.min(r.width/v.w,r.height/v.h),ox=(r.width-v.w*s)/2,oy=(r.height-v.h*s)/2;
  const px=v.x+(cx-r.left-ox)/s,py=v.y+(cy-r.top-oy)/s;
  const W=+svg.dataset.w,nw=Math.max(W/40,Math.min(W*1.5,v.w/f)),k=nw/v.w;
  v.x=px-(px-v.x)*k;v.y=py-(py-v.y)*k;v.w*=k;v.h*=k;apply(svg);}
function scale(svg){const v=views[svg.id],r=svg.getBoundingClientRect();return Math.min(r.width/v.w,r.height/v.h);}
document.querySelectorAll('svg.dia').forEach(svg=>{fit(svg);
  const ptrs=new Map();let last=null,pinch=null;
  svg.addEventListener('pointerdown',e=>{svg.setPointerCapture(e.pointerId);ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(ptrs.size===2){const [a,b]=[...ptrs.values()];pinch={d:Math.hypot(a.x-b.x,a.y-b.y)};}});
  svg.addEventListener('pointermove',e=>{if(!ptrs.has(e.pointerId))return;const p=ptrs.get(e.pointerId),v=views[svg.id];
    if(ptrs.size===1){const s=scale(svg);v.x-=(e.clientX-p.x)/s;v.y-=(e.clientY-p.y)/s;apply(svg);}
    ptrs.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(ptrs.size===2&&pinch){const [a,b]=[...ptrs.values()],d=Math.hypot(a.x-b.x,a.y-b.y);
      zoomAt(svg,d/pinch.d,(a.x+b.x)/2,(a.y+b.y)/2);pinch.d=d;}});
  const up=e=>{ptrs.delete(e.pointerId);if(ptrs.size<2)pinch=null;};
  svg.addEventListener('pointerup',up);svg.addEventListener('pointercancel',up);
  svg.addEventListener('wheel',e=>{e.preventDefault();zoomAt(svg,Math.exp(-e.deltaY*0.0018),e.clientX,e.clientY);},{passive:false});
  svg.addEventListener('dblclick',e=>zoomAt(svg,1.8,e.clientX,e.clientY));
});
function cur(){return document.querySelector('.panel.on svg.dia');}
document.querySelectorAll('.ctl button').forEach(b=>b.onclick=()=>{const s=cur(),z=+b.dataset.z;
  if(!z)return fit(s);const r=s.getBoundingClientRect();zoomAt(s,z,r.left+r.width/2,r.top+r.height/2);});
function show(t){document.querySelectorAll('.tab').forEach(b=>b.classList.toggle('on',b.dataset.t===t));
  document.querySelectorAll('.panel').forEach(p=>p.classList.toggle('on',p.id==='p-'+t));
  if(location.hash!=='#'+t)history.replaceState(null,'','#'+t);}
document.querySelectorAll('.tab').forEach(b=>b.onclick=()=>show(b.dataset.t));
const h=location.hash.slice(1);if(h&&document.getElementById('p-'+h))show(h);
})();
</script></body></html>'''

def main():
    T = load_trains(); S = load_stations(); RR = load_railroads(); ST = station_rrs(T)
    if len(sys.argv) > 2 and sys.argv[1] == 'seed':
        cfg = layouts.CFG[sys.argv[2]]
        d = Diagram(cfg, T, S, RR, ST); d.select(); d.build_graph()
        keys = [n for n in d.adj if len(d.adj[n]) != 2]
        names = {s['sid']: s['name'] for t in d.trains for s in t['stops']}
        lat0 = sum(S[k][0] for k in keys) / len(keys)
        for k in sorted(keys, key=lambda k: -S[k][0]):
            la, lo = S[k][:2]
            print(f"{names[k]!r:45} deg{len(d.adj[k])} lat {la:6.2f} lon {lo:8.2f}  nb: {[names[x] for x in d.adj[k]]}")
        for w in d.warn: print('WARN', w)
        return
    diagrams = []
    rep = []
    for rr in layouts.ORDER:
        cfg = layouts.CFG[rr]
        d = build_one(cfg, T, S, RR, ST)
        diagrams.append((cfg, d))
        rep.append(f'== {rr}: {sum(len(v["members"]) for v in d.svc.values())} trains, {len(d.svc)} services, {len(d.pos)} stations placed')
        rep += ['WARN ' + w for w in d.warn]
        rep += ['ODD ' + o for o in sorted(set(d.odd))]
    import strip
    open(OUT, 'w').write(page(diagrams, [strip.thb()]))
    open('/home/claude/v68/vig/report.txt', 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))

if __name__ == '__main__':
    main()
