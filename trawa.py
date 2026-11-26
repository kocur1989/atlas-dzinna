r"""Grass (and grain) on our maps - the game's own grass system (found 2026-10-29 in witcher.exe / djinni!.exe):

  .set [GENERAL] VegetationMap=<name>   -> resource <name>.vgm (type 2082, inside the .adv like .oct/.wob)
  .set [GRASS], [GRASS1] .. [GRASS9]   one section per grass set: Grass=1, Density (clumps per m2), Texture=<model
       trawa_setXX: 4-14 nodes grass_geom00.. = the clump variants>, Ambient*/Diffuse* tint, Model<NN>AlignToWalkmesh /
       MinScale / MaxScale / Density per variant
  walkmesh faces with a grass material (surfacemat 3 Grass, 19, 21-24) get grass: per face and per set
       Density * area random points, each kept if random <= vgm[channel = set index] at the point's UV1 (walkmesh
       second UV set; official maps: an atlas, ours: plain projection u = (x+HALF)/2HALF, v = (y+HALF)/2HALF)
  .vgm = u32 width, u32 height, u32 first, u32 last (channels = last - first + 1, the game writes first = 75),
         then height rows x width x channels bytes (0..255 = 0..100 %); row 0 = v 1 (north edge of our maps)
       (a 32 bpp texture of that name works too: 4 channels)
Grass masks of a map: grey PNG per set (white = full density, row 0 = north), painted in Blender (section 5).

Config key TRAWA (mapy\<tileset>.json):
  {"rozdzielczosc": 512, "warstwy": [{"zestaw": "trawa_set06", "gestosc": 1.0, "maska": "_obszary/zt_drg/trawa/trawa_set06.png"}]}
  'maska' missing = everywhere; 'gestosc' missing = the game's own value for that set.
usage: trawa.py katalog      (re)writes _obszary\baza\trawy.json from the game (sets, Polish names, game presets)"""
import json, os, re, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CATALOG = os.path.join(HERE, '_obszary', 'baza', 'trawy.json')
T_MDB, T_SET, T_VGM = 2070, 2013, 2082
FIRST = 75
# what each official grass model is (from its texture), height = the tallest clump (m)
OPIS = {
    'trawa_set01': 'paprocie i liście (runo leśne)',
    'trawa_set02': 'suche łodygi i gałązki (chwasty)',
    'trawa_set03': 'niska trawa z mleczem i liśćmi',
    'trawa_set04': 'gałązki, mech, liście (poszycie)',
    'trawa_set05': 'wysoka trawa bagienna (trzcina, z odbiciem w wodzie)',
    'trawa_set06': 'niska trawa z liśćmi (dolina Kaer Morhen)',
    'trawa_set07': 'wysoka trawa łąkowa',
    'trawa_set08': 'żyto (łan zboża)',
    'trawa_set09': 'trawa z makami (miedza, bez zboża)',
    'trawa_set10': 'kamienie, deski, śmieci (ulice)',
    'trawa_set11': 'chwasty i kamienie',
    'trawa_set13': 'żyto z makami i chabrami',
    'trawa_set14': 'śmieci, kamyki, liście',
    'trawa_galonz': 'duże zioła i krzaki, korzenie, gałęzie',
    'trawa_lilia': 'lilie wodne (na wodę)',
}
ZBOZA = {'trawa_set08', 'trawa_set09', 'trawa_set13'}
SMIECI = {'trawa_set10', 'trawa_set14'}        # litter (rubbish, leaves, pebbles): the sets that belong on roads


def _res():
    import w1res
    return w1res.ResIndex()


def parse_set(text):
    """.set INI text -> {section: {key: value}} (keys keep their case, sections upper case)"""
    out, cur = {}, None
    for line in text.splitlines():
        line = line.strip()
        m = re.match(r'\[(.+)\]$', line)
        if m:
            cur = out.setdefault(m.group(1).upper(), {})
        elif cur is not None and '=' in line:
            k, v = line.split('=', 1)
            cur[k.strip()] = v.strip()
    return out


