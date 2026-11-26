r"""A completely NEW area: hills from a heightmap (128 / 256 / 512 m), built without the official 3ds Max pipeline.

Writes <out>\<tileset>.mdb/.set/.oct/.wob + lightmaps <tileset>_l<ty><tx>!n/!r/!p/!w.dds (one per terrain tile,
DXT1) and <wm>!x.dds (walkmesh = character lighting, uncompressed 24-bit like l08_mod_walkm) and a preview
<tileset>_podglad.png.
  terrain   adaptive (rtin.py): the 1 m height grid is triangulated with at most MESH_ERR m height error, crack-free,
            no triangle crosses a TILE border; per tile one grass (GRASS) and one rock (ROCK, faces steeper than
            ROCK_NZ) node; uv0 = the tile's own lightmap, uv1 = texture repeat every TEX_REPEAT m
  walkmesh  the same adaptive mesh (or a coarser one with COL_ERR), material 3 Grass / 4 Stone(rock)
  nav       adaptive with NAV_ERR (vertices on the 1 m grid, i.e. on the terrain) and legs <= NAV_MAX m, faces
            flatter than MAX_SLOPE_NZ inside NAV_RADIUS, largest connected piece; rooms = ROOM m cells split into
            connected pieces, ids from 0 (engine limit 1024)
  lightmaps own bake: ambient + sun (direction/colour per time of day, brightness matched to l08 lightmaps)
            x heightfield shadows; LM_DENSITY texels per metre, border texels shared by neighbouring tiles
Model coordinates are centred on 0; world = model + (1500, 1500, 0) like every area tile.
usage: nowa_mapa.py [out dir] [--config <map>] [--heights <n x n .npy>]   (default _eksperyment\\_obszary\\<tileset>)
       --config zt_isl reads mapy\\zt_isl.json (tileset, size, rim, entry ...); without it: Pagórki (zt_pag)
The Blender add-on (w1_blender.py, section 'Nowa mapa') imports <out>\\zt_pag_wysokosci.npy as a grid mesh and
rebuilds everything from the edited heights with --heights."""
import io, math, os, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdb_transplant, navmesh, rtin, strefy, wob as wobmod
from mdb_write import Mesh
if hasattr(sys.stdout, 'reconfigure'):          # not inside Blender's captured console
    sys.stdout.reconfigure(encoding='utf-8')

TILESET = 'zt_pag'                 # model + .set name
LM, WM = 'zt_pag_lm', 'zt_pag_wm'   # terrain / walkmesh lightmaps
HALF = 64.0                         # map = -HALF..HALF in x and y
STEP = 1.0                          # visual + walkmesh grid
NAV_STEP = 2.0
TILE = 32.0
ROOM = 16.0
TEX_REPEAT = 6.0                    # m per texture repeat
# trn_* (texpaint layer textures) are DXT5 with alpha 0 -> a trimesh with them is drawn fully transparent
# (2026-10-22, cost a night); use opaque DXT1 textures (alpha 255) only
GRASS, ROCK = 'pdg_trawa_01', 'pdg_skalapo_01'
ROCK_NZ = 0.80                      # face normal z below this -> rock texture / stone material
MAX_SLOPE_NZ = 0.80                 # nav only on flatter faces (~37 deg)
RIM_START, RIM_END, RIM_H = 47.0, 62.0, 16.0
NAV_RADIUS = 50.0                   # nav only inside this (superellipse radius)
ENTRY = (0.0, -42.0)                # flattened spot for the entrance (model coords)
LM_SIZE = 1024                      # resolution of the source colour map (teren_import.py)
WM_SIZE = 0                         # walkmesh lightmap px; 0 = 2 px/m, power of two, max 1024
LM_DENSITY = 4                      # terrain lightmap texels per metre (TILE * LM_DENSITY must be a power of two)
MESH_ERR = 0.15                     # m: max height error of the adaptive terrain / walkmesh
# m: max height error of the walkmesh (collision, .wob copy, .oct); None = the terrain mesh itself (default). Optional
# saving of collision faces / file size; a coarser walkmesh than the visible terrain may let Geralt float or sink
COL_ERR = None
WALK_MAX = 120000                   # walkmesh triangles the game takes (<~131k, Ziarno prawdy 2026-10-30)
NAV_ERR, NAV_MAX = 0.35, 12.0       # m: max height error / max triangle leg of the navigation mesh
HEIGHT_SCALE = 1.0                  # teren_import.py: source heights x this
SMOOTH = 0.0                        # teren_import.py: Gaussian blur (sigma, m) of the source relief (noisy sources)
OFFSET = np.array([1500.0, 1500.0, 0.0])
MAT_GRASS, MAT_STONE = 3, 4
# time of day: (sun direction towards the sun, ambient RGB, colour of a fully lit face at n.L = ref)
SUNS = {
    'p': ((0.35, -0.55, 0.82), (58, 66, 76), (100, 110, 116), None),       # day, high sun from south-east
    'r': ((0.90, 0.14, 0.42), (30, 36, 44), (185, 125, 70), 0.75),         # morning, low from the east
    'w': ((-0.90, 0.11, 0.42), (18, 24, 38), (120, 90, 82), 0.75),         # evening, low from the west
    'n': ((-0.45, 0.55, 0.64), (28, 36, 44), (48, 64, 74), None),          # night, moon from north-west
}
DAY_NIGHT = '6:00-%s!n;7:00-%s!r;8:00-%s!r;9:00-%s!p;18:00-%s!p;19:00-%s!w;20:00-%s!w;21:00-%s!n'
COLOR_TINT = 0.0                    # >0: lightmaps tinted by <out>\<tileset>_kolor.npy (colour map, teren_import.py)

# per-map settings: _eksperyment\mapy\<tileset>.json (also read by add_obszar.py, teren_import.py, the add-on)
MAPY = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mapy')
CONFIG_KEYS = {'TILESET', 'LM', 'WM', 'HALF', 'STEP', 'NAV_STEP', 'TILE', 'ROOM', 'TEX_REPEAT', 'GRASS', 'ROCK',
               'ROCK_NZ', 'MAX_SLOPE_NZ', 'RIM_START', 'RIM_END', 'RIM_H', 'NAV_RADIUS', 'ENTRY', 'LM_SIZE',
               'WM_SIZE', 'COLOR_TINT', 'LM_DENSITY', 'MESH_ERR', 'COL_ERR', 'NAV_ERR', 'NAV_MAX', 'HEIGHT_SCALE',
               'SMOOTH', 'WODA', 'NAV_RECT', 'DROGI', 'TRAWA', 'DRZEWA', 'BAZA', 'BLOKADY', 'BLOKADY_TWARDE', 'DRZEWA_MALOWANE',
               'BLOKADY_OKRAGLE', 'PODLOZE', 'STREFY', 'SKALA_MIEKKA'}
DRZEWA_MALOWANE = None              # trees from the painted tree layers of the add-on (same format as DRZEWA)
BLOKADY_TWARDE = None               # polygons under placeables (walls, buildings): fine nav + hole (hard_mask)
PODESTY = None                      # (m, 3, 3) walkable decks of placed buildings (porches, steps; budynki_gry\obrysy_nav)
BLOKADY_OKRAGLE = None              # [[x, y, r], ...] round placeables (fountain, model coords): exact 32-gon nav hole
                                    # (drzewa.nav_cut); 1 m nav triangles left an uneven ring around them (game 2026-10-31)
BLOKADY = None                      # [[[x, y], ...], ...] polygons (model coords) without nav: forest walls etc.
BAZA = None                         # skeleton model; None = the smallest that fits: gl36 (49 hosts, roads checked in game on
                                    # zt_drg), gl39 (100), gl18 (868; roads vanished on zt_niv 2026-10-30)
SZKIELETY = (('gl36', 49), ('gl39', 100), ('gl18', 868))
WODA = None                         # stream + lake (woda.py), e.g. mapy\zt_pag.json; None = dry map
DROGI = None                        # roads (drogi.py): list of roads or {plik: drogi.json, szerokosc}
TRAWA = None                        # grass sets + painted masks (trawa.py): {rozdzielczosc, warstwy: [...]}
PODLOZE = None                      # ground painted with a brush (podloze.py): {px_na_m, warstwy: [...]}
DRZEWA = None                       # SpeedTree trees: [[spt, x, y, yaw degrees]] in model coordinates
NAV_RECT = None                     # (half x, half y): nav only inside this rectangle as well (None = no limit)
SKALA_MIEKKA = True                 # rock PAINTED with a soft edge (decal from the slope, rock_mask) instead of the rock
                                    # texture on whole faces (jagged triangles on every steep slope, 2026-11-23);
                                    # False = the old per-face rock
ROCK_SOFT = (0.06, 0.04)            # painted rock: 0 at ROCK_NZ + [0], full at ROCK_NZ - [1] (z of the ground normal):
                                    # the faces the old rule made rock are (almost) fully rock, the edge fades outside
STREFY = None                       # open / closed zones (strefy.py): closed = no nav, simplified terrain, walkmesh
                                    # only as far as the game's limit (~131k) allows; None = the whole map open


def read_config(name_or_path):
    import json
    p = name_or_path if name_or_path.lower().endswith('.json') else os.path.join(MAPY, name_or_path + '.json')
    with open(p, encoding='utf-8-sig') as fh:          # files saved by PowerShell / Notepad start with a BOM
        return json.load(fh)


