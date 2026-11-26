r"""Drawings on the area map (M key) of a map built in Blender (2026-11-01): water, roads, trees and buildings of the
map's config, drawn like the official maps (mapgl09 Outskirts, mapl08_mod_0 Kaer Morhen valley ...).

The official maps are drawn on the same parchment as the fog textures, so a drawing cuts out cleanly as a stamp:
  R = map / local parchment (per channel; > 1 where the drawing is lighter, like the crowns of trees),
  A = silhouette of the drawing (inked outline, holes filled).
A stamp is laid on our map as  out = out (1 - A) + base R A  (base = our parchment with the relief), so it covers
what is behind it (trees further north, the road edge) like on the originals. Stamps are cut from the game's
textures00.bif at run time (STEMPLE: texture + box in display pixels, row 0 = top of the map) — nothing is copied.
  water      mask = Woda.level() of the config WODA (stream + lake): pale blue, darker in the middle, broken horizontal
             hatching, light rim and three brown bank lines (mapl08_mod_0)
  roads      DROGI (Catmull-Rom like drogi.py): lighter band with a dark brown line along both edges (mapgl09)
  trees      DRZEWA + DRZEWA_MALOWANE, shape from drzewa.family(): thinned to one drawing per DRZEWA_ODSTEP px
             (thousands of painted trees -> a forest of drawings), none on roads or water
  buildings  OBIEKTY with outlines (nowa_mapa.obrysy_obiektow): one house drawing per building, scaled to the
             footprint (0.6-1.5 x: a bigger stamp gets blurry)
Trees and buildings are drawn together from the top of the map down, so the nearer ones overlap the farther ones.

Minimap (rysuj_mini, like minigl24_1 / minil08_mod_0): seen from above in colour - rye fields (TRAWA layers of
ZYTO) golden with furrows, roads pale gravel, water turquoise with a light shore, every tree a shaded crown, every
building its footprint as a slate roof; outside the walkable land all of it greyed like the official minimaps."""
import math, os
import numpy as np
from PIL import Image

STEMPLE = {   # kind: [(official map, box x0 y0 x1 y1 in display px, ink threshold)], thresholds checked one by one
    'lisciaste': [('mapgl24_1', (882, 323, 940, 413), 0.65), ('mapgl24_1', (919, 520, 977, 607), 0.7),
                  ('mapgl24_1', (923, 708, 980, 800), 0.65), ('mapgl24_1', (245, 653, 313, 735), 0.7)],
    'iglaste': [('mapl08_mod_0', (334, 330, 352, 378), 0.75), ('mapl08_mod_0', (378, 404, 396, 450), 0.75),
                ('mapl08_mod_0', (419, 380, 436, 425), 0.75)],
    'krzak': [('mapgl24_1', (117, 653, 163, 679), 0.7), ('mapgl24_1', (872, 898, 917, 923), 0.7)],
    'dom': [('mapgl09', (590, 469, 632, 503), 0.75), ('mapgl09', (645, 464, 685, 497), 0.7),
            ('mapgl09', (595, 530, 637, 565), 0.8), ('mapgl09', (612, 567, 652, 598), 0.7),
            ('mapgl09', (389, 437, 431, 471), 0.7)],
}
SKALA = {'lisciaste': 0.36, 'iglaste': 0.62, 'krzak': 0.4, 'dom': 1.0}   # stamp size on our map (x the original)
DRZEWA_ODSTEP = 9.0                # px: at most one tree drawing per this distance
DOM_M2 = 120.0                     # footprint (m^2) drawn at the stamp's own size; others scaled by sqrt(area)
INK = np.array([92.0, 62.0, 34.0])
DROGA = np.array([246.0, 224.0, 186.0])
WODA_JASNA, WODA_CIEMNA, WODA_KRESKA = (np.array([150.0, 205.0, 218.0]), np.array([70.0, 150.0, 190.0]),
                                        np.array([40.0, 80.0, 95.0]))
BRZEG = np.array([150.0, 95.0, 45.0])

PAPIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_obszary', 'mapy_z_gry', 'papier.npy')
KOMPAS = ('mapgl09', (862, 168), 104)          # compass rose: map, centre (display px), radius with the letters

