"""Put an edited area model INTO the adventure file (.adv) and point an area at it.
The game reads .set / .oct / .wob only from BIF archives or the module itself (System\\restype.ini gives those
types no loose-file folder), so the tileset must travel inside the .adv, like the models of official adventures.
Adds or replaces <tileset>.mdb (2070), .set (2013), .oct (2095), .wob (2107); writes a NEW .adv.
usage: area_embed.py <in.adv> <out.adv> <dir with built files> <tileset> [area]
       area_embed.py --remove <in.adv> <out.adv> <tileset>      (drops them again)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gff
from sciezki import GRA
sys.stdout.reconfigure(encoding='utf-8')
TYPES = {'mdb': 2070, 'set': 2013, 'oct': 2095, 'wob': 2107, 'pvs': 2099, 'vgm': 2082}
OPTIONAL = {'pvs', 'vgm'}        # only city / interior tilesets have a .pvs; .vgm = grass map (trawa.py)
# D'jinni drops .oct/.wob from the .adv when it saves the module, so they are ALSO kept as loose files in
# Data\Meshes (System\restype.ini got Path0="OVERRIDE:\Meshes" for OCT and WOB, original in the backup folder)
LOOSE = ('oct', 'wob')
LOOSE_DIR = os.path.join(GRA, 'Data', 'Meshes')


def install_loose(files, tileset):
    msg = []
    for ext in LOOSE:
        if ext in files:
            p = os.path.join(LOOSE_DIR, f'{tileset}.{ext}')
            open(p, 'wb').write(files[ext])
            msg.append(f'luzem: {p}')
    return msg
T_ARE = 2012


def embed(src, out, files, tileset, area=None):
    """files: {ext: bytes}. Returns messages."""
    assert os.path.abspath(src) != os.path.abspath(out), 'nie nadpisuję źródła'
    hdr, res = gff.read_erf(src)
    tid = set(TYPES.values())
    new, msg = [], []
    for n, t, d in res:
        if n.lower() == tileset.lower() and t in tid:
            continue                                   # replaced below
        if area and t == T_ARE and n.lower() == area.lower():
            ft, ver, a = gff.read(d)
            if a['Tileset'] != tileset:
                msg.append(f'{n}.are Tileset: {a["Tileset"]} -> {tileset}')
                a['Tileset'] = tileset
                d = gff.write(a, ft, ver)
        new.append((n, t, d))
    for ext, t in TYPES.items():
        if ext not in files and ext in OPTIONAL:
            continue
        new.append((tileset, t, files[ext]))
        msg.append(f'w przygodzie: {tileset}.{ext} ({len(files[ext])} B)')
    gff.write_erf(out, hdr, new)
    return msg + install_loose(files, tileset)


def remove(src, out, tileset):
    hdr, res = gff.read_erf(src)
    new = [(n, t, d) for n, t, d in res if not (n.lower() == tileset.lower() and t in TYPES.values())]
    gff.write_erf(out, hdr, new)
    return [f'usunięto {len(res) - len(new)} zasobów {tileset}']


if __name__ == '__main__':
    if sys.argv[1] == '--remove':
        print('\n'.join(remove(*sys.argv[2:5])))
        sys.exit()
    src, out, folder, tileset = sys.argv[1:5]
    area = sys.argv[5] if len(sys.argv) > 5 else None
    files = {ext: open(os.path.join(folder, f'{tileset}.{ext}'), 'rb').read() for ext in TYPES
             if os.path.exists(os.path.join(folder, f'{tileset}.{ext}')) or ext not in OPTIONAL}
    print('\n'.join(embed(src, out, files, tileset, area)))
    print('zapisano:', out)
