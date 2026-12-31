// Works out every train's route ahead of time, so the map doesn't have to download all the rail lines and
// route each train in the browser. Run by the "Work out map routes" GitHub Action; writes out/geo-pack.json:
//   key       the ArcGIS layers' "last edit" dates (the map uses the file only while they match)
//   lines     the lines layer (fields, and per line its attributes and paths: coordinates x 100,000 as differences)
//   stations  [StationID, Name, Town, State, StationLabel, TZ, x, y] (x, y x 100,000)
//   shapes    route shapes (Web Mercator metres as differences), each stored once
//   routes    [key, leg] (leg.g: its shape in `shapes`) for every station-to-station piece of every train in index.html (same keys as the map's own cache)
//
//   node scripts/build_routes.js [index.html] [out dir]
// With FAKE_GEO=desk/test/fake_geo.js it reads the test layers from that file instead of ArcGIS.
const fs = require("fs"), path = require("path"), zlib = require("zlib");
const root = path.dirname(__dirname);
const C = require(path.join(root, "desk/map-template/core.js"));
const LINES_URL = "https://services8.arcgis.com/rd2DawKbk2tfv3gN/arcgis/rest/services/Historic_Passenger_Lines/FeatureServer/0";
const STATIONS_URL = "https://services8.arcgis.com/rd2DawKbk2tfv3gN/arcgis/rest/services/Historic_Passenger_Stations/FeatureServer/0";
const pagePath = process.argv[2] || path.join(root, "index.html");
const outDir = process.argv[3] || path.join(root, "out");