_cache = {}
_maski = {}                        # water / road masks of the last rysuj() for rysuj_mini() (the water one is slow)
ZYTO = ('trawa_set08', 'trawa_set09', 'trawa_set13')        # rye fields on the minimap
M_DROGA, M_ZYTO = np.array([196.0, 186.0, 156.0]), np.array([176.0, 156.0, 82.0])
M_WODA, M_WODA_BRZEG = np.array([70.0, 165.0, 190.0]), np.array([170.0, 222.0, 228.0])
M_KORONA = {'lisciaste': (np.array([62.0, 96.0, 38.0]), 3.5), 'iglaste': (np.array([38.0, 70.0, 40.0]), 2.6),
            'krzak': (np.array([80.0, 110.0, 46.0]), 1.4)}   # crown colour, radius (m)
M_DACH = np.array([84.0, 92.0, 118.0])
M_PLOT, M_SKALA = np.array([96.0, 70.0, 44.0]), np.array([128.0, 124.0, 116.0])


def rodzaj_obiektu(o):
    """'dom' / 'plot' / 'skala' / None: na mapach dom tylko dla budynków (uwagi testerów 2026-11-23: płoty, palisady
    i skały były rysowane jak domy)"""
    k, sz = str(o.get('kreator') or ''), str(o.get('szablon') or '').lower()
    if k == 'detal_bagna' or sz.startswith('zb_bk'):
        return None                                    # konary, kłody, pnie bagien (gl25: nie ma ich na mapie)
    if k.startswith('linia') or sz.startswith(('zb_og', 'zb_br')):
        return 'plot'
    if k == 'skala' or sz.startswith('ob_caverock') or 'rock' in sz:
        return 'skala'
    if k == 'bud' or sz.startswith('zb_'):
        return 'dom'
    return None


def obiekty_rodzaju(obiekty, rodzaj):
    return [o for o in obiekty or [] if rodzaj_obiektu(o) == rodzaj]


def _maska_obrysow(obiekty, s, C0, N, k=4):
    """obrysy obiektów (nowa_mapa.obrysy_obiektow) -> maska N x N 0..1 (rysowana k razy gęściej)"""
    from nowa_mapa import obrysy_obiektow
    from PIL import ImageDraw
    img = Image.new('L', (N * k, N * k), 0)
    dr = ImageDraw.Draw(img)
    n = 0
    for poly in obrysy_obiektow(obiekty):
        pts = [((x / s + C0 + 0.5) * k, (C0 - y / s + 0.5) * k) for x, y in poly]
        if len(pts) >= 3:
            dr.polygon(pts, fill=255)
            n += 1
    if not n:
        return None, 0
    return np.asarray(img.resize((N, N), Image.BILINEAR), np.float64) / 255, n


def papier(ri):
    """clean parchment of the official maps, RGBA float (display rows): per-pixel median of the 29 overworld maps
    (each drawing sits elsewhere, so the median keeps only the paper, frame, grid and scale bar) + the compass rose of
    KOMPAS laid on it as ink. The fog texture used before carries the hatching of unexplored land (dense horizontal
    lines). Cached in PAPIER."""
    if os.path.exists(PAPIER):
        return np.load(PAPIER).astype(np.float64)
    import dds_zapis
    from scipy import ndimage
    names = sorted(n for (n, t) in ri.idx if t == 2033 and n.startswith(('mapgl', 'mapl08')))
    med = np.median(np.stack([np.flipud(dds_zapis.read_rgba(ri.get(n, 2033))).astype(np.float32) for n in names]), 0)
    name, (cx, cy), rad = KOMPAS
    src = _tex(ri, name)
    ink = src / np.stack([ndimage.gaussian_filter(src[..., c], 12) for c in range(3)], -1)
    yy, xx = np.mgrid[:med.shape[0], :med.shape[1]]
    m = np.clip((rad - np.hypot(xx - cx, yy - cy)) / 10, 0, 1)[..., None]
    med[..., :3] = np.clip(med[..., :3] * ink ** m, 0, 255)
    os.makedirs(os.path.dirname(PAPIER), exist_ok=True)
    np.save(PAPIER, med.astype(np.float32))
    return med.astype(np.float64)


def _tex(ri, name):
    if name not in _cache:
        import dds_zapis
        _cache[name] = np.flipud(dds_zapis.read_rgba(ri.get(name, 2033))).astype(np.float64)[..., :3]
    return _cache[name]