def grass_sections(sec):
    return [sec[k] for k in ['GRASS'] + [f'GRASS{i}' for i in range(1, 10)] if k in sec and sec[k].get('Grass') == '1']


def katalog():
    """every grass model of the game + where it is used + the settings of its first official use"""
    import mdb
    r = _res()
    models = sorted(n for (n, t) in r.idx if t == T_MDB and (n.startswith('trawa_set') or n in OPIS))
    used, preset = {}, {}
    for s in sorted(n for (n, t) in r.idx if t == T_SET):
        sec = parse_set(r.get(s, T_SET).decode('latin1'))
        for g in grass_sections(sec):
            tex = g.get('Texture', '').lower()
            used.setdefault(tex, []).append(s)
            preset.setdefault(tex, g)
    out = []
    for name in models:
        m = mdb.Model(r.get(name, T_MDB))
        geoms = [n for n in m.nodes if n.mesh and n.name.startswith('grass_geom')]
        out.append({
            'zestaw': name, 'opis': OPIS.get(name, 'trawa'), 'zboze': name in ZBOZA,
            'tekstura': geoms[0].mesh['textures'][0] if geoms else '',
            'warianty': len(geoms), 'wysokosc': round(max(n.mesh['bbox'][5] for n in geoms), 2) if geoms else 0,
            'uzyte_w': used.get(name, []), 'ustawienia_gry': preset.get(name)})
    os.makedirs(os.path.dirname(CATALOG), exist_ok=True)
    with open(CATALOG, 'w', encoding='utf-8') as fh:
        json.dump({'_opis': 'Zestawy trawy z gry (trawa.py katalog): modele trawa_setXX, gdzie są użyte, ustawienia '
                            'z pierwszego oficjalnego pliku .set', 'trawy': out}, fh, ensure_ascii=False, indent=1)
    return out


def catalog():
    if not os.path.exists(CATALOG):
        katalog()
    with open(CATALOG, encoding='utf-8') as fh:
        return {t['zestaw']: t for t in json.load(fh)['trawy']}


def _section(name, layer, cat):
    """one [GRASSn] section: the game's settings of that set, our density"""
    g = dict((cat.get(layer['zestaw']) or {}).get('ustawienia_gry') or {})
    if not g:
        g = {'Grass': '1', 'Density': '1.000', 'AmbientRed': '1.000', 'AmbientGreen': '1.000', 'AmbientBlue': '1.000',
             'DiffuseRed': '0.588', 'DiffuseGreen': '0.588', 'DiffuseBlue': '0.588'}
        for k in range(int((cat.get(layer['zestaw']) or {}).get('warianty', 8))):
            g.update({f'Model{k:02d}AlignToWalkmesh': '1', f'Model{k:02d}MinScale': '0.800',
                      f'Model{k:02d}MaxScale': '1.000', f'Model{k:02d}Density': '1.000'})
    g['Grass'] = '1'
    g['Texture'] = layer['zestaw']
    if layer.get('gestosc') is not None:
        g['Density'] = f'{float(layer["gestosc"]):.3f}'
    return [f'[{name}]'] + [f'{k}={v}' for k, v in g.items()] + ['']


def set_lines(layers, vgm_name):
    """-> (line for [GENERAL], lines of the GRASS sections)"""
    cat = catalog()
    lines = []
    for i, layer in enumerate(layers):
        lines += _section('GRASS' if i == 0 else f'GRASS{i}', layer, cat)
    return f'VegetationMap={vgm_name}', lines


def layers_of(cfg_value):
    if not cfg_value:
        return []
    ls = cfg_value.get('warstwy', []) if isinstance(cfg_value, dict) else cfg_value
    assert len(ls) <= 10, 'najwyżej 10 zestawów trawy na mapę (sekcje GRASS..GRASS9)'
    return ls


