# Checking a guide's tables against photos

For each batch of page photos. Everything works on local copies in `/home/claude/check` (`DESK_WS` to change it); nothing reaches the Desk until `plan`'s writes are sent.

1. **Dump** `sources/<guide>/trains` and `/tables` (db_list, as_file, limit 1000), then
   `python3 scripts/check/check.py load og-1968-11 trains=<dump> tables=<dump> base=<seed>`. `base` is a full seed (`scripts/map_job/make_seed.py`: sources, railroads, newstations, stationfixes and so on); it's kept from one load to the next, so give it only the first time in a session.
2. **Read the photos into a text file.** `template "PC 13"` prints the blank grid: Desk's column and row order, `|` between cells.
   Times as printed with a (light) or p (bold), signs in front: `d1210p`, `♮1048p`; `-` for no stop; no a/p means 24-hour. `days` and `signs` are the column headings (blank: not checked). A row name ending in `arr` or `lve` checks which side the time is saved on. Transcribe from the photo, never from `show`.
3. `compare file.txt`: every cell, sign, day and arrive/leave side that differs, and times still marked as copied.
4. `conflicts "PC 13"`: times on any table that differ from **the run the Desk works out**, and which time it uses. Say which time is used only from this.
5. `match PC`: placeholders with the real trains whose times agree within 3 minutes.
6. **Edit** with `desklib.Guide`: `g.tr[id]`, `g.tb[id]`, `g.link`, `g.merge(placeholder, real)`, `g.note`, then `g.save()`. Each run adds to the saved edits.
7. `verify "PC 13"`: problems that are new and gone, links left hanging, and pictures of the table (`shot_*.png`).
8. `plan`: the writes in batches of 50, pinned to their versions, and the deletes. Check `presence/desk` first, send them, then load a fresh dump.
9. `python3 scripts/check/gis_check.py`: stations whose served-by lacks the train's railroad for the guide's date. Add real ones to the GIS list (Project doc `claude/gis-changes-1968.md`).
10. `python3 scripts/check/sweep.py PC`: a last look at every timed table of a railroad once it is all entered.

Save table data first; make any Desk code change afterwards, on its own.