def stempel(ri, name, box, thr):
    """-> (R (h, w, 3), A (h, w)) of the drawing in box of the official map `name`: the silhouette is the dark ink
    (luminance below thr x the local parchment) closed and filled, its biggest piece (bits of neighbours dropped)"""
    key = (name, box, thr)
    if key not in _cache:
        from scipy import ndimage
        x0, y0, x1, y1 = box
        M = _tex(ri, name)
        around = M[max(0, y0 - 40):y1 + 40, max(0, x0 - 40):x1 + 40].reshape(-1, 3)
        R = M[y0:y1, x0:x1] / np.median(around, 0)
        dark = (R * [0.3, 0.59, 0.11]).sum(-1) < thr
        m = ndimage.binary_closing(np.pad(dark, 3), iterations=2)[3:-3, 3:-3]
        m = ndimage.binary_opening(ndimage.binary_fill_holes(m), iterations=2)   # drops thin smudges of wash
        lab, k = ndimage.label(m)
        if k > 1:
            m = lab == 1 + int(np.argmax(ndimage.sum(m, lab, range(1, k + 1))))
        A = ndimage.gaussian_filter(ndimage.binary_fill_holes(m).astype(np.float64), 0.5)
        _cache[key] = (R, A)
    return _cache[key]


def _resized(R, A, k):
    h, w = A.shape
    W, H = max(3, round(w * k)), max(3, round(h * k))
    r = np.stack([np.asarray(Image.fromarray(np.float32(R[..., c])).resize((W, H), Image.BILINEAR)) for c in range(3)], -1)
    a = np.asarray(Image.fromarray(np.float32(A)).resize((W, H), Image.BILINEAR))
    return r.astype(np.float64), np.clip(a, 0, 1).astype(np.float64)


def _put(out, base, R, A, cx, by):
    """stamp with its bottom centre at pixel (cx, by)"""
    h, w = A.shape
    x0, y0 = int(round(cx - w / 2)), int(round(by - h))
    xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0 + w, out.shape[1]), min(y0 + h, out.shape[0])
    if xa >= xb or ya >= yb:
        return
    r, a = R[ya - y0:yb - y0, xa - x0:xb - x0], A[ya - y0:yb - y0, xa - x0:xb - x0, None]
    sl = out[ya:yb, xa:xb]
    sl[:] = sl * (1 - a) + base[ya:yb, xa:xb] * r * a


def _blur(m, sigma):
    from scipy import ndimage
    return ndimage.gaussian_filter(m.astype(np.float64), sigma)


def _lines(dist, at, width=0.8):
    """soft line at distance `at` (px) of a distance field"""
    return np.clip(1 - np.abs(dist - at) / width, 0, 1)


def _road_mask(drogi_cfg, half, s, N, C0):
    """-> (band 0..1 of all roads, distance outside the band in px)"""
    import drogi
    from PIL import ImageDraw
    k = 4                                          # drawn 4x larger, then reduced: smooth edges
    img = Image.new('L', (N * k, N * k), 0)
    dr = ImageDraw.Draw(img)
    for r in drogi.load(drogi_cfg, half):
        if len(r['pkt']) < 2:
            continue
        P = drogi._catmull(r['pkt'], 1.0)
        P = P[(np.abs(P[:, 0]) <= half) & (np.abs(P[:, 1]) <= half)]
        if len(P) < 2:
            continue
        wpx = max(r['szer'] / s, 4.0 if r.get('typ') == 'sciezka' else 6.0)   # thin roads still readable
        pts = [((x / s + C0 + 0.5) * k, (C0 - y / s + 0.5) * k) for x, y in P]
        dr.line(pts, fill=255, width=int(round(wpx * k)), joint='curve')
        for x, y in (pts[0], pts[-1]):
            rr = wpx * k / 2
            dr.ellipse((x - rr, y - rr, x + rr, y + rr), fill=255)
    band = np.asarray(img.resize((N, N), Image.BILINEAR), np.float64) / 255
    from scipy import ndimage
    dist = ndimage.distance_transform_edt(band < 0.5)
    return band, dist


