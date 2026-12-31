// ===== Train map: pure helpers (no DOM, no ArcGIS) =====
const MapCore = (() => {
  const R = 6378137;
  const toMerc = ([lon, lat]) => { const la = Math.max(Math.min(lat, 85.05112878), -85.05112878); return [R * lon * Math.PI / 180, R * Math.log(Math.tan(Math.PI / 4 + la * Math.PI / 360))]; };
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const TZ_OFF = { AT: -60, ET: 0, CT: 60, MT: 120, PT: 180, AHT: 300, HT: 300 };   // AHT: Alaska-Hawaii standard (UTC-10). minutes to add to local time to get Eastern
  const toMin = s => { const m = String(s || "").match(/^(\d{1,2}):(\d{2})$/); return m ? +m[1] * 60 + +m[2] : null; };
  const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

  function parseCSV(text) {
    text = String(text || "").replace(/^﻿/, "");
    const rows = []; let row = [], f = "", q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) { if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += c; }
      else if (c === '"') q = true;
      else if (c === ",") { row.push(f); f = ""; }
      else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(f); f = ""; if (row.some(v => v !== "")) rows.push(row); row = []; }
      else f += c;
    }
    row.push(f); if (row.some(v => v !== "")) rows.push(row);
    const head = (rows.shift() || []).map(h => h.trim());
    return rows.map(r => Object.fromEntries(head.map((h, i) => [h, (r[i] ?? "").trim()])));
  }

  // "Daily except Saturday and Sunday" -> Set of weekday numbers (0 = Sunday); null = every day / unknown
  function parseDays(text) {
    const s = String(text || "").toLowerCase();
    if (!s || /^daily$/.test(s.trim())) return null;
    const named = d => DAYS.map((n, i) => [n.toLowerCase(), i]).filter(([n]) => new RegExp("\\b" + n + "s?\\b").test(d)).map(([, i]) => i);
    // "Monday through Friday", "Mon. thru Sat.": every day in the range
    const rg = s.match(/\b(sun|mon|tue|wed|thu|fri|sat)[a-z]*\.?\s*(?:through|thru|to|-|–)\s*(sun|mon|tue|wed|thu|fri|sat)[a-z]*/);
    if (rg && !/except/.test(s)) { const ab = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"], a = ab.indexOf(rg[1]), b = ab.indexOf(rg[2]); const out = new Set(); for (let i = a; ; i = (i + 1) % 7) { out.add(i); if (i === b) break; } named(s).forEach(i => out.add(i)); return out.size === 7 ? null : out; }
    if (/except/.test(s)) { const [, ex] = s.split(/except/); const out = new Set([0, 1, 2, 3, 4, 5, 6]); named(ex).forEach(i => out.delete(i)); return out; }
    if (/only/.test(s) || named(s).length) { const n = named(s); return n.length ? new Set(n) : null; }
    if (/weekdays?/.test(s)) return new Set([1, 2, 3, 4, 5]);
    return null;
  }

  // ---------- calendar dates ("YYYY-MM-DD", read as UTC so no clock changes get in the way) ----------
  const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
  const isoOf = ms => new Date(ms).toISOString().slice(0, 10);
  const msOf = iso => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10));
  const addDays = (iso, n) => isoOf(msOf(iso) + n * 86400000);
  const weekdayOf = iso => new Date(msOf(iso)).getUTCDay();
  const daysBetween = (a, b) => Math.round((msOf(b) - msOf(a)) / 86400000);
  const fmtDate = iso => iso ? new Date(msOf(iso)).toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric", timeZone: "UTC" }) : "";
  // service that isn't a weekly pattern: "Alternate days (from Apr 1, 1971)", "Every 3rd day (from ...)", "Runs February 12 and 15 only"
  // year: the guide's year, for dates written without one
  function parseService(text, year) {
    const s = String(text || "").toLowerCase(), out = {};
    const ev = s.match(/\balternate days\b|\bevery (other|second|third|fourth|(\d+)(?:st|nd|rd|th)) days?\b/);
    if (ev) {
      out.every = ev[0].startsWith("alternate") || ev[1] === "other" || ev[1] === "second" ? 2 : ev[1] === "third" ? 3 : ev[1] === "fourth" ? 4 : +ev[2] || 2;
      const f = s.match(/from ([a-z]{3})[a-z]*\.? (\d{1,2}),? (\d{4})/);
      if (f && MONTHS.includes(f[1])) out.from = `${f[3]}-${String(MONTHS.indexOf(f[1]) + 1).padStart(2, "0")}-${String(+f[2]).padStart(2, "0")}`;
    }
    // "Runs February 12 and 15 only", "Runs April 9, 10 and 11, 1971"
    const rd = !ev && s.match(/\b(?:runs|operates|only)\b[^.]*?\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? ((?:\d{1,2}(?:st|nd|rd|th)?(?:,? (?:and |& )?)?)+)(\d{4})?/);
    if (rd) {
      const mo = MONTHS.indexOf(rd[1]) + 1, yr = rd[3] || year || "";
      const days = (rd[2].match(/\d{1,2}/g) || []).map(Number).filter(d => d >= 1 && d <= 31);
      if (yr && days.length) out.dates = new Set(days.map(d => `${yr}-${String(mo).padStart(2, "0")}-${String(d).padStart(2, "0")}`));
    }
    // seasonal service, from the first station: "June 16 to September 9" (runs only then), "until June 15 and after September 9" (not between)
    const md = (m, d) => year && MONTHS.includes(m) ? `${year}-${String(MONTHS.indexOf(m) + 1).padStart(2, "0")}-${String(+d).padStart(2, "0")}` : null;
    const rg = s.match(/\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})(?:,? \d{4})? (?:to|through|thru|until|–|-) (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})\b/);
    const ua = s.match(/\buntil (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})\b.*?\bafter (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})\b/);
    const un = s.match(/\buntil (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})\b/);
    if (ua) { const a = md(ua[1], ua[2]), b = md(ua[3], ua[4]); if (a && b) out.season = { out: true, from: a, to: b }; }   // not running after a, up to and including b
    else if (rg) { const a = md(rg[1], rg[2]), b = md(rg[3], rg[4]); if (a && b) out.season = { out: false, from: a, to: b }; }   // running a to b
    else if (un) { const b = md(un[1], un[2]); if (b) out.season = { out: false, from: `${year}-01-01`, to: b }; }   // "Monday through Friday until May 2": running up to b
    return out;
  }
  // does a train (or the run of it that left on this date) run on `iso`?
  function runsOnDate(t, iso) {
    if (!iso) return true;
    if (t.days && !t.days.has(weekdayOf(iso))) return false;
    if (t.dates && !t.dates.has(iso)) return false;
    if (t.season) { const inside = t.season.out ? iso > t.season.from && iso <= t.season.to : iso >= t.season.from && iso <= t.season.to; if (t.season.out ? inside : !inside) return false; }
    if (t.every) { const d = daysBetween(t.everyFrom || iso, iso); if (((d % t.every) + t.every) % t.every) return false; }
    return true;
  }
  // printed times that change from a date. PC Table 3 (April 1971): Michigan doesn't observe advance time, so from
  // April 25 the times at its Central-time stops are an hour later and those in Michigan an hour earlier than printed.
  // a stop's ■ covers the Central and Mountain time printed there, not a Pacific time at the same stop (Jasper: ar ■18:45 M.S.T., lv 19:00 P.S.T.)
  const cnSq = s => /■/.test(s.mark || "") ? { arr: (s.arrTz || s.tz) === "PT" ? 0 : 60, dep: (s.depTz || s.tz) === "PT" ? 0 : 60 } : 0;
  // CN prints local clock time: from April 25 to October 30 that's daylight time in Ontario, Quebec, Manitoba and B.C. (not in
  // Saskatchewan or Alberta), an hour ahead of the standard time the map runs on
  const cnDst = s => { const f = z => z === "ET" || z === "PT" || (z === "CT" && /^(MB|ON)$/i.test(s.state || "")) ? -60 : 0; return { arr: f(s.arrTz || s.tz), dep: f(s.depTz || s.tz) }; };
  // CN's eastern tables (Tables 4-14: the Maritimes, Quebec and northern Ontario) print the winter schedule in standard time; Dylan's
  // reading is that the trains kept the same clock times under daylight time from April 25 to October 30 (Atlantic and Eastern)
  const cnDstEast = s => { const f = z => z === "AT" || z === "ET" ? -60 : 0; return { arr: f(s.arrTz || s.tz), dep: f(s.depTz || s.tz) }; };
  // GTW Table 19 (February 1971): a "During period February 1 to April 24, inclusive, and after October 30, add one hour to these times" (Michigan,
  // which kept standard time all year); the Indiana and Illinois times are local clock time, daylight time in summer (South Bend printed in Eastern)
  const gtwA = s => /(^|\s)(a|♆)(\s|$)/.test(s.mark || "") ? 60 : 0;   // CN Table 21 prints the same rule as ♆
  const gtwSummer = s => /^(IN|IL)$/i.test(s.state || "") ? -60 : 0;
  // CN Table 10: z "From June 26 to September 9 add 15 minutes to time shown" (No. 18, Truro-Sydney)
  const cnZ = s => /(^|\s)z(\s|$)/.test(s.mark || "") ? 15 : 0;
  // a rule's shift gives minutes for the whole stop, or { arr, dep } for each time
  const DATE_SHIFTS = [
    { rr: "PC", table: "3", from: "1971-04-25", until: "1971-10-31", shift: s => s.tz === "CT" ? 60 : String(s.state).toUpperCase() === "MI" ? -60 : 0, note: "From April 25, times at the Central-time stops are an hour later and times in Michigan an hour earlier than printed (Michigan doesn't observe advance time)." },
    // CN Table 1 (March 1971): ■ "During period February 1 to April 24, inclusive, and after October 30, add one hour to these times"
    { rr: "CN", table: "1", from: "1971-02-01", until: "1971-04-25", shift: cnSq, note: "Times marked ■ are an hour later than printed from February 1 to April 24 and after October 30." },
    { rr: "CN", table: "1", from: "1971-04-25", until: "1971-10-31", shift: cnDst, group: "cn-dst", note: "From April 25 to October 30 the times printed for Ontario, Quebec, Manitoba and British Columbia are daylight time, an hour ahead of standard time." },
    { rr: "CN", table: "1", from: "1971-10-31", until: "", shift: cnSq, note: "Times marked ■ are an hour later than printed from February 1 to April 24 and after October 30." },
    ...["4", "5", "7", "10", "12", "13", "14", "15", "16", "17", "18", "20", "20a", "21", "22"].map(table => ({ rr: "CN", table, from: "1971-04-25", until: "1971-10-31", shift: cnDstEast, group: "cn-dst", note: "From April 25 to October 30 the printed (standard) times are run as daylight time, an hour earlier by standard time." })),
    { rr: "ONR", table: "22", from: "1971-04-25", until: "1971-10-31", shift: cnDstEast, group: "cn-dst", note: "From April 25 to October 30 the printed (standard) times are run as daylight time, an hour earlier by standard time." },
    // CN Tables 23-27 (Manitoba, Saskatchewan, Alberta, B.C.): same reading as Table 1 — daylight time in Manitoba and B.C., none in Saskatchewan or Alberta
    ...["23", "24", "25", "27"].map(table => ({ rr: "CN", table, from: "1971-04-25", until: "1971-10-31", shift: cnDst, group: "cn-dst", note: "From April 25 to October 30 the times printed for Manitoba and British Columbia are run as daylight time, an hour earlier by standard time." })),
    // Algoma Central (October 1970 table, Eastern Standard time): same reading as CN's eastern tables
    { rr: "ACR", table: "Sault Ste. Marie-Hearst", from: "1971-04-25", until: "1971-10-31", shift: cnDstEast, note: "From April 25 to October 30 the printed (standard) times are run as daylight time, an hour earlier by standard time." },
    { rr: "CN", table: "10", from: "1971-06-26", until: "1971-09-10", shift: cnZ, note: "Times marked z are 15 minutes later from June 26 to September 9." },
    // the rest of Canada (pages 524-543): tables printed in standard time in the fall of 1970, read the same way as CN's eastern tables
    // (Atlantic and Eastern run an hour earlier by standard time April 25-October 30), and those printing B.C. or Manitoba
    // times read like CN Table 1 (Alberta and Saskatchewan kept standard time). Tables with no number are matched by title.
    ...[["CP", ["2", "5", "6", "7", "8", "9", "10", "13", "15", "16"]], ["THB", ["5", "Toronto, Hamilton, Buffalo and the East"]], ["CP", ["Toronto, Hamilton, Buffalo and the East"]],
      ["DAR", ["Halifax-Yarmouth"]], ["CP", ["Digby-Saint John-Montreal-Toronto"]], ["CN", ["Digby-Saint John-Montreal-Toronto"]],
      ["ONR", ["Toronto-North Bay-Timmins-Cochrane-Hearst", "Cochrane-Moosonee", "Englehart-Noranda"]], ["CN", ["Toronto-North Bay-Timmins-Cochrane-Hearst"]],
      ["CGT", ["Mont Joli-Matane"]], ["NJR", ["Montreal-Rouses Point"]]].flatMap(([rr, tables]) => tables.map(table => ({ rr, table, from: "1971-04-25", until: "1971-10-31", shift: cnDstEast, group: "cn-dst", note: "From April 25 to October 30 the printed (standard) times are run as daylight time, an hour earlier by standard time." }))),
    ...[["CP", "1"], ["EN", "Victoria-Courtenay"], ["PGE", "1"], ["GWWD", "St. Boniface-Indian Bay"]].map(([rr, table]) => ({ rr, table, from: "1971-04-25", until: "1971-10-31", shift: cnDst, group: "cn-dst", note: "From April 25 to October 30 the times printed for Ontario, Quebec, Manitoba and British Columbia are run as daylight time, an hour earlier by standard time." })),
    // GTW Table 19: Michigan times (a) are printed for summer, when Michigan's standard time matched Chicago's daylight time
    ...["19", "21"].flatMap(table => [
      { rr: "GTW", table, from: "1971-02-01", until: "1971-04-25", shift: gtwA, group: "gtw-a", note: "Michigan times (a, ♆) are an hour later than printed from February 1 to April 24 and after October 30." },
      { rr: "GTW", table, from: "1971-04-25", until: "1971-10-31", shift: gtwSummer, group: "gtw-summer", note: "From April 25 to October 30 the Indiana and Illinois times are daylight time, an hour ahead of standard time." },
      { rr: "GTW", table, from: "1971-10-31", until: "", shift: gtwA, group: "gtw-a", note: "Michigan times (a, ♆) are an hour later than printed from February 1 to April 24 and after October 30." }])
  ];
  // every rule so far reads the April 1971 Guide's tables. The November 1970 tables print standard time, in force from
  // October 25, 1970, so they need none: a rule applies only to trains from its own guide (source date "1971-04…")
  for (const r of DATE_SHIFTS) r.guide ||= "1971-04";
  const forGuide = (r, t) => !r.guide || String(t.sourceDate || "").startsWith(r.guide);
  // the rules in force on a date, as a key: when it changes, trains need their times worked out again
  // table names come through as "3 — New York-Buffalo-..."
  const onTable = (list, no) => [...list].some(x => x === no || String(x).startsWith(no + " "));
  const shiftKey = (trips, iso) => DATE_SHIFTS.filter(r => iso && iso >= r.from && (!r.until || iso < r.until) && trips.some(t => t.rr === r.rr && onTable(t.tables, r.table) && forGuide(r, t))).map(r => r.rr + r.table + r.from).join(",");

  // Timetable Desk export rows -> trains with absolute Eastern minutes
  // opts.date: the map's date, for printed times that change partway through the guide's life (DATE_SHIFTS)
  function tripsFromExport(rows, opts = {}) {
    const by = new Map();
    for (const r of rows) {
      if (!r.train_id || !r.station_id) continue;
      const k = (r.source || "") + "|" + r.train_id;
      if (!by.has(k)) by.set(k, { key: k, id: r.train_id, section: r.section || "", base: r.section ? String(r.train_id).replace(/\s*\([^)]*\)\s*$/, "") : r.train_id, color: /^#[0-9a-f]{6}$/i.test(r.rr_color || "") ? r.rr_color : "", lineNames: String(r.lines || "").split(/[;\n]+/).map(x => x.trim()).filter(Boolean), source: r.source || "", sourceDate: r.source_date || "", rr: r.rr || "", rrName: r.railroad || "", no: r.train_no || "", name: r.train_name || "", alsoCalled: r.also_called || "", names: r.names || "", combo: r.runs_with || "", comboLead: r.run_lead === "1", freq: r.frequency || "", consist: r.consist || "", notes: r.train_notes || "", tables: new Set(), status: r.status || "", from: r.continues_from || "", to: r.continues_as || "", stops: [] });
      const t = by.get(k); (r.tables || "").split(/;\s*/).filter(Boolean).forEach(x => t.tables.add(x));
      const ign = /^(yes|true|1)$/i.test(String(r.time_ignored || "").trim());
      t.stops.push({ ign, miles: parseFloat(r.miles), printed: ign ? [r.arrival, r.departure].filter(Boolean).join("/") : "", seq: +r.stop_sequence || t.stops.length + 1, sid: r.station_id, name: r.station || r.station_id, town: r.city || "", state: r.state || "", arr: ign ? "" : r.arrival || "", dep: ign ? "" : r.departure || "", el: [r.arrival_elapsed_min, r.departure_elapsed_min].map(v => v === "" || v == null ? NaN : +v), tz: r.tz || "ET", arrTz: r.arrival_tz || r.tz || "ET", depTz: r.departure_tz || r.tz || "ET", mark: r.mark || "", markMeaning: r.mark_meaning || "", notes: r.stop_notes || "", shared: r.stop_section === "shared", sdays: r.stop_days || "", via: String(r.via || "").split(/;\s*/).filter(Boolean), tables: (r.tables || "").split(/;\s*/).filter(Boolean) });
      if (!t.links) { const lk = (txt, dir, kind) => String(txt || "").split(/;\s*/).map(x => x.match(/^(.+?)(?: at (.+?) \((\S+)\))?$/)).filter(m => m && m[1].trim()).map(m => ({ id: m[1].trim(), sid: m[3] || "", at: m[2] || "", dir, kind }));
        t.links = [...lk(r.continues_from, "from", "cars"), ...lk(r.continues_as, "to", "cars"), ...lk(r.connects_from, "from", "conn"), ...lk(r.connects_to, "to", "conn")]; t.tags = String(r.tags || "").split(/;\s*/).filter(Boolean); t.lineOnly = t.tags.includes("lineonly"); }
      if (r.bus_connections && !t.buses) { try { t.buses = JSON.parse(r.bus_connections); } catch { } }   // buses the timetable lists as connections
    }
    const out = [];
    for (const t of by.values()) {
      t.stops.sort((a, b) => a.seq - b.seq);
      // a stop whose printed time can't be right (Desk: "Time off") is kept without its time; unroll puts it between its neighbours
      t.stops = t.stops.filter(s => s.ign || toMin(s.arr) != null || toMin(s.dep) != null);
      if (t.stops.filter(s => !s.ign).length < 2) continue;
      if (t.stops.length < 2) continue;
      // stations entered top-to-bottom for a train that reads upward: times run backwards, so flip
      const seq = t.stops.flatMap(s => [[s.arr, s.arrTz], [s.dep, s.depTz]].filter(x => toMin(x[0]) != null).map(([x, z]) => toMin(x) + (TZ_OFF[z || s.tz] ?? 0)));
      // (a drop of more than 12 hours is the train passing midnight, e.g. Princeton Junction 11:56 pm -> Princeton 12:02 am)
      let up = 0, down = 0, small = 0; for (let i = 1; i < seq.length; i++) { const d = seq[i] - seq[i - 1]; if (d > 0 && d < 720 || d < -720) up++; else if (d < 0 || d >= 720) { down++; if (d < 0) small++; } }
      // a gap of 12 hours or more between two stops (NdeM 353 San Luis Potosí 7:50 to Tampico 20:45) isn't a train read
      // backwards when the Desk's elapsed minutes (from the printed days) keep rising and no time goes backwards
      if (down > up && !small) { const el = t.stops.flatMap(s => [[s.arr, s.el[0]], [s.dep, s.el[1]]].filter(x => toMin(x[0]) != null).map(x => x[1]));
        if (el.length > 1 && el.every(Number.isFinite) && el.every((v, i) => !i || v >= el[i - 1])) down = 0; }
      t.reversed = down > up;
      if (t.reversed) t.stops.reverse();
      t.shiftNote = "";
      if (opts.date) { const rules = DATE_SHIFTS.filter(r => t.rr === r.rr && onTable(t.tables, r.table) && forGuide(r, t) && opts.date >= r.from && (!r.until || opts.date < r.until));
        for (const r of rules) { let any = false; for (const s of t.stops) if (onTable(s.tables, r.table) && !(s.shiftedBy ||= new Set()).has(r.group || r.shift)) { s.shiftedBy.add(r.group || r.shift); const m = r.shift(s); const a = typeof m === "object" ? m.arr || 0 : m || 0, d = typeof m === "object" ? m.dep || 0 : m || 0; if (a || d) { s.shiftArr = (s.shiftArr || 0) + a; s.shiftDep = (s.shiftDep || 0) + d; any = true; } } if (any) t.shiftNote = r.note; } }
      unroll(t);
      t.days = parseDays(t.freq);
      const sv = parseService(t.freq, String(t.sourceDate).slice(0, 4));
      if (sv.every) { t.every = sv.every; t.everyFrom = sv.from || String(t.sourceDate).slice(0, 10) || null; }
      if (sv.dates) { t.dates = sv.dates; t.days = null; }
      if (sv.season) t.season = sv.season;
      for (const s of t.stops) s.daySet = s.sdays ? parseDays(s.sdays) : null;   // days this stop is made (its own calendar day)
      t.tables = [...t.tables];
      out.push(t);
    }
    return out;
  }
  // absolute Eastern minutes from midnight of the day the train leaves its first station
  function unroll(t) {
    let prev = null, add = 0;
    const step = (hhmm, tz, shift = 0) => { const m = toMin(hhmm); if (m == null) return null; let et = m + shift + (TZ_OFF[tz] ?? 0) + add; if (prev != null && et < prev - 5) { add += 1440; et += 1440; } prev = et; return et; };
    for (const s of t.stops) { s.arrAbs = step(s.arr, s.arrTz || s.tz, s.shiftArr); s.depAbs = step(s.dep, s.depTz || s.tz, s.shiftDep); if (s.arrAbs == null) s.arrAbs = s.depAbs; if (s.depAbs == null) s.depAbs = s.arrAbs; }
    // stops whose time is ignored: placed at the average speed between the timed stops either side (by miles where the
    // table gives them, else evenly), with a one-minute stop; one at either end of the run, with nothing to go by, is dropped
    if (t.stops.some(s => s.ign)) {
      const timed = i => t.stops[i] && !t.stops[i].ign;
      for (let i = 0; i < t.stops.length; i++) {
        if (!t.stops[i].ign) continue;
        let a = i - 1; while (a >= 0 && !timed(a)) a--;
        let b = i + 1; while (b < t.stops.length && !timed(b)) b++;
        if (a < 0 || b >= t.stops.length) { t.stops[i].drop = true; continue; }
        const p = t.stops[a], n = t.stops[b], s = t.stops[i];
        const span = Math.abs(n.miles - p.miles), part = Math.abs(s.miles - p.miles);
        const f = span > 0 && part > 0 && part < span ? part / span : (i - a) / (b - a);
        const t0 = p.depAbs ?? p.arrAbs, t1 = n.arrAbs ?? n.depAbs, mid = t0 + (t1 - t0) * f;
        s.arrAbs = Math.max(t0, mid - 0.5); s.depAbs = Math.min(t1, mid + 0.5);
      }
      t.stops = t.stops.filter(s => !s.drop);
    }
    // a minute's stop at every regular station given one time, so trains visibly pause (not at "on signal" / "on notice" stops)
    const flag = s => /on signal|on notice|notice to (the )?(agent|conductor)/i.test(s.markMeaning || "");
    for (let i = 1; i < t.stops.length - 1; i++) {
      const s = t.stops[i], p = t.stops[i - 1];
      if (s.arrAbs != null && s.depAbs != null && s.depAbs - s.arrAbs < 1 && !flag(s)) s.arrAbs = Math.max(s.depAbs - 1, p.depAbs + (s.depAbs - p.depAbs) / 2);
    }
    const base = Math.floor(t.stops[0].depAbs / 1440) * 1440;   // e.g. first time in Central time before midnight Eastern
    for (const s of t.stops) { s.arrAbs -= base; s.depAbs -= base; }
    t.start = t.stops[0].depAbs; t.end = t.stops[t.stops.length - 1].arrAbs;
  }

  // ---------- through runs: one train over several railroads (Dylan, Dec 31) ----------
  const NY_PENN = "STN-00073";
  const trainNames = t => new Set([t.name, ...String(t.names || "").split(";")].join("/").replace(/\([^()]*(?:\([^()]*\)[^()]*)*\)|\[[^\]]*\]/g, "").split("/").map(x => x.toLowerCase().replace(/["“”]/g, "").replace(/^\s*the\s+/, "").trim()).filter(Boolean));
  const mod = (a, n) => ((a % n) + n) % n;
  const at = (t, sid) => t.stops.findIndex(s => s.sid === sid);
  // where train a's cars go over to train b: stop i of a, stop j of b. A station one of them doesn't print (SCL trains in Nov 1968
  // have no Richmond stop) counts as that train's end
  function carsJoin(a, b, sid) {
    let i = at(a, sid), j = at(b, sid);
    if (!sid) { const e = a.stops[a.stops.length - 1].sid; i = a.stops.length - 1; j = at(b, e); }
    if (i < 0 && j === 0) i = a.stops.length - 1; else if (j < 0 && i === a.stops.length - 1) j = 0;
    return i < 0 || j < 0 ? null : { i, j, wait: mod(b.stops[j].depAbs - a.stops[i].arrAbs, 1440) };
  }
  // the whole run of a train as [{t, a, b, shift}]: train t from its stop a to its stop b, leaving `shift` days after train t0.
  // From each end it goes on to the train its cars run on in: one with the same name first, or one with no name (Penn Central 63
  // under the Montreal Limited: only as far as Albany). A train with another name is taken in only when its own run is the shorter of the two
  // and leaves within 90 minutes (the Silver Star north of Washington), from New York. Everything else is a connecting section.
  // links(t): [{t, kind, dir, sid}]; pref(t): higher = preferred between equals (running on the day shown)
  function runPath(t0, links, pref = () => 0, ownOnly = false) {
    const names = trainNames(t0), segs = [{ t: t0, a: 0, b: t0.stops.length - 1, shift: 0 }], seen = new Set([t0]);
    const len = g => { let d = 0; for (let k = g.a; k < g.b; k++) d += g.t.legs?.[k]?.len || 0; return d; };
    const total = () => segs.reduce((s, g) => s + len(g), 0);
    for (const dir of ["from", "to"]) for (let n = 0; n < 12; n++) {
      const g = dir === "to" ? segs[segs.length - 1] : segs[0], cur = g.t, c = [];
      if (g.other && cur.stops[dir === "to" ? g.b : g.a].sid === NY_PENN) break;   // under another name: New York is where its cars came from
      for (const l of links(cur)) {
        if (l.kind !== "cars" || l.dir !== dir || seen.has(l.t) || l.t.lineOnly) continue;
        const J = dir === "to" ? carsJoin(cur, l.t, l.sid) : carsJoin(l.t, cur, l.sid); if (!J) continue;
        if (dir === "to" ? J.i !== cur.stops.length - 1 || J.j >= l.t.stops.length - 1 : J.j !== 0 || J.i < 1) continue;   // the cars leave (or join) it on the way: a section
        const seg = dir === "to" ? { t: l.t, a: J.j, b: l.t.stops.length - 1 } : { t: l.t, a: 0, b: J.i };
        const nm = trainNames(l.t), same = [...nm].some(x => names.has(x)), other = nm.size > 0 && !same;
        if (other) { const k = at(l.t, NY_PENN); if (k > seg.a && k < seg.b) dir === "to" ? seg.b = k : seg.a = k; if (ownOnly || !names.size || J.wait > 90 || len(seg) >= total() || runPath(l.t, links, pref, true).reduce((s, x) => s + len(x), 0) >= total()) continue; }
        if (J.wait > 240) continue;
        seg.shift = dir === "to" ? g.shift + Math.ceil((cur.stops[J.i].arrAbs - l.t.stops[J.j].depAbs) / 1440) : g.shift + Math.floor((cur.stops[J.j].depAbs - l.t.stops[J.i].arrAbs) / 1440);
        seg.other = other; c.push({ seg, same, score: (same ? 8 : other ? 0 : 4) + (String(l.t.no) === String(cur.no) ? 2 : 0) + (pref(l.t) ? 1 : 0) });
      }
      c.sort((x, y) => y.score - x.score);
      if (!c.length || (c.length > 1 && !c[0].same && c[0].score === c[1].score)) break;   // several trains take its cars and none is this one: it ends here
      seen.add(c[0].seg.t); dir === "to" ? segs.push(c[0].seg) : segs.unshift(c[0].seg);
    }
    return segs;
  }
  // cars changing trains stay in sight: a train that starts with another's cars stands at its first station from the time they
  // arrive (`waitFrom`), and one whose cars are picked up on the way stands at its last until that train comes in (`waitTo`); up to 4 hours
  function setWaits(trips, links) {
    for (const t of trips) { t.waitFrom = []; t.waitTo = []; }
    for (const a of trips) for (const l of links(a)) { if (l.kind !== "cars" || l.dir !== "to" || l.t.lineOnly) continue;
      const b = l.t, i = at(a, l.sid), j = at(b, l.sid); if (i < 0 || j < 0) continue;
      if (j === 0) { const w = mod(b.stops[0].depAbs - a.stops[i].arrAbs, 1440); if (w > 0 && w <= 240) b.waitFrom.push({ t: a, w, k: Math.round((a.stops[i].arrAbs + w - b.stops[0].depAbs) / 1440) }); }
      else if (i === a.stops.length - 1) { const w = mod(b.stops[j].arrAbs - a.end, 1440); if (w > 0 && w <= 240) a.waitTo.push({ t: b, w, k: Math.round((a.end + w - b.stops[j].arrAbs) / 1440) }); } }
  }

  // ---------- service with no train times (Dylan, Dec 30) ----------
  // Tables that list stations only (suburban service) and station lists with a frequency (Long Island Table 1): drawn as lines,
  // no trains. service: [{source, sourceDate, rr, rrName, no, title, pages, inGuide, secs: [[[StationID, miles|null], …], …], freq: {StationID: "½ hr"}}]
  // Lists that aren't printed in line order (alphabetical, or branches run together) take their order from here.
  const n5 = s => s.split(" ").map(x => "STN-" + x.padStart(5, "0"));
  const SERVICE_RUNS = {
    LIRR: ["73 76 89 90 91 101 102 103 104 105 106 112 113 114 126 127 128 3823 141 142 143 144 145 146 147 148 149 150 151 152 153 154",   // main line
      "128 129 130 131 132 133 134 135 136 137 138 139 140", "114 115 116 117 118 119 120 121 122 123 124 125", "106 107 108 109 110 111",   // Port Jefferson, Oyster Bay, Hempstead
      "76 77 3827 78 79 80 81 82 83 84 85 86 87 88", "91 213 212 211 203 197 196 195 194 193 192 191 190 189 188 187 186 185 183 182 181 180 179 178 177 176 175 174 173",   // Port Washington; Babylon and Patchogue
      "91 215 214 212", "141 184 183", "197 198 199 200 201 202", "203 204 205 206 207 208 209 210", "203 216 217 218 219 220",   // St. Albans, Central Branch, Long Beach, Far Rockaway, West Hempstead
      "97 98 100 91", "74 96 95 94 93 92 91", "74 75 76"].map(n5),   // Atlantic, lower Montauk, Long Island City
    // Penn Central Table 41, Nov 1970 (Metropolitan Region): Hudson, Harlem, New Haven, New Canaan, Danbury–Pittsfield, Waterbury
    PC: ["282 362 620 588 607 657 602 647 635 611 599 670 578 583 586 566 539 592 653 629 639 623 283 560 622 562 606 626 601 573 553 540 552 615 284",
      "620 603 608 655 621 572 543 667 666 659 612 571 546 656 559 640 585 664 590 665 658 594 610 587 654 630 550 609 541 593 579 633 561 545 624 625 648 669 567 649 660 537 605 555 589 558 628 551",
      "666 632 554 627 617 596 600 584 638 631 582 557 636 619 361 618 564 637 360 568 663 581 643 569 359 651 604 351", "361 576 645 646 671 652 614",
      "360 668 549 575 544 634 542 563 547 616 574 595 556 662 570 548 642 580 591 650 597 598 293", "359 565 538 641 613 661"].map(n5),
    PATH: ["1203 1204 1205 1206 1208 221", "1202 1201 1200 1199 1198 1005", "1198 1207 1204", "1005 1207"].map(n5)
  };
  // terminals such a list leaves out, but its trains ran from: Grand Central; the North Western's station for its suburban table
  const SERVICE_ENDS = new Set(["STN-00282"]), SERVICE_FROM = { CNW: "STN-01178" };
  const crowMiles = (a, b) => { const r = Math.PI / 180, h = Math.sin((b.lat - a.lat) * r / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lon - a.lon) * r / 2) ** 2; return 7917.5 * Math.asin(Math.sqrt(h)); };
  // the station-to-station pieces of one list. Within a section each station follows the one above; a section that starts on a branch
  // joins the station it leaves from: the one nearest it in miles that is no farther away than the printed miles allow
  function servicePairs(e, stations) {
    const pairs = [], seen = new Set(), at = sid => stations.get(sid);
    const add = (a, b) => { if (a === b || !at(a) || !at(b)) return; const k = [a, b].sort().join("|"); if (!seen.has(k)) { seen.add(k); pairs.push([a, b]); } };
    const fits = (a, b) => at(a[0]) && at(b[0]) && a[1] != null && b[1] != null && b[1] > a[1] && crowMiles(at(a[0]), at(b[0])) <= (b[1] - a[1]) * 1.05 + 0.3;
    const runs = (e.freq || e.rr === "PATH") && SERVICE_RUNS[e.rr];   // other tables of these railroads are in line order
    if (runs) { const has = new Set([...e.secs.flat().map(r => r[0]), ...SERVICE_ENDS]); for (const r of runs) { const l = r.filter(x => has.has(x) && at(x)); for (let i = 1; i < l.length; i++) add(l[i - 1], l[i]); } return pairs; }
    const from = SERVICE_FROM[e.rr], secs = (from ? [[[from, 0]], ...e.secs] : e.secs).map(sec => sec.filter(r => at(r[0]))).filter(sec => sec.length);
    secs.forEach((sec, k) => {
      for (let i = 1; i < sec.length; i++) add(sec[i - 1][0], sec[i][0]);
      if (!k) return;
      const best = secs.slice(0, k).flat().filter(r => r[0] !== sec[0][0] && fits(r, sec[0])).sort((a, b) => b[1] - a[1])[0];
      if (best && !secs.slice(0, k).flat().some(r => r[0] === sec[0][0])) add(best[0], sec[0][0]);
    });
    // a section that ends short of a station farther down the list (two routes that come together again) joins it
    secs.forEach((sec, k) => { const end = sec[sec.length - 1], nx = secs.slice(k + 1).flat().filter(r => fits(end, r)).sort((a, b) => a[1] - b[1])[0]; if (nx) add(end[0], nx[0]); });
    return pairs;
  }
  // as trains with no times, so prepareTrips finds their routes like any train's
  function serviceTrips(service, source, stations) {
    return (service || []).filter(e => e.source === source).flatMap((e, i) => servicePairs(e, stations).map(([a, b], j) => ({ id: `${e.rr} service ${i}.${j}`, rr: e.rr, rrName: e.rrName, tags: [], entry: e,
      stops: [a, b].map(sid => ({ sid, name: stations.get(sid).name, depAbs: 0, arrAbs: 0 })) })));
  }

  // ---------- served-by matching ----------
  const STOP = /\b(the|railroad|railway|railways|rail|road|company|corporation|corp|transportation|co|inc|lines?|system)\b/g;
  const normRR = s => String(s || "").toLowerCase().replace(/&/g, " and ").replace(/[^a-z ]/g, " ").replace(STOP, " ").replace(/\band\b/g, " ").replace(/\s+/g, " ").trim();
  function servedBy(served, rrName, rrAbbrev) {
    if (!served) return false;
    const want = normRR(rrName); if (!want && !rrAbbrev) return false;
    const ab = String(rrAbbrev || "").toLowerCase().replace(/[^a-z0-9]/g, "");
    const inside = (short, long) => short.split(" ").length >= 2 && (" " + long + " ").includes(" " + short + " ");
    return String(served).split(/[;,/]/).some(part => {
      const p = normRR(part); if (!p) return false;
      if (ab && part.toLowerCase().replace(/[^a-z0-9]/g, "") === ab) return true;
      return want && (p === want || inside(p, want) || inside(want, p));
    });
  }
  // nearest "S1970Nov"-style field to a date; fields: [{name, alias}]
  const MON = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
  function fieldDate(f) {
    const s = f.name + " " + (f.alias || "");
    let m = s.match(/S(\d{4})([A-Za-z]{3})/); if (m && MON.includes(m[2].toLowerCase())) return +m[1] * 12 + MON.indexOf(m[2].toLowerCase());
    m = (f.alias || "").match(/(\d{4})\s*-\s*([A-Za-z]{3})/); if (m && MON.includes(m[2].toLowerCase())) return +m[1] * 12 + MON.indexOf(m[2].toLowerCase());
    m = f.name.match(/Served_([A-Za-z]{3})(\d{2})/); if (m && MON.includes(m[1].toLowerCase())) return (1900 + +m[2]) * 12 + MON.indexOf(m[1].toLowerCase());
    // month name then year, e.g. "Served by - April 1971" or Served_by_April_1971
    m = s.match(/\b([A-Za-z]{3})[a-z]*[\s_\-]*(\d{4})\b/); if (m && MON.includes(m[1].toLowerCase())) return +m[2] * 12 + MON.indexOf(m[1].toLowerCase());
    m = s.match(/_([A-Za-z]{3})[a-z]*_*(\d{4})/); if (m && MON.includes(m[1].toLowerCase())) return +m[2] * 12 + MON.indexOf(m[1].toLowerCase());
    return null;
  }
  function servedField(fields, iso) {
    const m = String(iso || "").match(/^(\d{4})-(\d{2})/); if (!m) return null;
    const want = +m[1] * 12 + +m[2] - 1;
    let best = null; for (const f of fields) { const d = fieldDate(f); if (d == null) continue; const gap = Math.abs(d - want) + (d > want ? 0.5 : 0); if (!best || gap < best.gap) best = { name: f.name, alias: f.alias, gap }; }
    return best;
  }

  // ---------- rail network ----------
  // lines: [{paths: [[[lon,lat],...]], attrs}] ; each edge remembers its line
  function buildNetwork(lines, opts = {}) {
    const step = opts.densify ?? 400, join = opts.join ?? 600, cell = 2000;
    const nodes = [], adj = [], key = new Map();
    const nodeOf = p => { const k = Math.round(p[0]) + "," + Math.round(p[1]); if (key.has(k)) return key.get(k); const id = nodes.length; nodes.push(p); adj.push([]); key.set(k, id); return id; };
    const segs = [];
    const link = (a, b, li) => { if (a === b) return; const d = dist(nodes[a], nodes[b]); adj[a].push([b, d, li]); adj[b].push([a, d, li]); if (li >= 0) segs.push([a, b, li]); };
    const ends = [];
    lines.forEach((ln, li) => {
      for (const path of ln.paths) {
        const m = path.map(toMerc); if (m.length < 2) continue;
        let prev = nodeOf(m[0]); ends.push([prev, li]);
        for (let i = 1; i < m.length; i++) {
          const a = m[i - 1], b = m[i], n = Math.max(1, Math.ceil(dist(a, b) / step));
          for (let j = 1; j <= n; j++) { const cur = nodeOf([a[0] + (b[0] - a[0]) * j / n, a[1] + (b[1] - a[1]) * j / n]); link(prev, cur, li); prev = cur; }
        }
        ends.push([prev, li]);
      }
    });
    // where two different lines cross (or one runs into the middle of another) without sharing a point, add a junction
    { const sg = new Map(), done = new Set(); let added = 0;
      segs.forEach((sgm, k) => { const a = nodes[sgm[0]], b = nodes[sgm[1]];
        for (let x = Math.floor(Math.min(a[0], b[0]) / cell); x <= Math.floor(Math.max(a[0], b[0]) / cell); x++)
          for (let y = Math.floor(Math.min(a[1], b[1]) / cell); y <= Math.floor(Math.max(a[1], b[1]) / cell); y++) { const kk = x + ":" + y; if (!sg.has(kk)) sg.set(kk, []); sg.get(kk).push(k); } });
      for (const list of sg.values()) for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
        const s1 = segs[list[i]], s2 = segs[list[j]]; if (s1[2] === s2[2]) continue;
        if (s1[0] === s2[0] || s1[0] === s2[1] || s1[1] === s2[0] || s1[1] === s2[1]) continue;
        const pk = list[i] < list[j] ? list[i] + "," + list[j] : list[j] + "," + list[i]; if (done.has(pk)) continue; done.add(pk);
        const p = nodes[s1[0]], r = [nodes[s1[1]][0] - p[0], nodes[s1[1]][1] - p[1]], q = nodes[s2[0]], v = [nodes[s2[1]][0] - q[0], nodes[s2[1]][1] - q[1]];
        const den = r[0] * v[1] - r[1] * v[0]; if (Math.abs(den) < 1e-9) continue;
        const t = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / den, u = ((q[0] - p[0]) * r[1] - (q[1] - p[1]) * r[0]) / den;
        if (t < 0 || t > 1 || u < 0 || u > 1) continue;
        const X = nodeOf([p[0] + t * r[0], p[1] + t * r[1]]);
        for (const e of [s1[0], s1[1]]) link(X, e, s1[2]); for (const e of [s2[0], s2[1]]) link(X, e, s2[2]); added++;
      }
      opts.stats && (opts.stats.crossings = added); }
    const net = { nodes, adj, cell, grid: new Map(), lines };
    nodes.forEach((p, i) => { const k = gk(net, p); if (!net.grid.has(k)) net.grid.set(k, []); net.grid.get(k).push(i); });
    // close small gaps where a line ends near another line
    for (const [e, li] of ends) {
      if (adj[e].length > 1) continue;
      const local = new Set([e]); let fr = [e];
      for (let h = 0; h < 4; h++) { const nf = []; for (const f of fr) for (const [x] of adj[f]) if (!local.has(x)) { local.add(x); nf.push(x); } fr = nf; }
      const cand = nearestNodes(net, nodes[e], join).find(n => !local.has(n));
      if (cand !== undefined) link(e, cand, -1);
    }
    net.comp = components(net);
    return net;
  }
  function components(net) {
    const comp = new Int32Array(net.nodes.length).fill(-1); let c = 0;
    for (let i = 0; i < net.nodes.length; i++) { if (comp[i] !== -1) continue; const st = [i]; comp[i] = c; while (st.length) { const u = st.pop(); for (const [v] of net.adj[u]) if (comp[v] === -1) { comp[v] = c; st.push(v); } } c++; }
    return comp;
  }
  const gk = (net, p) => Math.floor(p[0] / net.cell) + ":" + Math.floor(p[1] / net.cell);
  function nearestNodes(net, p, maxD) {
    const r = Math.ceil(maxD / net.cell), cx = Math.floor(p[0] / net.cell), cy = Math.floor(p[1] / net.cell), out = [];
    for (let x = cx - r; x <= cx + r; x++) for (let y = cy - r; y <= cy + r; y++) for (const i of net.grid.get(x + ":" + y) || []) { const d = dist(p, net.nodes[i]); if (d <= maxD) out.push([i, d]); }
    return out.sort((a, b) => a[1] - b[1]).map(a => a[0]);
  }
  // nearest node on each separate piece of network within maxD
  // with a train's line preferences (fac), also the nearest node on one of its own railroad's lines, even on a piece already
  // listed: a station between two railroads' lines (Lemont: Alton and Santa Fe; Montreal's West Island: CN and CP) then
  // starts on the train's own line instead of the other road's (Dylan, Dec 22)
  function candidates(net, p, maxD, fac) {
    const out = [], seen = new Set(), ids = nearestNodes(net, p, maxD);
    const own = id => !!fac && net.adj[id].some(e => e[2] >= 0 && fac(e[2]) <= 1);
    for (const id of ids) { const k = net.comp[id]; if (seen.has(k)) continue; seen.add(k); out.push({ id, d: dist(p, net.nodes[id]), comp: k, own: own(id) }); }
    // and the nearest node on each other line of its own railroad within reach (up to four): paired track drawn as two lines
    // (ATSF/DRGW Joint Line, Palmer Lake to Denver) meets only at its ends, so each station must start on the same one (Dec 23)
    if (fac) { const lineSeen = new Set(out.flatMap(c => net.adj[c.id].map(e => e[2]))); let extra = 0;
      for (const id of ids) { if (extra >= 4) break; const ls = net.adj[id].filter(e => e[2] >= 0 && fac(e[2]) <= 1).map(e => e[2]);
        if (!ls.length || ls.every(l => lineSeen.has(l)) || out.some(c => c.id === id)) continue;
        ls.forEach(l => lineSeen.add(l)); out.push({ id, d: dist(p, net.nodes[id]), comp: net.comp[id], own: true }); extra++; } }
    for (const c of out) c.lines = new Set(net.adj[c.id].map(e => e[2]).filter(l => l >= 0));
    return out;
  }
  function closestBreak(net, ca, cb, a, b) {
    const comps = new Set(cb.map(c => c.comp));
    const pad = 20000, x0 = Math.min(a[0], b[0]) - pad, x1 = Math.max(a[0], b[0]) + pad, y0 = Math.min(a[1], b[1]) - pad, y1 = Math.max(a[1], b[1]) + pad;
    let best = null;
    for (const c of ca) for (let i = 0; i < net.nodes.length; i++) {
      if (net.comp[i] !== c.comp || net.adj[i].length > 1) continue;   // breaks are at line ends
      const p = net.nodes[i]; if (p[0] < x0 || p[0] > x1 || p[1] < y0 || p[1] > y1) continue;
      for (const j of nearestNodes(net, p, 15000)) { if (!comps.has(net.comp[j])) continue; const d = dist(p, net.nodes[j]); if (!best || d < best.d) best = { d, at: [(p[0] + net.nodes[j][0]) / 2, (p[1] + net.nodes[j][1]) / 2] }; break; }
    }
    if (best) best.d *= Math.cos(Math.atan(Math.sinh(best.at[1] / R)));   // map metres to ground metres
    return best;
  }
  // A* with per-line cost factor (>= 1), so straight-line distance stays a valid estimate
  // limit: only look at points whose distance to both ends adds up to no more than this (an ellipse around the two stations),
  // so a search can't wander over the whole continent when the lines nearby cost extra
  function route(net, s, t, factor, limit = Infinity) {
    if (s === t) return { ids: [s], lines: [], steps: [] };
    const start = net.nodes[s];
    const n = net.nodes.length, G = new Float64Array(n).fill(Infinity), P = new Int32Array(n).fill(-1), PL = new Int32Array(n).fill(-2);
    const goal = net.nodes[t], h = i => dist(net.nodes[i], goal);
    const heap = [[h(s), s]]; G[s] = 0; let pops = 0;
    const push = x => { heap.push(x); let i = heap.length - 1; while (i) { const p = (i - 1) >> 1; if (heap[p][0] <= heap[i][0]) break; [heap[p], heap[i]] = [heap[i], heap[p]]; i = p; } };
    const pop = () => { const top = heap[0], last = heap.pop(); if (heap.length) { heap[0] = last; let i = 0; for (;;) { const l = 2 * i + 1, r = l + 1; let m = i; if (l < heap.length && heap[l][0] < heap[m][0]) m = l; if (r < heap.length && heap[r][0] < heap[m][0]) m = r; if (m === i) break; [heap[m], heap[i]] = [heap[i], heap[m]]; i = m; } } return top; };
    const fcache = new Map(); const fac = li => { if (!fcache.has(li)) fcache.set(li, li < 0 ? 1.5 : factor(li)); return fcache.get(li); };
    while (heap.length) {
      const [f, u] = pop(); if (u === t) break; if (f - h(u) > G[u] + 1e-6) continue;
      if (++pops > 4e6) return { tooBig: true };
      for (const [v, w, li] of net.adj[u]) { const g = G[u] + w * fac(li); if (g < G[v]) { if (limit < Infinity && G[v] === Infinity && dist(start, net.nodes[v]) + h(v) > limit) continue; G[v] = g; P[v] = u; PL[v] = li; push([g + h(v), v]); } }
    }
    if (G[t] === Infinity) return null;
    const ids = [], used = new Set(), steps = []; for (let u = t; u !== -1; u = P[u]) { ids.push(u); if (PL[u] >= 0) used.add(PL[u]); if (P[u] !== -1) steps.push([P[u], u, PL[u]]); }
    return { ids: ids.reverse(), lines: [...used], steps };
  }

  // stations: Map StationID -> {lon, lat, name}; lineFactor(rrName, rr) -> (lineIndex) -> factor
  // net: the rail network, or a function that builds it (only called when a leg isn't in opts.seed, the routes saved from last time)
  // how strongly a train prefers each line (lower = preferred): lines picked for it in the Timetable Desk, then lines its railroad
  // served at this date ("Served by" field), then any passenger line. Shared by the map and the routes job (scripts/build_routes.js).
  function lineFactorFor(lines, field) {
    const sv = ln => field ? String(ln.attrs[field] || "").trim() : "";
    return (rrName, rr, t) => { const pick = new Set((t?.lineNames || []).map(n => n.toLowerCase())); return li => { const ln = lines[li], s = sv(ln); if (pick.size) return pick.has(String(ln.attrs.Name || "").toLowerCase()) ? 1 : servedBy(s, rrName, rr) ? 2.5 : s ? 4 : 6; return servedBy(s, rrName, rr) ? 1 : s ? 2.2 : 4; }; };
  }
  // a station-to-station route, kept small: points rounded to the metre and stored as differences
  function packLeg(g) {
    const p = []; let x = 0, y = 0; for (const q of g.pts) { const a = Math.round(q[0]), b = Math.round(q[1]); p.push(a - x, b - y); x = a; y = b; }
    const o = { d: p }; for (const k of ["straight", "long", "why", "fix", "at", "snap", "fromName", "toName"]) if (g[k]) o[k] = g[k];
    if (g.used?.length) o.used = g.used; return o;
  }
  function unpackLeg(o) {
    const pts = []; let x = 0, y = 0;
    if (o.d) for (let k = 0; k < o.d.length; k += 2) { x += o.d[k]; y += o.d[k + 1]; pts.push([x, y]); }
    else if (o.p) for (let k = 0; k < o.p.length; k += 2) pts.push([o.p[k], o.p[k + 1]]);   // older saved form
    const cum = [0]; for (let k = 1; k < pts.length; k++) cum.push(cum[k - 1] + Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]));
    const { d, p, g, ...rest } = o;
    return { straight: false, long: false, why: "", fix: "", at: null, snap: "", used: [], ...rest, pts, cum, len: cum[cum.length - 1] };
  }

  function prepareTrips(trips, stations, netArg, lineFactor, opts = {}) {
    const maxSnap = opts.maxSnap ?? 3000;
    let netBuilt = typeof netArg === "function" ? null : netArg;
    const getNet = () => netBuilt || (netBuilt = netArg ? netArg() : null);
    const legCache = new Map(), missing = new Map(), warnings = [], unmapped = new Set();
    for (const [k, g] of opts.seed || []) legCache.set(k, { ...g, trains: new Set(), seeded: true });
    const out = [];
    for (const t of trips) {
      const away = (t.tags || []).some(x => /^not mapped/i.test(x));   // Mexico and Central America: in the Guide, left off the map for now
      if (away) unmapped.add(t.id);
      const ok = t.stops.filter(s => { const st = stations.get(s.sid); if (!st) { if (!away && !(t.tags || []).some(x => /^mixed/i.test(x))) missing.set(s.sid, s.name); return false; }   /* a mixed train's small stations stay off the layer on purpose */ s.st = st; s.p = toMerc([st.lon, st.lat]); return true; });
      if (ok.length < 2) continue;
      const trip = { ...t, stops: ok, legs: [] };
      const fac = netArg && lineFactor ? lineFactor(t.rrName, t.rr, t) : null;
      const legGeom = (a, b) => {
        const ck = (t.rrName || t.rr) + "|" + (t.lineNames || []).join(";") + "|" + a.sid + "|" + b.sid;
        let geom = legCache.get(ck);
        if (!geom) { geom = buildGeom(a, b); legCache.set(ck, geom); }
        return geom;
      };
      // one station-to-station piece of track (shared by trains of the same railroad between the same stations)
      function buildGeom(a, b) {
          const net = getNet();
          let pts = null, used = [], why = "", fix = "", at = null, long = false;
          const own = opts.legs?.get(a.sid + ">" + b.sid);
          if (own) pts = [a.p, ...own, b.p];
          else if (net) {
            const ca = candidates(net, a.p, maxSnap, fac), cb = candidates(net, b.p, maxSnap, fac);
            // pairs on one connected piece, nearest first; a pair on the train's own lines at both ends is tried first,
            // and the next pairs are tried in turn while a route is only a long detour or isn't found
            const pairs = []; for (const x of ca) for (const y of cb) if (x.comp === y.comp) pairs.push([x, y]);
            const same = pr => [...pr[0].lines].some(l => pr[1].lines.has(l));
            pairs.sort((p1, p2) => (p2[0].own && p2[1].own) - (p1[0].own && p1[1].own) || same(p2) - same(p1) || p1[0].d + p1[1].d - p2[0].d - p2[1].d);
            // among pairs on the train's own lines at both ends the cheapest wins: the route plus 15 times the way from each
            // station to its line. Paired track still keeps both stations on one track (the other choice is a long way round), but a
            // station standing on its line doesn't jump to another one 2 km away (New Rochelle to 125th Street by way of Hell Gate,
            // Roslindale to Back Bay past the West Roxbury branch; Dylan, Dec 30)
            const best = pairs[0], tries = []; let pickCost = Infinity, pickOwn = null;
            const bothOwn = pr => !!(pr[0].own && pr[1].own);
            for (const pr of pairs.slice(0, 8)) {
              if (pickOwn && (pickOwn.own !== bothOwn(pr) || !pickOwn.own)) break;
              const snapCost = 15 * (pr[0].d + pr[1].d);
              if (snapCost + dist(net.nodes[pr[0].id], net.nodes[pr[1].id]) >= pickCost) continue;
              const o = { pts: null, used: [], why: "", fix: "", at: null, long: false };
              const sd = dist(net.nodes[pr[0].id], net.nodes[pr[1].id]);
              const r = route(net, pr[0].id, pr[1].id, fac, sd * 5 + 25000);
              if (r && r.tooBig) { o.why = "the route search between them gave up (too large an area to search)"; o.fix = "Tell Claude: this is a map problem, not a data problem."; }
              else if (r) {
                const via = r.ids.map(k => net.nodes[k]); const len = via.reduce((s, p, k) => k ? s + dist(via[k - 1], p) : 0, 0);
                const ownLen = r.steps.reduce((s, [u, v, li]) => s + (li >= 0 && fac && fac(li) <= 1 ? dist(net.nodes[u], net.nodes[v]) : 0), 0);
                if (len < dist(a.p, b.p) * 3 + 8000) { o.pts = [a.p, ...via, b.p]; o.used = r.lines; }
                else if (ownLen >= len * 0.8) { o.pts = [a.p, ...via, b.p]; o.used = r.lines; o.long = true; }
                else { o.why = "the only rail route found is a long detour over other railroads' lines"; o.fix = "Check for a missing or broken line between these stations, or fill in “Served by” on the lines this train used."; o.at = [(a.p[0] + b.p[0]) / 2, (a.p[1] + b.p[1]) / 2]; }
              } else { o.why = "no connected rail line between them"; o.fix = "Check the lines layer between these stations for a gap."; }
              tries.push(o);
              if (o.pts && !o.long) { const c = snapCost + r.steps.reduce((s, [u, v, li]) => s + dist(net.nodes[u], net.nodes[v]) * (li < 0 ? 1.5 : fac ? fac(li) : 1), 0); if (c < pickCost) { pickCost = c; pickOwn = { own: bothOwn(pr), o }; } }
            }
            const pick = pickOwn?.o || tries.find(o => o.pts) || tries[0];
            if (pick) ({ pts, used, why, fix, at, long } = pick);
            if (best) {
            } else if (!ca.length || !cb.length) {
              const far = !ca.length ? a : b; why = `${far.name} is more than ${maxSnap / 1000} km from any line`; fix = `Move the ${far.name} station point onto its line, or add the missing line.`; at = far.p;
            } else {
              const br = closestBreak(net, ca, cb, a.p, b.p);
              why = "the lines near these two stations don't join up" + (br ? ` (the nearest break is about ${br.d >= 1000 ? (br.d / 1000).toFixed(1) + " km" : Math.round(br.d) + " m"} wide, marked on the map with an orange ring)` : "");
              fix = "In the lines layer, extend or snap the line ends so they meet at the marked spot (gaps under 600 m are closed automatically)."; at = br ? br.at : null;
            }
          }
          const straight = !pts; if (!pts) pts = [a.p, b.p];
          let snap = "";
          if (straight && net) { const nm = p => { const c = candidates(net, p, maxSnap)[0]; if (!c) return "no line within reach"; const li = (net.adj[c.id].find(e => e[2] >= 0) || [])[2]; const ln = net.lines[li]; return `${(ln && (ln.attrs.Name || ln.attrs.NAME)) || "line " + li} (${Math.round(c.d * Math.cos(Math.atan(Math.sinh(p[1] / R))))} m away)`; };
            snap = `${a.name} attaches to ${nm(a.p)}; ${b.name} attaches to ${nm(b.p)}`; }
          const cum = [0]; for (let k = 1; k < pts.length; k++) cum.push(cum[k - 1] + dist(pts[k - 1], pts[k]));
          if (why) warnings.push(`${a.name} → ${b.name}: ${why}`);
          return { pts, cum, len: cum[cum.length - 1], straight, used, long, why, fix, at, snap, fromName: a.name, toName: b.name, trains: new Set() };
      }
      for (let i = 0; i < ok.length - 1; i++) {
        const a = ok[i], b = ok[i + 1];
        // "via Orlando" in the timetable: the leg runs through those stations (no stop), so it's routed in pieces
        const vias = (b.via || []).filter(sid => sid !== a.sid && sid !== b.sid).map(sid => { const st = stations.get(sid); return st ? { sid, name: st.name, p: toMerc([st.lon, st.lat]) } : null; }).filter(Boolean);
        if (vias.length) {
          const pts0 = [a, ...vias, b], parts = [];
          for (let k = 0; k < pts0.length - 1; k++) parts.push(legGeom(pts0[k], pts0[k + 1]));
          const pts = parts.flatMap((g, k) => k ? g.pts.slice(1) : g.pts), cum = [0]; for (let k = 1; k < pts.length; k++) cum.push(cum[k - 1] + dist(pts[k - 1], pts[k]));
          const bad = parts.find(g => g.straight);
          const geom = { pts, cum, len: cum[cum.length - 1], straight: false, used: [...new Set(parts.flatMap(g => g.used))], long: parts.some(g => g.long), why: "", fix: "", at: null, snap: "", fromName: a.name, toName: b.name, via: vias.map(v => v.name), trains: new Set([t.id]) };
          if (bad) bad.trains.add(t.id);
          trip.legs.push({ from: a, to: b, t0: a.depAbs, t1: b.arrAbs, ...geom });
          continue;
        }
        const geom = legGeom(a, b);
        geom.trains.add(t.id);
        trip.legs.push({ from: a, to: b, t0: a.depAbs, t1: b.arrAbs, ...geom });
      }
      trip.start = ok[0].depAbs; trip.end = ok[ok.length - 1].arrAbs;
      out.push(trip);
    }
    return { trips: out, legs: [...legCache.values()], legCache, missing: [...missing].map(([id, name]) => ({ id, name })), unmapped: [...unmapped], warnings: [...new Set(warnings)] };
  }

  // t: minutes into the selected day (Eastern). runsOn(trip, daysBack) says if the run that left `daysBack` days ago operates.
  // point `d` metres along a leg
  function pointAt(L, d) {
    d = Math.max(0, Math.min(L.len, d));
    let k = 1; while (k < L.cum.length - 1 && L.cum[k] < d) k++;
    const a = L.pts[k - 1], b = L.pts[k], seg = L.cum[k] - L.cum[k - 1], g = seg > 0 ? (d - L.cum[k - 1]) / seg : 0;
    return [a[0] + (b[0] - a[0]) * g, a[1] + (b[1] - a[1]) * g];
  }
  // last stop a run actually makes: where a stop's own days leave out the day the train gets there, the run ends at the stop before
  // depDay: weekday (0 = Sunday) the run left its first station
  function lastStopFor(trip, depDay, from = 0) {
    if (depDay == null) return trip.stops.length - 1;
    for (let k = from + 1; k < trip.stops.length; k++) {
      const s = trip.stops[k]; if (!s.daySet) continue;
      const day = (((depDay + Math.floor(s.arrAbs / 1440)) % 7) + 7) % 7;
      if (!s.daySet.has(day)) return k - 1;
    }
    return trip.stops.length - 1;
  }
  // first stop a run actually makes: on days the opening stops aren't made (e.g. New Orleans–Birmingham only Mon/Wed/Fri),
  // the run starts at the first stop whose own days include the day the train is there
  function firstStopFor(trip, depDay) {
    if (depDay == null) return 0;
    for (let k = 0; k < trip.stops.length - 1; k++) {
      const s = trip.stops[k]; if (!s.daySet) return k;
      const day = (((depDay + Math.floor(s.depAbs / 1440)) % 7) + 7) % 7;
      if (s.daySet.has(day)) return k;
    }
    return trip.stops.length - 1;
  }
  // t: minutes into the selected day (Eastern). runsOn(trip, daysBack) says if the run that left `daysBack` days ago operates.
  // opts.depDay(back): weekday that run left (for stop days); opts.span: metres either side used to smooth the heading
  // opts.backs: which runs to look at (default: today's and those that left up to three days before)
  // runs to look at: today's back to three days ago; tomorrow's too when its cars can be standing at its first station before midnight
  const BACKS = trip => trip.waitFrom?.length ? [-1, 0, 1, 2, 3] : [0, 1, 2, 3];
  function positionAt(trip, t, runsOn = () => true, opts = {}) {
    for (const back of opts.backs || BACKS(trip)) {
      const tt = t + back * 1440;
      if (trip.waitFrom?.length && tt < trip.start && runsOn(trip, back)) { const x = trip.waitFrom.find(x => tt >= trip.start - x.w && runsOn(x.t, back + x.k)); if (x) return { ...atStation(trip, 0, back), wait: { from: x.t }, endIdx: trip.stops.length - 1 }; }
      if (trip.waitTo?.length && tt > trip.end + 0.01 && runsOn(trip, back)) { const x = trip.waitTo.find(x => tt < trip.end + x.w && runsOn(x.t, back - x.k)); if (x) return { ...atStation(trip, trip.stops.length - 1, back), wait: { to: x.t }, endIdx: trip.stops.length - 1 }; }
      if (tt < trip.start - 0.01 || tt > trip.end + 0.01) continue;
      if (!runsOn(trip, back)) continue;
      const dd = opts.depDay ? opts.depDay(back) : null;
      const startIdx = firstStopFor(trip, dd), endIdx = lastStopFor(trip, dd, startIdx);
      if (endIdx <= startIdx || tt > trip.stops[endIdx].arrAbs + 0.01) continue;
      if (startIdx > 0 && tt < trip.stops[startIdx].depAbs - 15) continue;   // shown at its first stop 15 minutes before it leaves
      const s0 = trip.stops[startIdx];
      if (tt <= s0.depAbs) return { ...atStation(trip, startIdx, back), startIdx, endIdx };
      for (let i = startIdx; i < endIdx; i++) {
        const L = trip.legs[i];
        if (tt < L.t1) {
          const f = L.t1 > L.t0 ? (tt - L.t0) / (L.t1 - L.t0) : 1, target = f * L.len;
          const [x, y] = pointAt(L, target);
          // heading from a little behind to a little ahead, so small kinks in the line don't make the symbol twitch when zoomed out
          const sp = Math.max(20, Math.min(opts.span || 0, L.len / 2));
          const a = pointAt(L, target - sp), b = pointAt(L, target + sp);
          return { x, y, angle: Math.atan2(b[0] - a[0], b[1] - a[1]) * 180 / Math.PI, status: "moving", leg: i, back, endIdx };
        }
        if (tt <= L.to.depAbs || i + 1 === endIdx) return { ...atStation(trip, i + 1, back), endIdx };
      }
    }
    return null;
  }
  // every run of the train under way at once (Dylan, Dec 23: No. 25 left Chicago again while yesterday's 25 was still past Bismarck)
  function positionsAt(trip, t, runsOn = () => true, opts = {}) {
    const out = []; for (const b of BACKS(trip)) { const p = positionAt(trip, t, runsOn, { ...opts, backs: [b] }); if (p) out.push(p); } return out;
  }
  function atStation(trip, idx, back = 0) {
    const s = trip.stops[idx], L = trip.legs[Math.min(idx, trip.legs.length - 1)];
    let a, b;
    if (idx < trip.legs.length) { a = L.pts[0]; b = L.pts.find(q => dist(q, a) > 20) || L.pts[L.pts.length - 1]; }
    else { b = L.pts[L.pts.length - 1]; a = [...L.pts].reverse().find(q => dist(q, b) > 20) || L.pts[0]; }
    return { x: s.p[0], y: s.p[1], angle: Math.atan2(b[0] - a[0], b[1] - a[1]) * 180 / Math.PI, status: "at", stop: idx, back };
  }

  const fmtClock = m => { m = ((Math.floor(m) % 1440) + 1440) % 1440; const h = Math.floor(m / 60), mm = m % 60; return `${h % 12 || 12}:${String(mm).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`; };
  const fmt12 = s => { const m = toMin(s); return m == null ? "" : fmtClock(m); };


  // ---------- modern timetables: a GTFS feed -> rows shaped like a Timetable Desk export ----------
  // t: { agency, routes, trips, stop_times, stops, calendar, calendar_dates, feed_info } as arrays of row objects (parseCSV)
  // opts.week: Date (local midnight) of the Monday the week starts; opts.match(stop) -> {sid, name, town, state}
  const TZ_ABBR = { "America/New_York": "ET", "America/Toronto": "ET", "America/Montreal": "ET", "America/Detroit": "ET", "America/Indiana/Indianapolis": "ET",
    "America/Chicago": "CT", "America/Winnipeg": "CT", "America/Denver": "MT", "America/Phoenix": "MT", "America/Edmonton": "MT", "America/Los_Angeles": "PT", "America/Vancouver": "PT", "America/Halifax": "AT", "America/Moncton": "AT" };
  const p2 = n => String(n).padStart(2, "0");
  const WEEKNAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  function daysText(set) {
    const on = [0, 1, 2, 3, 4, 5, 6].filter(d => set.has(d)), order = [1, 2, 3, 4, 5, 6, 0];
    const join = a => a.length === 1 ? a[0] : a.slice(0, -1).join(", ") + " and " + a[a.length - 1];
    if (on.length === 7) return "Daily";
    if (on.length === 5 && [1, 2, 3, 4, 5].every(d => set.has(d))) return "Monday through Friday";
    if (on.length >= 5) return "Daily except " + join(order.filter(d => !set.has(d)).map(d => WEEKNAMES[d]));
    return join(order.filter(d => set.has(d)).map(d => WEEKNAMES[d])) + " only";
  }
  const gDate = s => { const m = String(s || "").match(/^(\d{4})(\d{2})(\d{2})$/); return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null; };
  const ymd = d => `${d.getFullYear()}${p2(d.getMonth() + 1)}${p2(d.getDate())}`;
  // the span of dates a feed covers (feed_info, else its calendar)
  function gtfsRange(t) {
    const fi = (t.feed_info || [])[0];
    let a = gDate(fi?.feed_start_date), b = gDate(fi?.feed_end_date);
    if (!a || !b) for (const c of t.calendar || []) { const x = gDate(c.start_date), y = gDate(c.end_date); if (x && (!a || x < a)) a = x; if (y && (!b || y > b)) b = y; }
    if (!a || !b) for (const c of t.calendar_dates || []) { const x = gDate(c.date); if (x && (!a || x < a)) a = x; if (x && (!b || x > b)) b = x; }
    return { start: a, end: b };
  }
  function gtfsToRows(t, opts) {
    const week = [...Array(7)].map((_, i) => new Date(opts.week.getFullYear(), opts.week.getMonth(), opts.week.getDate() + i));
    const keys = week.map(ymd);
    // which weekdays of that week each service runs
    const svc = new Map();
    for (const c of t.calendar || []) { const set = new Set(); week.forEach((d, i) => { if (keys[i] >= c.start_date && keys[i] <= c.end_date && c[WEEKNAMES[d.getDay()].toLowerCase()] === "1") set.add(d.getDay()); }); svc.set(c.service_id, set); }
    for (const c of t.calendar_dates || []) { const i = keys.indexOf(c.date); if (i < 0) continue; if (!svc.has(c.service_id)) svc.set(c.service_id, new Set()); const set = svc.get(c.service_id); if (c.exception_type === "1") set.add(week[i].getDay()); else if (c.exception_type === "2") set.delete(week[i].getDay()); }
    const agencies = new Map((t.agency || []).map(a => [a.agency_id || "", a])); const firstAg = (t.agency || [])[0] || {};
    const isRail = opts.isRail || (rt => rt === "2" || (+rt >= 100 && +rt <= 117));
    const routes = new Map((t.routes || []).filter(r => isRail(r.route_type)).map(r => [r.route_id, r]));
    const trips = new Map((t.trips || []).filter(x => routes.has(x.route_id) && (svc.get(x.service_id)?.size)).map(x => [x.trip_id, x]));
    const stopsById = new Map((t.stops || []).map(x => [x.stop_id, x]));
    const parentOf = x => (x?.parent_station && stopsById.get(x.parent_station)) || x;
    const st = new Map(); for (const r of t.stop_times || []) { if (!trips.has(r.trip_id)) continue; if (!st.has(r.trip_id)) st.set(r.trip_id, []); st.get(r.trip_id).push(r); }
    const hm = v => { const m = String(v || "").match(/^(\d+):(\d{2})/); return m ? `${p2(+m[1] % 24)}:${m[2]}` : ""; };
    // the same train (number + stops + times) on several services is one train running on all their days
    const groups = new Map();
    for (const [id, tr] of trips) {
      const list = (st.get(id) || []).sort((a, b) => +a.stop_sequence - +b.stop_sequence); if (list.length < 2) continue;
      const route = routes.get(tr.route_id), ag = agencies.get(route.agency_id || "") || firstAg;
      const no = (tr.trip_short_name || "").trim() || id;
      const sig = [ag.agency_name, no, ...list.map(r => `${parentOf(stopsById.get(r.stop_id))?.stop_id}@${r.arrival_time}/${r.departure_time}`)].join("|");
      if (!groups.has(sig)) groups.set(sig, { tr, route, ag, no, list, days: new Set() });
      for (const d of svc.get(tr.service_id)) groups.get(sig).days.add(d);
    }
    // a number used for several different runs in the week gets its days added to tell them apart
    const byNo = new Map(); for (const g of groups.values()) { const k = g.ag.agency_name + "|" + g.no; byNo.set(k, (byNo.get(k) || 0) + 1); }
    const fi = (t.feed_info || [])[0];
    const source = opts.source || `${firstAg.agency_name || "Modern"} timetable (GTFS), week of ${opts.week.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}`;
    const rows = [];
    for (const g of groups.values()) {
      const abbr = opts.abbr?.(g.ag) || g.ag.agency_name; const freq = daysText(g.days);
      const id = `${abbr} ${g.no}` + (byNo.get(g.ag.agency_name + "|" + g.no) > 1 ? ` (${freq})` : "");
      const tz = TZ_ABBR[g.ag.agency_timezone] || "ET";
      const color = /^[0-9a-f]{6}$/i.test(g.route.route_color || "") ? "#" + g.route.route_color : "";
      g.list.forEach((r, i) => {
        const raw = stopsById.get(r.stop_id), stop = parentOf(raw), m = opts.match(stop);
        const last = i === g.list.length - 1, first = i === 0;
        const arr = hm(r.arrival_time), dep = hm(r.departure_time);
        // pickup / drop-off rules become the same kind of marks the Guide uses
        const pu = r.pickup_type || "0", dr = r.drop_off_type || "0";
        const mm = first || last ? ["", ""] : (pu === "1" && dr !== "1") ? ["d", "Stops only to discharge passengers"] : (dr === "1" && pu !== "1") ? ["r", "Stops only to receive passengers"] : (pu === "3" || dr === "3" || pu === "2" || dr === "2") ? ["f", "Stops only on signal or notice"] : ["", ""];
        rows.push({ source, source_date: `${opts.week.getFullYear()}-${p2(opts.week.getMonth() + 1)}-${p2(opts.week.getDate())}`, railroad: g.ag.agency_name, rr: abbr, tables: g.route.route_long_name || g.route.route_short_name || "",
          train_id: id, train_no: g.no, train_name: g.route.route_long_name || g.tr.trip_headsign || "", frequency: freq, stop_sequence: String(i + 1),
          station_id: m.sid, station: m.name, city: m.town || "", state: m.state || "",
          arrival: first ? "" : (last || arr !== dep ? arr : ""), departure: last ? "" : dep, tz, stop_frequency: freq, mark: mm[0], mark_meaning: mm[1], rr_color: color, status: "Complete", lines: "", shape_id: g.tr.shape_id || "" });
      });
    }
    return { rows, source, trains: groups.size, range: gtfsRange(t), feedVersion: fi?.feed_version || "" };
  }
  return { stopAt: at, runPath, setWaits, carsJoin, trainNames, serviceTrips, servicePairs, positionsAt, lineFactorFor, packLeg, unpackLeg, parseService, runsOnDate, addDays, weekdayOf, daysBetween, fmtDate, DATE_SHIFTS, shiftKey, gtfsToRows, gtfsRange, daysText, firstStopFor, toMerc, TZ_OFF, toMin, DAYS, parseCSV, parseDays, tripsFromExport, normRR, servedBy, servedField, buildNetwork, route, prepareTrips, positionAt, lastStopFor, fmtClock, fmt12 };
})();
if (typeof module !== "undefined") module.exports = MapCore;
