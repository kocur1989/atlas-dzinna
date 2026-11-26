r"""Placeables placed in Blender (config OBIEKTY of a map, written by the add-on's save) -> the map's own module
(2026-10-30, first: the dolphin on Nivellen's fountain). Run by the add-on's 'Zbuduj moduł' (config PO_MODULE).

For every template used: the files of _assety\<folder>\gra (mdb, wfx, utp, dds, _n.dds, _s.dds when it glows; folder
from swiecacy_obiekt.OBIEKTY) go into <MODUL>.adv; every object becomes a placeable in the map's area (position =
model + (1500, 1500, 0), orientation, ModelScale). Placeables added by an earlier run (UniqueID '-blender##') are
replaced, the ones placed by hand in D'jinni stay.
Templates of the game itself (furniture/decorations from wyposazenie_gry\wyposazenie_z_gry.blend, 2026-11-17: ob_*
in the BIFs or zw_* in Data\Templates) need no files: the instance takes the template's fields (szablon_gry).
usage: obiekty_do_modulu.py --config <map>"""
import json, os, sys, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
sys.path.insert(0, HERE)
import gff
from swiecacy_obiekt import OBIEKTY, katalog_gry
from obiekty_z_blendera import z_szablonu
sys.stdout.reconfigure(encoding='utf-8')

from sciezki import MODULY as KATALOG, zasob
import wzory_gry                   # placeable z efektem z szablonu gry (etap B: bez przygoda.adv)
T_GIT, T_UTP, T_WFX, T_MDB, T_DDS, T_SET = 2023, 2044, 2081, 2070, 2033, 2013
ZNACZNIK = '-blender##'


KATALOG_Z_GRY = zasob('_assety', 'z_gry', 'katalog.json')   # pieces of official areas (obiekt_z_gry.py)


def zasoby(name):
    if name not in OBIEKTY:                            # game texture: only model, effect, template + flat normal
        k = json.load(open(KATALOG_Z_GRY, encoding='utf-8'))[name]
        out = zasob('_assety', k['folder'])
        nrm = zasob('_assety', k['normalna'])
        files = {(name, T_MDB): f'{name}.mdb', (name, T_WFX): f'{name}.wfx', (name, T_UTP): f'{name}.utp'}
        d = {key: open(os.path.join(out, fn), 'rb').read() for key, fn in files.items()}
        d[(os.path.splitext(os.path.basename(nrm))[0], T_DDS)] = open(nrm, 'rb').read()
        for fn in k.get('tekstury_wlasne', []):        # wejścia do jaskiń: nieprzezroczyste kopie warstw trn_* (zj_*)
            d[(os.path.splitext(fn)[0], T_DDS)] = open(os.path.join(out, fn), 'rb').read()
        return d
    out = katalog_gry(name)
    files = {(name, T_MDB): f'{name}.mdb', (name, T_WFX): f'{name}.wfx', (name, T_UTP): f'{name}.utp',
             (name, T_DDS): f'{name}.dds', (f'{name}_n', T_DDS): f'{name}_n.dds'}
    if OBIEKTY[name].get('swieci', True):
        files[(f'{name}_s', T_DDS)] = f'{name}_s.dds'
    return {k: open(os.path.join(out, fn), 'rb').read() for k, fn in files.items()}


def szablon_gry(name):
    r"""template of the game itself (wyposazenie_gry library: ob_table01, ob_candle01 ...) -> (utp bytes, loose):
    from the game BIFs, else a loose Data\Templates\**\<name>.utp (zw_* decoration clones of szablony_zw.py);
    (None, False) when there is none. The game's model/textures are already in the game, nothing to copy."""
    from w1res import ResIndex
    from sciezki import GRA
    r = ResIndex()
    if r.has(name, T_UTP):
        return r.get(name, T_UTP), False
    for root, dirs, files in os.walk(os.path.join(GRA, 'Data', 'Templates')):
        for fn in files:
            if fn.lower() == name + '.utp':
                return open(os.path.join(root, fn), 'rb').read(), True
    return None, False