def _water_mask(woda_cfg, ts, half, s, N, hsample):
    """water 0..1 (display rows) and the distance to the shore inside / outside (px)"""
    import woda
    from scipy import ndimage
    w = woda.Woda(woda_cfg, ts, half, hsample)
    n = N // 2
    u = (np.arange(n) + 0.5) * 2 - N / 2           # pixel centres of a half-resolution grid
    X, Y = np.meshgrid(u * s, -u * s)
    lv = ~np.isnan(w.level(X, Y))
    m = np.asarray(Image.fromarray(np.uint8(lv) * 255).resize((N, N), Image.BILINEAR), np.float64) / 255
    wet = m > 0.5
    return m, ndimage.distance_transform_edt(wet), ndimage.distance_transform_edt(~wet)


def _thin(points, spacing, seed=7):
    """greedy thinning: keep a point only if no kept one is closer than spacing (px)"""
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(points))
    cell = {}
    keep = []
    for i in order:
        x, y = points[i][:2]
        cx, cy = int(x // spacing), int(y // spacing)
        ok = True
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in cell.get((cx + dx, cy + dy), ()):
                    if (points[j][0] - x) ** 2 + (points[j][1] - y) ** 2 < spacing * spacing:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                break
        if ok:
            cell.setdefault((cx, cy), []).append(i)
            keep.append(i)
    return keep


def _buildings(obiekty, s, C0):
    """[(cx px, cy px, footprint m^2)] of the objects with outlines (centre of the outlines' box)"""
    from nowa_mapa import obrysy_obiektow
    out = []
    groups = {}                                    # one building = its pieces placed at the same spot
    for o in obiekty or []:
        groups.setdefault(tuple(round(float(v) * 2) for v in o['pos'][:2]), []).append(o)
    for g in groups.values():
        polys = obrysy_obiektow(g)
        if not polys:
            continue
        P = np.concatenate([np.array(p) for p in polys])
        area = sum(abs(float(np.dot(q[:, 0], np.roll(q[:, 1], -1)) - np.dot(q[:, 1], np.roll(q[:, 0], -1)))) / 2
                   for q in map(np.array, polys))      # shoelace
        x0, y0 = P.min(0)
        x1, y1 = P.max(0)
        out.append(((x0 + x1) / 2 / s + C0, C0 - (y0 + y1) / 2 / s, max(area, 1.0)))
    return out


def rysuj(rgb, ri, cfg, ts, half, s, N, C0, hsample):
    """draws the features of cfg on rgb (N x N x 3 float, display rows) in place; -> list of notes"""
    import drzewa
    notes = []
    base = rgb.copy()
    rng = np.random.default_rng(11)
    blocked = np.zeros((N, N), bool)
    if cfg.get('WODA'):
        if 'woda' not in _maski:                         # mapa_obszaru.render computes it first (water = not grey)
            _maski['woda'] = _water_mask(cfg['WODA'], ts, half, s, N, hsample)
        m, din, dout = _maski['woda']
        deep = np.clip(din / 18.0, 0, 1)[..., None]
        col = WODA_JASNA * (1 - deep) + WODA_CIEMNA * deep
        ys = np.arange(N)[:, None]
        noise = _blur(rng.random((N, N)), 1.5)
        hatch = ((ys % 4) == 0) & (noise > 0.47) & (din > 2.5)
        col = np.where(hatch[..., None], col * 0.55 + WODA_KRESKA * 0.45, col)
        col = np.where((din <= 1.8)[..., None], np.array([185.0, 228.0, 236.0]), col)      # light rim at the shore
        wet = m[..., None]
        rgb[:] = rgb * (1 - wet) + col * wet
        for at, k in ((1.0, 0.9), (3.4, 0.7), (5.8, 0.45)):                                # bank lines
            l = (_lines(dout, at) * k)[..., None]
            rgb[:] = rgb * (1 - l) + BRZEG * l
        blocked |= dout < 4
        notes.append('woda')
    if cfg.get('DROGI'):
        band, dist = _maski['drogi'] = _road_mask(cfg['DROGI'], half, s, N, C0)
        b = band[..., None]
        rgb[:] = rgb * (1 - b) + (base * 0.45 + DROGA * 0.55) * b                     # pale band on the paper
        edge = (np.where(dist > 0, _lines(dist, 1.0, 1.0), 0) * 0.75)[..., None]       # just outside the band
        rgb[:] = rgb * (1 - edge) + INK * edge
        base = rgb.copy()                          # stamps cover the road edge with the road under them
        blocked |= dist < 1.5
        notes.append(f'drogi {len(cfg["DROGI"])}')
    items = []                                     # (anchor y, cx, kind, scale, stamp index): trees at the trunk foot,
                                                   # houses at the centre of the outline
    trees = list(cfg.get('DRZEWA') or []) + list(cfg.get('DRZEWA_MALOWANE') or [])
    if trees:
        pts = [(x / s + C0, C0 - y / s, str(spt)) for spt, x, y, *_ in trees if abs(x) < half and abs(y) < half]
        pts = [p for p in pts if not blocked[min(N - 1, max(0, int(p[1]))), min(N - 1, max(0, int(p[0])))]]
        keep = _thin(pts, DRZEWA_ODSTEP)
        for i in keep:
            x, y, spt = pts[i]
            kind = drzewa.family(spt)[2]
            kind = kind if kind in STEMPLE else 'lisciaste'
            items.append((y, x, kind, SKALA[kind] * rng.uniform(0.85, 1.1), int(rng.integers(len(STEMPLE[kind])))))
        notes.append(f'drzewa {len(keep)} z {len(trees)}')
    plot, n_plot = _maska_obrysow(obiekty_rodzaju(cfg.get('OBIEKTY'), 'plot'), s, C0, N)
    if plot is not None:                           # płoty i palisady: cienka kreska tuszem, jak ogrodzenia na mapgl24
        a = np.clip(plot * 1.6, 0, 1)[..., None]
        rgb[:] = rgb * (1 - a) + INK * a
        notes.append(f'płoty {n_plot}')
    skaly, n_sk = _maska_obrysow(obiekty_rodzaju(cfg.get('OBIEKTY'), 'skala'), s, C0, N)
    if skaly is not None:
        a = np.clip(skaly, 0, 1)[..., None] * 0.7
        rgb[:] = rgb * (1 - a) + (base * 0.6 + INK * 0.25) * a
        notes.append(f'skały {n_sk}')
    bud = _buildings(obiekty_rodzaju(cfg.get('OBIEKTY'), 'dom'), s, C0)
    for cx, cy, area in bud:
        items.append((cy, cx, 'dom', float(np.clip(math.sqrt(area / DOM_M2), 0.6, 1.5)),
                      int(rng.integers(len(STEMPLE['dom'])))))
    if bud:
        notes.append(f'budynki {len(bud)}')
    sized = {}
    for y, cx, kind, k, j in sorted(items, key=lambda t: t[0]):
        key = (kind, j, round(k, 2))
        if key not in sized:
            sized[key] = _resized(*stempel(ri, *STEMPLE[kind][j]), k)
        R, A = sized[key]
        _put(rgb, base, R, A, cx, y + A.shape[0] * (0.5 if kind == 'dom' else 0.1))
    return notes


def _korona(r):
    """crown seen from above, radius r px: (shade 0.55..1.25 lit from the north-west, alpha with a soft rim)"""
    n = int(math.ceil(r)) + 2
    y, x = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float64)
    d = np.hypot(x, y) / max(r, 0.5)
    a = np.clip((1.0 - d) * r * 0.8 + 0.5, 0, 1)
    z = np.sqrt(np.clip(1 - d * d, 0, 1))
    shade = 0.55 + 0.7 * np.clip((-x - y) / max(r, 0.5) * 0.33 + z * 0.6, 0, 1)
    return shade, a


