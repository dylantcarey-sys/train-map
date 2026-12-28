// Opens the built Desk on a seed and reports, for the trains asked for: the run it works out, and the problems it lists.
// node run.js seed.json guide out.json [trainIds|-] [tableIds for screenshots]
const fs = require("fs"), path = require("path"), pw = require("playwright");
const desk = path.join(__dirname, "../../desk"), [, , seedF, guide, outF, ids = "-", shots = ""] = process.argv;
(async () => {
  const js = s => s.replace(/<\//g, "<\\/");
  const html = `<!doctype html><html><head><meta charset=utf8></head><body><script>localStorage.setItem("ttdesk:source",${JSON.stringify(JSON.stringify(guide))});window.__SEED=${js(JSON.stringify(JSON.parse(fs.readFileSync(seedF)).documents))};window.__DELAY=0</script><script>${fs.readFileSync(desk + "/test/mock.js")}</script>` + fs.readFileSync(desk + "/dist/timetable-desk.html", "utf8");
  const b = await pw.chromium.launch(), p = await b.newPage({ viewport: { width: 2200, height: 1400 } }), errs = [];
  p.on("pageerror", e => errs.push(e.message));
  await p.route(/fonts\./, r => r.abort());
  await p.route("**/stations.json", r => r.fulfill({ path: desk + "/stations.json", contentType: "application/json" }));
  await p.route("http://desk.test/", r => r.fulfill({ body: html, contentType: "text/html" }));
  await p.goto("http://desk.test/");
  const want = Object.keys(JSON.parse(fs.readFileSync(seedF)).documents).filter(k => k.startsWith(`sources/${guide}/trains/`)).length;
  await p.waitForFunction(n => window.__deskHook && __deskHook().S.trains.size >= n && __deskHook().S.stById.size > 100, want, { timeout: 60000 });
  const r = await p.evaluate(ids => {
    const H = __deskHook(), all = H.allTrainDocs(), byNo = new Map(all.filter(t => t.trainNo).map(t => [H.trRR(t) + "|" + t.trainNo, t])), pick = ids === "-" ? all : ids.split(",").map(H.trainDoc).filter(Boolean), o = {};
    for (const t of pick) o[t.id] = { commuter: H.isCommuter ? H.isCommuter(t) : undefined, run: t.copyOf ? [] : H.trainRun(t).map(s => ({ stationId: s.stationId, arr: s.arr || "", dep: s.dep || "", from: s.from, since: s.since, until: s.until })), problems: H.masterProblems(t, byNo).filter(x => !x.known).map(x => ({ kind: x.kind, text: x.text })) };
    return o;
  }, ids);
  for (const T of shots.split(",").filter(Boolean)) {
    await p.click("#btnDesk"); await p.evaluate(T => { __deskHook().S.tableId = T; __deskHook().render(); }, T); await p.waitForTimeout(1200);
    await p.addStyleTag({ content: ".tv-wrap{max-height:none!important}" });
    const w = await p.$$(".tv-wrap"); for (let i = 0; i < w.length; i++) await w[i].screenshot({ path: path.join(path.dirname(outF), `shot_${T}_${i + 1}.png`) });
  }
  fs.writeFileSync(outF, JSON.stringify(r)); await b.close();
  if (errs.length) { console.log("PAGE ERRORS:\n" + errs.join("\n")); process.exit(1); }
})().catch(e => { console.error(e.message); process.exit(1); });
