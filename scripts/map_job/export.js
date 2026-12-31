// Run the built Desk on a seed and write the map export: node export.js seed.json outdir
// (NODE_PATH=/opt/npm-tools/node_modules; build the Desk first with python3 desk/build.py)
const path = require("path"), fs = require("fs"), pw = require("playwright");
const desk = path.join(__dirname, "../../desk"), here = path.join(desk, "test");
const [seedFile, outDir = "."] = process.argv.slice(2);
const seed = fs.readFileSync(seedFile, "utf8");
(async () => {
  const b = await pw.chromium.launch();
  const html = `<!doctype html><html><head><meta charset=utf8></head><body><script>localStorage.setItem("ttdesk:source",'"og-1971-04"');window.__SEED=${seed}.documents;window.__DELAY=0</script><script>${fs.readFileSync(path.join(here, "mock.js"))}</script>` + fs.readFileSync(path.join(desk, "dist/timetable-desk.html"), "utf8");
  const p = await b.newPage(); const errs = []; p.on("pageerror", e => errs.push(e.message));
  await p.route(/fonts\./, r => r.abort());
  await p.route("**/stations.json", r => r.fulfill({ path: path.join(desk, "stations.json"), contentType: "application/json" }));
  await p.route("http://desk.test/", r => r.fulfill({ body: html, contentType: "text/html" }));
  await p.goto("http://desk.test/"); await p.waitForTimeout(8000);
  const r = await p.evaluate(async () => { const H = __deskHook(); return { csv: await H.buildCSV(), rrs: H.rrList(), service: await H.buildService() }; });
  fs.writeFileSync(path.join(outDir, "export.csv"), r.csv); fs.writeFileSync(path.join(outDir, "railroads.json"), JSON.stringify(r.rrs));
  fs.writeFileSync(path.join(outDir, "service.json"), JSON.stringify(r.service));
  console.log(`export.csv ${r.csv.length} characters, ${r.rrs.length} railroads, ${r.service.length} station lists without times`); console.log(errs.length ? "PAGE ERRORS:\n" + errs.join("\n") : "no page errors");
  await b.close();
})();