def _korona_kepy(r, rng):
    """crown seen from above like on the official minimaps: a clump of 5-9 leafy lobes, each lit from the north-west,
    ragged rim and leaf-scale noise -> (shade, alpha)"""
    from scipy import ndimage
    n = int(math.ceil(r * 1.25)) + 2
    y, x = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float64)
    shade = np.zeros_like(x)
    alpha = np.zeros_like(x)
    k = int(rng.integers(5, 10))
    lobes = [(0.0, 0.0, r * 0.7)] + [(math.cos(a) * r * d, math.sin(a) * r * d, r * rng.uniform(0.38, 0.55))
                                      for a, d in zip(rng.uniform(0, 2 * math.pi, k), rng.uniform(0.3, 0.62, k))]
    for cx, cy, rl in sorted(lobes, key=lambda l: l[0] + l[1]):     # south-east lobes first, north-west on top
        d = np.hypot(x - cx, y - cy) / max(rl, 0.5)
        a = np.clip((1.0 - d) * rl * 0.9 + 0.5, 0, 1)
        z = np.sqrt(np.clip(1 - d * d, 0, 1))
        sh = 0.45 + 0.75 * np.clip((-(x - cx) - (y - cy)) / max(rl, 0.5) * 0.35 + z * 0.55, 0, 1)
        shade = shade * (1 - a) + sh * a
        alpha = np.maximum(alpha, a)
    leaf = ndimage.gaussian_filter(rng.random(x.shape), 0.6)
    shade *= 0.75 + 0.5 * (leaf - leaf.mean()) / max(leaf.std(), 1e-6) * 0.25 + 0.25
    return shade, alpha