def load_config(name_or_path):
    """sets this module's map constants from a config (keys outside CONFIG_KEYS belong to the other tools)"""
    cfg = read_config(name_or_path)
    g = globals()
    for k, v in cfg.items():
        if k in CONFIG_KEYS:
            g[k] = tuple(v) if isinstance(v, list) else v
    if 'LM' not in cfg:
        g['LM'] = g['TILESET'] + '_lm'
    if 'WM' not in cfg:
        g['WM'] = g['TILESET'] + '_wm'
    if cfg.get('OBRYSY_Z_OBIEKTOW'):
        g['BLOKADY_TWARDE'] = tuple(BLOKADY_TWARDE or ()) + tuple(obrysy_obiektow(cfg.get('OBIEKTY', [])))
        g['PODESTY'] = podesty_obiektow(cfg.get('OBIEKTY', []))
    return cfg


def podesty_obiektow(obiekty):
    """ganki i schody budynków z gry (obrys.json 'podesty': poziome trójkąty modelu, po których w oryginale się
    chodzi) -> (m, 3, 3) w układzie mapy, na wysokości budynku (test 2026-11-23 (5): Geralt wpadał w ganek)"""
    import json
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_assety', 'z_gry')
    kp = os.path.join(base, 'katalog.json')
    kat = json.load(open(kp, encoding='utf-8')) if os.path.exists(kp) else {}
    out, done = [], set()
    for o in obiekty:
        wpis = kat.get(o['szablon'], {})
        if not wpis.get('obrysy'):
            continue
        key = (o['szablon'], tuple(o['pos']), tuple(o['quat']))
        f = os.path.join(os.path.dirname(base), wpis['obrysy'])
        if key in done or not os.path.exists(f):
            continue
        done.add(key)
        T = json.load(open(f, encoding='utf-8')).get('podesty') if f.endswith('.json') else None
        if not T:
            continue
        w, x, y, z = o['quat']
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                      [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                      [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
        k = float(o.get('skala', 1.0))
        out.append((np.array(T, float).reshape(-1, 3) * k) @ R.T + np.array(o['pos'], float))
    return np.concatenate(out).reshape(-1, 3, 3) if out else None


def podesty_nav(x, y):
    """punkty siatki pod podestami -> (maska, wysokość podestu)"""
    m, z = np.zeros(np.shape(x), bool), np.full(np.shape(x), -np.inf)
    if PODESTY is None:
        return m, z
    for t in PODESTY:
        lo, hi = t[:, :2].min(0), t[:, :2].max(0)
        k = np.flatnonzero((x >= lo[0] - 1e-6) & (x <= hi[0] + 1e-6) & (y >= lo[1] - 1e-6) & (y <= hi[1] + 1e-6))
        if not len(k):
            continue
        a, b, c = t
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12:
            continue
        l1 = ((b[1] - c[1]) * (x[k] - c[0]) + (c[0] - b[0]) * (y[k] - c[1])) / d
        l2 = ((c[1] - a[1]) * (x[k] - c[0]) + (a[0] - c[0]) * (y[k] - c[1])) / d
        w = (l1 >= -1e-6) & (l2 >= -1e-6) & (1 - l1 - l2 >= -1e-6)
        zz = l1 * a[2] + l2 * b[2] + (1 - l1 - l2) * c[2]
        kk = k[w]
        m[kk] = True
        z[kk] = np.maximum(z[kk], zz[w])
    return m, z


def obrysy_obiektow(obiekty):
    r"""config OBIEKTY (budynki z kawałków gry, _assety\z_gry\<slug>\obrysy.json w układzie obiektu) -> obrysy bez
    nawigacji tam, gdzie budynek stoi teraz (przesunięty / obrócony w Blenderze); klucz OBRYSY_Z_OBIEKTOW"""
    import json
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_assety', 'z_gry')
    kp = os.path.join(base, 'katalog.json')
    kat = json.load(open(kp, encoding='utf-8')) if os.path.exists(kp) else {}
    out, done = [], set()
    for o in obiekty:
        wpis = kat.get(o['szablon'], {})
        slug = wpis.get('slug')
        key = (slug, tuple(o['pos']), tuple(o['quat']))
        f = os.path.join(base, slug or '-', 'obrysy.json')
        if wpis.get('obrysy'):                  # budynki z gry (budynki_gry\eksport.py): obrys.json obok modelu
            f = os.path.join(os.path.dirname(base), wpis['obrysy'])
        if not slug or key in done or not os.path.exists(f):
            continue
        done.add(key)
        w, x, y, z = o['quat']
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z)]])
        k = float(o.get('skala', 1.0))
        polys = json.load(open(f, encoding='utf-8'))
        for poly in polys['obrysy'] if isinstance(polys, dict) else polys:
            P = (np.array(poly, float) * k) @ R.T + np.array(o['pos'][:2])
            out.append([[round(float(a), 2), round(float(b), 2)] for a, b in P])
    return out


def trawa_layers():
    import trawa
    return trawa.layers_of(TRAWA)


# ------------------------------------------------------------------ terrain
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def superr(x, y, p=6.0):
    return (np.abs(x) ** p + np.abs(y) ** p) ** (1 / p)


def height(x, y):
    h = np.zeros_like(x, dtype=np.float64)
    for cx, cy, hh, r in ((20, 14, 6.5, 13), (-24, 20, 4.5, 10), (-16, -22, 3.0, 11), (30, -18, 5.0, 9),
                          (-2, 30, 3.5, 8), (5, 2, -1.5, 14), (-36, -4, 2.5, 7)):
        h += hh * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * (r / 1.6) ** 2))
    h += 0.45 * np.sin(x * 0.21 + 1.3) * np.cos(y * 0.17 + 0.4) + 0.25 * np.sin((x + y) * 0.37)
    flat = np.exp(-((x - ENTRY[0]) ** 2 + (y - ENTRY[1]) ** 2) / (2 * 6.0 ** 2))
    h = h * (1 - flat) + flat * 0.3
    rr = superr(x, y)
    h += RIM_H * smoothstep(RIM_START, RIM_END, rr)
    if RIM_END - 2 < HALF + 2:      # rim ripple; RIM_END past the edge (no rim) would turn the ramp over = ripple everywhere
        h += 1.5 * smoothstep(RIM_END - 2, HALF + 2, rr) * np.sin(x * 0.5 + y * 0.3) ** 2
    return h


_HGRID = None                       # (n, n) heights at STEP (edited in Blender / loaded from a file); None = height()


def set_heights(H):
    global _HGRID
    if H is not None:
        H = np.asarray(H, np.float64)
        n = int(round(2 * HALF / STEP)) + 1
        assert H.shape == (n, n), f'mapa wysokości {H.shape}, oczekiwano ({n}, {n})'
    _HGRID = H


def hsample(x, y):
    """height at (x, y): bilinear from the override grid, else the procedural height()"""
    x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
    if _HGRID is None:
        return height(x, y)
    n = _HGRID.shape[0]
    gx = np.clip((x + HALF) / STEP, 0, n - 1 - 1e-9)
    gy = np.clip((y + HALF) / STEP, 0, n - 1 - 1e-9)
    ix, iy = gx.astype(int), gy.astype(int)
    fx, fy = gx - ix, gy - iy
    return (_HGRID[iy, ix] * (1 - fx) * (1 - fy) + _HGRID[iy, ix + 1] * fx * (1 - fy)
            + _HGRID[iy + 1, ix] * (1 - fx) * fy + _HGRID[iy + 1, ix + 1] * fx * fy)


def grid(step):
    n = int(round(2 * HALF / step)) + 1
    c = np.linspace(-HALF, HALF, n)
    X, Y = np.meshgrid(c, c)        # [row = y, col = x]
    return n, X, Y, hsample(X, Y)


def rock_mask(H, n):
    """painted rock (n x n, 0..1, row 0 = north) from the finished height grid: 1 where the ground is steeper than
    ROCK_NZ, fading over ROCK_SOFT of the normal's z (the slope smoothed over ~0.4 m), the edge broken by a little noise
    so it does not follow the contour lines"""
    from scipy import ndimage
    Hs = ndimage.gaussian_filter(np.asarray(H, np.float64), 0.4 / STEP)
    gy, gx = np.gradient(Hs, STEP)
    nz = 1.0 / np.sqrt(1.0 + gx * gx + gy * gy)
    noise = ndimage.gaussian_filter(np.random.default_rng(11).standard_normal(H.shape), 2.5 / STEP)
    nz = nz + 0.025 * noise / max(float(noise.std()), 1e-9)
    c = (np.arange(n) + 0.5) / n * 2 * HALF - HALF
    Xp, Yp = np.meshgrid(c, c[::-1])
    v = ndimage.map_coordinates(nz, [(Yp + HALF) / STEP, (Xp + HALF) / STEP], order=1, mode='nearest')
    t = np.clip((ROCK_NZ + ROCK_SOFT[0] - v) / (ROCK_SOFT[0] + ROCK_SOFT[1]), 0, 1)
    return t * t * (3 - 2 * t)


def grid_faces(n, keep=None):
    """two triangles per cell, counter-clockwise seen from above (normals up, as in the game files)"""
    i = np.arange(n - 1)
    r, c = np.meshgrid(i, i, indexing='ij')
    v00 = r * n + c
    v01, v10, v11 = v00 + 1, v00 + n, v00 + n + 1
    f = np.concatenate([np.stack([v00, v01, v11], -1).reshape(-1, 3), np.stack([v00, v11, v10], -1).reshape(-1, 3)])
    return f


