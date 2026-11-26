# Changelog

## 0.3 — public test version (2026-11-24)
- One **New map** window for every kind of map, with a description and a top-down plan before you create it.
- **Generators ▾** menu with one look for all generators: Walled town, Fields, Swamps, Cave, Crypt, Sewers.
- New windows: **Sewers** (size, seed, rounded bends, inside view), **Walled town** (town size, gates, street along
  the wall, town houses), **Fields** (style, crop shares, meadows, strip width).
- Start screen; "About" window with versions, bug report by e-mail and Discord.
- Readable colours everywhere, scrolling side panels on small screens or with large text, English / Russian
  translations for all new windows. README in English and Russian.

## 0.2 (testers only)
- Water systems: rivers with tributaries, lakes, ponds, backwaters, fords, bridges, swamps; water look sliders.
- Towns, fields, swamps like in the game, crypts, sewers, caves with a description panel; start screen.

## 0.1 (testers only)
- First standalone version: outdoor maps, villages, roads painted into the ground, fences and gates, caves.

## Known issues
- **D'jinni bug (most important):** saving a module in D'jinni cuts its collision (.oct) and navigation (.wob) out;
  on other PCs the area then crashes to desktop. After every D'jinni save: Close Module, then
  "Repair module after D'jinni…" in the wizard (it also warns at start and shows a broken module in red).
- **Antivirus false positive:** VirusTotal shows 3 of 65 engines (Bkav, Zillya "Trojan.Stealer", SentinelOne static
  AI "suspicious archive"); all major ones are clean. It is the usual false alarm for Python programs packed with
  PyInstaller (unsigned kreator.exe with the stock PyInstaller loader). The program reads only your game folder and
  the Witcher documents folder and sends nothing anywhere; the code is plain Python files next to the exe.
  SHA-256 of AtlasDzinna-0.3.zip: 6fc292784fd930cf804875d805e12dab7759cbcaf3a5b992bfac3dc93746d269
- **Steam** version of the game has not been tested yet (should work — same game files as GOG 1.5).
- **Sewers:** water reflections under windows, the ramp into the water can look like a wave, jumps between walkway
  and water not confirmed, one dark spot near the vault.
- **Swamps:** bridges and footbridges need polish; a swamp module is large (~150 MB) because of the painted ground.
- **Large fields map** (1 km) not checked in the game yet.
- Plan pictures in generator windows have Polish labels (the map itself is not affected).
- If a module is open in D'jinni, building it is refused — close it first (Close Module, no save).
- First run "Prepare now" takes several minutes and ~300 MB: it reads building models from your game.