// ---- thinning: Douglas-Peucker, keeps every point more than `tol` from the simplified line ----
function simplify(pts, tol) {
  if (pts.length < 3) return pts.slice();
  const keep = new Uint8Array(pts.length); keep[0] = keep[pts.length - 1] = 1;
  const stack = [[0, pts.length - 1]], t2 = tol * tol;
  while (stack.length) {
    const [a, b] = stack.pop(); const [ax, ay] = pts[a], [bx, by] = pts[b], dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
    let best = -1, bi = -1;
    for (let i = a + 1; i < b; i++) {
      const [px, py] = pts[i]; let d2;
      if (!L2) d2 = (px - ax) ** 2 + (py - ay) ** 2;
      else { const u = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / L2)); d2 = (ax + u * dx - px) ** 2 + (ay + u * dy - py) ** 2; }
      if (d2 > best) { best = d2; bi = i; }
    }
    if (best > t2) { keep[bi] = 1; stack.push([a, bi], [bi, b]); }
  }
  return pts.filter((_, i) => keep[i]);
}
const LINE_TOL = 0.00012;   // degrees (about 10 m north-south): the lines as drawn
const ROUTE_TOL = 15;       // metres (Web Mercator): a train's route
const LITE_TOL = 30;        // metres: routes in the light version's guide files (phones)
const slug = s => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const csvCell = v => { v = v == null ? "" : String(v); return /[",\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };

// ---- the timetable built into the map page ----
function embedded(html) {
  // EMBEDDED = { exported: "…", csv: "<JSON string>", railroads: (() => { try { return [...]; } … })() }
  const i = html.indexOf("const EMBEDDED = {"); if (i < 0) throw new Error("no EMBEDDED data in " + pagePath);
  const exported = (html.slice(i).match(/exported: "([^"]*)"/) || [])[1] || "";
  const c = html.indexOf("csv: ", i) + 5;
  if (html[c] !== '"') throw new Error("the page has no built-in timetable (csv)");
  let k = c + 1; while (html[k] !== '"') k += html[k] === "\\" ? 2 : 1;
  const csv = JSON.parse(html.slice(c, k + 1));
  // SERVICE = [[…]].flat(); on one line: station lists without train times (suburban service)
  const sm = html.match(/^const SERVICE = \[(.*)\]\.flat\(\);$/m); if (!sm) throw new Error("no SERVICE data in " + pagePath);
  return { exported, csv, service: sm[1] ? JSON.parse(sm[1]) : [] };
}

// ---- ArcGIS ----
async function getJSON(url) {
  for (let attempt = 1; ; attempt++) {
    try { const r = await fetch(url); if (!r.ok) throw new Error("HTTP " + r.status); const j = await r.json(); if (j.error) throw new Error(j.error.message || "query failed"); return j; }
    catch (e) { if (attempt >= 4) throw e; await new Promise(res => setTimeout(res, 2000 * attempt)); }
  }
}
async function queryAll(url, params) {
  const out = []; let fields = [];
  for (let off = 0; ; ) {
    const q = new URLSearchParams({ where: "1=1", outSR: "4326", f: "json", resultOffset: off, resultRecordCount: 2000, orderByFields: "OBJECTID", ...params });
    const j = await getJSON(url + "/query?" + q);
    if (!fields.length) fields = j.fields || [];
    out.push(...(j.features || []));
    if (!j.exceededTransferLimit || !(j.features || []).length) break;
    off += j.features.length;
  }
  return { features: out, fields };
}
async function layers() {
  if (process.env.FAKE_GEO) {
    const w = {}; new Function("window", fs.readFileSync(process.env.FAKE_GEO, "utf8"))(w);
    return { key: "geo|fake|fake", L: w.__FAKE.lines, St: w.__FAKE.stations };
  }
  const edit = async url => { const j = await getJSON(url + "?f=json"); return String(j.editingInfo?.lastEditDate || j.editingInfo?.dataLastEditDate || ""); };
  const [eL, eS] = await Promise.all([edit(LINES_URL), edit(STATIONS_URL)]);
  if (!eL || !eS) throw new Error("couldn't read the layers' last-edit dates");
  const [L, St] = await Promise.all([
    queryAll(LINES_URL, { outFields: "*", returnGeometry: true, geometryPrecision: 6 }),
    queryAll(STATIONS_URL, { outFields: "OBJECTID,StationID,Name,Town,State,StationLabel,TZ", returnGeometry: true, geometryPrecision: 6 })
  ]);
  return { key: `geo|${eL}|${eS}`, L, St };
}

(async () => {
  const t0 = Date.now();
  const html = fs.readFileSync(pagePath, "utf8");
  const { exported, csv, service } = embedded(html);
  const rows = C.parseCSV(csv);
  // skip when nothing changed since the last run: same layers (last-edit dates), same built-in timetable, same routing code
  const crypto = require("crypto");
  const codeHash = crypto.createHash("sha1").update(fs.readFileSync(path.join(root, "desk/map-template/core.js"))).update(fs.readFileSync(__filename)).update(csv).update(JSON.stringify(service)).digest("hex").slice(0, 12);
  if (process.env.PREV_INFO && fs.existsSync(process.env.PREV_INFO) && !process.env.FAKE_GEO && !process.env.FORCE) {
    const prev = JSON.parse(fs.readFileSync(process.env.PREV_INFO, "utf8"));
    const edit = async url => { const j = await getJSON(url + "?f=json"); return String(j.editingInfo?.lastEditDate || j.editingInfo?.dataLastEditDate || ""); };
    const k = `geo|${await edit(LINES_URL)}|${await edit(STATIONS_URL)}`;
    if (prev.key === k && prev.exported === exported && prev.code === codeHash) { console.log("unchanged since " + prev.built + ": nothing to do"); fs.writeFileSync(path.join(process.env.GITHUB_OUTPUT || "/dev/null"), "changed=false\n", { flag: "a" }); return; }
  }
  const { key, L, St } = await layers();
  console.log(`layers: ${L.features.length} lines, ${St.features.length} stations (${key}) in ${((Date.now() - t0) / 1000).toFixed(1)} s`);

  // pack the layers first, then route on the unpacked copies: the map routes on exactly the same coordinates
  const q = v => Math.round(v * 1e5);
  const lineFeats = L.features.filter(f => f.geometry?.paths?.length);
  const packedLines = lineFeats.map(f => {
    const a = { ...f.attributes }; delete a.Shape__Length; delete a.GlobalID;
    return [a, f.geometry.paths.map(p => simplify(p, LINE_TOL)).map(p => { const d = []; let x = 0, y = 0; for (const [lon, lat] of p) { const X = q(lon), Y = q(lat); d.push(X - x, Y - y); x = X; y = Y; } return d; })];
  });
  const fields = (L.fields || []).map(f => ({ name: f.name, alias: f.alias }));
  const stationsP = St.features.filter(f => f.attributes.StationID && f.geometry).map(f => { const a = f.attributes; return [a.StationID, a.Name || "", a.Town || "", a.State || "", a.StationLabel || "", a.TZ || "", q(f.geometry.x), q(f.geometry.y)]; });
  // routes are found on the full-detail lines (rounded like the file); the file's thinned lines are for drawing,
  // and for routing in the browser only a train the file doesn't have yet
  const lines = lineFeats.map((f, i) => ({ attrs: packedLines[i][0], paths: f.geometry.paths.map(p => p.map(([lon, lat]) => [q(lon) / 1e5, q(lat) / 1e5])) }));
  const stations = new Map(stationsP.map(([id, name, town, state, label, tz, x, y]) => [id, { id, name, town, state, label: label || name || id, tz, lon: x / 1e5, lat: y / 1e5 }]));

  let net = null; const getNet = () => net || (net = (console.log("building the rail network…"), C.buildNetwork(lines)));
  const routes = new Map(); const report = []; const guides = [];
  const header = rows.length ? Object.keys(rows[0]) : [];
  fs.mkdirSync(outDir, { recursive: true });
  const sources = [...new Map(C.tripsFromExport(rows).map(t => [t.source, t.sourceDate])).entries()].filter(([s]) => !/\(GTFS\)|^Modern trains/.test(s));
  for (const [source, sourceDate] of sources) {
    const t1 = Date.now();
    const m = String(sourceDate).match(/^(\d{4})-(\d{2})/); const date = m ? `${m[1]}-${m[2]}-01` : "";
    const trips = C.tripsFromExport(rows, { date }).filter(t => t.source === source);
    const sf = C.servedField(fields, trips[0]?.sourceDate || "")?.name || null, seedKey = sf || "";
    const seed = [...routes].filter(([k]) => k.startsWith(seedKey + "#")).map(([k, g]) => [k.slice(seedKey.length + 1), C.unpackLeg(g)]);
    const res = C.prepareTrips(trips, stations, getNet, C.lineFactorFor(lines, sf), { seed });
    for (const [k, g] of res.legCache) if (!g.seeded) routes.set(seedKey + "#" + k, C.packLeg({ ...g, pts: simplify(g.pts, ROUTE_TOL) }));
    // lines with service but no train times are routed the same way (the pieces trains already use come from their routes)
    const sTrips = C.serviceTrips(service, source, stations);
    const sRes = C.prepareTrips(sTrips, stations, getNet, C.lineFactorFor(lines, sf), { seed: [...res.legCache] });
    for (const [k, g] of sRes.legCache) if (!res.legCache.has(k)) { res.legCache.set(k, g); if (!routes.has(seedKey + "#" + k)) routes.set(seedKey + "#" + k, C.packLeg({ ...g, pts: simplify(g.pts, ROUTE_TOL) })); }
    for (const t of sRes.trips) if (t.legs[0].straight) console.log(`  no route: ${t.rr} ${t.stops[0].name} - ${t.stops[1].name}: ${t.legs[0].why}`);
    const gaps = res.legs.filter(g => g.straight).length;
    // the light version's file for this guide: its rows, the stations they use and its routes (thinned more)
    const gRows = rows.filter(r => r.source === source);
    const sids = new Set(service.filter(e => e.source === source).flatMap(e => e.secs.flat().map(r => r[0]))); for (const r of gRows) { sids.add(r.station_id); for (const v of String(r.via || "").split(/[;,]/)) if (v.trim()) sids.add(v.trim()); if (r.bus_connections) try { for (const b of JSON.parse(r.bus_connections)) for (const o of [b, ...(b.via || [])]) if (o.pid) sids.add(o.pid); } catch { } }
    const gShapes = [], gIx = new Map(), gRoutes = [];
    for (const [k, g] of res.legCache) { const d = C.packLeg({ ...g, pts: simplify(g.pts, LITE_TOL) }); const sk = d.d.join(","); let i = gIx.get(sk); if (i == null) { i = gShapes.length; gShapes.push(d.d); gIx.set(sk, i); } const { d: _d, ...rest } = d; gRoutes.push([seedKey + "#" + k, { ...rest, g: i }]); }
    const gFile = slug(source) + ".json";
    const gText = JSON.stringify({ source, sourceDate, built: new Date().toISOString(), exported, key, lineFields: fields,
      csv: [header.map(csvCell).join(","), ...gRows.map(r => header.map(h => csvCell(r[h])).join(","))].join("\n"),
      stations: stationsP.filter(x => sids.has(x[0])), shapes: gShapes, routes: gRoutes });
    fs.writeFileSync(path.join(outDir, gFile), gText);
    guides.push({ source, sourceDate, file: gFile, trains: res.trips.length, bytes: gText.length, gzipBytes: zlib.gzipSync(gText).length });
    report.push(`${source}: ${res.trips.length} trains, ${res.legs.length} route pieces (${gaps} straight-line gaps, ${res.missing.length} stations not on the layer) in ${((Date.now() - t1) / 1000).toFixed(1)} s`);
    console.log(report[report.length - 1]);
  }

  // identical shapes (the same track for two guides or railroads) are stored once, in `shapes`; a route's `g` is its index there
  const shapes = [], shapeIx = new Map();
  const routesOut = [...routes].map(([k, leg]) => { const sk = leg.d.join(","); let i = shapeIx.get(sk); if (i == null) { i = shapes.length; shapes.push(leg.d); shapeIx.set(sk, i); } const { d, ...rest } = leg; return [k, { ...rest, g: i }]; });
  const pack = { key, built: new Date().toISOString(), exported, lines: { fields, features: packedLines }, stations: stationsP, shapes, routes: routesOut };
  fs.writeFileSync(path.join(outDir, "guides.json"), JSON.stringify({ built: pack.built, exported, guides }, null, 1));
  const text = JSON.stringify(pack);
  fs.writeFileSync(path.join(outDir, "geo-pack.json"), text);
  const gz = zlib.gzipSync(text, { level: 9 }).length;
  const info = { key, built: pack.built, exported, code: codeHash, lines: packedLines.length, stations: stationsP.length, routes: routes.size, shapes: shapes.length, bytes: text.length, gzipBytes: gz, guides, sources: report, seconds: Math.round((Date.now() - t0) / 1000) };
  fs.writeFileSync(path.join(outDir, "geo-pack-info.json"), JSON.stringify(info, null, 1));
  if (process.env.GITHUB_OUTPUT) fs.writeFileSync(process.env.GITHUB_OUTPUT, "changed=true\n", { flag: "a" });
  console.log(`geo-pack.json: ${(text.length / 1e6).toFixed(1)} MB (${(gz / 1e6).toFixed(1)} MB gzipped), ${routes.size} route pieces, ${info.seconds} s in all`);
})().catch(e => { console.error(e); process.exit(1); });