def vertex_normals(X, Y, H, step):
    gy, gx = np.gradient(H, step)
    n = np.stack([-gx, -gy, np.ones_like(H)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def face_normals(v, f):
    cr = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    return cr / np.linalg.norm(cr, axis=1, keepdims=True)


# ------------------------------------------------------------------ lightmaps
def resample(img, src, dst):
    """separable linear resampling of img (len(src), len(src)[, c]) given on coords src (both axes) to dst"""
    i = np.clip(np.searchsorted(src, dst) - 1, 0, len(src) - 2)
    f = np.clip((dst - src[i]) / (src[i + 1] - src[i]), 0, 1)
    fr = f[:, None] if img.ndim == 2 else f[:, None, None]
    a = img[i] * (1 - fr) + img[i + 1] * fr                      # rows (y)
    fc = f[None, :] if img.ndim == 2 else f[None, :, None]
    return a[:, i] * (1 - fc) + a[:, i + 1] * fc                  # columns (x)


def shadow(Hf, sun, coords):
    """1 = lit. Heightfield ray march towards the sun, computed on the STEP grid and resampled to coords."""
    n = Hf.shape[0]
    c = np.linspace(-HALF, HALF, n)
    X, Y = np.meshgrid(c, c)
    z = Hf + 0.05
    d = np.array(sun, float)
    d /= np.linalg.norm(d)
    lit = np.ones_like(X)
    if math.hypot(d[0], d[1]) < 1e-6:
        return resample(lit, c, coords)
    tmax = (Hf.max() - Hf.min()) / max(d[2], 0.05) + 2 * STEP
    for t in np.arange(STEP * 0.5, tmax, STEP * 0.5 if tmax < 100 else STEP):
        px, py, pz = X + d[0] * t, Y + d[1] * t, z + d[2] * t
        gx = np.clip((px + HALF) / STEP, 0, n - 1.001)
        gy = np.clip((py + HALF) / STEP, 0, n - 1.001)
        ix, iy = gx.astype(int), gy.astype(int)
        fx, fy = gx - ix, gy - iy
        h = (Hf[iy, ix] * (1 - fx) * (1 - fy) + Hf[iy, ix + 1] * fx * (1 - fy)
             + Hf[iy + 1, ix] * (1 - fx) * fy + Hf[iy + 1, ix + 1] * fx * fy)
        inside = (np.abs(px) <= HALF) & (np.abs(py) <= HALF)
        lit = np.minimum(lit, np.where(inside, np.clip((pz - h) * 2.0 + 1.0, 0, 1), 1))
    k = np.array([1, 4, 6, 4, 1], float) / 16                    # soften the edge a little
    for ax in (0, 1):
        lit = np.apply_along_axis(lambda r: np.convolve(np.pad(r, 2, mode='edge'), k, 'valid'), ax, lit)
    return resample(lit, c, coords)


def bake(coords, Hf, key):
    """lightmap colour at the grid coords x coords (1-D model coordinates, row = y) for one time of day"""
    sun, amb, lit_col, ref = SUNS[key]
    X, Y = np.meshgrid(coords, coords)
    e = 0.25
    gx = (hsample(X + e, Y) - hsample(X - e, Y)) / (2 * e)
    gy = (hsample(X, Y + e) - hsample(X, Y - e)) / (2 * e)
    nrm = np.stack([-gx, -gy, np.ones_like(X)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    d = np.array(sun, float)
    d /= np.linalg.norm(d)
    ndl = np.clip((nrm * d).sum(-1), 0, 1)
    ref = d[2] if ref is None else ref                       # n.L at which a face gets lit_col
    amb, lit_col = np.array(amb, float), np.array(lit_col, float)
    sun_col = (lit_col - amb) / ref
    sh = shadow(Hf, sun, coords)
    # sky occlusion: darker in hollows under the ridges
    occl = 1.0 - 0.25 * smoothstep(RIM_START - 6, RIM_END, superr(X, Y)) * (1 - nrm[..., 2])
    rgb = amb * occl[..., None] + sun_col * (ndl * sh)[..., None]
    if COLOR_TINT > 0 and _TINT is not None:      # large-scale colour of the source colour map
        k = _TINT.shape[0]
        src = (np.arange(k) + 0.5) / k * 2 * HALF - HALF
        K = resample(_TINT, src, coords)
        rel = K / np.maximum(_TINT.reshape(-1, 3).mean(0), 1e-3)
        rgb = rgb * np.clip(1 + COLOR_TINT * (rel - 1), 0.4, 1.6)
    if _DARK is not None and _DARK.shape == rgb.shape[:2]:
        rgb = rgb * _DARK[..., None]
    return np.clip(rgb, 0, 255)


_TINT = None                         # (k, k, 3) colour map in model space (texel centres), row 0 = y -HALF
_DARK = None                         # (k, k) lightmap factor at the bake coords: river / lake bottom darker with depth


def _mips(img):
    out = [img]
    while img.shape[0] > 1 or img.shape[1] > 1:
        h, w = max(1, img.shape[0] // 2), max(1, img.shape[1] // 2)
        img = img[:h * 2, :w * 2].reshape(h, 2, w, 2, 3).mean((1, 3)) if img.shape[0] > 1 and img.shape[1] > 1 else img.reshape(h, w, 3)
        out.append(img)
    return out


def _dxt1_level(img):
    h, w = img.shape[:2]
    H4, W4 = max(4, (h + 3) // 4 * 4), max(4, (w + 3) // 4 * 4)
    p = np.zeros((H4, W4, 3))
    p[:h, :w] = img
    if h < H4:
        p[h:, :w] = img[-1:]
    if w < W4:
        p[:, w:] = p[:, w - 1:w]
    b = p.reshape(H4 // 4, 4, W4 // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)
    def to565(c):
        c = np.clip(np.round(c), 0, 255).astype(np.int64)
        return ((c[..., 0] * 31 + 127) // 255 << 11) | ((c[..., 1] * 63 + 127) // 255 << 5) | ((c[..., 2] * 31 + 127) // 255)
    def from565(v):
        return np.stack([(v >> 11 & 31) * 255 / 31, (v >> 5 & 63) * 255 / 63, (v & 31) * 255 / 31], -1)
    hi, lo = to565(b.max(1)), to565(b.min(1))
    c0, c1 = np.maximum(hi, lo), np.minimum(hi, lo)
    same = c0 == c1
    c0 = np.where(same & (c0 < 0xFFFF), c0 + 1, c0)               # keep 4-colour mode (c0 > c1)
    c1 = np.where(same & (c0 == c1), c1 - 1, c1)
    a, z = from565(c0), from565(c1)
    pal = np.stack([a, z, (2 * a + z) / 3, (a + 2 * z) / 3], 1)  # (blocks, 4, 3)
    dist = ((b[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)
    idx = dist.argmin(-1).astype(np.uint64)                       # (blocks, 16)
    bits = (idx << (2 * np.arange(16, dtype=np.uint64))).sum(1).astype(np.uint32)
    rec = np.zeros(len(b), dtype=[('c0', '<u2'), ('c1', '<u2'), ('bits', '<u4')])
    rec['c0'], rec['c1'], rec['bits'] = c0, c1, bits
    return rec.tobytes()


def dds_dxt1(img):
    levels = _mips(img.astype(np.float64))
    h, w = img.shape[:2]
    head = struct.pack('<4s7I44x', b'DDS ', 124, 0xA1007, h, w, w * h // 2, 0, len(levels))
    head += struct.pack('<2I4s5I', 32, 4, b'DXT1', 0, 0, 0, 0, 0) + struct.pack('<5I', 0x401008, 0, 0, 0, 0)
    return head + b''.join(_dxt1_level(l) for l in levels)


def nieprzezroczysta(name):
    """game ground texture whose alpha holds texpaint blend weights (trn_* DXT5, e.g. trn_sciolka_04, trn_dno_01 of
    the swamps gl25: alpha ~17/255) -> an opaque DXT1 copy (DDS bytes), else None. On our plain trimesh terrain such
    a texture is drawn almost transparent (m_bagna_probne 2026-11-24: grey ground). Made from the tester's game files
    at build time and embedded in the module (nothing of the game is shipped)."""
    import io
    from PIL import Image
    from w1res import ResIndex
    r = ResIndex()
    if not name or not r.has(name, 2033):
        return None
    d = r.get(name, 2033)
    if d[84:88] != b'DXT5':
        return None
    a = np.asarray(Image.open(io.BytesIO(d)).convert('RGBA'))
    if a[..., 3].mean() > 200:
        return None
    return dds_dxt1(a[..., :3].astype(np.float64))


def dds_rgb24(img):
    """uncompressed B,G,R bytes with mipmaps, header as the game's walkmesh lightmaps"""
    levels = _mips(img.astype(np.float64))
    h, w = img.shape[:2]
    head = struct.pack('<4s7I44x', b'DDS ', 124, 0xA1007, h, w, w * h * 3, 0, len(levels))
    head += struct.pack('<8I', 32, 0x40, 0, 24, 0xFF0000, 0xFF00, 0xFF, 0) + struct.pack('<5I', 0x401008, 0, 0, 0, 0)
    return head + b''.join(np.clip(np.round(l[..., ::-1]), 0, 255).astype(np.uint8).tobytes() for l in levels)


# ------------------------------------------------------------------ navigation
def components(faces):
    adj = navmesh.adjacency([tuple(f) for f in faces])
    comp = [-1] * len(faces)
    k = 0
    for s in range(len(faces)):
        if comp[s] >= 0:
            continue
        stack = [s]
        comp[s] = k
        while stack:
            i = stack.pop()
            for j in adj[3 * i:3 * i + 3]:
                if j >= 0 and comp[j] < 0:
                    comp[j] = k
                    stack.append(j)
        k += 1
    return np.array(comp)


def in_poly(p, poly):
    """(k, 2) points inside a simple polygon (even-odd rule)"""
    x, y = p[:, 0], p[:, 1]
    out = np.zeros(len(p), bool)
    for (x1, y1), (x2, y2) in zip(poly, np.roll(poly, -1, 0)):
        dy = y2 - y1 if y2 != y1 else 1e-12
        out ^= ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / dy + x1)
    return out


def hard_mask(n, grow=1):
    """(n*n,) bool: grid points under BLOKADY_TWARDE polygons (model coords), grown by `grow` cells (thin walls)"""
    from PIL import Image, ImageDraw
    im = Image.new('L', (n, n), 0)
    d = ImageDraw.Draw(im)
    for poly in BLOKADY_TWARDE:
        d.polygon([((x + HALF) / STEP, (y + HALF) / STEP) for x, y in poly], fill=255, outline=255)
    m = np.asarray(im) > 0                          # row = y index, column = x index (as the grid)
    for _ in range(grow):
        m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)
    return m.ravel()


def hard_overlap(t):
    """(m, 3, 2) nav triangles -> (m,) bool: overlapping a BLOKADY_TWARDE polygon (shrunk 5 cm, so a triangle that only
    touches it stays). Exact test instead of 'a vertex in hard_mask': with the mask the nav ended ~2.5 m before walls
    and the fountain (rasterised outline + grow + the 1 m triangle around a masked point), game 2026-10-31.
    Not used by build_nav since 2026-11-03: the polygons are cut exactly into the finished .wob (drzewa.apply_nav)"""
    def cross(o, a, b):
        return (a[..., 0] - o[..., 0]) * (b[..., 1] - o[..., 1]) - (a[..., 1] - o[..., 1]) * (b[..., 0] - o[..., 0])
    out = np.zeros(len(t), bool)
    lo, hi = t.min(1), t.max(1)
    for poly in BLOKADY_TWARDE:
        P = np.asarray(poly, np.float64)
        c = P.mean(0)
        P = c + (P - c) * (1 - 0.05 / max(np.hypot(*(P - c).T).max(), 0.1))
        k = np.flatnonzero(~out & (lo <= P.max(0)).all(1) & (hi >= P.min(0)).all(1))
        if not len(k):
            continue
        T = t[k]
        hit = in_poly(T.reshape(-1, 2), P).reshape(-1, 3).any(1)               # a nav vertex inside the polygon
        s = np.sign(cross(T[:, [0, 1, 2]][:, None], T[:, [1, 2, 0]][:, None], P[None, :, None]))  # (k, p, 3)
        hit |= ((s >= 0).all(2) | (s <= 0).all(2)).any(1)                      # a polygon vertex inside the triangle
        a, b = T[:, None, :, :], T[:, None, [1, 2, 0], :]                       # nav edges (k, 1, 3, 2)
        p, q = P[None, :, None, :], np.roll(P, -1, 0)[None, :, None, :]         # polygon edges (1, p, 1, 2)
        hit |= ((cross(a, b, p) * cross(a, b, q) < 0) & (cross(p, q, a) * cross(p, q, b) < 0)).any((1, 2))
        out[k] = hit
    return out


def build_nav(V, err, n, deep=None, open_pts=None):
    """V: (n*n, 3) vertices of the STEP grid, err: rtin errors of it, deep: (n*n,) bool = vertex under deep water,
    open_pts: (n*n,) bool = vertex in an open zone (STREFY; nav only where all three corners are open)"""
    f = rtin.rtin_mesh(err, n, NAV_ERR, max(1, int(NAV_MAX / STEP)))
    v = V
    fn = face_normals(v, f)
    keep = (fn[:, 2] >= MAX_SLOPE_NZ) & (superr(v[f][:, :, 0], v[f][:, :, 1]).max(1) <= NAV_RADIUS)
    if open_pts is not None:
        keep &= open_pts[f].all(1)
    if NAV_RECT:                                   # rectangular playable part (a source kept at real size)
        keep &= (np.abs(v[f][:, :, 0]).max(1) <= NAV_RECT[0]) & (np.abs(v[f][:, :, 1]).max(1) <= NAV_RECT[1])
    if BLOKADY:                                    # closed forest blocks: no nav inside
        c = v[f][:, :, :2].mean(1)
        for poly in BLOKADY:
            keep &= ~in_poly(c, np.asarray(poly, np.float64))
    if deep is not None:
        keep &= ~deep[f].any(1)
    f = f[keep]
    comp = components(f)
    big = np.bincount(comp).argmax()
    dropped = int((comp != big).sum())
    f = f[comp == big]
    used = np.unique(f)
    remap = -np.ones(len(v), int)
    remap[used] = np.arange(len(used))
    v, f = v[used], remap[f]
    # rooms: ROOM m cells, each split into connected pieces
    cen = v[f].mean(1)
    cell = (np.floor((cen[:, 0] + HALF) / ROOM) * 100 + np.floor((cen[:, 1] + HALF) / ROOM)).astype(int)
    room = np.zeros(len(f), int)
    rid = 0
    for c in np.unique(cell):
        idx = np.where(cell == c)[0]
        sub = components(f[idx])
        for s in np.unique(sub):
            room[idx[sub == s]] = rid
            rid += 1
    assert rid <= 1024, f'{rid} pokoi nawigacji — silnik ma limit 1024, zwiększ ROOM'
    return v, f, room, dropped


def make_wob(nav_v, nav_f, room, col_v, col_f, col_m):
    w = wobmod.Wob.__new__(wobmod.Wob)
    w.head = struct.pack('<3I', 4, 1, 0)
    w.nav_v = (nav_v + OFFSET).tolist()
    w.nav_f = [[int(a), int(b), int(c), int(r), 1, 0.0, 0.0, 0.0, 0.0] for (a, b, c), r in zip(nav_f, room)]
    w.nav_planes()
    w.col_v = (col_v + OFFSET).tolist()
    w.col_f = [[int(a), int(b), int(c), int(m)] for (a, b, c), m in zip(col_f, col_m)]
    w.adj, w.flags, w.table, w.rooms = navmesh.rebuild(w.nav_v, [tuple(x[:3]) for x in w.nav_f], list(map(int, room)))
    w.write_navtail()
    return w.write()


# ------------------------------------------------------------------ collision tree
def make_oct(v, f):
    """complete binary BVH, depth-first record order like the game's: (pair of children, left subtree, right)"""
    w = v[f] + OFFSET
    lo, hi = w.min(1), w.max(1)
    cen = w.mean(1)
    nf = len(f)
    depth = max(1, int(math.floor(math.log2(max(2, nf // 2)))))
    recs, facelist = [], []

    def box(ids):
        return list(lo[ids].min(0)) + list(hi[ids].max(0))

    def split(ids):
        if len(ids) < 2:
            return ids, ids[:0]
        span = cen[ids].max(0) - cen[ids].min(0)
        ax = int(span.argmax())
        o = ids[np.argsort(cen[ids, ax], kind='stable')]
        return o[:len(o) // 2], o[len(o) // 2:]

    def node(k, ids, level):
        recs[k][0] = box(ids) if len(ids) else [0.0] * 6
        if level == depth or len(ids) <= 1:
            recs[k][1], recs[k][2] = len(ids), len(facelist)
            facelist.extend(int(i) for i in ids)
            return
        a, b = split(ids)
        if not len(b):
            recs[k][1], recs[k][2] = len(ids), len(facelist)
            facelist.extend(int(i) for i in ids)
            return
        p = len(recs)
        recs.extend([[None, 0, 0], [None, 0, 0]])
        recs[k][1], recs[k][2] = 0, p
        node(p, a, level + 1)
        node(p + 1, b, level + 1)

    sys.setrecursionlimit(100000)
    allids = np.arange(nf)
    a, b = split(allids)
    recs.extend([[None, 0, 0], [None, 0, 0]])
    node(0, a, 1)
    node(1, b, 1)
    root = box(allids)
    out = [struct.pack('<3I', 2, len(recs), len(facelist)), struct.pack('<6fI', *root, 0)]
    out += [struct.pack('<6f2I', *bb, fc, dd) for bb, fc, dd in recs]
    out.append(struct.pack(f'<{len(facelist)}I', *facelist))
    return b''.join(out)


def make_set():
    import trawa
    layers = trawa.layers_of(TRAWA)
    veg, grass = trawa.set_lines(layers, TILESET) if layers else (None, [])
    return '\r\n'.join([
        '[GENERAL]'] + ([veg] if veg else []) + [f'Name={TILESET}', 'Type=SET', 'Version=V1.0', 'Interior=0', 'HasHeightTransition=0', 'EnvMap=',
        'Transition=0', 'DisplayName=1', 'Border=', 'Default=', 'Floor=', '',
        '[TERRAIN TYPES]', 'Count=1', '', '[TERRAIN0]', 'Name=Floor', 'StrRef=63459', '',
        '[CROSSER TYPES]', 'Count=0', '', '[PRIMARY RULES]', 'Count=0', '', '[SECONDARY RULES]', 'Count=0', '',
        '[TILES]', 'Count=1', '', '[TILE0]', f'Model={TILESET}', 'WalkMesh=', 'TopLeft=Floor', 'TopLeftHeight=0',
        'TopRight=Floor', 'TopRightHeight=0', 'BottomLeft=Floor', 'BottomLeftHeight=0', 'BottomRight=Floor',
        'BottomRightHeight=0', 'Top=', 'Right=', 'Bottom=', 'Left=', 'MainLight1=1', 'MainLight2=1', 'SourceLight1=1',
        'SourceLight2=1', 'AnimLoop1=1', 'AnimLoop2=1', 'AnimLoop3=1', 'Doors=0', 'Sounds=0', 'PathNode=T',
        'Orientation=0', 'VisibilityNode=A', 'VisibilityOrientation=0', 'ImageMap2D=', ''] + grass).encode('latin1')


# ------------------------------------------------------------------ lightmap layout
def lm_layout():
    """-> (tiles per side, px per tile, global sample coords). Tile t uses samples t*(px-1) .. t*(px-1)+px-1, so
    neighbouring tiles share their border texels (no seams); uv = (0.5 + (x - x0) / s) / px, s = TILE / (px - 1)."""
    tiles = int(round(2 * HALF / TILE))
    px = int(round(TILE * LM_DENSITY))
    assert px & (px - 1) == 0, f'TILE * LM_DENSITY = {px} — musi być potęgą dwójki'
    coords = np.linspace(-HALF, HALF, tiles * (px - 1) + 1)
    return tiles, px, coords


def lm_uv(xy, origin, span, px):
    """uv in a px texture whose first/last texel centres sit at origin / origin + span (row 0 = smallest y)"""
    return (0.5 + (xy - origin) / span * (px - 1)) / px


def wm_px():
    if WM_SIZE:
        return WM_SIZE
    p = 1
    while p < min(1024, 4 * HALF):
        p *= 2
    return p


# ------------------------------------------------------------------ main
def main(out, heights=None):
    """heights: (n, n) array at STEP (e.g. edited in Blender) or None for the procedural height()"""
    global _TINT, _DARK
    import time
    t0 = time.time()
    os.makedirs(out, exist_ok=True)
    for fn in os.listdir(out):                       # stale textures of earlier layouts would be embedded too
        if fn.lower().endswith('.dds'):
            os.remove(os.path.join(out, fn))
    set_heights(heights)
    tint = os.path.join(out, f'{TILESET}_kolor.npy')
    _TINT = np.load(tint) if COLOR_TINT > 0 and os.path.exists(tint) else None
    _DARK = None
    n, X, Y, H = grid(STEP)
    # what the Blender add-on imports: the terrain WITHOUT the river bed (it is cut again on every build, so the
    # course follows the edited relief)
    np.save(os.path.join(out, f'{TILESET}_wysokosci.npy'), H)
    water = None
    if WODA:
        import woda
        water = woda.Woda(WODA, TILESET, HALF, hsample)
        H = water.carve(X, Y, H)
        set_heights(H)
    roads = None
    drogi_cfg = water.split_roads(DROGI) if water else DROGI     # roads end at the bridge decks
    if DROGI:
        import drogi
        roads = drogi.Drogi(drogi_cfg, HALF, hsample, tileset=TILESET)
        H = roads.carve(X, Y, H, hsample)
        set_heights(H)
    if water:
        water.fit_bridges(hsample)
    Vall = np.stack([X.ravel(), Y.ravel(), H.ravel()], -1)
    Nall = vertex_normals(X, Y, H, STEP).reshape(-1, 3)
    err = rtin.rtin_errors(H)
    tiles, px, coords = lm_layout()
    tile_cells = int(round(TILE / STEP))
    zones = strefy.on(STREFY or {})
    # finer terrain along the water (the shore line is where the terrain cuts the water plane: coarse triangles
    # made it jagged) and inside a swamp (its tussocks are 20-30 cm); also behind a zone fence
    wdetail = water.detail(X, Y) if water else None
    wfine = water.fine(X, Y, H) if water else None   # 1 m triangles along the water line (rtin force)
    if zones:                                      # closed zones: terrain simplified behind the fence (and walkmesh)
        zopen = strefy.open_mask(zones, HALF, STEP, DROGI, ENTRY)
        zdist = strefy.distance(zopen, STEP, 4 * HALF)
        zblad = max(float(zones.get('blad', 1.0)), MESH_ERR)
        zscale = strefy.error_scale(zdist, MESH_ERR, zblad)
        if wdetail is not None:
            zscale = np.where(wdetail > 1.0, np.maximum(zscale, wdetail), zscale)
        terr_err = rtin.rtin_errors(H, zscale, wfine)
    elif wdetail is not None and ((wdetail > 1.0).any() or wfine.any()):
        terr_err = rtin.rtin_errors(H, wdetail, wfine)
    else:
        terr_err = err

    # ---- adaptive terrain = walkmesh
    F = rtin.rtin_mesh(terr_err, n, MESH_ERR, tile_cells)
    used = np.unique(F)
    remap = -np.ones(len(Vall), int)
    remap[used] = np.arange(len(used))
    V, N, F = Vall[used], Nall[used], remap[F]
    FN = face_normals(V, F)
    cen = V[F].mean(1)
    fdepth = water.depth_at(cen[:, 0], cen[:, 1], cen[:, 2]) if water else np.zeros(len(F))
    under = fdepth > (woda.UNDER if water else 0)
    # bed TEXTURE on every face with a corner under water: the game draws what is seen through the water without the
    # painted decals, so a face half under water with the grass texture showed as a green triangle in the river
    # (2026-11-23); above the water the shore decal covers those faces (fully opaque woda.SHORE_FULL m out)
    if water:
        vdep = water.depth_at(V[:, 0], V[:, 1], V[:, 2])
        wet = under | (vdep[F] > 0.01).any(1)
    else:
        wet = under
    deep_bed = under & (fdepth > woda.DEEP_BED) if water else under
    rock = (FN[:, 2] < ROCK_NZ) & ~wet              # steep faces half under water: bed too (rock showed as blue triangles)
    # swamp floor under the swamp water: mud as the base texture; above the water (and the soft edges) the mud is
    # painted (woda.bed_layers), so no face boundary shows; without a swamp nothing is selected
    bagno_f = water.swamp_ground(cen[:, 0], cen[:, 1], cen[:, 2]) & wet & ~rock if water and water.swamps else np.zeros(len(F), bool)
    UV1 = V[:, :2] / TEX_REPEAT
    # base textures with alpha = texpaint weights -> opaque copies <TILESET>_txN in the module (maps with ordinary
    # opaque textures, e.g. pdg_trawa_01, are untouched)
    optex, _opmap = {}, {}

    def _op(name):
        if name not in _opmap:
            dds = nieprzezroczysta(name)
            _opmap[name] = name if dds is None else f'{TILESET}_tx{len(optex)}'
            if dds is not None:
                optex[f'{_opmap[name]}.dds'] = dds
                print(f'tekstura {name}: alfa to wagi mieszania terenu -> nieprzezroczysta kopia {_opmap[name]}')
        return _opmap[name]
    tix = np.clip(np.floor((cen[:, 0] + HALF) / TILE), 0, tiles - 1).astype(int)
    tiy = np.clip(np.floor((cen[:, 1] + HALF) / TILE), 0, tiles - 1).astype(int)
    meshes = []
    lm_names = {}
    for ty in range(tiles):
        for tx in range(tiles):
            lm = f'{TILESET}_l{ty:x}{tx:x}'
            lm_names[(ty, tx)] = lm
            x0, y0 = -HALF + tx * TILE, -HALF + ty * TILE
            # under water ONE base texture (the deep bottom is painted with a soft edge: a texture chosen per face
            # drew zig-zags of whole triangles, 2026-11-21)
            # SKALA_MIEKKA: no rock texture on faces, the rock is painted (rock_mask; the faces keep MAT_STONE)
            for kind, sel, tex in (('t', ~wet if SKALA_MIEKKA else ~rock & ~wet, _op(GRASS)),
                                   ('s', np.zeros(len(F), bool) if SKALA_MIEKKA else rock, _op(ROCK)),
                                   ('w', wet & ~rock & ~bagno_f, woda.BED if water else ''),
                                   ('b', bagno_f, _op(water.swamp_bed) if water else '')):
                fi = np.where((tix == tx) & (tiy == ty) & sel)[0]
                if not len(fi):
                    continue
                u = np.unique(F[fi])
                rm = -np.ones(len(V), int)
                rm[u] = np.arange(len(u))
                vt = V[u]
                assert vt[:, 0].min() >= x0 - 1e-6 and vt[:, 0].max() <= x0 + TILE + 1e-6, 'trójkąt poza kaflem'
                uv0 = np.stack([lm_uv(vt[:, 0], x0, TILE, px), lm_uv(vt[:, 1], y0, TILE, px)], -1)
                meshes.append(Mesh(f'teren_{kind}{ty:x}{tx:x}', vt, N[u], uv0, UV1[u], rm[F[fi]],
                                   diffuse=tex, lightmap=lm))
    if roads:                                      # road ribbons on the drawn terrain, per lightmap tile
        rmeshes = roads.ribbons(V, F, tiles, TILE, lm_uv, lm_names, px, Mesh)
        meshes += rmeshes
    if water and water.bridges:                    # plank bridges: lightmap of the tile under the bridge point

        def lm_at(x, y):
            tx_ = int(np.clip(np.floor((x + HALF) / TILE), 0, tiles - 1))
            ty_ = int(np.clip(np.floor((y + HALF) / TILE), 0, tiles - 1))
            x0_, y0_ = -HALF + tx_ * TILE, -HALF + ty_ * TILE
            return lm_names[(ty_, tx_)], lambda xy: np.stack(
                [lm_uv(np.clip(xy[:, 0], x0_, x0_ + TILE), x0_, TILE, px),
                 lm_uv(np.clip(xy[:, 1], y0_, y0_ + TILE), y0_, TILE, px)], -1)
        meshes += water.bridge_meshes(Mesh, lm_at)
    ground, gfiles, gmeshes = None, {}, []
    styled = list(drogi_cfg) if isinstance(drogi_cfg, (list, tuple)) and any(r.get('styl') for r in drogi_cfg) else None
    pcfg = PODLOZE
    from PIL import Image
    n_m = 1024 if HALF <= 128 else 2048            # px of the generated masks over the whole map
    bed = []
    if SKALA_MIEKKA:                               # painted rock first: the water beds and the brush lie over it
        rmask = rock_mask(H, n_m)
        if rmask.max() > 0.01:
            mpath = os.path.join(out, f'{TILESET}_skala.png')
            Image.fromarray(np.round(rmask * 255).astype(np.uint8)).save(mpath)
            bed.append({'tekstura': ROCK, 'skala': TEX_REPEAT, 'maska': mpath, 'material': MAT_STONE})
    if water:                                      # painted water beds, under the brush-painted layers:
                                                   # 1. gravel band along the shore, soft edge into the grass: the
                                                   # line where the terrain cuts the water lies on gravel (as the
                                                   # game's shores are painted); 2. swamp mud
        if water.shore_tex:
            mpath = os.path.join(out, f'{TILESET}_brzeg_wody.png')
            Image.fromarray((water.shore_mask(n_m) * 255).astype(np.uint8)).save(mpath)
            # the same repeat as the bed texture of the terrain (TEX_REPEAT, both from the origin): over the water and
            # under it the decal then looks exactly like the bed itself, whether the game draws it there or not
            bed.append({'tekstura': water.shore_tex, 'skala': TEX_REPEAT, 'maska': mpath})
        for i, (btex, bmask) in enumerate(water.bed_layers(n_m, hsample)):
            mpath = os.path.join(out, f'{TILESET}_dno_wody{i}.png')
            Image.fromarray(np.round(bmask * 255).astype(np.uint8)).save(mpath)
            bed.append({'tekstura': btex, 'skala': TEX_REPEAT, 'maska': mpath})
    if bed:
        pcfg = dict(PODLOZE or {'px_na_m': 16})
        pcfg['warstwy'] = bed + list(pcfg.get('warstwy', []))
    if pcfg or styled:
        import podloze                             # painted ground + the fill of styled roads: one decal per tile
        ground = podloze.Podloze(pcfg or {}, HALF, TILE, roads=styled)
        if ground and zones:                       # far from the walkable area the decal sits higher (z-fighting)
            def _lift(x, y):
                gx = np.clip(np.round((np.asarray(x) + HALF) / STEP).astype(int), 0, zdist.shape[1] - 1)
                gy = np.clip(np.round((np.asarray(y) + HALF) / STEP).astype(int), 0, zdist.shape[0] - 1)
                return podloze.lift_od_obszaru(zdist[gy, gx])
            ground.lift_xy = _lift
        if ground:
            n_water = len(water.meshes(Mesh)) if water else 0
            hosts = dict(SZKIELETY).get(BAZA, SZKIELETY[0][1]) if BAZA else SZKIELETY[0][1]
            # under water too: the painted beds cover the base bed texture there (soft edges)
            gmeshes, gfiles = ground.build(V, F, np.ones(len(F), bool), tiles, lm_uv, lm_names, px, Mesh, TILESET,
                                           budget=max(1, hosts - len(meshes) - n_water))
            meshes += gmeshes
    # ---- walkmesh (collision): the terrain mesh, or a coarser one with COL_ERR only when the terrain mesh is
    # too big for the walkmesh (~131k triangles): grass and litter lie on the walkmesh, and a coarser one put them
    # under the ground / under the road decal in stripes (Wilcze Doły, 2026-10-31)
    if COL_ERR is not None and COL_ERR > MESH_ERR and len(F) > WALK_MAX and not zones:
        WF = rtin.rtin_mesh(err, n, COL_ERR, tile_cells)
        wused = np.unique(WF)
        remap = -np.ones(len(Vall), int)
        remap[wused] = np.arange(len(wused))
        WV, WN, WF = Vall[wused], Nall[wused], remap[WF]
        wmats = np.where(face_normals(WV, WF)[:, 2] < ROCK_NZ, MAT_STONE, MAT_GRASS)
        if water:
            wc = WV[WF].mean(1)
            wmats = np.where(water.depth_at(wc[:, 0], wc[:, 1], wc[:, 2]) > woda.UNDER, woda.MAT_WATER, wmats)
    else:
        WV, WN, WF = V, N, F
        wmats = np.where(under, woda.MAT_WATER, np.where(rock, MAT_STONE, MAT_GRASS)) if water else \
            np.where(rock, MAT_STONE, MAT_GRASS)
    zreach = None
    if zones:                                      # walkmesh behind the fence only as far as the game's limit allows
        fdist = zdist.ravel()[used][F]                 # (faces, 3) distance of the corners from the open zone
        wkeep, zreach = strefy.walk_keep(fdist.min(1), fdist.min(1) <= 0, strefy.WALK_MAX)
        wused = np.unique(F[wkeep])
        remap = -np.ones(len(V), int)
        remap[wused] = np.arange(len(wused))
        WV, WN, WF, wmats = V[wused], N[wused], remap[F[wkeep]], wmats[wkeep]
    if roads:                                      # footsteps on soil
        wc = WV[WF].mean(1)
        wmats = np.where(roads.on_road(wc[:, 0], wc[:, 1]) & (wmats != MAT_STONE), drogi.MAT_DIRT, wmats)
    if ground:                                     # footsteps of the painted ground, no grass on it
        wc = WV[WF].mean(1)
        keep = (MAT_STONE, woda.MAT_WATER) if water else (MAT_STONE,)
        wmats = ground.road_materials(wc[:, 0], wc[:, 1], wmats, keep=keep)
        wmats = ground.materials(wc[:, 0], wc[:, 1], wmats, keep=keep)
    pod_droga = None
    if (roads or ground) and trawa_layers():
        # litter sets painted on a road (trawa_set10 / 14) grow only on Grass walkmesh faces: there the road keeps
        # Grass (footsteps of grass), otherwise the big faces left clean stripes; ordinary grass and grain are taken
        # off the roads in the .vgm instead
        import trawa
        wc = WV[WF].mean(1)
        smieci = trawa.sample(TRAWA, wc[:, 0], wc[:, 1], HALF, only=trawa.SMIECI)
        soil = ~np.isin(wmats, [MAT_STONE, MAT_GRASS] + ([woda.MAT_WATER] if water else []))
        wmats = np.where(soil & (smieci > 0.25), MAT_GRASS, wmats)
        vs = int(TRAWA.get('rozdzielczosc', 512)) if isinstance(TRAWA, dict) else 512
        c = (np.arange(vs) + 0.5) / vs * 2 * HALF - HALF
        gx, gy = np.meshgrid(c, c[::-1])                   # row 0 = north
        pod_droga = np.zeros(gx.size)
        if roads:
            pod_droga = np.maximum(pod_droga, roads.on_road(gx.ravel(), gy.ravel()).astype(float))
        if ground:
            s = ground.sample(gx.ravel(), gy.ravel())
            nie_trawa = [k for k, l in enumerate(ground.layers)
                         if ground.cat.get(l['tekstura'], {}).get('grupa') != 'trawa']
            if nie_trawa:
                pod_droga = np.maximum(pod_droga, s[nie_trawa].max(0))
        pod_droga = np.clip(pod_droga, 0, 1).reshape(vs, vs)
    if water and water.swamps:                     # swamp floor: 12 Swamp under shallow water, 6 deeper
        wc = WV[WF].mean(1)
        wmats = water.swamp_materials(wc[:, 0], wc[:, 1], wc[:, 2], wmats)
    n_gleboko = 0
    if water:                                      # deeper than the ford: not walkable (the game has no walkable
        wc = WV[WF].mean(1)                        # floor there at all; with WASD Geralt walked into deep water)
        gl = water.depth_at(wc[:, 0], wc[:, 1], wc[:, 2]) > water.walk_depth
        wmats = np.where(gl, woda.MAT_OBSC, wmats)
        n_gleboko = int(gl.sum())
    n_deck = 0
    col_coarse = WF is not F and not zones         # (for the report: decks are appended below)
    if water and water.bridges:                    # decks: walkable wood; the bed and banks under them are not
        wc = WV[WF].mean(1)
        wmats = np.where(water.under_bridge(wc[:, 0], wc[:, 1], wc[:, 2]), woda.MAT_OBSC, wmats)
        for dv, df in water.bridge_walk():
            WF = np.concatenate([WF, df + len(WV)])
            WV = np.concatenate([WV, dv])
            WN = np.concatenate([WN, np.tile([0.0, 0.0, 1.0], (len(dv), 1))])
            wmats = np.concatenate([wmats, np.full(len(df), woda.MAT_WOOD)])
            n_deck += len(df)
    if PODESTY is not None and len(PODESTY):        # ganki / schody budynków: kolizja na ich wysokości
        dv = PODESTY.reshape(-1, 3)
        df = np.arange(len(dv)).reshape(-1, 3)
        nrm = np.cross(PODESTY[:, 1] - PODESTY[:, 0], PODESTY[:, 2] - PODESTY[:, 0])
        df = np.where((nrm[:, 2] < 0)[:, None], df[:, [0, 2, 1]], df)      # przeciwnie do zegara z góry
        WF = np.concatenate([WF, df + len(WV)])
        WV = np.concatenate([WV, dv])
        WN = np.concatenate([WN, np.tile([0.0, 0.0, 1.0], (len(dv), 1))])
        wmats = np.concatenate([wmats, np.full(len(df), 5)])         # 5 WoodenFloor jak ganki i podłogi w grze (most: 11)
        print(f'podesty budynków (ganki, schody): {len(df)} trójkątów kolizji')
    i17 = None
    if water and water.swamps:                     # bagno z maski (typ 'bagna'): warstwa 17 WaterSurface na lustrze, jak
        for sv, sf in water.surface_walk():        # w gl25 nad całą taflą (plusk, kamera; na niej rośnie trawa wodna)
            i17 = len(WV) if i17 is None else i17
            WF = np.concatenate([WF, sf + len(WV)])
            WV = np.concatenate([WV, sv])
            WN = np.concatenate([WN, np.tile([0.0, 0.0, 1.0], (len(sv), 1))])
            wmats = np.concatenate([wmats, np.full(len(sf), woda.MAT_SURFACE)])
            print(f'lustro bagna: {len(sf)} trójkątów kolizji 17 WaterSurface')
    wpx = wm_px()
    WUV0 = np.stack([lm_uv(WV[:, 0], -HALF, 2 * HALF, wpx), lm_uv(WV[:, 1], -HALF, 2 * HALF, wpx)], -1)
    # second UV set = where the grass map (.vgm) is read: the map seen from above, v up = north
    WUV1 = (WV[:, :2] + HALF) / (2 * HALF)
    import trawa
    if trawa_layers() and trawa.ma_lustro(TRAWA):  # .vgm z dwiema połówkami: teren | lustro bagna (jak atlas gl25)
        WUV1[:, 0] *= 0.5
        if i17 is not None:
            WUV1[i17:, 0] += 0.5
    walk = Mesh('walkmesh', WV, WN, WUV0, WUV1, WF, wmats, lightmap=WM)
    wmeshes = water.meshes(Mesh) if water else []
    baza = BAZA or next(b for b, k in SZKIELETY if k >= len(meshes) + len(wmeshes))
    data, info = mdb_transplant.transplant(TILESET, walk, meshes + wmeshes, base=baza, day_night=DAY_NIGHT)
    print(f'szkielet {info["base"]}: {info["hosts"]} węzłów z naszym terenem, {info["hidden"]} wygaszonych, '
          f'światła wyłączone {info["lights"]}, nazwa podmieniona {info["renamed"]}x')
    trees = []
    drz = list(DRZEWA or []) + list(DRZEWA_MALOWANE or [])
    if drz:                                        # SpeedTree trees placed / painted in Blender (add-on section 5)
        import drzewa
        import drogi
        known = [(str(s).lower(), x, y, yaw) for s, x, y, yaw in drz
                 if drzewa.res().has(str(s).lower(), 2079) and abs(x) < HALF and abs(y) < HALF]
        # stand on what is drawn (the decimated terrain; behind the fence the simplified one): the lowest point
        # under the trunk / the bush's foot, so on a slope nothing hangs in the air
        surf = drogi._Surface(V, F)

        def zf(xs, ys):
            z = surf.z(xs, ys)
            bad = ~np.isfinite(z)
            z[bad] = [hsample(a, b) for a, b in zip(xs[bad], ys[bad])]
            return z
        Z = drzewa.ground_z_many(zf, [t[1] for t in known], [t[2] for t in known], [t[0] for t in known])
        trees = [(s, np.array([x + OFFSET[0], y + OFFSET[1], float(z)]), math.radians(yaw))
                 for (s, x, y, yaw), z in zip(known, Z)]
        data, _, _ = drzewa.apply_model(data, [], trees)
    files = {f'{TILESET}.mdb': data, f'{TILESET}.set': make_set(), f'{TILESET}.oct': make_oct(WV, WF)}
    if trawa_layers():
        import trawa
        files[f'{TILESET}.vgm'] = trawa.vgm(TRAWA, droga=pod_droga)
    elif os.path.exists(os.path.join(out, f'{TILESET}.vgm')):
        os.remove(os.path.join(out, f'{TILESET}.vgm'))

    if roads:
        files.update(roads.textures())
    files.update(gfiles)
    files.update(optex)
    # ---- navigation
    deep = water.depth_at(Vall[:, 0], Vall[:, 1], Vall[:, 2]) > water.walk_depth if water else None
    spikes = np.zeros(n * n, bool)
    if BLOKADY_TWARDE:                             # buildings / walls (placeables): fine nav around, hole under them
        twarde = hard_mask(n)
        spikes |= twarde
        print(f'twarde obrysy: {len(BLOKADY_TWARDE)}, {int(twarde.sum())} punktów siatki z drobną nawigacją '
              f'(dziura = dokładnie obrys, wycinana w gotowej nawigacji)')
    if zones:                                      # zone edge: fine nav up to the closed points next to the open ones
        spikes |= (~zopen & (zdist <= 1.5 * STEP)).ravel()
    nav_err = rtin.rtin_errors(H + 1000.0 * spikes.reshape(n, n)) if spikes.any() else err  # spikes = finest tris
    Vnav = Vall
    if water and water.bridges:                    # the navigation takes a deck for ground: grid points under it
        bm, bz = water.bridge_nav(Vall[:, 0], Vall[:, 1])      # lie at the deck height and are not 'deep'
        Vnav = Vall.copy()
        Vnav[bm, 2] = bz[bm]
        deep = deep & ~bm
        from scipy import ndimage                  # finest triangles on and around the deck: coarse ones reach
        spikes = spikes | ndimage.binary_dilation(bm.reshape(n, n), iterations=2).ravel()   # off it and are dropped
        nav_err = rtin.rtin_errors(Vnav[:, 2].reshape(n, n) + 1000.0 * spikes.reshape(n, n))
    if PODESTY is not None and len(PODESTY):        # nawigacja po ganku na jego wysokości (jak po pomoście)
        pm, pz = podesty_nav(Vall[:, 0], Vall[:, 1])
        if pm.any():
            if Vnav is Vall:
                Vnav = Vall.copy()
            Vnav[pm, 2] = np.maximum(Vnav[pm, 2], pz[pm])
            from scipy import ndimage
            spikes = spikes | ndimage.binary_dilation(pm.reshape(n, n), iterations=1).ravel()
            nav_err = rtin.rtin_errors(Vnav[:, 2].reshape(n, n) + 1000.0 * spikes.reshape(n, n))
            print(f'podesty: {int(pm.sum())} punktów nawigacji podniesionych')
    nav_v, nav_f, room, dropped = build_nav(Vnav, nav_err, n, deep, zopen.ravel() if zones else None)
    files[f'{TILESET}.wob'] = make_wob(nav_v, nav_f, room, WV, WF, wmats)
    if BLOKADY_TWARDE:                             # hole EXACTLY in the outline (budynki_gry.nav_obrys), not every 1 m
        import drzewa                              # triangle touching it: that left ~1 m of invisible wall around
        polys = [(None, np.asarray(P, np.float64) + OFFSET[:2],         # houses / fences (game 2026-11-03)
                  float(hsample(*np.asarray(P, np.float64).mean(0)))) for P in BLOKADY_TWARDE]
        files[f'{TILESET}.wob'], notes = drzewa.apply_nav(files[f'{TILESET}.wob'], [], [], polys)
        print(notes[1])
    if trees:                                      # trees have no collision: a hole in the navigation stops Geralt
        files[f'{TILESET}.wob'], tree_notes = drzewa.apply_nav(files[f'{TILESET}.wob'], [],
                                                               [(p, drzewa.trunk_radius(s)) for s, p, _ in trees
                                                                if drzewa.trunk_radius(s) > 0])
    if BLOKADY_OKRAGLE:
        import drzewa
        files[f'{TILESET}.wob'], notes = drzewa.apply_nav(
            files[f'{TILESET}.wob'], [],
            [(np.array([x + OFFSET[0], y + OFFSET[1], float(hsample(x, y))]), r, 32) for x, y, r in BLOKADY_OKRAGLE])
        print(f'okrągłe blokady: {notes[0].split("wycięte pod nowymi ")[-1]}')

    # ---- lightmaps: one bake over the whole map, cut into tiles; walkmesh = the same bake resampled
    shades = {}
    wcoords = np.linspace(-HALF, HALF, wpx)
    if water:
        BX, BY = np.meshgrid(coords, coords)
        _DARK = 1 - 0.3 * np.clip(water.depth_at(BX, BY, hsample(BX, BY)) / 1.5, 0, 1)
        from w1res import ResIndex
        if not water.empty:                        # one depth texture per stream / river / lake / pond
            files.update(water.depth_files(ResIndex().get('river_alpha', 2033)[:128]))
    for key in SUNS:
        img = bake(coords, H, key)
        shades[key] = img
        if water and water.swamps:                 # the swamps' own lightmaps: the map's bake under their boxes
            files.update(water.swamp_lightmaps(key, img, coords, dds_dxt1))
        for (ty, tx), lm in lm_names.items():
            a, b = ty * (px - 1), tx * (px - 1)
            files[f'{lm}!{key}.dds'] = dds_dxt1(img[a:a + px, b:b + px])
        files[f'{WM}!{key}.dds'] = dds_rgb24(resample(img, coords, wcoords))
    for name, d in files.items():
        with open(os.path.join(out, name), 'wb') as fh:
            fh.write(d)
    try:
        from PIL import Image
        prev = np.concatenate([resample(shades[k], coords, np.linspace(-HALF, HALF, 512)) for k in 'rpwn'], 1)
        Image.fromarray(prev.astype(np.uint8)[::-1]).save(os.path.join(out, f'{TILESET}_podglad.png'))
    except ImportError:
        pass

    w = wobmod.Wob(files[f'{TILESET}.wob'])
    ent = hsample(ENTRY[0], ENTRY[1])
    import json
    with open(os.path.join(out, f'{TILESET}_info.json'), 'w') as fh:     # read by add_obszar.py
        json.dump({'entry': [ENTRY[0] + OFFSET[0], ENTRY[1] + OFFSET[1], round(float(ent), 3)],
                   'tileset': TILESET, 'half': HALF, 'step': STEP}, fh)
    full = 2 * (n - 1) ** 2
    print(f'model {TILESET}: {len(meshes)} węzłów terenu, {len(V)} wierzchołków, {len(F)} trójkątów '
          f'(siatka 1 m: {full}, {full / len(F):.1f}x mniej), skała {int(rock.sum())}, '
          f'wysokość {H.min():.1f}..{H.max():.1f} m, mdb {len(data) / 2**20:.1f} MB')
    print(f'kolizja (walkmesh): {len(WF)} trójkątów' + (f' (COL_ERR {COL_ERR} m)' if col_coarse else ''))
    if zones:
        print(f'strefy: otwarte {100 * zopen.mean():.0f}% mapy' + (', tylko przy drogach (pas %.0f m)' % float(
              zones.get('pas', 15.0)) if zones.get('tylko_drogi') else '') + f', zamknięte {len(zones.get("zamkniete") or [])}'
              f', otwarte dodatkowo {len(zones.get("otwarte") or [])}; teren za płotem uproszczony do {zblad:.1f} m; '
              + ('walkmesh na całej mapie (trawa rośnie wszędzie)' if zreach is None else
                 f'walkmesh (i trawa) do {zreach:.0f} m za płotem'))
    if len(WF) > strefy.LIMIT_GRY:
        print(f'UWAGA: walkmesh {len(WF)} > {strefy.LIMIT_GRY} trójkątów — zwykła gra (bez łatki patch_aabb) wywróci się '
              f'przy wczytywaniu; zamknij część mapy (panel „Strefy”)')
    if roads:
        print(f'drogi: {len(roads.roads)} ({", ".join(r["typ"] for r in roads.roads)}), {len(rmeshes)} węzłów pasów, '
              f'{sum(len(m.faces) for m in rmeshes)} trójkątów, ziemia pod stopami na {int((wmats == drogi.MAT_DIRT).sum())} '
              f'trójkątach kolizji')
    if ground:
        cat = ground.cat
        print(f'podłoże: ' + (', '.join(cat.get(l['tekstura'], {}).get('nazwa', l['tekstura']) for l in ground.layers) or '-')
              + f'; drogi z punktów: {len(ground.drogi)}'
              + f'; {len(gmeshes)} kawałków nakładki po {ground.info["kawalek"]:.0f} m '
              f'({ground.info["px"]} px, {ground.info["cm"]:.1f} cm na piksel), {sum(len(m.faces) for m in gmeshes)} trójkątów, '
              f'{sum(len(d) for d in gfiles.values()) / 2**20:.1f} MB tekstur')
    if water:
        for sw in water.swamps:
            print(f'bagno {sw.name}: {sw.info}; tafla: 1 węzeł swamp_rtref (materiał gry woda_bagno), '
                  f'własna lightmapa {woda.SWAMP_LM_MASKA if sw.maska else woda.SWAMP_LM} px, '
                  f'dno {sw.bed_tex if sw.maska else woda.SWAMP_BED}, pod stopami 12 Swamp / 6 głębiej; '
                  f'błoto na {int(bagno_f.sum())} trójkątach terenu, kolizja 12: {int((wmats == woda.MAT_SWAMP).sum())}')
    if water:
        print(f'bród: woda głębsza niż {water.walk_depth:.2f} m nie do chodzenia ({n_gleboko} trójkątów kolizji, '
              f'materiał 2); kolor wody {water.color}' if not water.empty else
              f'bród: woda głębsza niż {water.walk_depth:.2f} m nie do chodzenia ({n_gleboko} trójkątów kolizji)')
    if water and not water.empty:
        print(f'woda: rzeki i strumienie {len(water.cieki)}, zbiorniki {len(water.zbiorniki)}; dno {int(under.sum())} '
              f'trójkątów (głębokie {int(deep_bed.sum())}), brzeg: {water.shore_tex or "bez pasa"}')
        for line in water.raport():
            print('  ' + line)
        wobj = water.objects()                     # waterfall effects + sounds: woda_obiekty.py puts them in the module
        opath = os.path.join(out, f'{TILESET}_woda_obiekty.json')
        if wobj['placeables'] or wobj['sounds']:
            with open(opath, 'w', encoding='utf-8') as fh:
                json.dump(wobj, fh, ensure_ascii=False, indent=1)
        elif os.path.exists(opath):
            os.remove(opath)
        for fl in water.falls:
            print('wodospad: ' + fl['opis'])
        for br in water.bridges:
            print(f'most: ({br["B"][0]:.1f}, {br["B"][1]:.1f}) pomost {br["L"]:.1f} x {br["W"]:.1f} m, końce na '
                  f'{br["z0"]:.2f} / {br["z1"]:.2f} m, {n_deck} trójkątów pomostu w kolizji (drewno), dno pod '
                  f'pomostem nie do chodzenia, drogi po podziale: {len(drogi_cfg)}')
    if trees:
        print(f'drzewa: {len(trees)} ({len(drz) - len(trees)} pominięte: nieznany gatunek albo poza mapą); '
              + '; '.join(tree_notes))
    if trawa_layers():
        import trawa
        cat = trawa.catalog()
        print('trawa: ' + ', '.join(f"{l['zestaw']} ({cat.get(l['zestaw'], {}).get('opis', '?')})" for l in trawa_layers())
              + f' - mapa gęstości {TILESET}.vgm')
    print(f'nawigacja: {len(w.nav_f)} trójkątów, {len(w.rooms)} pokoi (limit 1024), '
          f'{sum(len(r.conns) for r in w.rooms)} połączeń, odrzucone wysepki {dropped}')
    nlm = sum(1 for k in files if k.endswith('.dds'))
    mb = sum(len(d) for k, d in files.items() if k.endswith('.dds')) / 2**20
    print(f'lightmapy: {tiles}x{tiles} kafli po {px} px ({LM_DENSITY} px/m) + walkmesh {wpx} px, {nlm} plików, {mb:.1f} MB')
    print(f'wejście (świat): {ENTRY[0] + 1500:.2f} {ENTRY[1] + 1500:.2f} {float(ent):.2f}; czas {time.time() - t0:.0f} s')
    print('zapisano w', out)

if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    args = sys.argv[1:]
    heights = None
    cfg_name = None
    if '--config' in args:                        # nowa_mapa.py --config zt_isl  (mapy\zt_isl.json)
        k = args.index('--config')
        cfg_name = args[k + 1]
        load_config(cfg_name)
        del args[k:k + 2]
    if '--heights' in args:                       # nowa_mapa.py [out] --heights <file.npy>
        k = args.index('--heights')
        heights = np.load(args[k + 1])
        del args[k:k + 2]
    out_dir = args[0] if args else os.path.join(here, '_obszary', TILESET)
    saved = os.path.join(out_dir, f'{TILESET}_wysokosci.npy')
    if heights is None and os.path.exists(saved):  # rebuild without --heights keeps the area's terrain (was: test hills)
        heights = np.load(saved)
        print('wysokości z', saved)
    main(out_dir, heights)
    if cfg_name and os.path.abspath(out_dir) == os.path.abspath(os.path.join(here, '_obszary', TILESET)):
        import mapa_obszaru                       # area map + minimap (player marker), add_obszar.py embeds it
        mapa_obszaru.build(cfg_name)
        print('mapa obszaru: _obszary\\%s\\mapa' % TILESET)