def rysuj_mini(col, cfg, ts, half, s, N, C0, X, Y, walk, hsample, eks, warstwy=None, zajete=None):
    """draws the features of cfg on the minimap colour col (N x N x 3 float, display rows) in place; walk 0..1 =
    walkable land (everything else is greyed at the end, like the official minimaps); -> list of notes.
    warstwy: None = all, else a subset of {'zyto', 'drogi', 'woda', 'ploty', 'skaly', 'dachy', 'drzewa'}
    (minimapa_z_gory.py draws roads, fences and roofs from the real textures/models itself); zajete = (N, N) bool
    where no tree crown may be drawn (buildings of the top-down view)"""
    jest = (lambda k: True) if warstwy is None else (lambda k: k in warstwy)
    import drzewa
    from scipy import ndimage
    from PIL import ImageDraw
    rng = np.random.default_rng(5)
    noise = (_blur(rng.random((N, N)), 1.0) - 0.5)[..., None]
    inside = (np.abs(X) <= half) & (np.abs(Y) <= half)
    rye = np.zeros((N, N))
    for w in (cfg.get('TRAWA') or {}).get('warstwy', []) if jest('zyto') else []:
        path = os.path.join(eks, w.get('maska', ''))
        if w.get('zestaw') in ZYTO and os.path.isfile(path):
            m = np.asarray(Image.open(path).convert('L'), np.float64) / 255
            n = m.shape[0]
            iy = np.clip(((half - Y) / (2 * half) * n).astype(int), 0, n - 1)      # mask row 0 = north
            ix = np.clip(((X + half) / (2 * half) * n).astype(int), 0, n - 1)
            rye = np.maximum(rye, np.where(inside, m[iy, ix], 0))
    if rye.any():
        rye = np.clip(_blur(rye, 1.0) * 1.6, 0, 1)
        furrow = 0.9 + 0.12 * np.sin((np.arange(N)[:, None] + np.arange(N)[None, :] * 0.35) * 1.4)
        f = rye[..., None]
        col[:] = col * (1 - f) + M_ZYTO * furrow[..., None] * (1 + noise * 0.3) * f
    blocked = np.zeros((N, N), bool) if zajete is None else np.asarray(zajete, bool).copy()
    if cfg.get('DROGI') and jest('drogi'):
        band, dist = _maski.get('drogi') or _road_mask(cfg['DROGI'], half, s, N, C0)
        b = np.clip(band * 1.2, 0, 1)[..., None]
        col[:] = col * (1 - b) + M_DROGA * (1 + noise * 0.35) * b
        e = (np.where(dist > 0, _lines(dist, 0.8, 1.0), 0) * 0.35)[..., None]       # soft dark verge
        col[:] = col * (1 - e * 0.4)
        blocked |= dist < 1.0
    if cfg.get('WODA') and jest('woda'):
        m, din, dout = _maski.get('woda') or _water_mask(cfg['WODA'], ts, half, s, N, hsample)
        deep = np.clip(din / 14.0, 0, 1)[..., None]
        wcol = M_WODA * (1.12 - 0.3 * deep) * (1 + noise * 0.15)
        wcol = np.where((din <= 1.5)[..., None], M_WODA_BRZEG, wcol)
        wet = np.clip(_blur(m, 0.8), 0, 1)[..., None]           # the level grid is 2 px: no stair edge
        col[:] = col * (1 - wet) + wcol * wet
        l = (_lines(dout, 0.8, 1.0) * 0.8)[..., None]
        col[:] = col * (1 - l) + np.array([235.0, 240.0, 225.0]) * l
        blocked |= dout < 2
    n_bud = 0
    if cfg.get('OBIEKTY'):
        for rodzaj, kolor, krycie in (('plot', M_PLOT, 0.9), ('skala', M_SKALA, 0.85)):   # płoty liniami, skały szaro
            if not jest({'plot': 'ploty', 'skala': 'skaly'}[rodzaj]):
                continue
            m_, n_ = _maska_obrysow(obiekty_rodzaju(cfg['OBIEKTY'], rodzaj), s, C0, N)
            if m_ is not None:
                a = np.clip(m_ * (1.6 if rodzaj == 'plot' else 1.0), 0, 1)[..., None] * krycie
                col[:] = col * (1 - a) + kolor * (1 + noise * 0.25) * a
                blocked |= m_ > 0.3
        roof, n_bud = _maska_obrysow(obiekty_rodzaju(cfg['OBIEKTY'], 'dom'), s, C0, N) if jest('dachy') else (None, 0)
        if n_bud:
            din = ndimage.distance_transform_edt(roof > 0.5)
            ridge = np.clip(din / 4.0, 0, 1)[..., None]           # lighter towards the ridge
            shadow = np.clip(ndimage.shift(roof, (2, 2), order=1) - roof, 0, 1)[..., None]   # cast to the south-east
            col[:] = col * (1 - 0.45 * shadow)
            rc = M_DACH * (0.8 + 0.45 * ridge) * (1 + noise * 0.2)
            rc = np.where((din <= 1.0)[..., None], M_DACH * 0.55, rc)
            r = roof[..., None]
            col[:] = col * (1 - r) + rc * r
            blocked |= roof > 0.2
    trees = list(cfg.get('DRZEWA') or []) + list(cfg.get('DRZEWA_MALOWANE') or [])
    sprites = {}
    drawn = 0
    for spt, x, y, *_ in sorted(trees, key=lambda t: -t[2]) if jest('drzewa') else []:      # north first: the southern crowns cover them
        if abs(x) >= half or abs(y) >= half:
            continue
        cx, cy = x / s + C0, C0 - y / s
        if blocked[min(N - 1, max(0, int(cy))), min(N - 1, max(0, int(cx)))]:
            continue
        tint, rm = M_KORONA.get(drzewa.family(str(spt))[2], M_KORONA['lisciaste'])
        key = round(rm / s * rng.uniform(0.8, 1.15) * 2) / 2
        if warstwy is not None:                                   # widok z góry: kępy liści, 4 odmiany na rozmiar
            tint = tint * 0.82
            key = (key, int(rng.integers(4)))
        if key not in sprites:
            sh, a = _korona_kepy(key[0], np.random.default_rng(hash(key) % 2 ** 32)) if isinstance(key, tuple)                 else _korona(key)
            sd = np.clip(ndimage.shift(a, (1.5, 1.5), order=1) - a, 0, 1) * 0.5     # shadow to the south-east
            sprites[key] = sh[..., None], a[..., None], sd[..., None]
        sh, a, sd = sprites[key]
        n = sh.shape[0] // 2
        ix, iy = int(round(cx)), int(round(cy))
        x0, y0, x1, y1 = ix - n, iy - n, ix + n + 1, iy + n + 1
        if x0 < 0 or y0 < 0 or x1 > N or y1 > N:
            continue
        sub = col[y0:y1, x0:x1]
        sub *= 1 - sd
        sub[:] = sub * (1 - a) + tint * rng.uniform(0.9, 1.1) * sh * a
        drawn += 1
    g = (col @ np.array([0.3, 0.55, 0.15]))[..., None] * np.array([1.0, 1.0, 0.97])   # outside the walkable land:
    w = np.clip(walk, 0, 1)[..., None]                                                # grey, like the official ones
    col[:] = col * w + g * 0.95 * (1 - w)
    notes = ['zboże'] if rye.any() else []
    if n_bud:
        notes.append(f'dachy {n_bud}')
    if drawn:
        notes.append(f'korony {drawn}')
    return notes
