ATLAS DŻINNA 0.3 — area wizard, public test version (The Witcher 1 Enhanced Edition)
=========================================================================

Unofficial fan work. Not approved or endorsed by CD PROJEKT RED.
This package contains NO game files: building models, textures and catalogues are made
by the wizard itself from YOUR installation of The Witcher ("Game assets…" button).

THIS IS A TEST VERSION. Please report what works and what does not — see "Testing" below.

What it is
----------
A tool for quickly making new locations for The Witcher 1: terrain, roads, forest, rivers and
lakes, buildings, fences and palisades from the game's models, towns, fields, swamps, caves,
crypts and sewers. A finished map is a separate module (adventure) you can play in the game
and keep working on in D'jinni.

Requirements
------------
- Windows 10 or newer, The Witcher Enhanced Edition (GOG / Steam / retail), game version 1.5.
- About 600 MB of free space (program 150 MB + game assets about 300 MB + maps).
- Python is NOT needed. Blender (4.2 or newer) only if you want to sculpt terrain in Blender.
- The interface is in English, Polish and Russian (chosen in the first-run guide).

Installation
------------
Unpack the whole folder anywhere you can write to (e.g. Documents or D:\Mods).
NOT into Program Files — the wizard saves maps, settings and assets next to itself.

First run
---------
1. Run kreator.exe.
2. The "first setup" guide takes you step by step: language, game folder (GOG/Steam is found
   automatically), the restype.ini fix, the modules folder, Blender (optional) and building
   models from the game ("Prepare now" — several to over a dozen minutes, only once).
   Usually you just read and click "Next". To repeat it: Settings… → first setup again.
3. Language and text size can be changed in Settings… (takes effect after a restart).
4. "New map…": pick a kind on the left (outdoors, town and fields, underground: cave, crypt,
   sewers), type a name, size and seed, look at the top-down plan -> "Create". Settings of each
   kind (town gates, crop shares, water in swamps, crypt size...) are under "Generators ▾".
5. Fix the map with brushes (keys 1-0, Q, W, E, R; help at the bottom of the window) and click
   "Build map and module".
   View: Ctrl+wheel = zoom, middle button or Space+left = pan, arrows, + / -, Home = whole map.
6. In the game: New game -> Adventures -> module "mapa_…" or "m_…". In D'jinni: File -> Open.

!!! IMPORTANT: D'JINNI BUG — WATCH IT AFTER EVERY SAVE !!!
---------------------------------------------------------
D'jinni has a bug: when it saves a module it cuts the area's collision (.oct) and navigation
(.wob) out of it. The save succeeds and nothing warns you, but on other players' PCs such a
module crashes the game to desktop while loading (on yours it may work thanks to the restype.ini
line). This is a D'jinni bug, not a wizard bug, and it cannot be switched off.
What to do:
1. After EVERY save in D'jinni close the module (Close Module).
2. In the wizard click "Repair module after D'jinni…" (left panel): the wizard puts both files
   back (a copy is kept next to it: <module>.adv.przed_naprawa).
3. Always before you send a module to anybody. "Package for others" repairs the module itself.
The wizard checks the modules at start and when you come back to its window; a broken module
is shown in red.

restype.ini (recommended if you edit the module in D'jinni)
----------------------------------------------------------
When D'jinni saves a module it strips the map's collision and navigation from it. The game then
reads them as loose files from Data\Meshes, but only with an extra line in System\restype.ini.
Settings -> "restype.ini" row -> "Add" (a copy of your file: restype.ini.przed_oct_wob).
Not needed without D'jinni: the wizard puts everything into the module itself.

D'jinni
-------
- Before "Build map and module" close the module in D'jinni (Close Module, without saving),
  otherwise D'jinni overwrites the new version with the old one.
- A module name has at most 16 characters (the wizard takes care of it).

Blender (optional)
------------------
- "Open in Blender": terrain, roads, trees, houses and fences in Blender. N panel > "W1 Kreator"
  > save for the wizard — the wizard window reloads the changes by itself.
- Settings -> "Blender add-on" -> "Install": the panel also works in .blend files opened by hand.

Where things are
----------------
kreator.exe              the program
mapy\, _obszary\         your maps (projects)
budynki_gry\, _assety\   assets made from YOUR game (do not give them away)
ustawienia.json          paths from the Settings window
kreator_log.txt          window log (send it with bug reports)

Testing — what we need from you
-------------------------------
Everything in this version works on the author's computer, but most of it has not yet been
checked by other people or on other machines. Most useful reports:
- Does the first setup and "Prepare now" work on your PC (GOG / Steam, which Windows)?
- Pick a map kind, create it, build the module and play it: does it load, can you walk
  everywhere, do doors, bridges, water and stairs work, are there holes or invisible walls?
- Newest and least tested: towns, fields, swamps, crypts and sewers.
How to report: the "Bugs" tab / comments on the mod page, or the Discord server and e-mail
from the "About" window ("Report a bug" fills in the versions for you). Please attach a
screenshot and kreator_log.txt from the program folder.

Package for other players
-------------------------
"Package for others" makes a zip with the module and instructions (no game files). The
recipient does not need the wizard.

License
-------
Code: MIT (LICENSE file). The Witcher and its assets belong to CD PROJEKT RED; the wizard does
not distribute them. The code was written with AI help (Claude, Anthropic) under the author's
direction; details in the "About" window.
