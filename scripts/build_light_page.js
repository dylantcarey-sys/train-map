// Makes m.html, the light version of the map for phones, from index.html: the same page with its built-in
// timetable taken out, so it loads one guide at a time from the map-data branch (see LITE in the map page).
//   node scripts/build_light_page.js [index.html] [m.html]
const fs = require("fs"), path = require("path");
const root = path.dirname(__dirname);
const src = process.argv[2] || path.join(root, "index.html"), dst = process.argv[3] || path.join(root, "m.html");
const html = fs.readFileSync(src, "utf8");
const i = html.indexOf("const EMBEDDED = {"); if (i < 0) throw new Error("no EMBEDDED data in " + src);
const c = html.indexOf("csv: ", i) + 5;
if (html[c] !== '"') throw new Error("unexpected csv value in " + src);
let k = c + 1; while (html[k] !== '"') k += html[k] === "\\" ? 2 : 1;
let out = html.slice(0, c) + '""' + html.slice(k + 1);
if (!out.includes("const LITE = !EMBEDDED.csv")) throw new Error("index.html's map page is older than the light version: rebuild it from the current map template");
out = out.replace("<title>Historic Passenger Train Map</title>", "<title>Historic Passenger Train Map (light)</title>");
const before = fs.existsSync(dst) ? fs.readFileSync(dst, "utf8") : "";
if (before !== out) { fs.writeFileSync(dst, out); console.log(`m.html: ${(out.length / 1e3).toFixed(0)} kB (index.html ${(html.length / 1e6).toFixed(1)} MB)`); }
else console.log("m.html unchanged");