def masks(cfg_value, size):
    """-> (size, size, channels) uint8, row 0 = north"""
    from PIL import Image
    ls = layers_of(cfg_value)
    out = np.zeros((size, size, max(len(ls), 1)), np.uint8)
    for i, layer in enumerate(ls):
        p = layer.get('maska')
        if not p:
            out[:, :, i] = 255
            continue
        p = p if os.path.isabs(p) else os.path.join(HERE, p)
        im = Image.open(p).convert('L').resize((size, size), Image.BILINEAR)
        out[:, :, i] = np.asarray(im)
    return out


def sample(cfg_value, x, y, half, only=None):
    """max mask value (0..1) of the grass sets (or only those in `only`) at model points"""
    ls = layers_of(cfg_value)
    idx = [i for i, l in enumerate(ls) if only is None or l['zestaw'] in only]
    if not idx:
        return np.zeros(len(np.atleast_1d(x)))
    A = masks(cfg_value, 512)
    ix = np.clip(((np.asarray(x) + half) / (2 * half) * 512).astype(int), 0, 511)
    iy = np.clip(((half - np.asarray(y)) / (2 * half) * 512).astype(int), 0, 511)
    return A[iy, ix][:, idx].max(1) / 255.0


def ma_lustro(cfg_value):
    """any grass set growing on the swamp mirror (layer 'lustro': true, walkmesh 17 WaterSurface)?"""
    return any(l.get('lustro') for l in layers_of(cfg_value))


def vgm(cfg_value, keep=None, droga=None):
    """config TRAWA -> .vgm bytes; keep: optional (size,size) bool, False = no grass there (roads, water);
    droga: optional (size,size) 0..1 road / painted ground cover, row 0 = north: there only the litter sets
    (SMIECI) stay, grass and grain are taken off.
    Sets with 'lustro': true (2026-11-24, swamps like gl25: twigs, reeds, big herbs on the water) grow on the
    walkmesh layer 17 on the swamp mirror: the map is then two halves side by side, terrain | mirror (size x 2 size),
    and nowa_mapa gives the mirror faces the right half in UV1 (the game does it with an atlas, gl25 3092 x 512).
    Without such sets the file is exactly as before."""
    size = int(cfg_value.get('rozdzielczosc', 512)) if isinstance(cfg_value, dict) else 512
    A = masks(cfg_value, size)
    if keep is not None:
        A = A * keep[:, :, None].astype(np.uint8)
    ls = layers_of(cfg_value)
    if droga is not None:
        for i, l in enumerate(ls):
            if l['zestaw'] not in SMIECI and not l.get('lustro'):
                A[:, :, i] = (A[:, :, i] * (1 - droga)).astype(np.uint8)
    ch = A.shape[2]
    if ma_lustro(cfg_value):
        lu = np.array([bool(l.get('lustro')) for l in ls] + [False] * (ch - len(ls)))
        B = np.zeros((size, 2 * size, ch), np.uint8)
        B[:, :size, ~lu] = A[:, :, ~lu]
        B[:, size:, lu] = A[:, :, lu]
        return struct.pack('<4I', 2 * size, size, FIRST, FIRST + ch - 1) + np.ascontiguousarray(B).tobytes()
    return struct.pack('<4I', size, size, FIRST, FIRST + ch - 1) + np.ascontiguousarray(A).tobytes()


def read_vgm(data):
    w, h, a, b = struct.unpack_from('<4I', data)
    return np.frombuffer(data, np.uint8, w * h * (b - a + 1), 16).reshape(h, w, b - a + 1)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1:2] == ['katalog']:
        for t in katalog():
            print(f"{t['zestaw']:14s} {t['wysokosc']:5.2f} m  {t['warianty']} wariantów  {t['opis']}  "
                  f"(w grze: {len(t['uzyte_w'])} plików .set)")
    else:
        print(__doc__)
