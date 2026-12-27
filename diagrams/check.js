// Render each diagram, save <slug>.png, and report label overlaps (label/label and label/line).
// usage: node check.js [slug ...]
let pw; try { pw = require('playwright'); } catch { pw = require('/opt/npm-tools/node_modules/playwright'); }
const path = require('path');
(async () => {
  const want = process.argv.slice(2);
  const browser = await pw.chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 1000 } });
  await page.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
  await page.goto('file://' + path.resolve(__dirname, 'index.html'));
  const slugs = await page.$$eval('.tab', bs => bs.map(b => b.dataset.t));
  for (const s of slugs) {
    if (want.length && !want.includes(s)) continue;
    await page.click(`.tab[data-t="${s}"]`);
    const res = await page.evaluate((s) => {
      const svg = document.getElementById('svg-' + s);
      const W = +svg.dataset.w, H = +svg.dataset.h;
      svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
      const ctm = svg.getScreenCTM();
      const toSvg = (r) => { // client rect -> svg units
        const k = 1 / ctm.a; return { x: (r.left - ctm.e) * k, y: (r.top - ctm.f) * k, w: r.width * k, h: r.height * k };
      };
      // per text/rect element boxes inside label groups (rotated groups give their axis box; ok)
      const boxes = [];
      svg.querySelectorAll('g.lbl').forEach((g, gi) => {
        g.querySelectorAll('text, rect').forEach(el => {
          const b = toSvg(el.getBoundingClientRect());
          boxes.push({ gi, name: g.dataset.name || (g.textContent || '').slice(0, 40), b, rot: !!el.closest('g[transform*=rotate]') });
        });
      });
      const ov = (a, b, m = 0.5) => a.x < b.x + b.w - m && b.x < a.x + a.w - m && a.y < b.y + b.h - m && b.y < a.y + a.h - m;
      const issues = [];
      for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
        const A = boxes[i], B = boxes[j];
        if (A.gi === B.gi) continue;
        if (A.rot || B.rot) continue; // rotated boxes checked below by sampling
        if (ov(A.b, B.b)) issues.push(`label overlap: "${A.name}" / "${B.name}"`);
      }
      // rotated labels: sample points along the text baseline
      const rot = [...svg.querySelectorAll('g.lbl g[transform*=rotate] text')];
      const rotPts = rot.map(t => {
        const bb = t.getBBox(), m = svg.getScreenCTM().inverse().multiply(t.getScreenCTM()), pts = [];
        for (let k = 0; k <= 12; k++) for (const yy of [bb.y + 2, bb.y + bb.height - 2]) {
          const p = svg.createSVGPoint(); p.x = bb.x + bb.width * k / 12; p.y = yy;
          const q = p.matrixTransform(m); // relative to svg viewport (user space of svg root when viewBox = full)
          pts.push(q);
        }
        return { name: t.closest('g.lbl').dataset.name || t.textContent, pts };
      });
      const inside = (p, b) => p.x > b.x && p.x < b.x + b.w && p.y > b.y && p.y < b.y + b.h;
      // convert svg root user space: getCTM of root-level elements maps to viewport; with viewBox at 0 0 W H and scale ctm.a
      const sc = ctm.a; const offx = 0;
      rotPts.forEach(r => r.pts = r.pts.map(p => ({ x: p.x / (svg.getCTM ? 1 : 1), y: p.y })));
      // Lines: sample paths
      const lines = [...svg.querySelectorAll('path.ln')];
      const linePts = [];
      lines.forEach(pth => { const L = pth.getTotalLength(); for (let d = 0; d <= L; d += 2.5) { const p = pth.getPointAtLength(d); linePts.push(p); } });
      // text-only boxes vs lines
      const seen = new Set();
      boxes.forEach(A => {
        if (A.rot) return;
        const b = { x: A.b.x + 1, y: A.b.y + 2, w: A.b.w - 2, h: A.b.h - 4 };
        for (const p of linePts) if (inside(p, b)) { const k = 'L' + A.name; if (!seen.has(k)) { seen.add(k); issues.push(`label on a line: "${A.name}"`); } break; }
      });
      // rotated vs lines and vs boxes
      // getCTM for elements gives transform to the nearest viewport (root svg) BEFORE viewBox scaling? In SVG2 getCTM maps to root user space after viewBox; normalise by dividing.
      rotPts.forEach(r => {
        const pts = r.pts.map(p => ({ x: (p.x - 0) , y: p.y }));
        for (const q of pts) {
          if (linePts.some(p => Math.abs(p.x - q.x) < 1.6 && Math.abs(p.y - q.y) < 1.6)) { issues.push(`rotated label on a line: "${r.name}"`); break; }
        }
        for (const A of boxes) { if (A.rot) continue; if (pts.some(q => inside(q, A.b))) { issues.push(`rotated label "${r.name}" hits "${A.name}"`); break; } }
      });
      for (let i = 0; i < rotPts.length; i++) for (let j = i + 1; j < rotPts.length; j++) {
        if (rotPts[i].name === rotPts[j].name) continue;
        const a = rotPts[i].pts, b = rotPts[j].pts;
        if (a.some(p => b.some(q => Math.abs(p.x - q.x) < 1.2 && Math.abs(p.y - q.y) < 1.2))) issues.push(`rotated labels touch: "${rotPts[i].name}" / "${rotPts[j].name}"`);
      }
      // off-canvas
      boxes.forEach(A => { if (A.b.x < 0 || A.b.y < 0 || A.b.x + A.b.w > W || A.b.y + A.b.h > H) issues.push(`off canvas: "${A.name}"`); });
      return { W, H, issues: [...new Set(issues)] };
    }, s);
    // full-resolution screenshot of the whole diagram
    const scale = Math.min(1, 3000 / res.W);
    await page.setViewportSize({ width: Math.round(res.W * scale) + 20, height: Math.round(res.H * scale) + 120 });
    await page.evaluate((s) => { const svg = document.getElementById('svg-' + s); svg.setAttribute('viewBox', `0 0 ${svg.dataset.w} ${svg.dataset.h}`); }, s);
    const el = await page.$(`#p-${s} .vp`);
    await el.screenshot({ path: path.resolve(__dirname, `${s}.png`) });
    await page.setViewportSize({ width: 1400, height: 1000 });
    console.log(`== ${s} (${res.W}x${res.H}): ${res.issues.length} issues`);
    res.issues.forEach(i => console.log('  ' + i));
  }
  await browser.close();
})();