def main(config):
    cfg = json.load(open(os.path.join(EKS, 'mapy', config + '.json'), encoding='utf-8-sig'))
    obs = cfg.get('OBIEKTY', [])
    adv = os.path.join(KATALOG, cfg['MODUL'] + '.adv')
    area = cfg['AREA'].lower()
    data = {}
    kat = json.load(open(KATALOG_Z_GRY, encoding='utf-8')) if os.path.exists(KATALOG_Z_GRY) else {}
    gry = {}                                           # templates of the game (wyposazenie_gry): only their fields
    for t in sorted({o['szablon'] for o in obs}):
        if t in OBIEKTY or t in kat:
            data.update(zasoby(t))
            continue
        u, loose = szablon_gry(t)
        assert u, (f'nieznany szablon {t} (ani w OBIEKTY, ani w _assety\\z_gry\\katalog.json, ani szablon gry / '
                   f'Data\\Templates)')
        gry[t] = u
        if loose:                                      # Data\Templates\zw_*: into the module, so D'jinni knows it
            data[(t, T_UTP)] = u
    proto = wzory_gry.proto_efekt()
    utps = {n: gff.read(d)[2] for (n, t), d in data.items() if t == T_UTP}
    utps.update({n: gff.read(u)[2] for n, u in gry.items()})
    hdr, res = gff.read_erf(adv)
    new, found, removed = [], False, 0
    for n, t, d in res:
        if (n.lower(), t) in data:
            continue
        if t == T_GIT and n.lower() == area:
            found = True
            ft, ver, g = gff.read(d)
            pl = list(g['Placeable List']) if 'Placeable List' in g else []
            keep = [p for p in pl if ZNACZNIK not in str(p['UniqueID'])]
            removed = len(pl) - len(keep)
            for o in obs:
                p = proto.clone()
                p['TemplateResRef'] = p['Tag'] = o['szablon']
                z_szablonu(p, utps[o['szablon']])
                if not str(p['TemplateResRef']):           # szablon gry z pustym ResRef (fx_fog_new_02): zostaje nazwa
                    p['TemplateResRef'] = o['szablon']
                p['UniqueID'] = f'{uuid.uuid4()}{ZNACZNIK}{area}'
                x, y, z = o['pos']
                p['X'], p['Y'], p['Z'] = x + 1500.0, y + 1500.0, z
                p['OrientationW'], p['OrientationX'], p['OrientationY'], p['OrientationZ'] = map(float, o['quat'])
                p['ModelScale'] = float(o['skala'])
                keep.append(p)
            if 'Placeable List' in g:
                g['Placeable List'] = keep
            else:
                g.add('Placeable List', 15, keep)
            from budynki_gry.nawigacja import drzwi     # budynki z gry (zb_*): ich drzwi z gry obok, jak w grze
            dd = drzwi(g, area, cfg['TILESET'].lower())
            git_drzwi = g
            if any(dd):
                print(f'drzwi budynków z gry: dodane {dd[0]}, przesunięte {dd[1]}, usunięte {dd[2]}')
            d = gff.write(g, ft, ver)
        new.append((n, t, d))
    assert found, f'brak obszaru {area} w {adv}'
    new += [(n, t, d) for (n, t), d in data.items()]
    # drzwi także w .set tilesetu: inaczej D'jinni przy Edit Area (SynchronizeWithSET) je kasuje
    ts = cfg['TILESET'].lower()
    for i, (n, t, d) in enumerate(new):
        if t == T_SET and n.lower() == ts:
            from budynki_gry.nawigacja import set_z_drzwiami
            nowy = set_z_drzwiami(d.decode('latin1'), git_drzwi).encode('latin1')
            if nowy != d:
                new[i] = (n, t, nowy)
                print(f'{ts}.set: drzwi w sekcjach [TILE0DOORn]: '
                      f'{sum(1 for x in git_drzwi["Door List"] if str(x["Comment"]).startswith("zb:")) if "Door List" in git_drzwi else 0}')
    gff.write_erf(adv + '.nowy', hdr, new)
    os.replace(adv + '.nowy', adv)
    print(f'{os.path.basename(adv)}: obiekty z Blendera {len(obs)} (poprzednich usuniętych {removed}), '
          f'szablony {sorted({o["szablon"] for o in obs})}')


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[a.index('--config') + 1])
